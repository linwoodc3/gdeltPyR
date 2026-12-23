[![Tests](https://github.com/linwoodc3/gdeltPyR/actions/workflows/tests.yml/badge.svg)](https://github.com/linwoodc3/gdeltPyR/actions/workflows/tests.yml) [![GDELT canary](https://github.com/linwoodc3/gdeltPyR/actions/workflows/canary.yml/badge.svg)](https://github.com/linwoodc3/gdeltPyR/actions/workflows/canary.yml) [![PyPI version](https://badge.fury.io/py/gdelt.svg)](https://badge.fury.io/py/gdelt) [![Downloads](https://pepy.tech/badge/gdelt)](https://pepy.tech/project/gdelt)

# gdeltPyR

**gdeltPyR turns the world's news into tables you can search, count and chart.** It pulls data from [GDELT](http://gdeltproject.org/data.html), a free, open record of news coverage from nearly every country, and hands it to you as a pandas table.

Use it to answer questions like these:

* What happened in the world today, and where?
* How often did a TV channel say a phrase this week?
* What did people say about a topic, and who published it?
* Which cities and countries did the news mention?

<p align="center">
  <img src="https://raw.githubusercontent.com/linwoodc3/gdeltPyR/master/docs/images/gdelt_week.gif" alt="A week of GDELT events (13 to 19 Dec 2026, UTC), six hours at a time, plotted by location" width="700">
  <br><sub>A week of GDELT events (about 670,000 located events), built with gdeltPyR (<code>utils/make_readme_gif.py</code>). Country borders: Natural Earth (public domain).</sub>
</p>

## Start here

You need Python 3.9 or newer (tested on 3.9 to 3.13 with pandas 1.3 to 3.x). Install gdeltPyR:

```bash
pip install gdelt
```

Run your first query. It downloads one 15 minute slice of world events:

```python
import gdelt

gd = gdelt.gdelt(version=2)
events = gd.Search('2026 Dec 15 12:00:00', table='events')

events[['Actor1Name', 'CAMEOCodeDescription', 'Actor2Name', 'ActionGeo_FullName']].dropna().head(10)
```

Each row is one event a computer found in the news: who did what to whom, and where. `CAMEOCodeDescription` says what kind of event it was, in plain English.

New to Python? Open a notebook and run these three, one for each kind of reader:

* [`examples/first_query.ipynb`](https://github.com/linwoodc3/gdeltPyR/blob/master/examples/first_query.ipynb): your first query, no extras.
* [`examples/journalists_tv_and_articles.ipynb`](https://github.com/linwoodc3/gdeltPyR/blob/master/examples/journalists_tv_and_articles.ipynb): TV mentions and articles.
* [`examples/researchers_reproducible_pull.ipynb`](https://github.com/linwoodc3/gdeltPyR/blob/master/examples/researchers_reproducible_pull.ipynb): a pull you can repeat, and a methods checklist.

For short answers to common questions, see [docs/RECIPES.md](https://github.com/linwoodc3/gdeltPyR/blob/master/docs/RECIPES.md).

All times are UTC. GDELT names its files in UTC, so "today" means the same thing in every time zone.

## What can you pull?

| You want | Use | Covers |
|---|---|---|
| Events: who did what to whom, and where | `gd.Search(..., table='events')` | 15 minute slices (GDELT 2.0) or whole days (GDELT 1.0) |
| How widely each event was reported | `table='mentions'` | GDELT 2.0 |
| People, places, themes and tone of each article | `table='gkg'` | GDELT 1.0 and 2.0 |
| What TV news said or showed | `GdeltTV` | 100+ channels |
| Articles on a topic, and coverage over time | `GdeltDoc` | The last three months |
| Quoted statements | `GdeltQuotes` | 2020 to today |
| One timeline from quotes, TV and articles | `gdelt.topic_timeline` | 2020 to today |
| Places mentioned in articles | `gdelt.filters` | GDELT 1.0 and 2.0 |
| News images and the text in them | `table='vgkg'` | 2017 to February 2022 only |

## Who uses it

**Researchers have used gdeltPyR to collect the news data behind published studies on humanitarian aid, corporate behavior and crisis monitoring.** Each example links directly to the supporting publication or source code.

| Study | What the authors did with gdeltPyR | Check it yourself |
|---|---|---|
| **HumVI**, a multilingual dataset to detect violent incidents that affect humanitarian aid. Dataminr, Insecurity Insight and Northwestern University. *Findings of EMNLP 2024*, pp. 12705-12722. | Collected GDELT 2.0 articles from 1 December 2023 to 15 April 2024. Their script runs one query for English and one for non-English articles, and pins `gdelt==0.1.14`. | [Paper](https://doi.org/10.18653/v1/2024.findings-emnlp.743) (Appendix A.2, printed p. 12718), [collection code](https://github.com/dataminr-ai/humvi-dataset/blob/e8eff4ed4097b6e4c030bb4e8247abc66c7c9521/data_collection/gdelt_dataset.py#L18-L31), [pinned version](https://github.com/dataminr-ai/humvi-dataset/blob/e8eff4ed4097b6e4c030bb4e8247abc66c7c9521/data_collection/requirements.txt) |
| **CRNet**, a model of concurrent events over temporal knowledge graphs. Wang, Cai, Zhang and Yuan. *The Semantic Web, ISWC 2022*, pp. 516-533. | The research code repository for this line of work has a GDELT download script. It imports `gdelt`, says "We require `gdelt` package to get access to GDELT dataset", and calls `gdelt.gdelt().Search()`. This shows code use. It does not show that every dataset in the paper came from this package. | [Paper](https://doi.org/10.1007/978-3-031-19433-7_30), [download script](https://github.com/shichao-wang/CRNet-ISWC2022/blob/f2eec81731506f1cbfe7a63607b04af13ff08a60/bin/download_gdelt.py#L3-L28) |
| **Text Analytics Approach to Examining Corporate Social Responsibility.** Azhar, Pan, Seow, Koh and Tay (Singapore Management University). *Asian Journal of Accounting and Governance* 11, 2019, pp. 85-96. | Queried GDELT 1.0 with the package for news on 554 Singapore-listed firms. Together with GDELT 2.0, the data yielded more than a million articles. The paper cites the package by name and version (0.1.10.5.2). | [Paper](https://doi.org/10.17576/AJAG-2019-11-08): methods on p. 88, reference on p. 94 |
| **Temporal-Aware Language Model for Event Evolution and Narrative Flow Analysis in News and Crisis Monitoring.** Elmobarak (Al-Baha University). *Journal of Intelligent Decision Making and Information Science* 3(19s), 2026, pp. 402-428. | Retrieved GDELT event records through the gdeltPyR interface. The paper's dataset has 804,773 events. | [Paper](https://jidmis.org/index.php/jidmis/article/download/6173/2626/12996): section 2.1.6 and reference 27 |
| **Environmental Conflict Tracker.** World Resources Institute. | Its project builds an index of environmental conflict from news coverage. Its GDELT download script uses `gdelt.gdelt(version=2)`. This shows code use, not a deployed or continuous service. | [Download script](https://github.com/wri/environmental-conflict-tracker/blob/636a9a3763abc3af36ff9146040638216844fe2c/notebooks/download-gdelt.py) |

A contributor to an ACAPS-branded humanitarian early-warning project (Omdena) also ran a GDELT 2.0 events query with the package. The [saved notebook](https://github.com/kinsDev/Early-Warning-System/blob/87b256f4ae2d94aaff7f7080cb6634a8dc509831/data/GDELT/Code/gdelt_dataset.ipynb) shows 449,907 records for 1 to 3 October 2024. This is project use, not adoption by ACAPS.

The GDELT Project also [featured gdeltPyR on its blog](https://blog.gdeltproject.org/gdeltpyr/) on 25 October 2016.

**What this list is, and is not.** These are examples checked against the papers and the code. It is not a count of everyone who uses the library. A study that uses gdeltPyR does not endorse it, and a download count does not measure people. Only the Singapore and Al-Baha papers cite the package. The others show use in code. Several of the studies used older versions (0.1.10 and 0.1.14), not 0.2.0.

**Did you use gdeltPyR in published work?** [Open an issue](https://github.com/linwoodc3/gdeltPyR/issues) with a link and we will add it. Please [cite gdeltPyR and GDELT](https://github.com/linwoodc3/gdeltPyR/blob/master/docs/CITING.md) in your own work.

## Events, mentions and articles

GDELT comes in two versions:

* **GDELT 2.0** updates every 15 minutes. It has three tables: `events`, `mentions` and `gkg`. It also has translated-to-English news (`translation=True`) and more columns.
* **GDELT 1.0** posts one file per day, with `events` and `gkg` only. It posts the previous day's data at 6 AM Eastern the next day.

```python
import gdelt

# GDELT 1.0: one day of the gkg table
gd1 = gdelt.gdelt(version=1)
results = gd1.Search('2016 Nov 01', table='gkg')

# GDELT 1.0: a range of days (events table)
results = gd1.Search(['2016 Oct 31', '2016 Nov 2'], coverage=True, table='events')

# GDELT 2.0: the newest 15 minute slice of one day, as json (mentions table)
gd2 = gdelt.gdelt(version=2)
results = gd2.Search('2016 Nov 1', table='mentions', output='json')

# GDELT 2.0: every slice of one day (events table)
results = gd2.Search(['2016 11 01'], table='events', coverage=True)
```

Print `gd.schema('events')` to see every column.

### Search parameters

| Name | What it does | Example |
|---|---|---|
| `version` | Picks the GDELT version. The default is 2. | `1` or `2` |
| `date` | A date, or a list of dates. | `'2016 Oct 23'` or `'2016 10 23'` |
| `coverage` | GDELT 2.0 only. `True` pulls every 15 minute slice of each day you name. `False` pulls the newest slice for today, or the last slice of a past day. | `True` or `False` |
| `translation` | GDELT 2.0 only. Chooses between the English dataset and the translated-to-English dataset. | `True` or `False` |
| `table` | Picks the table. The default is `'events'`. See [GDELT's documentation](http://gdeltproject.org/data.html#documentation). | `'events'`, `'mentions'`, `'gkg'` or `'vgkg'` |
| `output` | Picks the result type. The default is a pandas table. | `'json'`, `'csv'` or `'gpd'` |
| `normcols` | `True` gives lowercase column names without underscores. | `True` or `False` |
| `errors` | What to do when a file fails to download. See [Missing files](#when-a-file-is-missing-or-a-download-fails). | `'warn'` or `'raise'` |
| `retries` | How many times to retry a failed download. | `3` (default) |

Pass a list of two dates with `coverage=True` to pull a range.

## TV news: what was said and what was shown

GDELT and the Internet Archive's TV News Archive turn every broadcast into text three ways: **speech**, **machine-translated speech**, and **on-screen text (OCR)**. They cover 100+ channels in 150+ languages. GDELT publishes counts of three-word phrases in 10 minute blocks, not full transcripts. That is enough to count how often a word was said or shown, on which channel, and when. [See GDELT's announcement and file layout.](https://blog.gdeltproject.org/announcing-the-new-television-news-ngram-dataset-asr-translated-asr-ocr-trigrams/)

```python
from gdelt import GdeltTV
tv = GdeltTV()

tv.channels('2026-12-18')                                  # which channels exist that day, and how many broadcasts
tv.inventory('2026-12-18', channels=['CNN', 'FOXNEWS'])    # one row per broadcast: program, start, language, file urls

# how often did the channel say it, per day? (divide by airtime_seconds to compare channels)
tv.mentions('tariffs', '2026-12-01', '2026-12-18',
            channels=['CNN', 'FOXNEWS'], kind='speech')

# the same count, one row per hour
tv.mentions('tariffs', '2026-12-17', '2026-12-18', channels=['CNN'], freq='H')

# how often did the text appear on screen?
tv.mentions('realDonaldTrump', '2026-12-01', '2026-12-18', channels=['CNN'], kind='ocr')

# the phrases themselves, with the 10 minute block they appeared in
tv.ngrams('2026-12-18', channels=['CNN'], query='strait of', kind='translated')
```

* `kind` is `'speech'`, `'translated'` (English translation of non-English speech) or `'ocr'`.
* A query is up to three words. `gdeltPyR` ignores case and punctuation, and an apostrophe splits a word, so `Trump's` counts as `Trump`.
* Name the channels. A whole day is thousands of files. Channel codes change now and then, and `gdeltPyR` warns you about a channel that does not exist, so check `tv.channels(date)`.
* To compare channels, divide mentions by airtime (`airtime_seconds`).
* `tv.missing` lists days GDELT does not have. `tv.failed` lists files that failed after retries.
* Machines wrote all this text, so it can be wrong or incomplete.

### Who is behind a channel code?

`tv_metadata` holds the name, country, language, owner, website and a short description of the 171 codes in GDELT's TV inventory. It also holds how [State Media Monitor](https://statemediamonitor.com) (SMM) classified the organization behind a channel each year from 2022 to 2026. It ships with the package and works offline.

```python
from gdelt import tv_metadata

tv_metadata.search('taiwan')                       # find a channel
tv_metadata.channels_on('2026-10-06')              # codes whose archive window covers a day
tv_metadata.pull('editorial_candidates', assessment_year=2026, classification='SC')
tv_metadata.channel_info('IRINN')                  # everything about one code

# add language, owner and editorial line to your results, then compare groups
m = tv.mentions('tariffs', '2026-12-17', channels=['CNN', 'RT', 'FRANCE24'])
tv_metadata.annotate(m).groupby('editorial_line', dropna=False)[['mentions', 'airtime_seconds']].sum()
```

* SMM links are **matches on name and country, not verified ownership**. SMM rates organizations, not channels.
* No SMM link means **not rated**, not independent. CNN, for example, has no rating.
* Owner, website and language come mostly from a community database and describe the channel today, not when it was archived. `profile_confidence` and `profile_sources` show how each row was matched.
* GDELT reused at least one code: from 2022-10-27 to 2023-01-28, `IRINN` held Iran International. `annotate` and `channels_on` handle that case. GDELT says there are others, mostly older satellite channels.
* Cite SMM (CC BY 4.0) if you use its ratings. The citation is in [`gdelt/data/tv/NOTICE.txt`](https://github.com/linwoodc3/gdeltPyR/blob/master/gdelt/data/tv/NOTICE.txt).

## Articles: search and coverage over time (DOC 2.0 API)

```python
from gdelt import GdeltDoc
doc = GdeltDoc()

doc.search('"climate change"', timespan='1d', sourcecountry='france', sourcelang='english')   # articles
doc.search('"climate change"', mode='timelinevol', timespan='1w')                              # share of coverage over time
doc.search('"climate change"', mode='timelinesourcecountry', timespan='2d')                    # ... by country
doc.search('"climate change"', mode='tonechart', timespan='1d')                                # articles per tone bin
```

These modes work against the live service: `artlist`, `timelinevol`, `timelinesourcecountry`, `tonechart`, `timelinetone` (average tone), `timelinelang` (one series per language) and `timelinevolraw` (raw article counts, with the hour's total in a `norm` column). The service's image modes return nothing today, so `gdeltPyR` does not support them.

GDELT allows one request every 5 seconds and is moving its search systems, so the service is sometimes slow or refuses requests. `GdeltDoc` waits its turn and retries. If GDELT still says no, it raises `GdeltAPIError` with a plain message. For many searches, GDELT recommends its downloadable datasets.

## Quotations: what people said

GDELT lists the quoted statements in every article it sees, in 152 languages, from 2020 on. Each quote comes with up to 100 characters of text before and after it, which usually name the speaker.

```python
gq = gdelt.GdeltQuotes()
q = gq.quotes('2026-12-15', query='ceasefire', languages='english')
q[['date', 'domain', 'pre', 'quote', 'post']].head()

gq.quotes('2026-12-15', domains=['bbc.co.uk', 'reuters.com'], query='sanctions')
gq.quotes('2026-12-15 12:00', where='quote', query='our children')   # one 15 minute block, quoted words only
```

* A full day downloads about 100 MB. Add `query`, `languages` or `domains` to filter file by file, so memory stays small. A filtered day took about 6 seconds here.
* GDELT does not name the speaker. Read `pre` and `post`. By default (`where='any'`), a search for "Trump" also finds people quoted *about* Trump. Use `where='quote'` to search only the quoted words.
* GDELT publishes files only in minutes 1 to 5 of each quarter hour. A missing minute is normal and `gdeltPyR` does not report it as a gap.

## One timeline for a topic: quotes, TV and articles

```python
t = gdelt.topic_timeline('ceasefire', '2026-12-10', '2026-12-16',
                         channels=['CNN', 'FOXNEWS'], languages='english')
t[['quotes', 'tv_per_hour', 'articles']]
gdelt.timeline.scaled(t[['quotes', 'tv_per_hour', 'articles']]).plot()   # all three shapes on one chart
```

You get one row per day with three views of the same topic:

* `quotes`: quoted statements about the topic.
* `tv_per_hour`: TV mentions per hour of airtime.
* `articles`: articles on the topic, plus `articles_share`, the share of all articles that day.

Each source matches your words differently (substring in quotes, up to three words on TV, GDELT's search syntax for articles). **Compare the shapes and timing, not the sizes.**

* If a source fails, `topic_timeline` still returns the others. `t.attrs['problems']` says why. The DOC API fails often.
* A day with no data for a source shows as empty (`NaN`), not zero.
* The DOC API often returns only some hours of a day. A missing hour is unknown, not zero. The `articles_hours` column says how many hours each day rests on (24 at most). When it is low, treat `articles` as a minimum.
* Quotes download about 100 MB a day, so keep the range short.

Add `freq='H'` for one row per hour. It shows how a story broke and which source moved first. In hourly mode, an hour with no quotation file is empty, and an hour with files but no match is 0. TV airtime is split across the hours a broadcast covers. TV counts per hour are small, so look for sustained changes, not single hours.

## Places in articles

The GKG table lists every place an article mentions, packed into one text field. `explode_locations` turns it into one row per place, and `filter_locations` keeps the types or countries you want.

```python
from gdelt.filters import explode_locations, filter_locations, filter_by_types

gkg = gdelt.gdelt(version=2).Search('2026 Dec 15 12:00:00', table='gkg')
places = explode_locations(gkg)                       # one row per place
filter_locations(places, types='world_city').name.value_counts().head()
filter_locations(places, types=['us_state', 'us_city'], country='US')
filter_by_types(gkg, 'country')                       # the articles themselves
```

* Types are `country`, `us_state`, `us_city`, `world_city` and `world_state`, as GDELT defines them.
* It reads the GDELT 1.0 `LOCATIONS` field and both GDELT 2.0 fields. `V2Locations` lists more places per article and says where in the text each one appears.
* A place keeps its article's row number, so you can join back to the GKG row.
* A 15 minute file (about 1,300 articles and 11,000 places) takes about a tenth of a second.
* GDELT's country codes are FIPS codes, not ISO codes: `UP` is Ukraine and `RS` is Russia.
* Jan Tschada wrote the first version of this feature and its place types ([#62](https://github.com/linwoodc3/gdeltPyR/pull/62), for issue [#61](https://github.com/linwoodc3/gdeltPyR/issues/61)).

## Images: labels and the text inside them (archive only)

GDELT ran the images in news articles through Google Cloud Vision. It published the objects and activities it saw (labels with confidence scores) and the text it read in each image (OCR). **GDELT stopped updating this feed on 2022-02-22.** This is a historical archive from 2017-01-01 to 2022-02-22. It is not a live image search.

```python
import gdelt
from gdelt.vision import find_images, explode_labels

images = gdelt.gdelt(version=2).Search(['2021 06 01'], table='vgkg')     # one image table per 15 minutes
find_images(images, label='flood', min_score=0.8)                        # images labelled "flood"
find_images(images, ocr='red cross')                                     # images with that text in them
explode_labels(images).label.value_counts().head()                       # what the day's images show
```

* Each file is about 30 MB compressed and holds around 2,000 images. A full day (`coverage=True`) is 96 files, so `Search` warns you before a large pull. The huge `RawJSON` column is left out. Everything useful in it is in the other columns.
* GDELT never published a few slices. `gd.missing` lists them.
* Machines produced all labels and OCR text, and they contain errors.

## When a file is missing or a download fails

GDELT has real gaps. A 15 minute file that GDELT never published answers `404`. A timeout or server error is different, because a retry usually fixes it. `gdeltPyR` keeps the two apart and never drops data silently.

```python
gd = gdelt.gdelt(version=2)
df = gd.Search(['2021 02 01'], table='events', coverage=True)

gd.missing   # URLs GDELT does not have (real gaps at GDELT)
gd.failed    # [(url, reason)] that still failed after retrying (your network, or GDELT was down)
```

* `retries=3` (the default) retries timeouts, `429` and `5xx` answers and cut-off downloads, with a growing pause. Set `retries=0` to turn retries off.
* `errors='warn'` (the default) keeps the files that arrived and warns about the rest. `errors='raise'` raises `gdelt.parallel.GdeltDownloadError` if any file *failed*. Real gaps at GDELT do not raise.
* More than ten problems at once produce one summary warning, not one per file.

## Save your results

`gdeltPyR` returns a pandas table. You can save it in several formats:

* CSV or JSON: `results.to_csv('events.csv')`, or pass `output='csv'` or `output='json'` to `Search`.
* Parquet: `results.to_parquet('events.parquet')`. Needs `pip install "gdelt[parquet]"`.
* A geopandas table: `output='gpd'`. Needs `pip install "gdelt[geo]"`. Save it with `results.to_file(path, driver='GeoJSON')`, or leave out `driver` for a Shapefile.
* Feather, for R: `output='r'`. Needs `pyarrow`.

On a laptop, one full day of GDELT 2.0 events took about 2 seconds, and mentions took about 2 seconds. A day of GKG took about 95 seconds, because the download limits it.

## Known issues

* **"I'm running out of memory."** `gdeltPyR` holds the whole result in memory. One day of GDELT 2.0 data can take 500 MB. You have three fixes:
  1. Pull one day, save it to disk, free the memory, then pull the next day.
  2. Use GDELT 1.0. It has fewer columns, so it takes less memory. See [GDELT's data page](http://gdeltproject.org/data.html) for the differences.
  3. Query GDELT's [BigQuery copy](https://www.gdeltproject.org/data.html#googlebigquery) directly. It does the work on Google's servers and needs SQL, a project ID and authentication. `gdeltPyR` does not do this for you.
* **"I can't filter before I download."** GDELT publishes whole files, so `Search` downloads them all and you filter afterwards in pandas. `GdeltQuotes` filters each file as it arrives.

## Not built yet

* A BigQuery interface inside `gdeltPyR`.
* The American Television Global Knowledge Graph (TV-GKG). `GdeltTV` covers TV speech and on-screen text today.

## Citing GDELT and gdeltPyR

GDELT requires a citation and a link to https://www.gdeltproject.org/ for any use of its data. See [docs/CITING.md](https://github.com/linwoodc3/gdeltPyR/blob/master/docs/CITING.md) for APA, MLA, Chicago, Harvard, IEEE and BibTeX examples. It also lists what to report so others can repeat your pull.

## About GDELT

[The GDELT Project](http://gdeltproject.org/#intro) says it monitors print, broadcast and web news in over 100 languages from every country, and that its archive reaches back to 1 January 1979. Its event and article tables update every 15 minutes.

---

# Contributing to gdeltPyR

We welcome bug reports, fixes, documentation improvements and ideas. Browse the [open issues](https://github.com/linwoodc3/gdeltPyR/issues) to find something to start on.

Write a unit test with every change. We merge a change only after the tests pass in GitHub Actions (Linux, macOS and Windows).

## Set up a development copy

```bash
git clone https://github.com/linwoodc3/gdeltPyR.git
cd gdeltPyR
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[test]"
pytest                                                 # offline, about 20 seconds
```

## How the tests keep `gdeltPyR` from breaking

| Layer | Command | What it protects | Needs network |
|---|---|---|---|
| Contract and unit tests | `pytest` | The columns, order and extras `Search` returns for every table and version. Date and URL logic. The clock (pinned, any time zone). | No |
| Download failure tests | `pytest` (same run) | Retries, real gaps versus failures, partial results, proxies on every table. A fake GDELT in `tests/conftest.py` serves the files. | No |
| Data guards | `pytest` (same run) | The CAMEO table equals GDELT's official files (`utils/cameo_sources/`). Schema widths. Importing `gdelt` never touches the network. | No |
| Packaging | `pytest -m packaging` | Builds the wheel, installs it away from the source, and runs it with the network off. | No |
| Live canary | `pytest -m live` | GDELT's real files still have the columns we expect. A full past day arrives with no missing slice. Every CAMEO code in real data has a description. The TV, DOC, quotation, location and image sources still have the shape we read. | Yes |

GitHub Actions runs the first four layers on Linux, macOS and Windows for Python 3.9 to 3.13, plus Python 3.9 with the oldest supported pandas and numpy. The live canary runs weekly and on request, so a change at GDELT shows up as a failing check, not a bug report.

Rules that keep it working:

* If you change anything `Search` returns, change `tests/test_search_contract.py` in the same commit. That file is the promise to existing users.
* Do not edit `gdelt/data/cameoCodes.json` by hand. Edit `utils/build_cameo.py` and rerun it. Refresh the sources with `python utils/build_cameo.py --download`.
* Tests never use pickled tables. They build files from the bundled schema (`tests/conftest.py`), so a pandas upgrade cannot break the fixtures.

## Commit and pull request style

Read [the `pandas` guide to contributing your changes](https://pandas.pydata.org/pandas-docs/stable/contributing.html#contributing-your-changes-to-pandas). Start each commit message and pull request title with one of these:

* ENH: new feature
* BUG: bug fix
* DOC: documentation
* TST: tests
* BLD: build process or scripts
* PERF: speed improvement
* CLN: code cleanup

See [this issue as an example](https://github.com/linwoodc3/gdeltPyR/issues/8).
