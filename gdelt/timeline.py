"""One timeline for a topic: what was quoted, said on TV, and published.

>>> import gdelt
>>> t = gdelt.topic_timeline('ceasefire', '2026-12-10', '2026-12-16',
...                          channels=['CNN', 'FOXNEWS'])
>>> t[['quotes', 'tv_per_hour', 'articles']]

Each source answers a different question, and each matches your words in its
own way, so read the columns as three views of one topic, not three counts of
the same thing:

``quotes`` (Global Quotation Graph)
    Quoted statements whose words, or the words around them, contain the topic.
    Plain substring match, any language you allow. Since 2020-01-01.
``tv_mentions`` / ``tv_per_hour`` (TV News NGrams)
    Times the phrase was said (or shown) on the channels you name. At most three
    words; matches phrases that start with it. ``tv_per_hour`` divides by hours
    of airtime, so channels and days compare fairly.
``articles`` / ``articles_share`` (DOC 2.0 API)
    Articles GDELT matched, and that count as a share of all articles it saw
    that day. ``articles_hours`` is how many hourly points the service gave
    back for the day (at most 24). **Check it.** The DOC API often returns only
    some hours, and an hour it leaves out is unknown, not zero, so ``articles``
    can badly undercount (on 2026-12-20 it returned 2 to 4 of 24 hours a day).
    The service covers only the last three months.

All days are UTC. A source that fails (the DOC API often refuses requests) is
left out with a note in ``frame.attrs['problems']``; the others still come back.
A day a source has no data for is empty (NaN), which is different from zero.
"""

import datetime
import warnings

import pandas as pd
from dateutil.parser import parse

from gdelt.doc import GdeltAPIError, GdeltDoc
from gdelt.parallel import GdeltDownloadError
from gdelt.quotes import GdeltQuotes
from gdelt.tv import GdeltTV

SOURCES = ('quotes', 'tv', 'articles')
DOC_WINDOW_DAYS = 90


def _day(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return parse(str(value)).date()


def _doc_query(query):
    """DOC treats several words as separate terms; a phrase needs quotes."""
    query = query.strip()
    if ' ' in query and not query.startswith(('"', '(')):
        return '"{}"'.format(query)
    return query


def _quotes_by_day(gq, query, days, where, languages, errors):
    rows = []
    for day in days:
        frame = gq.quotes(day, query=query, where=where, languages=languages,
                          errors=errors)
        if gq.found == 0:
            rows.append((pd.Timestamp(day), None, None))   # no files: unknown
            continue
        rows.append((pd.Timestamp(day), len(frame),
                     frame['url'].nunique() if len(frame) else 0))
    out = pd.DataFrame(rows, columns=['date', 'quotes', 'quote_articles'])
    return out.set_index('date')


def _quotes_by_hour(gq, query, days, where, languages, errors):
    """Hours with at least one quotation file count (zero if nothing matched);
    hours with no file at all are unknown (NaN)."""
    counts, covered = {}, set()
    articles = {}
    for day in days:
        frame = gq.quotes(day, query=query, where=where, languages=languages,
                          errors=errors)
        covered.update(pd.Timestamp(t, tz='UTC').floor('h')
                       for t in gq.found_times)
        if len(frame):
            hour = frame['date'].dt.floor('h')
            for h, n in hour.value_counts().items():
                counts[h] = counts.get(h, 0) + int(n)
            for h, n in frame.groupby(hour)['url'].nunique().items():
                articles[h] = articles.get(h, 0) + int(n)
    hours = sorted(covered | set(counts))
    out = pd.DataFrame({'quotes': [counts.get(h, 0) for h in hours],
                        'quote_articles': [articles.get(h, 0) for h in hours]},
                       index=pd.DatetimeIndex(hours))
    return out


def _tv_by_hour(tv, query, first, last, channels, kind, errors):
    m = tv.mentions(query, first, last, channels=channels, kind=kind,
                    errors=errors, freq='H')
    if m.empty:
        return pd.DataFrame(columns=['tv_mentions', 'tv_airtime_hours',
                                     'tv_per_hour'])
    hour = m.groupby('hour').agg(tv_mentions=('mentions', 'sum'),
                                 seconds=('airtime_seconds', 'sum'))
    hour['tv_airtime_hours'] = hour.pop('seconds') / 3600.0
    hour['tv_per_hour'] = hour['tv_mentions'] / hour['tv_airtime_hours']
    return hour


def _tv_by_day(tv, query, first, last, channels, kind, errors):
    m = tv.mentions(query, first, last, channels=channels, kind=kind,
                    errors=errors)
    if m.empty:
        return pd.DataFrame(columns=['tv_mentions', 'tv_airtime_hours',
                                     'tv_per_hour'])
    day = m.groupby('date').agg(tv_mentions=('mentions', 'sum'),
                                seconds=('airtime_seconds', 'sum'))
    day['tv_airtime_hours'] = day.pop('seconds') / 3600.0
    day['tv_per_hour'] = day['tv_mentions'] / day['tv_airtime_hours']
    return day


def _articles_by_day(doc, query, first, last):
    raw = doc.search(_doc_query(query), mode='timelinevolraw',
                     start=datetime.datetime.combine(first, datetime.time()),
                     end=datetime.datetime.combine(last, datetime.time(23, 59, 59)))
    if raw.empty:
        return pd.DataFrame(columns=['articles', 'articles_share',
                                     'articles_hours'])
    raw = raw.assign(day=raw['date'].dt.tz_convert('UTC').dt.tz_localize(None)
                     .dt.normalize())
    day = raw.groupby('day').agg(articles=('value', 'sum'),
                                 total=('norm', 'sum'),
                                 articles_hours=('value', 'size'))
    day['articles_share'] = day['articles'] / day['total']
    day.index.name = 'date'
    return day[['articles', 'articles_share', 'articles_hours']]


def _articles_by_hour(doc, query, first, last):
    raw = doc.search(_doc_query(query), mode='timelinevolraw',
                     start=datetime.datetime.combine(first, datetime.time()),
                     end=datetime.datetime.combine(last, datetime.time(23, 59, 59)))
    if raw.empty:
        return pd.DataFrame(columns=['articles', 'articles_share'])
    raw = raw.assign(hour=raw['date'].dt.tz_convert('UTC').dt.floor('h'))
    hour = raw.groupby('hour').agg(articles=('value', 'sum'),
                                   total=('norm', 'sum'))
    hour['articles_share'] = hour['articles'] / hour['total']
    return hour[['articles', 'articles_share']]


def topic_timeline(query, start, end=None, channels=None, tv_kind='speech',
                   languages=None, quote_where='any', sources=SOURCES,
                   errors='warn', freq='D', quotes=None, tv=None, doc=None):
    """Daily (or hourly) counts of one topic from quotes, TV news and
    articles.

    Parameters
    ----------
    query : str
        The word or phrase. TV matches up to three words.
    start, end : date-like
        First and last UTC day, inclusive. ``end`` defaults to ``start``.
    channels : str or list, optional
        TV channels, for example ``['CNN', 'FOXNEWS']``. Without them the TV
        column is skipped.
    tv_kind : {'speech', 'translated', 'ocr'}, default 'speech'
    languages : str or list, optional
        Limit quotes to these languages, such as ``'english'``.
    quote_where : {'any', 'quote'}, default 'any'
        Search the quoted words only, or also the text around them.
    sources : sequence, default all three
        Any of ``'quotes'``, ``'tv'``, ``'articles'``.
    errors : {'warn', 'raise', 'ignore'}
        What to do about files that fail to download. A whole source that
        fails is always skipped and noted, not raised.
    freq : {'D', 'H'}, default 'D'
        One row per UTC day, or per UTC hour. Hourly shows how a story broke:
        which source moved first. In hourly mode an hour with no quotation
        file is empty (NaN), an hour with files and no match is 0, and
        ``articles_hours`` is left out (each article row is already an hour).
        TV airtime is split across the hours a broadcast covers.
    quotes, tv, doc : optional
        Your own ``GdeltQuotes``, ``GdeltTV`` or ``GdeltDoc`` (for proxies).

    Returns
    -------
    pandas.DataFrame
        One row per UTC day, or per UTC hour (index ``hour``, timezone UTC). Columns, when the source ran: ``quotes``,
        ``quote_articles``; ``tv_mentions``, ``tv_airtime_hours``,
        ``tv_per_hour``; ``articles``, ``articles_share``, ``articles_hours``.
        ``frame.attrs['problems']`` lists anything that was skipped and why.

    Quotes need about 100 MB of downloads per day, filtered as they arrive:
    keep the range short.
    """
    if freq not in ('D', 'H'):
        raise ValueError("freq must be 'D' or 'H'.")
    hourly = freq == 'H'
    unknown = set(sources) - set(SOURCES)
    if unknown:
        raise ValueError('Unknown sources {}; use {}.'.format(
            sorted(unknown), SOURCES))
    first = _day(start)
    last = _day(end) if end is not None else first
    if last < first:
        raise ValueError('end is before start.')
    days = [first + datetime.timedelta(days=i)
            for i in range((last - first).days + 1)]
    if hourly:
        index = pd.date_range(pd.Timestamp(first, tz='UTC'),
                              pd.Timestamp(last, tz='UTC')
                              + datetime.timedelta(hours=23), freq='h', name='hour')
    else:
        index = pd.DatetimeIndex([pd.Timestamp(d) for d in days], name='date')
    parts, problems = [], []

    def skip(source, why):
        problems.append('{}: {}'.format(source, why))
        warnings.warn('timeline: {} skipped ({})'.format(source, why))

    if 'quotes' in sources:
        if last < datetime.date(2020, 1, 1):
            skip('quotes', 'the Quotation Graph starts on 2020-01-01')
        else:
            try:
                gq = quotes or GdeltQuotes()
                by = _quotes_by_hour if hourly else _quotes_by_day
                parts.append(by(gq, query, days, quote_where, languages,
                                errors))
            except (ValueError, GdeltDownloadError) as err:
                skip('quotes', err)
    if 'tv' in sources:
        if not channels:
            skip('tv', 'no channels given')
        else:
            try:
                by = _tv_by_hour if hourly else _tv_by_day
                parts.append(by(tv or GdeltTV(), query, first, last,
                                channels, tv_kind, errors))
            except (ValueError, GdeltDownloadError) as err:
                skip('tv', err)
    if 'articles' in sources:
        today = datetime.datetime.now(datetime.timezone.utc).date()
        if first < today - datetime.timedelta(days=DOC_WINDOW_DAYS):
            skip('articles', 'the DOC API covers only the last {} days'
                 .format(DOC_WINDOW_DAYS))
        else:
            try:
                by = _articles_by_hour if hourly else _articles_by_day
                parts.append(by(doc or GdeltDoc(), query, first, last))
            except (GdeltAPIError, ValueError) as err:
                skip('articles', err)

    frame = pd.concat([p.reindex(index) for p in parts], axis=1) if parts \
        else pd.DataFrame(index=index)
    frame.index.name = index.name
    frame.attrs['problems'] = problems
    return frame


def scaled(frame):
    """Each column divided by its own maximum, so sources with very different
    units (quotes, mentions per hour, articles) can be drawn on one axis. The
    result shows the *shape* of attention in each source, not its size."""
    peak = frame.max()
    return frame.divide(peak.where(peak > 0))
