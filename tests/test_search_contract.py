"""The public contract of ``gdelt.gdelt().Search``.

These are the things people's scripts depend on: which columns come back, in
what order, with what extras, for which table and version. If one of these
fails, an existing user's code would have broken. Run against FakeGdelt, so
no network.
"""
import json

import pandas as pd
import pytest

import gdelt
from tests.conftest import ROWS_PER_FILE, schema

DAY = '2021 02 01'


def search(version=2, **kwargs):
    gd = gdelt.gdelt(version=version)
    kwargs.setdefault('table', 'events')
    return gd, gd.Search([DAY], **kwargs)


# ---- columns: the contract -------------------------------------------------

def test_events_v2_columns_are_schema_plus_cameo_description(server):
    _, df = search(2)
    expected = schema('events2')
    expected.insert(27, 'CAMEOCodeDescription')
    assert list(df.columns) == expected
    assert len(df.columns) == 62


def test_events_v1_columns(server):
    _, df = search(1)
    expected = schema('events1')
    expected.insert(27, 'CAMEOCodeDescription')
    assert list(df.columns) == expected


def test_mentions_columns(server):
    _, df = search(2, table='mentions')
    assert list(df.columns) == schema('mentions')


def test_gkg_v2_columns(server):
    _, df = search(2, table='gkg')
    assert list(df.columns) == schema('gkg2')


def test_gkg_v1_columns_come_from_the_header_row(server):
    gd = gdelt.gdelt(version=1)
    df = gd.Search(['2021 02 01'], table='gkg')
    assert list(df.columns) == schema('gkg1')
    assert len(df) == ROWS_PER_FILE  # header row is not data


# ---- the CAMEO description column ------------------------------------------

def test_cameo_descriptions_are_the_official_ones(server):
    _, df = search(2)
    by_code = dict(zip(df.EventCode, df.CAMEOCodeDescription))
    assert by_code['010'] == 'Make statement, not specified below'
    assert by_code['043'] == 'Host a visit'
    assert by_code['190'] == 'Use conventional military force, not ' \
                             'specified below'


def test_unknown_cameo_code_gets_the_old_placeholder_text(server):
    _, df = search(2)
    placeholder = df[df.EventCode == '999'].CAMEOCodeDescription.iloc[0]
    assert placeholder == 'No Description returned for CAMEO code 999'


def test_event_codes_keep_their_leading_zero(server):
    _, df = search(2)
    assert set(df.EventCode) >= {'010', '043', '036'}


# ---- shape of the result ---------------------------------------------------

def test_one_day_without_coverage_is_one_file(server):
    _, df = search(2)
    assert len(server.calls) == 1
    assert len(df) == ROWS_PER_FILE


def test_coverage_pulls_all_96_slices_in_order(server):
    _, df = search(2, coverage=True)
    assert len(server.calls) == 96 and len(set(server.calls)) == 96
    assert len(df) == 96 * ROWS_PER_FILE
    assert list(df.index) == list(range(len(df)))
    # threads fetch in any order; the result must still be in time order
    stamps = df.DATEADDED.astype(str).tolist()
    assert stamps == sorted(stamps)


def test_date_range_pulls_each_day(server):
    gd = gdelt.gdelt(version=2)
    gd.Search(['2021 02 01', '2021 02 03'], table='events')
    assert len(server.calls) == 3


def test_urls_are_https_and_end_with_the_right_suffix(server):
    search(2)
    search(2, table='mentions')
    search(2, table='gkg')
    search(2, translation=True)
    assert all(u.startswith('https://data.gdeltproject.org/gdeltv2/')
               for u in server.calls)
    suffixes = [u.split('/')[-1].split('.', 1)[1] for u in server.calls]
    assert suffixes == ['export.CSV.zip', 'mentions.CSV.zip', 'gkg.csv.zip',
                        'translation.export.CSV.zip']


def test_each_search_gets_its_own_query_time(server):
    gd = gdelt.gdelt(version=2)
    gd.Search([DAY], queryTime='first')
    assert gd.queryTime == 'first'
    gd.Search([DAY])
    assert gd.queryTime != 'first'


# ---- output formats --------------------------------------------------------

def test_default_output_is_a_dataframe_and_is_stored(server):
    gd, df = search(2)
    assert isinstance(df, pd.DataFrame) and gd.final is df


def test_json_output_is_a_list_of_records(server):
    _, out = search(2, output='json')
    records = json.loads(out)
    assert len(records) == ROWS_PER_FILE and 'EventCode' in records[0]


def test_csv_output_is_text_with_a_header(server):
    _, out = search(2, output='csv')
    assert out.splitlines()[0].startswith(',GLOBALEVENTID,SQLDATE')


def test_normcols_lowercases_and_strips_underscores(server):
    _, df = search(2, normcols=True)
    assert 'actiongeolat' in df.columns and 'ActionGeo_Lat' not in df.columns


def test_geodataframe_output(server):
    gpd = pytest.importorskip('geopandas')
    _, gdf = search(2, output='geodataframe')
    assert isinstance(gdf, gpd.GeoDataFrame)
    assert gdf.crs.to_epsg() == 4326
    assert gdf.geometry.x.iloc[0] == pytest.approx(20.5)
    assert gdf.geometry.y.iloc[0] == pytest.approx(10.5)
    assert 'actiongeolat' in gdf.columns


# ---- inputs that must keep failing clearly ---------------------------------

def test_bad_table_name(server):
    with pytest.raises(ValueError, match='not a valid table name'):
        gdelt.gdelt(version=2).Search([DAY], table='even')


def test_v1_has_no_mentions_table(server):
    with pytest.raises(ValueError, match='does not have the "mentions"'):
        gdelt.gdelt(version=1).Search([DAY], table='mentions')


def test_v1_has_no_translation(server):
    with pytest.raises(ValueError, match='translated table data'):
        gdelt.gdelt(version=1).Search([DAY], translation=True)


def test_future_date_is_refused(server):
    with pytest.raises(ValueError):
        gdelt.gdelt(version=2).Search(['2999 01 01'])


def test_v2_before_launch_is_refused(server):
    with pytest.raises(ValueError):
        gdelt.gdelt(version=2).Search(['2014 01 01'])


def test_proxies_must_be_a_dict():
    with pytest.raises(TypeError, match='must be a dictionary'):
        gdelt.gdelt(proxies='nope')


def test_errors_argument_is_checked(server):
    with pytest.raises(ValueError, match='errors must be'):
        gdelt.gdelt(version=2).Search([DAY], errors='ignore')
