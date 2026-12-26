"""RooClassFactory and the RooFunctor bindings for translated C++ macros.

A macro built with ``RooClassFactory::makePdfInstance`` gives a density whose body is an
expression string; here that is a :class:`RooGenericPdf`, which already evaluates and
integrates formulas numerically. ``RooFunctorBinding`` and its siblings expose a
``ROOT::Math::GradFunctor`` (or ``GradFunctor1D``) as a RooFit node, calling the functor
at the values of the variables in the order the caller gave them.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...roofit.collections import as_list
from ...roofit.functions import RooFormulaVar
from ...roofit.pdf import RooAbsPdf
from ...roofit.pdfs.generic import RooGenericPdf
from ...roofit.real import Context, RooAbsReal

__all__ = [
    "RooClassFactory",
    "RooFunctorBinding",
    "RooFunctor1DBinding",
    "RooFunctorPdfBinding",
]


def _arg_values(args: Any, ctx: Context) -> list[Any]:
    """Each argument's value for ``ctx`` as a float64 array, scalar or per event."""
    return [np.asarray(one.compute(ctx), dtype=np.float64) for one in args]


def _call_multi(functor: Any, values: list[Any]) -> Any:
    """The multi-variable functor at each point in ``values``, scalar or per-event."""
    shape = np.broadcast_shapes(*(one.shape for one in values))
    if shape == ():
        point = np.array([float(one) for one in values], dtype=np.float64)
        return float(functor(point))
    flat = [np.ravel(np.broadcast_to(one, shape)) for one in values]
    found = np.empty(int(np.prod(shape)), dtype=np.float64)
    for at, point in enumerate(zip(*flat, strict=True)):
        found[at] = float(functor(np.array(point, dtype=np.float64)))
    return found.reshape(shape)


def _call_one(functor: Any, values: list[Any]) -> Any:
    """The one-variable functor at each point in the single argument's values."""
    value = values[0]
    if value.ndim == 0:
        return float(functor(float(value)))
    found = np.empty(value.size, dtype=np.float64)
    for at, one in enumerate(np.ravel(value)):
        found[at] = float(functor(float(one)))
    return found.reshape(value.shape)


class _FunctorBound:
    """The common argument list of a RooFunctor binding."""

    functor: Any
    args: Any

    def _bind(self, functor: Any, args: Any) -> None:
        self.functor = functor
        self.args = self._list_proxy("arguments", as_list(args))  # type: ignore[attr-defined]

    def printArgs(self) -> str:
        names = ",".join(one.GetName() for one in self.args)
        return f"[ functor={{functor}} arguments=({names}) ]"


class RooFunctorBinding(_FunctorBound, RooAbsReal):
    """``RooFunctorBinding``: a multi-variable functor as a RooFit real value."""

    def __init__(self, name: Any, title: Any, functor: Any, args: Any) -> None:
        RooAbsReal.__init__(self, name, title)
        self._bind(functor, args)

    def compute(self, ctx: Context) -> Any:
        return _call_multi(self.functor, _arg_values(self.args, ctx))


class RooFunctor1DBinding(_FunctorBound, RooAbsReal):
    """``RooFunctor1DBinding``: a one-variable functor as a RooFit real value."""

    def __init__(self, name: Any, title: Any, functor: Any, args: Any) -> None:
        RooAbsReal.__init__(self, name, title)
        self._bind(functor, args)

    def compute(self, ctx: Context) -> Any:
        return _call_one(self.functor, _arg_values(self.args, ctx))


class RooFunctorPdfBinding(_FunctorBound, RooAbsPdf):
    """``RooFunctorPdfBinding``: a multi-variable functor as an unnormalised density."""

    def __init__(self, name: Any, title: Any, functor: Any, args: Any) -> None:
        RooAbsPdf.__init__(self, name, title)
        self._bind(functor, args)

    def compute(self, ctx: Context) -> Any:
        return _call_multi(self.functor, _arg_values(self.args, ctx))


def _factory_parts(given: tuple[Any, ...], what: str) -> tuple[str, str, Any, str]:
    """The name, expression, variables and integral of either ``RooClassFactory`` overload."""
    if len(given) == 3:
        name, expression, variables = given
        return str(name), str(expression), variables, ""
    if len(given) == 4 and isinstance(given[2], str):
        _kind, name, expression, variables = given
        return str(name), str(expression), variables, ""
    if len(given) == 4:
        name, expression, variables, integral = given
        return str(name), str(expression), variables, str(integral)
    if len(given) == 5:
        _kind, name, expression, variables, integral = given
        return str(name), str(expression), variables, str(integral)
    raise TypeError(f"ROOT's RooClassFactory::{what} takes three to five arguments, not "
                    f"{len(given)}")  # fmt: skip


class RooClassFactory:
    """``RooClassFactory``: formula-backed classes without C++ code generation."""

    @staticmethod
    def makePdfInstance(*given: Any) -> RooAbsPdf:
        """``makePdfInstance``: a density written as a formula, over the variables given."""
        name, expression, variables, integral = _factory_parts(given, "makePdfInstance")
        if integral:
            raise UnsupportedFeatureError(
                "RooClassFactory::makePdfInstance with a custom integral expression is not "
                "supported; give the formula alone and let RooFit integrate it numerically."
            )
        return RooGenericPdf(name, name, expression, variables)

    @staticmethod
    def makeFunctionInstance(*given: Any) -> RooAbsReal:
        """``makeFunctionInstance``: a function written as a formula, over the variables given."""
        name, expression, variables, integral = _factory_parts(given, "makeFunctionInstance")
        if integral:
            raise UnsupportedFeatureError(
                "RooClassFactory::makeFunctionInstance with a custom integral expression is not "
                "supported; give the formula alone and let RooFit integrate it numerically."
            )
        return RooFormulaVar(name, name, expression, variables)
