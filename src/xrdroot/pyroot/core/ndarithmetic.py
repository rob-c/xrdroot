"""What ``THnBase`` does with another histogram: added to, multiplied or divided by it.

Each goes bin by bin over the bins one of the two has, finding the other's at the same
coordinates, in ``THnBase.cxx``'s own order of arithmetic - so that contents, errors and
entries are ROOT's to the last bit. A sparse histogram counts an entry for each bin set,
and every one of these puts the count back as ROOT does.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

import numpy as np

from ...cppstd.contraction import fmuladd
from .messages import Error, Warning

if TYPE_CHECKING:
    from .ndhists import THnBase

__all__ = ["add", "add_histogram", "divide", "divided", "merge", "multiply", "multiply_function"]


def _bins(histogram: THnBase) -> Iterator[tuple[int, list[int]]]:
    """Each bin there is, by its number, and its coordinates."""
    coordinates, _, _ = histogram._xrd.filled()
    return enumerate(coordinates.tolist())


def _centre(histogram: THnBase, where: list[int]) -> list[float]:
    return [histogram.GetAxis(d).GetBinCenter(at) for d, at in enumerate(where)]


def add(target: THnBase, other: THnBase, c: float, rebinned: bool = False) -> None:
    """``AddInternal``: each of ``other``'s bins added at the same coordinates - or, where
    the binning is another, in the bin its centre falls in - a sparse target skipping the
    empty ones, and then the sums."""
    if not target.GetCalculateErrors() and other.GetCalculateErrors():
        target.Sumw2()
    errors = target.GetCalculateErrors()
    sparse = hasattr(target._xrd, "chunks")
    engine, theirs = target._xrd, other._xrd
    for bin, where in _bins(other):
        value = theirs.content(bin)
        err2 = theirs.error2(bin) * c * c if errors else 0.0
        if sparse and value == 0 and err2 == 0:
            continue
        at = engine.locate(_centre(other, where)) if rebinned else where
        mine = engine.bin(at, allocate=True)
        if errors:
            engine.add_error2(mine, err2)
        engine.add_content(mine, c * value)
    _add_sums(engine, theirs, c, errors)


def _add_sums(engine: Any, theirs: Any, c: float, errors: bool) -> None:
    engine.tsumw = fmuladd(c, theirs.tsumw, engine.tsumw)
    if errors:
        engine.tsumw2 = fmuladd(c * c, theirs.tsumw2, engine.tsumw2)
        for d in range(engine.dimensions):
            engine.tsumwx[d] = fmuladd(c, theirs.tsumwx[d], engine.tsumwx[d])
            engine.tsumwx2[d] = fmuladd(c, theirs.tsumwx2[d], engine.tsumwx2[d])
    engine.entries = fmuladd(c, theirs.entries, engine.entries)


def add_histogram(target: THnBase, hist: Any, c: float) -> None:
    """``Add(const TH1*, c)``: each bin of a ``TH1`` that holds anything *set* here, times
    ``c`` - not added to what was there, whatever the name says."""
    if not hist:
        Error("THnBase::Add", "Input parameter `hist` is null, no histogram was provided")
        return
    for bin in range(hist.GetNcells()):
        value, error = hist.GetBinContent(bin), hist.GetBinError(bin)
        if value or error:
            where = list(hist.GetBinXYZ(bin, None, None, None))
            target.SetBinContent(where[: target.GetNdimensions()], value * c)
            target.SetBinError(where[: target.GetNdimensions()], error * c)


def merge(target: THnBase, others: Any) -> int:
    """``Merge(list)``: every histogram of the list added, and what is none passed over."""
    from .ndhists import THnBase

    for other in others or ():
        if isinstance(other, THnBase):
            target.Add(other)
        else:
            Error(f"{target.ClassName()}::Merge", "Object named %s is not THnBase! Skipping it.",
                  other.GetName())  # fmt: skip
    return int(target.GetEntries()) if others is not None else 0


def multiply(target: THnBase, other: THnBase) -> None:
    """``Multiply(h)``: each bin by ``h``'s at the same coordinates, nothing where it has none."""
    engine, theirs = target._xrd, other._xrd
    errors = target.GetCalculateErrors() or other.GetCalculateErrors()
    if errors:
        target.Sumw2()
    entries = engine.entries
    for bin, where in _bins(target):
        v1, found = engine.content(bin), theirs.bin(where)
        v2 = theirs.content(found) if found >= 0 else 0.0
        engine.set_content(bin, v1 * v2)
        if errors:
            err1 = math.sqrt(engine.error2(bin)) * v2
            err2 = math.sqrt(theirs.error2(found)) * v1 if found >= 0 else 0.0
            error = math.sqrt(fmuladd(err2, err2, err1 * err1))
            engine.set_error2(bin, error * error)
    engine.entries = entries


def multiply_function(target: THnBase, function: Any, c: float) -> None:
    """``Multiply(f, c)``: each bin by ``c`` times the function at its centre - those out of
    its range as they were. The entries a sparse histogram counts of it stay counted.

    ROOT calls ``Sumw2`` first, though errors are being kept already - which a ``THn``, unlike
    a ``THnSparse``, answers by making each squared error its bin's content."""
    engine, errors = target._xrd, target.GetCalculateErrors()
    if errors:
        target.Sumw2()
    for bin, where in _bins(target):
        x = _centre(target, where)
        if not function.IsInside(x):
            continue
        function.RejectPoint(False)
        factor = c * function.EvalPar(x, None)
        engine.set_content(bin, factor * engine.content(bin))
        if errors:
            error = factor * math.sqrt(engine.error2(bin))
            engine.set_error2(bin, error * error)


class _Divisor:
    """The bins of the histogram divided by; an empty one warned of, the first time."""

    def __init__(self, histogram: THnBase, where: str, name: str) -> None:
        self.engine, self.where, self.name = histogram._xrd, where, name
        self.warned = False

    def over(self, v1: float, at: list[int]) -> tuple[float, float, float]:
        """The two contents to divide, and this one's error: ``0`` and ``1`` where this has
        nothing, the quotient ROOT gives a division by zero."""
        found = self.engine.bin(at)
        v2 = self.engine.content(found) if found >= 0 else 0.0
        error = math.sqrt(self.engine.error2(found)) if found >= 0 else 0.0
        if v2:
            return v1, v2, error
        if not self.warned:
            Warning(self.where, f"Histogram {self.name} has empty bins - division by zero! "
                                "Setting bin to 0.")  # fmt: skip
            self.warned = True
        return 0.0, 1.0, error


def divide(target: THnBase, other: THnBase) -> None:
    """``Divide(h)``: each bin over ``h``'s at the same coordinates, the entries kept."""
    engine = target._xrd
    errors = target.GetCalculateErrors() or other.GetCalculateErrors()
    entries = engine.entries
    if errors:
        target.Sumw2()
    divisor = _Divisor(other, f"{target.ClassName()}::Divide(h)", "h")
    for bin, where in _bins(target):
        v1, v2, error2 = divisor.over(engine.content(bin), where)
        engine.set_content(bin, v1 / v2)
        if errors:
            err1, err2, b22 = math.sqrt(engine.error2(bin)) * v2, error2 * v1, v2 * v2
            engine.set_error2(bin, fmuladd(err1, err1, err2 * err2) / (b22 * b22))
    engine.entries = entries


def divided(target: THnBase, h1: THnBase, h2: THnBase, c: tuple[float, float], option: str) -> None:
    """``Divide(h1, h2, c1, c2, option)``: this made ``c1 h1 / c2 h2``, with binomial errors
    for an option of ``b``.

    Where the errors are not binomial ROOT squares ``c1`` and ``c2`` in place to work out
    each bin's, so every bin after the first is made with the square of the coefficients of
    the one before. That is what it gives, and so it is what this gives.
    """
    target.Reset()
    if not target.GetCalculateErrors() and (h1.GetCalculateErrors() or h2.GetCalculateErrors()):
        target.Sumw2()
    engine, errors, binomial = target._xrd, target.GetCalculateErrors(), "b" in option.lower()
    divisor = _Divisor(h2, f"{target.ClassName()}::Divide(h1, h2)", "h2")
    c1, c2 = np.float64(c[0]), np.float64(c[1])
    with np.errstate(all="ignore"):  # coefficients squared so often overflow, as C's do
        for bin, where in _bins(h1):
            v1, v2, err2 = divisor.over(h1._xrd.content(bin), where)
            mine = engine.bin(where, allocate=True)
            engine.set_content(mine, float(c1 * v1 / c2 / v2))
            if not errors:
                continue
            err1 = math.sqrt(h1._xrd.error2(bin))
            if binomial:
                engine.set_error2(mine, _binomial(v1, v2, err1, err2))
                continue
            c1, c2 = c1 * c1, c2 * c2
            b22 = v2 * v2 * c2
            squares = fmuladd(err1 * v2, err1 * v2, err2 * v1 * (err2 * v1))
            engine.set_error2(mine, float(c1 * c2 * squares / (b22 * b22)))
    engine.entries = h1.GetEntries()


def _binomial(v1: float, v2: float, err1: float, err2: float) -> float:
    """The squared error of an efficiency ``v1 / v2`` of weighted entries: none where it is
    one."""
    if v1 == v2:
        return 0.0
    w = v1 / v2
    err2 *= w
    return abs(fmuladd(fmuladd(-2.0, w, 1.0) * err1, err1, err2 * err2) / (v2 * v2))
