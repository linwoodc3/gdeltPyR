#!/usr/bin/python
# -*- coding: utf-8 -*-

# Author:
# Linwood Creekmore
# Email: valinvescap@gmail.com

"""Build point geometries from the longitude and latitude columns."""


def _parallelize_dataframe(df):
    """Return a GeoSeries of points, one per row, built from the action
    location longitude and latitude.

    The name is kept for older callers. Building the points is now a single
    vectorized call, so there is no process pool to start.
    """
    try:
        import geopandas as gpd
    except ImportError:
        raise ImportError('You need to install geopandas to use this feature. '
                          'Run: pip install "gdelt[geo]"')

    if 'ActionGeo_Long' in df.columns:
        x, y = df['ActionGeo_Long'], df['ActionGeo_Lat']
    else:
        x, y = df['actiongeolong'], df['actiongeolat']
    return gpd.GeoSeries(gpd.points_from_xy(x, y), index=df.index)
