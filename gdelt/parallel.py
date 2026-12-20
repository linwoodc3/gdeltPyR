#!/usr/bin/python
# -*- coding: utf-8 -*-

# Author:
# Linwood Creekmore
# Email: valinvescap@gmail.com

"""Download GDELT files: one connection pool, retries, and a clear record of
what was missing versus what failed.

GDELT really does have gaps (a 15 minute file that was never published
answers 404). That is different from a timeout or a server error, which
a retry usually fixes. The worker keeps the two apart so callers can tell a
gap in GDELT from a gap in their download.
"""

import csv
import re
import threading
import time
import warnings
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pandas as pd
import requests
from requests.adapters import HTTPAdapter

# connect timeout, read timeout (seconds). The old fixed 5 seconds cut off
# slow links and large GKG files.
DEFAULT_TIMEOUT = (10, 90)
DEFAULT_RETRIES = 3
DEFAULT_BACKOFF = 1.0
MAX_WORKERS = 16
RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}

OK, MISSING, FAILED = 'ok', 'missing', 'failed'

_local = threading.local()


class GdeltDownloadError(RuntimeError):
    """Raised when ``errors='raise'`` and some files could not be downloaded."""


class DownloadResult(object):
    """Outcome of one file download."""

    __slots__ = ('url', 'frame', 'status', 'reason')

    def __init__(self, url, frame=None, status=OK, reason=''):
        self.url = url
        self.frame = frame
        self.status = status
        self.reason = reason

    def __repr__(self):  # pragma: no cover
        return 'DownloadResult({!r}, {}, {!r})'.format(
            self.url, self.status, self.reason)


def _stamp(url):
    """The date-time part of a GDELT file name, for messages."""
    found = re.search('[0-9]{4,18}', url)
    return found.group() if found else url


def _session():
    """One requests Session per thread so connections are reused."""
    session = getattr(_local, 'session', None)
    if session is None:
        session = requests.Session()
        adapter = HTTPAdapter(pool_connections=4, pool_maxsize=4)
        session.mount('http://', adapter)
        session.mount('https://', adapter)
        _local.session = session
    return session


# Visual GKG: every field but the last. RawJSON is the full Cloud Vision
# answer, around 30 MB per file, and everything useful in it is already in
# the other columns.
VGKG_KEEP = list(range(11))


def _read_frame(content, table):
    """Parse one zipped (or, for vgkg, gzipped) GDELT tab-separated file into
    a DataFrame."""
    buffer = BytesIO(content)
    if table == 'vgkg':
        return pd.read_csv(buffer, compression='gzip', sep='\t', header=None,
                           usecols=VGKG_KEEP, quoting=csv.QUOTE_NONE,
                           on_bad_lines='skip', low_memory=False,
                           encoding='utf-8', encoding_errors='replace')
    if table == 'events':
        return pd.read_csv(buffer, compression='zip', sep='\t', header=None,
                           on_bad_lines='skip',
                           dtype={26: 'str', 27: 'str', 28: 'str'})
    return pd.read_csv(buffer, compression='zip', sep='\t', header=None,
                       on_bad_lines='skip', low_memory=False)


def _fetch_with(url, parse, proxies=None, session=None,
                retries=DEFAULT_RETRIES, backoff=DEFAULT_BACKOFF,
                timeout=DEFAULT_TIMEOUT):
    """Download ``url`` and turn the bytes into a result with ``parse``.

    ``parse`` takes the response bytes and returns the parsed object (it
    comes back as ``result.frame``). It should raise when the bytes are
    damaged; a damaged download is retried like a timeout.

    Returns a DownloadResult whose status is ``ok``, ``missing`` (GDELT has
    no such file, or it is empty) or ``failed`` (still broken after
    ``retries`` retries). Never raises for network or parse problems.
    """
    session = session or _session()
    reason = ''
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(backoff * (2 ** (attempt - 1)))
        try:
            r = session.get(url, proxies=proxies, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout,
                requests.exceptions.ChunkedEncodingError) as err:
            reason = '{}: {}'.format(type(err).__name__, err)
            continue

        if r.status_code == 404:
            return DownloadResult(url, status=MISSING,
                                  reason='GDELT has no file at this url (404)')
        if r.status_code in RETRY_STATUS:
            reason = 'HTTP {}'.format(r.status_code)
            retry_after = r.headers.get('Retry-After', '')
            if retry_after.isdigit():
                time.sleep(min(int(retry_after), 30))
            continue
        if r.status_code != 200:
            return DownloadResult(url, status=FAILED,
                                  reason='HTTP {}'.format(r.status_code))

        try:
            return DownloadResult(url, frame=parse(r.content))
        except pd.errors.EmptyDataError:
            return DownloadResult(url, status=MISSING,
                                  reason='GDELT returned an empty file')
        except (zipfile.BadZipFile, EOFError, OSError, ValueError) as err:
            # a cut-off download looks like a bad zip or gzip; try again
            reason = 'unreadable file ({}: {})'.format(type(err).__name__, err)
            continue

    return DownloadResult(url, status=FAILED, reason=reason)


def _fetch(url, table=None, proxies=None, session=None,
           retries=DEFAULT_RETRIES, backoff=DEFAULT_BACKOFF,
           timeout=DEFAULT_TIMEOUT):
    """Download and parse one zipped GDELT table file."""
    return _fetch_with(url, lambda content: _read_frame(content, table),
                       proxies=proxies, session=session, retries=retries,
                       backoff=backoff, timeout=timeout)


def _fetch_many(urls, table=None, proxies=None, workers=None,
                retries=DEFAULT_RETRIES, backoff=DEFAULT_BACKOFF,
                timeout=DEFAULT_TIMEOUT):
    """Download many files at once. Results come back in the order of
    ``urls``."""
    if isinstance(urls, str):
        urls = [urls]
    urls = list(urls)
    workers = max(1, min(workers or MAX_WORKERS, MAX_WORKERS, len(urls)))

    def one(url):
        return _fetch(url, table=table, proxies=proxies, retries=retries,
                      backoff=backoff, timeout=timeout)

    if workers == 1:
        return [one(u) for u in urls]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, urls))


def _mp_worker(url, table=None, proxies=None):
    """Download one url and return a DataFrame, or None (with a warning) when
    GDELT has no data. Kept for code that calls it directly; ``Search`` uses
    ``_fetch_many``."""
    result = _fetch(url, table=table, proxies=proxies)
    if result.frame is None:
        warnings.warn("GDELT did not return data for date time "
                      "{0}".format(_stamp(url)))
    return result.frame
