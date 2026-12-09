"""The plot's axis maths: tick values, their labels, and the map between data and pixels.

A picture of a histogram is mostly arithmetic - a round step between ticks, enough decimals
on each label, a value to a pixel and a pixel back to a value - and none of it needs a
toolkit. Keeping it here, as plain functions over floats, is what lets the same numbers give
the same picture in the Qt window and in a browser page, and lets them be tested without
either: a drag that selects ``4.95`` to ``5.05`` is checkable as an interval, not as pixels.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from .plotdata import PlotData

__all__ = ["Scale", "label", "log_ticks", "nice_ticks", "tick_step", "y_range"]

#: How far a tick may fall outside the range and still count as inside it, in steps: a tick
#: at exactly the top of the axis is in, and one a float rounding below it is in too.
TOLERANCE = 1e-9

#: The steps an axis is built from, as multiples of a power of ten. Nothing else reads as
#: round to a person counting gridlines.
STEPS = (1.0, 2.0, 5.0)

#: Where a label stops being readable as plain decimals: a value this large or larger gets an
#: exponent, and so does a value below the other end - "1e+06" is shorter than "1000000" and
#: "0.00001" is a row of zeros nobody counts.
SCIENTIFIC_HIGH = 1e5
SCIENTIFIC_LOW = 1e-3

#: Where a log scale puts a value it cannot place at all. A zero bin has no logarithm, and a
#: bar sitting on the axis floor reads as the empty bin it is; anything this small is below
#: every axis a plot builds, so the clamp in :meth:`Scale.to_pixel` always catches it.
FLOOR = 1e-300


def nice_ticks(low: float, high: float, target: int = 6) -> list[float]:
    """Round tick values covering ``[low, high]``, about ``target`` of them.

    The step is 1, 2 or 5 times a power of ten - the only spacings a reader can do sums
    between without counting on their fingers - and the ticks are the multiples of it that
    fall inside the range, so the ends of the axis are covered rather than reached exactly.
    A degenerate range is widened around its one value: an axis still needs two ends.
    """
    start, end = _widened(low, high)
    step = _step(start, end, target)
    first = math.ceil(start / step - TOLERANCE)
    count = math.floor(end / step + TOLERANCE) - first + 1
    return [_snapped((first + index) * step, step) for index in range(count)]


def tick_step(low: float, high: float, target: int = 6) -> float:
    """The step :func:`nice_ticks` uses across this range: what its labels need decimals for."""
    start, end = _widened(low, high)
    return _step(start, end, target)


def _widened(low: float, high: float) -> tuple[float, float]:
    """The range the right way round, and a single value turned into one worth an axis."""
    start, end = (high, low) if high < low else (low, high)
    if end > start:
        return start, end
    padding = abs(start) / 2.0 or 0.5
    return start - padding, end + padding


def _step(start: float, end: float, target: int) -> float:
    """The smallest 1, 2 or 5 times a power of ten that is at least the span over ``target``."""
    rough = (end - start) / max(target, 1)
    decade = 10.0 ** math.floor(math.log10(rough))
    mantissa = rough / decade
    return decade * min(factor for factor in (*STEPS, 10.0) if factor >= mantissa)


def _snapped(value: float, step: float) -> float:
    """``value`` rounded to where its own step puts it: ``0.30000000000000004`` is ``0.3``."""
    return round(value, max(0, -math.floor(math.log10(step))))


def log_ticks(low: float, high: float) -> list[float]:
    """Decade tick values for a logarithmic axis, with 2 and 5 between them when it is short.

    A log axis more than three decades tall only has room for the decades; a shorter one is
    unreadable without the in-between ticks, and those are the two a reader estimates with.
    A range that is not entirely positive has no decades at all, so it gets no ticks: the
    scale clamps what it cannot place and the axis is drawn without them.
    """
    start, end = _widened(low, high)
    if start <= 0.0:
        return []
    first = math.floor(math.log10(start) + TOLERANCE)
    last = math.ceil(math.log10(end) - TOLERANCE)
    decades = [10.0 ** power for power in range(first, last + 1)]
    between = [mantissa * 10.0 ** power for power in range(first, last) for mantissa in (2.0, 5.0)]
    ticks = decades if last - first >= 3 else sorted(decades + between)
    return [tick for tick in ticks if start <= tick <= end]


def label(value: float, step: float) -> str:
    """A tick's text: the decimals its step needs, never ``-0``, an exponent at the extremes.

    ``step`` says how fine the axis is, so it is the step and not the value that decides how
    many decimals are shown: an axis stepping by 0.5 labels ``1.0`` and ``1.5``, and one
    stepping by 2 labels ``4`` and ``6``. Showing fewer decimals than the step needs would
    put two different ticks on the same text.
    """
    spaces = abs(step) or 1.0
    if value == 0.0:
        return "0"
    extreme = abs(value) < SCIENTIFIC_LOW or abs(value) >= SCIENTIFIC_HIGH
    written = _scientific(value, spaces) if extreme else f"{value:.{_places(spaces)}f}"
    return written[1:] if written.startswith("-") and float(written) == 0.0 else written


def _places(step: float) -> int:
    """How many decimals a fixed-point tick with this step needs: 0.2 needs one, 2 none."""
    return -math.floor(math.log10(step)) if step < 1.0 else 0


def _scientific(value: float, step: float) -> str:
    """``value`` with an exponent, its mantissa no finer than the step: ``1e+06``, ``2.5e-05``."""
    exponent = math.floor(math.log10(abs(value)))
    places = max(0, exponent - math.floor(math.log10(step)))
    mantissa, _separator, power = f"{value:.{places}e}".partition("e")
    return f"{mantissa.rstrip('0').rstrip('.')}e{power}"


class Scale:
    """One axis: where each data value is drawn, and which value a pixel is.

    The two ends are given in data units and in pixels, so a vertical axis simply passes its
    bottom as ``pixel_low`` and its top as ``pixel_high`` and comes out upside down, which is
    how a plot is drawn. The pair of methods are exact inverses, because a drag that selects a
    range and a hover that names the bin under the mouse must agree about where a value is.
    """

    def __init__(self, data_low: float, data_high: float, pixel_low: float, pixel_high: float,
                 log: bool = False) -> None:  # fmt: skip
        self.log = bool(log)
        self.data_low = float(data_low)
        self.data_high = float(data_high)
        self.pixel_low = float(pixel_low)
        self.pixel_high = float(pixel_high)
        self._low = self._placed(self.data_low)
        self._high = self._placed(self.data_high)
        self._span = self._high - self._low or 1.0
        self._slope = (self.pixel_high - self.pixel_low) / self._span

    def _placed(self, value: float) -> float:
        """Where a data value sits along the scale: its logarithm on a log axis, else itself."""
        return math.log10(max(value, FLOOR)) if self.log else value

    def _unplaced(self, place: float) -> float:
        """The data value at a place along the scale: the inverse of :meth:`_placed`."""
        return 10.0 ** place if self.log else place

    def to_pixel(self, value: float) -> float:
        """Where ``value`` is drawn; on a log axis one it cannot place lands on the floor."""
        place = self._placed(float(value))
        offset = max(place, self._low) if self.log else place
        return self.pixel_low + (offset - self._low) * self._slope

    def to_data(self, pixel: float) -> float:
        """The data value at ``pixel``: the exact inverse of :meth:`to_pixel`."""
        return self._unplaced(self._low + (float(pixel) - self.pixel_low) / self._slope)


def y_range(plot: PlotData) -> tuple[float, float]:
    """The vertical span to draw ``plot`` in, from the heights it holds.

    A linear axis starts at zero and leaves a tenth of the tallest bar above it, so the top
    of the picture is not a line the data touches; a standalone graph reaching below zero
    keeps its negative span with a tenth's margin either side. A log axis cannot start at zero,
    so it starts at half the smallest positive content - a bar half the height of the shortest
    one still reads - and reaches twice the tallest, which is the same tenth of the picture's
    height said as a factor. With nothing to draw, or nothing with a height, the span is the
    unit interval every empty plot is drawn in.
    """
    if not plot.bars and plot.curves and not plot.log_y:
        span = _curve_span(plot.curves)
        if span is not None and span[0] < 0.0:
            margin = (span[1] - span[0]) * 0.1 or 1.0
            return (span[0] - margin, span[1] + margin)
    top = max(_bar_heights(plot) + _curve_heights(plot), default=0.0)
    if top <= 0.0:
        return (0.0, 1.0)
    if not plot.log_y:
        return (0.0, top * 1.1)
    lowest = min(_positive_heights(plot), default=0.0)
    return (lowest / 2.0 if lowest > 0.0 else top / 100.0, top * 2.0)


def _curve_bounds(curve: Any) -> tuple[list[float], list[float]]:
    """Finite lower and upper y positions for a curve, including error bars when present."""
    if curve.errors is None:
        finite = _finite(curve.y)
        return finite, finite
    low_err, high_err = curve.errors[1]
    return _finite(curve.y - low_err), _finite(curve.y + high_err)


def _curve_span(curves: Iterable[Any]) -> tuple[float, float] | None:
    """Overall vertical extent across ``curves``, or ``None`` when none has finite points."""
    lows: list[float] = []
    highs: list[float] = []
    for curve in curves:
        low, high = _curve_bounds(curve)
        lows.extend(low)
        highs.extend(high)
    return (min(lows), max(highs)) if lows else None


def _bar_heights(plot: PlotData) -> list[float]:
    """The top of each set of bars: its tallest bin with the error bar drawn through it."""
    return [max(_finite(value + error for value, error in
                        zip(bars.values, bars.errors, strict=False)), default=0.0)
            for bars in plot.bars]  # fmt: skip


def _curve_heights(plot: PlotData) -> list[float]:
    """The highest point of each function or graph drawn over the plot."""
    return [max(_curve_bounds(curve)[1], default=0.0) for curve in plot.curves]


def _positive_heights(plot: PlotData) -> list[float]:
    """Everything drawn that is above zero: what a logarithmic axis has to start under."""
    counted = [float(value) for bars in plot.bars for value in bars.values]
    drawn = [float(value) for curve in plot.curves for value in curve.y]
    return [value for value in _finite(counted + drawn) if value > 0.0]


def _finite(values: Iterable[float]) -> list[float]:
    """Those of ``values`` that can be drawn: what is not a number has no height and no floor."""
    return [float(value) for value in values if math.isfinite(float(value))]
