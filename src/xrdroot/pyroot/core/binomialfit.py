"""``TBinomialEfficiencyFitter``: a function fitted to the ratio of two histograms.

Where the ratio's own errors are poor - hardly any entries, or hardly any that failed - ROOT
fits the two histograms by their binomial likelihood instead. The likelihood and the fit are
the engine's (:mod:`xrdroot.fit.binomial`); here are ROOT's options, the bins they choose, the
settings taken from the function and the messages.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import product
from typing import Any

import numpy as np

from ...fit.binomial import fit_efficiency, negative_log_likelihood
from .cformat import Form
from .fits import TFitResult, TFitResultPtr
from .mathstools import Fitter, _FCNResult
from .messages import message
from .objects import TObject

__all__ = ["TBinomialEfficiencyFitter"]

#: ``kDefaultEpsilon``: how precisely the function is averaged over a bin.
EPSILON = 1e-12
#: What ROOT's messages name as their source.
WHERE = "TBinomialEfficiencyFitter::Fit"


def _axes(histogram: Any) -> list[Any]:
    """The histogram's axes, as many as it has dimensions."""
    return [histogram.GetXaxis(), histogram.GetYaxis(), histogram.GetZaxis()][
        : histogram.GetDimension()
    ]


class _Bins:
    """The bins a fit is over: what passed and the total in each, and where they lie."""

    def __init__(self, numerator: Any, denominator: Any, function: Any, ranged: bool) -> None:
        axes = _axes(denominator)
        if ranged:
            ends = function.GetRange()
            low, high = ends[: len(axes)], ends[len(axes) :]
            spans = [(a.FindBin(x), a.FindBin(y)) for a, x, y in zip(axes, low, high, strict=True)]
        else:
            spans = [(axis.GetFirst(), axis.GetLast()) for axis in axes]
        every = list(product(*(range(first, last + 1) for first, last in spans)))
        at = [denominator.GetBin(*bins) for bins in every]
        total = np.array([denominator.GetBinContent(i) for i in at], dtype=np.float64)
        kept = np.flatnonzero(total > 0)
        self.total = total[kept]
        self.passed = np.array([numerator.GetBinContent(at[i]) for i in kept], dtype=np.float64)
        places = [every[i] for i in kept]
        self.centres = self._of(axes, places, lambda axis, n: axis.GetBinCenter(n))
        self.low = self._of(axes, places, lambda axis, n: axis.GetBinLowEdge(n))
        self.high = self._of(axes, places, lambda axis, n: axis.GetBinLowEdge(n + 1))

    @staticmethod
    def _of(axes: list[Any], places: list[Any], read: Callable[[Any, int], float]) -> Any:
        """One number per axis for every bin."""
        rows = [[read(axis, n) for axis, n in zip(axes, at, strict=True)] for at in places]
        return np.array(rows, dtype=np.float64).reshape(len(places), len(axes))


def _averaged(function: Any, bins: _Bins, epsilon: float) -> Any:
    """The function's mean over each bin: its integral, over the bin's size."""
    width = np.prod(bins.high - bins.low, axis=1)
    if bins.low.shape[1] == 1:
        return function._xrd.integrals(bins.low[:, 0], bins.high[:, 0], epsilon) / width
    boxes = np.stack([bins.low, bins.high], axis=2).reshape(len(width), -1)
    return np.array([function.Integral(*box, epsilon) for box in boxes.tolist()]) / width


def _settings(function: Any) -> dict[str, list[Any]]:
    """Each parameter's name, first step, limits and whether it is held, from the function.

    A step of nothing would hold the parameter, so ROOT takes three tenths of its value then,
    or a hundredth of one.
    """
    found: dict[str, list[Any]] = {"names": [], "errors": [], "limits": [], "fixed": []}
    for i in range(function.GetNpar()):
        name, value = function.GetParName(i), function.GetParameter(i)
        step = function.GetParError(i)
        if step <= 0:
            step = 0.3 * abs(value) or 0.01
        low, high = function.GetParLimits(i, None, None)
        fixed = low >= high and (value in (low, high) or (value == 0 and low == high == 1))
        if fixed:
            message("Info", WHERE, "Fixing parameter %s to value %f", name, value)
        elif low < high:
            message("Info", WHERE, "Setting limits for parameter %s to [%f,%f]", name, low, high)
        found["names"].append(name)
        found["errors"].append(step)
        found["limits"].append((low, high) if low < high else None)
        found["fixed"].append(fixed)
    return found


class TBinomialEfficiencyFitter(TObject):
    """``TBinomialEfficiencyFitter(passed, total)``: an efficiency fitted to two histograms."""

    def __init__(self, numerator: Any = None, denominator: Any = None) -> None:
        super().__init__()
        self._function: Any = None
        self._fitter: Any = None
        self._epsilon = EPSILON
        self.Set(numerator, denominator)

    def Set(self, numerator: Any, denominator: Any) -> None:
        """``Set(passed, total)``: other histograms to fit, with no option of the last fit."""
        self._numerator, self._denominator = numerator, denominator
        self._average = self._range = False

    def SetPrecision(self, epsilon: float) -> None:
        """``SetPrecision(eps)``: how precisely option ``I`` integrates the function."""
        self._epsilon = float(epsilon)

    def GetFitter(self) -> Any:
        """``GetFitter()``: the fitter, which has the result of the last fit."""
        self._fitter = self._fitter or Fitter()
        return self._fitter

    def EvaluateFCN(self, par: Any) -> float:
        """``EvaluateFCN(p)``: what is minimised, with the options of the last fit."""
        bins = self._bins()
        return negative_log_likelihood(bins.passed, bins.total, self._expected(bins, par))

    def _bins(self) -> _Bins:
        bins = _Bins(self._numerator, self._denominator, self._function, self._range)
        self._function.SetNumberFitPoints(len(bins.total))
        return bins

    def _expected(self, bins: _Bins, par: Any) -> Any:
        """The function's efficiency in each bin: at its centre, or its mean over the bin."""
        self._function.SetParameters(np.asarray(par, dtype=np.float64)[: self._function.GetNpar()])
        if self._average:
            return _averaged(self._function, bins, self._epsilon)
        points = bins.centres[:, 0] if bins.centres.shape[1] == 1 else bins.centres
        return self._function._xrd.evaluate(points)

    def _refused(self, function: Any) -> int:
        """The negative number ``Fit`` returns, once it has said why, or nought to go on."""
        name, wanted = function.GetName(), function.GetNdim()
        if function.GetNpar() <= 0:
            message("Error", WHERE, "function %s has illegal number of parameters = %d",
                    name, function.GetNpar())  # fmt: skip
            return -3
        if not self._numerator or not self._denominator:
            message("Error", WHERE, "No numerator or denominator histograms set")
            return -5
        if wanted != self._numerator.GetDimension():
            message("Error", WHERE, "function %s dimension, %d, does not match histogram "
                    "dimension, %d", name, wanted, self._numerator.GetDimension())  # fmt: skip
            return -4
        above, below = _axes(self._numerator), _axes(self._denominator)
        if [axis.GetNbins() for axis in above] != [axis.GetNbins() for axis in below]:
            message("Error", WHERE, "numerator and denominator histograms do not have identical "
                    "numbers of bins")  # fmt: skip
            return -6
        return 0

    def Fit(self, f1: Any, option: Any = "") -> TFitResultPtr:
        """``Fit(f, option)``: the function fitted, from its parameters, steps and limits.

        ``I`` averages it over each bin, ``R`` keeps to its range, ``Q`` says nothing and ``S``
        hands the result back.
        """
        if not f1:
            return TFitResultPtr(None, -1)
        options = str(option).upper()
        self._average, self._range = "I" in options, "R" in options
        refused = self._refused(f1)
        if refused:
            return TFitResultPtr(None, refused)
        self._function = f1
        bins = self._bins()
        found = fit_efficiency(lambda p: self._expected(bins, p), bins.passed, bins.total,
                               f1.GetParameters(), **_settings(f1))  # fmt: skip
        self._store(found, quiet="Q" in options)
        if "S" not in options:
            return TFitResultPtr(None, found.status)
        name = str(Form("TBinomialEfficiencyFitter_result_of_%s", f1.GetName()))
        result = TFitResult(found, name)
        result.SetTitle(name)
        return TFitResultPtr(result)

    def _store(self, found: Any, quiet: bool) -> None:
        """The result put in the fitter and in the function, and printed unless ``quiet``."""
        function = self._function
        self.GetFitter()._result = _FCNResult(found)
        if not found.valid and not quiet:
            message("Warning", WHERE, "Abnormal termination of minimization.")
        function.SetNDF(found.ndf)
        function.SetChisquare(found.chi2)
        function.SetParameters(found.parameters)
        function.SetParErrors(found.errors)
        if not quiet:
            message("Info", WHERE, "Successful Result from Binomial Efficiency fitter of function "
                    "%s", function.GetName())  # fmt: skip
            print(found.summary())
