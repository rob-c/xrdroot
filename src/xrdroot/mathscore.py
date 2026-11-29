"""``xrdroot.mathscore``: the layer ROOT puts in ``libMathCore``.

ROOT splits its maths across two libraries: ``MathCore`` has the distributions, the special
functions and the numeric tools every other library uses, and ``MathMore`` adds what GSL gives
on top. This module is the first of those layers in this project - the free functions ROOT
declares, gathered under the name this project spells it - and :mod:`xrdroot.mathsmore` is the
second. ``xrdroot.mathcore`` re-exports the same objects for callers who write ROOT's spelling,
and ``xrdroot.maths`` carries both as ``MathsCore`` and ``MathCore``.
"""

from __future__ import annotations

from .function import rootmath as _rootmath
from .function.rootmath import *  # noqa: F403 - the free functions libMathCore declares
from .function.rootmath import __all__ as _functions

__all__ = [*_functions, "rootmath"]

#: The ROOT-compatible module itself, which is where these functions live.
rootmath = _rootmath
