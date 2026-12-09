"""1-D, 2-D, and 3-D histograms backed by standalone ``pyhist.hist``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys
from typing import Any

from pyhist import hooks as _hooks
from pyhist.errors import use_error_types as _use_error_types
from pyhist.hist import (
    AXIS_STYLE,
    FILL,
    HISTOGRAMS,
    LINE,
    MARKER,
    Axis,
    Histogram,
    Traits,
)

from . import display as _display  # noqa: F401 - installs display.plot / display.html hooks
from . import random as _random
from .errors import FormatError, UnsupportedFeatureError


def _get_random() -> Any:
    return _random.gRandom


def _fit_object(*args: Any, **kwargs: Any) -> Any:
    from .fit import fit_object

    return fit_object(*args, **kwargs)


def _listed(core: dict[str, Any]) -> list[Any]:
    from .function.attached import listed

    return listed(core)


def _function_cls() -> Any:
    from .function import Function

    return Function


_use_error_types(FormatError, UnsupportedFeatureError)
_hooks.use_random_getter(_get_random)
_hooks.use_fit_hook(_fit_object)
_hooks.use_listed_hook(_listed)
_hooks.use_function_hooks(_function_cls)

__all__ = ["AXIS_STYLE", "FILL", "HISTOGRAMS", "LINE", "MARKER", "Axis", "Histogram", "Traits"]

_sys.modules[__name__] = _importlib.import_module("pyhist.hist")
