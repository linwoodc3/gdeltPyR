#!/usr/bin/python
# -*- coding: utf-8 -*-

# Author:
# Linwood Creekmore
# Email: valinvescap@gmail.com

"""Search the images in GDELT's Visual Global Knowledge Graph (VGKG).

GDELT ran every image in monitored news articles through Google Cloud Vision
and published, every 15 minutes, the objects and activities it saw (labels
with confidence scores) and the text it read in the image (OCR). Download it
with ``gdelt.gdelt(version=2).Search(dates, table='vgkg', coverage=True)``,
then search the result here.

    >>> import gdelt
    >>> from gdelt.vision import find_images, explode_labels
    >>> images = gdelt.gdelt(version=2).Search(['2021 06 01'], table='vgkg')
    >>> find_images(images, label='flood', min_score=0.8)
    >>> find_images(images, ocr='red cross')
    >>> explode_labels(images).label.value_counts().head()

GDELT stopped updating this feed on 2022-02-22, so it is a historical archive
(2017-01-01 to 2022-02-22), not a live image search. The labels and the OCR are
100% machine generated and contain errors.
"""

import re

import pandas as pd

RECORD = '<RECORD>'
FIELD = '<FIELD>'


def explode_labels(images, min_score=0.0):
    """One row per image label.

    The ``Labels`` column packs every label into one string,
    ``name<FIELD>score<FIELD>id<RECORD>name<FIELD>...``. This unpacks it.

    Returns a DataFrame with ``DATE``, ``DocumentIdentifier``, ``ImageURL``,
    ``label``, ``score`` and ``mid`` (Google's knowledge graph id). The index
    is the index of the image in ``images``, so
    ``images.loc[labels.index.unique()]`` gets the images back.
    """
    packed = images['Labels'].fillna('').str.split(RECORD).explode()
    packed = packed[packed.str.len() > 0]
    if packed.empty:
        return pd.DataFrame(columns=['DATE', 'DocumentIdentifier', 'ImageURL',
                                     'label', 'score', 'mid'])
    parts = packed.str.split(FIELD, n=2, expand=True)
    for col in (1, 2):
        if col not in parts.columns:
            parts[col] = None
    out = images.loc[parts.index, ['DATE', 'DocumentIdentifier', 'ImageURL']]
    out = out.assign(label=parts[0].values,
                     score=pd.to_numeric(parts[1], errors='coerce').values,
                     mid=parts[2].values)
    if min_score:
        out = out[out['score'] >= min_score]
    return out


def find_images(images, label=None, ocr=None, min_score=0.0):
    """The images that match every condition you give.

    Parameters
    ----------
    images : DataFrame
        A ``table='vgkg'`` result from ``Search``.
    label : str or list, optional
        Keep images Cloud Vision labelled with any of these (case does not
        matter), for example ``'flood'`` or ``['fire', 'smoke']``.
    ocr : str, optional
        Keep images whose text, as read by OCR, contains this (case does not
        matter), for example ``'red cross'``.
    min_score : float, default 0
        Ignore labels below this confidence (0 to 1). Applies to ``label``.

    Returns
    -------
    DataFrame
        The matching rows of ``images``.
    """
    if label is None and ocr is None:
        raise ValueError('Give a label, some ocr text, or both.')
    keep = pd.Series(True, index=images.index)
    if label is not None:
        wanted = {w.casefold() for w in
                  ([label] if isinstance(label, str) else label)}
        labels = explode_labels(images, min_score)
        hit = labels[labels['label'].str.casefold().isin(wanted)].index
        keep &= images.index.isin(hit)
    if ocr is not None:
        text = images['OCR'].fillna('')
        keep &= text.str.contains(re.escape(ocr), case=False, regex=True)
    return images[keep]
