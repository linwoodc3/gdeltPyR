"""Canary tests against the real GDELT servers.

Not part of the normal run (they need the network and GDELT's mood). The
scheduled GitHub workflow runs them weekly, so a change on GDELT's side, such
as a moved file or a new column, shows up as a failing check here before it
shows up as a bug report. Run by hand with:  pytest -m live
"""
import re
import warnings

import pytest
import requests

import gdelt
from tests.conftest import schema

pytestmark = pytest.mark.live
HOST = 'https://data.gdeltproject.org/gdeltv2/'


def newest_existing_urls():
    """The newest slice whose three files all exist. GDELT's lastupdate.txt
    can run ahead of what its file server is serving, so step back until the
    files are really there."""
    import datetime
    text = requests.get(HOST + 'lastupdate.txt', timeout=30).text
    stamp = re.search(r'/(\d{14})\.export', text).group(1)
    when = datetime.datetime.strptime(stamp, '%Y%m%d%H%M%S')
    for _ in range(16):
        s = when.strftime('%Y%m%d%H%M%S')
        urls = [HOST + s + suffix for suffix in
                ('.export.CSV.zip', '.mentions.CSV.zip', '.gkg.csv.zip')]
        if all(requests.head(u, timeout=30, allow_redirects=True).status_code
               == 200 for u in urls):
            return urls
        when -= datetime.timedelta(minutes=15)
    pytest.fail('no complete slice found in the last four hours')


def test_lastupdate_lists_the_three_current_files():
    text = requests.get(HOST + 'lastupdate.txt', timeout=30).text
    urls = [line.split()[-1] for line in text.strip().splitlines()]
    assert len(urls) == 3
    assert urls[0].endswith('.export.CSV.zip')
    assert urls[1].endswith('.mentions.CSV.zip')
    assert urls[2].endswith('.gkg.csv.zip')


def test_newest_files_have_the_columns_the_schema_expects():
    """If GDELT adds or drops a column, this fails first."""
    from gdelt.parallel import _fetch
    urls = newest_existing_urls()
    for url, table, name in zip(urls, ['events', 'mentions', 'gkg'],
                                ['events2', 'mentions', 'gkg2']):
        result = _fetch(url, table=table)
        assert result.status == 'ok', (url, result.reason)
        assert result.frame.shape[1] == len(schema(name)), url


def test_a_full_past_day_has_every_slice():
    """Regression for issue #79: no slice of a normal day may go missing."""
    gd = gdelt.gdelt(version=2)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        df = gd.Search(['2021 02 01'], table='events', coverage=True)
    assert gd.failed == [] and gd.missing == []
    assert len(gd.download_list) == 96
    # SQLDATE is when the event happened; DATEADDED is when GDELT saw it
    assert df.DATEADDED.astype(str).str.startswith('20210201').all()
    assert len(df) > 50000


def test_current_day_has_no_failures_and_gaps_only_at_the_leading_edge():
    import datetime
    from gdelt.dateFuncs import _now
    gd = gdelt.gdelt(version=2)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        gd.Search([_now().strftime('%Y %m %d')], table='events',
                  coverage=True)
    assert gd.failed == []
    cutoff = _now() - datetime.timedelta(hours=3)
    stale = [u for u in gd.missing
             if datetime.datetime.strptime(re.search(r'/(\d{14})', u).group(1),
                                           '%Y%m%d%H%M%S') < cutoff]
    assert stale == []


def test_cameo_codes_in_real_data_all_have_descriptions():
    df = gdelt.gdelt(version=2).Search(['2021 02 01'], table='events')
    unknown = df[df.CAMEOCodeDescription.str.startswith('No Description')]
    assert set(unknown.EventCode) == set(), set(unknown.EventCode)


def test_official_cameo_list_has_not_grown():
    """GDELT updating its CAMEO list is the cue to rerun utils/build_cameo.py
    --download."""
    from tests.test_cameo import official
    text = requests.get('https://www.gdeltproject.org/data/lookups/'
                        'CAMEO.eventcodes.txt', timeout=30).text
    codes = {line.split('\t')[0].strip() for line in text.splitlines()[1:]
             if '\t' in line}
    assert len(codes) == len(official('CAMEO.eventcodes.txt'))


# ---- Television News NGram Dataset (speech, translated speech, OCR) ---------

def two_days_ago():
    import datetime
    from gdelt.dateFuncs import _now
    return (_now() - datetime.timedelta(days=2)).date()


def test_tv_inventory_has_the_fields_we_read():
    from gdelt import GdeltTV
    inv = GdeltTV().inventory(two_days_ago())
    assert len(inv) > 500 and inv.channel.nunique() > 50
    assert {'CNN', 'FOXNEWS'} <= set(inv.channel)
    assert inv.speech_url.notnull().mean() > 0.9
    assert inv.ocr_url.notnull().mean() > 0.9
    assert inv.start_utc.notnull().all()


def test_tv_ngram_files_still_have_three_columns_for_speech_and_ocr():
    from gdelt import GdeltTV
    tv = GdeltTV()
    day = two_days_ago()
    for kind in ('speech', 'ocr'):
        ng = tv.ngrams(day, channels=['CNN'], kind=kind)
        assert len(ng) > 1000, kind
        assert ng['count'].min() >= 1 and ng.offset_seconds.min() >= 0
        assert ng.ngram.str.len().gt(0).all()
    assert tv.failed == []


def test_tv_mentions_gives_plausible_numbers():
    from gdelt import GdeltTV
    m = GdeltTV().mentions('the', two_days_ago(), channels=['CNN', 'FOXNEWS'])
    assert len(m) == 2 and (m.mentions > 1000).all()
    assert (m.airtime_seconds > 50000).all()


# ---- DOC 2.0 API (rate limited and sometimes strained) ----------------------

def test_doc_api_still_answers_in_the_shape_we_read():
    from gdelt import GdeltDoc
    from gdelt.doc import ARTICLE_COLUMNS, GdeltAPIError
    try:
        df = GdeltDoc().search('"climate change" sourcelang:english',
                               timespan='1d', maxrecords=5)
    except GdeltAPIError as err:
        pytest.skip('DOC API is limiting or unavailable: {}'.format(err))
    assert list(df.columns)[:len(ARTICLE_COLUMNS)] == ARTICLE_COLUMNS
    assert 0 < len(df) <= 5
    assert df.seendate.notnull().all()


# ---- Visual GKG: image labels and OCR (archive, 2017 to 2022-02-22) --------

def test_vgkg_archive_still_downloads_with_the_expected_columns():
    from gdelt.vision import explode_labels
    gd = gdelt.gdelt(version=2)
    df = gd.Search(['2021 06 01'], table='vgkg')
    assert list(df.columns) == schema('visualgkg')[:-1]
    assert len(df) > 500 and gd.failed == []
    labels = explode_labels(df)
    assert len(labels) > len(df) and labels.score.between(0, 1).all()
    assert labels.label.str.len().gt(0).all()


def test_quotation_graph_files_still_have_the_fields_we_read():
    gq = gdelt.GdeltQuotes()
    df = gq.quotes('2026-12-15 12:00')
    assert gq.found >= 1 and gq.failed == []
    assert len(df) > 100
    assert list(df.columns) == ['date', 'url', 'domain', 'title', 'lang',
                                'pre', 'quote', 'post']
    assert df['quote'].str.len().gt(0).all()


def test_gkg_location_fields_still_have_the_layouts_we_parse():
    from gdelt.filters import explode_locations
    g = gdelt.gdelt(version=2).Search('2026 Dec 15 12:00:00', table='gkg')
    for column, extra in (('V2Locations', True), ('Locations', False)):
        places = explode_locations(g, column=column)
        assert len(places) > 100 and places.attrs['skipped'] == 0, column
        assert places['type_id'].between(1, 5).all(), column
        assert places['lat'].dropna().between(-90, 90).all(), column
        assert places['lat'].notna().mean() > 0.95, column   # a few have none
        assert places['char_offset'].notna().any() == extra, column
