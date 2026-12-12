"""``TSVDUnfold``: unfolding by singular values, with ROOT's histograms."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import numpy as np

from ...unfold import SvdProblem, SvdResult
from ...unfold.inversion import Matrix
from ...unfold.svd import data_toys, response_toys, spread
from ..core.hists import TH1D
from ..core.objects import TObject
from .cells import assign, cells, count, errors, matrix, put

__all__ = ["TSVDUnfold"]


def _vector(hist: Any) -> Matrix:
    """The inner bins of a histogram."""
    return np.asarray(cells(hist), dtype=np.float64)[1:-1].copy()


def _shape(hist: Any) -> list[int]:
    """How many bins a histogram has along each of its axes."""
    return [hist.GetNbinsX(), hist.GetNbinsY()][: hist.GetDimension()]


def _fill(hist: Any, values: Matrix) -> Any:
    """Every inner bin of a histogram, of one axis or two, set to a vector or a matrix."""
    into = cells(hist).reshape((*(size + 2 for size in values.shape[::-1]),))
    into[(slice(1, -1),) * values.ndim] = values.T
    count(hist, values.size)
    return hist


class TSVDUnfold(TObject):
    """``TSVDUnfold``: the truth as a weight on the simulated one, in singular vectors."""

    CLASS_TITLE = "Data unfolding using Singular Value Decomposition (hep-ph/9509307)"

    def __init__(self, bdat: Any, *rest: Any) -> None:
        """``TSVDUnfold(data, [covariance,] simulated data, simulated truth, response)``."""
        super().__init__()
        named = ["bdat", "bini", "xini", "Adet"] if len(rest) == 3 else (
            ["bdat", "Bcov", "bini", "xini", "Adet"])  # fmt: skip
        given = dict(zip(named, (bdat, *rest), strict=True))
        self._check(given)
        self._data, self._truth, self._response = bdat, given["xini"], given["Adet"]
        self._covariance = given["Bcov"] if "Bcov" in given else self._independent()
        self._normalise, self._rank = False, -1
        self._shown: dict[str, Any] = {}

    def _check(self, given: dict[str, Any]) -> None:
        """Every histogram has as many bins as the data, or ROOT stops."""
        shapes = {name: _shape(hist) for name, hist in given.items()}
        size = shapes["bdat"][0]
        if all(each == size for shape in shapes.values() for each in shape):
            return
        found = "".join(f"  Found: dim({name})={','.join(map(str, shape))}\n"
                        for name, shape in shapes.items())  # fmt: skip
        self.Fatal("Init", "%s", f"All histograms must have equal dimension.\n{found}"
                                 "Please start again!")  # fmt: skip

    def _independent(self) -> Any:
        """The data's covariance where only their errors were given."""
        hist = self._response.Clone("bcov")
        return _fill(hist, np.diag(errors(self._data)[1:-1]))

    def SetNormalize(self, normalize: bool) -> None:
        self._normalise = bool(normalize)

    def GetKReg(self) -> int:
        return self._rank

    def _problem(self) -> SvdProblem:
        return SvdProblem(
            matrix(self._covariance), _vector(self._truth), self._rank, self._normalise
        )

    def Unfold(self, kreg: int) -> Any:
        """``Unfold(k)``: the truth, with the ``k``-th singular value as the regularisation."""
        self._rank = int(kreg)
        problem = self._problem()
        found = problem.solve(_vector(self._data), matrix(self._response))
        self._show(found)
        self.Info("Unfold", "Unfolding param: %i", self._rank)
        self.Info("Unfold", "Curvature of weight distribution: %f", problem.bend(found.weight))
        hist = self._data.Clone("unfoldingresult")
        inner = np.arange(1, len(found.truth) + 1)
        for at in inner:
            hist.SetBinError(int(at), 0.0)
        count(hist, len(inner))
        assign(hist, inner, found.truth)
        return hist

    def _show(self, found: SvdResult) -> None:
        """The histograms of how the last unfolding went."""
        size = len(found.truth)
        levels = TH1D("dd", "d vector after orthogonal transformation", size, 0, size)
        values = TH1D("sv", "Singular values of AC^-1", size, 0, size)
        regular, inverse = self._response.Clone("Xtau"), self._response.Clone("Xinv")
        regular.SetTitle("Regularized covariance matrix")
        inverse.SetTitle("Inverse covariance matrix")
        for hist in (levels, values, regular, inverse):
            hist.Sumw2()
        self._shown = {
            "d": _fill(levels, found.levels), "sv": _fill(values, found.values),
            "Xtau": _fill(regular, found.covariance), "Xinv": _fill(inverse, found.inverse),
        }  # fmt: skip

    def GetD(self) -> Any:
        """``GetD``: the size of each rotated datum, whose errors are one."""
        hist = self._shown["d"]
        negative = np.flatnonzero(cells(hist)[:-1] < 0.0)
        assign(hist, negative, np.abs(cells(hist)[negative]))
        return hist

    def GetSV(self) -> Any:
        return self._shown["sv"]

    def GetXtau(self) -> Any:
        return self._shown["Xtau"]

    def GetXinv(self) -> Any:
        return self._shown["Xinv"]

    def GetBCov(self) -> Any:
        return self._covariance

    def _toys(self, unfolded: Callable[[], Iterator[Matrix]], ntoys: int) -> Any:
        """The covariance of what the toys unfold to, in a histogram of the response's bins."""
        hist = self._response.Clone("unfcovmat")
        hist.SetTitle("Toy covariance matrix")
        found = spread(unfolded, ntoys)
        inner = np.arange(1, len(found) + 1)
        count(hist, found.size * ntoys)
        _fill(hist, np.zeros_like(found))
        put(hist, inner, inner, found)
        count(hist, -int(np.count_nonzero(found)))  # each toy set every bin, counted above
        return hist

    def GetUnfoldCovMatrix(self, cov: Any, ntoys: int, seed: int = 1) -> Any:
        """``GetUnfoldCovMatrix``: a covariance of the data carried to the truth, by toys."""
        problem, response = self._problem(), matrix(self._response)
        data, covariance = _vector(self._data), matrix(cov)
        return self._toys(
            lambda: (problem.solve(toy, response).truth
                     for toy in data_toys(data, covariance, int(ntoys), int(seed))),
            int(ntoys),
        )  # fmt: skip

    def GetAdetCovMatrix(self, ntoys: int, seed: int = 1) -> Any:
        """``GetAdetCovMatrix``: the response's statistical errors carried to the truth, by toys."""
        problem, response, data = self._problem(), matrix(self._response), _vector(self._data)
        return self._toys(
            lambda: (problem.solve(data, toy).truth
                     for toy in response_toys(response, int(ntoys), int(seed))),
            int(ntoys),
        )  # fmt: skip

    def ComputeChiSquared(self, truspec: Any, unfspec: Any) -> float:
        """``ComputeChiSquared``: how far a spectrum is from the unfolded one."""
        left = _vector(truspec) - _vector(unfspec)
        return float(left @ matrix(self.GetXinv()) @ left)
