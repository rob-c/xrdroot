"""``RooJeffreysPrior``: the Jeffreys prior of a pdf, from an Asimov fit's covariance.

The Fisher information a pdf holds in its parameters is the inverse of the covariance a fit
of its own Asimov dataset returns - the trick Cowan, Cranmer, Gross and Vitells' asymptotic
formulae rest on - and the Jeffreys prior is the square root of that information's
determinant. Each value therefore generates a binned expected dataset, fits it and inverts a
covariance: the numerical integration a plot's normalisation needs runs a fit per step, so
the one-parameter prior is given the adaptive Gauss-Kronrod integrator, as ROOT's
constructor chooses it, and ROOT warns that evaluating complicated PDFs may take long.
"""

from __future__ import annotations

from typing import Any

from ..helpers import LocalChangeMsgLevel
from ..messages import WARNING
from ..pdf import RooAbsPdf
from ..real import Context
from .basic import _items, ref

__all__ = ["RooJeffreysPrior"]

#: How much wider the clone's parameter ranges are made: a tenth of the span at each end.
WIDENED_BY = 0.1


class RooJeffreysPrior(RooAbsPdf):
    """``RooJeffreysPrior(name, title, nominal, paramSet, obsSet)``: ``sqrt(det(inverse(cov)))``
    at the parameters' current values, the covariance a fit of ``nominal``'s own Asimov data
    returns.

    The pdf and its variables are cloned once, and the clone's parameter ranges widened by a
    tenth of their span at each end - a fit near a parameter's limit still converges, which is
    why ROOT clones - and the clone is reused while the prior lives: each evaluation sets the
    clone's parameters from ``paramSet``'s current values, so the prior follows a plot's
    points. Nothing the internal fit would say is printed: ROOT raises the message level for
    the duration, and the fit itself runs at print level -1.
    """

    def __init__(self, name: Any, title: Any, nominal: Any, paramSet: Any, obsSet: Any) -> None:
        super().__init__(name, title)
        self._nominal = self._proxy("nominal", ref(nominal))
        self._params = self._list_proxy("paramSet", _items(paramSet))
        self._obs = self._list_proxy("obsSet", _items(obsSet))
        self._cloned: tuple[Any, Any] | None = None
        if len(self._params) == 1:
            # ``createOnTheFly`` makes the config, so it is there once asked for.
            config = self.specialIntegratorConfig(True)
            assert config is not None
            config.method1D().setLabel("RooAdaptiveGaussKronrodIntegrator1D")

    def paramList(self) -> Any:
        """``paramList()``: the parameters the prior is taken over."""
        return self._params

    def lowList(self) -> Any:
        """``lowList()``: the observables the Asimov data is generated of."""
        return self._obs

    def _clone_widened(self) -> tuple[Any, Any]:
        """The pdf cloned, with every parameter's range widened: a tenth of its span at each end."""
        pdf = self._nominal.cloneTree()
        variables = pdf.getParameters(self._obs)
        for one in variables:
            low, high = one.getMin(), one.getMax()
            span = high - low
            one.setRange(low - WIDENED_BY * span, high + WIDENED_BY * span)
        return pdf, variables

    def compute(self, ctx: Context) -> Any:
        """``evaluate()``: generate the Asimov data, fit it, invert the covariance - the value at
        the parameters as they are now."""
        if self._cloned is None:
            self._cloned = self._clone_widened()
        pdf, variables = self._cloned
        with LocalChangeMsgLevel(WARNING):
            variables.assign(self._params)
            data = pdf.generateBinned(self._obs, ExpectedData=True)
            found = pdf.fitTo(data, Save=True, PrintLevel=-1, Minos=False, SumW2Error=False)
            covariance = found.covarianceMatrix()
            covariance.Invert()
            return covariance.Determinant() ** 0.5
