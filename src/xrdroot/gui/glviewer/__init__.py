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

from ...errors import ROOTError, UnsupportedFeatureError
from .. import window as _window
from ..browser import qt as _qt
from ..window import qt_modules as _qt_modules

_pdb_errors.use_error_types(ROOTError, UnsupportedFeatureError)
_pdb_qt.use_qt_backend(_qt_modules, _qt, lambda: _window.web_engine())

__all__ = [
    "CAMERAS",
    "DEFAULTS",
    "GLView",
    "PICTURE_FORMATS",
    "Piece",
    "camera_data",
    "scene_data",
]
