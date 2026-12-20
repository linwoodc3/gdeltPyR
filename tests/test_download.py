"""How downloads fail. GDELT really has gaps, and networks really do time
out; the library has to tell the two apart and never lose data silently."""
import warnings

import pytest

import gdelt
from gdelt.parallel import GdeltDownloadError, _fetch, _mp_worker
from tests.conftest import ROWS_PER_FILE

DAY = ['2021 02 01']
SLICE = '20210201001500'


def covered(**kwargs):
    gd = gdelt.gdelt(version=2)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        df = gd.Search(DAY, coverage=True, **kwargs)
    return gd, df, [str(w.message) for w in caught]


def test_server_error_is_retried_and_the_data_arrives(server):
    server.script(SLICE, 503, 503)
    gd, df, messages = covered()
    assert len(df) == 96 * ROWS_PER_FILE
    assert server.count(SLICE) == 3
    assert gd.failed == [] and gd.missing == [] and messages == []


def test_timeout_is_retried(server):
    server.script(SLICE, 'timeout')
    _, df, _ = covered()
    assert len(df) == 96 * ROWS_PER_FILE


def test_cut_off_download_is_retried(server):
    server.script(SLICE, 'truncated')
    _, df, _ = covered()
    assert len(df) == 96 * ROWS_PER_FILE


def test_404_is_a_gap_in_gdelt_not_retried_and_reported(server):
    server.script(SLICE, 404)
    gd, df, messages = covered()
    assert server.count(SLICE) == 1
    assert len(df) == 95 * ROWS_PER_FILE
    assert [u.split('/')[-1][:14] for u in gd.missing] == [SLICE]
    assert gd.failed == []
    assert any(SLICE in m and 'does not have a url' in m for m in messages)


def test_empty_file_counts_as_missing(server):
    server.script(SLICE, 'empty')
    gd, df, _ = covered()
    assert len(gd.missing) == 1 and len(df) == 95 * ROWS_PER_FILE


def test_persistent_failure_keeps_the_rest_and_says_what_failed(server):
    server.script(SLICE, 503, 503, 503, 503)
    gd, df, messages = covered()
    assert len(df) == 95 * ROWS_PER_FILE
    assert len(gd.failed) == 1
    url, reason = gd.failed[0]
    assert SLICE in url and '503' in reason
    assert any(SLICE in m and 'did not return data' in m for m in messages)


def test_errors_raise_stops_instead_of_returning_partial_data(server):
    server.script(SLICE, 503, 503, 503, 503)
    with pytest.raises(GdeltDownloadError, match='1 of 96'):
        gdelt.gdelt(version=2).Search(DAY, coverage=True, errors='raise')


def test_errors_raise_does_not_fire_for_real_gaps(server):
    server.script(SLICE, 404)
    gd, df, _ = covered(errors='raise')
    assert len(gd.missing) == 1 and len(df) == 95 * ROWS_PER_FILE


def test_retries_can_be_turned_off(server):
    server.script(SLICE, 503)
    gd, _, _ = covered(retries=0)
    assert len(gd.failed) == 1 and server.count(SLICE) == 1


def test_everything_missing_raises_the_no_data_error(server):
    server.script('2021', *[404] * 5)
    with pytest.raises(ValueError, match='returned no data'):
        gdelt.gdelt(version=2).Search(DAY)


def test_a_long_list_of_gaps_gets_one_summary_warning(server):
    for hour in range(0, 5):  # 20 missing slices
        server.script('20210201%02d' % hour, 404, 404, 404, 404)
    gd, df, messages = covered()
    assert len(gd.missing) == 20 and len(df) == 76 * ROWS_PER_FILE
    assert len(messages) == 1 and '20 of 96' in messages[0]


@pytest.mark.parametrize('table', ['events', 'mentions', 'gkg'])
def test_proxies_reach_every_table(server, table):
    """Issue #79 neighbour: the gkg and mentions path used to drop proxies."""
    proxies = {'https': 'http://proxy.invalid:3128'}
    gdelt.gdelt(version=2, proxies=proxies).Search(DAY, table=table)
    assert server.proxies_seen == [proxies]


def test_worker_helper_still_returns_a_frame_or_none(server):
    url = 'https://data.gdeltproject.org/gdeltv2/%s.export.CSV.zip' % SLICE
    assert len(_mp_worker(url, table='events')) == ROWS_PER_FILE
    server.script(SLICE, 404)
    with pytest.warns(UserWarning, match=SLICE):
        assert _mp_worker(url, table='events') is None


def test_fetch_never_raises_on_network_trouble(server):
    server.script(SLICE, 'timeout', 'timeout', 'timeout', 'timeout')
    result = _fetch('https://data.gdeltproject.org/gdeltv2/%s.export.CSV.zip'
                    % SLICE, table='events')
    assert result.status == 'failed' and 'Timeout' in result.reason
