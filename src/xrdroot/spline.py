"""ROOT's splines - the coefficients each knot carries - and a spline fitted to binned data.

ROOT interpolates a table of knots with a polynomial on each interval, choosing the coefficients
so that neighbouring pieces agree in value and in as many derivatives as the order leaves room
for: three for ``TSpline3``'s cubics, five for ``TSpline5``'s quintics. What a spline *is*, to
ROOT, is that table of coefficients rather than a curve: ``GetCoeff`` hands them out, a canvas
draws them, and ``SaveAs`` writes them into a C function a macro runs. So they have to be ROOT's
own to the last digit and not merely a curve that fits the knots well, and both ``BuildCoeff``s
are transcribed here term for term, in ROOT's order.

This lives beneath ``xrdroot.pyroot``, which is only the ROOT names over it, for the sake of the
fit: a spline's value is *linear* in the heights of its knots, so a spline fitted to a
histogram's bins is one linear least-squares solve, exact and with no minimiser - and the
workbench's spline tile needs that solve without importing ROOT's namespace. :func:`fit_spline`
builds its matrix from the splines themselves, so what it fits is ROOT's spline with its end
conditions, and anything that can import this module can build one, evaluate it and fit it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, NamedTuple

import numpy as np

__all__ = [
    "CUBIC",
    "QUINTIC",
    "Knot",
    "Spline",
    "SplineFit",
    "design_matrix",
    "evenly_spread",
    "fit_spline",
    "knot_positions",
    "save_text",
]

#: ``TSpline3``: a cubic between each pair of knots, so three derivatives are continuous.
CUBIC = 3
#: ``TSpline5``: a quintic between each pair, so five.
QUINTIC = 5

#: The coefficient arrays ``SaveAs`` writes, in ROOT's order: the abscissa, the value, then the
#: derivatives each divided by its factorial.
_ARRAYS = ("fX", "fY", "fB", "fC", "fD", "fE", "fF")
#: ``SaveAs`` folds a coefficient array five values to a line, under the opening brace.
_FOLD = "\n" + " " * 23


class Knot:
    """One ``TSplinePoly``: a knot, and the coefficients of the polynomial that starts there.

    ``y`` is the value at the knot and ``b`` to ``f`` the derivatives, each divided by its
    factorial, so the polynomial is Taylor's - as ROOT reads and writes them.
    """

    __slots__ = ("b", "c", "d", "e", "f", "x", "y")

    def __init__(self, x: float = 0.0, y: float = 0.0) -> None:
        self.x = x
        self.y = y
        self.b = self.c = self.d = self.e = self.f = 0.0

    def coefficients(self) -> tuple[float, ...]:
        """``x``, ``y`` and the five derivatives ``b`` to ``f``, as ``GetCoeff`` names them."""
        return (self.x, self.y, self.b, self.c, self.d, self.e, self.f)


class CubicKnot(Knot):
    """``TSplinePoly3``: the cubic one interval of a ``TSpline3`` is."""

    __slots__ = ()

    def value(self, at: float) -> float:
        """``TSplinePoly3::Eval``: the cubic at ``at``, by Horner's rule."""
        dx = at - self.x
        return self.y + dx * (self.b + dx * (self.c + dx * self.d))

    def slope(self, at: float) -> float:
        """``TSplinePoly3::Derivative``: its first derivative at ``at``."""
        dx = at - self.x
        return self.b + dx * (2 * self.c + 3 * self.d * dx)


class QuinticKnot(Knot):
    """``TSplinePoly5``: the quintic one interval of a ``TSpline5`` is."""

    __slots__ = ()

    def value(self, at: float) -> float:
        """``TSplinePoly5::Eval``: the quintic at ``at``, by Horner's rule."""
        dx = at - self.x
        return self.y + dx * (self.b + dx * (self.c + dx * (self.d + dx * (self.e + dx * self.f))))

    def slope(self, at: float) -> float:
        """``TSplinePoly5::Derivative``: its first derivative at ``at``."""
        dx = at - self.x
        return self.b + dx * (2 * self.c + dx * (3 * self.d + dx * (4 * self.e + dx * 5 * self.f)))


#: Either order's polynomial, which is what a knot of a spline is: the order it belongs to
#: decides how many coefficients its value and slope read.
Polynomial = CubicKnot | QuinticKnot

#: The knot class of each order, so that a spline builds the polynomial its order demands.
_KNOTS: dict[int, type[CubicKnot] | type[QuinticKnot]] = {CUBIC: CubicKnot, QUINTIC: QuinticKnot}


#: What a spline says when it is given fewer than two knots: it is one polynomial per pair of
#: them, so one knot is a curve that cannot bend anywhere.
_TOO_FEW = (
    "A spline is a polynomial between each pair of knots, so it needs at least two of them and "
    "{0} were given: give two or more, which is one interval."
)


def evenly_spread(xmin: float, xmax: float, count: int) -> tuple[list[float], float]:
    """``count`` knots spread over ``xmin .. xmax``, and the ``fDelta`` between them.

    ROOT writes each abscissa as ``fXmin + i*fDelta`` rather than dividing the range again, and
    knots a rounding apart are a different table of coefficients, so the same sum is written here.
    """
    if count < 2:
        raise ValueError(
            f"A spline is a polynomial between each pair of knots, so it needs at least two of "
            f"them and {count} were asked for: give two or more for the range "
            f"{xmin:g} to {xmax:g}."
        )
    delta = (xmax - xmin) / (count - 1)
    return [xmin + i * delta for i in range(count)], delta


class Spline:
    """A spline through knots: ROOT's table of coefficients, of either order.

    Both of ROOT's splines are a polynomial per knot, and differ in how many derivatives they
    keep continuous - which is the polynomial's order - and in the conditions they take at the
    ends. What they share is here: the knots, the search for the polynomial a value falls in, the
    evaluation, and the text ``SaveAs`` writes.
    """

    __slots__ = ("delta", "knots", "kstep", "np", "order", "xmax", "xmin", "_beg", "_end",
                 "_valbeg", "_valend")  # fmt: skip

    def __init__(self, order: int, xs: Any, ys: Any, option: Any = None,
                 ends: Sequence[float] = (), *, kstep: bool = False,
                 delta: float = -1.0) -> None:  # fmt: skip
        """A spline of ``order`` through the knots ``xs`` and ``ys``, with ROOT's end conditions.

        ``option`` holds ROOT's letters - ``b1`` or ``b2`` at the first knot, ``e1`` or ``e2`` at
        the last, in any combination - and ``ends`` the derivative values they prescribe, which
        are ROOT's four arguments in their order. A cubic reads the first two as a first or
        second derivative at an end; a quintic reads all four and puts the double or triple knots
        ROOT's ``SetBoundaries`` makes on them. Neither letters nor values leaves the cubic
        not-a-knot and the quintic natural, which is what ROOT does by default.
        """
        self.order = order
        self.kstep = bool(kstep)
        self.delta = float(delta)
        knots: list[Polynomial] = [_KNOTS[order](float(x), float(y))
                                   for x, y in zip(xs, ys, strict=False)]
        if len(knots) < 2:
            raise ValueError(_TOO_FEW.format(len(knots)))
        self.knots = knots
        self.xmin = self.knots[0].x
        self.xmax = self.knots[-1].x
        self._beg, self._end = _conditions(option) if order == CUBIC else (0, 0)
        prescribed = [float(value) for value in ends] + [0.0] * (4 - len(ends))
        self._valbeg, self._valend = prescribed[0], prescribed[1]
        if order == QUINTIC:
            _boundaries(self, option, prescribed)
        self.np = len(self.knots)
        _coefficients(self)

    def GetNp(self) -> int:
        """How many knots the spline has, the ones a boundary option added included."""
        return self.np

    def GetDelta(self) -> float:
        """The distance between evenly spread knots, ``-1`` for a table of abscissas."""
        return self.delta

    def GetXmin(self) -> float:
        """The first knot's abscissa."""
        return self.xmin

    def GetXmax(self) -> float:
        """The last knot's abscissa."""
        return self.xmax

    def knot(self, i: int) -> Polynomial:
        """Knot ``i``, which is where its abscissa, value and coefficients are."""
        return self.knots[i]

    def coefficients(self, i: int) -> tuple[float, ...]:
        """What ``GetCoeff`` of knot ``i`` hands out: the value and every derivative, in order."""
        return self.knots[i].coefficients()[: 7 if self.order == QUINTIC else 5]

    def FindX(self, x: float) -> int:
        """``FindX``: the knot whose polynomial ``x`` falls in, or the end one outside the knots.

        Outside the knots ROOT extrapolates the first or last polynomial, which it warns may be
        badly wrong; a cubic then answers from the one before the last, ROOT's bug 71651.
        """
        if x <= self.xmin:
            return 0
        if x >= self.xmax:
            return self.np - 1
        if not self.kstep:
            return _searched(self, x)
        if self.order == QUINTIC:
            return min(int((x - self.xmin) / self.delta), self.np - 1)
        return _rounded(self, x)

    def Eval(self, x: Any) -> float:
        """The spline's value at ``x``, from the polynomial of the knot it falls in."""
        at = float(x)
        return self.knots[self._polynomial(at)].value(at)

    def Derivative(self, x: Any) -> float:
        """The spline's first derivative at ``x``."""
        at = float(x)
        return self.knots[self._polynomial(at)].slope(at)

    def values(self, xs: Any) -> np.ndarray[Any, Any]:
        """``Eval`` of every ``xs`` at once: the curve a canvas draws, and the fit's matrix."""
        return np.array([self.Eval(x) for x in np.asarray(xs, float).ravel()])

    def _polynomial(self, at: float) -> int:
        """The knot whose polynomial answers at ``at``: ``Eval``'s choice of interval."""
        found = self.FindX(at)
        if self.order == CUBIC and found >= self.np - 1 and self.np > 1:
            return self.np - 2
        return found


def _searched(spline: Spline, x: float) -> int:
    """``TSpline3::FindX`` on a table of abscissas: the pair of knots ``x`` falls between."""
    low, high = 0, spline.np - 1
    while high - low > 1:
        half = (low + high) // 2
        if x > spline.knots[half].x:
            low = half
        else:
            high = half
    return low


def _rounded(spline: Spline, x: float) -> int:
    """``TSpline3::FindX`` on evenly spread knots: the nearest knot, nudged into its interval.

    ROOT rounds ``(x-fXmin)/fDelta`` to the nearest whole knot with ``TMath::FloorNint`` - which
    is a floor of the quotient plus a half, not a truncation - and then moves the answer back on
    the knot the value really lies past, so that rounding can neither reach the last knot nor
    answer an interval the value is not in. The two differ exactly where a quotient a rounding
    below a whole knot rounds up to it, which is one interval either side of that knot.
    """
    low = math.floor((x - spline.xmin) / spline.delta + 0.5)
    if x < spline.knots[low].x:
        return max(low - 1, 0)
    if low < spline.np - 1 and x > spline.knots[low + 1].x:
        return low + 1
    return low


def _conditions(option: Any) -> tuple[int, int]:
    """``TSpline3::SetCond``: which boundary each end gets, 0 for the not-a-knot condition."""
    text = "" if option is None else str(option)
    return _one_end(text, "b"), _one_end(text, "e")


def _one_end(text: str, letter: str) -> int:
    """Which of the two conditions ``letter`` names one end has, or none of them.

    ROOT prints an error when both are asked for and keeps the first derivative, which is what
    the order of these two questions does.
    """
    if f"{letter}1" in text:
        return 1
    return 2 if f"{letter}2" in text else 0


def _ends(option: Any) -> tuple[int, int, tuple[bool, bool, bool, bool]]:
    """``TSpline5::BoundaryConditions``: the double knots ``option`` adds at each end -
    ``b2``/``e2`` two, ``b1``/``e1`` one - and which end conditions it gives there."""
    if not option:
        return 0, 0, (False, False, False, False)
    text = str(option)
    flags = ("b1" in text, "e1" in text, "b2" in text, "e2" in text)
    cb1, ce1, cb2, ce2 = flags
    return (2 if cb2 else int(cb1)), (2 if ce2 else int(ce1)), flags


def _boundaries(spline: Spline, option: Any, values: Sequence[float]) -> None:
    """``TSpline5::BoundaryConditions`` and ``SetBoundaries``: the knots an option adds.

    The added knots are blank when they are made and are given the end abscissa by
    :func:`_set_boundaries`, which is the order ROOT makes them in.
    """
    beg, end, flags = _ends(option)
    if not beg and not end:
        return
    kind = type(spline.knots[0])
    spline.knots[0:0] = [kind() for _ in range(beg)]
    spline.knots.extend(kind() for _ in range(end))
    _set_boundaries(spline.knots, values, flags)


def _set_boundaries(knots: Sequence[Knot], ends: Sequence[float],
                    flags: tuple[bool, bool, bool, bool]) -> None:
    """``TSpline5::SetBoundaries``: what the double and triple knots carry.

    A ``b2``/``e2`` triple knot pins the second derivative there - the value written on
    ``fPoly[2].Y()`` is read back as one - and, given no ``b1``/``e1``, takes the first
    derivative from the finite difference of the neighbouring knots, which ROOT itself calls
    not recommended.
    """
    cb1, ce1, cb2, ce2 = flags
    b1, e1, b2, e2 = ends
    last = len(knots) - 1
    if cb2:
        knots[0].x = knots[1].x = knots[2].x
        knots[0].y = knots[2].y
        knots[2].y = b2
        knots[1].y = b1 if cb1 else (knots[3].y - knots[0].y) / (knots[3].x - knots[2].x)
    elif cb1:
        knots[0].x = knots[1].x
        knots[0].y = knots[1].y
        knots[1].y = b1
    if ce2:
        knots[last].x = knots[last - 1].x = knots[last - 2].x
        knots[last].y = e2
        knots[last - 1].y = e1 if ce1 else ((knots[last - 2].y - knots[last - 3].y)
                                           / (knots[last - 2].x - knots[last - 3].x))
    elif ce1:
        knots[last].x = knots[last - 1].x
        knots[last].y = e1


def _coefficients(spline: Spline) -> None:
    """``BuildCoeff``: the coefficients of every knot, by the procedure its order has."""
    if spline.order == QUINTIC:
        _quintic_coefficients(spline)
    else:
        _cubic_coefficients(spline)


# -- the cubic, TSpline3::BuildCoeff ---------------------------------------------------------


def _cubic_coefficients(spline: Spline) -> None:
    """``TSpline3::BuildCoeff``: the slopes at the knots, then the cubics between them.

    ``c`` holds the distance to the knot before and ``d`` the first divided difference while the
    system is being built, which is where ROOT keeps them too, and both are overwritten by the
    cubic's own coefficients at the end.
    """
    _first_differences(spline)
    _left_row(spline)
    factor = _right_row(spline)
    if factor is not None:
        _finished_row(spline, factor)
    _substituted(spline)
    _interval_cubics(spline)


def _first_differences(spline: Spline) -> None:
    """ROOT's first step: the knot spacing in ``c``, and the divided differences in ``d``."""
    knots = spline.knots
    for m in range(1, spline.np):
        knots[m].c = knots[m].x - knots[m - 1].x
        knots[m].d = (knots[m].y - knots[m - 1].y) / knots[m].c


def _left_row(spline: Spline) -> None:
    """The first equation of ROOT's tridiagonal system, ``d[0]*s[0] + c[0]*s[1] = b[0]``."""
    knots, count = spline.knots, spline.np
    if spline._beg == 1:  # a slope prescribed at the first knot
        knots[0].b, knots[0].d, knots[0].c = spline._valbeg, 1.0, 0.0
    elif spline._beg == 2:  # a second derivative prescribed there
        knots[0].d, knots[0].c = 2.0, 1.0
        knots[0].b = 3.0 * knots[1].d - knots[1].c / 2.0 * spline._valbeg
    elif count == 2:  # no condition at the left end, and only two knots
        knots[0].d = knots[0].c = 1.0
        knots[0].b = 2.0 * knots[1].d
    else:  # the not-a-knot condition
        knots[0].d = knots[2].c
        knots[0].c = knots[1].c + knots[2].c
        knots[0].b = ((knots[1].c + 2.0 * knots[0].c) * knots[1].d * knots[2].c
                      + knots[1].c * knots[1].c * knots[2].d) / knots[0].c


def _right_row(spline: Spline) -> float | None:
    """The forward pass over the interior knots and the system's last equation.

    Answers the factor that finishes Gauss elimination at the last knot, or ``None`` where ROOT's
    ``goto L30`` skips those two lines - which is a prescribed end slope, and two knots with no
    condition at either end.
    """
    if spline.np > 2:
        _interior_rows(spline)
    last = spline.np - 1
    knots = spline.knots
    if spline._end == 1:
        knots[last].b = spline._valend
        return None
    if spline._end == 2:
        knots[last].b = 3.0 * knots[last].d + knots[last].c / 2.0 * spline._valend
        knots[last].d = 2.0
        return -1.0 / knots[last - 1].d
    return _last_not_a_knot(spline)


def _interior_rows(spline: Spline) -> None:
    """Gauss elimination's forward pass over the interior knots, in place."""
    knots, last = spline.knots, spline.np - 1
    for m in range(1, last):
        g = -knots[m + 1].c / knots[m - 1].d
        knots[m].b = g * knots[m - 1].b + 3.0 * (knots[m].c * knots[m + 1].d
                                                 + knots[m + 1].c * knots[m].d)
        knots[m].d = g * knots[m - 1].c + 2.0 * (knots[m].c + knots[m + 1].c)


def _last_not_a_knot(spline: Spline) -> float | None:
    """ROOT's not-a-knot equation at the right end, whose shape the left end decides.

    With more than three knots, or any prescribed derivative at the left, it is the long
    divided-difference row; with three knots and no left condition it is the short one; with two
    knots and no condition at either end it is the difference itself.
    """
    knots, last = spline.knots, spline.np - 1
    if spline.np > 2 and (spline.np > 3 or spline._beg != 0):
        return _last_long_row(spline)
    if spline.np > 2 or spline._beg > 0:
        knots[last].b, knots[last].d = 2.0 * knots[last].d, 1.0
        return -1.0 / knots[last - 1].d
    knots[last].b = knots[last].d
    return None


def _last_long_row(spline: Spline) -> float:
    """The long divided-difference equation ROOT writes at the right end, and its factor.

    ROOT's own expression, term for term: the knot's ``b`` is the divided difference across the
    last two intervals weighted by their widths, and ``d`` becomes the width of the interval
    before it, against which the elimination's factor is formed.
    """
    knots, last = spline.knots, spline.np - 1
    g = knots[last - 1].c + knots[last].c
    knots[last].b = ((knots[last].c + 2.0 * g) * knots[last].d * knots[last - 1].c
                     + knots[last].c * knots[last].c
                     * (knots[last - 1].y - knots[last - 2].y) / knots[last - 1].c) / g
    knots[last].d = knots[last - 1].c
    return -g / knots[last - 1].d


def _finished_row(spline: Spline, factor: float) -> None:
    """The two lines that finish Gauss elimination's forward pass at the last knot."""
    knots, last = spline.knots, spline.np - 1
    knots[last].d = factor * knots[last - 1].c + knots[last].d
    knots[last].b = (factor * knots[last - 1].b + knots[last].b) / knots[last].d


def _substituted(spline: Spline) -> None:
    """ROOT's ``L30``: substitute backwards, which is where the slopes end up in ``b``."""
    knots = spline.knots
    for j in range(spline.np - 2, -1, -1):
        knots[j].b = (knots[j].b - knots[j].c * knots[j + 1].b) / knots[j].d


def _interval_cubics(spline: Spline) -> None:
    """ROOT's last step: each interval's cubic, from its values and its two end slopes."""
    knots = spline.knots
    for i in range(1, spline.np):
        span = knots[i].c
        slope = (knots[i].y - knots[i - 1].y) / span
        bend = knots[i - 1].b + knots[i].b - 2.0 * slope
        knots[i - 1].c = (slope - knots[i - 1].b - bend) / span
        knots[i - 1].d = (bend / span) / span


# -- the quintic, TSpline5::BuildCoeff -------------------------------------------------------


def _quintic_coefficients(spline: Spline) -> None:
    """``TSpline5::BuildCoeff``: the five coefficients of every knot, in ROOT's four steps."""
    if spline.np <= 2:
        return
    _pentadiagonal(spline)
    _differences(spline)
    _solved(spline)
    _integrated(spline)


def _row(knots: Sequence[Knot], i: int, widths: Sequence[float], squares: Sequence[float],
         sums: Sequence[float]) -> None:
    """One row of the pentadiagonal matrix of ``TSpline5::BuildCoeff``, in ROOT's own order.

    ``widths`` are the distances ``p, q, r`` between the three knots, ``squares`` their
    squares and ``sums`` the sums ``pq`` and ``qr`` the row's coefficients divide by.
    """
    p, q, r = widths
    p2, q2, r2 = squares
    pq, qr = sums
    if not q:
        knots[i + 1].d = knots[i].e = knots[i - 1].f = 0.0
        return
    _row_curvature(knots, i, (p, q, r), (p2, q2, r2), (pq, qr))
    _row_slope(knots, i, (p, q, r), q2, (pq, qr))


def _row_curvature(knots: Sequence[Knot], i: int, widths: Sequence[float],
                   squares: Sequence[float], sums: Sequence[float]) -> None:
    """The ``d`` of one row: what each of the three knots does to the second difference."""
    p, q, r = widths
    p2, q2, r2 = squares
    pq, qr = sums
    q3 = q2 * q
    knots[i + 1].d = q3 * 6.0 / (qr * qr)
    knots[i].d += _pull(p, q, r, p2, q2, r2, pq, qr)
    knots[i - 1].d += q3 * 6.0 / (pq * pq)


def _pull(p: float, q: float, r: float, p2: float, q2: float, r2: float, pq: float,
          qr: float) -> float:
    """What the middle knot of a row adds to its ``d``, in ROOT's own terms of the widths."""
    pr = p * r
    pqqr = pq * qr
    return ((q + q) * (pr * 15.0 * pr + (p + r) * q * (pr * 20.0 + q2 * 7.0)
                       + q2 * ((p2 + r2) * 8.0 + pr * 21.0 + q2 + q2)) / (pqqr * pqqr))


def _row_slope(knots: Sequence[Knot], i: int, widths: Sequence[float], q2: float,
               sums: Sequence[float]) -> None:
    """The ``e`` and ``f`` of one row: what the third and fourth derivatives carry."""
    p, q, r = widths
    pq, qr = sums
    pqqr = pq * qr
    knots[i].e = q2 * (p * qr + pq * 3.0 * (qr + r + r)) / (pqqr * qr)
    knots[i - 1].e += q2 * (r * pq + qr * 3.0 * (pq + p + p)) / (pqqr * pq)
    knots[i - 1].f = q2 * q / pqqr


def _pentadiagonal(spline: Spline) -> None:
    """The coefficients of the positive definite pentadiagonal matrix, in ``d``, ``e`` and
    ``f``."""
    knots = spline.knots
    m = spline.np - 2
    q = knots[1].x - knots[0].x
    r = knots[2].x - knots[1].x
    q2 = q * q
    r2 = r * r
    qr = q + r
    knots[0].d = knots[0].e = 0.0
    knots[1].d = q * 6.0 * q2 / (qr * qr) if q else 0.0
    if m > 1:
        for i in range(1, m):
            p, q, r = q, r, knots[i + 2].x - knots[i + 1].x
            p2, q2, r2 = q2, r2, r * r
            pq, qr = qr, q + r
            _row(knots, i, (p, q, r), (p2, q2, r2), (pq, qr))
    if r:
        knots[m - 1].d += r * 6.0 * r2 / (qr * qr)


def _differences(spline: Spline) -> None:
    """The first and second order divided differences of the values, in ``b`` and ``c``.

    A double or triple knot - the same abscissa twice - carries a derivative instead,
    which ROOT reads as the value written on it, so the two are swapped here as it does.
    """
    knots = spline.knots
    for i in range(1, spline.np):
        if knots[i].x != knots[i - 1].x:
            knots[i].b = (knots[i].y - knots[i - 1].y) / (knots[i].x - knots[i - 1].x)
        else:
            knots[i].b = knots[i].y
            knots[i].y = knots[i - 1].y
    for i in range(2, spline.np):
        if knots[i].x != knots[i - 2].x:
            knots[i].c = (knots[i].b - knots[i - 1].b) / (knots[i].x - knots[i - 2].x)
        else:
            knots[i].c = knots[i].b * 0.5
            knots[i].b = knots[i - 1].b


def _solved(spline: Spline) -> None:
    """Solve the system whose right-hand side is ``c(i+2) - c(i+1)``, in place."""
    knots = spline.knots
    m = spline.np - 2
    if m > 1:
        p = knots[0].c = knots[m - 1].e = knots[0].f = knots[m - 2].f = knots[m - 1].f = 0.0
        knots[1].c = knots[3].c - knots[2].c
        knots[1].d = 1.0 / knots[1].d
        if m > 2:
            for i in range(2, m):
                p = _eliminate(knots, i, p)
    knots[spline.np - 2].c = knots[spline.np - 1].c = 0.0
    if spline.np > 3:
        for i in range(spline.np - 3, 0, -1):
            knots[i].c = ((knots[i].c - knots[i].e * knots[i + 1].c
                           - knots[i].f * knots[i + 2].c) * knots[i].d)


def _eliminate(knots: Sequence[Knot], i: int, p: float) -> float:
    """One step of the elimination, and the ``p`` the step after it needs."""
    q = knots[i - 1].d * knots[i - 1].e
    knots[i].d = 1.0 / (knots[i].d - p * knots[i - 2].f - q * knots[i - 1].e)
    knots[i].e -= q * knots[i - 1].f
    knots[i].c = knots[i + 2].c - knots[i + 1].c - p * knots[i - 2].c - q * knots[i - 1].c
    return knots[i - 1].d * knots[i - 1].f


def _integrated_curvature(knots: Sequence[Knot], i: int, q: float, s: float) -> None:
    """``e`` and ``d`` at knot ``i``: the third derivative integrated once and twice."""
    knots[i].e = s * 5.0
    knots[i].d = (knots[i].c - q * s) * 10


def _integrated_value(knots: Sequence[Knot], i: int, widths: Sequence[float],
                      spans: Sequence[float], u: float, v: float) -> None:
    """``c`` and ``b`` at knot ``i``, from the two knots either side of it."""
    p, q = widths
    p3, q3 = spans
    knots[i].c = (knots[i].d * (p - q)
                  + (knots[i + 1].b - knots[i].b + (u - knots[i].e) * p3
                     - (v + knots[i].e) * q3) / (p + q))
    knots[i].b = (((p * (knots[i + 1].b - v * q3) + q * (knots[i].b - u * p3)) / (p + q))
                  - p * q * (knots[i].d + knots[i].e * (q - p)))


def _integrated(spline: Spline) -> None:
    """Integrate the third derivative, which gives every ``c``, ``b`` and the end points."""
    knots = spline.knots
    m = spline.np - 1
    q = knots[1].x - knots[0].x
    r = knots[2].x - knots[1].x
    first = knots[1].b
    q3 = q * q * q
    qr = q + r
    v = t = knots[1].c / qr if qr else 0.0
    knots[0].f = v / q if q else 0.0
    for i in range(1, m):
        p, q = q, r
        r = knots[i + 2].x - knots[i + 1].x if i != m - 1 else 0.0
        p3, q3 = q3, q * q * q
        pq, qr = qr, q + r
        s = t
        t = (knots[i + 1].c - knots[i].c) / qr if qr else 0.0
        u, v = v, t - s
        if not pq:
            knots[i].c = knots[i - 1].c
            knots[i].d = knots[i].e = knots[i].f = 0.0
            continue
        knots[i].f = knots[i - 1].f
        if q:
            knots[i].f = v / q
        _integrated_curvature(knots, i, q, s)
        _integrated_value(knots, i, (p, q), (p3, q3), u, v)
    _end_points(spline, first)


def _end_points(spline: Spline, first: float) -> None:
    """The first and last knots, whose ``e`` and ``d`` are zero and whose ``c`` and ``b``
    are fixed by the one polynomial next to them."""
    knots = spline.knots
    last = spline.np - 1
    p = knots[1].x - knots[0].x
    s = knots[0].f * p * p * p
    knots[0].e = knots[0].d = 0.0
    knots[0].c = knots[1].c - s * 10
    knots[0].b = first - (knots[0].c + s) * p
    q = knots[last].x - knots[last - 1].x
    t = knots[last - 1].f * q * q * q
    knots[last].e = knots[last].d = 0.0
    knots[last].c = knots[last - 1].c + t * 10
    knots[last].b += (knots[last].c - t) * q


# -- what SaveAs writes ---------------------------------------------------------------------


#: What ``SaveAs`` writes after the coefficients: ROOT's own knot search, so that a macro running
#: the file the spline wrote runs the search ROOT's own ``Eval`` runs.
_LOOKUP = (
    "   int klow=0;\n"
    "   if(x<=fXmin) klow=0;\n"
    "   else if(x>=fXmax) klow=fNp-1;\n"
    "   else {\n"
    "     if(fKstep) {\n"
    "       // Equidistant knots, use histogramming\n"
    "       klow = int((x-fXmin)/fDelta);\n"
    "       if (klow > fNp-1) klow = fNp-1;\n"
    "     } else {\n"
    "       int khig=fNp-1, khalf;\n"
    "       // Non equidistant knots, binary search\n"
    "       while(khig-klow>1)\n"
    "         if(x>fX[khalf=(klow+khig)/2]) klow=khalf;\n"
    "         else khig=khalf;\n"
    "     }\n"
    "   }\n"
    "   // Evaluate now\n"
    "   double dx=x-fX[klow];\n"
)
#: The polynomial itself, and the closing brace: as many factors as the order has coefficients.
_RETURN = {
    CUBIC: "   return (fY[klow]+dx*(fB[klow]+dx*(fC[klow]+dx*fD[klow])));\n}\n",
    QUINTIC: "   return (fY[klow]+dx*(fB[klow]+dx*(fC[klow]+dx*(fD[klow]+dx*(fE[klow]"
             "+dx*fF[klow])))));\n}\n",
}


def _array(name: str, values: Sequence[float]) -> str:
    """``   const double fX[n] = {...};`` as ``SaveAs`` writes it, folded as ROOT folds it."""
    text = "   const double " + name + "[" + str(len(values)) + "] = {"
    chunk = ""
    for i, value in enumerate(values):
        last = i == len(values) - 1
        chunk += f" {value:.17g}" + ("" if last else ",")
        if i % 5 == 4 or last:
            text += chunk
            chunk = "" if last else _FOLD
    return text + " };\n"


def save_text(spline: Spline, filename: str) -> str:
    """The C function ``SaveAs`` writes: ROOT's text, and the same text for either order.

    The function is named for the file up to its first dot, as ROOT takes it, so a macro can read
    the file back, append the name and run it; a cubic writes three coefficient arrays and a
    quintic five, and every other line is the same line.
    """
    count = 7 if spline.order == QUINTIC else 5
    rows = [knot.coefficients()[:count] for knot in spline.knots]
    parts = [
        ("double " + str(filename)).split(".", 1)[0] + "(double x) {\n",
        f"   const int fNp = {spline.np}, fKstep = {int(spline.kstep)};\n",
        f"   const double fDelta = {spline.delta:.17g}, fXmin = {spline.xmin:.17g},"
        f" fXmax = {spline.xmax:.17g};\n",
        *(_array(name, [row[i] for row in rows]) for i, name in enumerate(_ARRAYS[:count])),
        _LOOKUP,
        _RETURN[spline.order],
    ]
    return "".join(parts)


# -- a spline fitted to bins -----------------------------------------------------------------


class SplineFit(NamedTuple):
    """What fitting a spline's knot heights to binned data answers.

    ``heights`` are the values the spline takes at its knots and ``covariance`` their covariance
    matrix, both in the knots' order; ``chi2`` is the weighted sum of the squared residuals at
    the fitted heights and ``ndf`` the bins less the knots. Note that the spline passes exactly
    through its own knots, so as many knots as bins is an exact fit of an empty ndf rather than a
    failure: there is no freedom left, which is the spreadsheet's line through every point.
    """

    heights: np.ndarray[Any, Any]
    covariance: np.ndarray[Any, Any]
    chi2: float
    ndf: int


def design_matrix(centres: Any, knots: Any, kind: int = CUBIC) -> np.ndarray[Any, Any]:
    """The fit's matrix: one column per knot, holding that knot's unit height through every bin.

    A spline is linear in the heights of its knots, so the spline through any heights is those
    columns summed in the same proportion - which is why one least-squares solve is exact and no
    minimiser is needed. Each column is a spline of this module's own making, so what is fitted
    is ROOT's spline: its knots, its search and its end conditions.

    The columns are built by one run of ROOT's coefficient arithmetic rather than one run each,
    and then read at every bin in one NumPy pass, because the search for how many knots a spline
    wants builds a matrix like this one per count it tries: forty-odd of them on a hundred bins,
    where a matrix built a column at a time puts a hundred thousand steps of Python between a
    reader clicking a branch and the tile appearing.
    """
    at = np.asarray(knots, float).ravel()
    points = np.asarray(centres, float).ravel()
    return _sampled(points, at, _unit_table(at, kind), kind)


#: The coefficients ``GetCoeff`` hands out past the abscissa, in its own order: the value at the
#: knot, then the derivatives each divided by its factorial, as many as the order has them.
_COEFFICIENTS = ("y", "b", "c", "d", "e", "f")


def _stacked(xs: np.ndarray[Any, Any], kind: int) -> Spline:
    """ROOT's spline built through *every* unit height at once, as one table of coefficients.

    ``BuildCoeff`` is a formula per knot and none of its steps mixes one height with another, so
    the same formulae run on a column of heights answer for every column at once - with the same
    digits, because each step is the same arithmetic on the same two numbers. With the identity
    for the heights, knot ``at`` of the answer holds ``count`` coefficients, one per column, and
    column ``j``'s are those of the spline through the unit height at knot ``j``.

    The answer is a :class:`Spline` for the sake of its arithmetic alone: it is never evaluated
    as one, which would answer with an array, and it carries no end conditions because a fit has
    none to give - the matrix is ROOT's default spline, not-a-knot at a cubic's ends.
    """
    count = len(xs)
    if count < 2:
        raise ValueError(_TOO_FEW.format(count))
    # Row j of the identity is the unit height at knot j, so a column of the answer is one column
    # of the fit's matrix and the whole table is every column at once.
    unit = np.eye(count)
    spline = Spline.__new__(Spline)
    spline.order, spline.kstep, spline.delta = kind, False, -1.0
    knots: list[Polynomial] = [_KNOTS[kind]() for _ in range(count)]
    for at, knot in enumerate(knots):
        knot.x = float(xs[at])
        knot.y = unit[at]
    spline.knots = knots
    spline.xmin, spline.xmax = spline.knots[0].x, spline.knots[-1].x
    spline._beg = spline._end = 0
    spline._valbeg = spline._valend = 0.0
    spline.np = count
    _coefficients(spline)
    return spline


def _unit_table(xs: np.ndarray[Any, Any], kind: int) -> np.ndarray[Any, Any]:
    """The coefficients each knot's unit height produces: ``table[knot, height]``.

    ROOT builds a spline's coefficients by solving one linear system, so the coefficients of the
    spline through any heights are those of the unit splines summed in the same proportion - and
    the unit splines are one build, which is all the per-column work there is left. Sampling
    *that* table with NumPy instead of asking each spline for its values one bin at a time is what
    keeps the search for a knot count to a few tens of milliseconds rather than a second.
    """
    count = len(xs)
    kept = 7 if kind == QUINTIC else 5
    built = _stacked(xs, kind)
    table = np.empty((count, count, kept - 1))
    for at, knot in enumerate(built.knots):
        for which, name in enumerate(_COEFFICIENTS[: kept - 1]):
            table[at, :, which] = getattr(knot, name)
    return table


def _sampled(points: np.ndarray[Any, Any], xs: np.ndarray[Any, Any],
             table: np.ndarray[Any, Any], kind: int) -> np.ndarray[Any, Any]:  # fmt: skip
    """``table`` taken to ``points``: the polynomial each point falls in, by Horner's rule.

    The knot a point belongs to is found as ROOT finds it - the last knot the point lies past, a
    cubic answering from the interval before the last - so what is sampled is ROOT's spline and
    not an approximation of it.
    """
    at = np.clip(np.searchsorted(xs, points, side="left") - 1, 0, len(xs) - 1)
    # A point past the last knot is answered by that knot's own polynomial, and which polynomial
    # that is decides the last digits: a quintic's is the last knot's, while a cubic answers from
    # the interval before it - ROOT's bug 71651, which ``Spline._polynomial`` already keeps.
    if kind == CUBIC:
        at = np.minimum(at, len(xs) - 2)
    else:
        at = np.where(points >= xs[-1], len(xs) - 1, at)
    positioned = points - xs[at]
    coefficients = table[at]
    total = coefficients[..., -1]
    for power in range(coefficients.shape[-1] - 2, -1, -1):
        total = coefficients[..., power] + positioned[:, None] * total
    return np.asarray(total, dtype=float)


def fit_spline(centres: Any, contents: Any, errors: Any, knots: Any,
               kind: int = CUBIC) -> SplineFit:  # fmt: skip
    """Fit the heights of ``knots`` so that the spline through them bests fits the bins.

    ``centres`` are the bins' x, ``contents`` and ``errors`` their heights and their bars, and a
    bin counts as much as its error says. One weighted linear least-squares solve answers the
    heights and their covariance together, because the spline is linear in the heights: the solve
    is the QR factorisation of the weighted design, the heights come from that factor by
    substitution, and the covariance is its inverse times its transpose - which is the inverse of
    ``A`` transpose ``W`` squared ``A``, from the same numbers. A knot per bin is the spline
    through every point, an empty ndf and no error; more knots than bins is refused, since there
    is no bin left to place one on.
    """
    x = np.asarray(centres, float).ravel()
    y = np.asarray(contents, float).ravel()
    sigma = np.asarray(errors, float).ravel()
    at = np.asarray(knots, float).ravel()
    _checked(x, y, sigma, at)
    weight = 1.0 / sigma
    design = design_matrix(x, at, kind)
    heights, covariance = _factorised(design * weight[:, None], y * weight)
    residual = (y - design @ heights) * weight
    return SplineFit(heights=heights, covariance=covariance,
                     chi2=float(residual @ residual), ndf=len(x) - len(at))  # fmt: skip


#: How small a diagonal entry of a triangular factor counts as nought, relative to the largest:
#: far above the rounding of a design of any size a fit is made of, and far below the conditioning
#: a fit survives, so a design that is in any doubt is answered by the pseudo-inverse.
_SINGULAR = 1e-12


def _factorised(weighted: np.ndarray[Any, Any], rhs: np.ndarray[Any, Any],
                ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:  # fmt: skip
    """The heights and their covariance, from one factorisation of the weighted design.

    ``weighted`` is the design with each bin's row divided by its own error, so this is the
    ordinary least-squares problem of the bins' weights; one factor of that matrix answers both
    questions. The covariance is the factor's inverse times its transpose, which is the inverse
    of ``A`` transpose ``W`` squared ``A``, and the heights are that same covariance against the
    weighted design's transpose - the two numbers a fit reports, from one set of numbers, so a
    height and the error on it can never disagree about the design they came from.

    The factor is the QR one and not a Cholesky factor of the normal matrix, which is the same
    arithmetic with a squaring in it: ``R`` transpose ``R`` is the normal matrix, so QR takes the
    square root of the conditioning and never forms the product at all. It is also the cheaper
    factorisation by far on a busy machine, where a Cholesky of an eighty-six-knot normal matrix
    can cost a hundred milliseconds against a fifth of one - and this fit is asked for forty
    times over while the knot count a tile starts at is searched for.

    A design is not always of full rank - a knot whose column is nothing but noughts, two knots no
    bin can tell apart - and a matrix without full rank has no factor to invert. That case is
    answered the way it always was, by the pseudo-inverse, which is the minimum-norm answer: the
    heights that are no larger than they have to be, and a covariance that is the pseudo-inverse
    squared.
    """
    factor = np.linalg.qr(weighted, mode="r")
    diagonal = np.abs(np.diag(factor))
    if diagonal.min() <= _SINGULAR * diagonal.max():
        solver = np.linalg.pinv(weighted)
        return solver @ rhs, solver @ solver.T
    inverse = _inverted(factor)
    # The inverse times its transpose, as one sum of products rather than a matrix multiplication:
    # BLAS spreads a product this small over every thread the machine has and spends longer
    # arranging that than doing it, while the sum of products is one pass over the same numbers.
    covariance = np.einsum("ik,jk->ij", inverse, inverse)
    return covariance @ (weighted.T @ rhs), covariance


def _inverted(factor: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """The inverse of an upper-triangular factor, one row at a time from the bottom.

    Written out rather than handed to ``np.linalg.solve``, which would ask LAPACK for the general
    factorisation of a matrix that is already triangular: each row is one matrix-vector product
    against the rows already solved, and a fit's covariance is the inverse times its transpose,
    so this is the only substitution the solve needs.
    """
    size = factor.shape[0]
    inverse = np.zeros((size, size), dtype=float)
    for row in range(size - 1, -1, -1):
        # The row of the answer solves the factor against one unit vector, and every entry before
        # the diagonal is nought, so only the rows below this one are needed - already solved.
        unit = np.zeros(size - row)
        unit[0] = 1.0
        settled = factor[row, row+1:] @ inverse[row+1:, row:]
        inverse[row, row:] = (unit - settled) / factor[row, row]
    return inverse


def _checked(x: Any, y: Any, sigma: Any, at: Any) -> None:
    """The four things a fit of knot heights needs of its arguments, said in full sentences."""
    if len(y) != len(x) or len(sigma) != len(x):
        raise ValueError(
            f"A spline is fitted to bins whose centres, contents and errors are one per bin, and "
            f"there are {len(x)} centres, {len(y)} contents and {len(sigma)} errors: give one "
            f"error and one content for every bin centre."
        )
    if len(at) < 2:
        raise ValueError(
            f"A spline is a polynomial between each pair of knots, so it needs at least two "
            f"knots and was given {len(at)}: give two or more positions."
        )
    if len(at) > len(x):
        raise ValueError(
            f"A spline of {len(at)} knots cannot be fitted to {len(x)} bins, since there would be "
            f"no bin left to place a knot on: use at most one knot per bin, which is the spline "
            f"through every point, or fewer knots."
        )
    if np.any(np.diff(at) <= 0.0):
        raise ValueError(
            "A spline's knots must increase, and these do not: "
            f"{', '.join(f'{value:g}' for value in at)} are not in order."
        )
    if np.any(sigma <= 0.0):
        empty = int(np.flatnonzero(sigma <= 0.0)[0])
        raise ValueError(
            f"A spline is fitted by dividing each bin by its error, and bin {empty} has an error "
            f"of {sigma[empty]:g}: give an empty bin the error the viewer gives it - the square "
            f"root of its content, or one - and fit again."
        )


def knot_positions(centres: Any, count: int, ranges: Sequence[Sequence[float]] = ()
                   ) -> np.ndarray[Any, Any]:  # fmt: skip
    """``count`` knots standing evenly among the bins inside ``ranges``, the ends included.

    A range is a ``(low, high)`` pair whose ends belong to it, so a bin centre exactly on a
    region's edge is kept; with no ranges every bin is kept. The knots are spread evenly by bin,
    not by x, so that as many knots as bins puts one on every centre - the spreadsheet's line
    through every point - and fewer knots keep the first and the last centre and stand evenly
    between them, which leaves a gap between two regions to the spline's own interpolation.
    """
    kept = _kept_centres(centres, ranges)
    if not len(kept):
        raise ValueError(
            "A spline is fitted over the bins inside the regions, and no bin centre lies inside "
            "any of them: widen a region so that it holds a bin, or fit over everything shown."
        )
    if count < 1:
        raise ValueError(
            f"A spline needs at least one knot, and {count} were asked for: fit with two or more."
        )
    if count > len(kept):
        raise ValueError(
            f"A spline of {count} knots cannot be placed among the {len(kept)} bins inside the "
            f"regions, since a knot stands on a bin at most and two on one would be one knot: use "
            f"{len(kept)} knots or fewer, or widen a region."
        )
    steps = np.linspace(0.0, len(kept) - 1.0, int(count))
    return np.interp(steps, np.arange(len(kept), dtype=float), kept)


def _kept_centres(centres: Any, ranges: Sequence[Sequence[float]] = ()) -> np.ndarray[Any, Any]:
    """The bin centres that lie inside any of ``ranges``, in the order they come."""
    x = np.asarray(centres, float).ravel()
    if not len(ranges):
        return x
    low = np.array([float(one[0]) for one in ranges])[:, None]
    high = np.array([float(one[1]) for one in ranges])[:, None]
    inside = ((x[None, :] >= low) & (x[None, :] <= high)).any(axis=0)
    return x[inside]
