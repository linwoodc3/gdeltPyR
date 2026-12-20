"""The Visual GKG: image labels and OCR text, 2017-01-01 to 2022-02-22."""
import pandas as pd
import pytest

import gdelt
from gdelt.vision import explode_labels, find_images
from tests.conftest import ROWS_PER_FILE, schema

DAY = '2021 06 01'


def images():
    return gdelt.gdelt(version=2).Search([DAY], table='vgkg')


# ---- downloading the image table ----------------------------------------------

def test_vgkg_columns_are_the_schema_without_rawjson(server):
    df = images()
    assert list(df.columns) == schema('visualgkg')[:-1]
    assert 'RawJSON' not in df.columns and len(df) == ROWS_PER_FILE


def test_vgkg_is_requested_from_the_image_feed(server):
    images()
    assert server.calls == [
        'https://data.gdeltproject.org/gdeltv2_cloudvision/'
        '20210601234500.imagetags.csv.gz']


def test_vgkg_coverage_pulls_every_slice_and_warns_about_size(server):
    with pytest.warns(UserWarning, match='about 30 MB'):
        df = gdelt.gdelt(version=2).Search([DAY], table='vgkg', coverage=True)
    assert len(server.calls) == 96 and len(df) == 96 * ROWS_PER_FILE


def test_one_file_does_not_trigger_the_size_warning(server, recwarn):
    images()
    assert not [w for w in recwarn if 'about 30 MB' in str(w.message)]


@pytest.mark.parametrize('dates', [['2022 02 23'], ['2023 01 01'],
                                   ['2021 12 30', '2022 03 05']])
def test_dates_after_the_feed_ended_are_refused(server, dates):
    with pytest.raises(ValueError, match='from 2017-01-01 to 2022-02-22'):
        gdelt.gdelt(version=2).Search(dates, table='vgkg')
    assert server.calls == []


def test_dates_before_the_feed_began_are_refused(server):
    with pytest.raises(ValueError, match='2017-01-01'):
        gdelt.gdelt(version=2).Search(['2016 12 31'], table='vgkg')


def test_last_day_of_the_feed_is_allowed(server):
    gdelt.gdelt(version=2).Search(['2022 02 22'], table='vgkg')
    assert len(server.calls) == 1


def test_vgkg_needs_version_two_and_has_no_translation(server):
    with pytest.raises(ValueError, match='only exists for GDELT 2.0'):
        gdelt.gdelt(version=1).Search([DAY], table='vgkg')
    with pytest.raises(ValueError, match='no translated'):
        gdelt.gdelt(version=2).Search([DAY], table='vgkg', translation=True)


def test_missing_image_slices_are_gaps_not_errors(server):
    server.script('20210601234500', 404)
    with pytest.raises(ValueError, match='returned no data'):
        images()
    assert len(server.calls) == 1


# ---- searching the images -----------------------------------------------------------

def test_explode_labels_gives_one_row_per_label(server):
    out = explode_labels(images())
    assert list(out.columns) == ['DATE', 'DocumentIdentifier', 'ImageURL',
                                 'label', 'score', 'mid']
    assert out.label.tolist() == ['Flood', 'Water', 'Person', 'Flood',
                                  'Building', 'Fire']
    assert out.score.tolist() == [0.95, 0.80, 0.99, 0.40, 0.90, 0.85]
    assert out.mid.iloc[0] == '/m/01'


def test_explode_labels_can_drop_weak_labels(server):
    out = explode_labels(images(), min_score=0.9)
    assert out.label.tolist() == ['Flood', 'Person', 'Building']


def test_explode_keeps_the_index_so_images_can_be_found_again(server):
    df = images()
    out = explode_labels(df)
    assert set(out.index) == {0, 1, 2, 4}
    assert df.loc[out.index.unique()].shape[0] == 4


def test_find_by_label_ignores_case_and_honours_the_score(server):
    df = images()
    assert find_images(df, label='FLOOD').index.tolist() == [0, 1]
    assert find_images(df, label='flood', min_score=0.9).index.tolist() == [0]
    assert find_images(df, label=['fire', 'building']).index.tolist() == [2, 4]
    assert find_images(df, label='unicorn').empty


def test_find_by_ocr_text(server):
    df = images()
    assert find_images(df, ocr='red cross').index.tolist() == [2]
    assert find_images(df, ocr='WELCOME').index.tolist() == [1]


def test_label_and_ocr_must_both_match(server):
    df = images()
    assert find_images(df, label='person', ocr='welcome').index.tolist() == [1]
    assert find_images(df, label='flood', ocr='welcome').index.tolist() == [1]
    assert find_images(df, label='fire', ocr='welcome').empty


def test_ocr_text_is_matched_literally_not_as_a_pattern(server):
    assert find_images(images(), ocr='.*').empty


def test_find_needs_something_to_look_for(server):
    with pytest.raises(ValueError, match='label, some ocr text'):
        find_images(images())


def test_helpers_cope_with_an_empty_table():
    empty = pd.DataFrame(columns=schema('visualgkg')[:-1])
    assert explode_labels(empty).empty
    assert find_images(empty, label='flood').empty
