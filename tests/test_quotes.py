"""GdeltQuotes: the Global Quotation Graph. A fake archive with known quotes."""
import gzip
import json
import warnings

import pytest

import gdelt.parallel as parallel
from gdelt import GdeltQuotes
from gdelt.parallel import GdeltDownloadError
from tests.conftest import FakeGdelt, FakeResponse

BASE = 'https://data.gdeltproject.org/gdeltv3/gqg/'


def article(url, lang, quotes, date='2026-12-17T12:01:30Z'):
    return {'date': date, 'url': url, 'title': 'T ' + url, 'lang': lang,
            'quotes': [{'pre': p, 'quote': q, 'post': s} for p, q, s in quotes]}


FILE_A = [
    article('https://www.bbc.co.uk/news/1', 'ENGLISH',
            [('Mr Smith said: ', 'We want a ceasefire now', ' on Tuesday.'),
             ('', 'Nothing to see', ' said the mayor.')]),
    article('https://news.bbc.co.uk/2', 'ENGLISH',
            [('', 'The economy is growing', ' the minister said of Smith.')]),
    article('https://example.fr/3', 'FRENCH',
            [('Le ministre: ', 'Un cessez-le-feu ceasefire', ' a-t-il dit.')]),
    article('https://example.com/4', 'ENGLISH',
            [('', 'line one line two', ' she said.')]),   # U+2028 inside
]
FILE_B = [article('https://example.com/5', 'ENGLISH',
                  [('', 'Another CEASEFIRE call', ' he said.')],
                  date='2026-12-17T12:02:10Z')]


def gz(articles):
    return gzip.compress('\n'.join(
        json.dumps(a, ensure_ascii=False) for a in articles).encode('utf-8'))


class FakeQuotesServer(FakeGdelt):
    """Two files exist in the 12:00 block; every other minute is a 404."""

    def __init__(self):
        super(FakeQuotesServer, self).__init__()
        self.files = {BASE + '20261217120100.gqg.json.gz': gz(FILE_A),
                      BASE + '20261217120200.gqg.json.gz': gz(FILE_B)}

    def get(self, url, proxies=None, timeout=None, **kwargs):
        if url not in self.files:
            self.calls.append(url)
            return FakeResponse(404, b'', url=url)
        self._payload = lambda u: self.files[u]
        return super(FakeQuotesServer, self).get(url, proxies, timeout, **kwargs)


@pytest.fixture
def archive(monkeypatch):
    fake = FakeQuotesServer()
    monkeypatch.setattr(parallel, '_session', lambda: fake)
    monkeypatch.setattr(parallel.time, 'sleep', lambda s: None)
    return fake


def block(gq, **kw):
    return gq.quotes('2026-12-17 12:00', **kw)


def test_a_date_with_a_time_covers_one_quarter_hour(archive):
    frame = block(GdeltQuotes())
    assert len(archive.calls) == 5            # minutes 1 to 5 only
    assert len(frame) == 6                    # 5 quotes in file A, 1 in B
    assert list(frame.columns) == ['date', 'url', 'domain', 'title', 'lang',
                                   'pre', 'quote', 'post']


def test_missing_minutes_are_normal_not_failures(archive):
    gq = GdeltQuotes()
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        block(gq)
    assert gq.found == 2 and gq.failed == []


def test_a_date_alone_asks_for_every_candidate_minute_of_the_day(archive):
    GdeltQuotes().quotes('2026-12-17')
    assert len(archive.calls) == 96 * 5


def test_query_searches_quote_and_context_by_default(archive):
    frame = block(GdeltQuotes(), query='smith')
    assert set(frame['url']) == {'https://www.bbc.co.uk/news/1',
                                 'https://news.bbc.co.uk/2'}


def test_where_quote_searches_only_the_quoted_words(archive):
    frame = block(GdeltQuotes(), query='smith', where='quote')
    assert frame.empty


def test_query_ignores_case_and_accepts_a_list(archive):
    frame = block(GdeltQuotes(), query=['CEASEFIRE', 'economy'])
    assert len(frame) == 4


def test_language_and_domain_filters(archive):
    gq = GdeltQuotes()
    assert set(block(gq, languages='english')['lang']) == {'ENGLISH'}
    bbc = block(gq, domains='bbc.co.uk')
    assert set(bbc['domain']) == {'bbc.co.uk', 'news.bbc.co.uk'}


def test_domain_drops_www(archive):
    frame = block(GdeltQuotes(), query='We want a ceasefire now')
    assert list(frame['domain']) == ['bbc.co.uk']      # not www.bbc.co.uk


def test_a_separator_inside_a_quote_does_not_break_the_line(archive):
    gq = GdeltQuotes()
    frame = block(gq, query='line one')
    assert list(frame['quote']) == ['line one line two']
    assert gq.failed == []


def test_results_are_in_time_order_and_utc(archive):
    frame = block(GdeltQuotes())
    assert frame['date'].is_monotonic_increasing
    assert str(frame['date'].dt.tz) == 'UTC'


def test_a_damaged_file_is_retried_then_reported(archive):
    archive.script('20261217120200', 'truncated', 'truncated', 'truncated',
                   'truncated')
    gq = GdeltQuotes()
    with pytest.warns(UserWarning, match='did not return'):
        frame = block(gq)
    assert len(gq.failed) == 1
    assert len(frame) == 5                    # file A only


def test_errors_raise(archive):
    archive.script('20261217120200', 'truncated', 'truncated', 'truncated',
                   'truncated')
    with pytest.raises(GdeltDownloadError):
        block(GdeltQuotes(), errors='raise')


def test_before_2020_is_refused(archive):
    with pytest.raises(ValueError, match='2020'):
        GdeltQuotes().quotes('2019-12-31')


def test_end_before_start_is_refused(archive):
    with pytest.raises(ValueError, match='before'):
        GdeltQuotes().quotes('2026-12-17', '2026-12-16')


def test_asking_for_days_warns_before_downloading(archive):
    with pytest.warns(UserWarning, match='files'):
        GdeltQuotes().quotes('2026-12-10', '2026-12-17', query='x',
                             languages='english')


def test_no_match_gives_an_empty_frame_with_columns(archive):
    frame = block(GdeltQuotes(), query='zzzz-not-there')
    assert frame.empty and 'quote' in frame.columns


def test_the_times_of_the_files_that_existed_are_kept(archive):
    import datetime
    gq = GdeltQuotes()
    block(gq)
    assert gq.found_times == [datetime.datetime(2026, 12, 17, 12, 1),
                              datetime.datetime(2026, 12, 17, 12, 2)]
