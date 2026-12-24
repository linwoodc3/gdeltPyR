# Citing GDELT and gdeltPyR

Cite **two things**: the data (GDELT) and the software you used to get it (gdeltPyR).

GDELT's terms say any use or redistribution of its data must include a citation to the GDELT Project and a link to <https://www.gdeltproject.org/> (source: <https://www.gdeltproject.org/about.html>).

Replace the year, version and access date with your own. Get the version with `import gdelt; gdelt.__version__`. GDELT publishes no DOI for its feeds, so cite the URL and the date you pulled the data.

## 1. The data

| Style | Example |
|---|---|
| **APA 7** | The GDELT Project. (2026). *GDELT 2.0 Event Database* [Data set]. https://www.gdeltproject.org/ |
| **MLA 9** | The GDELT Project. *GDELT 2.0 Event Database*. 2026, www.gdeltproject.org. Accessed 15 Dec. 2026. |
| **Chicago (notes)** | Note: 1. The GDELT Project, *GDELT 2.0 Event Database*, accessed December 15, 2026, https://www.gdeltproject.org/.<br>Bibliography: The GDELT Project. *GDELT 2.0 Event Database*. Accessed December 15, 2026. https://www.gdeltproject.org/. |
| **Chicago (author-date)** | The GDELT Project. 2026. *GDELT 2.0 Event Database*. Accessed December 15, 2026. https://www.gdeltproject.org/. |
| **Harvard** | The GDELT Project (2026) *GDELT 2.0 Event Database*. Available at: https://www.gdeltproject.org/ (Accessed: 15 December 2026). |
| **IEEE** | The GDELT Project, "GDELT 2.0 Event Database," 2026. [Online]. Available: https://www.gdeltproject.org/. [Accessed: Dec. 15, 2026]. |

Name the table you used (Events, Mentions, GKG, Visual GKG, TV NGrams, Global Quotation Graph) in the title, for example *GDELT 2.0 Global Knowledge Graph*.

**The founding paper.** Many papers also cite the paper that introduced GDELT. This reference is from general knowledge and was not checked here, so confirm it before you use it:

> Leetaru, Kalev, and Philip A. Schrodt. 2013. "GDELT: Global Data on Events, Location and Tone, 1979–2012." Paper presented at the ISA Annual Convention.

**TV News NGrams.** `GdeltTV` reads GDELT's TV NGram files, which are built from the Internet Archive's TV News Archive. Credit both: *The GDELT Project, TV News NGram Dataset* and *Internet Archive, TV News Archive* (https://archive.org/details/tv).

**TV channel ratings.** The `classification` and `editorial_line` columns from `gdelt.tv_metadata` come from State Media Monitor: Dragomir, M. (2026). *State Media Monitor Global Dataset 2026* (Version 2026.1) [Data set]. Media and Journalism Research Center (MJRC). Zenodo. https://doi.org/10.5281/zenodo.17219014 (CC BY 4.0). Say that the links from channels to organizations are `gdeltPyR` matches, not SMM's.

## 2. The software

| Style | Example |
|---|---|
| **APA 7** | Creekmore, L. (2026). *gdeltPyR* (Version 0.2.2) [Computer software]. https://github.com/linwoodc3/gdeltPyR |
| **MLA 9** | Creekmore, Linwood. *gdeltPyR*. Version 0.2.2, 2026, github.com/linwoodc3/gdeltPyR. |
| **Chicago (notes)** | Note: 2. Linwood Creekmore, *gdeltPyR*, version 0.2.2 (2026), https://github.com/linwoodc3/gdeltPyR.<br>Bibliography: Creekmore, Linwood. *gdeltPyR*. Version 0.2.2. 2026. https://github.com/linwoodc3/gdeltPyR. |
| **Chicago (author-date)** | Creekmore, Linwood. 2026. *gdeltPyR*. Version 0.2.2. https://github.com/linwoodc3/gdeltPyR. |
| **Harvard** | Creekmore, L. (2026) *gdeltPyR* (Version 0.2.2) [Computer program]. Available at: https://github.com/linwoodc3/gdeltPyR (Accessed: 15 December 2026). |
| **IEEE** | L. Creekmore, "gdeltPyR," version 0.2.2, 2026. [Online]. Available: https://github.com/linwoodc3/gdeltPyR |

BibTeX:

```bibtex
@misc{gdelt_project,
  author       = "{The GDELT Project}",
  title        = "{GDELT} 2.0 Event Database",
  year         = {2026},
  url          = {https://www.gdeltproject.org/},
  note         = {Accessed 2026-12-15}
}

@software{creekmore_gdeltpyr,
  author  = {Creekmore, Linwood},
  title   = {gdeltPyR},
  version = {0.2.2},
  year    = {2026},
  url     = {https://github.com/linwoodc3/gdeltPyR}
}
```

GitHub also reads [CITATION.cff](../CITATION.cff) and shows a "Cite this repository" button.

## 3. What to report so others can reproduce your pull

Put these in your methods section or a footnote. A reader cannot repeat your work without them.

1. **Versions:** gdeltPyR, pandas and Python (`gdelt.__version__`, `pandas.__version__`).
2. **GDELT version and table:** for example "GDELT 2.0, Events".
3. **Dates and time zone:** GDELT stamps files in **UTC**. State the exact range and whether you used `coverage=True` (every 15-minute file) or one file per day.
4. **Filters:** the exact query, `GdeltDoc` filters, TV channels and phrases, and any rows you dropped afterwards.
5. **Gaps:** report `gd.missing` and `gd.failed`. Some 15-minute files do not exist at GDELT. Say so rather than imply full coverage.
6. **Retrieval date:** GDELT can add or reprocess files, and the DOC API shows a rolling window.
7. **Your extract:** save it with `df.to_parquet(...)` and deposit it (for example on Zenodo or OSF) so readers need not re-download.

## 4. Limits to state in the paper

* GDELT is a machine-coded record of media reporting, not a count of real-world events. More coverage of a place can mean more events recorded there.
* Event and tone codes come from automated coding and have error. Validate a sample by hand before you make claims.
* Source mix and volume change over time, so raw counts across years are not directly comparable. Normalize (for example, by total events per day) when you compare periods.
* TV counts depend on which channels and airtime are in the archive. Compare channels as mentions per hour of airtime (the `airtime_seconds` column), not raw counts.
