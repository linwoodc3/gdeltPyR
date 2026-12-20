#!/usr/bin/python
# -*- coding: utf-8 -*-

# Author:
# Linwood Creekmore
# Email: valinvescap@gmail.com


##################################
# Standard library imports
##################################

import datetime
import re
import warnings
from multiprocessing import cpu_count

##################################
# Third party imports
##################################

import numpy as np
import pandas as pd

##################################
# Local imports
##################################
from gdelt.dateFuncs import _dateRanger, _gdeltRangeString
# BASE_DIR and DATA_DIR are re-exported: other code reads gdelt.base.BASE_DIR
from gdelt.helpers import (BASE_DIR, DATA_DIR, _cameo_descriptions,  # noqa: F401
                           _load_codes, _load_columns, _tableinfo)
from gdelt.inputChecks import _date_input_check
from gdelt.parallel import (DEFAULT_RETRIES, FAILED, MISSING,
                            GdeltDownloadError, _fetch_many, _stamp)
from gdelt.vectorizingFuncs import _urlBuilder, _geofilter

##############################################
#  Files that ship inside the package
##############################################

codes = _load_codes()

# the Visual GKG feed ran from the start of 2017 to this day
VGKG_FIRST = datetime.datetime(2017, 1, 1)
VGKG_LAST = datetime.datetime(2022, 2, 22)

##############################
# Core GDELT class
##############################


class gdelt(object):
    """GDELT Object
        Read more in the :ref:`User Guide <k_means>`.

        Attributes
        ----------
        version : int, optional, {2,1}
            The version of GDELT services used by gdelt. 1 or 2
        gdelt2url : string,default: http://data.gdeltproject.org/gdeltv2/
            Base url for GDELT 2.0 services.
        gdelt1url : string, default: http://data.gdeltproject.org/events/
            Base url for GDELT 1.0 services.
        cores : int, optional, default: system-generated
            Count of total CPU cores available.
        pool: function
            Standard multiprocessing function to establish Pool workers
        proxies: dict
            Dictionary containing proxy information for the requests module.
            For details on how to set, see
            http://docs.python-requests.org/en/master/user/advanced/#proxies
            Example:
                >>>proxies = {'http': 'http://10.10.1.10:3128',\
                'https': 'http://10.10.1.10:1080'}
                >>> requests.get('http://example.org', proxies=proxies)
                Or with a password or specific schema
                >>>proxies = {'http': 'http://user:pass@10.10.1.10:3128/'}
                >>>proxies = {'http://10.20.1.128': 'http://10.10.1.10:5323'}


        # TODO add abiity to pick custom time windows

        Examples
        --------
        >>> from gdelt
        >>> gd = gdelt.gdelt(version=2)
        >>> results = gd.Search(['2016 10 19'],table='events',coverage=True)
        >>> print(len(results))
        244767
        >>> print(results.columns)
        Index(['GLOBALEVENTID', 'SQLDATE', 'MonthYear', 'Year', 'FractionDate',
       'Actor1Code', 'Actor1Name', 'Actor1CountryCode', 'Actor1KnownGroupCode',
       'Actor1EthnicCode', 'Actor1Religion1Code', 'Actor1Religion2Code',
       'Actor1Type1Code', 'Actor1Type2Code', 'Actor1Type3Code', 'Actor2Code',
       'Actor2Name', 'Actor2CountryCode', 'Actor2KnownGroupCode',
       'Actor2EthnicCode', 'Actor2Religion1Code', 'Actor2Religion2Code',
       'Actor2Type1Code', 'Actor2Type2Code', 'Actor2Type3Code', 'IsRootEvent',
       'EventCode', 'EventBaseCode', 'EventRootCode', 'QuadClass',
       'GoldsteinScale', 'NumMentions', 'NumSources', 'NumArticles', 'AvgTone',
       'Actor1Geo_Type', 'Actor1Geo_FullName', 'Actor1Geo_CountryCode',
       'Actor1Geo_ADM1Code', 'Actor1Geo_ADM2Code', 'Actor1Geo_Lat',
       'Actor1Geo_Long', 'Actor1Geo_FeatureID', 'Actor2Geo_Type',
       'Actor2Geo_FullName', 'Actor2Geo_CountryCode', 'Actor2Geo_ADM1Code',
       'Actor2Geo_ADM2Code', 'Actor2Geo_Lat', 'Actor2Geo_Long',
       'Actor2Geo_FeatureID', 'ActionGeo_Type', 'ActionGeo_FullName',
       'ActionGeo_CountryCode', 'ActionGeo_ADM1Code', 'ActionGeo_ADM2Code',
       'ActionGeo_Lat', 'ActionGeo_Long', 'ActionGeo_FeatureID', 'DATEADDED',
       'SOURCEURL'],
       dtype='object')


        Notes
        ------
        gdeltPyR retrieves Global Database of Events, Language, and Tone
        (GDELT) data (version 1.0 or version 2.0) via parallel HTTP GET
        requests and is an alternative to accessing GDELT
        data via Google BigQuery .

        Performance will vary based on the number of available cores
        (i.e. CPUs), internet connection speed, and available RAM. For
        systems with limited RAM, Later iterations of gdeltPyR will include
        an option to store the output directly to disc.
        """

    def __init__(self,
                 gdelt2url='http://data.gdeltproject.org/gdeltv2/',
                 gdelt1url='http://data.gdeltproject.org/events/',
                 version=2.0,
                 cores=cpu_count(),
                 proxies=None

                 ):

        self.codes = codes
        self.translation = None
        self.version = version
        self.cores = cores
        self.proxies = proxies
        if int(version) == 2:
            self.baseUrl = gdelt2url
        elif int(version) == 1:
            self.baseUrl = gdelt1url
        self.proxies = proxies
        if proxies:
            if isinstance(proxies, dict):
                self.proxies = proxies
            else:
                raise TypeError("The proxies parameter must be a dictionary. "
                                "See http://docs.python-requests.org/en/master/"
                                "user/advanced/#proxies for more information.")


    ###############################
    # Searcher function for GDELT
    ###############################

    def Search(self,
               date,
               table='events',
               coverage=False,
               translation=False,
               output=None,
               queryTime=None,
               normcols=False,
               errors='warn',
               retries=DEFAULT_RETRIES
               ):
        """Core searcher method to set parameters for GDELT data searches

        Keyword arguments
        ----------
        date : str, required
            The string representation of a datetime (single) or date
            range (list of strings) that is (are) the targeted timelines to
            pull GDELT data.

        table : string,{'events','gkg','mentions'}
            Select from the table formats offered by the GDELT service:

                * events (1.0 and 2.0)

                    The biggest difference between 1.0 and 2.0 are the
                    update frequencies.  1.0 data is disseminated daily,
                    and the most recent data will be published at 6AM
                    Eastern Standard time of the next day. So, 21 August 2016
                    results would be available 22 August 2016 at 6AM EST.  2.0
                    data updates every 15 minutes of the current day.


                    Version 1.0  runs from January 1, 1979 through March 31,
                    2013 contains 57 fields for each record. The Daily
                    Updates  collection, which begins April 1, 2013 and runs
                    through present, contains an additional field at the end
                    of each record, for a total of 58 fields for each
                    record. The format is dyadic CAMEO format, capturing two
                    actors and the action performed by Actor1 upon Actor2.

                    Version 2.0 only covers February 19, 2015 onwards,
                    and is stored in an expanded version of the dyadic CAMEO
                    format .  See
                    http://data.gdeltproject.org/documentation/GDELT-Event_
                    Codebook-V2.0.pdf for more information.

                * gkg  (1.0 and 2.0)

                    **Warning** These tables and queries can be extremely
                    large and consume a lot of RAM. Consider running a
                    single days worth of gkg pulls, store to disc,
                    flush RAM, then proceed to the next day.

                    Table that represents all of the latent dimensions,
                    geography, and network structure of the global news. It
                    applies an array of highly sophisticated natural language
                    processing algorithms to each document to compute a range
                    of codified metadata encoding key latent and contextual
                    dimensions of the document.  Version 2.0 includes Global
                    Content Analysis Measures (GCAM) which reportedly
                    provides 24 emotional measurement packages that assess
                    more than 2,300 emotions and themes from every article
                    in realtime, multilingual  dimensions natively assessing
                    the emotions of 15 languages (Arabic, Basque, Catalan,
                    Chinese, French, Galician, German, Hindi, Indonesian,
                    Korean, Pashto, Portuguese, Russian, Spanish,
                    and Urdu).See documentation about GKG
                    1.0 at http://data.gdeltproject.org/documentation/GDELT-
                    Global_Knowledge_Graph_Codebook.pdf, and GKG 2.0 at http://
                    data.gdeltproject.org/documentation/GDELT-Global_Knowledge_
                    Graph_Codebook-V2.1.pdf.

                * mentions  (2.0 only)

                     Mentions table records every mention
                     of an event over time, along with the timestamp the
                     article was published. This allows the progression of
                     an event   through the global media to be tracked,
                     identifying  outlets that tend to break certain kinds
                     of events the  earliest or which may break stories
                     later but are more  accurate in their reporting on
                     those events. Combined  with the 15 minute update
                     resolution and GCAM, this also  allows the emotional
                     reaction and resonance of an event to be assessed as
                     it sweeps through the world’s media.

        coverage : bool, default: False
            When set to 'True' and the GDELT version parameter is set to 2,
            gdeltPyR will pull back every 15 minute interval in the day (
            full results) or, if pulling for the current day, pull all 15
            minute intervals up to the most recent 15 minute interval of the
            current our.  For example, if the current date is 22 August,
            2016 and the current time is 0828 HRs Eastern, our pull would
            get pull every 15 minute interval in the day up to 0815HRs.
            When coverate is set to true and a date range is entered,
            we pull every 15 minute interval for historical days and up to
            the most recent 15 minute interval for the current day, if that
            day is included.
            
        translation : bool, default: False
            Whether or not to pull the translation database available from
            version 2 of GDELT. If translation is True, the translated set
            is downloaded, if set to False the english set is downloaded. 

        queryTime : string, system generated
            This records the system time when gdeltPyR's query was executed,
            which can be used for logging purposes. Set each time Search
            runs unless you pass your own.

        errors : {'warn', 'raise'}, default: 'warn'
            What to do when files cannot be downloaded after retrying.
            'warn' keeps the files that did download and warns about the
            rest; 'raise' raises GdeltDownloadError instead. Either way,
            ``gd.failed`` lists the (url, reason) pairs that failed and
            ``gd.missing`` lists urls GDELT does not have (404), which are
            real gaps in GDELT, not download problems.

        retries : int, default: 3
            How many times to retry a file that timed out, hit a server
            error, or arrived cut off.

        output : string, {None,'df','gpd','shp','shapefile', 'json', 'geojson'
                'r','geodataframe'}
            Select the output format for the returned GDELT data

            Options
            -------

            json - Javascript Object Notation output; returns list of
            dictionaries in Python or a list of json objects

            r - writes the cross language dataframe to the current directory.
            This uses the Feather library found at https://github.com/wesm/
            feather.  This option returns a pandas dataframe but write the R
            dataframe to the current working directory. The filename
            includes all the parameters used to launch the query: version,
            coverage, table name, query dates, and query time.

            csv- Outputs a CSV format; all dates and columns are joined
            
            shp- Writes an ESRI shapefile to current directory or path; output
            is filtered to exclude rows with no latitude or longitude
            
            geojson- 
            
            geodataframe- Returns a geodataframe; output is filtered to exclude
            rows with no latitude or longitude.  This output can be manipulated
            for geoprocessing/geospatial operations such as reprojecting the 
            coordinates, creating a thematic map (choropleth map), merging with
            other geospatial objects, etc.  See http://geopandas.org/ for info.

        normcols : bool
            Applies a generic lambda function to normalize GDELT columns 
            for compatibility with SQL or Shapefile outputs.  
        Examples
        --------
        >>> from gdelt
        >>> gd = gdelt.gdelt(version=1)
        >>> results = gd.Search(['2016 10 19'],table='events',coverage=True)
        >>> print(len(results))
        244767
        >>> gd = gdelt.gdelt(version=2)
        >>> results = gd.Search(['2016 Oct 10'], table='gkg')
        >>> print(len(results))
        2398
        >>> print(results.V2Persons.iloc[2])
        Juanita Broaddrick,1202;Monica Lewinsky,1612;Donald Trump,12;Donald
        Trump,244;Wolf Blitzer,1728;Lucianne Goldberg,3712;Linda Tripp,3692;
        Bill Clinton,47;Bill Clinton,382;Bill Clinton,563;Bill Clinton,657;Bill
         Clinton,730;Bill Clinton,1280;Bill Clinton,2896;Bill Clinton,3259;Bill
          Clinton,4142;Bill Clinton,4176;Bill Clinton,4342;Ken Starr,2352;Ken
          Starr,2621;Howard Stern,626;Howard Stern,4286;Robin Quivers,4622;
          Paula Jones,3187;Paula Jones,3808;Gennifer Flowers,1594;Neil Cavuto,
          3362;Alicia Machado,1700;Hillary Clinton,294;Hillary Clinton,538;
          Hillary Clinton,808;Hillary Clinton,1802;Hillary Clinton,2303;Hillary
           Clinton,4226
        >>> results = gd.Search(['2016 Oct 10'], table='gkg',output='r')

        Notes
        ------
        Read more about GDELT data at http://gdeltproject.org/data.html

        gdeltPyR retrieves Global Database of Events, Language, and Tone
        (GDELT) data (version 1.0 or version 2.0) via parallel HTTP GET
        requests and is an alternative to accessing GDELT
        data via Google BigQuery.

        Performance will vary based on the number of available cores
        (i.e. CPUs), internet connection speed, and available RAM. For
        systems with limited RAM, Later iterations of gdeltPyR will include
        an option to store the output directly to disc.

        """

        # check for valid table names; fail early
        valid = ['events', 'gkg', 'mentions', 'vgkg']
        if table not in valid:
            raise ValueError('You entered "{}"; this is not a valid table name.'
                             ' Choose from "events", "mentions", "gkg", or "vgkg".'
                .format(table))
        if errors not in ('warn', 'raise'):
            raise ValueError('errors must be "warn" or "raise", not '
                             '"{}".'.format(errors))

        _date_input_check(date, self.version)
        self.coverage = coverage
        self.date = date
        version = self.version
        self.queryTime = queryTime or \
            datetime.datetime.now().strftime('%m-%d-%Y %H:%M:%S')
        self.table = table
        self.translation = translation
        self.datesString = _gdeltRangeString(_dateRanger(self.date),
                                            version=version,
                                            coverage=self.coverage)

        # fail early on the optional feather output
        if output == 'r':  # pragma: no cover
            try:
                import pyarrow  # noqa: F401
            except ImportError:
                raise ImportError('Writing the R-readable feather file needs '
                                  'pyarrow. Run: pip install pyarrow')

        ver = int(version)
        if self.table == 'vgkg':
            self._check_vgkg_request(ver)

        #####################################
        # Column names, from the bundled schema files
        #####################################
        if self.table == 'vgkg':
            # no RawJSON column; see gdelt.parallel.VGKG_KEEP
            self.vgkg_columns = _load_columns('visualgkg.csv')[:-1]
            columns = self.vgkg_columns
        elif ver == 1:
            if self.table == "mentions":
                raise ValueError('GDELT 1.0 does not have the "mentions"'
                                 ' table. Specify the "events" or "gkg"'
                                 'table.')
            if self.translation:
                raise ValueError('GDELT 1.0 does not have an option to'
                                 ' return translated table data. Switch to '
                                 'version 2 by reinstantiating the gdelt '
                                 'object with <gd = gdelt.gdelt(version=2)>')
            self.events_columns = _load_columns('events1.csv')
            columns = self.events_columns
        elif self.table == 'events':
            self.events_columns = _load_columns('events2.csv')
            columns = self.events_columns
        elif self.table == 'mentions':
            self.mentions_columns = _load_columns('mentions.csv')
            columns = self.mentions_columns
        else:
            self.gkg_columns = _load_columns('gkg2.csv')
            columns = self.gkg_columns

        #####################################
        # Build the list of files to download
        #####################################
        dates = _gdeltRangeString(_dateRanger(self.date), version=ver,
                                  coverage=self.coverage is True)
        if ver == 1:
            self.download_list = _urlBuilder(dates, version=1,
                                             table=self.table)
        else:
            self.download_list = _urlBuilder(dates, version=2,
                                             table=self.table,
                                             translation=self.translation)

        n_files = 1 if isinstance(self.download_list, str) \
            else len(self.download_list)
        if self.table == 'vgkg' and n_files > 8:
            warnings.warn('Each vgkg file is about 30 MB compressed; this '
                          'query downloads {} of them.'.format(n_files))

        #########################
        # Download section
        #########################
        outcomes = _fetch_many(self.download_list, table=self.table,
                               proxies=self.proxies, workers=self.cores,
                               retries=retries)
        self.missing = [o.url for o in outcomes if o.status == MISSING]
        self.failed = [(o.url, o.reason) for o in outcomes
                       if o.status == FAILED]
        self._warn_about_gaps(outcomes)
        if self.failed and errors == 'raise':
            raise GdeltDownloadError(
                '{} of {} GDELT files could not be downloaded. First '
                'failure: {} ({}). Retry, or use errors="warn" to keep the '
                'files that did arrive.'.format(
                    len(self.failed), len(outcomes), self.failed[0][0],
                    self.failed[0][1]))

        frames = [o.frame for o in outcomes if o.frame is not None]
        if not frames:
            raise ValueError("This GDELT query returned no data. Check "
                             "query parameters and "
                             "retry")
        results = frames[0] if len(frames) == 1 else pd.concat(frames)
        results = results.reset_index(drop=True)
        del frames, outcomes

        if self.table == 'gkg' and ver == 1:
            results.columns = results.iloc[0].values.tolist()
            results = results.drop([0])
            columns = results.columns

        # the 2013 and earlier GDELT 1.0 files have one column fewer
        if len(results.columns) == 57:  # pragma: no cover
            results.columns = columns[:-1]
        else:
            results.columns = columns

        # Add column of human readable codes
        if self.table == 'events':
            results.insert(27, 'CAMEOCodeDescription',
                           value=_cameo_descriptions(results.EventCode,
                                                     self.codes).values)

        ###############################################
        # Setting the output options
        ###############################################

        # dataframe output
        if output == 'df':
            self.final = results

        # json output
        elif output == 'json':
            self.final = results.to_json(orient='records')

        # csv output
        elif output == 'csv':
            self.final = results.to_csv(encoding='utf-8')

        # geopandas dataframe output
        elif output in ('gpd', 'geodataframe', 'geoframe'):
            self.final = _geofilter(results)
            self.final = self.final[self.final.geometry.notnull()]

        # r dataframe output
        elif output == 'r':  # pragma: no cover
            coverage_text = 'True' if self.coverage else 'False'
            if isinstance(self.date, list):
                path = ["".join(re.split(' |-|;|:', d)) for d in self.date]
                dates_text = "_".join(path)
            else:
                dates_text = "".join(re.split(' |-|;|:', self.date))
            outPath = ("gdeltVersion_" + str(self.version) +
                       "_coverage_" + coverage_text + "_" +
                       "_table_" + self.table + '_queryDates_' +
                       dates_text +
                       "_queryTime_" +
                       datetime.datetime.now().strftime('%m-%d-%YT%H%M%S') +
                       ".feather")

            if normcols:
                results.columns = [c.replace('_', "").lower()
                                   for c in results.columns]

            results.to_feather(outPath)
            return results

        else:
            self.final = results

        #########################
        # Return the result
        #########################

        # normalized columns
        if normcols:
            self.final.columns = [c.replace('_', "").lower()
                                  for c in self.final.columns]

        return self.final

    def _check_vgkg_request(self, ver):
        """The Visual GKG (image labels, logos, faces, OCR) is GDELT 2.0 only,
        untranslated, and was published from 2017-01-01 to 2022-02-22."""
        if ver != 2:
            raise ValueError('The "vgkg" image table only exists for GDELT '
                             '2.0. Use gdelt.gdelt(version=2).')
        if self.translation:
            raise ValueError('The "vgkg" image table has no translated '
                             'version.')
        days = pd.to_datetime(np.atleast_1d(_dateRanger(self.date)).ravel())
        if days.min() < VGKG_FIRST or days.max() >= VGKG_LAST + \
                datetime.timedelta(days=1):
            raise ValueError(
                'GDELT published the "vgkg" image table from {} to {}; '
                'your dates fall outside that. GDELT stopped updating it in '
                'February 2022.'.format(VGKG_FIRST.date(), VGKG_LAST.date()))

    @staticmethod
    def _warn_about_gaps(outcomes):
        """Tell the caller about files that did not arrive. A few get one
        warning each; a long list gets one summary."""
        problems = [o for o in outcomes if o.status != 'ok']
        if len(problems) > 10:
            warnings.warn('{} of {} GDELT files did not arrive; see gd.missing '
                          'and gd.failed for the list.'.format(
                              len(problems), len(outcomes)))
            return
        for o in problems:
            if o.status == MISSING:
                warnings.warn("GDELT does not have a url for date time "
                              "{0}".format(_stamp(o.url)))
            else:
                warnings.warn("GDELT did not return data for date time "
                              "{0} ({1})".format(_stamp(o.url), o.reason))

    def schema(self,tablename):
        """

        Parameters
        ----------
        :param tablename: str
            Name of table to retrieve desired schema

        Returns
        -------
        :return: dataframe
            pandas dataframe with schema
        """

        return _tableinfo(table=tablename,
                          version=self.version)  # pragma: no cover
