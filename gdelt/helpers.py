#!/usr/bin/python
# -*- coding: utf-8 -*-

# Author:
# Linwood Creekmore
# Email: valinvescap@gmail.com

import datetime
import json
import os
##############################
# Standard Library Imports
##############################
import re

##############################
# Third party Library Imports
##############################

import pandas as pd
from dateutil.parser import parse

##############################
# Filter functions for dataframes
##############################

this_dir, this_filename = os.path.split(__file__)
# the package folder; schema and CAMEO files live in BASE_DIR/data
BASE_DIR = this_dir
DATA_DIR = os.path.join(BASE_DIR, 'data')


def _load_codes():
    """CAMEO codes with their descriptions and Goldstein scores."""
    with open(os.path.join(DATA_DIR, 'cameoCodes.json'),
              encoding='utf-8') as fh:
        frame = pd.DataFrame(json.load(fh))
    frame['cameoCode'] = frame['cameoCode'].astype(str)
    frame['GoldsteinScale'] = frame['GoldsteinScale'].astype(float)
    return frame.set_index('cameoCode', drop=False)


def _load_columns(filename):
    """Column names for a GDELT table, from the bundled schema file."""
    return pd.read_csv(os.path.join(DATA_DIR, filename))['name'] \
        .values.tolist()

def _cameos(x, codes):
    try:
        return codes['Description'][x]
    except (KeyError, TypeError):
        return "No Description returned for CAMEO code {0}".format(x)


def _cameo_descriptions(event_codes, codes):
    """Look up the description of every CAMEO code in one pass.

    Same answers as calling ``_cameos`` on each row, without the Python loop.
    """
    lookup = codes['Description']
    described = event_codes.map(lookup)
    missing = described.isnull()
    if missing.any():
        described = described.astype(object)
        described[missing] = event_codes[missing].map(
            "No Description returned for CAMEO code {0}".format)
    return described


def _rooturl(row):
    """Finds the root url of a news article"""
    s = row['SOURCEURL']
    r = re.compile(r'(?<=http://)([A-Za-z0-9.-]+)(?=/)')
    r2 = re.compile(r'(?<=https://)([A-Za-z0-9.-]+)(?=/)')

    if r.search(s):
        return r.search(s).group()
    elif r2.search(s):
        return r2.search(s).group()

def _testdate(dateString):
    """Test dates of different formats"""
    if len(dateString) == 4:
        comp = datetime.datetime.strptime(dateString, '%Y')
    elif len(dateString) == 6:
        comp = datetime.datetime.strptime(dateString, '%Y%m')
    else:
        comp = parse(dateString)
    return comp


def _tableinfo(table='cameo',version=2):
    """
    Parameters
    -----------
    :param table: str
        Name of GDELT table

    Returns
    --------

    dataframe
        Pandas dataframe containing schema of table

    Examples
    --------
    Example of retrieving the events table schema.

    >>> print([i for i in example_generator(4)])
    [0, 1, 2, 3]
    """



    table = table.lower()

    valid = ['cameo', 'events', 'gkg', 'vgkg', 'iatv',
             'graph', 'ments', 'mentions', 'cloudviz',
             'cloud vision', 'vision']
    if table not in valid:
        raise ValueError('You entered "{}"; this is not a valid table name.'
                         ' Choose from {}.'.format(
            table,", ".join(valid)))

    if table == 'cameo':
        tabs = _load_codes()
    elif table == 'events' and float(version) == 1.0:
        tabs = pd.read_csv(os.path.join(BASE_DIR, 'data', 'events1.csv'))

    elif table == 'events' and float(version) == 2.0:
        tabs = pd.read_csv(os.path.join(BASE_DIR, 'data', 'events2.csv'))

    elif table == 'gkg' or table == 'graph':
        tabs = pd.read_csv(os.path.join(BASE_DIR, 'data', 'gkg2.csv'))
    elif table == 'mentions' or table == 'ments':
        if float(version) != 2.0:
            raise ValueError('GDELT 1.0 does not have a mentions table.')
        else:
            tabs = pd.read_csv(
                os.path.join(BASE_DIR, 'data', 'mentions.csv'))

    elif table == 'cloud vision' or table == 'vgkg' or table == 'cloudviz' \
            or table == 'vision':
        tabs = pd.read_csv(os.path.join(BASE_DIR, 'data', 'visualgkg.csv'))

    elif table == 'iatv' or table == 'tv':
        tabs = pd.read_csv(os.path.join(BASE_DIR, 'data', 'iatv.csv'))

    return tabs