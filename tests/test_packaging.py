"""Build the wheel, install it into a clean environment away from the source
tree, and use it with the network off. This is the test that would have
caught the data files being left out of the package.

Slow (about 30 seconds), so it runs in CI and on request:  pytest -m packaging
"""
import glob
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.packaging
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SMOKE = '''
import socket
def deny(*a, **k): raise OSError("network is off")
socket.socket.connect = deny
socket.getaddrinfo = deny
import os, gdelt
assert "site-packages" in gdelt.__file__, gdelt.__file__
assert len(gdelt.base.codes) == 311
gd = gdelt.gdelt(version=2)
for t in ("cameo", "events", "gkg", "mentions", "vision", "iatv"):
    assert len(gd.schema(t)) > 5, t
from gdelt import GdeltDoc, GdeltQuotes, GdeltTV
GdeltDoc(); GdeltTV(); GdeltQuotes()
from gdelt.vision import find_images
from gdelt.tv import normalize
assert normalize("Trump's") == "trump s"
from gdelt import tv_metadata
assert len(tv_metadata.pull()) == 171
assert os.path.exists(os.path.join(tv_metadata.TV_DIR, "NOTICE.txt"))
for t in tv_metadata.TABLES:
    assert len(tv_metadata.pull(t)), t
print("wheel ok", gdelt.__version__)
'''


def run(args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, **kwargs)


def test_built_wheel_installs_and_works_offline(tmp_path):
    pytest.importorskip('build')
    built = run([sys.executable, '-m', 'build', '--wheel', '--outdir',
                 str(tmp_path / 'dist'), ROOT])
    assert built.returncode == 0, built.stderr[-2000:]
    wheel = glob.glob(str(tmp_path / 'dist' / '*.whl'))[0]

    venv = tmp_path / 'venv'
    # reuse the installed pandas/numpy so this needs no network
    assert run([sys.executable, '-m', 'venv', '--system-site-packages',
                str(venv)]).returncode == 0
    py = str(venv / ('Scripts' if os.name == 'nt' else 'bin') / 'python')
    installed = run([py, '-m', 'pip', 'install', '--no-deps',
                     '--force-reinstall', wheel])
    assert installed.returncode == 0, installed.stderr[-2000:]

    smoke = run([py, '-I', '-c', SMOKE], cwd=str(tmp_path))
    assert smoke.returncode == 0, smoke.stderr[-2000:]
    assert 'wheel ok' in smoke.stdout
