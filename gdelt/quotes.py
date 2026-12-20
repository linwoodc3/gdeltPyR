"""Quoted statements from news worldwide: the GDELT Global Quotation Graph.

GDELT scans each article it sees (152 languages) and lists the quoted
statements, with up to 100 characters of text before and after each quote so
you can usually tell who said it. Files are per-minute gzipped JSON lines, from
2020-01-01 on:

    https://data.gdeltproject.org/gdeltv3/gqg/YYYYMMDDHHMMSS.gqg.json.gz

GDELT builds the dataset on a 15 minute heartbeat. Files appear only in the
first few minutes of each quarter hour (minutes 1 to 5), so most minutes have
no file. A missing minute is normal and is not reported as a gap.

>>> import gdelt
>>> gq = gdelt.GdeltQuotes()
>>> gq.quotes('2026-12-15', query='ceasefire', languages='english')

Quotations are the words of the speaker as the article reports them. GDELT
does not say who the speaker is: read ``pre`` and ``post``.
"""

import datetime
import gzip
import json
import warnings
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
from dateutil.parser import parse

from gdelt.parallel import (DEFAULT_RETRIES, FAILED, GdeltDownloadError,
                            _fetch_with)

BASE_URL = 'https://data.gdeltproject.org/gdeltv3/gqg/'
FIRST = datetime.datetime(2020, 1, 1, 0, 1)
MINUTES_WITH_FILES = (1, 2, 3, 4, 5)   # within each quarter hour
MANY_FILES = 1000                      # candidate files; about 2 days
COLUMNS = ['date', 'url', 'domain', 'title', 'lang', 'pre', 'quote', 'post']


def _to_time(value):
    """Return (datetime, has_time_of_day)."""
    if isinstance(value, datetime.datetime):
        return value.replace(tzinfo=None), True
    if isinstance(value, datetime.date):
        return datetime.datetime(value.year, value.month, value.day), False
    text = str(value)
    stamp = parse(text)
    stripped = text.strip()
    has_time = ':' in stripped or (stripped.isdigit() and len(stripped) >= 12)
    return stamp.replace(tzinfo=None), has_time


def _domain(url):
    host = url.split('//', 1)[-1].split('/', 1)[0].split(':', 1)[0].lower()
    return host[4:] if host.startswith('www.') else host


def _read_quotes(content, wanted):
    """Parse one file into a frame, keeping only quotes that match ``wanted``.

    ``wanted`` is a dict with optional keys ``languages`` (casefolded set),
    ``domains`` (tuple), ``query`` (casefolded tuple) and ``where``.
    """
    rows = []
    text = gzip.decompress(content).decode('utf-8', errors='replace')
    languages = wanted.get('languages')
    domains = wanted.get('domains')
    query = wanted.get('query')
    where = wanted.get('where', 'any')
    # split on newlines only: str.splitlines() also cuts at U+2028 and other
    # separators that can appear inside a quotation
    for line in text.split('\n'):
        if not line.strip():
            continue
        article = json.loads(line)
        lang = article.get('lang') or ''
        if languages and lang.casefold() not in languages:
            continue
        url = article.get('url') or ''
        domain = _domain(url)
        if domains and not domain.endswith(domains):
            continue
        for q in article.get('quotes') or ():
            pre, quote, post = q.get('pre', ''), q.get('quote', ''), q.get('post', '')
            if query:
                haystack = (quote if where == 'quote'
                            else ' '.join((pre, quote, post))).casefold()
                if not any(term in haystack for term in query):
                    continue
            rows.append((article.get('date'), url, domain,
                         article.get('title') or '', lang, pre, quote, post))
    return pd.DataFrame(rows, columns=COLUMNS)


def _as_tuple(value, fold=True):
    if value is None:
        return None
    if isinstance(value, str):
        value = [value]
    return tuple(v.casefold() if fold else v for v in value) or None


class GdeltQuotes(object):
    """Read the GDELT Global Quotation Graph into pandas.

    Parameters
    ----------
    proxies : dict, optional
        Passed to ``requests``.
    workers : int, default 8
        Files downloaded at once.
    retries : int, default 3
        Retries for timeouts, server errors and cut-off files.

    Attributes
    ----------
    found : int
        Files that existed in the last call.
    found_times : list of datetime
        The UTC minutes of those files.
    failed : list of (url, reason)
        Files that still failed after the retries in the last call.
    """

    def __init__(self, proxies=None, workers=8, retries=DEFAULT_RETRIES,
                 base_url=BASE_URL):
        if proxies is not None and not isinstance(proxies, dict):
            raise TypeError("The proxies parameter must be a dictionary. "
                            "See http://docs.python-requests.org/en/master/"
                            "user/advanced/#proxies for more information.")
        self.proxies = proxies
        self.workers = workers
        self.retries = retries
        self.base_url = base_url
        self.found = 0
        self.found_times = []
        self.failed = []

    @staticmethod
    def _stamps(start, end):
        """Candidate file times between ``start`` and ``end`` inclusive."""
        block = start.replace(minute=start.minute - start.minute % 15,
                              second=0, microsecond=0)
        stamps = []
        while block <= end:
            for minute in MINUTES_WITH_FILES:
                stamp = block + datetime.timedelta(minutes=minute)
                if start <= stamp <= end:
                    stamps.append(stamp)
            block += datetime.timedelta(minutes=15)
        return stamps

    def quotes(self, start, end=None, query=None, where='any', languages=None,
               domains=None, errors='warn'):
        """Quoted statements seen between ``start`` and ``end`` (UTC).

        Parameters
        ----------
        start, end : date-like
            A date alone means that whole UTC day. A date with a time is
            exact to the minute. ``end`` defaults to the end of ``start``'s
            day, or 15 minutes after a ``start`` that has a time. Quotations
            start on 2020-01-01.
        query : str or list, optional
            Keep quotes that contain any of these words or phrases (case is
            ignored; this is plain substring matching, not word matching).
        where : {'any', 'quote'}, default 'any'
            ``'quote'`` searches only the quoted words. ``'any'`` also searches
            the text before and after, which is where the speaker is usually
            named, but then "Trump" also finds people quoted *about* Trump.
        languages : str or list, optional
            GDELT's language names, such as ``'english'`` (case is ignored).
        domains : str or list, optional
            Keep articles from these sites (``'bbc.co.uk'`` also keeps
            ``news.bbc.co.uk``).
        errors : {'warn', 'raise', 'ignore'}, default 'warn'
            What to do about files that fail to download.

        Returns
        -------
        pandas.DataFrame
            One row per quotation: date (UTC, when GDELT saw the article), url,
            domain, title, lang, pre, quote, post. A day can hold millions of
            quotes: filter with ``query``, ``languages`` or ``domains``, which
            are applied file by file so memory stays small.
        """
        if where not in ('any', 'quote'):
            raise ValueError("where must be 'any' or 'quote'.")
        if errors not in ('warn', 'raise', 'ignore'):
            raise ValueError("errors must be 'warn', 'raise' or 'ignore'.")
        first, has_time = _to_time(start)
        if end is None:
            last = (first + datetime.timedelta(minutes=14, seconds=59)
                    if has_time else first + datetime.timedelta(days=1)
                    - datetime.timedelta(seconds=1))
        else:
            last, end_time = _to_time(end)
            if not end_time:
                last = last + datetime.timedelta(days=1) \
                    - datetime.timedelta(seconds=1)
        if last < first:
            raise ValueError('end is before start.')
        if last < FIRST:
            raise ValueError('The Global Quotation Graph starts on 2020-01-01.')
        first = max(first, FIRST)

        stamps = self._stamps(first, last)
        if len(stamps) > MANY_FILES:
            warnings.warn('This asks for {} files (about 300 KB each when a '
                          'file exists). Narrow the dates, or add query, '
                          'languages or domains.'.format(len(stamps)))
        wanted = {'query': _as_tuple(query), 'where': where,
                  'languages': set(_as_tuple(languages) or ()) or None,
                  'domains': _as_tuple(domains)}
        wanted['domains'] = tuple(d.lstrip('.') for d in wanted['domains']) \
            if wanted['domains'] else None

        def one(stamp):
            url = '{}{}.gqg.json.gz'.format(self.base_url,
                                            stamp.strftime('%Y%m%d%H%M%S'))
            return _fetch_with(url, lambda content: _read_quotes(content, wanted),
                               proxies=self.proxies, retries=self.retries)

        with ThreadPoolExecutor(max_workers=max(1, self.workers)) as pool:
            results = list(pool.map(one, stamps))

        self.failed = [(r.url, r.reason) for r in results if r.status == FAILED]
        self.found_times = [t for t, r in zip(stamps, results)
                            if r.frame is not None]
        self.found = len(self.found_times)
        self._report(errors, len(results))
        parts = [r.frame for r in results if r.frame is not None and len(r.frame)]
        if not parts:
            return pd.DataFrame(columns=COLUMNS)
        frame = pd.concat(parts, ignore_index=True)
        frame['date'] = pd.to_datetime(frame['date'], utc=True)
        return frame.sort_values('date', kind='stable').reset_index(drop=True)

    def _report(self, errors, total):
        if not self.failed or errors == 'ignore':
            return
        if errors == 'raise':
            raise GdeltDownloadError(
                '{} of {} quotation files could not be downloaded. First '
                'failure: {} ({}).'.format(len(self.failed), total,
                                           self.failed[0][0],
                                           self.failed[0][1]))
        for url, reason in self.failed[:10]:
            warnings.warn('GDELT did not return {} ({})'.format(url, reason))
        if len(self.failed) > 10:
            warnings.warn('{} quotation files did not arrive; see '
                          'GdeltQuotes.failed.'.format(len(self.failed)))
