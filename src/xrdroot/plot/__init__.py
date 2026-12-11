"""Plotting backed by standalone ``pymultiplot``."""

from __future__ import annotations

from pymultiplot import (
    BACKENDS,
    PETROFF,
    ROOT_STYLE,
    color,
    compare,
    draw_picture,
    get_backend,
    html_of,
    label,
    palette,
    picture,
    plot,
    ratio,
    set_backend,
    stack,
    use_style,
    write_html,
)
from pymultiplot import errors as _mp_errors

from .. import function as _function  # noqa: F401 - wires pyfit hooks
from ..errors import FormatError, UnsupportedFeatureError
from ..formula.errors import FormulaError

_mp_errors.use_error_types(FormatError, UnsupportedFeatureError, FormulaError)

__all__ = [
    "html_of",
    "write_html",
    "plot",
    "set_backend",
    "get_backend",
    "BACKENDS",
    "ratio",
    "compare",
    "stack",
    "use_style",
    "label",
    "ROOT_STYLE",
    "color",
    "palette",
    "PETROFF",
    "picture",
    "draw_picture",
]
