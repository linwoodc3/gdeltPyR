"""GdeltTV: the Television News NGram Dataset (speech, translated speech and
on-screen text). A fake archive with exact, known counts."""
import gzip
import json
import warnings

import pandas as pd
import pytest

import gdelt.parallel as parallel
from gdelt import GdeltTV
from gdelt.parallel import GdeltDownloadError
from gdelt.tv import normalize
from tests.conftest import FakeGdelt

BASE = 'https://data.gdeltproject.org/gdeltv5/iatv/ngrams/'

CNN_SPEECH = (
    "0\tTrump said that\t3\n"
    "0\tsaid that Trump\t5\n"          # contains Trump but does not start with it
    "600\tTrump's tariffs on\t2\n"     # possessive counts
    "600\tTRUMP, then the\t1\n"        # case and punctuation do not matter
    "1200\tthe Strait of\t4\n"
    "1200\tStrait of Hormuz\t2\n")
FOX_SPEECH = "0\tTrump said that\t1\n"
RT_TRANSLATED = "0\tTrump said that\t7\n"
CNN_OCR = "0\tTRUMP  \t10\n0\tLIVE  \t99\n"     # OCR pads with spaces
QUOTES = '0\tview?"I think\t1\n0\tTrump said that\t2\n'


def gz(text):
    return gzip.compress(text.encode('utf-8'))


def broadcast(chan, day, hhmmss, speech=None, translated=None, ocr=None,
              langs='ENGLISH'):
    ident = '{}_{}_{}_Show'.format(chan, day, hhmmss)
    row = {'URL': 'https://api.gdeltproject.org/api/v2/tvv/tvv?id=' + ident,
           'chan': chan, 'dur': 3600, 'id': ident, 'program': 'Show',
           'title': 'Show : %s' % chan,
           'timeStartUTC': '{}-{}-{} {}:{}:{}'.format(
               day[:4], day[4:6], day[6:], hhmmss[:2], hhmmss[2:4], hhmmss[4:]),
           'langsSpeech': [{'chars': 100, 'lang': langs},
                           {'chars': 5, 'lang': 'FRENCH'}],
           'langsOCR': [{'chars': 100, 'lang': langs}]}
    files = {}
    for key, suffix, text in (('ngramsSpeechNative', 'ngrams.txt.gz', speech),
                              ('ngramsSpeechTranslated', 'ngrams.en.txt.gz',
                               translated),
                              ('ngramsOCRNative', 'ngrams.ocr.txt.gz', ocr)):
        if text is not None:
            url = '{}{}.{}'.format(BASE, ident, suffix)
            row[key] = url
            files[url] = gz(text)
    return row, files


class FakeArchive(FakeGdelt):
    """Serves daily inventories and ngram files for 2 days; 2026-12-16 has no
    inventory (a real gap)."""

    def __init__(self):
        super(FakeArchive, self).__init__()
        self.files = {}
        self.inventories = {}
        for day in ('20261217', '20261218'):
            rows = []
            for chan, speech, translated, ocr in (
                    ('CNN', CNN_SPEECH, None, CNN_OCR),
                    ('FOXNEWS', FOX_SPEECH, None, None),
                    ('RT', None, RT_TRANSLATED, None)):
                for hour in ('000000', '010000'):
                    row, files = broadcast(chan, day, hour, speech,
                                           translated, ocr)
                    rows.append(row)
                    self.files.update(files)
            self.inventories[BASE + day + '.inventory.json'] = '\n'.join(
                json.dumps(r) for r in rows).encode('utf-8')

    def _payload(self, url):
        if url in self.inventories:
            return self.inventories[url]
        if url in self.files:
            return self.files[url]
        raise AssertionError('unexpected url ' + url)

    def get(self, url, proxies=None, timeout=None, **kwargs):
        if url.endswith('.inventory.json') and url not in self.inventories:
            self.calls.append(url)
            from tests.conftest import FakeResponse
            return FakeResponse(404, b'', url=url)
        return super(FakeArchive, self).get(url, proxies, timeout, **kwargs)


@pytest.fixture
def archive(monkeypatch):
    fake = FakeArchive()
    monkeypatch.setattr(parallel, '_session', lambda: fake)
    monkeypatch.setattr(parallel.time, 'sleep', lambda s: None)
    return fake


# ---- text normalising -------------------------------------------------------

@pytest.mark.parametrize('raw,clean', [
    ('Hormuz.', 'hormuz'), ('HORMUZ', 'hormuz'), ("Trump's", 'trump s'),
    ('Trump’s plan', 'trump s plan'), ('@realDonaldTrump', 'realdonaldtrump'),
    ('  the   Strait,  of ', 'the strait of'), ('LIVE  ', 'live'),
    ('École  Normale', 'école normale'), ('', '')])
def test_normalize(raw, clean):
    assert normalize(raw) == clean


# ---- inventory --------------------------------------------------------------

def test_inventory_has_one_row_per_broadcast_with_clean_columns(archive):
    inv = GdeltTV().inventory('2026-12-18')
    assert len(inv) == 6
    assert list(inv.columns) == ['id', 'channel', 'program', 'title',
                                 'start_utc', 'duration', 'speech_language',
                                 'ocr_language', 'speech_url',
                                 'translated_url', 'ocr_url', 'view_url']
    cnn = inv[inv.channel == 'CNN'].iloc[0]
    assert cnn.speech_language == 'ENGLISH' and cnn.duration == 3600
    assert cnn.start_utc == pd.Timestamp('2026-12-18 00:00:00', tz='UTC')
    assert pd.isna(cnn.translated_url) and cnn.ocr_url.endswith('.ocr.txt.gz')


def test_inventory_filters_channels_case_insensitively(archive):
    inv = GdeltTV().inventory('2026-12-18', channels=['cnn', 'rt'])
    assert set(inv.channel) == {'CNN', 'RT'} and len(inv) == 4


def test_unknown_channel_warns_and_names_it(archive):
    with pytest.warns(UserWarning, match='MSNBC'):
        inv = GdeltTV().inventory('2026-12-18', channels=['CNN', 'MSNBC'])
    assert set(inv.channel) == {'CNN'}


def test_channels_lists_broadcast_counts(archive):
    assert GdeltTV().channels('2026-12-18').to_dict() == \
        {'CNN': 2, 'FOXNEWS': 2, 'RT': 2}


def test_a_day_gdelt_does_not_have_is_a_clear_error_and_recorded(archive):
    tv = GdeltTV()
    with pytest.raises(ValueError, match='no TV ngram inventory'):
        tv.inventory('2026-12-16')
    assert tv.missing == [BASE + '20261216.inventory.json']


# ---- ngrams -----------------------------------------------------------------

def test_a_whole_day_is_refused_without_channels(archive):
    with pytest.raises(ValueError, match='Name the channels'):
        GdeltTV().ngrams('2026-12-18')


def test_query_keeps_only_trigrams_that_start_with_the_phrase(archive):
    ng = GdeltTV().ngrams('2026-12-18', channels=['CNN'], query='trump')
    assert set(ng.ngram) == {'Trump said that', "Trump's tariffs on",
                             'TRUMP, then the'}
    assert ng['count'].sum() == 2 * (3 + 2 + 1)   # two CNN broadcasts


def test_ngrams_come_back_as_published_with_block_times(archive):
    ng = GdeltTV().ngrams('2026-12-18', channels=['CNN'], query='trump',
                          ids=['CNN_20261218_010000_Show'])
    assert list(ng.columns) == ['id', 'channel', 'start_utc',
                                'offset_seconds', 'ngram', 'count']
    row = ng[ng.ngram == "Trump's tariffs on"].iloc[0]
    assert row.offset_seconds == 600
    assert row.start_utc == pd.Timestamp('2026-12-18 01:10:00', tz='UTC')


def test_two_and_three_word_phrases(archive):
    tv = GdeltTV()
    assert tv.ngrams('2026-12-18', channels=['CNN'],
                     query='strait of')['count'].sum() == 2 * 2
    assert tv.ngrams('2026-12-18', channels=['CNN'],
                     query='Strait of Hormuz')['count'].sum() == 2 * 2


def test_several_phrases_are_added(archive):
    ng = GdeltTV().ngrams('2026-12-18', channels=['CNN'],
                          query=['strait of', 'trump'])
    assert ng['count'].sum() == 2 * (2 + 6)


def test_four_word_queries_are_refused(archive):
    with pytest.raises(ValueError, match='at most 3'):
        GdeltTV().ngrams('2026-12-18', channels=['CNN'], query='a b c d')


def test_empty_queries_are_refused(archive):
    with pytest.raises(ValueError, match='no words left'):
        GdeltTV().ngrams('2026-12-18', channels=['CNN'], query='...')
    with pytest.raises(ValueError, match='empty'):
        GdeltTV().ngrams('2026-12-18', channels=['CNN'], query=[])


def test_kinds_read_different_files(archive):
    tv = GdeltTV()
    assert tv.ngrams('2026-12-18', channels=['CNN'], kind='ocr',
                     query='trump')['count'].sum() == 2 * 10
    assert tv.ngrams('2026-12-18', channels=['RT'], kind='translated',
                     query='trump')['count'].sum() == 2 * 7
    # RT has no native speech file in this archive: nothing to read
    assert tv.ngrams('2026-12-18', channels=['RT'], kind='speech').empty


def test_unknown_kind_is_refused(archive):
    with pytest.raises(ValueError, match='kind must be'):
        GdeltTV().ngrams('2026-12-18', channels=['CNN'], kind='video')


def test_quotation_marks_inside_text_do_not_break_parsing(archive):
    archive.files[BASE + 'CNN_20261218_000000_Show.ngrams.txt.gz'] = gz(QUOTES)
    ng = GdeltTV().ngrams('2026-12-18', channels=['CNN'],
                          ids=['CNN_20261218_000000_Show'])
    assert ng.ngram.tolist() == ['view?"I think', 'Trump said that']


def test_no_matches_gives_an_empty_frame_with_the_columns(archive):
    ng = GdeltTV().ngrams('2026-12-18', channels=['CNN'], query='zebra')
    assert ng.empty and list(ng.columns)[-1] == 'count'


# ---- mentions ---------------------------------------------------------------

def test_mentions_per_channel_per_day_with_airtime(archive):
    m = GdeltTV().mentions('trump', '2026-12-17', '2026-12-18',
                           channels=['CNN', 'FOXNEWS'])
    assert list(m.columns) == ['date', 'channel', 'mentions', 'broadcasts',
                               'airtime_seconds']
    got = {(r.date.strftime('%Y-%m-%d'), r.channel): (r.mentions, r.broadcasts,
                                                      r.airtime_seconds)
           for r in m.itertuples()}
    assert got == {('2026-12-17', 'CNN'): (12, 2, 7200),
                   ('2026-12-17', 'FOXNEWS'): (2, 2, 7200),
                   ('2026-12-18', 'CNN'): (12, 2, 7200),
                   ('2026-12-18', 'FOXNEWS'): (2, 2, 7200)}


def test_a_channel_with_no_mentions_shows_zero_not_nothing(archive):
    m = GdeltTV().mentions('zebra', '2026-12-18', channels=['CNN', 'FOXNEWS'])
    assert m.mentions.tolist() == [0, 0] and m.broadcasts.tolist() == [2, 2]


def test_missing_days_are_skipped_and_reported(archive):
    tv = GdeltTV()
    m = tv.mentions('trump', '2026-12-16', '2026-12-18', channels=['CNN'])
    assert m.date.dt.strftime('%Y-%m-%d').tolist() == ['2026-12-17',
                                                       '2026-12-18']
    assert tv.missing == [BASE + '20261216.inventory.json']


def test_mentions_needs_channels_and_a_sane_range(archive):
    with pytest.raises(ValueError, match='Name the channels'):
        GdeltTV().mentions('trump', '2026-12-18')
    with pytest.raises(ValueError, match='before start'):
        GdeltTV().mentions('trump', '2026-12-18', '2026-12-01',
                           channels=['CNN'])


def test_each_days_inventory_is_downloaded_once(archive):
    GdeltTV().mentions('trump', '2026-12-17', '2026-12-18', channels=['CNN'])
    assert archive.count('.inventory.json') == 2


# ---- failures ---------------------------------------------------------------

def test_a_missing_ngram_file_is_recorded_not_fatal(archive):
    gone = BASE + 'CNN_20261218_000000_Show.ngrams.txt.gz'
    archive.script('CNN_20261218_000000_Show.ngrams.txt', 404)
    tv = GdeltTV()
    ng = tv.ngrams('2026-12-18', channels=['CNN'], query='trump')
    assert tv.missing == [gone] and ng['count'].sum() == 6


def test_a_flaky_file_is_retried(archive):
    archive.script('CNN_20261218_000000_Show.ngrams.txt', 503, 'timeout',
                   'truncated')
    tv = GdeltTV()
    ng = tv.ngrams('2026-12-18', channels=['CNN'], query='trump')
    assert ng['count'].sum() == 12 and tv.failed == []


def test_a_file_that_keeps_failing_warns_or_raises(archive):
    archive.script('FOXNEWS_20261218_000000_Show.ngrams.txt',
                   503, 503, 503, 503)
    tv = GdeltTV()
    with pytest.warns(UserWarning, match='FOXNEWS_20261218_000000'):
        ng = tv.ngrams('2026-12-18', channels=['FOXNEWS'], query='trump')
    assert ng['count'].sum() == 1 and len(tv.failed) == 1

    archive.script('FOXNEWS_20261218_010000_Show.ngrams.txt',
                   503, 503, 503, 503)
    with pytest.raises(GdeltDownloadError, match='could not be downloaded'):
        GdeltTV().ngrams('2026-12-18', channels=['FOXNEWS'], query='trump',
                         errors='raise')


def test_inventory_that_keeps_failing_raises_a_download_error(archive):
    archive.script('20261218.inventory', 503, 503, 503, 503)
    with pytest.raises(GdeltDownloadError, match='inventory'):
        GdeltTV().inventory('2026-12-18')


def test_proxies_are_used_for_every_download(archive):
    proxies = {'https': 'http://proxy.invalid:3128'}
    GdeltTV(proxies=proxies).ngrams('2026-12-18', channels=['FOXNEWS'])
    assert archive.proxies_seen and all(p == proxies
                                        for p in archive.proxies_seen)


def test_proxies_must_be_a_dict():
    with pytest.raises(TypeError, match='must be a dictionary'):
        GdeltTV(proxies='nope')


# ---- hourly -----------------------------------------------------------------

def test_hourly_mentions_match_the_daily_totals(archive):
    h = GdeltTV().mentions('trump', '2026-12-17', '2026-12-18',
                           channels=['CNN', 'FOXNEWS'], freq='H')
    assert list(h.columns) == ['hour', 'channel', 'mentions', 'broadcasts',
                               'airtime_seconds']
    cnn = h[(h.channel == 'CNN') & (h.hour.dt.strftime('%Y%m%d') == '20261217')]
    assert list(cnn.hour.dt.hour) == [0, 1]          # only hours with airtime
    assert list(cnn.mentions) == [6, 6]
    assert list(cnn.airtime_seconds) == [3600, 3600]
    daily = GdeltTV().mentions('trump', '2026-12-17', '2026-12-18',
                               channels=['CNN', 'FOXNEWS'])
    assert h['mentions'].sum() == daily['mentions'].sum()
    assert str(h['hour'].dt.tz) == 'UTC'


def test_airtime_is_split_across_the_hours_a_broadcast_covers():
    from gdelt.tv import _hourly
    inv = pd.DataFrame({'id': ['x'], 'channel': ['CNN'],
                        'start_utc': [pd.Timestamp('2026-12-17 00:30', tz='UTC')],
                        'duration': [5400]})
    found = pd.DataFrame({'start_utc': [pd.Timestamp('2026-12-17 01:10', tz='UTC')],
                          'channel': ['CNN'], 'count': [4]})
    out = _hourly(inv, found)
    assert list(out.airtime_seconds) == [1800, 3600]
    assert list(out.mentions) == [0, 4]


def test_overlapping_recordings_never_exceed_an_hour_and_the_range_is_trimmed(archive):
    for url, text in list(archive.inventories.items()):
        rows = [json.loads(line) for line in text.decode().splitlines()]
        for row in rows:
            row['dur'] = 3663                          # real files overlap ~1 minute
        archive.inventories[url] = '\n'.join(json.dumps(r) for r in rows).encode()
    h = GdeltTV().mentions('trump', '2026-12-17', '2026-12-18',
                           channels=['CNN'], freq='H')
    assert h['airtime_seconds'].max() == 3600
    assert h['hour'].max() < pd.Timestamp('2026-12-19', tz='UTC')


def test_freq_must_be_d_or_h(archive):
    with pytest.raises(ValueError, match="'D' or 'H'"):
        GdeltTV().mentions('trump', '2026-12-17', channels=['CNN'], freq='W')
