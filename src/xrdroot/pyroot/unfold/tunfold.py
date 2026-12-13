"""``TUnfold`` and ``TUnfoldSys``: regularised unfolding of one histogram, and its errors.

The engine (:class:`xrdroot.unfold.measurement.Measurement`) is given the histograms' bins as
arrays and gives arrays back. What is here is the way there and back: which axis of the response
is the truth, where a *bin map* sends each truth bin, which of ROOT's histograms a result is
written into, and the scans' graphs and splines.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from ...unfold import Background, Measurement, Response, invert, scan_lcurve, scan_sure
from ...unfold.inversion import EPSILON, Matrix
from ...unfold.response import CURVATURE, DERIVATIVE, NO_CONDITIONS, SIZE
from ...unfold.scan import Probe
from ..core.collections import TObjString, TSortedList
from ..core.graphs import TGraph
from ..core.objects import TObject
from ..core.splines import TSpline3
from ..vectors import TVectorD
from . import enums
from .cells import (
    add,
    assign,
    blank,
    cells,
    errors,
    give,
    lead,
    matrix,
    numbers,
    plane,
    put,
)  # fmt: skip

__all__ = ["TUnfold", "TUnfoldSys", "correlations"]

#: ``TUnfold_VERSION``: the version of the algorithm ROOT 6.40 has.
VERSION = "V17.9"


def correlations(variances: Matrix, inverse: Matrix) -> Matrix:
    """Each bin's global correlation with all the others, signed where rounding made it so."""
    usable = (variances > 0.0) & (inverse > 0.0)
    squared = 1.0 - 1.0 / np.where(usable, variances * inverse, 1.0)
    squared = np.where(usable, squared, 1.0)
    return np.asarray(np.copysign(np.sqrt(np.abs(squared)), squared))


class TUnfold(TObject):
    """``TUnfold``: the truth that fits the data through a response matrix, held to be smooth."""

    CLASS_TITLE = "Unfolding with support for L-curve analysis"

    EConstraint, ERegMode, EHistMap = enums.EConstraint, enums.ERegMode, enums.EHistMap
    kEConstraintNone, kEConstraintArea = EConstraint
    kRegModeNone, kRegModeSize, kRegModeDerivative, kRegModeCurvature, kRegModeMixed = ERegMode
    kHistMapOutputHoriz, kHistMapOutputVert = EHistMap

    #: Whether :meth:`__init__` of this class is at work.
    _building = False

    def __init__(self, hist_A: Any = None, histmap: int = 0, regmode: int = SIZE,
                 constraint: int = 1) -> None:  # fmt: skip
        """``TUnfold(hist_A, histmap, regmode, constraint)``: unfold with this response."""
        super().__init__()
        if hist_A is None:
            return
        self._building = True
        self._constraint = int(constraint)
        self.Info("SetConstraint", "fConstraint=%d", self._constraint)
        counts, squares = cells(hist_A), errors(hist_A)
        self._response = Response(
            self._oriented(hist_A, counts, histmap), self._oriented(hist_A, squares, histmap),
            self._say,
        )  # fmt: skip
        self._work = Measurement(self._response, self._constraint != 0, self._say)
        self._work.name_of = self.GetOutputBinName
        if regmode != NO_CONDITIONS:
            refused = self.RegularizeBins(0, 1, len(self._response.index), regmode)
            self._say_refused(refused)
        self._building = False

    def ClassName(self) -> str:
        """``ClassName``: the object's class - which in C++ is still ``TUnfold`` while this
        part of it is being constructed, so that is who its first messages are from."""
        return "TUnfold" if self._building else super().ClassName()

    def _say_refused(self, refused: int) -> None:
        if refused > 1:
            self.Info("TUnfold", "%d regularisation conditions have been skipped", refused)
        elif refused:
            self.Info("TUnfold", "One regularisation condition has been skipped")

    def _say(self, level: str, method: str, text: str) -> None:
        """What the engine has to say, as ROOT's object says it."""
        getattr(self, level)(method, "%s", text)

    @staticmethod
    def _oriented(hist: Any, values: Matrix, histmap: int) -> Matrix:
        """A histogram's bins with the truth along the columns, whichever axis it is on."""
        found = plane(hist, values)
        return found if int(histmap) == 0 else found.T

    @classmethod
    def GetTUnfoldVersion(cls) -> str:
        return VERSION

    def GetOutputBinName(self, iBinX: int) -> str:
        """``GetOutputBinName``: a truth bin, as the messages name it."""
        return f"#{iBinX}"

    # - what is given

    def SetBias(self, bias: Any) -> None:
        """``SetBias``: the truth the regularisation holds the result to."""
        self._work.set_bias(np.asarray(cells(bias), dtype=np.float64))

    def SetConstraint(self, constraint: int) -> None:
        self._constraint = int(constraint)
        self._work.set_constraint(self._constraint != 0)
        self.Info("SetConstraint", "fConstraint=%d", self._constraint)

    def SetEpsMatrix(self, eps: float) -> None:
        """``SetEpsMatrix``: the smallest pivot, of the largest, that is not taken for zero."""
        if 0.0 < eps < 1.0:
            self._work.epsilon = float(eps)

    def GetEpsMatrix(self) -> float:
        return self._work.epsilon if hasattr(self, "_work") else EPSILON

    def RegularizeSize(self, bin: int, scale: float = 1.0) -> int:
        return self._work.conditions.size(int(bin), float(scale))

    def RegularizeDerivative(self, left_bin: int, right_bin: int, scale: float = 1.0) -> int:
        return self._work.conditions.derivative(int(left_bin), int(right_bin), float(scale))

    def RegularizeCurvature(self, left_bin: int, center_bin: int, right_bin: int,
                            scale_left: float = 1.0, scale_right: float = 1.0) -> int:  # fmt: skip
        return self._work.conditions.curvature(int(left_bin), int(center_bin), int(right_bin),
                                               float(scale_left), float(scale_right))  # fmt: skip

    def RegularizeBins(self, start: int, step: int, nbin: int, regmode: int) -> int:
        """``RegularizeBins``: one kind of condition along a row: how many could not be put."""
        if regmode not in (SIZE, DERIVATIVE, CURVATURE):
            self.Error("RegularizeBins", "regmode = %d is not valid", regmode)
            return 0
        return self._work.conditions.row(int(start), int(step), int(nbin), int(regmode))

    def RegularizeBins2D(self, start_bin: int, step1: int, nbin1: int, step2: int, nbin2: int,
                         regmode: int) -> int:  # fmt: skip
        """``RegularizeBins2D``: the conditions along both directions of a grid of bins."""
        along = sum(self.RegularizeBins(start_bin + step1 * at, step2, nbin2, regmode)
                    for at in range(nbin1))  # fmt: skip
        return along + sum(self.RegularizeBins(start_bin + step2 * at, step1, nbin1, regmode)
                           for at in range(nbin2))  # fmt: skip

    def SetInput(self, hist_y: Any, scaleBias: float = 0.0, oneOverZeroError: float = 0.0,
                 hist_vyy: Any = None, hist_vyy_inv: Any = None) -> int:  # fmt: skip
        """``SetInput``: the data, with their errors or a covariance: how many have no error,
        and ten thousand for each truth bin they do not constrain."""
        inner = slice(1, self._response.measured + 1)
        values = np.asarray(cells(hist_y), dtype=np.float64)[inner].copy()
        if hist_vyy is None:
            return self._work.set_data(values, errors(hist_y)[inner], float(scaleBias),
                                       float(oneOverZeroError))  # fmt: skip
        weight = None if hist_vyy_inv is None else matrix(hist_vyy_inv)
        return self._work.set_correlated_data(values, matrix(hist_vyy), float(scaleBias), weight)

    # - unfolding, and the scans

    def DoUnfold(self, tau: float, hist_y: Any = None, scaleBias: float = 0.0) -> float:
        """``DoUnfold(tau)``, or ``DoUnfold(tau, data, scaleBias)``: the largest correlation."""
        if hist_y is not None:
            self.SetInput(hist_y, scaleBias)
        self._work.unfold(float(tau))
        return self.GetRhoMax()

    def unfold(self, tau: float) -> None:
        """Unfold, for a scan."""
        self._work.unfold(tau)

    def lcurve(self) -> tuple[float, float]:
        """Where the last unfolding is on the L curve, for a scan."""
        return self.GetLcurveX(), self.GetLcurveY()

    def chi2(self) -> float:
        """The data's chi-squared, for a scan."""
        return self.GetChi2A()

    def freedom(self) -> int:
        """The degrees of freedom, for a scan."""
        return self.GetNdf()

    def parameters(self) -> float:
        """The effective number of parameters, for a scan."""
        return self.GetDF()

    def ScanLcurve(self, nPoint: int, tauMin: float, tauMax: float, lCurve: Any = None,
                   logTauX: Any = None, logTauY: Any = None,
                   logTauCurvature: Any = None) -> int:  # fmt: skip
        """``ScanLcurve``: unfold at the corner of the L curve, and say which point it is."""
        found = scan_lcurve(self, int(nPoint), float(tauMin), float(tauMax), self._say)
        self._give_lcurve(found, lCurve, logTauX, logTauY)
        bend = found.curvature
        if bend is not None and logTauCurvature is not None:
            knots = [bend.coefficients(at)[:2] for at in range(len(found.scan) - 2)]
            give([logTauCurvature],
                 [_spline("L curve curvature", *zip(*knots, strict=True))])  # fmt: skip
        return found.best

    @staticmethod
    def _give_lcurve(found: Probe, lcurve: Any, across: Any, along: Any) -> None:
        """The graph and the two splines of a scanned L curve, where they are wanted."""
        xs, ys = found.scan.curve()
        logs = found.scan.logs
        if lcurve is not None:
            graph = _graph(xs, ys)
            graph.SetTitle("L curve")
            give([lcurve], [graph])
        if across is not None:
            give([across], [_spline("log(chi**2)%log(tau)", logs, xs)])
        if along is not None:
            give([along], [_spline("log(reg.cond)%log(tau)", logs, ys)])

    def ScanSURE(self, nPoint: int, tauMin: float, tauMax: float, logTauSURE: Any = None,
                 df_chi2A: Any = None, lCurve: Any = None) -> int:  # fmt: skip
        """``ScanSURE``: look for the least unbiased risk, and say which point it is."""
        self._work.unfold(0.0)
        largest = float(self.GetSqrtEvEmatrix()[self.GetNpar() - 1])
        found = scan_sure(self, int(nPoint), float(tauMin), float(tauMax), 1.0 / largest, self._say)
        if found.risks:
            risks, freedoms, chi2s, xs, ys = (list(each) for each in zip(*found.risks, strict=True))
            give([logTauSURE, df_chi2A, lCurve], [
                _graph(found.log_taus, risks), _graph(freedoms, chi2s), _graph(xs, ys)
            ])  # fmt: skip
        return found.best

    # - numbers

    def GetSqrtEvEmatrix(self) -> Any:
        """``GetSqrtEvEmatrix``: the roots of the covariance's eigenvalues, largest first."""
        values = np.linalg.eigvalsh(self._work.result.spread)[::-1]
        return TVectorD(len(values), [math.copysign(math.sqrt(abs(v)), v) for v in values])

    def GetTau(self) -> float:
        return math.sqrt(self._work.result.tau_squared)

    def GetDF(self) -> float:
        return self._work.result.freedom

    def GetSURE(self) -> float:
        """``GetSURE``: Stein's unbiased estimate of the risk."""
        return self.GetChi2A() + 2.0 * self.GetDF()

    def GetRhoMax(self) -> float:
        return self._work.result.correlations[0]

    def GetRhoAvg(self) -> float:
        return self._work.result.correlations[1]

    def GetChi2A(self) -> float:
        return self._work.result.chi2

    def GetChi2L(self) -> float:
        return self._work.result.penalty * self._work.result.tau_squared

    def GetLcurveX(self) -> float:
        """``GetLcurveX``: the logarithm of the data's chi-squared."""
        return _log10(self.GetChi2A())

    def GetLcurveY(self) -> float:
        """``GetLcurveY``: the logarithm of the conditions' squared length."""
        return _log10(self._work.result.penalty)

    def GetNdf(self) -> int:
        return self._work.freedom

    def GetNpar(self) -> int:
        return self._response.truths

    def GetNr(self) -> int:
        return len(self._work.conditions.matrix)

    # - histograms

    def _sent(self, binMap: Any) -> Matrix:
        """The histogram bin of each truth bin that was unfolded."""
        found: Matrix = numbers(binMap, len(self._response.index))[self._response.bins]
        return found

    def _measured(self, binMap: Any) -> Matrix:
        """The histogram bin of each measured bin."""
        return numbers(binMap, self._response.measured + 1)[1:]

    def GetOutput(self, output: Any, binMap: Any = None) -> None:
        """``GetOutput``: the truth, with the data's errors, summed where bins are."""
        result = self._work.result
        self._fill_vector(output, self._sent(binMap), result.truth, result.covariance)

    @staticmethod
    def _fill_vector(hist: Any, sent: Matrix, values: Matrix, covariance: Matrix) -> None:
        """Values added into bins, and their covariance into the squares of the errors."""
        blank(hist)
        shared = np.where(sent[:, None] == sent, covariance, 0.0).sum(axis=1)
        add(hist, sent, values, shared)

    def GetNormalisationVector(self, s: Any, binMap: Any = None) -> None:
        """``GetNormalisationVector``: what was generated in each truth bin."""
        blank(s)
        add(s, self._sent(binMap), self._response.totals)

    def GetBias(self, bias: Any, binMap: Any = None) -> None:
        """``GetBias``: what the regularisation holds the truth to, scaled."""
        blank(bias)
        add(bias, self._sent(binMap), self._work.bias_scale * self._work.bias)

    def GetFoldedOutput(self, folded: Any, binMap: Any = None) -> None:
        """``GetFoldedOutput``: the truth as it would be measured."""
        result, response = self._work.result, self._response.matrix
        own = ((response @ result.covariance) * response).sum(axis=1)
        self._fill_measured(folded, binMap, result.folded, own)

    def GetInput(self, inputData: Any, binMap: Any = None) -> None:
        """``GetInput``: the data as they are unfolded, the backgrounds subtracted."""
        self._fill_measured(inputData, binMap, self._work.values,
                            np.diagonal(self._work.covariance))  # fmt: skip

    def _fill_measured(self, hist: Any, binMap: Any, values: Matrix, squares: Matrix) -> None:
        """Measured bins into a histogram. Where several share a bin ROOT keeps the last's
        error, not their sum's."""
        sent = self._measured(binMap)
        blank(hist)
        add(hist, sent, values)
        for at in np.flatnonzero(sent >= 0):
            hist.SetBinError(int(sent[at]), math.sqrt(squares[at]))

    def GetProbabilityMatrix(self, A: Any, histmap: int) -> None:
        """``GetProbabilityMatrix``: the response, each truth bin's row divided by its sum."""
        rows, columns = self._response.bins, np.arange(1, self._response.measured + 1)
        if int(histmap) == 0:
            put(A, rows, columns, self._response.matrix.T)
        else:
            put(A, columns, rows, self._response.matrix)

    def GetDXDY(self, dxdy: Any) -> None:
        """``GetDXDY``: how each truth bin moves with each measured one."""
        columns = np.arange(1, self._response.measured + 1)
        put(dxdy, self._response.bins, columns, self._work.result.by_data)

    def GetInputInverseEmatrix(self, ematrix: Any) -> None:
        """``GetInputInverseEmatrix``: the inverse of the data's covariance."""
        weight = self._work.weight()
        if ematrix is None:
            return
        cells(ematrix)[:] = 0.0
        inner = np.arange(1, len(weight) + 1)
        put(ematrix, inner, inner, weight)

    def GetL(self, l: Any) -> None:
        """``GetL``: the regularisation's conditions, one to a bin along y."""
        rows = self._work.conditions.matrix
        put(l, self._response.bins, np.arange(1, len(rows) + 1), rows.T)

    def GetLsquared(self, lsquared: Any) -> None:
        """``GetLsquared``: the conditions' matrix squared."""
        rows = self._work.conditions.matrix
        put(lsquared, self._response.bins, self._response.bins, rows.T @ rows)

    def _fill_covariance(self, hist: Any, values: Matrix | None, binMap: Any,
                         clear: bool = True) -> None:  # fmt: skip
        """A covariance of the truth added into a histogram, emptied first if asked."""
        if clear:
            blank(hist)
        if values is None:
            return
        sent, size = self._sent(binMap), hist.GetNbinsX() + 2
        rows, columns = np.nonzero(values)
        inside = (sent >= 0) & (sent < size)
        kept = inside[rows] & inside[columns]
        rows, columns = rows[kept], columns[kept]
        add(hist, sent[rows] + size * sent[columns], values[rows, columns])

    def GetEmatrix(self, ematrix: Any, binMap: Any = None) -> None:
        """``GetEmatrix``: the truth's covariance from the data's."""
        self._fill_covariance(ematrix, self._work.result.covariance, binMap)

    def GetRhoIJ(self, rhoij: Any, binMap: Any = None) -> None:
        """``GetRhoIJ``: the truth's correlations from the data's covariance."""
        self.GetEmatrix(rhoij, binMap)
        values = plane(rhoij, cells(rhoij))
        width = np.sqrt(np.maximum(np.diagonal(values), 0.0))
        usable = np.outer(width > 0.0, width > 0.0)
        scale = np.where(usable, np.outer(width, width), 1.0)
        assign(rhoij, np.arange(values.size), np.where(usable, values / scale, 0.0).ravel())

    def GetRhoI(self, rhoi: Any, binMap: Any = None, invEmat: Any = None) -> float:
        """``GetRhoI``: each truth bin's global correlation, and the largest."""
        result = self._work.result
        if binMap is not None:
            return self._fill_rho(rhoi, result.covariance, binMap, invEmat)
        rho = correlations(np.diagonal(result.covariance), np.diagonal(result.inverse_covariance))
        blank(rhoi, -1.0)
        assign(rhoi, self._response.bins, rho)
        return max(float(rho.max()), 0.0)

    def _merged(self, covariance: Matrix, binMap: Any) -> tuple[Matrix, Matrix, Matrix]:
        """The global correlations of the truth once bins are merged: for each bin of the
        histogram, its number and its correlation, and the inverse of the merged covariance."""
        everything = numbers(binMap, len(self._response.index))
        bins = np.array(list(dict.fromkeys(everything[everything >= 0].tolist())), dtype=np.int64)
        into = (bins[:, None] == self._sent(binMap)).astype(np.float64)
        merged = into @ covariance @ into.T
        found = invert(merged, self._work.epsilon, self._say)
        if found.rank != len(merged):
            self.Warning("GetRhoIFormMatrix", "Covariance matrix has rank %d expect %d",
                         found.rank, len(merged))  # fmt: skip
        return bins, correlations(np.diagonal(merged), np.diagonal(found.matrix)), found.matrix

    def _fill_rho(self, rhoi: Any, covariance: Matrix, binMap: Any, invEmat: Any) -> float:
        """The global correlations of merged bins, and the inverse covariance if wanted."""
        bins, rho, inverse = self._merged(covariance, binMap)
        blank(rhoi, -1.0)
        assign(rhoi, bins, rho)
        if invEmat is not None:
            put(invEmat, bins, bins, inverse)
        return max(float(rho.max()), 0.0)


def _log10(value: float) -> float:
    """The logarithm as C has it: of nothing, minus infinity."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return float(np.log10(value))


def _graph(xs: Sequence[float], ys: Sequence[float]) -> Any:
    return TGraph(len(xs), np.array(xs), np.array(ys))


def _spline(title: str, xs: Sequence[float], ys: Sequence[float]) -> Any:
    return TSpline3(title, np.array(xs), np.array(ys), len(xs))


class TUnfoldSys(TUnfold):
    """``TUnfoldSys``: :class:`TUnfold`, with backgrounds and systematic errors carried through."""

    CLASS_TITLE = "Unfolding with support for systematic error propagation"

    ESysErrMode = enums.ESysErrMode
    kSysErrModeMatrix, kSysErrModeShift, kSysErrModeRelative = ESysErrMode

    # - the sources of error

    def AddSysError(self, sysError: Any, name: Any, histmap: int, mode: int) -> None:
        """``AddSysError``: another response matrix, or how it differs, as a source of error."""
        if str(name) in self._work.systematics:
            self.Error("AddSysError", "Source %s given twice, ignoring 2nd call.\n", str(name))
            return
        change = self._response.changed(
            self._oriented(sysError, cells(sysError), histmap),
            shift=int(mode) == self.kSysErrModeShift,
            relative=int(mode) == self.kSysErrModeRelative,
        )
        if not change.any():
            self.Error("AddSysError", "source %s has no influence and has not been added.\n",
                       str(name))  # fmt: skip
            return
        self._work.add_systematic(str(name), change)

    def SubtractBackground(self, hist_bgr: Any, name: Any, scale: float = 1.0,
                           scale_error: float = 0.0) -> None:  # fmt: skip
        """``SubtractBackground``: a background to take from the data, its scale uncertain."""
        if str(name) in self._work.backgrounds:
            self.Error("SubtractBackground", "Source %s given twice, ignoring 2nd call.\n",
                       str(name))  # fmt: skip
            return
        inner = slice(1, self._response.measured + 1)
        values = np.asarray(cells(hist_bgr), dtype=np.float64)[inner]
        self._work.add_background(str(name), Background(
            float(scale) * values, float(scale) ** 2 * errors(hist_bgr)[inner],
            float(scale_error) * values,
        ))  # fmt: skip

    def SetTauError(self, delta_tau: float) -> None:
        self._work.set_tau_error(float(delta_tau))

    def GetBgrSources(self) -> Any:
        return _sorted(self._work.backgrounds)

    def GetSysSources(self) -> Any:
        return _sorted(self._work.systematics)

    # - what they come to

    def GetBackground(self, bgr: Any, bgrSource: Any = None, binMap: Any = None,
                      includeError: int = 3, clearHist: bool = True) -> None:  # fmt: skip
        """``GetBackground``: one source, or all, with its independent (1) and scale (2) errors."""
        if clearHist:
            blank(bgr)
        sent = self._measured(binMap)
        for name, source in self._work.backgrounds.items():
            if bgrSource and name != str(bgrSource):
                continue
            squares = np.zeros(len(sent))
            if includeError & 1:
                squares = squares + source.variance
            if includeError & 2:
                squares = squares + source.scale_error**2
            add(bgr, sent, source.amount, squares if includeError & 3 else None)

    def _scale_shift(self, source: Any) -> Matrix | None:
        """How far the truth moves for a background's scale error."""
        found = self._work.backgrounds.get(str(source))
        return None if found is None else self._work.result.by_data @ found.scale_error

    def _fill_shift(self, hist: Any, shift: Matrix | None, binMap: Any) -> bool:
        """A shift of the truth into a histogram, summed where bins are: whether there is one.

        ROOT's ``VectorMapToHist`` asks for the bins along x alone, so of a histogram of more
        axes it fills no more than the first row - the underflow of the others - and the rest
        stays as it was.
        """
        row = int(hist.GetNbinsX()) + 2
        sums = np.zeros(row)
        if shift is not None:
            sent = self._sent(binMap)
            kept = (sent >= 0) & (sent < row)
            np.add.at(sums, sent[kept], shift[kept])
        lead(hist, sums)
        return shift is not None

    def _fill_shifted(self, hist: Any, shift: Matrix | None, binMap: Any, clear: bool) -> None:
        """The covariance of a source that moves every truth bin together."""
        self._fill_covariance(hist, None if shift is None else np.outer(shift, shift), binMap,
                              clear)  # fmt: skip

    def GetEmatrixSysBackgroundUncorr(self, ematrix: Any, source: Any, binMap: Any = None,
                                      clearEmat: bool = True) -> None:  # fmt: skip
        """``GetEmatrixSysBackgroundUncorr``: from a background's independent errors."""
        found, by_data = self._work.backgrounds.get(str(source)), self._work.result.by_data
        values = None if found is None else (by_data * found.variance) @ by_data.T
        self._fill_covariance(ematrix, values, binMap, clearEmat)

    def GetEmatrixSysBackgroundScale(self, ematrix: Any, source: Any, binMap: Any = None,
                                     clearEmat: bool = True) -> None:  # fmt: skip
        """``GetEmatrixSysBackgroundScale``: from a background's uncertain scale."""
        self._fill_shifted(ematrix, self._scale_shift(source), binMap, clearEmat)

    def GetDeltaSysBackgroundScale(self, delta: Any, source: Any, binMap: Any = None) -> bool:
        """``GetDeltaSysBackgroundScale``: how far a background's scale error moves the truth."""
        return self._fill_shift(delta, self._scale_shift(source), binMap)

    def GetEmatrixSysUncorr(self, ematrix: Any, binMap: Any = None,
                            clearEmat: bool = True) -> None:  # fmt: skip
        """``GetEmatrixSysUncorr``: from the response matrix's statistical errors."""
        self._fill_covariance(ematrix, self._work.errors.statistical, binMap, clearEmat)

    def GetEmatrixSysSource(self, ematrix: Any, source: Any, binMap: Any = None,
                            clearEmat: bool = True) -> None:  # fmt: skip
        """``GetEmatrixSysSource``: from one systematic source."""
        self._fill_shifted(ematrix, self._work.errors.shifts.get(str(source)), binMap, clearEmat)

    def GetDeltaSysSource(self, hist_delta: Any, source: Any, binMap: Any = None) -> bool:
        """``GetDeltaSysSource``: how far one systematic source moves the truth."""
        return self._fill_shift(hist_delta, self._work.errors.shifts.get(str(source)), binMap)

    def GetEmatrixSysTau(self, ematrix: Any, binMap: Any = None, clearEmat: bool = True) -> None:
        """``GetEmatrixSysTau``: from the error of the regularisation's strength."""
        self._fill_shifted(ematrix, self._work.errors.strength, binMap, clearEmat)

    def GetDeltaSysTau(self, delta: Any, binMap: Any = None) -> bool:
        """``GetDeltaSysTau``: how far the error of the strength moves the truth."""
        return self._fill_shift(delta, self._work.errors.strength, binMap)

    def GetEmatrixInput(self, ematrix: Any, binMap: Any = None, clearEmat: bool = True) -> None:
        """``GetEmatrixInput``: from the data's own errors, without any background's."""
        given, by_data = self._work.given, self._work.result.by_data
        assert given is not None  # there is a result, so there were data
        self._fill_covariance(ematrix, by_data @ given.covariance @ by_data.T, binMap, clearEmat)

    def GetEmatrixTotal(self, ematrix: Any, binMap: Any = None) -> None:
        """``GetEmatrixTotal``: from every source there is."""
        self.GetEmatrix(ematrix, binMap)
        self.GetEmatrixSysUncorr(ematrix, binMap, False)
        for name in self._work.systematics:
            self.GetEmatrixSysSource(ematrix, name, binMap, False)
        self.GetEmatrixSysTau(ematrix, binMap, False)

    def GetRhoItotal(self, rhoi: Any, binMap: Any = None, invEmat: Any = None) -> None:
        """``GetRhoItotal``: the global correlations, every source of error included."""
        self._fill_rho(rhoi, self._work.errors.truth(), binMap, invEmat)

    def GetChi2Sys(self) -> float:
        return self._work.errors.chi2()


def _sorted(names: Any) -> Any:
    """The names of the sources, in ROOT's sorted list of strings."""
    found = TSortedList()
    for name in names:
        found.Add(TObjString(name))
    return found
