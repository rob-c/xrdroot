"""``TFitResult`` and ``TFitResultPtr``: what ``Fit`` hands back, by ROOT's accessors.

Beneath is :class:`xrdroot.FitResult`, which is ROOT's fit - its options,
starting values, Minuit through iminuit, and the summary ROOT prints - so
``r.Parameter(1)``, ``r.Chi2()`` and ``r.Print("V")`` are that result's.
A ``TFitResultPtr`` is a status as a number, ``int(r) == 0`` for a good
fit, and the result itself through ``->``, which in Python is ``.``.
"""

from __future__ import annotations

import sys
from typing import Any

import numpy as np

from ...rdf.frame import GetThreadPoolSize
from ..linalg.matrices import TMatrixD, TMatrixDSym  # noqa: F401 - what fits hand back
from .messages import message
from .objects import TNamed
from .wrapping import unwrap, wrap

__all__ = ["TFitResult", "TFitResultPtr"]


class TFitResult(TNamed):
    """``TFitResult``: the parameters found, their errors, and how good the fit was."""

    CLASS_TITLE = "Class holding the result of the fit"

    def __init__(self, result: Any = None, name: str = "") -> None:
        super().__init__(name, "TFitResult")
        self._xrd = result

    def Parameter(self, i: int) -> float:
        return float(self._xrd.parameter(int(i)))

    def ParError(self, i: int) -> float:
        return float(self._xrd.error(int(i)))

    def Error(self, i: Any, *rest: Any) -> Any:
        """``Error(i)``: the parameter's error, as ``ParError``."""
        return self.ParError(int(i))

    def LowerError(self, i: int) -> float:
        return float(self._xrd.lower_error(int(i)))

    def UpperError(self, i: int) -> float:
        return float(self._xrd.upper_error(int(i)))

    def Parameters(self) -> np.ndarray[Any, Any]:
        return np.array(self._xrd.parameters)

    GetParams = Parameters

    def Errors(self) -> np.ndarray[Any, Any]:
        return np.array(self._xrd.errors)

    GetErrors = Errors

    def ParName(self, i: int) -> str:
        return str(self._xrd.parameter_names[int(i)])

    def Index(self, name: Any) -> int:
        names = list(self._xrd.parameter_names)
        return names.index(str(name)) if str(name) in names else -1

    def NPar(self) -> int:
        return len(self._xrd.parameter_names)

    NTotalParameters = NPar

    def NFreeParameters(self) -> int:
        return self.NPar() - int(sum(self._xrd.fixed))

    def IsParameterFixed(self, i: int) -> bool:
        return bool(self._xrd.fixed[int(i)])

    def IsParameterBound(self, i: int) -> bool:
        return bool(self._xrd.bounded[int(i)])

    def Chi2(self) -> float:
        return float(self._xrd.chi2)

    def Ndf(self) -> int:
        return int(self._xrd.ndf)

    def Prob(self) -> float:
        return float(self._xrd.prob)

    def MinFcnValue(self) -> float:
        return float(self._xrd.fcn)

    def Edm(self) -> float:
        return float(self._xrd.edm)

    def NCalls(self) -> int:
        return int(self._xrd.nfev)

    def Status(self) -> int:
        return int(self._xrd.status)

    def IsValid(self) -> bool:
        return bool(self._xrd.valid)

    def IsEmpty(self) -> bool:
        return self._xrd is None

    def CovMatrixStatus(self) -> int:
        return 3 if self._xrd.valid else 1

    def MinimizerType(self) -> str:
        return str(self._xrd.minimizer)

    def CovMatrix(self, i: int, j: int) -> float:
        return float(self._xrd.covariance[int(i), int(j)])

    def Correlation(self, i: int, j: int) -> float:
        return float(self._xrd.correlation[int(i), int(j)])

    def GetCovarianceMatrix(self) -> TMatrixDSym:
        return TMatrixDSym(self._xrd.covariance)

    def GetCorrelationMatrix(self) -> TMatrixDSym:
        return TMatrixDSym(self._xrd.correlation)

    def FittedFunction(self) -> Any:
        from .wrapping import wrap

        return wrap(self._xrd.function)

    def Print(self, option: str = "") -> None:
        """``Print``: the summary ROOT prints after a fit; ``"V"`` adds the matrices."""
        print(self._xrd.summary(covariance="V" in str(option).upper()))


class TFitResultPtr:
    """``TFitResultPtr``: the fit's status as an ``int``, and its result through attributes."""

    def __init__(self, result: TFitResult | None = None, status: int = 0) -> None:
        self._result = result
        self._status = int(status if result is None or result._xrd is None else result.Status())

    def Get(self) -> TFitResult | None:
        return self._result

    def __int__(self) -> int:
        return self._status

    def __index__(self) -> int:
        return self._status

    def __eq__(self, other: object) -> bool:
        return self._status == other if isinstance(other, int) else self is other

    def __hash__(self) -> int:
        return hash(self._status)

    def __bool__(self) -> bool:
        return self._result is not None

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_") or self._result is None:
            raise AttributeError(name)
        return getattr(self._result, name)

    def __repr__(self) -> str:
        return f"<TFitResultPtr status {self._status}>"


def _model(f1: Any) -> Any:
    """What to fit: a ``TF1``'s function, a function by name, or a formula.

    A name is looked up as ``TH1::Fit`` looks it up, with ``gROOT->GetFunction``:
    a function made under that name, or one of the standard shapes, made once
    and kept. The fit writes its result into that one function, so a second fit
    of ``"gaus"`` takes the first one's errors as its first steps, as ROOT's does.
    """
    if not isinstance(f1, str):
        return unwrap(f1)
    from .troot import gROOT

    named = gROOT.GetFunction(f1)
    return unwrap(named) if named is not None else f1


#: The status of a fit that had nothing to fit, which ROOT neither keeps nor draws.
NO_DATA = -1


def _found(held: Any, model: Any, option: str, chosen: Any, objective: Any) -> Any:
    """The fit of the engine's object: its own method's, or to the objective option ``U`` has.

    Under ``EnableImplicitMT`` ROOT sums the points of every fit in a piece for each thread, and
    so does this, to end at the same last digits."""
    from ...fit import cost, fit_object

    with cost.threads(GetThreadPoolSize()):
        if objective is None:
            return held.fit(model, option, chosen)
        return fit_object(held, model, option, chosen, objective=objective)


def _show(target: Any, option: str, goption: str) -> None:
    """``StoreAndDrawFitFunction``'s drawing: a fitted histogram goes on the pad, its fit on it.

    It is drawn unless the options say not to keep the fit (``N``) or not to draw it (``0``), it
    has three dimensions, or the current pad has it already - when the pad is only marked as
    changed. A graph is never drawn by its fit. The pads belong to the graphics component above
    this one, so the current one is reached through the namespace, as ``TAxis::UnZoom`` does.
    """
    from .hists import TH1

    if not isinstance(target, TH1) or target.GetDimension() > 2 or set("N0") & set(option.upper()):
        return
    pad = getattr(sys.modules.get("xrdroot.pyroot"), "gPad", None)
    if pad and any(item is target for item in pad.GetListOfPrimitives()):
        pad.Modified()
    else:
        target.Draw(goption)


def fit(
    target: Any, f1: Any, option: str, goption: str, span: tuple[float, float], xrd: Any = None
) -> TFitResultPtr:
    """``Fit`` of a histogram, a graph or a multigraph, as ``TH1::Fit`` and ``TGraph::Fit`` do."""
    from .fitters import remember, user_objective

    low, high = float(span[0]), float(span[1])
    chosen = (low, high) if low < high else None
    model = _model(f1)
    fcn, objective = user_objective(str(option), wrap(model) if isinstance(f1, str) else f1)
    try:
        held = unwrap(target) if xrd is None else xrd
        found = _found(held, model, str(option), chosen, objective)
    except ValueError as why:
        message("Warning", "Fit", "Fit data is empty (%s)", str(why))
        return TFitResultPtr(None, NO_DATA)
    remember(found, target, wrap(found.function) if isinstance(f1, str) else f1, fcn)
    _show(target, str(option), str(goption))
    name = f"TFitResult-{target.GetName()}-{getattr(unwrap(f1), 'name', f1)}"
    return TFitResultPtr(TFitResult(found, name))
