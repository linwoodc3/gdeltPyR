"""The CAMEO table must match GDELT's official lookup files.

utils/cameo_sources/ holds the official files; utils/build_cameo.py turns
them into gdelt/data/cameoCodes.json. Before this guard existed the table
had 36 codes missing and 57 wrong labels, and nobody noticed.
"""
import csv
import importlib.util
import json
import pathlib

import pandas as pd
import pytest

from gdelt.base import codes
from gdelt.helpers import DATA_DIR, _cameo_descriptions, _cameos, _load_codes

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'utils' / 'cameo_sources'

pytestmark = pytest.mark.skipif(not SRC.exists(),
                                reason='source checkout only (not in wheel)')


def official(name):
    with open(SRC / name, encoding='utf-8', newline='') as fh:
        rows = list(csv.reader(fh, delimiter='\t'))[1:]
    return {r[0].strip(): ' '.join(r[1].split()) for r in rows if len(r) > 1}


def test_every_official_code_is_present_with_the_official_label():
    labels = official('CAMEO.eventcodes.txt')
    assert len(labels) == 310
    ours = codes['Description'].to_dict()
    # 106 was lost from GDELT's files; build_cameo.py restores it
    assert set(ours) == set(labels) | {'106'}
    known_fixes = {'044', '033', '1056'}  # flaws in the official files
    wrong = {c: (ours[c], labels[c]) for c in labels
             if c not in known_fixes and ours[c] != labels[c]}
    assert wrong == {}


def test_goldstein_scores_match_the_official_file():
    scores = {c: float(v) for c, v in
              official('CAMEO.goldsteinscale.txt').items()}
    assert codes['GoldsteinScale'].drop('106').to_dict() == scores


def test_the_two_documented_fixes():
    assert codes.loc['044', 'Description'] == 'Meet at a “third” location'
    assert 'material aid' in codes.loc['033', 'Description']


def test_labels_are_clean_text():
    for code, label in codes['Description'].items():
        assert label == label.strip() and '  ' not in label, code
        assert label.isprintable() and '[' not in label, code


def test_the_json_is_exactly_what_the_build_script_makes(tmp_path):
    spec = importlib.util.spec_from_file_location(
        'build_cameo', ROOT / 'utils' / 'build_cameo.py')
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    build.OUT = tmp_path / 'cameoCodes.json'
    build.build()
    assert json.loads(build.OUT.read_text(encoding='utf-8')) == \
        json.load(open(DATA_DIR + '/cameoCodes.json', encoding='utf-8'))


def test_index_and_types_match_what_older_versions_returned():
    frame = _load_codes()
    assert list(frame.columns) == ['Description', 'cameoCode', 'GoldsteinScale']
    assert frame.index.name == 'cameoCode'
    assert frame['GoldsteinScale'].dtype == float
    assert frame.loc['010', 'cameoCode'] == '010'  # leading zero kept


def test_vectorized_lookup_gives_the_same_answers_as_the_row_lookup():
    event_codes = pd.Series(['010', '190', '1051', '999', '', '0', '20'])
    fast = _cameo_descriptions(event_codes, codes).tolist()
    slow = [_cameos(c, codes) for c in event_codes]
    assert fast == slow
