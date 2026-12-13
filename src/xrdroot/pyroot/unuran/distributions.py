"""``TUnuranContDist`` and its relations: what a ``TUnuran`` is to make numbers of."""

from __future__ import annotations

import copy
import math
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from ..core.refs import store, store_many

__all__ = [
    "TUnuranBaseDist", "TUnuranContDist", "TUnuranDiscrDist", "TUnuranEmpDist",
    "TUnuranMultiContDist",
]  # fmt: skip

#: The step of the numerical slopes, as ``ROOT::Math::RichardsonDerivator`` takes one.
STEP = 0.001


def called(function: Any) -> Callable[[float], float]:
    """A ``TF1`` or a ``ROOT::Math`` function of one variable, as a Python function."""
    if hasattr(function, "Eval"):
        return lambda x: float(function.Eval(x))
    return lambda x: float(function(x))


def called_at(function: Any) -> Callable[[Sequence[float]], float]:
    """A ``TF1`` or a ``ROOT::Math`` function of several variables, as a Python function."""
    if hasattr(function, "EvalPar"):
        return lambda x: float(function.EvalPar(np.asarray(x, dtype=np.float64)))
    return lambda x: float(function(np.asarray(x, dtype=np.float64)))


class TUnuranBaseDist:
    """``TUnuranBaseDist``: what all the distributions are, and what copies them."""

    def Clone(self) -> Any:
        """``Clone()``: another of the same distribution, over the same functions."""
        return copy.copy(self)


class TUnuranContDist(TUnuranBaseDist):
    """``TUnuranContDist``: a continuous distribution of one variable, by its density - or its
    logarithm -, its slope and its cumulative distribution. Its domain is everything until
    ``SetDomain``, whatever the range of a ``TF1`` it is made of."""

    def __init__(self, pdf: Any = None, deriv: Any = None, *rest: Any) -> None:
        cdf = None
        if rest and not isinstance(rest[0], (bool, int)):  # the (pdf, deriv, cdf, isLogPdf) one
            cdf, rest = rest[0], rest[1:]
        self._pdf = None if pdf is None else called(pdf)
        self._deriv = None if not deriv else called(deriv)
        self._cdf = None if cdf is None else called(cdf)
        self._log = bool(rest and rest[0])
        self._domain: tuple[float, float] | None = None
        self._mode: float | None = None
        self._area: float | None = None

    def SetCdf(self, cdf: Any) -> None:
        """``SetCdf(cdf)``: the cumulative distribution, which the inversion methods need."""
        self._cdf = called(cdf)

    def SetDomain(self, xmin: float, xmax: float) -> None:
        """``SetDomain(xmin, xmax)``: where the numbers are, or anywhere if they are the same."""
        self._domain = (float(xmin), float(xmax)) if xmin < xmax else None

    def SetMode(self, mode: float) -> None:
        self._mode = float(mode)

    def SetPdfArea(self, area: float) -> None:
        self._area = float(area)

    def GetDomain(self, xmin: Any, xmax: Any) -> bool:
        """``GetDomain(xmin, xmax)``: the domain by reference, and whether one is set."""
        if self._domain is not None:
            store(xmin, self._domain[0])
            store(xmax, self._domain[1])
        return self._domain is not None

    def HasCdf(self) -> bool:
        return self._cdf is not None

    def HasMode(self) -> bool:
        return self._mode is not None

    def HasPdfArea(self) -> bool:
        return self._area is not None

    def Mode(self) -> float:
        return self._mode or 0.0

    def PdfArea(self) -> float:
        return self._area or 0.0

    def IsLogPdf(self) -> bool:
        return self._log

    def Pdf(self, x: float) -> float:
        """``Pdf(x)``: the density, or its logarithm if that is what was given."""
        return 0.0 if self._pdf is None else self._pdf(float(x))

    def DPdf(self, x: float) -> float:
        """``DPdf(x)``: the slope of ``Pdf``, numerical where none was given."""
        if self._deriv is not None:
            return self._deriv(float(x))
        near = self.Pdf(x + STEP) - self.Pdf(x - STEP)
        half = self.Pdf(x + 0.5 * STEP) - self.Pdf(x - 0.5 * STEP)
        return (8.0 * half - near) / (6.0 * STEP)

    def Cdf(self, x: float) -> float:
        """``Cdf(x)``: the cumulative distribution, or nought where none was given."""
        return 0.0 if self._cdf is None else self._cdf(float(x))

    def _density(self, x: float) -> float:
        """The density itself - just outside of the domain too, where its slope at an end of
        it is measured; no number is made there."""
        return math.exp(self.Pdf(x)) if self._log else self.Pdf(x)

    def _slope(self) -> Callable[[float], float] | None:
        """The slope of the density itself, where one was given."""
        given = self._deriv
        if given is None or not self._log:
            return given
        return lambda x: given(x) * self._density(x)

    def _span(self) -> tuple[float, float]:
        return self._domain or (-math.inf, math.inf)

    def _center(self) -> float:
        """Where the density is looked for from: its mode, or nought, or as near as may be."""
        low, high = self._span()
        return min(max(self.Mode(), low), high)


class TUnuranMultiContDist(TUnuranBaseDist):
    """``TUnuranMultiContDist``: a continuous distribution of several variables, by its density
    or its logarithm."""

    def __init__(self, func: Any = None, dim: int = 0, isLogPdf: bool = False) -> None:
        logarithm = dim if isinstance(dim, bool) else isLogPdf  # (pdf, isLogPdf) is another
        self._function = func
        self._dim = 0 if isinstance(dim, bool) else int(dim)
        if not self._dim and func is not None:
            self._dim = _dimensions(func)
        self._log = bool(logarithm)
        self._low: list[float] | None = None
        self._high: list[float] | None = None
        self._mode: list[float] | None = None

    def NDim(self) -> int:
        return self._dim

    def SetDomain(self, xmin: Any, xmax: Any) -> None:
        """``SetDomain(xmin, xmax)``: the lowest and highest of every coordinate, by address."""
        if not _null(xmin) and not _null(xmax):
            self._low, self._high = self._point(xmin), self._point(xmax)

    def SetMode(self, x: Any) -> None:
        self._mode = self._point(x)

    def GetLowerDomain(self) -> Any:
        return self._low

    def GetUpperDomain(self) -> Any:
        return self._high

    def GetMode(self) -> Any:
        return self._mode

    def IsLogPdf(self) -> bool:
        return self._log

    def Pdf(self, x: Any) -> float:
        """``Pdf(x)``: the density at a point, or its logarithm if that is what was given."""
        return called_at(self._function)(self._point(x))

    def Derivative(self, x: Any, icoord: int) -> float:
        """``Derivative(x, i)``: the slope of ``Pdf`` along one coordinate, numerically."""
        pdf, at = called_at(self._function), self._point(x)

        def across(step: float) -> float:
            return pdf([each + step * (i == icoord) for i, each in enumerate(at)])

        near, half = across(STEP) - across(-STEP), across(0.5 * STEP) - across(-0.5 * STEP)
        return (8.0 * half - near) / (6.0 * STEP)

    def Gradient(self, x: Any, grad: Any) -> None:
        """``Gradient(x, grad)``: every coordinate's slope, into an array."""
        store_many(grad, [self.Derivative(x, i) for i in range(self._dim)])

    def _point(self, x: Any) -> list[float]:
        return [float(x[i]) for i in range(self._dim)]

    def _density(self) -> Callable[[Sequence[float]], float]:
        pdf = called_at(self._function)
        return (lambda x: math.exp(pdf(x))) if self._log else pdf

    def _span(self) -> list[tuple[float, float]]:
        if self._low is None or self._high is None:
            return [(-math.inf, math.inf)] * self._dim
        return list(zip(self._low, self._high, strict=True))

    def _center(self) -> list[float]:
        """Where the density is looked for from: its mode, or nought, or as near as may be."""
        return [min(max(at, low), high) for at, (low, high)
                in zip(self._mode or [0.0] * self._dim, self._span(), strict=True)]  # fmt: skip


def _null(pointer: Any) -> bool:
    return pointer is None or isinstance(pointer, int)


def _dimensions(function: Any) -> int:
    return int(function.NDim() if hasattr(function, "NDim") else function.GetNdim())


class TUnuranDiscrDist(TUnuranBaseDist):
    """``TUnuranDiscrDist``: a distribution of integers, by a function of them or by a vector
    of the probabilities from nought up."""

    def __init__(self, func: Any, end: Any = None) -> None:
        self._pmf: Callable[[float], float] | None = None
        self._vector: list[float] = []
        if end is None or isinstance(end, bool):
            self._pmf = called(func)
        else:
            self._vector = between(func, end)
        self._cdf: Callable[[float], float] | None = None
        self._domain: tuple[int, int] | None = None
        self._mode: int | None = None
        self._sum: float | None = None

    def SetCdf(self, cdf: Any) -> None:
        self._cdf = called(cdf)

    def SetDomain(self, xmin: int, xmax: int) -> None:
        """``SetDomain(xmin, xmax)``: the first and last integer there may be."""
        self._domain = (int(xmin), int(xmax)) if xmin < xmax else None

    def SetMode(self, mode: int) -> None:
        self._mode = int(mode)

    def SetProbSum(self, total: float) -> None:
        self._sum = float(total)

    def GetDomain(self, xmin: Any, xmax: Any) -> bool:
        """``GetDomain(xmin, xmax)``: the domain by reference, and whether one is set."""
        if self._domain is not None:
            store(xmin, self._domain[0])
            store(xmax, self._domain[1])
        return self._domain is not None

    def Mode(self) -> int:
        return self._mode or 0

    def ProbSum(self) -> float:
        return self._sum or 0.0

    def HasMode(self) -> bool:
        return self._mode is not None

    def HasProbSum(self) -> bool:
        return self._sum is not None

    def HasCdf(self) -> bool:
        return self._cdf is not None

    def ProbVec(self) -> list[float]:
        """``ProbVec()``: the vector of the probabilities, empty if a function gives them."""
        return self._vector

    def Pmf(self, x: int) -> float:
        """``Pmf(x)``: the probability of an integer, not normalised."""
        if self._pmf is not None:
            return self._pmf(float(x))
        return self._vector[x] if 0 <= x < len(self._vector) else 0.0

    def Cdf(self, x: int) -> float:
        """``Cdf(x)``: the cumulative probability, summed from nought where none was given."""
        if self._cdf is not None:
            return self._cdf(float(x))
        return math.fsum(self.Pmf(i) for i in range(int(x) + 1))

    def _span(self) -> tuple[int, float]:
        if self._vector:
            return 0, len(self._vector) - 1
        return self._domain or (0, math.inf)


def between(begin: Any, end: Any) -> list[float]:
    """What is from one pointer or iterator to another - or, from Python, the sequence given
    with how many of it to take."""
    if isinstance(end, int):
        count = end
    elif isinstance(end, np.ndarray):  # what is left of an array from where the pointer is
        count = len(begin) - len(end)
    else:
        count = end - begin
    if hasattr(begin, "__deref__"):  # an iterator of a container
        return [float((begin + i).__deref__()) for i in range(count)]
    return [float(begin[i]) for i in range(count)]


class TUnuranEmpDist(TUnuranBaseDist):
    """``TUnuranEmpDist``: what a sample is distributed as - its values, of one variable or
    more, or the histogram they were counted in."""

    def __init__(self, data: Any = None, *rest: Any) -> None:
        self._dim, self._bins = 1, (0.0, 0.0)
        self._binned, self._data = False, []
        if hasattr(data, "GetDimension"):
            self._counted(data, *rest)
        elif isinstance(data, int):  # (n, x), (n, x, y) and (n, x, y, z)
            self._dim = len(rest)
            self._data = [float(column[i]) for i in range(data) for column in rest]
        elif data is not None:
            self._data, self._dim = between(data, rest[0]), int((*rest, 1)[1])

    def _counted(self, histogram: Any, useBuffer: bool = True) -> None:
        """A histogram's values where it still has them, and the contents of its bins if not."""
        self._dim = int(histogram.GetDimension())
        held = histogram.GetBuffer() if useBuffer and self._dim == 1 else None
        if held:
            self._data = [float(x) for x, _ in held]
            return
        self._binned, axis = True, histogram.GetXaxis()
        self._bins = float(axis.GetXmin()), float(axis.GetXmax())
        if self._dim == 1:
            self._data = [float(histogram.GetBinContent(i + 1)) for i in range(axis.GetNbins())]

    def Data(self) -> list[float]:
        """``Data()``: the contents of the bins, or the values, row after row."""
        return self._data

    def IsBinned(self) -> bool:
        return self._binned

    def LowerBin(self) -> float:
        return self._bins[0]

    def UpperBin(self) -> float:
        return self._bins[1]

    def NDim(self) -> int:
        return self._dim

    def _rows(self) -> list[list[float]]:
        return [self._data[i : i + self._dim] for i in range(0, len(self._data), self._dim)]
