"""``TUnfoldDensity``: unfolding with a binning scheme for the truth and for the data.

Knowing what each bin is - how wide, in which variable, next to which others - the conditions
can be put on the *density*, and along one axis of a distribution at a time; and every result
comes back as a histogram of the scheme's own axes, or of some of them with the rest summed over.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import partial
from typing import Any

import numpy as np

from ...unfold import Scheme, scan_tau
from ...unfold.binning import Neighbours, Steering
from ...unfold.inversion import Matrix
from ...unfold.response import CURVATURE, DERIVATIVE, NO_CONDITIONS, SIZE
from . import enums
from .cells import assign, cells, give, plane
from .schemes import TUnfoldBinning
from .tunfold import TUnfoldSys, _spline

__all__ = ["TUnfoldDensity"]

#: The letters that steer the conditions: leave out the underflow (``U``) and overflow (``O``)
#: bins, or only count them in the mean width (``u``, ``o``); divide by the distance of the
#: bins (``b``), in units of the mean width (``B``); wrap round (``p``); leave an axis out (``N``).
CONDITIONS = "uUoObBpN"


class _Along:
    """The conditions along one axis of one distribution, as they are put one by one."""

    def __init__(self, node: Scheme, factors: dict[int, float], axis: int, steer: Steering,
                 wrong: Callable[[], None]) -> None:  # fmt: skip
        self._node, self._factors, self._axis, self._wrong = node, factors, axis, wrong
        self._periodic = steer.has("p", axis)
        self._spaced = steer.has("b", axis) or steer.has("B", axis)
        under, over = steer.has("u", axis) or steer.has("U", axis), (
            steer.has("o", axis) or steer.has("O", axis))  # fmt: skip
        self._unit = node.axes[axis].mean_width(under, over) if steer.has("B", axis) else 1.0

    def _around(self, number: int) -> Neighbours:
        found = self._node.neighbours(number, self._axis, self._periodic)
        if found.fault:
            self._wrong()
        return found

    def slope(self, number: int) -> list[tuple[int, float]]:
        """A bin against the next."""
        found = self._around(number)
        if found.after < 0:
            return []
        scale = 1.0
        if self._spaced:
            apart = found.distance_after
            scale = self._unit / apart if apart > 0.0 else 0.0
        return [(number, -self._factors[number] * scale),
                (found.after, self._factors[found.after] * scale)]  # fmt: skip

    def bend(self, number: int) -> list[tuple[int, float]]:
        """A bin against those on both its sides."""
        found = self._around(number)
        if found.before < 0 or found.after < 0:
            return []
        below, centre, above = 1.0, -2.0, 1.0
        if self._spaced:
            below, centre, above = self._spacing(-found.distance_before, found.distance_after)
        return [(found.before, self._factors[found.before] * below),
                (number, self._factors[number] * centre),
                (found.after, self._factors[found.after] * above)]  # fmt: skip

    def _spacing(self, behind: float, ahead: float) -> tuple[float, float, float]:
        """The factors of a second difference between bins that are not evenly spaced."""
        if not (behind > 0.0 and ahead > 0.0):
            return 0.0, 0.0, 0.0
        unit = self._unit**2.0 / (behind + ahead)
        return unit / behind, -2.0 * (unit * (0.5 / behind + 0.5 / ahead)), unit / ahead


#: What is said of a scheme that has not the histogram's bins, as ROOT spaces each.
_INCOMPATIBLE = {
    "output": "Output binning incompatible number of bins: axis %d binning scheme %d (%d)",
    "input": "Input binning incompatible number of bins:axis %d binning scheme %d (%d) ",
}


class TUnfoldDensity(TUnfoldSys):
    """``TUnfoldDensity``: :class:`TUnfoldSys` over binning schemes, regularising the density."""

    CLASS_TITLE = "Unfolding with densities"

    EDensityMode, EScanTauMode = enums.EDensityMode, enums.EScanTauMode
    kDensityModeNone, kDensityModeBinWidth, kDensityModeUser, kDensityModeBinWidthAndUser = (
        EDensityMode
    )
    (kEScanTauRhoAvg, kEScanTauRhoMax, kEScanTauRhoAvgSys, kEScanTauRhoMaxSys,
     kEScanTauRhoSquareAvg, kEScanTauRhoSquareAvgSys) = EScanTauMode  # fmt: skip

    def __init__(self, hist_A: Any = None, histmap: int = 0, regmode: int = CURVATURE,
                 constraint: int = 1, densityMode: int = 3, outputBins: Any = None,
                 inputBins: Any = None, regularisationDistribution: Any = None,
                 regularisationAxisSteering: Any = "*[UOB]") -> None:  # fmt: skip
        self._output: Any = None
        super().__init__(hist_A, histmap, NO_CONDITIONS, constraint)
        if hist_A is None:
            return
        self._conditions: Any = None
        axes = [hist_A.GetXaxis(), hist_A.GetYaxis()]
        truth, data = axes if int(histmap) == 0 else axes[::-1]
        self._output = outputBins or TUnfoldBinning(truth, 1, 1)
        self._input = inputBins or TUnfoldBinning(data, 0, 0)
        self._check("output", self._output, truth, outputBins is None)
        self._check("input", self._input, data, inputBins is None)
        for number in np.flatnonzero(self._response.index < 0):
            self.Info("TUnfold", "*NOT* unfolding bin %s", self.GetOutputBinName(int(number)))
        if regmode != NO_CONDITIONS:
            self.RegularizeDistribution(regmode, densityMode, regularisationDistribution,
                                        regularisationAxisSteering)  # fmt: skip

    def _check(self, word: str, scheme: Any, axis: Any, own: bool) -> None:
        """Complain of a scheme that is part of another, or has not the histogram's bins."""
        if scheme.GetParentNode() is not None:
            self.Error("TUnfoldDensity",
                       f"Invalid {word} binning scheme (node is not the root node)")  # fmt: skip
        mapped = scheme.GetTH1xNumberOfBins(True), scheme.GetTH1xNumberOfBins(own)
        if axis.GetNbins() not in mapped:
            self.Error("TUnfoldDensity", _INCOMPATIBLE[word], axis.GetNbins(), *mapped)

    def GetOutputBinName(self, iBinX: int) -> str:
        """``GetOutputBinName``: a truth bin, as its scheme names it."""
        return super().GetOutputBinName(iBinX) if self._output is None else (
            str(self._output.GetBinName(iBinX)))  # fmt: skip

    # - the conditions

    def RegularizeDistribution(self, regmode: int, densityMode: int, distribution: Any = None,
                               axisSteering: Any = None) -> None:  # fmt: skip
        """``RegularizeDistribution``: hold down one distribution, or every one."""
        wanted = None if not distribution else str(distribution)
        for node in self._output.scheme.walk():
            if wanted is None or wanted == node.label:
                self._regularise(node, int(regmode), int(densityMode), axisSteering or None)

    def _regularise(self, node: Scheme, mode: int, density: int, text: str | None) -> None:
        """The conditions on one node's own distribution, and a scheme that numbers them."""
        if self._conditions is None:
            self._conditions = TUnfoldBinning("regularisation")
        numbered = self._conditions.AddBinning(node.label)
        steer = Steering(node.owner._steered(text, CONDITIONS), ())
        flows = frozenset().union(*(steer.axes[letter] for letter in "uUoO"))
        if steer.axes["p"] & flows:
            self.Error("RegularizeOneDistribution", "axis steering %s is not valid", text)
        self.Info("RegularizeOneDistribution",
                  "regularizing %s regMode=%d densityMode=%d axisSteering=%s",
                  node.label, mode, density, text or "")  # fmt: skip
        factors = self._factors(node, density, steer)
        if mode == SIZE:
            self._hold("size", ([(bin, factor)] for bin, factor in factors.items()), numbered)
        elif mode in (DERIVATIVE, CURVATURE):
            self._hold_differences(node, mode, factors, steer, numbered, text)

    def _factors(self, node: Scheme, density: int, steer: Steering) -> dict[int, float]:
        """What each bin's content is multiplied with, zero for those left out."""
        scheme, found = self._output.scheme, {}
        for number in range(node.first, node.first + node.size):
            factor = 1.0
            if density & self.kDensityModeBinWidth:
                size = scheme.size_of(number)
                factor = 1.0 / size if size > 0.0 else 0.0
            if density & self.kDensityModeUser:
                factor *= scheme.factor_of(number)
            under, over = node.outer_status(number)
            left_out = any(under >> axis & 1 for axis in steer.axes["U"]) or any(
                over >> axis & 1 for axis in steer.axes["O"])  # fmt: skip
            found[number] = 0.0 if left_out else factor
        return found

    def _hold_differences(self, node: Scheme, mode: int, factors: dict[int, float],
                          steer: Steering, numbered: Any, text: str | None) -> None:  # fmt: skip
        """The slope or the bend along each axis that the steering does not leave out."""
        for at, axis in enumerate(node.axes):
            wrapped = any(steer.has(letter, at) for letter in CONDITIONS[:-1])
            if steer.has("N", at) and not wrapped:
                continue
            wrong = partial(self.Error, "RegularizeOneDistribution", "invalid option %s "
                            "(isPeriodic) for axis %s (has underflow or overflow)", text,
                            axis.name)  # fmt: skip
            along = _Along(node, factors, at, steer, wrong)
            one = along.slope if mode == DERIVATIVE else along.bend
            kind = "derivative_" if mode == DERIVATIVE else "curvature_"
            self._hold(kind + axis.name,
                       (one(number) for number, factor in factors.items() if factor),
                       numbered)  # fmt: skip

    def _hold(self, name: str, conditions: Any, numbered: Any) -> None:
        """Put each condition whose factors are all there, and number those that were put."""
        put = sum(
            self._work.conditions.add(terms)
            for terms in conditions
            if terms and all(factor != 0.0 for _, factor in terms)
        )
        if put:
            numbered.AddBinning(name, put)

    # - the results, as histograms of the schemes

    def _truth(self, distribution: Any) -> Any:
        return self._output.FindNode(distribution or None)

    def _data(self, distribution: Any) -> Any:
        return self._input.FindNode(distribution or None)

    def _vector(self, fill: Callable[..., Any], node: Any, name: Any, title: Any, steering: Any,
                original: bool) -> Any:  # fmt: skip
        """A histogram of a node's bins, filled; nothing where there was nothing to fill."""
        hist, sent = node.booked(name, original, title, steering)
        if fill(hist, sent) is False:
            hist.Delete()
            return None
        return hist

    def _covariance(self, fill: Callable[..., Any], name: Any, title: Any, distribution: Any,
                    steering: Any, original: bool) -> Any:  # fmt: skip
        """A histogram of the covariance of a truth node's bins, filled."""
        hist, sent = self._truth(distribution).squared(name, original, title, steering)
        fill(hist, sent)
        return hist

    def GetOutput(self, histogramName: Any, histogramTitle: Any = None,
                  distributionName: Any = None, projectionMode: Any = None,
                  useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetOutput``: the truth, with the data's errors."""
        if not isinstance(histogramName, str):
            return super().GetOutput(histogramName, histogramTitle)
        return self._vector(super().GetOutput, self._truth(distributionName), histogramName,
                            histogramTitle, projectionMode, useAxisBinning)  # fmt: skip

    def GetBias(self, histogramName: Any, histogramTitle: Any = None,
                distributionName: Any = None, projectionMode: Any = None,
                useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetBias``: what the regularisation holds the truth to."""
        if not isinstance(histogramName, str):
            return super().GetBias(histogramName, histogramTitle)
        return self._vector(super().GetBias, self._truth(distributionName), histogramName,
                            histogramTitle, projectionMode, useAxisBinning)  # fmt: skip

    def GetFoldedOutput(self, histogramName: Any, histogramTitle: Any = None,
                        distributionName: Any = None, projectionMode: Any = None,
                        useAxisBinning: bool = True, addBgr: bool = False) -> Any:  # fmt: skip
        """``GetFoldedOutput``: the truth as it would be measured, with the backgrounds if asked."""
        if not isinstance(histogramName, str):
            return super().GetFoldedOutput(histogramName, histogramTitle)
        fill = super().GetFoldedOutput

        def both(hist: Any, sent: Matrix) -> None:
            fill(hist, sent)
            if addBgr:
                TUnfoldSys.GetBackground(self, hist, None, sent, 0, False)

        return self._vector(both, self._data(distributionName), histogramName, histogramTitle,
                            projectionMode, useAxisBinning)  # fmt: skip

    def GetBackground(self, histogramName: Any, bgrSource: Any = None,  # type: ignore[override]
                      histogramTitle: Any = None,
                      distributionName: Any = None, projectionMode: Any = None,
                      useAxisBinning: bool = True, includeError: int = 3) -> Any:  # fmt: skip
        """``GetBackground``: one background, or all of them."""
        fill = super().GetBackground
        return self._vector(lambda hist, sent: fill(hist, bgrSource, sent, includeError, True),
                            self._data(distributionName), histogramName, histogramTitle,
                            projectionMode, useAxisBinning)  # fmt: skip

    def GetInput(self, histogramName: Any, histogramTitle: Any = None,
                 distributionName: Any = None, projectionMode: Any = None,
                 useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetInput``: the data as they are unfolded."""
        if not isinstance(histogramName, str):
            return super().GetInput(histogramName, histogramTitle)
        return self._vector(super().GetInput, self._data(distributionName), histogramName,
                            histogramTitle, projectionMode, useAxisBinning)  # fmt: skip

    def GetRhoItotal(self, histogramName: Any, histogramTitle: Any = None,
                     distributionName: Any = None, projectionMode: Any = None,
                     useAxisBinning: bool = True, ematInv: Any = None) -> Any:  # fmt: skip
        """``GetRhoItotal``: the global correlations, every source of error included."""
        if not isinstance(histogramName, str):
            return super().GetRhoItotal(histogramName, histogramTitle, distributionName)
        return self._correlated(super().GetRhoItotal, histogramName, histogramTitle,
                                distributionName, projectionMode, useAxisBinning,
                                ematInv)  # fmt: skip

    def GetRhoIstatbgr(self, histogramName: Any, histogramTitle: Any = None,
                       distributionName: Any = None, projectionMode: Any = None,
                       useAxisBinning: bool = True, ematInv: Any = None) -> Any:  # fmt: skip
        """``GetRhoIstatbgr``: the global correlations from the data and the backgrounds."""
        return self._correlated(self.GetRhoI, histogramName, histogramTitle, distributionName,
                                projectionMode, useAxisBinning, ematInv)  # fmt: skip

    def _correlated(self, fill: Callable[..., Any], name: Any, title: Any, distribution: Any,
                    steering: Any, original: bool, wanted: Any) -> Any:  # fmt: skip
        """Global correlations, and the inverse of the covariance they come from if wanted."""
        node = self._truth(distribution)
        hist, sent = node.booked(name, original, title, steering)
        inverse = None
        if wanted is not None and hist.GetDimension() == 1:
            inverse = node.squared(f"{name}_inverseEMAT", original, title, steering)[0]
        elif wanted is not None:
            self.Error("GetRhoItotal", "can not return inverse of error matrix for this binning")
        fill(hist, sent, inverse)
        if inverse is not None:
            give([wanted], [inverse])
        return hist

    def GetDeltaSysSource(self, source: Any, histogramName: Any,  # type: ignore[override]
                          histogramTitle: Any = None,
                          distributionName: Any = None, projectionMode: Any = None,
                          useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetDeltaSysSource``: how far one systematic source moves the truth."""
        if not isinstance(source, str):
            return super().GetDeltaSysSource(source, histogramName, histogramTitle)
        fill = super().GetDeltaSysSource
        return self._vector(lambda hist, sent: fill(hist, source, sent),
                            self._truth(distributionName), histogramName, histogramTitle,
                            projectionMode, useAxisBinning)  # fmt: skip

    def GetDeltaSysBackgroundScale(self, bgrSource: Any, histogramName: Any,
                                   histogramTitle: Any = None, distributionName: Any = None,
                                   projectionMode: Any = None,
                                   useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetDeltaSysBackgroundScale``: how far a background's scale error moves the truth."""
        fill = super().GetDeltaSysBackgroundScale
        return self._vector(lambda hist, sent: fill(hist, bgrSource, sent),
                            self._truth(distributionName), histogramName, histogramTitle,
                            projectionMode, useAxisBinning)  # fmt: skip

    def GetDeltaSysTau(self, histogramName: Any, histogramTitle: Any = None,
                       distributionName: Any = None, projectionMode: Any = None,
                       useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetDeltaSysTau``: how far the error of the strength moves the truth."""
        return self._vector(super().GetDeltaSysTau, self._truth(distributionName), histogramName,
                            histogramTitle, projectionMode, useAxisBinning)  # fmt: skip

    def GetEmatrixSysUncorr(self, histogramName: Any, histogramTitle: Any = None,
                            distributionName: Any = None, projectionMode: Any = None,
                            useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetEmatrixSysUncorr``: the covariance from the response's statistical errors."""
        if not isinstance(histogramName, str):
            clear = True if distributionName is None else bool(distributionName)
            return super().GetEmatrixSysUncorr(histogramName, histogramTitle, clear)
        return self._covariance(super().GetEmatrixSysUncorr, histogramName, histogramTitle,
                                distributionName, projectionMode, useAxisBinning)  # fmt: skip

    def GetEmatrixSysBackgroundUncorr(self, bgrSource: Any, histogramName: Any,
                                      histogramTitle: Any = None, distributionName: Any = None,
                                      projectionMode: Any = None,
                                      useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetEmatrixSysBackgroundUncorr``: from a background's independent errors."""
        fill = super().GetEmatrixSysBackgroundUncorr
        return self._covariance(lambda hist, sent: fill(hist, bgrSource, sent, False),
                                histogramName, histogramTitle, distributionName, projectionMode,
                                useAxisBinning)  # fmt: skip

    def GetEmatrixInput(self, histogramName: Any, histogramTitle: Any = None,
                        distributionName: Any = None, projectionMode: Any = None,
                        useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetEmatrixInput``: the covariance from the data's own errors."""
        return self._covariance(super().GetEmatrixInput, histogramName, histogramTitle,
                                distributionName, projectionMode, useAxisBinning)  # fmt: skip

    def GetEmatrixTotal(self, histogramName: Any, histogramTitle: Any = None,
                        distributionName: Any = None, projectionMode: Any = None,
                        useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetEmatrixTotal``: the covariance from every source there is."""
        if not isinstance(histogramName, str):
            return super().GetEmatrixTotal(histogramName, histogramTitle)
        return self._covariance(super().GetEmatrixTotal, histogramName, histogramTitle,
                                distributionName, projectionMode, useAxisBinning)  # fmt: skip

    def GetRhoIJtotal(self, histogramName: Any, histogramTitle: Any = None,
                      distributionName: Any = None, projectionMode: Any = None,
                      useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetRhoIJtotal``: the correlations, every source of error included."""
        hist = self.GetEmatrixTotal(histogramName, histogramTitle, distributionName,
                                    projectionMode, useAxisBinning)  # fmt: skip
        values = plane(hist, cells(hist))
        width = np.sqrt(np.maximum(np.diagonal(values), 0.0))
        usable = np.outer(width > 0.0, width > 0.0)
        rho = np.where(usable, values / np.where(usable, np.outer(width, width), 1.0), 0.0)
        np.fill_diagonal(rho, np.where(width > 0.0, 1.0, 0.0))
        assign(hist, np.arange(rho.size), rho.ravel())
        return hist

    def GetProbabilityMatrix(self, histogramName: Any, histogramTitle: Any = None,
                             useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetProbabilityMatrix``: the response as probabilities, the truth along x."""
        if not isinstance(histogramName, str):
            return super().GetProbabilityMatrix(histogramName, histogramTitle)
        hist = TUnfoldBinning.CreateHistogramOfMigrations(
            self._output, self._input, histogramName, useAxisBinning, useAxisBinning,
            histogramTitle)  # fmt: skip
        super().GetProbabilityMatrix(hist, self.kHistMapOutputHoriz)
        return hist

    def GetDXDY(self, histogramName: Any, histogramTitle: Any = None,
                useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetDXDY``: how each truth bin moves with each measured one."""
        if not isinstance(histogramName, str):
            return super().GetDXDY(histogramName)
        hist = TUnfoldBinning.CreateHistogramOfMigrations(
            self._output, self._input, histogramName, useAxisBinning, useAxisBinning,
            histogramTitle)  # fmt: skip
        super().GetDXDY(hist)
        return hist

    def _numbered(self, method: str) -> Any:
        """The scheme that numbers the conditions, made again if it is not of these."""
        rows, scheme = self.GetNr(), self._conditions
        if scheme is not None and scheme.GetEndBin() - scheme.GetStartBin() != rows:
            self.Warning(method, "remove invalid scheme of regularisation conditions %d %d",
                         scheme.GetEndBin(), rows)  # fmt: skip
            scheme = None
        if scheme is None:
            scheme = self._conditions = TUnfoldBinning("regularisation", rows)
            self.Warning(method, "create flat regularisation conditions scheme")
        return scheme

    def GetL(self, histogramName: Any, histogramTitle: Any = None,
             useAxisBinning: bool = True) -> Any:  # fmt: skip
        """``GetL``: the regularisation's conditions, one to a bin along y."""
        if not isinstance(histogramName, str):
            return super().GetL(histogramName)
        hist = TUnfoldBinning.CreateHistogramOfMigrations(
            self._output, self._numbered("GetL"), histogramName, useAxisBinning, useAxisBinning,
            histogramTitle)  # fmt: skip
        super().GetL(hist)
        return hist

    def GetLxMinusBias(self, histogramName: Any, histogramTitle: Any = None) -> Any:
        """``GetLxMinusBias``: how far each condition is from being met."""
        scheme = self._numbered("GetLxMinusBias")
        left = self._work.conditions.matrix @ (
            self._work.result.truth - self._work.bias_scale * self._work.bias)  # fmt: skip
        hist = scheme.CreateHistogram(histogramName, False, None, histogramTitle)
        filled = np.flatnonzero(left)
        assign(hist, filled + 1, left[filled])
        return hist

    def GetInputBinning(self, distributionName: Any = None) -> Any:
        return self._data(distributionName)

    def GetOutputBinning(self, distributionName: Any = None) -> Any:
        return self._truth(distributionName)

    def GetLBinning(self) -> Any:
        return self._conditions

    # - the scan of a correlation

    def ScanTau(self, nPoint: int, tauMin: float, tauMax: float, scanResult: Any = None,
                mode: int = 0, distribution: Any = None, projectionMode: Any = None,
                lCurvePlot: Any = None, logTauXPlot: Any = None,
                logTauYPlot: Any = None) -> int:  # fmt: skip
        """``ScanTau``: unfold where a correlation is least, and say which point it is."""
        found = scan_tau(self, lambda: self.GetScanVariable(mode, distribution, projectionMode),
                         int(nPoint), float(tauMin), float(tauMax), self._say)  # fmt: skip
        if scanResult is not None:
            name = f"scan({mode},{distribution or ''},{projectionMode or ''})%log(tau)"
            give([scanResult], [_spline(name, found.scan.logs, found.scan.column())])
        self._give_lcurve(found, lCurvePlot, logTauXPlot, logTauYPlot)
        return found.best

    def GetScanVariable(self, mode: int, distribution: Any = None,
                        projectionMode: Any = None) -> float:  # fmt: skip
        """``GetScanVariable``: the mean, or the largest, global correlation.

        The two modes named for the mean of the *squares* give the mean too, in ROOT as here.
        """
        if not self.kEScanTauRhoAvg <= mode <= self.kEScanTauRhoSquareAvgSys:
            self.Fatal("GetScanVariable", "mode %d not implemented", mode)
        node = self._truth(distribution)
        steering = projectionMode or None
        found = node.scheme.layout(0, steering)
        sent = node.mapped(None, found, steering)
        systematic = mode in (self.kEScanTauRhoAvgSys, self.kEScanTauRhoMaxSys,
                              self.kEScanTauRhoSquareAvgSys)  # fmt: skip
        covariance = self._work.errors.truth() if systematic else self._work.result.covariance
        rho = self._merged(covariance, sent)[1]
        rho = rho[rho >= 0.0]
        if mode in (self.kEScanTauRhoMax, self.kEScanTauRhoMaxSys):
            return float(rho.max(initial=0.0))
        return float(rho.mean()) if len(rho) else math.nan
