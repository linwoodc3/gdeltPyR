"""Shared test tools.

``FakeGdelt`` stands in for the GDELT file server. It answers every url
GDELT would, with a small synthetic file built from the bundled schema, and
can be told to misbehave (404, 503, timeouts, cut-off zips) so the download
code is tested the way it fails in real life, with no network and no
pickled sample data to go stale.
"""
import csv
import gzip
import io
import re
import threading
import zipfile

import pandas as pd
import pytest
import requests

import gdelt.parallel as parallel
from gdelt.helpers import DATA_DIR

ROWS_PER_FILE = 5
EVENT_CODES = ['010', '043', '190', '036', '999']  # 999 is not a CAMEO code
# Visual GKG rows in the layout GDELT publishes (name<FIELD>score<FIELD>id)
IMAGE_LABELS = ['Flood<FIELD>0.95<FIELD>/m/01<RECORD>Water<FIELD>0.80<FIELD>/m/02',
                'Person<FIELD>0.99<FIELD>/m/03<RECORD>Flood<FIELD>0.40<FIELD>/m/01',
                'Building<FIELD>0.90<FIELD>/m/04', '', 'Fire<FIELD>0.85<FIELD>/m/05']
IMAGE_OCR = ['', 'Welcome to Town\\n<RECORD>Welcome<RECORD>to<RECORD>Town',
             'RED CROSS relief', '', '']


def schema(name):
    """Column names from the bundled schema file, e.g. 'events2'."""
    return pd.read_csv('{}/{}.csv'.format(DATA_DIR, name))['name'].tolist()


def _stamp(url):
    found = re.search(r'/(\d{4,14})', url)
    return found.group(1) if found else '20210201000000'


def make_frame(table, version, url='', rows=ROWS_PER_FILE, serial=0):
    """A synthetic table with exactly the shape GDELT publishes."""
    name = {('events', 2): 'events2', ('events', 1): 'events1',
            ('mentions', 2): 'mentions', ('gkg', 2): 'gkg2',
            ('vgkg', 2): 'visualgkg',
            ('gkg', 1): 'gkg1'}[(table, version)]
    cols = schema(name)
    stamp = _stamp(url)
    data = {c: [''] * rows for c in cols}
    codes = [EVENT_CODES[i % len(EVENT_CODES)] for i in range(rows)]
    fill = {
        'GLOBALEVENTID': [str(serial * 1000 + i) for i in range(rows)],
        'SQLDATE': [stamp[:8]] * rows,
        'EventCode': codes,
        'EventBaseCode': [c[:3] for c in codes],
        'EventRootCode': [c[:2] for c in codes],
        'ActionGeo_Lat': [str(10.5 + i) for i in range(rows)],
        'ActionGeo_Long': [str(20.5 + i) for i in range(rows)],
        'SOURCEURL': ['https://www.example.com/a/%d' % i for i in range(rows)],
        'DATEADDED': [stamp] * rows,
        'DATE': [stamp] * rows,
        'GKGRECORDID': ['%s-%d' % (stamp, i) for i in range(rows)],
        'DocumentIdentifier': ['https://www.example.com/a/%d' % i
                               for i in range(rows)],
        'ImageURL': ['https://img.example.com/%s-%d.jpg' % (stamp, i)
                     for i in range(rows)],
        'Labels': IMAGE_LABELS[:rows] + [''] * max(0, rows - len(IMAGE_LABELS)),
        'OCR': IMAGE_OCR[:rows] + [''] * max(0, rows - len(IMAGE_OCR)),
        'RawJSON': ['{"responses": []}'] * rows,
    }
    for col, values in fill.items():
        if col in data:
            data[col] = values
    frame = pd.DataFrame(data, columns=cols)
    return frame


def zipped(frame, header=False, inner='file.csv'):
    body = frame.to_csv(sep='\t', header=header, index=False)
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(inner, body)
    return out.getvalue()


class FakeResponse(object):
    def __init__(self, status=200, content=b'', headers=None, url=''):
        self.status_code = status
        self.content = content
        self.headers = headers or {}
        self.url = url


class FakeGdelt(object):
    """Pretend GDELT file server. ``script`` queues misbehavior for urls
    containing a piece of text: 404, 503, 'timeout', 'truncated', 'empty'."""

    def __init__(self):
        self.calls = []
        self.proxies_seen = []
        self._scripts = {}
        self._lock = threading.Lock()

    def script(self, fragment, *behaviors):
        self._scripts[fragment] = list(behaviors)

    def _payload(self, url):
        stamp = _stamp(url)
        serial = int(stamp[-6:] or 0) % 997
        if '.export.CSV.zip' in url or re.search(r'/events/\d+(\.zip)', url):
            version = 1 if '/events/' in url else 2
            return zipped(make_frame('events', version, url, serial=serial))
        if '.mentions.CSV.zip' in url:
            return zipped(make_frame('mentions', 2, url, serial=serial))
        if '.imagetags.csv.gz' in url:
            frame = make_frame('vgkg', 2, url, serial=serial)
            return gzip.compress(frame.to_csv(
                sep='\t', header=False, index=False,
                quoting=csv.QUOTE_NONE).encode('utf-8'))
        if '.gkg.csv.zip' in url:
            if '/gkg/' in url:  # GDELT 1.0 GKG files carry a header row
                return zipped(make_frame('gkg', 1, url, serial=serial),
                              header=True)
            return zipped(make_frame('gkg', 2, url, serial=serial))
        raise AssertionError('FakeGdelt was asked for an unknown url ' + url)

    def get(self, url, proxies=None, timeout=None, **kwargs):
        with self._lock:
            self.calls.append(url)
            self.proxies_seen.append(proxies)
            step = 'ok'
            for fragment, queue in self._scripts.items():
                if fragment in url and queue:
                    step = queue.pop(0)
                    break
        if step == 'ok':
            return FakeResponse(200, self._payload(url), url=url)
        if step == 'timeout':
            raise requests.Timeout('read timed out')
        if step == 'truncated':
            return FakeResponse(200, self._payload(url)[:40], url=url)
        if step == 'empty':
            return FakeResponse(200, zipped(pd.DataFrame()), url=url)
        return FakeResponse(int(step), b'', url=url)

    def count(self, fragment):
        return sum(fragment in u for u in self.calls)


@pytest.fixture
def server(monkeypatch):
    """Route every download to a FakeGdelt and skip the waits between
    retries."""
    fake = FakeGdelt()
    monkeypatch.setattr(parallel, '_session', lambda: fake)
    monkeypatch.setattr(parallel.time, 'sleep', lambda s: None)
    return fake
