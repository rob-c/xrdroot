"""Sparse N-dimensional histograms backed by standalone ``pyhist.sparse``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.errors import use_error_types as _use_error_types
from pyhist.sparse import CHUNK_SIZE, SPARSE, SparseHistogram, _bits

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["CHUNK_SIZE", "SPARSE", "SparseHistogram", "_bits"]

_sys.modules[__name__] = _importlib.import_module("pyhist.sparse")
