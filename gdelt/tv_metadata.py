#!/usr/bin/python
# -*- coding: utf-8 -*-

"""Who is behind a GDELT TV channel code: name, country, language, owner,
website, a short description, and how State Media Monitor (SMM) classifies the
organization that runs it. Everything ships in the package, so nothing here uses the network.

    >>> from gdelt import GdeltTV, tv_metadata
    >>> tv_metadata.search('taiwan')
    >>> tv_metadata.channel_info('IRINN')['identity_periods']
    >>> m = GdeltTV().mentions('tariffs', '2026-12-17', channels=['CNN', 'RT'])
    >>> tv_metadata.annotate(m)      # adds language, owner, editorial line ...

Links between channels and SMM organizations are matches on name and country,
not verified ownership. SMM rates organizations, not channels. A channel with
no SMM link is unrated, not independent. Sources and licenses are in
``gdelt/data/tv/NOTICE.txt``.
"""

import os

import pandas as pd

from gdelt.helpers import DATA_DIR

TV_DIR = os.path.join(DATA_DIR, 'tv')
TABLES = ('channels', 'smm_candidates', 'editorial_candidates',
          'identity_periods', 'evidence', 'organizations')
FIRST_YEAR, LATEST_YEAR = 2022, 2026        # SMM assessment cycles

_DATES = ('documented_start', 'documented_end', 'start', 'end')
_NUMBERS = ('assessment_year', 'smm_candidate_count')
_FLAGS = ('open_ended_inventory', 'contested',
          'historical_relationship_verified',
          'historical_channel_relationship_verified')
_PROFILE = ('source_name', 'source_location', 'language', 'owner', 'website',
            'description')
_RATING = ('smm_entity', 'classification', 'editorial_line')
_cache = {}


def _load(table):
    if table not in TABLES:
        raise ValueError('Unknown table "{}". Choose from {}.'.format(
            table, ', '.join(TABLES)))
    if table not in _cache:
        frame = pd.read_csv(os.path.join(TV_DIR, table + '.csv'), dtype=str,
                            keep_default_na=False, na_values=[''],
                            encoding='utf-8')
        for column in frame.columns.intersection(_DATES):
            frame[column] = pd.to_datetime(frame[column], format='%Y-%m-%d')
        for column in frame.columns.intersection(_NUMBERS):
            frame[column] = frame[column].astype(int)
        for column in frame.columns.intersection(_FLAGS):
            frame[column] = frame[column] == 'True'
        _cache[table] = frame
    return _cache[table].copy()


def pull(table='channels', **filters):
    """A bundled table as a DataFrame.

    Parameters
    ----------
    table : str
        One of ``TABLES``.
    **filters
        ``column=value`` or ``column=[values]``. Text ignores case.

    >>> pull('editorial_candidates', assessment_year=2026, classification='SC')
    """
    frame = _load(table)
    for column, wanted in filters.items():
        if column not in frame.columns:
            raise ValueError('No column "{}" in {}.'.format(column, table))
        if isinstance(wanted, str) or not hasattr(wanted, '__iter__'):
            wanted = [wanted]
        values = frame[column]
        if column in _DATES:
            keep = values.isin([pd.Timestamp(w) for w in wanted])
        elif column in _NUMBERS or column in _FLAGS:
            keep = values.isin(list(wanted))
        else:
            keep = values.str.casefold().isin(
                {str(w).casefold() for w in wanted})
        frame = frame[keep]
    return frame.reset_index(drop=True)


def search(query, table='channels'):
    """Rows where any text field contains ``query``, ignoring case."""
    frame = _load(table)
    needle = str(query).casefold()
    hit = pd.Series(False, index=frame.index)
    for column in frame.columns.difference(_DATES + _NUMBERS + _FLAGS):
        hit |= frame[column].fillna('').str.casefold().str.contains(
            needle, regex=False)
    return frame[hit].reset_index(drop=True)


def channel_info(code):
    """Every row about one channel, as a dict of DataFrames by table."""
    if pull(channel_code=code).empty:
        raise ValueError('No channel "{}" in the catalog. Try '
                         'tv_metadata.search().'.format(code))
    return {t: pull(t, channel_code=code) for t in TABLES
            if t != 'organizations'}


def channels_on(date):
    """Channels whose inventory window covers ``date``.

    A window is not proof of a broadcast; ``GdeltTV().channels(date)`` lists
    what GDELT really has. If a code carried another broadcaster that day, the
    row has that broadcaster's name and description, and its other profile and
    SMM fields are empty.
    """
    day = pd.Timestamp(date)
    if day.tzinfo is not None:
        day = day.tz_convert('UTC').tz_localize(None)
    day = day.normalize()
    frame, periods = _load('channels'), _load('identity_periods')

    def covers(start, end):
        return (start <= day) & (end.isna() | (day <= end))

    keep = covers(frame['documented_start'], frame['documented_end'])
    for p in periods[covers(periods['start'], periods['end'])].itertuples():
        row = frame['channel_code'] == p.channel_code
        keep |= row
        if (frame.loc[row, 'source_name'] != p.source_name).all():
            blank = frame.columns.difference(
                ['channel_code', 'record_type', 'smm_candidate_count',
                 'open_ended_inventory', 'inventory_url',
                 'inventory_snapshot'])
            frame.loc[row, blank] = None
            frame.loc[row, 'smm_candidate_count'] = 0
            frame.loc[row, 'open_ended_inventory'] = pd.isna(p.end)
            frame.loc[row, 'source_name'] = p.source_name
            frame.loc[row, 'description'] = p.description
            frame.loc[row, 'documented_start'] = p.start
            frame.loc[row, 'documented_end'] = p.end
            frame.loc[row, 'review_flags'] = 'code_used_by_another_broadcaster'
    return frame[keep].reset_index(drop=True)


def _ratings():
    """One row per channel and year. Rival operators are kept only where they
    agree, so a disagreement comes out empty, never as a coin toss."""
    links = _load('editorial_candidates').merge(
        _load('organizations')[['smm_id', 'entity']], on='smm_id')

    def agreed(values):
        found = values.dropna().unique()
        return found[0] if len(found) == 1 else None

    return links.groupby(['channel_code', 'assessment_year']).agg(
        smm_entity=('entity', lambda v: '; '.join(dict.fromkeys(v))),
        classification=('classification', agreed),
        editorial_line=('editorial_line', agreed)).reset_index()


def annotate(frame, channel='channel', date=None, year=None):
    """Add channel metadata to any table with a channel column.

    Parameters
    ----------
    frame : DataFrame
        For example the result of ``GdeltTV().mentions(...)``.
    channel : str
        The column with GDELT channel codes.
    date : str, optional
        The column with dates. By default ``date``, ``hour`` or ``start_utc``,
        whichever exists.
    year : int, optional
        Use this SMM assessment year for every row. By default each row gets
        the rating for its own year, or the latest year if there are no dates.

    Returns
    -------
    DataFrame
        The same rows in the same order plus source_name, source_location,
        language, owner, website, description, smm_entity,
        classification and editorial_line. SMM covers 2022 to 2026; other years are empty. A
        code that carried another broadcaster on a date gets that
        broadcaster's name and description and nothing else.
    """
    if channel not in frame.columns:
        raise ValueError('No column "{}"; pass channel="...".'.format(channel))
    clash = [c for c in _PROFILE + _RATING if c in frame.columns]
    if clash:
        raise ValueError('The table already has {}. Rename or drop first.'
                         .format(', '.join(clash)))
    if year is not None and not FIRST_YEAR <= year <= LATEST_YEAR:
        raise ValueError('SMM has ratings for {} to {}, not {}.'.format(
            FIRST_YEAR, LATEST_YEAR, year))
    if date is None:
        date = next((c for c in ('date', 'hour', 'start_utc')
                     if c in frame.columns), None)
    elif date not in frame.columns:
        raise ValueError('No column "{}".'.format(date))

    keys = pd.DataFrame({'channel_code':
                         frame[channel].astype(str).str.upper().to_numpy()})
    if date is not None:
        days = pd.to_datetime(frame[date], utc=True).dt.tz_localize(None)
        keys['day'] = days.dt.normalize().to_numpy()
    if year is not None or date is None:
        keys['assessment_year'] = year or LATEST_YEAR
    else:
        keys['assessment_year'] = keys['day'].dt.year.fillna(0).astype(int)

    added = keys.merge(_load('channels')[['channel_code'] + list(_PROFILE)],
                       on='channel_code', how='left')
    added = added.merge(_ratings(), on=['channel_code', 'assessment_year'],
                        how='left')
    if date is not None:
        for p in _load('identity_periods').itertuples():
            usual = _load('channels').set_index(
                'channel_code')['source_name'][p.channel_code]
            if p.source_name == usual:
                continue
            end = p.end if pd.notna(p.end) else pd.Timestamp.max
            hit = ((keys['channel_code'] == p.channel_code)
                   & (keys['day'] >= p.start) & (keys['day'] <= end))
            added.loc[hit, list(_PROFILE + _RATING)] = None
            added.loc[hit, 'source_name'] = p.source_name
            added.loc[hit, 'description'] = p.description
    out = frame.copy()
    for column in _PROFILE + _RATING:
        out[column] = added[column].to_numpy()
    return out
