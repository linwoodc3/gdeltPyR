#!/usr/bin/env python

"""A library that provides a Python interface to the GDELT 1.0 and 2.0 API"""
from __future__ import absolute_import

from gdelt.base import gdelt
from gdelt.doc import GdeltDoc
from gdelt.tv import GdeltTV
from gdelt.quotes import GdeltQuotes
from gdelt.timeline import topic_timeline
from gdelt import vision
from gdelt import filters
from gdelt import tv_metadata

__name__ = 'gdelt'
__author__ = 'Linwood Creekmore III'
__email__ = 'valinvescap@gmail.com'
__license__ = 'GNU General Public License v3.0'
__version__ = '0.2.2'
__url__ = 'https://linwoodc3.github.io/gdeltPyR/'
__description__ = 'Python based framework to retreive Global Database of ' \
                  'Events, Language, and Tone (GDELT)' \
                  'data in Python Pandas or R dataframes.'
