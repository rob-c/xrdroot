"""``TMath`` in a formula: what ``TF1("f", "TMath::Prob(x, 3)")`` and a tree's draw may call.

ROOT compiles a formula as C++, so every function of ``TMath`` can be named in one. The
formula engines know the common ones themselves, an array at a time and with derivatives; the
rest - the quantiles, the integrals, the probabilities - are :mod:`.tmaths`' own, called a
value at a time, and are added to both engines' tables here.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ...formula.functions import FUNCTIONS, Function
from ...function.library import CALLS, Call
from . import tmaths

__all__ = ["FORMULA_TMATH"]

#: Each function: the fewest arguments it takes, and the type of each - ``i`` where C++ would
#: convert the formula's number to an integer, ``d`` where it stays a ``Double_t``.
FORMULA_TMATH: dict[str, tuple[int, str]] = {
    "Beta": (2, "dd"),
    "BetaIncomplete": (3, "ddd"),
    "BinomialI": (3, "dii"),
    "CauchyDist": (1, "ddd"),
    "CeilNint": (1, "d"),
    "ChisquareQuantile": (2, "dd"),
    "ErfInverse": (1, "d"),
    "ErfcInverse": (1, "d"),
    "Factorial": (1, "i"),
    "FloorNint": (1, "d"),
    "Freq": (1, "d"),
    "Gamma": (1, "dd"),
    "KolmogorovProb": (1, "d"),
    "LandauI": (1, "d"),
    "NormQuantile": (1, "d"),
    "Poisson": (2, "dd"),
    "PoissonI": (2, "dd"),
    "Prob": (2, "di"),
    "StudentQuantile": (2, "ddi"),
}


def _by_value(function: Callable[..., Any], types: str) -> Callable[..., Any]:
    """``function`` of arrays, a value at a time, each argument made what C++ makes it."""
    kinds = [int if kind == "i" else float for kind in types]

    def one(*values: Any) -> float:
        return float(function(*(kind(v) for kind, v in zip(kinds, values, strict=False))))

    vectorised: Callable[..., Any] = np.vectorize(one, otypes=[np.float64])
    return vectorised


def _register() -> None:
    """Add them, in place of an engine's own that takes fewer arguments: ``Gamma(a, x)``."""
    for name, (least, types) in FORMULA_TMATH.items():
        apply = _by_value(getattr(tmaths, name), types)
        CALLS[f"TMath::{name}"] = Call(least, len(types), apply)
        FUNCTIONS[f"TMath::{name}"] = Function(least, len(types), apply)


_register()
