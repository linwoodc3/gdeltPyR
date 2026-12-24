"""The bundled TV channel catalog: lookups, code reuse, and annotate()."""
import pandas as pd
import pytest

from gdelt import tv_metadata as tm


def test_inventory_counts_and_types():
    c = tm.pull()
    assert len(c) == 171 and c['channel_code'].is_unique
    assert c['open_ended_inventory'].sum() == 118
    assert c['documented_end'].isna().equals(c['open_ended_inventory'])
    assert c['documented_start'].notna().all()
    assert c['description'].notna().all() and c['description'].is_unique


def test_filters_take_values_and_lists():
    assert set(tm.pull(channel_code=['cnn', 'RT'])['channel_code']) == {'CNN', 'RT'}
    sc = tm.pull('editorial_candidates', assessment_year=2026,
                 classification='SC')
    assert len(sc) and set(sc['assessment_year']) == {2026}
    assert len(tm.pull(open_ended_inventory=False)) == 53
    assert set(tm.pull(documented_start='2009-07-02')['channel_code']) >= {'CNN'}
    for bad in (lambda: tm.pull('nope'), lambda: tm.pull(nope=1),
                lambda: tm.channel_info('NOPE')):
        with pytest.raises(ValueError):
            bad()


def test_search_is_literal_and_ignores_case():
    assert {'CTV', 'TTV'} <= set(tm.search('TAIWAN')['channel_code'])
    assert tm.search('(audio only)')['channel_code'].tolist() == ['CCTV13', 'CCTV1']


def test_caller_cannot_change_the_bundled_tables():
    mine = tm.pull()
    mine['source_name'] = 'x'
    assert (tm.pull()['source_name'] != 'x').all()


def test_classifications_match_the_source_and_are_never_verified():
    org = tm.pull('organizations').set_index('smm_id')
    rows = tm.pull('editorial_candidates')
    for r in rows.itertuples():
        assert org.at[r.smm_id, 'class_%d' % r.assessment_year] == r.classification
    assert not rows['historical_channel_relationship_verified'].any()


def test_a_reused_code_gets_the_broadcaster_of_that_day():
    def irinn(day):
        f = tm.channels_on(day)
        return f[f['channel_code'] == 'IRINN']
    old = irinn('2022-12-01').iloc[0]
    assert old['source_name'] == 'Iran International'
    assert pd.isna(old['smm_entity']) and pd.isna(old['owner'])
    assert 'not IRINN' in old['description']
    assert irinn('2023-01-28').iloc[0]['source_name'] == 'Iran International'
    assert irinn('2023-01-29').iloc[0]['source_name'] == 'IRINN'
    assert irinn('2020-01-01').empty
    assert len(tm.channel_info('irinn')['identity_periods']) == 3


def test_annotate_keeps_rows_and_order_and_uses_each_rows_year():
    m = pd.DataFrame({
        'date': pd.to_datetime(['2022-05-01', '2026-05-01', '2026-05-01',
                                '2022-12-01', '2015-01-01', '2026-05-01']),
        'channel': ['CNA', 'CNA', 'CNN', 'IRINN', 'IRINN', 'NOT_A_CODE'],
        'mentions': range(6)}, index=[9, 9, 3, 2, 1, 0])
    a = tm.annotate(m)
    assert a.index.equals(m.index) and a['mentions'].tolist() == list(range(6))
    assert a['classification'].tolist()[:2] == ['SC', 'CaPu']
    assert a['source_name'].tolist()[2:5] == ['CNN', 'Iran International', 'IRINN']
    assert a['editorial_line'].isna().tolist() == [False, False, True, True, True, True]
    assert pd.isna(a['source_name'].iloc[5])
    assert 'not IRINN' in a['description'].iloc[3]
    assert a['description'].iloc[2].startswith('CNN is')
    assert list(m.columns) == ['date', 'channel', 'mentions']   # input untouched


def test_annotate_with_hours_no_dates_and_a_fixed_year():
    h = pd.DataFrame({'hour': pd.to_datetime(['2026-12-17T03:00Z']),
                      'channel': ['RT']})
    assert tm.annotate(h)['editorial_line'].tolist() == ['controlled']
    plain = pd.DataFrame({'channel': ['CNA', 'YEMENTV']})
    assert tm.annotate(plain)['classification'].tolist() == ['CaPu', 'SC']
    assert tm.annotate(plain, year=2022)['classification'].tolist() == ['SC', 'SC']
    assert tm.annotate(plain.iloc[:0]).empty
    for bad in (dict(year=2021), dict(channel='x'), dict(date='x')):
        with pytest.raises(ValueError):
            tm.annotate(plain, **bad)
    with pytest.raises(ValueError, match='already has'):
        tm.annotate(tm.annotate(plain))


def test_annotate_reads_what_mentions_returns(monkeypatch):
    """Column names come from GdeltTV itself, so a rename there fails here."""
    from gdelt import GdeltTV
    inv = pd.DataFrame({'id': ['a'], 'channel': ['FRANCE24'], 'duration': [60],
                        'speech_url': [None],
                        'start_utc': pd.to_datetime(['2026-12-17T01:00Z'])})
    monkeypatch.setattr(GdeltTV, 'inventory', lambda self, *a, **k: inv)
    for freq in ('D', 'H'):
        m = GdeltTV().mentions('x', '2026-12-17', channels=['FRANCE24'], freq=freq)
        assert tm.annotate(m)['editorial_line'].tolist() == ['independent']
