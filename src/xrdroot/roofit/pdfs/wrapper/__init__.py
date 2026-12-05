"""``RooWrapperPdf``: a function of the observables, made a density of them.

RooFit has interfaces that take a density - a fit, a plot, an addition - and a
function that describes the data in the same way but is not one. Wrapping it
divides it by its integral, as any density is normalised, and leaves everything
else to the function: its closed-form integral, where a curve of it is sampled.
With ``selfNormalized`` set the values are not divided, only the type changes.
"""

from __future__ import annotations

from typing import Any

from ...pdf import RooAbsPdf
from ...real import Context

__all__ = ["RooWrapperPdf"]


class RooWrapperPdf(RooAbsPdf):
    """``RooWrapperPdf``: a :class:`~xrdroot.roofit.real.RooAbsReal` used as a density."""

    def __init__(
        self, name: Any, title: Any, inputFunction: Any, selfNormalized: bool = False
    ) -> None:
        super().__init__(name, title)
        self.func = self._proxy("inputFunction", inputFunction)
        self._self_normalized = bool(selfNormalized)

    def selfNormalized(self) -> bool:
        """Whether the wrapped values are already densities, and so are left alone."""
        return self._self_normalized

    def function(self) -> Any:
        """The function wrapped: ROOT's accessor, which a model that was saved and read uses."""
        return self.func

    def compute(self, ctx: Context) -> Any:
        """``evaluate()``: the wrapped function's value, which the density then normalises."""
        return self.func.compute(ctx)

    def analytic_names(self, names: frozenset[str], rng: Any) -> frozenset[str]:
        """Whatever the wrapped function integrates in closed form: wrapping changes no variable."""
        return frozenset(self.func.analytic_names(names, rng))

    def analytic(self, names: frozenset[str], ctx: Context, rng: Any) -> Any:
        return self.func.analytic(names, ctx, rng)

    def integral_code(self, names: frozenset[str]) -> int:
        return int(self.func.integral_code(names))

    def plot_sampling_hint(self, name: str, xlo: float, xhi: float) -> Any:
        """Where a curve of the wrapped function would be sampled."""
        return self.func.plot_sampling_hint(name, xlo, xhi)
