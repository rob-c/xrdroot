"""Interactive 3-D GL viewer backed by standalone ``pydatabrowse.gl``."""

from __future__ import annotations

from pydatabrowse import errors as _pdb_errors
from pydatabrowse import qtbridge as _pdb_qt
from pydatabrowse.gl import (
    CAMERAS,
    DEFAULTS,
    PICTURE_FORMATS,
    GLView,
    Piece,
    camera_data,
    scene_data,
)

from ...errors import FormatError, UnsupportedFeatureError
from ..browser import qt as _qt
from ..window import qt_modules as _qt_modules
from ..window import web_engine as _web_engine

_pdb_errors.use_error_types(FormatError, UnsupportedFeatureError)
_pdb_qt.use_qt_backend(_qt_modules, _qt, _web_engine)

__all__ = [
    "CAMERAS",
    "DEFAULTS",
    "GLView",
    "PICTURE_FORMATS",
    "Piece",
    "camera_data",
    "scene_data",
]
