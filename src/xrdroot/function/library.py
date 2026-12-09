"""Every function and constant a ``TFormula`` may name, and how each is differentiated.

ROOT hands a formula to its C++ interpreter, so in principle any C++ is
allowed; in practice formulas are written in ``TMath``, ``<cmath>`` and a few
``ROOT::Math`` densities, and those are what is here: the ``TMath`` and C
functions every ``TTree::Draw`` expression knows, ROOT's own shorthands for
them - ``sq``, ``sign``, ``binomial`` - and the densities the predefined
shapes expand into. A name that is none of these is refused by the parser,
by name.

A function that has a simple derivative carries it, as the partial
derivative with respect to each argument, so that the gradient of a fit
function with respect to its parameters comes out exact wherever the
formula is built from these; one that does not is differentiated
numerically, and only in the parameters it actually depends on.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from ..formula.functions import CASTS
from ..formula.functions import FUNCTIONS as TREE_FUNCTIONS
from ..formula.ops import cast
from ..random import libm
from . import bessel, densities, special, vavilov

__all__ = ["Call", "CALLS", "CONSTANTS", "PHYSICAL"]

Array = Any
#: The partial derivatives of a function with respect to each of its
#: arguments, given the arguments' values.
Partials = Callable[..., "tuple[Array, ...]"]


class Call:
    """A function's arity, implementation and, where it has one, derivative."""

    __slots__ = ("least", "most", "apply", "partials")

    def __init__(
        self, least: int, most: int, apply: Callable[..., Array], partials: Partials | None = None
    ) -> None:
        self.least = least
        self.most = most
        self.apply = apply
        self.partials = partials


def _exp(u: Array) -> tuple[Array, ...]:
    return (libm.exp(u),)


def _log(u: Array) -> tuple[Array, ...]:
    return (1.0 / u,)


def _sqrt(u: Array) -> tuple[Array, ...]:
    return (0.5 / np.sqrt(u),)


def _sin(u: Array) -> tuple[Array, ...]:
    return (libm.cos(u),)


def _cos(u: Array) -> tuple[Array, ...]:
    return (-libm.sin(u),)


def _square(u: Array) -> tuple[Array, ...]:
    return (2.0 * u,)


def _abs(u: Array) -> tuple[Array, ...]:
    return (np.sign(u),)


def power_partials(base: Array, exponent: Array) -> tuple[Array, ...]:
    """``d a^b / da`` and ``d a^b / db``; the second is taken only where it is needed."""
    with np.errstate(all="ignore"):
        return (
            exponent * libm.power(base, exponent - 1),
            libm.power(base, exponent) * libm.log(base),
        )


#: The derivative each differentiable function carries, by every spelling.
_PARTIALS: dict[str, Partials] = {
    **dict.fromkeys(("exp", "TMath::Exp", "std::exp"), _exp),
    **dict.fromkeys(("log", "TMath::Log", "std::log"), _log),
    **dict.fromkeys(("sqrt", "TMath::Sqrt", "std::sqrt"), _sqrt),
    **dict.fromkeys(("sin", "TMath::Sin", "std::sin"), _sin),
    **dict.fromkeys(("cos", "TMath::Cos", "std::cos"), _cos),
    **dict.fromkeys(("sq", "TMath::Sq"), _square),
    **dict.fromkeys(("abs", "fabs", "TMath::Abs", "std::abs", "std::fabs"), _abs),
    **dict.fromkeys(("pow", "TMath::Power", "std::pow"), power_partials),
}


def _sign(a: Array, b: Array | None = None) -> Array:
    """``TMath::Sign(a, b)``; with one argument, as older formulas write it, the sign alone.

    The two-argument form is ``copysign``, not a comparison: ROOT gives ``a`` the sign of ``b``
    including a **negative zero**, which the 6.40 oracle states - ``TMath::Sign(-3, -0.0)`` is -3
    where ``TMath::Sign(3, 0.0)`` is 3, and ``b >= 0`` would call both of them positive.
    """
    if b is None:
        return np.sign(a)
    return np.copysign(np.abs(np.asarray(a)), np.asarray(b))


def _binomial(n: Array, k: Array) -> Array:
    """``TMath::Binomial``: ways of choosing ``k`` of ``n``, a NaN where there is no such choice.

    ROOT answers its signaling NaN rather than zero where ``n`` or ``k`` is negative or ``k``
    exceeds ``n`` - measured on the 6.40 oracle: ``TMath::Binomial(5, 2)`` is 10 while
    ``Binomial(5, 7)`` and ``Binomial(-1, 0)`` both print ``nan``.
    """

    def one(count: float, chosen: float) -> float:
        whole, part = int(count), int(chosen)
        if whole < 0 or part < 0 or part > whole:
            return math.nan
        return float(math.comb(whole, part))

    return np.vectorize(one, otypes=[np.float64])(n, k)


def _student(t: Array, ndf: Array = 1.0) -> Array:
    """``TMath::Student(T, ndf)``: Student's density, of one degree unless told otherwise."""
    return densities.student(t, ndf)


def _student_i(t: Array, ndf: Array = 1.0) -> Array:
    return densities.student_i(t, ndf)


def _cheb(degree: int) -> Call:
    """``ROOT::Math::ChebyshevN``, which takes the variable and ``N + 1`` coefficients."""
    return Call(degree + 2, degree + 2, special.chebyshev)


#: The functions of ROOT's own that a predefined shape expands into, or that
#: a formula names from ``TMath`` beyond what an expression over a tree knows.
_ROOT: dict[str, Call] = {
    "TMath::Gaus": Call(1, 4, special.gaus),
    "TMath::Landau": Call(1, 4, special.landau),
    "TMath::BreitWigner": Call(1, 3, special.breit_wigner),
    "TMath::Sign": Call(1, 2, _sign),
    "sign": Call(1, 2, _sign),
    "TMath::Binomial": Call(2, 2, _binomial),
    "binomial": Call(2, 2, _binomial),
    "ROOT::Math::landau_pdf": Call(1, 3, special.landau_pdf),
    "ROOT::Math::gaussian_pdf": Call(1, 3, special.gaussian_pdf),
    "ROOT::Math::breitwigner_pdf": Call(2, 3, special.breitwigner_pdf),
    "ROOT::Math::crystalball_function": Call(4, 5, special.crystalball_function),
    "ROOT::Math::crystalball_pdf": Call(4, 5, special.crystalball_pdf),
    "ROOT::Math::bigaussian_pdf": Call(2, 7, special.bigaussian_pdf),
    **{f"ROOT::Math::Chebyshev{degree}": _cheb(degree) for degree in range(11)},
    "TMath::BetaDist": Call(3, 3, densities.beta_dist),
    "TMath::BetaDistI": Call(3, 3, densities.beta_dist_i),
    "TMath::GammaDist": Call(2, 4, densities.gamma_dist),
    "TMath::LogNormal": Call(2, 4, densities.log_normal),
    "TMath::Student": Call(1, 2, _student),
    "TMath::StudentI": Call(1, 2, _student_i),
    "TMath::FDist": Call(3, 3, densities.f_dist),
    "TMath::FDistI": Call(3, 3, densities.f_dist_i),
    "TMath::LaplaceDist": Call(1, 3, densities.laplace_dist),
    "TMath::LaplaceDistI": Call(1, 3, densities.laplace_dist_i),
    "TMath::BreitWignerRelativistic": Call(1, 3, densities.breit_wigner_relativistic),
    "TMath::Vavilov": Call(3, 3, vavilov.vavilov_pdf),
    "TMath::VavilovI": Call(3, 3, vavilov.vavilov_cdf),
    "ROOT::Math::noncentral_chisquared_pdf": Call(3, 3, vavilov.noncentral_chisquared_pdf),
    "ROOT::Math::crystalball_cdf": Call(4, 5, densities.crystalball_cdf),
    "ROOT::Math::crystalball_cdf_c": Call(4, 5, densities.crystalball_cdf_c),
    "ROOT::Math::cyl_bessel_j": Call(2, 2, bessel.cyl_bessel_j),
    "ROOT::Math::cyl_bessel_i": Call(2, 2, bessel.cyl_bessel_i),
    "ROOT::Math::cyl_bessel_k": Call(2, 2, bessel.cyl_bessel_k),
    "ROOT::Math::sph_bessel": Call(2, 2, bessel.sph_bessel),
}


def _from_tree(name: str, function: Any) -> Call:
    return Call(function.least, function.most, function.apply, _PARTIALS.get(name))


def _converted(dtype: Any) -> Callable[..., Array]:
    """A number made the type ``dtype`` names, as C++ converts it.

    ``UInt_t(-1)`` is 4294967295 and ``int(-2.7)`` is -2 - truncated toward zero and wrapped
    at the type's width, which is ``formula.ops.cast``'s rule and ROOT's.
    """
    kind = np.dtype(dtype).type

    def apply(values: Any) -> Array:
        whole, _ = cast(np.asarray(values, dtype=np.float64), kind, "a cast")
        return whole

    return apply


#: ROOT's number types written as functions: ``UInt_t(3)``, ``int(-2.7)``, ``Double_t(x)``.
#: ``TFormula`` compiles its expression as C++, where each of those is a cast. A conversion
#: has no slope to give - it is a step of the number - so ``partials`` is left to the caller,
#: which differentiates a formula that has none numerically.
CAST_CALLS: dict[str, Call] = {
    name: Call(1, 1, _converted(dtype)) for name, dtype in CASTS.items()
}


#: Every function a formula may call, by every spelling ROOT accepts.
CALLS: dict[str, Call] = {
    **{name: _from_tree(name, function) for name, function in TREE_FUNCTIONS.items()},
    **_ROOT,
    **CAST_CALLS,
}

#: The constants ``TFormula`` defines, by the names a formula writes them.
CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "sqrt2": math.sqrt(2.0),
    "ln10": math.log(10.0),
    "loge": math.log10(math.e),
    "infinity": math.inf,
    "eg": 0.577215664901532860606512090082402431042,
    "c": 299792458.0,
    "true": 1.0,
    "false": 0.0,
    "kTRUE": 1.0,
    "kFALSE": 0.0,
}

#: The physical constants ``TFormula`` also defines, whose values ROOT has
#: moved between CODATA releases; a formula naming one is refused rather
#: than evaluated with a value the ROOT that wrote it may not have used.
PHYSICAL = ("g", "h", "k", "sigma", "r")


# Register after CALLS exists: the engine is complete before any PyROOT wrapper is imported.
from . import mathsformula as _mathformula  # noqa: E402, F401 - ROOT::Math formula names
