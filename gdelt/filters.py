#!/usr/bin/python
# -*- coding: utf-8 -*-
"""Places mentioned in GKG articles: one row per place, filtered by type.

The first version of this idea, the location types and the filter-by-type
approach, was written by Jan Tschada (gisfromscratch) in pull request #62 for
issue #61. This version works on whole columns at once and reads the 2.0
``V2Locations`` field as well.

>>> import gdelt
>>> from gdelt.filters import explode_locations, filter_locations
>>> gkg = gdelt.gdelt(version=2).Search('2026 Dec 15 12:00:00', table='gkg')
>>> places = explode_locations(gkg)
>>> filter_locations(places, types='world_city').name.value_counts().head()

GDELT writes each place as ``Type#Name#Country#Admin1#...`` and separates places
with ``;``. Three layouts exist, and this module reads all of them:

* 1.0 ``LOCATIONS`` and 2.0 ``Locations``: Type, Name, Country, Admin1, Lat,
  Lon, FeatureID.
* 2.0 ``V2Locations``: Type, Name, Country, Admin1, Admin2, Lat, Lon,
  FeatureID, CharOffset. It lists more places per article and says where in
  the text each one appears.

Place types, from GDELT's codebook: 1 country, 2 US state, 3 US city,
4 world city, 5 world state.
"""

from enum import IntEnum

import pandas as pd

__all__ = ['location_type', 'explode_locations', 'filter_locations',
           'filter_by_types']


class location_type(IntEnum):
    """The place types GDELT uses."""
    UNKNOWN = 0
    COUNTRY = 1
    USSTATE = 2
    USCITY = 3
    WORLDCITY = 4
    WORLDSTATE = 5


# names accepted by filter_locations, and written to the ``type`` column
_NAMES = {
    location_type.UNKNOWN: 'unknown',
    location_type.COUNTRY: 'country',
    location_type.USSTATE: 'us_state',
    location_type.USCITY: 'us_city',
    location_type.WORLDCITY: 'world_city',
    location_type.WORLDSTATE: 'world_state',
}
_BY_NAME = {name: kind for kind, name in _NAMES.items()}
_BY_NAME.update({kind.name.casefold(): kind for kind in location_type})

V1_FIELDS = ['type_id', 'name', 'country_code', 'admin1_code', 'lat', 'lon',
             'feature_id']
V2_FIELDS = ['type_id', 'name', 'country_code', 'admin1_code', 'admin2_code',
             'lat', 'lon', 'feature_id', 'char_offset']
OUTPUT = ['type', 'type_id', 'name', 'country_code', 'admin1_code',
          'admin2_code', 'lat', 'lon', 'feature_id', 'char_offset']
CARRY = ('GKGRECORDID', 'DATE', 'DocumentIdentifier')


def _find(frame, column):
    """The column that holds locations, and its name as written."""
    names = {str(c).casefold(): c for c in frame.columns}
    if column is not None:
        if column not in frame.columns and str(column).casefold() not in names:
            raise KeyError('No column named {!r}.'.format(column))
        return column if column in frame.columns else names[str(column).casefold()]
    for wanted in ('v2locations', 'locations'):
        if wanted in names:
            return names[wanted]
    raise KeyError('This frame has no locations column. Pull the GKG table '
                   '(table="gkg"), or name the column with column=.')


def explode_locations(gkg, column=None, keep=None):
    """One row per place mentioned, from a GKG frame.

    Parameters
    ----------
    gkg : DataFrame
        From ``gdelt.gdelt(...).Search(..., table='gkg')``.
    column : str, optional
        The locations column. By default ``V2Locations`` when present
        (richer: more places, plus the text position), otherwise
        ``Locations``/``LOCATIONS``. Case is ignored, so ``normcols=True``
        frames work.
    keep : list, optional
        Article columns to copy onto each place. Defaults to the record id,
        date and url when they exist.

    Returns
    -------
    DataFrame
        type ('country', 'us_state', 'us_city', 'world_city', 'world_state' or
        'unknown'), type_id, name, country_code, admin1_code, admin2_code
        (2.0 ``V2Locations`` only), lat, lon, feature_id, char_offset
        (``V2Locations`` only), plus the ``keep`` columns. The index is the
        article's index, repeated once per place, so you can join back.
        ``frame.attrs['skipped']`` counts places with an unexpected number of
        fields, which are left out.
    """
    source = _find(gkg, column)
    if keep is None:
        lookup = {str(c).casefold(): c for c in gkg.columns}
        keep = [lookup[c.casefold()] for c in CARRY if c.casefold() in lookup]
    # work by position, so a repeated index cannot mix articles up
    packed = pd.Series(gkg[source].to_numpy(), index=range(len(gkg)))
    places = packed.dropna().astype(str).str.split(';').explode()
    places = places[places.str.len() > 0]
    counts = places.str.count('#') + 1
    parts = []
    for width, fields in ((7, V1_FIELDS), (9, V2_FIELDS)):
        chosen = places[counts == width]
        if len(chosen):
            part = chosen.str.split('#', expand=True)
            part.columns = fields
            parts.append(part)
    out = pd.concat(parts).sort_index(kind='stable') if parts \
        else pd.DataFrame(columns=V2_FIELDS)
    for name in OUTPUT:
        if name not in out.columns and name != 'type':
            out[name] = None
    out['type_id'] = pd.to_numeric(out['type_id'], errors='coerce') \
        .fillna(0).astype(int)
    known = {int(kind): label for kind, label in _NAMES.items()}
    out['type'] = out['type_id'].map(known).fillna('unknown')
    for number in ('lat', 'lon', 'char_offset'):
        out[number] = pd.to_numeric(out[number], errors='coerce')
    for text in ('country_code', 'admin1_code', 'admin2_code', 'feature_id'):
        out[text] = out[text].mask(out[text] == '')
    positions = out.index.to_numpy().astype(int)
    out = out[OUTPUT].copy()
    for name in keep:
        out[name] = gkg[name].to_numpy()[positions]
    out.index = gkg.index[positions]
    out.attrs['skipped'] = int((~counts.isin([7, 9])).sum())
    return out


def _wanted(types):
    """Turn names, numbers or location_type members into a set of type ids."""
    if types is None:
        return None
    if isinstance(types, (str, int)):
        types = [types]
    ids = set()
    for kind in types:
        if isinstance(kind, str):
            key = kind.casefold().replace(' ', '_')
            if key not in _BY_NAME:
                raise ValueError('Unknown location type {!r}. Use one of: '
                                 '{}.'.format(kind, ', '.join(
                                     n for n in _NAMES.values())))
            ids.add(int(_BY_NAME[key]))
        else:
            ids.add(int(location_type(int(kind))))
    return ids


def filter_locations(places, types=None, country=None):
    """Keep places of some types and/or countries.

    Parameters
    ----------
    places : DataFrame
        From :func:`explode_locations`.
    types : str, int, location_type or list of them, optional
        For example ``'country'``, ``['us_state', 'us_city']`` or
        ``location_type.WORLDCITY``.
    country : str or list, optional
        GDELT's two-letter country codes (FIPS), such as ``'US'`` or
        ``['UP', 'RS']``.
    """
    keep = pd.Series(True, index=places.index)
    ids = _wanted(types)
    if ids is not None:
        keep &= places['type_id'].isin(ids)
    if country is not None:
        codes = [country] if isinstance(country, str) else list(country)
        keep &= places['country_code'].isin([c.upper() for c in codes])
    return places[keep.to_numpy()]


def filter_by_types(gkg, types, column=None):
    """The articles (rows of ``gkg``) that mention at least one place of these
    types. Use :func:`explode_locations` when you need the places themselves."""
    places = filter_locations(explode_locations(gkg, column, keep=[]), types)
    return gkg[gkg.index.isin(places.index)]
