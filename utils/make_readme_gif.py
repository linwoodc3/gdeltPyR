"""Build docs/images/gdelt_week.gif: a week of GDELT events, six hours a frame.

    python utils/make_readme_gif.py 2026-12-13 [output.gif] [dpi] [days]

Needs matplotlib and pillow (not gdeltPyR dependencies). Dots are event
locations (ActionGeo_Lat/Long). Dim dots are events from earlier frames and\nbright dots are the newest six hours, so the map fills in as the week goes on.\nEach day is downloaded in turn and reduced to coordinates and time, so memory\nstays small; a week takes a few minutes.
Faint country borders come from Natural Earth (public domain), downloaded once
into ~/.cache/gdeltpyr/. Delete that file to fetch it again.
"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
import io
import json
import os
import urllib.request
import gdelt
from matplotlib.collections import LineCollection

BORDERS_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
               "master/geojson/ne_110m_admin_0_countries.geojson")
BORDERS_FILE = os.path.expanduser("~/.cache/gdeltpyr/ne_110m_admin_0_countries.geojson")

# (text, longitude, latitude): ocean names, placed in open water
OCEANS = [("NORTH PACIFIC OCEAN", -143, 28), ("SOUTH PACIFIC OCEAN", -118, -32),
          ("NORTH ATLANTIC OCEAN", -44, 31), ("SOUTH ATLANTIC OCEAN", -18, -28),
          ("INDIAN OCEAN", 82, -28), ("ARCTIC OCEAN", 20, 77),
          ("SOUTHERN OCEAN", -20, -56), ("NORTH PACIFIC OCEAN", 152, 22)]


def border_lines():
    """Country outlines as a list of (n, 2) arrays of lon/lat."""
    if not os.path.exists(BORDERS_FILE):
        os.makedirs(os.path.dirname(BORDERS_FILE), exist_ok=True)
        urllib.request.urlretrieve(BORDERS_URL, BORDERS_FILE)
    with open(BORDERS_FILE, encoding="utf-8") as handle:
        features = json.load(handle)["features"]
    lines = []
    for feature in features:
        geometry = feature["geometry"]
        polygons = (geometry["coordinates"] if geometry["type"] == "MultiPolygon"
                    else [geometry["coordinates"]])
        for polygon in polygons:
            for ring in polygon:
                lines.append(np.asarray(ring, dtype=float)[:, :2])
    return lines


BORDERS = border_lines()

day = sys.argv[1] if len(sys.argv) > 1 else "2026-12-13"
out = sys.argv[2] if len(sys.argv) > 2 else "docs/images/gdelt_week.gif"
DAYS = int(sys.argv[4]) if len(sys.argv) > 4 else 7
STEP = 6                       # hours per frame
DPI = int(sys.argv[3]) if len(sys.argv) > 3 else 273     # 273 gives 1920 px wide (HD); 200 gives about 1400
COLORS = 192

gd = gdelt.gdelt(version=2)
first = pd.Timestamp(day)
parts = []
for offset in range(DAYS):
    d = (first + pd.Timedelta(days=offset)).strftime("%Y %b %d")
    one = gd.Search(d, table="events", coverage=True, normcols=True)
    one = one[["actiongeolat", "actiongeolong", "dateadded"]].dropna()
    one["actiongeolat"] = one["actiongeolat"].astype("float32")
    one["actiongeolong"] = one["actiongeolong"].astype("float32")
    one["dt"] = pd.to_datetime(one["dateadded"].astype("int64").astype(str),
                               format="%Y%m%d%H%M%S")
    parts.append(one[["actiongeolat", "actiongeolong", "dt"]])
    print(d, len(one), "located events", flush=True)
ev = pd.concat(parts, ignore_index=True)
ev["hours"] = ((ev["dt"] - first).dt.total_seconds() // 3600).astype(int)
lat, lon = ev["actiongeolat"], ev["actiongeolong"]
ev = ev  # (hours since the first midnight, used to pick each frame's events)

BG, FG, DOT, NEW = "#0d1117", "#c9d1d9", "#2f81f7", "#f0f6fc"
LINE, SEA = "#262d36", "#3b4450"      # faint borders, fainter ocean names
rendered = []
for end in range(STEP, DAYS * 24 + 1, STEP):
    fig, ax = plt.subplots(figsize=(8.8, 4.8), dpi=DPI, facecolor=BG)
    ax.set_facecolor(BG)
    ax.add_collection(LineCollection(BORDERS, colors=LINE, linewidths=0.5, zorder=1))
    for name, x, y in OCEANS:
        ax.text(x, y, name, color=SEA, fontsize=6.2, ha="center", va="center",
                style="italic", family="monospace", zorder=2, clip_on=True)
    past = ev["hours"] < end - STEP
    now = (ev["hours"] >= end - STEP) & (ev["hours"] < end)
    ax.scatter(lon[past], lat[past], s=1.0, c=DOT, alpha=0.30, linewidths=0, zorder=3)
    ax.scatter(lon[now], lat[now], s=2.6, c=NEW, alpha=0.85, linewidths=0, zorder=4)
    ax.set_xlim(-180, 180); ax.set_ylim(-60, 80); ax.axis("off")
    stamp = first + pd.Timedelta(hours=end - STEP)
    window = "{}-{:02d}:00 UTC".format(stamp.strftime("%a %Y-%m-%d  %H:00"),
                                      (stamp.hour + STEP) % 24)
    ax.text(-178, 74, window, color=FG,
            fontsize=13, family="monospace", weight="bold")
    ax.text(-178, 66, f"{int((ev['hours'] < end).sum()):,} located events so far",
            color=FG, fontsize=9, family="monospace")
    ax.text(178, -58, "gdeltPyR  ·  data: The GDELT Project", color="#6e7681",
            fontsize=8, ha="right", family="monospace")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)
    rendered.append(Image.open(io.BytesIO(buf.getvalue())).convert("RGB"))

# one palette for every frame (built from the busiest frame) keeps the colors
# steady from frame to frame and the file small; no dithering keeps text sharp
palette = rendered[-1].quantize(colors=COLORS, method=Image.Quantize.MEDIANCUT,
                                dither=Image.Dither.NONE)
frames = [im.quantize(palette=palette, dither=Image.Dither.NONE)
          for im in rendered]

frames[0].save(out, save_all=True, append_images=frames[1:] + [frames[-1]] * 6,
               duration=250, loop=0, optimize=True)
print(out, len(ev), "events")
