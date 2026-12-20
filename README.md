[![Tests](https://github.com/linwoodc3/gdeltPyR/actions/workflows/tests.yml/badge.svg)](https://github.com/linwoodc3/gdeltPyR/actions/workflows/tests.yml) [![GDELT canary](https://github.com/linwoodc3/gdeltPyR/actions/workflows/canary.yml/badge.svg)](https://github.com/linwoodc3/gdeltPyR/actions/workflows/canary.yml) [![PyPI version](https://badge.fury.io/py/gdelt.svg)](https://badge.fury.io/py/gdelt) [![Downloads](https://pepy.tech/badge/gdelt)](https://pepy.tech/project/gdelt)

# gdeltPyR
gdeltPyR is a Python-based framework to access and analyze [Global Database of Events, Language, and Tone (GDELT) 1.0 or 2.0](http://gdeltproject.org/data.html) data in a Python Pandas or R dataframe. A user can enter a single date, date range (list of two strings), or individual dates (more than two in a list) and return a [tidy data set ready for scientific or data-driven exploration](http://vita.had.co.nz/papers/tidy-data.pdf).  

* **Requires Python 3.9 or newer** (tested on 3.9 through 3.13, with pandas 1.3 through 3.x).

`gdeltPyR` retrieves [GDELT data, version 1.0 or version 2.0](http://gdeltproject.org/data.html#intro) via parallel HTTPS requests that reuse connections and retry on timeouts and server errors and will provide a method to [access GDELT data directly via Google BigQuery ](http://gdeltproject.org/data.html#googlebigquery). Therefore, the more cores you have, the less time it takes to pull more data.  Moreover, the more RAM you have, the more data you can pull.  And finally, for RAM-limited workflows, create a pipeline that pulls data, writes to disk, and flushes.  

The GDELT Project advertises as the largest, most comprehensive, and highest resolution open database of human society ever created. It monitors print, broadcast, and web news media in over 100 languages from across every country in the world to keep continually updated on breaking developments anywhere on the planet. Its historical archives stretch back to January 1, 1979 and accesses the world’s breaking events and reaction in near-realtime as both the GDELT Event and Global Knowledge Graph update every 15 minutes.  Visit the [GDELT website to learn more about the project](http://gdeltproject.org/#intro).

### *GDELT Facts*

* GDELT 1.0 is a daily dataset 
     *  1.0 only has 'events' and 'gkg' tables
     *  1.0 posts the previous day's data at 6AM EST of next day (i.e. Monday's data will be available 6AM Tuesday EST)
* GDELT 2.0 is updated every 15 minutes
     *  Some time intervals can have missing data; `gdeltPyR` warns and tells you which kind (see below)  
     *  2.0 has 'events','gkg', and 'mentions' tables
     *  2.0 has a distinction between native english and translated-to-english news
     *  2.0 has more columns


### Television news: what was said and what was shown

GDELT and the Internet Archive's TV News Archive transcribe every broadcast three ways: **speech** (ASR, or captions when there are any), **machine-translated speech**, and **OCR of the on-screen text**, across 100+ channels in 150+ languages. Each is published as counts of three-word phrases in 10 minute blocks (no transcript text), which is enough to trace how often a word was said or shown, on which channel, and when. [Announcement and file layout.](https://blog.gdeltproject.org/announcing-the-new-television-news-ngram-dataset-asr-translated-asr-ocr-trigrams/)

```python
from gdelt import GdeltTV
tv = GdeltTV()

tv.channels('2026-12-18')                                  # which channels exist that day, and how many broadcasts
tv.inventory('2026-12-18', channels=['CNN', 'FOXNEWS'])    # one row per broadcast: program, start, language, file urls

# how often was it said, per channel per day? (divide by airtime_seconds to compare channels)
tv.mentions('tariffs', '2026-12-01', '2026-12-18',
            channels=['CNN', 'FOXNEWS'], kind='speech')

# how often did the text appear on screen?
tv.mentions('realDonaldTrump', '2026-12-01', '2026-12-18', channels=['CNN'], kind='ocr')

# the phrases themselves, with the 10 minute block they appeared in
tv.ngrams('2026-12-18', channels=['CNN'], query='strait of', kind='translated')
```

* `kind` is `'speech'`, `'translated'` (English translation of non-English speech) or `'ocr'`.
* A query is up to three words. It matches after lowercasing and removing punctuation, and an apostrophe splits a word, so `Trump's` counts as `Trump`. Every mention starts exactly one trigram, so counts are not doubled.
* Name the channels. A whole day is thousands of files. Channel codes change now and then (a request for a channel that does not exist warns you), so check `tv.channels(date)`.
* Days GDELT does not have are listed in `tv.missing`; files that fail after retrying are in `tv.failed`. ASR, translation and OCR are machine generated and can be wrong or incomplete.

### Searching articles (DOC 2.0 API)

```python
from gdelt import GdeltDoc
doc = GdeltDoc()

doc.search('"climate change"', timespan='1d', sourcecountry='france', sourcelang='english')   # articles
doc.search('"climate change"', mode='timelinevol', timespan='1w')                              # share of coverage over time
doc.search('"climate change"', mode='timelinesourcecountry', timespan='2d')                    # ... by country
doc.search('"climate change"', mode='tonechart', timespan='1d')                                # articles per tone bin
```

GDELT limits this API to one request every 5 seconds and is moving its search infrastructure, so it is sometimes slow or refuses requests. `GdeltDoc` waits its turn, retries with a longer pause, and raises `GdeltAPIError` with a plain message if GDELT still says no. For many searches, GDELT recommends its downloadable datasets instead. Modes checked against the live service: `artlist`, `timelinevol`, `timelinesourcecountry`, `tonechart`, `timelinetone` (average tone) and `timelinelang` (one series per language). `timelinevolraw` (raw article counts, with the hour's total in a `norm` column). The DOC API's own image modes are not supported: they return nothing today (see Images above).

### What leaders and others said: quotations (Global Quotation Graph)

GDELT lists the quoted statements in every article it sees, in 152 languages, from 2020 on. Each quote comes with up to 100 characters before and after it, which usually name the speaker.

```python
gq = gdelt.GdeltQuotes()
q = gq.quotes('2026-12-15', query='ceasefire', languages='english')
q[['date', 'domain', 'pre', 'quote', 'post']].head()

gq.quotes('2026-12-15', domains=['bbc.co.uk', 'reuters.com'], query='sanctions')
gq.quotes('2026-12-15 12:00', where='quote', query='our children')   # one 15 minute block, quoted words only
```

* A full day is about 100 MB to download. Filters (`query`, `languages`, `domains`) are applied file by file, so memory stays small. A filtered day took about 6 seconds here.
* GDELT does not name the speaker. Read `pre` and `post`. With `where='any'` (the default), "Trump" also finds people quoted *about* Trump; use `where='quote'` to search only the quoted words.
* GDELT builds this dataset on a 15 minute heartbeat, so files exist only in minutes 1 to 5 of each quarter hour. A missing minute is normal and is not reported as a gap.

### One timeline for a topic: quotes, TV and articles

```python
t = gdelt.topic_timeline('ceasefire', '2026-12-10', '2026-12-16',
                         channels=['CNN', 'FOXNEWS'], languages='english')
t[['quotes', 'tv_per_hour', 'articles']]
gdelt.timeline.scaled(t[['quotes', 'tv_per_hour', 'articles']]).plot()   # shapes on one axis
```

One row per UTC day, with the three sources side by side: quoted statements (`quotes`), TV mentions per hour of airtime (`tv_per_hour`), and articles (`articles`, plus `articles_share` of all articles that day). Read them as three views of one topic. Each source matches your words differently (substring in quotes, up to three words on TV, GDELT's search syntax for articles), so compare their shapes and timing, not their sizes. If a source fails, which happens often with the DOC API, the other columns still come back and `t.attrs['problems']` says why. A day with no data for a source is empty (NaN), not zero. The DOC API often returns only some hours of a day, and a missing hour is unknown, not zero. `articles_hours` says how many hourly points each day rests on (at most 24); when it is low, treat `articles` as a floor. Quotes download about 100 MB a day, so keep the range short.

Add `freq='H'` for one row per UTC hour, to see how a story broke and which source moved first. In hourly mode an hour with no quotation file is empty (NaN), an hour with files and no match is 0, and TV airtime is split across the hours a broadcast covers. TV counts per hour are small numbers, so look for sustained changes, not single hours. `GdeltTV.mentions(..., freq='H')` gives the hourly TV counts per channel.

### Places in articles: GKG locations by type

The GKG lists every place an article mentions, packed into one text field. `explode_locations` turns it into one row per place, and `filter_locations` keeps the types or countries you want. It reads the 1.0 `LOCATIONS` field and both 2.0 fields. The 2.0 `V2Locations` field lists more places per article and says where in the text each one appears.

```python
from gdelt.filters import explode_locations, filter_locations, filter_by_types

gkg = gdelt.gdelt(version=2).Search('2026 Dec 15 12:00:00', table='gkg')
places = explode_locations(gkg)                       # one row per place
filter_locations(places, types='world_city').name.value_counts().head()
filter_locations(places, types=['us_state', 'us_city'], country='US')
filter_by_types(gkg, 'country')                       # the articles themselves
```

Types are `country`, `us_state`, `us_city`, `world_city` and `world_state`, as GDELT defines them. A place keeps its article's index, so you can join back to the GKG row. A full 15 minute file (about 1,300 articles, 11,000 places) takes about a tenth of a second. Country codes are GDELT's (FIPS) codes, not ISO: `UP` is Ukraine and `RS` is Russia. The first version of this feature, and its place types, came from Jan Tschada ([#62](https://github.com/linwoodc3/gdeltPyR/pull/62), for issue [#61](https://github.com/linwoodc3/gdeltPyR/issues/61)).

### Images: labels and the text inside them (archive to February 2022)

GDELT ran the images in news articles through Google Cloud Vision and published the objects and activities it saw (labels with confidence scores) and the text it read in each image (OCR), every 15 minutes. **GDELT stopped updating this feed on 2022-02-22**, and its live image search (the DOC API's image modes) returns nothing today, so this is a historical archive from 2017-01-01 to 2022-02-22, not live image search.

```python
import gdelt
from gdelt.vision import find_images, explode_labels

images = gdelt.gdelt(version=2).Search(['2021 06 01'], table='vgkg')     # one image table per 15 minutes
find_images(images, label='flood', min_score=0.8)                        # images labelled "flood"
find_images(images, ocr='red cross')                                     # images with that text in them
explode_labels(images).label.value_counts().head()                       # what the day's images show
```

* Each file is about 30 MB compressed and holds around 2,000 images. A full day (`coverage=True`) is 96 files, so `Search` warns before a large pull. The huge `RawJSON` column is left out; everything useful in it is in the other columns.
* A few slices were never published; they are listed in `gd.missing`.
* Labels and OCR are 100% machine generated and contain errors.

### When a file is missing or a download fails

GDELT really does have gaps: a 15 minute file that was never published answers `404`. That is different from a timeout or a server error, which a retry usually fixes. `gdeltPyR` keeps the two apart and never drops data silently.

```python
gd = gdelt.gdelt(version=2)
df = gd.Search(['2021 02 01'], table='events', coverage=True)

gd.missing   # urls GDELT does not have (real gaps in GDELT)
gd.failed    # [(url, reason)] that still failed after retrying (your network, or GDELT was down)
```

* `retries=3` (the default) retries timeouts, `429`/`5xx` answers and cut-off downloads with a growing pause. Set `retries=0` to turn it off.
* `errors='warn'` (the default) keeps the files that arrived and warns about the rest. `errors='raise'` raises `gdelt.parallel.GdeltDownloadError` if any file *failed* (real gaps in GDELT do not raise).
* More than ten problems at once produce one summary warning instead of one per file.
* All times are UTC, because GDELT names its files in UTC. Asking for "today" works the same in every time zone.

## Project Concept and Evolution Plan

This project will evolve in [two phases](https://github.com/linwoodc3/gdeltPyR/projects). Moreover, if you want to contribute to the project, this section can help prioritize where to put efforts.  
> Phase 1 focuses on providing consistent, stable, and reliable access to GDELT data.

`gdeltPyR` will help data scientists, researchers, data enthusiasts, and curious Python coders in this phase.  Therefore, most [issues](https://github.com/linwoodc3/gdeltPyR/issues) in this phase will build out the main [`Search` method of the `gdelt` class](https://github.com/linwoodc3/gdeltPyR/blob/master/gdelt/base.py#L181-L690) to return [GDELT data, version 1.0 or version 2.0](http://gdeltproject.org/data.html#intro), or equally important, give a relevant error message when no data is returned.  This also means the project will focus on building documentation, a unit testing framework (shooting for 90% coverage), and creating a helper class that provides helpful information on column names/table descriptions.  

> Phase 2 brings analytics to `gdeltPyR` to expand the library beyond a simple data retrieval functionality

This phase is what will make `gdeltPyR` useful to a wider audience. The major addition will be an `Analysis` method of the `gdelt` class which will analyze outputs of the `Search` method.  For data-literate users (data scientists, researchers, students, data journalists, etc), enhancements in this phase will save time by providing summary statistics and extraction methods of GDELT data, and as a result reduce the time a user would spend writing code to perform routine data cleanup/analysis.  For the non-technical audience (students, journalists, business managers, etc.), enhancesments in this phase will provide outputs that summarize GDELT data, which can in turn be used in reports, articles, etc.  Areas of focus include descriptive statistics (mean, split-apply-combine stats, etc), spatial analysis, and time series.

```python
# Basic use and new schema method
import gdelt

gd= gdelt.gdelt()

events = gd.Search(['2017 May 23'],table='events',output='gpd',normcols=True,coverage=False)

# new schema method
print(gd.schema('events'))

```

<p align="center">
  <img src="docs/images/gdelt_day.gif" alt="One day of GDELT events (15 Dec 2026, UTC), hour by hour, plotted by location" width="700">
  <br><sub>One UTC day of GDELT events, built with gdeltPyR (<code>utils/make_readme_gif.py</code>). Country borders: Natural Earth (public domain).</sub>
</p>


### Installation


`gdeltPyR` can be installed via pip

```bash
pip install gdelt
```

It can also be installed using `conda`

```bash
conda install gdelt
```

### Basic Examples

**GDELT 1.0 Queries**
```python
import gdelt

# Version 1 queries
gd1 = gdelt.gdelt(version=1)

# pull single day, gkg table
results= gd1.Search('2016 Nov 01',table='gkg')
print(len(results))

# pull events table, range, output to json format
results = gd1.Search(['2016 Oct 31','2016 Nov 2'],coverage=True,table='events')
print(len(results))
```
**GDELT 2.0 Queries**
```python
# Version 2 queries
gd2 = gdelt.gdelt(version=2)

# Single 15 minute interval pull, output to json format with mentions table
results = gd2.Search('2016 Nov 1',table='mentions',output='json')
print(len(results))

# Full day pull, output to pandas dataframe, events table
results = gd2.Search(['2016 11 01'],table='events',coverage=True)
print(len(results))


```
## Output Options

`gdeltPyR` can output results directly into several formats which include:
*  pandas dataframe
*  csv
*  json
*  geopandas dataframe *(as of version 0.1.10)*
*  Parquet: `results.to_parquet('events.parquet')` (needs `pip install "gdelt[parquet]"`)
*  GeoJSON and Shapefile: write the geopandas result with `results.to_file(path, driver='GeoJSON')` or the default Shapefile driver



Performance on 4 core, MacOS Sierra 10.12 with 16GB of RAM:
* 900,000 by 61 (rows x columns) pandas dataframe returned in 36 seconds
    * data is a merged pandas dataframe of GDELT 2.0 events database data

## `gdeltPyR` Parameters
`gdeltPyR` provides access to 1.0 and 2.0 data.  Six parameters guide the query syntax:

| **Name**    | Description                                                                                                                                                                                                                                                       | Input Possibilities/Examples    |
|-------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------|
| version     | (integer)  - Selects the version of GDELT data to query; defaults to version 2.                                                                                                                                                                                   | 1 or 2                          |
| date        | (string or list of strings) - Dates to query                                                                                                                                                                                                                      | "2016 10 23" or "2016 Oct 23"   |
| coverage    | (bool) - For GDELT 2.0, pulls every 15 minute interval in the dates passed in the 'date' parameter. Default coverage is False or None.  `gdeltPyR` will pull the latest 15 minute interval for the current day or the last 15 minute interval for a historic day. | True or False or None           |
| translation | (bool) - For GDELT 2.0, if the english or translated-to-english dataset should be downloaded                                                                                                                                                                      | True or False                   |
| tables      | (string) - The specific GDELT table to pull.  The default table is the 'events' table.  See the [GDELT documentation page for more information](http://gdeltproject.org/data.html#documentation)                                                                  | 'events' or 'mentions' or 'gkg' |
| output      | (string) - The output type for the results                                                                 | 'json' or 'csv' or 'gpd' |

These parameter values can be mixed and matched to return the data you want.  the `coverage` parameter is used with GDELT version 2; when set to "True", the `gdeltPyR` will query all available 15 minute intervals for the dates passed.  For the current day, the query will return the most recent 15 minute interval. 
  
  
## Known Issues

*  **"Running out of memory; need to cover wider timeframe"**
    *  **Fix 1**: Query GDELT's [BigQuery copy](https://www.gdeltproject.org/data.html#googlebigquery) directly (not built into `gdeltPyR`)
        *  **Why**:  Drastically reduces the memory footprint as all processing is pushed to server side; returns subset of GDELT data but requires SQL familiarity
    *  **Fix 2**: Use Version 1 data
        *  **Why**:  Version 2 has more fields of data so consumes more memory. Version 1 has less fields.  Visit [the GDELT data page to learn about `Version 1` and `Version 2` differences](http://gdeltproject.org/data.html)
    *  **Fix 3**: Get more memory or write to disk, flush RAM, then continue iterating until done. 
        *  **Why**:  If you **MUST** use `Version 2` and pull full days of data, you need more memory as the gdeltPyR return is held in memory.  One day of GDELT `Version 2` data can be 500 MB. Get more RAM, you have less problems. Or, pull a day, write to disk, flush, then continue. 

## Not built yet

* Querying [Google BigQuery's copy of GDELT](https://www.gdeltproject.org/data.html#googlebigquery) from `gdeltPyR` (needs a project ID and authentication).
* The American Television Global Knowledge Graph (TV-GKG). `GdeltTV` covers TV news speech and on-screen text today.

## Citing GDELT and gdeltPyR

GDELT requires a citation and a link to https://www.gdeltproject.org/ for any use of its data. See [docs/CITING.md](docs/CITING.md) for APA, MLA, Chicago, Harvard, IEEE and BibTeX examples, and what to report so others can reproduce your pull.


# Contributing to gdeltPyR

All contributions, bug reports, bug fixes, documentation improvements, enhancements and ideas are welcome.

A detailed overview on how to contribute is forthcoming.

Our main requirement (and advice) is to make sure you write a unit test for your enhancement or addition (or just make one to help get the project to 90% unit tests!!!).  Moreover, we can't accept a change until the tests pass in GitHub Actions (Linux, macOS and Windows).  

If you are simply looking to start working with the `gdeltPyR` codebase, navigate to the [gdeltPyR's Issues](https://github.com/linwoodc3/gdeltPyR/issues) tab and start looking through interesting issues. There are a number of issues listed where you could start out.

Or maybe through using `gdeltPyR` you have an idea of your own or are looking for something in the documentation and thinking ‘this can be improved’...you can do something about it!

## `gdeltPyR` Dev Environment

```bash
git clone https://github.com/linwoodc3/gdeltPyR.git
cd gdeltPyR
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[test]"
pytest                                                 # offline, about 20 seconds
```

### How the tests keep `gdeltPyR` from breaking

| Layer | Command | What it protects | Needs network |
|---|---|---|---|
| Contract and unit tests | `pytest` | The columns, order and extras `Search` returns for every table and version; date and URL logic; the clock (pinned, any time zone) | No |
| Download failure tests | `pytest` (same run) | Retries, real gaps vs failures, partial results, proxies on every table. Served by a fake GDELT in `tests/conftest.py` | No |
| Data guards | `pytest` (same run) | CAMEO table equals GDELT's official files (`utils/cameo_sources/`); schema widths; importing `gdelt` never touches the network | No |
| Packaging | `pytest -m packaging` | Builds the wheel, installs it away from the source, runs it with the network off | No |
| Live canary | `pytest -m live` | GDELT's real files still have the columns we expect; a full past day arrives with no missing slice; every CAMEO code in real data has a description; the TV ngram files, DOC API and image archive still have the shape we read | Yes |

GitHub Actions runs the first four on Linux, macOS and Windows for Python 3.9 to 3.13, plus Python 3.9 with the oldest supported pandas and numpy. The live canary runs weekly and on request, so a change on GDELT's side shows up as a failing check, not a bug report.

Rules that keep it working:

* A change to anything `Search` returns must come with a change to `tests/test_search_contract.py`, in the same commit. That file is the promise to existing users.
* Do not edit `gdelt/data/cameoCodes.json` by hand. Edit `utils/build_cameo.py` (or refresh the sources with `python utils/build_cameo.py --download`) and rerun it.
* Tests never use pickled DataFrames; they build files from the bundled schema (`tests/conftest.py`), so a pandas upgrade cannot break the fixtures.

## Committing Your Code

There's no point in reinventing the wheel; [read the `pandas` documentation on committing code for instructions](https://pandas.pydata.org/pandas-docs/stable/contributing.html#contributing-your-changes-to-pandas) on how to contribute to `gdeltPyR`.

If you completed everything above, you should be ready to contribute.  


## Styles for Submitting Issues/Pull Requests

We follow the [`pandas`](https://pandas.pydata.org/pandas-docs/stable/contributing.html#contributing-your-changes-to-pandas)  coding style for issues and pull requests.  Use the following style:

* ENH: Enhancement, new functionality
* BUG: Bug fix
* DOC: Additions/updates to documentation
* TST: Additions/updates to tests
* BLD: Updates to the build process/scripts
* PERF: Performance improvement
* CLN: Code cleanup


See [this issue as an example](https://github.com/linwoodc3/gdeltPyR/issues/8).