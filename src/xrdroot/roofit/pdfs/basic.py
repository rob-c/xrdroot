"""The everyday densities: Gaussian, exponential, polynomial, Chebychev, Bernstein and uniform.

Each is its formula (:meth:`compute`), the integrals it has in closed form,
over which variables and with ROOT's formula (:meth:`analytic`), and - for
the Gaussian and the uniform, which RooFit samples directly - how it draws
an event. Numbers may stand for any argument, as ``RooAbsReal::Ref`` lets
them: a number becomes a :class:`~xrdroot.roofit.variables.RooConstVar`.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...random import libm
from .. import kernels
from .. import mathsfuncs as mf
from ..pdf import RooAbsPdf, check_range
from ..real import Context
from ..variables import RooConstVar

__all__ = ["RooBernstein", "RooChebychev", "RooExponential", "RooGaussian", "RooPolynomial",
           "RooPowerSum", "RooUniform", "ref"]


def ref(arg: Any) -> Any:
    """``RooAbsReal::Ref``: a RooFit object as it is, a number as a constant named after it."""
    if isinstance(arg, (int, float, np.floating, np.integer)):
        from ..printing import g

        return RooConstVar(g(float(arg)), g(float(arg)), float(arg))
    return arg


class RooGaussian(RooAbsPdf):
    """``RooGaussian``: ``exp(-(x-mean)^2 / (2 sigma^2))``, integrable over ``x`` or ``mean``."""

    def __init__(self, name: Any, title: Any, x: Any, mean: Any, sigma: Any) -> None:
        super().__init__(name, title)
        self.x = self._proxy("x", ref(x))
        self.mean = self._proxy("mean", ref(mean))
        self.sigma = self._proxy("sigma", ref(sigma))
        check_range(self, [self.sigma], 0.0)

    def compute(self, ctx: Context) -> Any:
        """``evaluate()``, or - for a likelihood's events - ``computeGaussian``'s rounding."""
        arg = self.x.compute(ctx) - self.mean.compute(ctx)
        sig = self.sigma.compute(ctx)
        if kernels.active():
            return kernels.fast_exp(arg * arg * (-0.5 / (sig * sig)))
        return libm.exp(-0.5 * arg * arg / (sig * sig))

    def analytic_names(self, names: frozenset[str], rng: Any) -> frozenset[str]:
        for one in (self.x, self.mean):
            if one.isFundamental() and one.GetName() in names:
                return frozenset([one.GetName()])
        return frozenset()

    def integral_code(self, names: frozenset[str]) -> int:
        return 1 if self.x.GetName() in names else 2

    def analytic(self, names: frozenset[str], ctx: Context, rng: Any) -> Any:
        over, other = (self.x, self.mean) if self.x.GetName() in names else (self.mean, self.x)
        low, high = over.getMin(rng), over.getMax(rng)
        return mf.gaussian_integral(low, high, other.compute(ctx), self.sigma.compute(ctx))

    def generator_code(self, names: frozenset[str]) -> int:
        """``getGenerator``: 1 to draw ``x``, 2 to draw ``mean``, 0 for neither."""
        for code, one in ((1, self.x), (2, self.mean)):
            if one.isFundamental() and names == frozenset([one.GetName()]):
                return code
        return 0

    def generate_event(self, code: int, rng: Any) -> dict[str, float]:
        """``generateEvent``: a Gaussian draw, drawn again until it is inside the range."""
        target, centre = (self.x, self.mean) if code == 1 else (self.mean, self.x)
        low, high = target.getMin(), target.getMax()
        while True:
            value = float(rng.gaus(centre.getVal(), self.sigma.getVal()))
            if low < value < high:
                return {target.GetName(): value}


class RooExponential(RooAbsPdf):
    """``RooExponential``: ``exp(c x)`` - or ``exp(-c x)`` if asked to negate ``c``."""

    def __init__(
        self, name: Any, title: Any, x: Any, c: Any, negateCoefficient: bool = False
    ) -> None:
        super().__init__(name, title)
        self.x = self._proxy("x", ref(x))
        self.c = self._proxy("c", ref(c))
        self._negate = bool(negateCoefficient)

    def _coef(self, ctx: Context) -> Any:
        found = self.c.compute(ctx)
        return -found if self._negate else found

    def compute(self, ctx: Context) -> Any:
        """``exp(c x)`` - with VDT's ``fast_exp`` for a likelihood's events, as its kernel."""
        exp = kernels.fast_exp if kernels.active() else libm.exp
        return exp(self._coef(ctx) * self.x.compute(ctx))

    def analytic_names(self, names: frozenset[str], rng: Any) -> frozenset[str]:
        for one in (self.x, self.c):
            if one.isFundamental() and one.GetName() in names:
                return frozenset([one.GetName()])
        return frozenset()

    def analytic(self, names: frozenset[str], ctx: Context, rng: Any) -> Any:
        if self.x.GetName() in names:
            low, high = self.x.getMin(rng), self.x.getMax(rng)
            return mf.exponential_integral(low, high, self._coef(ctx))
        low, high = self.c.getMin(rng), self.c.getMax(rng)
        if self._negate:
            low, high = -high, -low
        return mf.exponential_integral(low, high, self.x.compute(ctx))


class RooPolynomial(RooAbsPdf):
    """``RooPolynomial``: ``1 + a1 x + a2 x^2 ...`` - the constant term implied from
    ``lowestOrder``."""

    def __init__(
        self, name: Any, title: Any, x: Any, coefList: Any = (), lowestOrder: int = 1
    ) -> None:
        super().__init__(name, title)
        self.x = self._proxy("x", ref(x))
        self.coefs = self._list_proxy("coefList", [ref(c) for c in _items(coefList)])
        self._lowest = max(int(lowestOrder), 0)

    def compute(self, ctx: Context) -> Any:
        coefs = [c.compute(ctx) for c in self.coefs]
        if not coefs:
            return 1.0 if self._lowest else 0.0
        return mf.polynomial(coefs, self._lowest, self.x.compute(ctx), True)

    def analytic_names(self, names: frozenset[str], rng: Any) -> frozenset[str]:
        return frozenset([self.x.GetName()]) & names

    def analytic(self, names: frozenset[str], ctx: Context, rng: Any) -> Any:
        coefs = [c.compute(ctx) for c in self.coefs]
        return mf.polynomial_integral(
            coefs, self._lowest, self.x.getMin(rng), self.x.getMax(rng), True
        )


class RooChebychev(RooAbsPdf):
    """``RooChebychev``: ``1 + a0 T1 + a1 T2 ...`` of ``x`` mapped from its range onto [-1, 1]."""

    def __init__(self, name: Any, title: Any, x: Any, coefList: Any = ()) -> None:
        super().__init__(name, title)
        self.x = self._proxy("x", ref(x))
        self.coefs = self._list_proxy("coefList", [ref(c) for c in _items(coefList)])
        self._reference: str | None = None

    def selectNormalizationRange(self, rng: Any = None, force: bool = False) -> None:
        if rng and (force or not self._reference):
            self._reference = str(rng)
        if not rng:
            self._reference = None

    def compute(self, ctx: Context) -> Any:
        coefs = [c.compute(ctx) for c in self.coefs]
        low, high = self.x.getMin(self._reference), self.x.getMax(self._reference)
        return mf.chebychev(coefs, self.x.compute(ctx), low, high)

    def analytic_names(self, names: frozenset[str], rng: Any) -> frozenset[str]:
        return frozenset([self.x.GetName()]) & names

    def analytic(self, names: frozenset[str], ctx: Context, rng: Any) -> Any:
        coefs = [c.compute(ctx) for c in self.coefs]
        low, high = self.x.getMin(self._reference), self.x.getMax(self._reference)
        return mf.chebychev_integral(coefs, low, high, self.x.getMin(rng), self.x.getMax(rng))


class RooBernstein(RooAbsPdf):
    """``RooBernstein``: ``sum_i c_i B_{i,n}(x)``, the basis of degree ``n`` over ``x``'s range.

    The ``n + 1`` Bernstein polynomials of degree ``n`` are ``C(n,i) t^i (1-t)^(n-i)``
    of ``x`` mapped from the basis range onto [0, 1], and they sum to one, so
    positive coefficients give a polynomial that is positive everywhere - the
    reason RooStats corrects a model with one. The basis range is ``x``'s own
    until :meth:`selectNormalizationRange` names another, and it is not where the
    density is integrated: the integral is taken over the range of the question.
    """

    def __init__(self, name: Any, title: Any, x: Any, coefList: Any = ()) -> None:
        super().__init__(name, title)
        self.x = self._proxy("x", x)
        self.coefs = self._list_proxy("coefList", [ref(c) for c in _items(coefList)])
        self._reference: str | None = None

    def selectNormalizationRange(self, rng: Any = None, force: bool = False) -> None:
        """``selectNormalizationRange``: the range the basis is mapped from.

        ROOT 6.40 replaces a range that is already set unless ``force`` is given,
        and - unlike its other shapes - leaves an unset one unset, so a caller
        that wants one has to say ``force=True``. That is what it does, so this
        does too.
        """
        if rng and (force or self._reference):
            self._reference = str(rng)

    def _basis(self) -> tuple[float, float]:
        """The ends of the range the basis is mapped from."""
        return self.x.getMin(self._reference), self.x.getMax(self._reference)

    def compute(self, ctx: Context) -> Any:
        """``evaluate()``: the coefficients times the basis polynomials of ``x``."""
        coefs = [c.compute(ctx) for c in self.coefs]
        low, high = self._basis()
        return mf.bernstein(coefs, np.asarray(self.x.compute(ctx), dtype=np.float64), low, high)

    def analytic_names(self, names: frozenset[str], rng: Any) -> frozenset[str]:
        return frozenset([self.x.GetName()]) & names

    def analytic(self, names: frozenset[str], ctx: Context, rng: Any) -> Any:
        """``analyticalIntegral``: the basis integrated over the question's range."""
        coefs = [c.compute(ctx) for c in self.coefs]
        low, high = self._basis()
        return mf.bernstein_integral(
            self.x.getMin(rng), self.x.getMax(rng), low, high, coefs
        )


class RooUniform(RooAbsPdf):
    """``RooUniform``: one, over any number of observables."""

    def __init__(self, name: Any, title: Any, x: Any) -> None:
        super().__init__(name, title)
        self.xs = self._list_proxy("x", _items(x))

    def compute(self, ctx: Context) -> Any:
        return 1.0

    def analytic_names(self, names: frozenset[str], rng: Any) -> frozenset[str]:
        return frozenset(one.GetName() for one in self.xs) & names

    def analytic(self, names: frozenset[str], ctx: Context, rng: Any) -> Any:
        total = 1.0
        for one in self.xs:
            if one.GetName() in names:
                total *= one.getMax(rng) - one.getMin(rng)
        return total

    def generator_code(self, names: frozenset[str]) -> int:
        return 1 if names and names <= frozenset(one.GetName() for one in self.xs) else 0

    def generate_event(
        self, code: int, rng: Any, names: frozenset[str] = frozenset()
    ) -> dict[str, float]:
        found = {}
        for one in self.xs:
            if not names or one.GetName() in names:
                found[one.GetName()] = one.getMin() + float(rng.rndm()) * (
                    one.getMax() - one.getMin()
                )
        return found


def _items(items: Any) -> list[Any]:
    from ..collections import as_list

    return as_list(items)


class RooPowerSum(RooAbsPdf):
    """``RooPowerSum``: ``sum_i coef_i x^exp_i`` - a power law when given one term.

    ROOT's arguments are lists of coefficients and exponents; a single number or
    variable stands for a list of one, as ``RooAbsCollection``'s conversion lets
    it, so ``RooPowerSum(n, t, x, 1.0, a)`` is ``x^a``. The integral is the
    general numeric one ROOT falls back to when it has no closed form for a term.
    """

    def __init__(self, name: Any, title: Any, x: Any, coefList: Any, expList: Any) -> None:
        super().__init__(name, title)
        from ..collections import as_list

        self.x = self._proxy("x", ref(x))
        self._coefs = [self._proxy(f"coef{i}", ref(one)) for i, one in enumerate(as_list(coefList))]
        self._exps = [self._proxy(f"exp{i}", ref(one)) for i, one in enumerate(as_list(expList))]
        if len(self._coefs) != len(self._exps):
            raise ValueError(
                "RooPowerSum needs one exponent for every coefficient; "
                f"{len(self._coefs)} coefficients and {len(self._exps)} exponents were given."
            )

    def compute(self, ctx: Context) -> Any:
        """``sum_i coef_i x^exp_i``."""
        value = self.x.compute(ctx)
        total = 0.0
        for coef, exp in zip(self._coefs, self._exps, strict=True):
            total = total + coef.compute(ctx) * np.power(value, exp.compute(ctx))
        return total
