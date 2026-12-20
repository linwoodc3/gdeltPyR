"""The files that ship inside the package, and the promise that importing
gdelt never touches the network."""
import os
import subprocess
import sys

import pandas as pd
import pytest

import gdelt
from gdelt.helpers import DATA_DIR, _rooturl, _tableinfo, _testdate

# (file, number of columns GDELT documents for that table)
SCHEMAS = [('events1.csv', 58), ('events2.csv', 61), ('mentions.csv', 16),
           ('gkg1.csv', 11), ('gkg2.csv', 27)]


@pytest.mark.parametrize('name,width', SCHEMAS)
def test_schema_has_the_documented_number_of_columns(name, width):
    names = pd.read_csv(os.path.join(DATA_DIR, name))['name']
    assert len(names) == width
    assert names.is_unique and names.notnull().all()


def test_event_schema_anchor_columns_have_not_moved():
    names = pd.read_csv(os.path.join(DATA_DIR, 'events2.csv'))['name'].tolist()
    # users and the CAMEO insert depend on these positions
    assert names[0] == 'GLOBALEVENTID' and names[26] == 'EventCode'
    assert names[-1] == 'SOURCEURL' and 'ActionGeo_Lat' in names


def test_every_bundled_file_is_where_the_package_expects_it():
    expected = {'cameoCodes.json', 'events1.csv', 'events2.csv', 'gkg1.csv',
                'gkg2.csv', 'mentions.csv', 'iatv.csv', 'visualgkg.csv'}
    assert expected <= set(os.listdir(DATA_DIR))
    assert os.path.dirname(gdelt.__file__) in DATA_DIR


def test_import_never_touches_the_network():
    """Run in a fresh interpreter with sockets disabled."""
    code = (
        "import socket\n"
        "def deny(*a, **k): raise OSError('network is off')\n"
        "socket.socket.connect = deny\n"
        "socket.getaddrinfo = deny\n"
        "import gdelt\n"
        "gd = gdelt.gdelt(version=2)\n"
        "assert len(gdelt.base.codes) == 311\n"
        "print('ok')\n")
    done = subprocess.run([sys.executable, '-c', code], capture_output=True,
                          text=True, cwd=os.path.dirname(DATA_DIR) + '/..')
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == 'ok'
    assert done.stderr == ''  # no stray prints or warnings on import


@pytest.mark.parametrize('table', ['cameo', 'events', 'gkg', 'vgkg', 'iatv',
                                   'mentions', 'cloudviz', 'vision', 'graph'])
def test_schema_method_returns_a_frame_for_every_documented_table(table):
    assert len(gdelt.gdelt(version=2).schema(table)) > 5


def test_schema_method_rejects_unknown_tables():
    with pytest.raises(ValueError, match='not a valid table name'):
        _tableinfo('nonsense')


def test_v1_has_no_mentions_schema():
    with pytest.raises(ValueError):
        _tableinfo('mentions', version=1)


@pytest.mark.parametrize('stamp,year', [('1980', 1980), ('201603', 2016),
                                        ('20160301', 2016)])
def test_testdate_reads_short_gdelt_dates(stamp, year):
    assert _testdate(stamp).year == year


def test_rooturl_pulls_the_host_from_a_news_url():
    row = {'SOURCEURL': 'https://www.example.co.uk/news/story.html'}
    assert _rooturl(row) == 'www.example.co.uk'
    assert _rooturl({'SOURCEURL': 'http://a.b.com/x'}) == 'a.b.com'
