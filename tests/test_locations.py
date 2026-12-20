"""Places in GKG articles (issue #61; first written by Jan Tschada, PR #62)."""
import pandas as pd
import pytest

import gdelt
from gdelt.filters import (explode_locations, filter_by_types,
                           filter_locations, location_type)

V1 = ('1#United States#US#US#39.828175#-98.5795#US;'
      '3#Washington, Washington, United States#US#USDC#38.8951#-77.0364#531871;'
      '4#Kyiv, Kyyiv, Ukraine#UP#UP12#50.4333#30.5167#-1044367')
V2 = ('1#American#US#US##39.828175#-98.5795#US#270;'
      '2#Texas, United States#US#USTX##31.106#-97.6475#TX#1404;'
      '5#Crimea, Ukraine (general), Ukraine#UP#UP11##45.3#34.4#UP11#88')


def frame(**columns):
    n = len(next(iter(columns.values())))
    base = {'GKGRECORDID': ['r%d' % i for i in range(n)],
            'DATE': [20261215120000] * n,
            'DocumentIdentifier': ['http://x/%d' % i for i in range(n)]}
    base.update(columns)
    return pd.DataFrame(base)


def test_the_v2_layout_is_read_with_admin2_and_text_position():
    p = explode_locations(frame(V2Locations=[V2]))
    assert list(p['type']) == ['country', 'us_state', 'world_state']
    assert list(p['name'])[1] == 'Texas, United States'
    assert list(p['char_offset']) == [270, 1404, 88]
    assert p['admin2_code'].isna().all()            # empty in the file
    assert list(p['lat'].round(3)) == [39.828, 31.106, 45.3]
    assert p.attrs['skipped'] == 0


def test_the_legacy_seven_field_layout_is_read_too():
    p = explode_locations(frame(Locations=[V1]))
    assert list(p['type_id']) == [1, 3, 4]
    assert list(p['type']) == ['country', 'us_city', 'world_city']
    assert list(p['feature_id']) == ['US', '531871', '-1044367']
    assert p['char_offset'].isna().all() and p['admin2_code'].isna().all()


def test_the_1_0_column_name_works_and_case_is_ignored():
    assert len(explode_locations(frame(LOCATIONS=[V1]))) == 3
    assert len(explode_locations(frame(v2locations=[V2]))) == 3     # normcols


def test_v2_is_preferred_when_both_columns_exist():
    p = explode_locations(frame(Locations=[V1], V2Locations=[V2]))
    assert 'char_offset' in p and p['char_offset'].notna().all()


def test_a_named_column_overrides_the_default():
    p = explode_locations(frame(Locations=[V1], V2Locations=[V2]),
                          column='Locations')
    assert p['char_offset'].isna().all()
    with pytest.raises(KeyError):
        explode_locations(frame(Locations=[V1]), column='Nope')


def test_one_row_per_place_with_the_article_index_and_ids_carried_over():
    g = frame(V2Locations=[V2, '', None, V2.split(';')[0]])
    g.index = [10, 11, 12, 13]
    p = explode_locations(g)
    assert list(p.index) == [10, 10, 10, 13]           # empty rows vanish
    assert list(p['GKGRECORDID']) == ['r0', 'r0', 'r0', 'r3']
    assert list(p['DocumentIdentifier'])[3] == 'http://x/3'


def test_a_repeated_index_cannot_mix_articles_up():
    g = frame(V2Locations=[V2.split(';')[0], V2.split(';')[1]])
    g.index = [0, 0]
    p = explode_locations(g)
    assert list(p['GKGRECORDID']) == ['r0', 'r1']
    assert list(p['name']) == ['American', 'Texas, United States']


def test_malformed_places_are_counted_not_guessed_at():
    p = explode_locations(frame(V2Locations=['1#only#three#fields;' + V2]))
    assert len(p) == 3 and p.attrs['skipped'] == 1


def test_an_unknown_type_number_becomes_unknown_not_an_error():
    p = explode_locations(frame(Locations=['9#Somewhere#US#US#1.0#2.0#7']))
    assert list(p['type']) == ['unknown'] and list(p['type_id']) == [9]


def test_no_locations_gives_an_empty_frame_with_the_columns():
    p = explode_locations(frame(V2Locations=['', None]))
    assert p.empty and 'type' in p.columns and p.attrs['skipped'] == 0


def test_filter_by_name_number_enum_and_list():
    p = explode_locations(frame(V2Locations=[V2]))
    assert list(filter_locations(p, 'country').name) == ['American']
    assert list(filter_locations(p, 2).name) == ['Texas, United States']
    assert len(filter_locations(p, location_type.WORLDSTATE)) == 1
    assert len(filter_locations(p, ['us_state', 'World State'])) == 2
    assert len(filter_locations(p)) == 3


def test_filter_by_country_code_ignores_case():
    p = explode_locations(frame(V2Locations=[V2]))
    assert len(filter_locations(p, country='us')) == 2
    assert len(filter_locations(p, country=['UP'], types='world_state')) == 1


def test_a_wrong_type_name_is_a_clear_error():
    p = explode_locations(frame(V2Locations=[V2]))
    with pytest.raises(ValueError, match='world_city'):
        filter_locations(p, 'planet')


def test_filter_by_types_returns_the_articles():
    g = frame(V2Locations=[V2, V2.split(';')[0]])
    got = filter_by_types(g, 'us_state')
    assert list(got['GKGRECORDID']) == ['r0']
    assert list(g.columns) == list(got.columns)


def test_the_original_enum_values_are_unchanged():
    assert [int(k) for k in location_type] == [0, 1, 2, 3, 4, 5]
    assert location_type.WORLDCITY.name == 'WORLDCITY'


def test_a_place_without_coordinates_gets_nan_not_an_error():
    """GDELT lists some places (for example a nationality) with no lat/lon."""
    p = explode_locations(frame(Locations=['1#Serbian#RB#RB###RB;' + V1]))
    assert len(p) == 4 and p.attrs['skipped'] == 0
    assert pd.isna(p['lat'].iloc[0]) and pd.isna(p['lon'].iloc[0])
    assert p['lat'].iloc[1] == pytest.approx(39.828175)
