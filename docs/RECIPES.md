# Recipes

Short answers to common questions. Each block runs as written. Times are UTC.

```python
import gdelt
gd = gdelt.gdelt(version=2)
```

## For journalists

**How often did a channel say a phrase this week, and who said it most?**

```python
tv = gdelt.GdeltTV()
m = tv.mentions('climate change', '2026-12-14', '2026-12-16',
                channels=['CNN', 'FOXNEWS'])
m['per_hour'] = m['mentions'] / (m['airtime_seconds'] / 3600)   # fair across channels
m.groupby('channel')[['mentions', 'per_hour']].agg({'mentions': 'sum', 'per_hour': 'mean'})
```

Use `kind='ocr'` for words shown on screen, or `kind='translated'` for machine-translated foreign-language speech. `tv.channels('2026-12-15')` lists the channels GDELT has for a day.

**Which articles are covering a story right now?**

```python
doc = gdelt.GdeltDoc()
doc.search('wildfire', mode='artlist', timespan='1d', sourcelang='english', maxrecords=50)
```

**Is coverage rising or falling?**

```python
doc.search('wildfire', mode='timelinevol', timespan='30d')   # share of coverage over time
```

GDELT limits the DOC API to one request per 5 seconds. `GdeltDoc` waits for you.

**What are people quoted as saying about a topic?**

```python
gq = gdelt.GdeltQuotes()
q = gq.quotes('2026-12-15', query='ceasefire', languages='english')
q[['date', 'domain', 'pre', 'quote', 'post']]    # read pre and post to find the speaker
```

GDELT does not name speakers. A full day is about 100 MB, so always add `query`, `languages` or `domains`.

**Did a story move from TV to quotes to articles, and when?**

```python
t = gdelt.topic_timeline('ceasefire', '2026-12-10', '2026-12-16',
                         channels=['CNN', 'FOXNEWS'], languages='english')
gdelt.timeline.scaled(t[['quotes', 'tv_per_hour', 'articles']]).plot()
hourly = gdelt.topic_timeline('ceasefire', '2026-12-14', '2026-12-15',
                              channels=['CNN', 'FOXNEWS'], languages='english',
                              sources=['quotes', 'tv'], freq='H')   # which moved first?
t.attrs['problems']      # sources that were skipped, and why
t['articles_hours']      # hours of each day the article service actually returned (max 24)
```

**Which cities does the coverage mention?**

```python
from gdelt.filters import explode_locations, filter_locations
gkg = gd.Search('2026 Dec 15 12:00:00', table='gkg')
places = explode_locations(gkg)
filter_locations(places, types=['world_city', 'us_city']).name.value_counts().head(10)
```

## For researchers

**Pull a full day of events and keep a record of what was missing.**

```python
events = gd.Search('2026 Dec 15', table='events', coverage=True)
print(gd.missing, gd.failed)     # real gaps at GDELT vs. downloads that failed
```

**Save the extract so others can reproduce your work.**

```python
events.to_parquet('events_2026-12-15.parquet')    # pip install "gdelt[parquet]"
```

**Use readable column names.**

```python
events = gd.Search('2026 Dec 15', table='events', normcols=True)
```

**Stop on any gap instead of warning.**

```python
gd.Search('2026 Dec 15', table='events', coverage=True, errors='raise')
```

**Get the cameo code descriptions for protests (CAMEO root code 14).**

```python
events[events['EventRootCode'] == '14']['CAMEOCodeDescription'].value_counts()
```

See [CITING.md](CITING.md) for how to cite GDELT and gdeltPyR and what to report.

## For enthusiasts

**Where in the world is the news happening?**

```python
ev = gd.Search('2026 Dec 15', table='events', coverage=False)   # one 15-minute file
ev.groupby('ActionGeo_CountryCode').size().sort_values(ascending=False).head(10)
```

**Plot a week of events on a map.** Run `python utils/make_readme_gif.py 2026-12-13` to build the week-long animation at the top of the README (a few minutes; it downloads a week of events).

**Search archived news images (2017 to Feb 2022).**

```python
from gdelt import vision
imgs = gd.Search('2021 Jun 1 12:00:00', table='vgkg')
vision.find_images(imgs, label='crowd', min_score=0.8)
vision.find_images(imgs, ocr='police')
```

GDELT stopped the image feed in February 2022, so this is an archive only.

## Output

```python
events.to_csv('events.csv'); events.to_json('events.json')
geo = gd.Search('2026 Dec 15', table='events', output='gpd')     # pip install "gdelt[geo]"
geo.to_file('events.geojson', driver='GeoJSON')
```
