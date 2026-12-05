"""``RooPolyFunc``: a polynomial in any number of variables, and its Taylor expansion.

``RooPolyFunc("f", "f", [x])`` is an empty polynomial; ``addTerm`` puts a term
in it - a coefficient and an exponent for each of its variables - and its value
is the sum. RooFit keeps the coefficients and the exponents as variables of
their own, named after the polynomial (``f_c0``, ``f_x^4``), which is why they
appear among its parameters. A function of several variables is one polynomial
with an exponent for each, so ``addTerm(1.0, x, 1, y, 2)`` is the term ``x y^2``.

:meth:`RooPolyFunc.taylorExpand` is what the polynomial is for: a function that
is slow to compute, or that a fit cannot differentiate, expanded about a point
to first or second order, which makes it a polynomial and so cheap.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..collections import RooArgList, as_list
from ..messages import WARNING, log
from ..printing import g
from ..real import Context, RooAbsReal
from ..variables import RooRealVar

__all__ = ["RooPolyFunc"]


class RooPolyFunc(RooAbsReal):
    """``RooPolyFunc``: ``sum_i c_i prod_j x_j^e_ij``, a term at a time."""

    def __init__(self, name: Any, title: Any, vars: Any) -> None:
        super().__init__(name, title)
        self.vars = self._list_proxy("vars", as_list(vars))
        #: Each term: an exponent variable per variable, then the coefficient.
        self._terms: list[RooArgList] = []

    # -- building ------------------------------------------------------------------

    def addTerm(self, coefficient: float, *given: Any) -> None:
        """``addTerm``: a coefficient, then the exponents - a collection, or ``var, exp`` pairs.

        ``addTerm(2.0)`` is the constant term, ``addTerm(2.0, x, 3)`` the term
        ``2 x^3`` and ``addTerm(2.0, x, 1, y, 2)`` the term ``2 x y^2``. An
        exponent not given is zero, as RooFit's overloads have it.
        """
        members = self._exponents(given)
        index = len(self._terms)
        label = f"{self.GetName()}_c{index}"
        members.append(RooRealVar(label, label, float(coefficient)))
        self._terms.append(self._list_proxy(f"{self.GetName()}_t{index}", members))

    def _exponents(self, given: tuple[Any, ...]) -> list[Any]:
        """The exponent variables, one per variable: a collection, or ``var, exp`` pairs."""
        if len(given) == 1 and not isinstance(given[0], (int, float)):
            return self._from_collection(as_list(given[0]))
        wanted: dict[str, float] = {}
        for var, power in zip(given[0::2], given[1::2], strict=False):
            wanted[var.GetName()] = wanted.get(var.GetName(), 0.0) + float(power)
        return [self._created(var, wanted.get(var.GetName(), 0.0)) for var in self.vars]

    def _from_collection(self, supplied: list[Any]) -> list[Any]:
        """ROOT's collection overload: the caller's own exponent variables, as they were given."""
        if len(supplied) != len(self.vars):
            log(
                self,
                WARNING,
                "InputArguments",
                f"RooPolyFunc::addTerm({self.GetName()}) WARNING: number of exponents "
                f"({len(supplied)}) provided do not match the number of variables "
                f"({len(self.vars)})",
            )
        members: list[Any] = []
        for index, var in enumerate(self.vars):
            one = supplied[index] if index < len(supplied) else 0.0
            members.append(one if hasattr(one, "getVal") else self._created(var, float(one)))
        return members

    def _created(self, var: Any, power: float) -> Any:
        """ROOT's own name for an exponent it makes: ``f_x^4``, the variable and its power."""
        name = f"{self.GetName()}_{var.GetName()}^{int(power)}"
        return RooRealVar(name, name, power)


    def variables(self) -> RooArgList:
        return self.vars

    # -- values --------------------------------------------------------------------

    def compute(self, ctx: Context) -> Any:
        """``evaluate()``: each term's coefficient times the product of its variables' powers.

        The product first and the coefficient last, as ROOT multiplies it, so a term of
        several variables rounds the way ROOT's does.
        """
        total: Any = 0.0
        for exponents, coefficient in self._each_term():
            term: Any = 1.0
            for var, power in zip(self.vars, exponents, strict=True):
                term = term * np.power(var.compute(ctx), power.compute(ctx))
            total = total + coefficient.compute(ctx) * term
        return total

    def _each_term(self) -> list[tuple[RooArgList, Any]]:
        """Each term as its exponents and its coefficient."""
        return [(RooArgList(list(term)[:-1]), term.at(len(term) - 1)) for term in self._terms]

    def asString(self) -> str:
        """``asString``: the polynomial as RooFit writes it, ``1 * (pow(x,4))-5 * (pow(x,3))``."""
        parts: list[str] = []
        first = True
        for exponents, coefficient in self._each_term():
            if float(coefficient.getVal()) > 0 and not first:
                parts.append("+")
            parts.append(g(coefficient.getVal()))
            first = True
            for var, power in zip(self.vars, exponents, strict=True):
                if float(power.getVal()) == 0:
                    continue
                parts.append(" * (" if first else "*")
                parts.append(f"pow({var.GetName()},{g(power.getVal())})")
                first = False
            if not first:
                parts.append(")")
        return "".join(parts)

    # -- the Taylor expansion ------------------------------------------------------

    @staticmethod
    def taylorExpand(
        name: str, title: str, func: Any, observables: Any, order: int = 1,
        observableValues: Any = (), eps1: float = 1e-6, eps2: float = 1e-3,
    ) -> RooPolyFunc:  # fmt: skip
        """``taylorExpand``: ``func`` expanded about a point, to order one or two.

        The derivatives are RooFit's own numerical ones (:class:`~.derivative.RooDerivative`),
        so the expansion is as exact as they are - ``eps1`` for the first
        derivative a second-order term is built from, ``eps2`` for the rest.
        """
        obs = as_list(observables)
        _check_observables(name, obs)
        values = _expansion_point(name, obs, observableValues)
        if order <= 0 or order >= 3:
            raise ValueError(
                f"RooPolyFunc::taylorExpand({name}) ERROR: order must be 0, 1, or 2"
            )
        expanded = RooPolyFunc(name, title, obs)
        _set_coordinates(obs, values)
        for which in range(order + 1):
            if which == 0:
                expanded.addTerm(func.getVal())
            elif which == 1:
                _first_order(expanded, func, obs, values, eps2)
            else:
                _second_order(expanded, func, obs, values, eps1, eps2)
        return expanded


def _check_observables(name: str, obs: list[Any]) -> None:
    """ROOT's refusal of an observable named twice: the expansion is by variable."""
    if len({one.GetName() for one in obs}) != len(obs):
        raise ValueError(f"RooPolyFunc::taylorExpand({name}) ERROR: duplicate input observables!")


def _expansion_point(name: str, obs: list[Any], given: Any) -> list[float]:
    """Where the expansion is made: the variables' values, one value for all, or one each."""
    values = [float(one) for one in as_list(given)]
    if not values:
        return [float(one.getVal()) for one in obs]
    if len(values) == 1:
        return values * len(obs)
    if len(values) == len(obs):
        return values
    raise ValueError(
        f"RooPolyFunc::taylorExpand({name}) ERROR: observableValues must be empty, "
        "contain one element, or match observables.size()!"
    )


def _set_coordinates(obs: list[Any], values: list[float]) -> None:
    """Put the observables back at the expansion point - a derivative leaves them moved."""
    for var, value in zip(obs, values, strict=True):
        var.setVal(value)


def _first_order(
    expanded: RooPolyFunc, func: Any, obs: list[Any], values: list[float], eps: float
) -> None:
    """``f'(x0) (x - x0)``, each bracket multiplied out into two terms, as ROOT writes it."""
    for var, value in zip(obs, values, strict=True):
        slope = func.derivative(var, 1, eps).getVal()
        _set_coordinates(obs, values)
        expanded.addTerm(slope, var, 1)
        if value != 0.0:
            expanded.addTerm(slope * value * -1.0)


def _second_order(
    expanded: RooPolyFunc, func: Any, obs: list[Any], values: list[float],
    eps1: float, eps2: float,
) -> None:  # fmt: skip
    """``0.5 f''(x0) (x - x0)^2``, every pair of variables and every bracket multiplied out."""
    for first, first_value in zip(obs, values, strict=True):
        slope = func.derivative(first, 1, eps1)
        for second, second_value in zip(obs, values, strict=True):
            curvature = _curvature(func, slope, first, second, eps2)
            _set_coordinates(obs, values)
            expanded.addTerm(curvature, first, 1, second, 1)
            if first_value != 0.0 or second_value != 0.0:
                expanded.addTerm(curvature * first_value * second_value)
                expanded.addTerm(curvature * second_value * -1.0, first, 1)
                expanded.addTerm(curvature * first_value * -1.0, second, 1)


def _curvature(func: Any, slope: Any, first: Any, second: Any, eps: float) -> float:
    """Half the second derivative: the same variable's twice, or the cross term of two."""
    if first.GetName() == second.GetName():
        return 0.5 * float(func.derivative(second, 2, eps).getVal())
    return 0.5 * float(slope.derivative(second, 1, eps).getVal())
