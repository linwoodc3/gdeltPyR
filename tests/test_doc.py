"""GdeltDoc: the DOC 2.0 full text search API. A fake server, a fake clock,
and no real waiting."""
import json

import pandas as pd
import pytest

import gdelt.doc as doc
from gdelt import GdeltDoc
from gdelt.doc import GdeltAPIError

ARTLIST = json.dumps({"articles": [
    {"url": "https://a.example/1", "url_mobile": "", "title": "One",
     "seendate": "20261220T121500Z", "socialimage": "https://a.example/1.jpg",
     "domain": "a.example", "language": "English", "sourcecountry": "France"},
    {"url": "https://b.example/2", "url_mobile": "", "title": "Two",
     "seendate": "20261220T120000Z", "socialimage": "",
     "domain": "b.example", "language": "French", "sourcecountry": "France"}]})
TIMELINE = json.dumps({"query_details": {"title": "x"}, "timeline": [
    {"series": "France Volume Intensity", "data": [
        {"date": "20261219T010000Z", "value": 1.5},
        {"date": "20261219T011500Z", "value": 2.5}]},
    {"series": "Brazil Volume Intensity", "data": [
        {"date": "20261219T010000Z", "value": 0.5}]}]})
TONECHART = json.dumps({"tonechart": [
    {"bin": -6, "count": 1, "toparts": [{"url": "u", "title": "t"}]},
    {"bin": -5, "count": 0, "toparts": []}]})
RATE_LIMIT = ("Please limit requests to one every 5 seconds or contact "
              "someone for larger queries.")


class Reply(object):
    def __init__(self, status=200, text='', headers=None):
        self.status_code, self.text = status, text
        self.headers = headers or {}
        self.url = 'https://api.gdeltproject.org/api/v2/doc/doc?x'


class FakeSession(object):
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def get(self, url, params=None, proxies=None, timeout=None):
        self.calls.append({'url': url, 'params': dict(params),
                           'proxies': proxies})
        reply = self.replies.pop(0) if len(self.replies) > 1 \
            else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


class Clock(object):
    """Time only moves when the code sleeps."""

    def __init__(self):
        self.now, self.sleeps = 1000.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture(autouse=True)
def fresh_throttle():
    doc._THROTTLE.reset()
    yield
    doc._THROTTLE.reset()


def client(*replies, **kwargs):
    clock = Clock()
    session = FakeSession(*replies)
    kwargs.setdefault('min_interval', 5.0)
    return GdeltDoc(session=session, clock=clock, sleep=clock.sleep,
                    **kwargs), session, clock


# ---- results ------------------------------------------------------------------

def test_artlist_is_a_dataframe_with_parsed_utc_dates():
    c, session, _ = client(Reply(text=ARTLIST))
    df = c.search('"climate change"', timespan='1d', maxrecords=2)
    assert list(df.columns)[:8] == doc.ARTICLE_COLUMNS
    assert df.title.tolist() == ['One', 'Two']
    assert df.seendate.iloc[0] == pd.Timestamp('2026-12-20 12:15:00', tz='UTC')
    assert session.calls[0]['params'] == {
        'query': '"climate change"', 'mode': 'artlist', 'format': 'json',
        'timespan': '1d', 'maxrecords': 2}


def test_timeline_is_long_format_with_one_row_per_point():
    c, _, _ = client(Reply(text=TIMELINE))
    df = c.search('x', mode='timelinesourcecountry', timespan='2d')
    assert list(df.columns) == ['date', 'series', 'value']
    assert len(df) == 3
    assert df.date.iloc[1] == pd.Timestamp('2026-12-19 01:15:00', tz='UTC')
    assert df[df.series.str.startswith('Brazil')].value.tolist() == [0.5]


def test_tonechart_keeps_bins_counts_and_top_articles():
    c, _, _ = client(Reply(text=TONECHART))
    df = c.search('x', mode='tonechart')
    assert df['bin'].tolist() == [-6, -5] and df['count'].tolist() == [1, 0]
    assert df.toparts.iloc[0][0]['title'] == 't'


@pytest.mark.parametrize('mode,columns', [
    ('artlist', doc.ARTICLE_COLUMNS), ('timelinevol', ['date', 'series', 'value']),
    ('tonechart', ['bin', 'count', 'toparts'])])
def test_no_matches_gives_an_empty_frame_with_the_columns(mode, columns):
    for empty in ('', '{}'):
        c, _, _ = client(Reply(text=empty))
        df = c.search('zzz', mode=mode)
        assert df.empty and list(df.columns)[:len(columns)] == columns


def test_raw_control_characters_in_titles_do_not_break_parsing():
    text = ARTLIST.replace('"One"', '"On\te"')   # a raw tab inside a string
    c, _, _ = client(Reply(text=text))
    assert c.search('x').title.iloc[0] == 'On\te'


def test_a_plain_text_error_becomes_an_api_error():
    c, _, _ = client(Reply(text='The specified phrase is too short.'))
    with pytest.raises(GdeltAPIError, match='too short'):
        c.search('a')


# ---- query building -------------------------------------------------------------

def test_filters_become_query_operators():
    q = GdeltDoc.build_query('"climate change"', sourcecountry='france',
                             sourcelang=['english', 'french'],
                             domain='cnn.com', theme='ENV_CLIMATECHANGE',
                             tone='<-5', toneabs='>3')
    assert q == ('"climate change" domain:cnn.com sourcecountry:france '
                 '(sourcelang:english OR sourcelang:french) '
                 'theme:ENV_CLIMATECHANGE tone<-5 toneabs>3')


def test_a_filter_only_search_is_allowed_and_nothing_at_all_is_not():
    assert GdeltDoc.build_query('', domain='un.org') == 'domain:un.org'
    with pytest.raises(ValueError, match='phrase or at least one filter'):
        GdeltDoc.build_query('')


def test_exact_window_and_options_reach_the_request():
    import datetime
    c, session, _ = client(Reply(text=TIMELINE))
    c.search('x', mode='timelinevol', start=datetime.datetime(2026, 12, 1, 6),
             end='2026-12-02', smooth=5, sort='DateDesc')
    p = session.calls[0]['params']
    assert p['startdatetime'] == '20261201060000'
    assert p['enddatetime'] == '20261202000000'
    assert p['timelinesmooth'] == 5 and p['sort'] == 'datedesc'


@pytest.mark.parametrize('kwargs,message', [
    ({'mode': 'wordcloud'}, 'not supported'),
    ({'timespan': '1d', 'start': '2026-12-01'}, 'not both'),
    ({'maxrecords': 300}, 'between 1 and 250'),
    ({'maxrecords': 0}, 'between 1 and 250'),
    ({'mode': 'timelinevol', 'maxrecords': 5}, 'only applies to mode'),
    ({'smooth': 5}, 'timeline modes'),
    ({'mode': 'timelinevol', 'smooth': 31}, 'between 1 and 30')])
def test_bad_arguments_are_refused_before_any_request(kwargs, message):
    c, session, _ = client(Reply(text=ARTLIST))
    with pytest.raises(ValueError, match=message):
        c.search('x', **kwargs)
    assert session.calls == []


# ---- GDELT's rate limit ---------------------------------------------------------------

def test_requests_are_spaced_at_least_five_seconds_apart():
    c, _, clock = client(Reply(text=ARTLIST))
    c.search('x')
    c.search('x')
    c.search('x')
    assert clock.sleeps == [5.0, 5.0]


def test_the_spacing_is_shared_by_every_client_in_the_process():
    a, _, clock = client(Reply(text=ARTLIST))
    b = GdeltDoc(session=FakeSession(Reply(text=ARTLIST)), clock=clock,
                 sleep=clock.sleep)
    a.search('x')
    b.search('x')
    assert clock.sleeps == [5.0]


def test_a_429_is_waited_out_and_retried():
    c, session, clock = client(Reply(429, RATE_LIMIT),
                               Reply(429, RATE_LIMIT), Reply(text=ARTLIST))
    df = c.search('x')
    assert len(df) == 2 and len(session.calls) == 3
    assert max(clock.sleeps) >= 10           # backs off, not a tight loop


def test_retry_after_is_honoured():
    c, _, clock = client(Reply(429, RATE_LIMIT, {'Retry-After': '30'}),
                         Reply(text=ARTLIST))
    c.search('x')
    assert 30 in clock.sleeps


def test_endless_429_ends_in_a_clear_error_that_names_the_limit():
    c, session, _ = client(Reply(429, RATE_LIMIT), retries=2)
    with pytest.raises(GdeltAPIError, match='one request every 5 seconds'):
        c.search('x')
    assert len(session.calls) == 3


def test_server_errors_and_timeouts_are_retried():
    import requests
    c, session, _ = client(requests.Timeout('slow'), Reply(503, 'down'),
                           Reply(text=ARTLIST))
    assert len(c.search('x')) == 2 and len(session.calls) == 3


def test_a_400_is_not_retried():
    c, session, _ = client(Reply(400, 'Bad parameter'))
    with pytest.raises(GdeltAPIError, match='400'):
        c.search('x')
    assert len(session.calls) == 1


def test_proxies_are_sent_and_must_be_a_dict():
    proxies = {'https': 'http://proxy.invalid:3128'}
    c, session, _ = client(Reply(text=ARTLIST), proxies=proxies)
    c.search('x')
    assert session.calls[0]['proxies'] == proxies
    with pytest.raises(TypeError, match='must be a dictionary'):
        GdeltDoc(proxies='nope')


def test_timelinetone_and_timelinelang_shapes_parse():
    """Shapes captured from the live service on 2026-12-20."""
    from gdelt.doc import GdeltDoc
    raw = ('{"query_details": {"title": "x", "date_resolution": "hour"}, '
           '"timeline": [ { "series": "Average Tone", "data": ['
           '{ "date": "20261214T170000Z", "value": 0.3487 },'
           '{ "date": "20261215T030000Z", "value": 2.1855 }]},'
           '{ "series": "Italian Volume Intensity", "data": ['
           '{ "date": "20261214T170000Z", "value": 2.8302 }]}]}')
    frame = GdeltDoc()._timeline(GdeltDoc._load(raw))
    assert list(frame.columns) == ['date', 'series', 'value']
    assert len(frame) == 3
    assert set(frame['series']) == {'Average Tone', 'Italian Volume Intensity'}
    assert str(frame['date'].dt.tz) == 'UTC'


def test_timelinevolraw_keeps_the_norm_column():
    """Shape captured from the live service on 2026-12-20."""
    from gdelt.doc import GdeltDoc
    raw = ('{"query_details": {"title": "x"}, "timeline": [ { "series": '
           '"Article Count", "data": [{ "date": "20261214T170000Z", '
           '"value": 29, "norm": 2812},{ "date": "20261215T030000Z", '
           '"value": 4, "norm": 617}]}]}')
    frame = GdeltDoc()._timeline(GdeltDoc._load(raw))
    assert list(frame['value']) == [29, 4]
    assert list(frame['norm']) == [2812, 617]
