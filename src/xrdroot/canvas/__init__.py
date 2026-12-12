"""ROOT canvases backed by standalone ``pycanvas``."""

from __future__ import annotations

from typing import Any

from pycanvas import CANVASES, DATA, Canvas, Pad, Primitive, render
from pycanvas import errors as _cv_errors

from .. import plot as _plot  # noqa: F401 - wires pymultiplot/pyfit hooks
from ..errors import ROOTError, UnsupportedFeatureError

_cv_errors.use_error_types(ROOTError, UnsupportedFeatureError)


def class_registry() -> dict[str, Any]:
    """Return the live canvas class registry table."""
    return CANVASES


__all__ = ["CANVASES", "DATA", "Canvas", "Pad", "Primitive", "class_registry", "render"]
