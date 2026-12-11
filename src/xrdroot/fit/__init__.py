"""ROOT's fitting backed by standalone ``pyfit.fit``."""

from __future__ import annotations

from pyfit.fit import FitOptions, FitResult, backends, fit_object, minimize, parse

from .. import function as _function  # noqa: F401 - wires xrdroot error/RNG/formula hooks
from .unbinned import unbinned

__all__ = [
    "FitResult",
    "FitOptions",
    "backends",
    "fit_object",
    "minimize",
    "parse",
    "unbinned",
]
