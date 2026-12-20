"""GDELT names its files in UTC, so "today" and "the latest file" must be
worked out in UTC whatever time zone this computer is in. These tests pin the
clock so they cannot fail near midnight."""
import datetime
import time

import pytest

import gdelt.dateFuncs as dateFuncs
from gdelt.dateFuncs import _dateRanger, _gdeltRangeString

NOW = datetime.datetime(2026, 12, 20, 17, 11, 30)  # 17:11 UTC


@pytest.fixture
def pinned(monkeypatch):
    monkeypatch.setattr(dateFuncs, '_now', lambda: NOW)


def test_latest_slice_is_fifteen_minutes_behind_utc_now(pinned):
    got = _gdeltRangeString(_dateRanger(['2026-12-20']), coverage=False,
                            version=2)
    assert got == '20261220164500'


def test_coverage_for_today_stops_at_current_slice(pinned):
    got = list(_gdeltRangeString(_dateRanger(['2026-12-20']), coverage=True,
                                 version=2))
    assert got[0] == '20261220000000'
    assert got[-1] == '20261220170000'
    assert len(got) == 17 * 4 + 1


def test_coverage_for_past_day_is_all_96_slices(pinned):
    got = list(_gdeltRangeString(_dateRanger(['2026-12-19']), coverage=True,
                                 version=2))
    assert len(got) == 96
    assert got[0] == '20261219000000' and got[-1] == '20261219234500'
    assert len(set(got)) == 96


@pytest.mark.parametrize('zone', ['America/Los_Angeles', 'Pacific/Auckland',
                                  'Asia/Kolkata', 'UTC'])
def test_now_is_utc_in_any_time_zone(zone, monkeypatch):
    if not hasattr(time, 'tzset'):
        pytest.skip('tzset is not available on Windows')
    monkeypatch.setenv('TZ', zone)
    time.tzset()
    try:
        utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        assert abs((dateFuncs._now() - utc).total_seconds()) < 5
    finally:
        monkeypatch.undo()
        time.tzset()
