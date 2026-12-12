"""Choosing how strongly to regularise: the L curve, a correlation, or the unbiased risk.

With little regularisation the truth oscillates; with much it is the bias. Plotted against one
another, the logarithms of the two terms of the chi-squared make an L as the strength ``tau``
grows, and its corner - where the curvature is greatest - is the compromise: the L-curve method.
A scan of the global correlation takes the ``tau`` at which the truth bins depend least on one
another, and Stein's unbiased risk estimate the one at which the prediction is best.

None of them has a formula, so each is a scan: a range is found by stepping down from a ``tau``
whose two terms are alike until the curve stops moving, points are put where they tell most, and
a spline through them gives the extremum. Which points are taken decides the answer in its last
digits, so the order is ``TUnfold``'s.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from itertools import pairwise
from typing import NamedTuple, Protocol

from ..cppstd.contraction import fmuladd
from ..spline import CUBIC, Spline
from .inversion import Report

__all__ = ["Probe", "Scan", "Unfolding", "scan_lcurve", "scan_sure", "scan_tau"]

#: How far one axis of the L curve still moves, at half a decade less of ``tau``, where the scan
#: goes on: a change of a hundredth, in the logarithm to base ten.
STILL = 0.00432

#: How far down one step goes, in the same logarithm.
STEP = 0.5


class Unfolding(Protocol):
    """What a scan drives: unfold at a ``tau``, then say what came of it."""

    def unfold(self, tau: float) -> None:
        """Unfold with this strength."""

    def lcurve(self) -> tuple[float, float]:
        """The two logarithms the L curve is drawn in."""

    def chi2(self) -> float:
        """The data's chi-squared."""

    def freedom(self) -> int:
        """The degrees of freedom, counted: data bins less truth bins."""

    def parameters(self) -> float:
        """The effective number of parameters, which regularising makes fewer."""


class Scan:
    """The points scanned so far, by the logarithm of their ``tau``, always in its order."""

    def __init__(self, method: str, target: Unfolding, report: Report,
                 value: Callable[[], float] | None = None) -> None:  # fmt: skip
        self.method, self._target, self._report = method, target, report
        self._value = value
        self.points: dict[float, tuple[float, float]] = {}
        self.values: dict[float, float] = {}

    def __len__(self) -> int:
        return len(self.points)

    @property
    def logs(self) -> list[float]:
        """Every ``log10(tau)`` scanned, smallest first."""
        return sorted(self.points)

    def curve(self) -> tuple[list[float], list[float]]:
        """The two coordinates of the L curve, in the order of ``tau``."""
        points = [self.points[log] for log in self.logs]
        return [x for x, _ in points], [y for _, y in points]

    def column(self) -> list[float]:
        """The scanned quantity, in the order of ``tau``."""
        return [self.values[log] for log in self.logs]

    def measure(self, label: str) -> tuple[float, float]:
        """What the last unfolding came to, said aloud under ``label``."""
        x, y = self._target.lcurve()
        text = f"X={x:f} Y={y:f}"
        self._last = math.nan if self._value is None else self._value()
        if self._value is not None:
            text = f"y={self._last:f} {text}"
        self._report("Info", self.method, f"{label} {text}")
        return x, y

    def at(self, log_tau: float, label: str = "") -> tuple[float, float]:
        """Unfold at ``log_tau`` and keep the point."""
        self._target.unfold(10.0**log_tau)
        x, y = self.measure(f"{label}logtau={log_tau:f}")
        if not (math.isfinite(x) and math.isfinite(y)):
            self.fail(f"problem (missing regularisation?) X={x:f} Y={y:f}")
        self.points[log_tau], self.values[log_tau] = (x, y), self._last
        return x, y

    def down(self) -> tuple[float, float]:
        """Half a decade below the smallest ``tau`` yet."""
        return self.at(min(self.points) - STEP)

    def fail(self, message: str) -> None:
        """What cannot be scanned at all."""
        self._report("Fatal", self.method, message)

    def unregularised(self) -> tuple[float, float]:
        """The curve's limit at no regularisation, where every automatic scan starts."""
        self._target.unfold(0.0)
        freedom = self._target.freedom()
        if freedom <= 0:
            self._report("Error", self.method, f"too few input bins, NDF<=nullptr {freedom}")
        x, y = self.measure("logtau=-Infinity")
        if not math.isfinite(x):
            self.fail(f"problem (too few input bins?) X={x:f}")
        if not math.isfinite(y):
            self.fail(f"problem (missing regularisation?) Y={y:f}")
        return x, y

    def balanced(self) -> tuple[float, float]:
        """The first point: the ``tau`` that adds to the chi-squared three standard deviations."""
        allowed = self._target.chi2() + 3.0 * math.sqrt(self._target.freedom() + 1.0)
        return self.at(0.5 * (math.log10(allowed) - self._target.lcurve()[1]))

    def between(self, low: float, high: float, count: int) -> None:
        """The ends of a range that was given: the upper first, if there is more than one point."""
        if count > 1:
            self.at(math.log10(high))
        self.at(math.log10(low))


class Probe(NamedTuple):
    """A finished scan: what was scanned, which point was chosen, and the curvature's spline."""

    scan: Scan
    best: int
    curvature: Spline | None = None


def _given(low: float, high: float) -> bool:
    """Whether a range of ``tau`` was asked for, rather than left to be found."""
    return low > 0.0 and high > low


def _roots(slope: float, second: float, third: float) -> list[float]:
    """Where a cubic's derivative is zero, the root further from zero first."""
    if third == 0.0:
        return []
    half, product = -second / (3.0 * third), slope / (3.0 * third)
    discriminant = fmuladd(half, half, -product)
    if not discriminant >= 0.0:
        return []
    far = half + math.copysign(math.sqrt(discriminant), half if half > 0.0 else -1.0)
    return [far, product / far if far != 0.0 else 0.0]


def _skipped(count: int) -> int:
    """How many intervals at each end are not looked in: a spline's ends are its least certain."""
    return (count > 3) + (count > 6)


def _extremum(xs: Sequence[float], ys: Sequence[float], sign: float
              ) -> tuple[float, Spline | None]:  # fmt: skip
    """Where a spline through the points is greatest - least, for a negative ``sign``.

    One point, which is the curvature a scan of three has, is where it is, and has no spline.
    """
    if len(xs) < 2:
        return xs[0], None
    spline = Spline(CUBIC, xs, ys)
    skip = _skipped(len(xs))
    best, where = sign * ys[skip], xs[skip]
    for at in range(skip, len(xs) - 1 - skip):
        x, _, slope, second, third = spline.coefficients(at)
        inside = [x + root for root in _roots(slope, second, third) if 0.0 < root < xs[at + 1] - x]
        ends = [(sign * ys[at + 1], xs[at + 1]), (sign * ys[at], xs[at])]
        for height, position in ends + [(sign * spline.Eval(x), x) for x in inside]:
            if height > best:
                best, where = height, position
    return where, spline


def _curvature(logs: Sequence[float], xs: Sequence[float], ys: Sequence[float]
               ) -> tuple[list[float], list[float]]:  # fmt: skip
    """The L curve's curvature at the middle of each interval, from a spline for each axis."""
    across, along = Spline(CUBIC, logs, xs), Spline(CUBIC, logs, ys)
    middles, bends = [], []
    for at in range(len(logs) - 1):
        half = 0.5 * (logs[at + 1] - logs[at])
        dx, ddx = _derivatives(across.coefficients(at), half)
        dy, ddy = _derivatives(along.coefficients(at), half)
        middles.append(0.5 * (logs[at] + logs[at + 1]))
        bends.append(fmuladd(ddy, dx, -(dy * ddx)) / fmuladd(dx, dx, dy * dy) ** 1.5)
    return middles, bends


def _derivatives(knot: Sequence[float], step: float) -> tuple[float, float]:
    """A cubic's first and second derivatives, ``step`` past its knot."""
    _, _, b, c, d = knot
    slope = fmuladd(step, fmuladd(2.0, c, 3.0 * d * step), b)
    return slope, fmuladd(2.0, c, 6.0 * d * step)


def _longest_chord(scan: Scan) -> float:
    """The middle, in ``log10(tau)``, of the two neighbours furthest apart on the L curve."""
    logs = scan.logs
    furthest, middle = 0.0, logs[0]
    for low, high in pairwise(logs):
        (x0, y0), (x1, y1) = scan.points[low], scan.points[high]
        length = math.sqrt(fmuladd(x1 - x0, x1 - x0, (y1 - y0) * (y1 - y0)))
        if length >= furthest:
            furthest, middle = length, 0.5 * (low + high)
    return middle


def _find_lcurve_range(scan: Scan, count: int) -> None:
    """Step down from a balanced ``tau`` until the curve stops moving towards its limit."""
    x0, y0 = scan.unregularised()
    x, y = scan.balanced()
    if x < x0:
        # Rounding made the chi-squared fall with the regularisation: go on until it does not.
        while True:
            before, (x, _) = x, scan.down()
            if not (len(scan) < (count - 1) // 2 and x < before):
                return
    while len(scan) < count - 1 and (x - x0 > STILL or y - y0 > STILL or len(scan) < 2):
        x, y = scan.down()


def scan_lcurve(target: Unfolding, count: int, low: float, high: float, report: Report) -> Probe:
    """Scan ``count`` strengths and unfold at the corner of the L curve."""
    scan = Scan("ScanLcurve", target, report)
    if _given(low, high):
        scan.between(low, high, count)
    else:
        _find_lcurve_range(scan, count)
    while len(scan) < count - 1:
        scan.at(_longest_chord(scan))
    if len(scan) >= count:
        return Probe(scan, 0)
    corner, spline = _extremum(*_curvature(scan.logs, *scan.curve()), 1.0)
    scan.at(corner, "Result ")
    return Probe(scan, scan.logs.index(corner), spline)


def _find_tau_range(scan: Scan, count: int) -> None:
    """Step down from a balanced ``tau`` until neither axis of the L curve moves."""
    x0, y0 = scan.unregularised()
    x, y = scan.balanced()
    while len(scan) < count - 1 and (abs(x - x0) > STILL or abs(y - y0) > STILL):
        x, y = scan.down()


def _widest_gap(scan: Scan, count: int) -> float:
    """The middle of the widest interval, one far from the least value yet counting for more."""
    logs, values = scan.logs, scan.column()
    least = logs[values.index(min(values))]
    span = logs[-1] - logs[0]
    widest, middle = 0.0, 0.0
    for low, high in pairwise(logs):
        centre = 0.5 * (low + high)
        width = abs(low - high) + 0.25 * (centre - least) ** 2 / span / count
        if width > widest:
            widest, middle = width, centre
    return middle


def scan_tau(target: Unfolding, value: Callable[[], float], count: int, low: float, high: float,
             report: Report) -> Probe:  # fmt: skip
    """Scan ``count`` strengths and unfold where ``value`` - a correlation - is least."""
    scan = Scan("ScanTau", target, report, value)
    if _given(low, high):
        scan.between(low, high, count)
    else:
        _find_tau_range(scan, count)
    while len(scan) < count - 1:
        scan.at(_widest_gap(scan, count))
    least, _ = _extremum(scan.logs, scan.column(), -1.0)
    scan.at(least, "Result ")
    return Probe(scan, scan.logs.index(least))


class _Risk(NamedTuple):
    """One strength's unbiased risk, its two parts, and its place on the L curve."""

    risk: float
    freedom: float
    chi2: float
    x: float
    y: float


def _sparsest(taus: Sequence[float]) -> int:
    """The interval to halve: the widest in the logarithm, or the one that reaches to zero."""
    ratios = [
        (math.log(high / low), at) for at, (low, high) in enumerate(pairwise(taus)) if low > 0.0
    ]
    if not ratios:
        return 0
    widths = [width for width, _ in ratios]
    widest = max(widths)
    mean = sum(widths) / len(widths)
    spread = sum(width * width for width in widths) - mean * mean * len(widths)
    if widest <= 0.0 or spread < 0.5 * (widest - mean):
        return 0
    return ratios[widths.index(widest)][1]


def _halved(taus: Sequence[float]) -> float:
    """The strength that halves the sparsest interval, in the logarithm where there is one."""
    at = _sparsest(taus)
    if at == 0 and taus[0] <= 0.0:
        return taus[1] / 2.0
    return math.sqrt(taus[at] * taus[at + 1])


def _vertex(taus: Sequence[float], risks: Sequence[float], report: Report) -> float:
    """The vertex of the parabola through the least risk and its two neighbours."""
    inner = list(risks[1:-1])
    at = 1 + inner.index(min(inner))
    logarithmic = at != 1
    left, mid, right = (math.log10(t) if logarithmic else t for t in taus[at - 1 : at + 2])
    below, least, above = risks[at - 1 : at + 2]
    report("Info", "ScanSURE", f"minimum near: [{left:f},{mid:f},{right:f}] -> "
                               f"[{below:f},{least:f},{above:f}}}")  # fmt: skip
    rise, fall, ahead, behind = above - least, below - least, right - mid, left - mid
    bend = (rise * behind - fall * ahead) / (right - left)
    slope = (fall * ahead * ahead - rise * behind * behind) / (right - left)
    if bend < 0.0:
        found = mid - 0.5 * slope / bend
    else:
        found = mid + 0.5 * (ahead if rise < fall else behind)
    return float(10.0**found) if logarithmic else found


class RiskScan(NamedTuple):
    """The strengths above zero that were tried, what each came to, and the least of them."""

    log_taus: list[float]
    risks: list[_Risk]
    best: int


def _measured(target: Unfolding, tau: float, report: Report) -> _Risk:
    """Unfold at ``tau`` and say what its risk is."""
    target.unfold(tau)
    counted, freedom, chi2, (x, y) = (
        target.freedom(), target.parameters(), target.chi2(), target.lcurve()
    )  # fmt: skip
    found = _Risk(chi2 + 2.0 * freedom, freedom, chi2, x, y)
    if tau <= 0.0 and counted <= 0:
        report("Error", "ScanSURE", f"too few input bins, NDF<=nullptr {counted}")
    label = f"{math.log10(tau):f}" if tau > 0.0 else "-Infinity"
    report("Info", "ScanSURE", f"logtau={label} Chi2A={chi2:f} SURE={found.risk:f} "
                               f"DF={freedom:f} X={x:f} Y={y:f}")  # fmt: skip
    if tau <= 0.0 and not math.isfinite(x):
        report("Fatal", "ScanSURE", f"problem (too few input bins?) x={x:f}")
    if tau <= 0.0 and not math.isfinite(y):
        report("Fatal", "ScanSURE", f"problem (missing regularisation?) y={y:f}")
    return found


def _ends(low: float, high: float, largest: float) -> tuple[float, float]:
    """The two strengths a risk scan starts from: those given, or none and the largest useful."""
    if low >= 0.0 and high > low:
        return low, high
    return 0.0, largest if largest > low else low + 1.0


def _following(found: dict[float, _Risk], count: int, report: Report) -> float:
    """The next strength: the widest gap halved, and the last where the risk seems least."""
    taus = sorted(found)
    if len(found) < max(count - 1, 3):
        return _halved(taus)
    return _vertex(taus, [found[tau].risk for tau in taus], report)


def scan_sure(target: Unfolding, count: int, low: float, high: float, largest: float,
              report: Report) -> RiskScan:  # fmt: skip
    """Scan ``count`` strengths for the least of Stein's unbiased risk estimate.

    ``largest`` is the strength at which the least certain direction of the truth is all but
    fixed by the conditions, which is where the scan starts when no range is given.
    """
    found: dict[float, _Risk] = {}
    ends = _ends(low, high, largest)
    while len(found) < count:
        tau = ends[len(found)] if len(found) < 2 else _following(found, count, report)
        found[tau] = _measured(target, tau, report)
    return _ranked({tau: found[tau] for tau in sorted(found) if tau > 0.0})


def _ranked(found: dict[float, _Risk]) -> RiskScan:
    """The points of a scan in the order of their strengths, and which has the least risk."""
    risks = list(found.values())
    values = [each.risk for each in risks]
    best = values.index(min(values)) if values else -1
    return RiskScan([math.log10(tau) for tau in found], risks, best)
