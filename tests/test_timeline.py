"""topic_timeline: one daily frame from quotes, TV and articles, with stand-in
clients so every number is known."""
import datetime

import pandas as pd
import pytest

import gdelt
from gdelt import topic_timeline
from gdelt.doc import GdeltAPIError
from gdelt.timeline import scaled


class FakeQuotes(object):
    """2 quotes (2 articles) on the 10th, 3 quotes (2 articles) on the 11th,
    no files at all on the 12th. Files on the 10th at 12:01, 12:02 and 13:01
    (the 13:00 hour has files but nothing matched)."""

    def __init__(self):
        self.calls = []
        self.found = 0
        self.found_times = []

    def quotes(self, day, query=None, where='any', languages=None, errors='warn'):
        self.calls.append((day, query, where, languages))
        data = {datetime.date(2026, 12, 10): ['a', 'b'],
                datetime.date(2026, 12, 11): ['a', 'a', 'b']}
        urls = data.get(day)
        self.found = 0 if urls is None else 2
        stamps = {datetime.date(2026, 12, 10): [
            (12, 1), (12, 2), (13, 1)], datetime.date(2026, 12, 11): [(8, 5)]}
        self.found_times = [datetime.datetime(day.year, day.month, day.day, h, m)
                            for h, m in stamps.get(day, [])]
        when = {datetime.date(2026, 12, 10): ['2026-12-10 12:01', '2026-12-10 12:02'],
                datetime.date(2026, 12, 11): ['2026-12-11 08:05'] * 3}
        return pd.DataFrame({'url': urls or [],
                             'date': pd.to_datetime(when.get(day, []), utc=True)})


class FakeTV(object):
    def mentions(self, query, start, end, channels=None, kind='speech',
                 errors='warn', freq='D'):
        if freq == 'H':
            return pd.DataFrame({
                'hour': pd.to_datetime(['2026-12-10 12:00', '2026-12-10 12:00',
                                        '2026-12-10 13:00'], utc=True),
                'channel': ['CNN', 'FOX', 'CNN'], 'mentions': [3, 1, 0],
                'broadcasts': [1, 1, 1],
                'airtime_seconds': [3600, 1800, 3600]})
        # the 12th is missing at GDELT (no inventory), so it is left out
        return pd.DataFrame({
            'date': pd.to_datetime(['2026-12-10', '2026-12-10',
                                    '2026-12-11', '2026-12-11']),
            'channel': ['CNN', 'FOX', 'CNN', 'FOX'],
            'mentions': [4, 2, 10, 0],
            'broadcasts': [20, 20, 20, 20],
            'airtime_seconds': [7200, 3600, 3600, 3600]})


class FakeDoc(object):
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def search(self, query, mode=None, start=None, end=None, **kw):
        self.calls.append((query, mode, start, end))
        if self.error:
            raise self.error
        return pd.DataFrame({
            'date': pd.to_datetime(['2026-12-10 01:00', '2026-12-10 02:00',
                                    '2026-12-11 05:00'], utc=True),
            'series': 'Article Count', 'value': [10, 30, 20],
            'norm': [1000, 1000, 500]})


def run(**kw):
    args = dict(query='ceasefire', start='2026-12-10', end='2026-12-12',
                channels=['CNN', 'FOX'], quotes=FakeQuotes(), tv=FakeTV(),
                doc=FakeDoc())
    args.update(kw)
    with _quiet():
        return topic_timeline(**args)


class _quiet(object):
    def __enter__(self):
        import warnings
        self._w = warnings.catch_warnings()
        self._w.__enter__()
        warnings.simplefilter('ignore')

    def __exit__(self, *a):
        return self._w.__exit__(*a)


def test_one_row_per_utc_day_with_all_columns():
    t = run()
    assert list(t.index) == list(pd.to_datetime(['2026-12-10', '2026-12-11',
                                                 '2026-12-12']))
    assert list(t.columns) == ['quotes', 'quote_articles', 'tv_mentions',
                               'tv_airtime_hours', 'tv_per_hour', 'articles',
                               'articles_share', 'articles_hours']
    assert t.index.name == 'date' and t.attrs['problems'] == []


def test_quote_counts_and_distinct_articles():
    t = run()
    assert list(t['quotes'][:2]) == [2, 3]
    assert list(t['quote_articles'][:2]) == [2, 2]


def test_a_day_with_no_quote_files_is_unknown_not_zero():
    t = run()
    assert pd.isna(t.loc['2026-12-12', 'quotes'])


def test_tv_is_summed_over_channels_and_normalized_by_airtime():
    t = run()
    assert list(t['tv_mentions'][:2]) == [6, 10]
    assert t.loc['2026-12-10', 'tv_airtime_hours'] == pytest.approx(3.0)
    assert t.loc['2026-12-10', 'tv_per_hour'] == pytest.approx(2.0)
    assert t.loc['2026-12-11', 'tv_per_hour'] == pytest.approx(5.0)
    assert pd.isna(t.loc['2026-12-12', 'tv_mentions'])      # a gap, not zero


def test_articles_are_summed_per_day_with_a_share_of_the_day():
    t = run()
    assert list(t['articles'][:2]) == [40, 20]
    assert t.loc['2026-12-10', 'articles_share'] == pytest.approx(40 / 2000)
    assert t.loc['2026-12-11', 'articles_share'] == pytest.approx(20 / 500)


def test_articles_hours_says_how_much_of_the_day_the_service_returned():
    t = run()
    assert list(t['articles_hours'][:2]) == [2, 1]


def test_doc_gets_a_quoted_phrase_and_the_whole_range():
    doc = FakeDoc()
    run(query='climate change', doc=doc)
    query, mode, start, end = doc.calls[0]
    assert query == '"climate change"' and mode == 'timelinevolraw'
    assert start == datetime.datetime(2026, 12, 10)
    assert end == datetime.datetime(2026, 12, 12, 23, 59, 59)


def test_a_failing_source_is_skipped_and_noted_the_rest_still_return():
    t = run(doc=FakeDoc(error=GdeltAPIError('429')))
    assert 'articles' not in t.columns and 'quotes' in t.columns
    assert len(t.attrs['problems']) == 1
    assert t.attrs['problems'][0].startswith('articles')


def test_tv_is_skipped_without_channels():
    t = run(channels=None)
    assert 'tv_mentions' not in t.columns
    assert t.attrs['problems'][0].startswith('tv: no channels')


def test_sources_selects_what_runs():
    q = FakeQuotes()
    t = run(sources=['tv'], quotes=q)
    assert q.calls == [] and list(t.columns)[0] == 'tv_mentions'


def test_quote_options_are_passed_through():
    q = FakeQuotes()
    run(quotes=q, languages='english', quote_where='quote')
    assert q.calls[0][2:] == ('quote', 'english')


def test_articles_older_than_the_doc_window_are_skipped_with_a_reason():
    t = run(start='2026-01-01', end='2026-01-02', sources=['articles'])
    assert 'articles' not in t.columns
    assert 'last 90 days' in t.attrs['problems'][0]


def test_before_2020_quotes_are_skipped():
    t = run(start='2019-06-01', end='2019-06-02', sources=['quotes'])
    assert 'quotes' not in t.columns and 'starts on 2020' in t.attrs['problems'][0]


def test_bad_input_is_refused():
    with pytest.raises(ValueError, match='before'):
        topic_timeline('x', '2026-12-12', '2026-12-10')
    with pytest.raises(ValueError, match='Unknown sources'):
        topic_timeline('x', '2026-12-10', sources=['radio'])


def test_scaled_puts_each_column_on_zero_to_one():
    t = run()
    s = scaled(t[['quotes', 'tv_per_hour']])
    assert s['quotes'].max() == 1.0 and s['tv_per_hour'].max() == 1.0
    assert s.loc['2026-12-10', 'quotes'] == pytest.approx(2 / 3)


def test_exported_from_the_package():
    assert gdelt.topic_timeline is topic_timeline


# ---- hourly -----------------------------------------------------------------

def hourly(**kw):
    kw.setdefault('start', '2026-12-10')
    kw.setdefault('end', '2026-12-11')
    return run(freq='H', **kw)


def test_hourly_has_one_utc_row_per_hour():
    t = hourly()
    assert len(t) == 48 and t.index.name == 'hour'
    assert str(t.index.tz) == 'UTC'
    assert t.index[0] == pd.Timestamp('2026-12-10 00:00', tz='UTC')
    assert t.index[-1] == pd.Timestamp('2026-12-11 23:00', tz='UTC')


def test_hourly_quotes_known_hours_count_and_unknown_hours_are_empty():
    t = hourly()
    noon = pd.Timestamp('2026-12-10 12:00', tz='UTC')
    assert t.loc[noon, 'quotes'] == 2 and t.loc[noon, 'quote_articles'] == 2
    # files existed at 13:01 but nothing matched: zero, not unknown
    assert t.loc[noon + datetime.timedelta(hours=1), 'quotes'] == 0
    # no file at all that hour: unknown
    assert pd.isna(t.loc[noon + datetime.timedelta(hours=2), 'quotes'])
    assert t.loc[pd.Timestamp('2026-12-11 08:00', tz='UTC'), 'quotes'] == 3


def test_hourly_tv_divides_by_that_hours_airtime():
    t = hourly()
    noon = pd.Timestamp('2026-12-10 12:00', tz='UTC')
    assert t.loc[noon, 'tv_mentions'] == 4
    assert t.loc[noon, 'tv_airtime_hours'] == pytest.approx(1.5)
    assert t.loc[noon, 'tv_per_hour'] == pytest.approx(4 / 1.5)
    assert pd.isna(t.loc[noon + datetime.timedelta(hours=5), 'tv_mentions'])


def test_hourly_articles_are_per_hour_and_have_no_hours_column():
    t = hourly()
    assert 'articles_hours' not in t.columns
    assert t.loc[pd.Timestamp('2026-12-10 01:00', tz='UTC'), 'articles'] == 10
    assert pd.isna(t.loc[pd.Timestamp('2026-12-10 03:00', tz='UTC'), 'articles'])


def test_freq_must_be_d_or_h():
    with pytest.raises(ValueError, match="'D' or 'H'"):
        topic_timeline('x', '2026-12-10', freq='W')
