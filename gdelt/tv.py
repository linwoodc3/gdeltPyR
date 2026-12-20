#!/usr/bin/python
# -*- coding: utf-8 -*-

# Author:
# Linwood Creekmore
# Email: valinvescap@gmail.com

"""GDELT's Television News NGram Dataset: what was *said* and what was
*shown on screen* across more than 100 channels in 150+ languages.

GDELT and the Internet Archive's TV News Archive transcribe every broadcast
three ways: speech (ASR, or the captions when there are any), machine
translated speech, and OCR of the on-screen text. Each is turned into
three-word phrases ("trigrams") counted in 10 minute blocks. No transcript
text is published, only the counts, so this is the dataset for tracing how
often a word was said or shown, on which channel, and when.

    >>> from gdelt import GdeltTV
    >>> tv = GdeltTV()
    >>> tv.inventory('2026-12-18', channels=['CNN', 'FOXNEWS']).head()
    >>> tv.mentions('tariffs', '2026-12-01', '2026-12-18',
    ...             channels=['CNN', 'FOXNEWS', 'MSNBC'], kind='speech')
    >>> tv.mentions('realDonaldTrump', '2026-12-01', '2026-12-18',
    ...             channels=['CNN'], kind='ocr')      # on-screen text

Announcement and file layout:
https://blog.gdeltproject.org/announcing-the-new-television-news-ngram-dataset-asr-translated-asr-ocr-trigrams/
"""

import csv
import datetime
import json
import re
import warnings
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pandas as pd
from dateutil.parser import parse

from gdelt.parallel import (DEFAULT_RETRIES, FAILED, MISSING,
                            GdeltDownloadError, _fetch_with)

BASE_URL = 'https://data.gdeltproject.org/gdeltv5/iatv/ngrams/'

# what the caller asks for -> the inventory field that holds the file url
KINDS = {'speech': 'ngramsSpeechNative',
         'translated': 'ngramsSpeechTranslated',
         'ocr': 'ngramsOCRNative'}

INVENTORY_COLUMNS = ['id', 'channel', 'program', 'title', 'start_utc',
                     'duration', 'speech_language', 'ocr_language',
                     'speech_url', 'translated_url', 'ocr_url', 'view_url']

MAX_WORDS = 3          # a trigram holds at most three words
MANY_FILES = 500       # warn before downloading more than this

_APOSTROPHE = re.compile(r"['\u2019\u2018`]")
_NOT_WORD = re.compile(r'[^\w\s]|_', re.UNICODE)
_SPACES = re.compile(r'\s+')


def normalize(text):
    """Lowercase, drop punctuation and collapse spaces, so ``"Hormuz."`` and
    ``"HORMUZ"`` match. GDELT's trigrams keep the original case and
    punctuation; speech is capitalized by a model and captions are in
    capitals, so matching only makes sense after this step. An apostrophe
    splits a word, so ``"Trump's"`` counts as a mention of ``"Trump"``."""
    text = _APOSTROPHE.sub(' ', text.casefold())
    return _SPACES.sub(' ', _NOT_WORD.sub('', text)).strip()


def _day(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return parse(str(value)).date()


def _top_language(langs):
    """The language that makes up most of the characters, or None."""
    if not langs:
        return None
    return max(langs, key=lambda x: x.get('chars', 0)).get('lang')


def _read_inventory(content):
    rows = []
    for line in content.decode('utf-8').splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _read_ngrams(content):
    return pd.read_csv(BytesIO(content), compression='gzip', sep='\t',
                       header=None, names=['offset_seconds', 'ngram', 'count'],
                       dtype={'ngram': str}, quoting=csv.QUOTE_NONE,
                       keep_default_na=False, on_bad_lines='skip',
                       encoding='utf-8', encoding_errors='replace')


class GdeltTV(object):
    """Read GDELT's Television News NGram Dataset into pandas.

    Parameters
    ----------
    proxies : dict, optional
        Passed to ``requests``.
    workers : int, default 8
        Files downloaded at once.
    retries : int, default 3
        Retries for timeouts, server errors and cut-off files.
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
        self.missing = []   # urls GDELT does not have
        self.failed = []    # (url, reason) that still failed after retries

    # ---- the daily inventory ------------------------------------------------

    def _inventory_rows(self, day):
        url = '{}{}.inventory.json'.format(self.base_url,
                                           day.strftime('%Y%m%d'))
        result = _fetch_with(url, _read_inventory, proxies=self.proxies,
                             retries=self.retries)
        if result.status == MISSING:
            self.missing.append(url)
            raise ValueError('GDELT has no TV ngram inventory for {}. The '
                             'newest day is published after it ends, and '
                             'a few days are missing.'.format(day))
        if result.status == FAILED:
            self.failed.append((url, result.reason))
            raise GdeltDownloadError(
                'Could not download the TV inventory for {}: {}'.format(
                    day, result.reason))
        return result.frame

    def inventory(self, date, channels=None):
        """One row per broadcast on ``date`` (UTC), with the urls of its
        ngram files.

        Returns a DataFrame with: id, channel, program, title, start_utc,
        duration (seconds), speech_language, ocr_language, speech_url,
        translated_url, ocr_url, view_url. A url is empty (NaN) when GDELT has
        no file of that kind for the broadcast. Raises ``ValueError`` if GDELT
        has no inventory for the day (the newest days and a few gaps).
        """
        day = _day(date)
        rows = self._inventory_rows(day)
        frame = pd.DataFrame([{
            'id': r.get('id'),
            'channel': r.get('chan'),
            'program': r.get('program') or None,
            'title': r.get('title'),
            'start_utc': r.get('timeStartUTC'),
            'duration': r.get('dur'),
            'speech_language': _top_language(r.get('langsSpeech')),
            'ocr_language': _top_language(r.get('langsOCR')),
            'speech_url': r.get('ngramsSpeechNative'),
            'translated_url': r.get('ngramsSpeechTranslated'),
            'ocr_url': r.get('ngramsOCRNative'),
            'view_url': r.get('URL'),
        } for r in rows], columns=INVENTORY_COLUMNS)
        frame['start_utc'] = pd.to_datetime(frame['start_utc'], utc=True,
                                            errors='coerce')
        if channels is not None:
            wanted = {c.upper() for c in ([channels] if isinstance(
                channels, str) else channels)}
            have = set(frame['channel'].str.upper())
            absent = sorted(wanted - have)
            if absent:
                warnings.warn(
                    'No broadcasts for channel(s) {} on {}. GDELT renames '
                    'channels now and then; tv.channels("{}") lists the '
                    'codes that exist.'.format(', '.join(absent), day, day))
            frame = frame[frame['channel'].str.upper().isin(wanted)]
            frame = frame.reset_index(drop=True)
        return frame

    def channels(self, date):
        """Channels with broadcasts on ``date``, with how many each."""
        counts = self.inventory(date).groupby('channel').size()
        return counts.sort_values(ascending=False).rename('broadcasts')

    # ---- the ngrams -----------------------------------------------------------

    @staticmethod
    def _phrases(query):
        """Normalized phrases from a string or list of strings."""
        items = [query] if isinstance(query, str) else list(query)
        if not items:
            raise ValueError('The query list is empty.')
        phrases = [normalize(q) for q in items]
        for original, phrase in zip(items, phrases):
            if not phrase:
                raise ValueError('The query "{}" has no words left after '
                                 'removing punctuation.'.format(original))
            if len(phrase.split()) > MAX_WORDS:
                raise ValueError(
                    'GDELT stores three-word phrases, so a query can have at '
                    'most {} words; "{}" has {}.'.format(
                        MAX_WORDS, original, len(phrase.split())))
        return phrases

    @staticmethod
    def _starts_with(normalized, phrase):
        """True where the phrase begins the trigram. Every mention of a
        phrase begins exactly one trigram, so summing these counts gives
        the number of mentions without double counting."""
        return (normalized == phrase) | normalized.str.startswith(phrase + ' ')

    def ngrams(self, date, channels=None, ids=None, kind='speech',
               query=None, errors='warn'):
        """The trigram counts for a day's broadcasts.

        Parameters
        ----------
        date : str, date or datetime
            The UTC day.
        channels : str or list, optional
            For example ``['CNN', 'FOXNEWS']``. Required unless ``ids`` is
            given: a whole day is thousands of files.
        ids : list, optional
            Specific broadcast ids from :meth:`inventory`.
        kind : {'speech', 'translated', 'ocr'}
            Spoken words, machine-translated spoken words, or on-screen text.
        query : str or list, optional
            Keep only trigrams that *start with* these words or phrases
            (up to three words), matched after :func:`normalize`. Leave it
            out for every trigram.
        errors : {'warn', 'raise'}
            What to do about files that could not be downloaded.

        Returns
        -------
        DataFrame
            id, channel, start_utc (of the 10 minute block), offset_seconds,
            ngram (as published), count.
        """
        if kind not in KINDS:
            raise ValueError('kind must be one of {}, not "{}".'.format(
                ', '.join(KINDS), kind))
        if errors not in ('warn', 'raise'):
            raise ValueError('errors must be "warn" or "raise".')
        if channels is None and ids is None:
            raise ValueError('Name the channels (for example '
                             'channels=["CNN"]) or the broadcast ids; a '
                             'whole day is thousands of files. '
                             'tv.channels(date) lists what exists.')
        phrases = self._phrases(query) if query is not None else None
        inv = self.inventory(date, channels=channels)
        if ids is not None:
            inv = inv[inv['id'].isin(set(ids))]
        return self._ngrams(inv, kind, phrases, errors)

    def _ngrams(self, inv, kind, phrases, errors):
        column = {'speech': 'speech_url', 'translated': 'translated_url',
                  'ocr': 'ocr_url'}[kind]
        todo = inv[inv[column].notnull()]
        if len(todo) > MANY_FILES:
            warnings.warn('This will download {} files. Narrow the channels '
                          'if that is more than you need.'.format(len(todo)))

        def one(job):
            result = _fetch_with(job.url, _read_ngrams, proxies=self.proxies,
                                 retries=self.retries)
            frame = result.frame
            if frame is not None and phrases is not None and len(frame):
                normalized = frame['ngram'].map(normalize)
                keep = pd.Series(False, index=frame.index)
                for phrase in phrases:
                    keep |= self._starts_with(normalized, phrase)
                frame = frame[keep]
            return job, result, frame

        jobs = [_Job(r.id, r.channel, r.start_utc, getattr(r, column))
                for r in todo.itertuples()]
        with ThreadPoolExecutor(max_workers=max(1, self.workers)) as pool:
            done = list(pool.map(one, jobs))

        parts = []
        for job, result, frame in done:
            if result.status == MISSING:
                self.missing.append(job.url)
            elif result.status == FAILED:
                self.failed.append((job.url, result.reason))
            if frame is not None and len(frame):
                frame = frame.assign(id=job.id, channel=job.channel,
                                     start_utc=job.start + pd.to_timedelta(
                                         frame['offset_seconds'], unit='s'))
                parts.append(frame)
        self._report(errors, len(done))

        columns = ['id', 'channel', 'start_utc', 'offset_seconds', 'ngram',
                   'count']
        if not parts:
            return pd.DataFrame(columns=columns)
        return pd.concat(parts, ignore_index=True)[columns]

    def _report(self, errors, total):
        if self.failed and errors == 'raise':
            raise GdeltDownloadError(
                '{} of {} ngram files could not be downloaded. First '
                'failure: {} ({}).'.format(len(self.failed), total,
                                           self.failed[0][0],
                                           self.failed[0][1]))
        for url, reason in self.failed[:10]:
            warnings.warn('GDELT did not return {} ({})'.format(url, reason))
        if len(self.failed) > 10:
            warnings.warn('{} ngram files did not arrive; see tv.failed.'
                          .format(len(self.failed)))

    # ---- the question most people have -------------------------------------

    def mentions(self, query, start, end=None, channels=None, kind='speech',
                 errors='warn', freq='D'):
        """How often a word or phrase was said or shown, per channel per day
        (or per hour with ``freq='H'``).

        Parameters
        ----------
        query : str or list
            Up to three words each; several phrases are added together.
        start, end : date-like
            First and last UTC day, inclusive. ``end`` defaults to ``start``.
        channels : str or list
            Required.
        kind : {'speech', 'translated', 'ocr'}
        freq : {'D', 'H'}, default 'D'
            One row per channel per UTC day, or per UTC hour. The files hold
            counts per 10 minute block, so an hour is the finest useful step.

        Returns
        -------
        DataFrame
            date, channel, mentions, broadcasts, airtime_seconds. Divide
            ``mentions`` by ``airtime_seconds`` to compare channels that
            broadcast different amounts. Days GDELT does not have are listed
            in ``tv.missing`` and left out.

            With ``freq='H'`` the first column is ``hour`` (UTC), a broadcast's
            airtime is split across the hours it overlaps (at most 3600 seconds
            per channel-hour), and only hours with airtime appear. Broadcasts are filed under the day they start, so
            the first hour of the first day misses any broadcast that began the
            evening before.
        """
        if freq not in ('D', 'H'):
            raise ValueError("freq must be 'D' or 'H'.")
        if channels is None:
            raise ValueError('Name the channels, for example '
                             'channels=["CNN", "FOXNEWS"].')
        first = _day(start)
        last = _day(end) if end is not None else first
        if last < first:
            raise ValueError('end is before start.')
        phrases = self._phrases(query)
        out = []
        day = first
        while day <= last:
            try:
                inv = self.inventory(day, channels=channels)
            except ValueError:
                day += datetime.timedelta(days=1)
                continue
            found = self._ngrams(inv, kind, phrases, errors)
            if freq == 'H':
                out.append(_hourly(inv, found))
                day += datetime.timedelta(days=1)
                continue
            per = found.groupby('channel')['count'].sum()
            air = inv.groupby('channel').agg(
                broadcasts=('id', 'size'), airtime_seconds=('duration', 'sum'))
            air['mentions'] = per.reindex(air.index, fill_value=0).astype(int)
            air = air.reset_index()
            air.insert(0, 'date', pd.Timestamp(day))
            out.append(air[['date', 'channel', 'mentions', 'broadcasts',
                            'airtime_seconds']])
            day += datetime.timedelta(days=1)
        first_column = 'hour' if freq == 'H' else 'date'
        if not out:
            return pd.DataFrame(columns=[first_column, 'channel', 'mentions',
                                         'broadcasts', 'airtime_seconds'])
        frame = pd.concat(out, ignore_index=True)
        if freq == 'H':
            # a broadcast that runs past midnight adds to the next day's hours
            frame = frame.groupby(['hour', 'channel'], as_index=False).sum()
            # consecutive recordings overlap by about a minute: an hour of
            # one channel cannot hold more than an hour of airtime
            frame['airtime_seconds'] = frame['airtime_seconds'].clip(upper=3600)
            stop = pd.Timestamp(last + datetime.timedelta(days=1), tz='UTC')
            frame = frame[frame['hour'] < stop].reset_index(drop=True)
        return frame


def _hourly(inv, found):
    """Mentions, broadcasts and airtime per channel per UTC hour for one day's
    inventory ``inv`` and its matching ngram rows ``found``."""
    one_hour = datetime.timedelta(hours=1)
    rows = []
    for r in inv.itertuples():
        begin = pd.Timestamp(r.start_utc)
        if begin.tzinfo is None:
            begin = begin.tz_localize('UTC')
        finish = begin + datetime.timedelta(seconds=float(r.duration))
        hour = begin.floor('h')
        while hour < finish:
            overlap = min(finish, hour + one_hour) - max(begin, hour)
            if overlap > datetime.timedelta(0):
                rows.append((hour, r.channel, 1, overlap.total_seconds()))
            hour += one_hour
    air = pd.DataFrame(rows, columns=['hour', 'channel', 'broadcasts',
                                      'airtime_seconds'])
    air = air.groupby(['hour', 'channel'], as_index=False).sum()
    if len(found):
        per = found.assign(hour=found['start_utc'].dt.floor('h')) \
            .groupby(['hour', 'channel'])['count'].sum()
        air['mentions'] = per.reindex(
            pd.MultiIndex.from_frame(air[['hour', 'channel']]),
            fill_value=0).to_numpy().astype(int)
    else:
        air['mentions'] = 0
    return air[['hour', 'channel', 'mentions', 'broadcasts',
                'airtime_seconds']]


class _Job(object):
    __slots__ = ('id', 'channel', 'start', 'url')

    def __init__(self, id, channel, start, url):
        self.id, self.channel, self.start, self.url = id, channel, start, url
