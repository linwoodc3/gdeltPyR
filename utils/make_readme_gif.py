"""Build docs/images/gdelt_day.gif: one UTC day of GDELT events, hour by hour.

    python utils/make_readme_gif.py 2026-12-15

Needs matplotlib and pillow (not gdeltPyR dependencies). Dots are event
locations (ActionGeo_Lat/Long); brightness builds up as the day goes on.
"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
import io
import gdelt

day = sys.argv[1] if len(sys.argv) > 1 else "2026-12-15"
out = sys.argv[2] if len(sys.argv) > 2 else "docs/images/gdelt_day.gif"

ev = gdelt.gdelt(version=2).Search(day, table="events", coverage=True,
                                   normcols=True)
ev = ev.dropna(subset=["actiongeolat", "actiongeolong"])
ev["dt"] = pd.to_datetime(ev["dateadded"].astype(str), format="%Y%m%d%H%M%S")
ev["hour"] = ev["dt"].dt.hour
lat, lon = ev["actiongeolat"].astype(float), ev["actiongeolong"].astype(float)

BG, FG, DOT, NEW = "#0d1117", "#c9d1d9", "#2f81f7", "#f0f6fc"
frames = []
for h in range(24):
    fig, ax = plt.subplots(figsize=(8, 4.4), dpi=90, facecolor=BG)
    ax.set_facecolor(BG)
    past = ev["hour"] < h
    now = ev["hour"] == h
    ax.scatter(lon[past], lat[past], s=1.2, c=DOT, alpha=0.35, linewidths=0)
    ax.scatter(lon[now], lat[now], s=3, c=NEW, alpha=0.9, linewidths=0)
    ax.set_xlim(-180, 180); ax.set_ylim(-60, 80); ax.axis("off")
    ax.text(-178, 74, f"{day}  {h:02d}:00 UTC", color=FG, fontsize=13,
            family="monospace", weight="bold")
    ax.text(-178, 66, f"{int((ev['hour'] <= h).sum()):,} located events so far",
            color=FG, fontsize=9, family="monospace")
    ax.text(178, -58, "gdeltPyR  ·  data: The GDELT Project", color="#6e7681",
            fontsize=8, ha="right", family="monospace")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)
    frames.append(Image.open(io.BytesIO(buf.getvalue())).convert("P", palette=Image.ADAPTIVE, colors=64))

frames[0].save(out, save_all=True, append_images=frames[1:] + [frames[-1]] * 6,
               duration=250, loop=0, optimize=True)
print(out, len(ev), "events")
