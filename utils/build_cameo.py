"""Rebuild gdelt/data/cameoCodes.json from GDELT's official lookup files.

Sources (saved in utils/cameo_sources/ so the build and the guard test work
offline):
    https://www.gdeltproject.org/data/lookups/CAMEO.eventcodes.txt
    https://www.gdeltproject.org/data/lookups/CAMEO.goldsteinscale.txt

Run from the repo root:  python utils/build_cameo.py
To refresh the sources first:  python utils/build_cameo.py --download
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "utils" / "cameo_sources"
OUT = ROOT / "gdelt" / "data" / "cameoCodes.json"
URL = "https://www.gdeltproject.org/data/lookups/"

# GDELT's files have known flaws. Fix them here, in the open, and nowhere else.
OVERRIDES = {
    "044": "Meet at a \u201cthird\u201d location",  # source: garbled quote marks
    "033": "Express intent to provide material aid, not specified below",  # source: "matyerial"
    # source text has "106:[-5.0] Demand withdrawal" pasted onto this label
    "1056": "Demand de-escalation of military engagement",
}
# Rows the official files lost. 106 is the row pasted into the 1056 label
# above; the earlier gdeltPyR table carried it with the same score.
EXTRA_ROWS = {
    "106": ("Demand withdrawal", -5.0),
}


def _read(name):
    rows = {}
    with open(SRC / name, encoding="utf-8", newline="") as fh:
        for i, row in enumerate(csv.reader(fh, delimiter="\t")):
            if i == 0 or len(row) < 2:
                continue
            rows[row[0].strip()] = " ".join(row[1].split())
    return rows


def build():
    desc = _read("CAMEO.eventcodes.txt")
    gold = _read("CAMEO.goldsteinscale.txt")
    if set(desc) != set(gold):
        raise SystemExit("Event code and Goldstein files list different codes: "
                         f"{sorted(set(desc) ^ set(gold))}")
    desc.update(OVERRIDES)
    for code, (label, score) in EXTRA_ROWS.items():
        desc[code] = label
        gold[code] = str(score)
    codes = sorted(desc)
    out = {
        "Description": {c: desc[c] for c in codes},
        "cameoCode": {c: c for c in codes},
        "GoldsteinScale": {c: float(gold[c]) for c in codes},
    }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"wrote {len(codes)} codes to {OUT}")


def download():
    import requests
    SRC.mkdir(parents=True, exist_ok=True)
    for name in ("CAMEO.eventcodes.txt", "CAMEO.goldsteinscale.txt"):
        r = requests.get(URL + name, timeout=30)
        r.raise_for_status()
        (SRC / name).write_bytes(r.content)
        print("downloaded", name)


if __name__ == "__main__":
    if "--download" in sys.argv:
        download()
    build()
