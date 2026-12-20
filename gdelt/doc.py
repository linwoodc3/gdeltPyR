#!/usr/bin/python
# -*- coding: utf-8 -*-

# Author:
# Linwood Creekmore
# Email: valinvescap@gmail.com

"""Client for the GDELT DOC 2.0 API, the full text search over the last three
months of news coverage in 65 languages.

    >>> from gdelt import GdeltDoc
    >>> doc = GdeltDoc()
    >>> articles = doc.search('"climate change"', timespan='1d',
    ...                       sourcecountry='france', sourcelang='english')
    >>> volume = doc.search('"climate change"', mode='timelinevol',
    ...                     timespan='1w')

This is a different service from ``gdelt.gdelt().Search``, which downloads
GDELT's event, mention and knowledge graph files. Use the DOC API when you
want to *find* articles or see coverage trends without downloading anything;
use the files when you want the structured event data.

GDELT allows one request every 5 seconds and answers 429 to anything faster.
This client waits its turn and retries with a longer pause when it is still
told to slow down. Documentation:
https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/

Modes checked against the live service: ``artlist``, ``timelinevol``,
``timelinesourcecountry``, ``tonechart``, ``timelinetone``, ``timelinelang``
(checked 2026-12-20). ``timelinevolraw`` is documented with the same timeline
layout and is read the same way, but the service refused every request when
it was tried, so it is unchecked. The image modes are not supported yet.
"""

import json
import threading
import time

import pandas as pd
import requests
from dateutil.parser import parse

DOC_URL = 'https://api.gdeltproject.org/api/v2/doc/doc'
DATE_FORMAT = '%Y%m%dT%H%M%SZ'

ARTICLE_COLUMNS = ['url', 'url_mobile', 'title', 'seendate', 'socialimage',
                   'domain', 'language', 'sourcecountry']
TIMELINE_MODES = ('timelinevol', 'timelinevolraw', 'timelinetone',
                  'timelinelang', 'timelinesourcecountry')
MODES = ('artlist', 'tonechart') + TIMELINE_MODES

MAX_RECORDS = 250
MAX_SMOOTH = 30


class GdeltAPIError(RuntimeError):
    """The DOC API refused or could not answer a request."""


class _Throttle(object):
    """Keeps requests at least ``interval`` seconds apart. One shared instance
    serves the whole process, because GDELT counts requests per address, not
    per object."""

    def __init__(self):
        self._lock = threading.Lock()
        self._last = None

    def wait(self, interval, clock, sleep):
        with self._lock:
            if self._last is not None:
                pause = self._last + interval - clock()
                if pause > 0:
                    sleep(pause)
            self._last = clock()

    def reset(self):
        self._last = None


_THROTTLE = _Throttle()


def _operator(name, value):
    """``name:value``, or ``(name:a OR name:b)`` for a list."""
    if value is None:
        return None
    if isinstance(value, (list, tuple, set)):
        parts = ['{}:{}'.format(name, v) for v in value]
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else '(' + ' OR '.join(parts) + ')'
    return '{}:{}'.format(name, value)


def _stamp(value):
    """YYYYMMDDHHMMSS from a datetime, date or date string."""
    if isinstance(value, str):
        value = parse(value)
    return value.strftime('%Y%m%d%H%M%S') if hasattr(value, 'hour') \
        else value.strftime('%Y%m%d000000')


class GdeltDoc(object):
    """Search GDELT's DOC 2.0 API and get pandas DataFrames back.

    Parameters
    ----------
    proxies : dict, optional
        Passed to ``requests``.
    min_interval : float, default 5.0
        Seconds to leave between requests. GDELT's stated limit is one every
        5 seconds.
    retries : int, default 4
        How many times to retry a request that was rate limited (429) or hit
        a server error.
    """

    def __init__(self, proxies=None, min_interval=5.0, retries=4,
                 timeout=(10, 60), session=None, clock=time.monotonic,
                 sleep=time.sleep):
        if proxies is not None and not isinstance(proxies, dict):
            raise TypeError("The proxies parameter must be a dictionary. "
                            "See http://docs.python-requests.org/en/master/"
                            "user/advanced/#proxies for more information.")
        self.proxies = proxies
        self.min_interval = min_interval
        self.retries = retries
        self.timeout = timeout
        self._session = session or requests.Session()
        self._clock = clock
        self._sleep = sleep
        self.last_url = None

    # ---- building the request ---------------------------------------------

    @staticmethod
    def build_query(query, domain=None, sourcecountry=None, sourcelang=None,
                    theme=None, tone=None, toneabs=None):
        """Join a search phrase and the filters into one DOC query string.

        ``domain``, ``sourcecountry``, ``sourcelang`` and ``theme`` take a
        value or a list of values (ORed together). ``tone`` and ``toneabs``
        take a comparison such as ``'>5'`` or ``'<-5'``.
        """
        parts = [query.strip()] if query and query.strip() else []
        for name, value in (('domain', domain),
                            ('sourcecountry', sourcecountry),
                            ('sourcelang', sourcelang), ('theme', theme)):
            piece = _operator(name, value)
            if piece:
                parts.append(piece)
        for name, value in (('tone', tone), ('toneabs', toneabs)):
            if value is not None:
                parts.append('{}{}'.format(name, value))
        if not parts:
            raise ValueError('Give a search phrase or at least one filter.')
        return ' '.join(parts)

    def _params(self, query, mode, timespan, start, end, maxrecords, sort,
                smooth, **filters):
        mode = mode.lower()
        if mode not in MODES:
            raise ValueError('mode "{}" is not supported. Choose from {}.'
                             .format(mode, ', '.join(MODES)))
        if timespan and (start or end):
            raise ValueError('Use timespan, or start and end, not both.')
        params = {'query': self.build_query(query, **filters),
                  'mode': mode, 'format': 'json'}
        if timespan:
            params['timespan'] = timespan
        if start:
            params['startdatetime'] = _stamp(start)
        if end:
            params['enddatetime'] = _stamp(end)
        if maxrecords is not None:
            if mode != 'artlist':
                raise ValueError('maxrecords only applies to mode "artlist".')
            if not 1 <= int(maxrecords) <= MAX_RECORDS:
                raise ValueError('maxrecords must be between 1 and {}.'
                                 .format(MAX_RECORDS))
            params['maxrecords'] = int(maxrecords)
        if sort:
            params['sort'] = sort.lower()
        if smooth is not None:
            if mode not in TIMELINE_MODES:
                raise ValueError('smooth only applies to the timeline modes.')
            if not 1 <= int(smooth) <= MAX_SMOOTH:
                raise ValueError('smooth must be between 1 and {}.'
                                 .format(MAX_SMOOTH))
            params['timelinesmooth'] = int(smooth)
        return params

    # ---- talking to GDELT -------------------------------------------------

    def _get(self, params):
        last = ''
        for attempt in range(self.retries + 1):
            _THROTTLE.wait(self.min_interval, self._clock, self._sleep)
            try:
                r = self._session.get(DOC_URL, params=params,
                                      proxies=self.proxies,
                                      timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout) as err:
                last = '{}: {}'.format(type(err).__name__, err)
                self._sleep(min(5 * 2 ** attempt, 60))
                continue
            self.last_url = getattr(r, 'url', None)
            if r.status_code == 200:
                return r.text
            last = 'HTTP {}'.format(r.status_code)
            if r.status_code == 429 or r.status_code >= 500:
                retry_after = r.headers.get('Retry-After', '')
                pause = int(retry_after) if retry_after.isdigit() else 0
                self._sleep(min(max(pause, 5 * 2 ** attempt), 60))
                continue
            raise GdeltAPIError('GDELT DOC API answered {}: {}'.format(
                r.status_code, r.text[:200]))
        raise GdeltAPIError(
            'GDELT DOC API did not answer after {} tries ({}). It allows one '
            'request every 5 seconds and may be limiting this address; wait '
            'a minute and retry.'.format(self.retries + 1, last))

    # ---- reading the answer -----------------------------------------------

    @staticmethod
    def _load(text):
        text = (text or '').strip().lstrip('﻿')
        if not text:
            return {}
        try:
            # GDELT sometimes leaves raw control characters inside titles
            return json.loads(text, strict=False)
        except ValueError:
            raise GdeltAPIError('GDELT DOC API said: ' + text[:300])

    @staticmethod
    def _dates(series):
        return pd.to_datetime(series, format=DATE_FORMAT, utc=True,
                              errors='coerce')

    def _articles(self, data):
        frame = pd.DataFrame(data.get('articles', []))
        for col in ARTICLE_COLUMNS:
            if col not in frame.columns:
                frame[col] = pd.Series(dtype=object)
        frame = frame[ARTICLE_COLUMNS + [c for c in frame.columns
                                         if c not in ARTICLE_COLUMNS]]
        frame['seendate'] = self._dates(frame['seendate'])
        return frame

    def _timeline(self, data):
        rows = []
        for series in data.get('timeline', []):
            for point in series.get('data', []):
                row = {'date': point.get('date'),
                       'series': series.get('series')}
                row.update({k: v for k, v in point.items() if k != 'date'})
                rows.append(row)
        frame = pd.DataFrame(rows, columns=['date', 'series', 'value']
                             if not rows else None)
        frame['date'] = self._dates(frame['date'])
        return frame

    def _tonechart(self, data):
        return pd.DataFrame(data.get('tonechart', []),
                            columns=['bin', 'count', 'toparts']
                            if not data.get('tonechart') else None)

    # ---- the one method most people need -----------------------------------

    def search(self, query, mode='artlist', timespan=None, start=None,
               end=None, maxrecords=None, sort=None, smooth=None, **filters):
        """Run a DOC 2.0 search and return a DataFrame.

        Parameters
        ----------
        query : str
            Words and phrases, using GDELT's syntax: ``'"climate change"'``,
            ``'(clinton OR sanders)'``, ``'-sourcelang:spanish'``.
        mode : str, default 'artlist'
            ``artlist`` (one row per article), ``timelinevol`` (share of all
            coverage over time), ``timelinesourcecountry`` (the same, one
            series per country), ``tonechart`` (articles per tone bin), and
            ``timelinetone`` (average tone), ``timelinelang`` (one series per
            language) and the still-unchecked ``timelinevolraw``.
        timespan : str, optional
            How far back from now: ``'15min'``, ``'12h'``, ``'1d'``,
            ``'1w'``, ``'3m'``. GDELT searches the last three months;
            the default is the whole window.
        start, end : datetime or str, optional
            Exact search window instead of ``timespan``.
        maxrecords : int, optional
            1 to 250 articles (``artlist`` only; GDELT's default is 75).
        sort : str, optional
            For example ``'datedesc'``, ``'dateasc'``, ``'tonedesc'``.
        smooth : int, optional
            Moving-average window, 1 to 30 steps (timeline modes only).
        domain, sourcecountry, sourcelang, theme : str or list, optional
            Filters added to the query. See :meth:`build_query`.
        tone, toneabs : str, optional
            For example ``'>5'`` or ``'<-5'``.

        Returns
        -------
        DataFrame
            ``artlist``: url, url_mobile, title, seendate (UTC), socialimage,
            domain, language, sourcecountry.
            timeline modes: date (UTC), series, value (and ``norm`` for raw
            volume).
            ``tonechart``: bin, count, toparts.
        """
        params = self._params(query, mode, timespan, start, end, maxrecords,
                              sort, smooth, **filters)
        data = self._load(self._get(params))
        if params['mode'] == 'artlist':
            return self._articles(data)
        if params['mode'] == 'tonechart':
            return self._tonechart(data)
        return self._timeline(data)
