"""ROOT's function table: ``TMath``'s spellings, its densities, and its C++ type names.

A macro writes ``TMath::Abs(x)``, ``TMath::Gaus(x, mean, sigma)``,
``TMath::Pi()`` and ``(Double_t)x``, and none of those are C's. The engine's
table is C's ``<cmath>`` and ``std::``'s (:mod:`pyformula.functions`); everything
ROOT adds is registered from here, at import, so that a name is in the table the
parser and the evaluator look at before anything is compiled.

The same goes for the names a session registers at run time - a macro may add a
formula of its own to ``gROOT``'s list of functions, and then write it in another
formula - which the engine asks of :data:`pyformula.functions.LOOKUP`, installed
below from the session's provider.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from pyformula import functions as _engine
from pyformula.functions import (  # re-exported as itself, from where it is defined
    CASTS as CASTS,
)
from pyformula.functions import (
    FUNCTIONS as FUNCTIONS,
)
from pyformula.functions import (
    STRING_FUNCTIONS as STRING_FUNCTIONS,
)
from pyformula.functions import (
    Function as Function,
)
from pyformula.functions import (
    _c as _c,
)
from pyformula.functions import (
    _constant as _constant,
)
from pyformula.functions import (
    _elementwise as _elementwise,
)
from pyformula.functions import (
    _extreme as _extreme,
)
from pyformula.functions import (
    _ufunc as _ufunc,
)
from pyrandom import libm

from ..plugins import lookup_loaded

__all__ = [
    "CASTS",
    "FUNCTIONS",
    "ROOT_TYPES",
    "STRING_FUNCTIONS",
    "TMATH",
    "Function",
]

Array = Any


def _sign(a: Array, b: Array) -> Array:
    """``TMath::Sign(a, b)``: the size of ``a`` with the sign of ``b``, zero counting as plus."""
    return np.where(b >= 0, np.abs(a), -np.abs(a))


def _gaus(x: Array, mean: Array = 0.0, sigma: Array = 1.0, norm: Array = 0.0) -> Array:
    """``TMath::Gaus``: the height of a Gaussian, divided by its area when ``norm`` is true.

    A width of zero is ROOT's ``1e30``, which is what ``TMath::Gaus`` answers
    rather than divide by it.
    """
    sigma = np.asarray(sigma, dtype=np.float64)
    safe = np.where(sigma == 0, 1.0, sigma)
    scaled = (x - mean) / safe
    height = libm.exp(-0.5 * scaled * scaled)  # ROOT's gaus multiplies left to right, as this

    height = np.where(norm != 0, height / (math.sqrt(2 * math.pi) * safe), height)
    return np.where(sigma == 0, 1e30, height)


def _breit_wigner(x: Array, mean: Array = 0.0, gamma: Array = 1.0) -> Array:
    """``TMath::BreitWigner``: the Cauchy density of the resonance at ``mean``."""
    return 0.5 * gamma / math.pi / ((x - mean) ** 2 + 0.25 * gamma**2)


def _even(values: Array) -> Array:
    return (values.astype(np.int64) % 2) == 0


def _odd(values: Array) -> Array:
    return (values.astype(np.int64) % 2) != 0


#: The functions of ``TMath``, as ``TMath::`` is followed by them.
TMATH: dict[str, Function] = {
    "Abs": _ufunc(np.abs),
    "Sqrt": _ufunc(np.sqrt),
    "Sq": Function(1, 1, lambda x: x * x),
    "Power": _ufunc(libm.power, 2),
    "Exp": _ufunc(libm.exp),
    "Log": _ufunc(libm.log),
    "Log10": _c(np.log10, math.log10, 1e-12, 1e6),
    "Log2": _c(np.log2, math.log2, 1e-12, 1e6),
    "Sin": _ufunc(libm.sin),
    "Cos": _ufunc(libm.cos),
    "Tan": _ufunc(libm.tan),
    "ASin": _c(np.arcsin, math.asin, -1.0, 1.0),
    "ACos": _c(np.arccos, math.acos, -1.0, 1.0),
    "ATan": _ufunc(libm.atan),
    "ATan2": _ufunc(np.arctan2, 2),
    "SinH": _ufunc(libm.sinh),
    "CosH": _ufunc(libm.cosh),
    "TanH": _c(np.tanh, math.tanh, -20.0, 20.0),
    "ASinH": _c(np.arcsinh, math.asinh, -50.0, 50.0),
    "ACosH": _c(np.arccosh, math.acosh, 1.0, 50.0),
    "ATanH": _c(np.arctanh, math.atanh, -1.0, 1.0),
    "Min": _extreme(np.minimum),
    "Max": _extreme(np.maximum),
    "Floor": _ufunc(np.floor),
    "Ceil": _ufunc(np.ceil),
    "Nint": _ufunc(np.rint),
    "Sign": Function(2, 2, _sign),
    "Hypot": _ufunc(np.hypot, 2),
    "Erf": _elementwise(math.erf),
    "Erfc": _elementwise(math.erfc),
    "Gamma": _elementwise(math.gamma),
    "LnGamma": _elementwise(math.lgamma),
    "Gaus": Function(1, 4, _gaus),
    "BreitWigner": Function(1, 3, _breit_wigner),
    "IsNaN": _ufunc(np.isnan),
    "Finite": _ufunc(np.isfinite),
    "Even": Function(1, 1, _even),
    "Odd": Function(1, 1, _odd),
    "Pi": _constant(math.pi),
    "TwoPi": _constant(2 * math.pi),
    "PiOver2": _constant(math.pi / 2),
    "PiOver4": _constant(math.pi / 4),
    "InvPi": _constant(1 / math.pi),
    "E": _constant(math.e),
    "Ln10": _constant(math.log(10)),
    "LogE": _constant(math.log10(math.e)),
    "Sqrt2": _constant(math.sqrt(2)),
    "DegToRad": _constant(math.pi / 180),
    "RadToDeg": _constant(180 / math.pi),
    "C": _constant(299792458.0),
}

#: ROOT's typedefs, which a macro casts by: ``(Double_t)x``, ``(Int_t)x``.
ROOT_TYPES: dict[str, Any] = {
    "Bool_t": np.bool_,
    "Char_t": np.int8,
    "UChar_t": np.uint8,
    "Short_t": np.int16,
    "UShort_t": np.uint16,
    "Int_t": np.int32,
    "UInt_t": np.uint32,
    "Long_t": np.int64,
    "Long64_t": np.int64,
    "ULong_t": np.uint64,
    "ULong64_t": np.uint64,
    "Float_t": np.float32,
    "Double_t": np.float64,
}

_engine.register({f"TMath::{name}": function for name, function in TMATH.items()})
#: ROOT spells the square as a function of its own, beside C's ``pow``.
_engine.register({"sq": Function(1, 1, lambda x: x * x)})
CASTS.update(ROOT_TYPES)


def _ask(name: str) -> Function | None:
    """A function a session of ROOT's added to ``gROOT``'s list, by the name a formula writes."""
    publish: Callable[[str], Function | None] | None = lookup_loaded("formula.user_function")
    return None if publish is None else publish(name)


_engine.LOOKUP = _ask
