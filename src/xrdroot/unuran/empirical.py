"""Random numbers like a sample: its values smoothed, or the histogram it was counted in."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence

import numpy as np
from pymaths.distributions import normal_quantile

from .setup import SetupError, Uniform, picked, summed

__all__ = ["Binned", "Interpolated", "Smoothed", "SmoothedRows", "window"]

#: The constant of a normal kernel, ``(1/(2 sqrt(pi)))**(1/5)``, and that of a sample taken to be
#: normal itself, ``(8 sqrt(pi)/3)**(1/5)``: their product with a width is the best window.
KERNEL, SAMPLE = 0.7763884, 1.3637439
#: The distance between a normal distribution's quartiles, in its standard deviations.
QUARTILES = 1.34


def window(values: Sequence[float]) -> float:
    """The kernel's width that is best for a normal sample (Silverman): by its deviation, or by
    the distance between its quartiles where that is less, as it is with a few far out."""
    ordered, count = sorted(values), len(values)
    if count < 2:
        raise SetupError("a sample to be smoothed needs two values or more")
    between = ordered[3 * count // 4] - ordered[count // 4]
    width = statistics.stdev(values)
    if between > 0.0:
        width = min(width, between / QUARTILES)
    return KERNEL * SAMPLE * width / float(count**0.2)


class Smoothed:
    """``empk``: a value of the sample, moved by a normal number times the window's width."""

    def __init__(
        self, values: Sequence[float], uniform: Uniform, *, smoothing: float = 1.0,
        corrected: bool = False,
    ) -> None:  # fmt: skip
        self._values, self._uniform = list(values), uniform
        self.window = smoothing * window(values)
        self._mean, self._shrunk = statistics.fmean(values), 1.0
        if corrected:  # the smoothed numbers deviate as the sample does, and not more
            spread = statistics.variance(values)
            self._shrunk = 1.0 / math.sqrt(1.0 + self.window**2 / spread)

    def __call__(self) -> float:
        value = self._values[int(self._uniform() * len(self._values))]
        moved = value + self.window * normal_quantile(self._uniform())
        return self._mean + (moved - self._mean) * self._shrunk


class SmoothedRows:
    """``vempk``: a row of a sample in several variables, moved by a normal one that varies
    with them as the sample does, times the window that is best for a normal sample."""

    def __init__(self, rows: Sequence[Sequence[float]], uniform: Uniform) -> None:
        self._rows, self._uniform = np.asarray(rows, dtype=np.float64), uniform
        count, dim = self._rows.shape
        if count < 2:
            raise SetupError("a sample to be smoothed needs two values or more")
        self.window = float(
            (4.0 / (dim + 2.0)) ** (1.0 / (dim + 4.0)) * count ** (-1.0 / (dim + 4.0))
        )
        try:
            varied = np.linalg.cholesky(np.atleast_2d(np.cov(self._rows, rowvar=False)))
        except np.linalg.LinAlgError:
            raise SetupError(
                "the covariance matrix of the sample is not positive definite"
            ) from None
        self._shape = varied * self.window

    def __call__(self) -> list[float]:
        row = self._rows[int(self._uniform() * len(self._rows))]
        normal = [normal_quantile(self._uniform()) for _ in row]
        return [float(x) for x in row + self._shape @ normal]


class Interpolated:
    """``empl``: between two neighbours of the ordered sample, every gap as likely."""

    def __init__(self, values: Sequence[float], uniform: Uniform) -> None:
        if len(values) < 2:
            raise SetupError("a sample to be joined by lines needs two values or more")
        self._values, self._uniform = sorted(values), uniform

    def __call__(self) -> float:
        at = self._uniform() * (len(self._values) - 1)
        low, high = self._values[int(at)], self._values[int(at) + 1]
        return low + (at - int(at)) * (high - low)


class Binned:
    """``hist``: a bin by its content, and evenly anywhere in it."""

    def __init__(
        self, contents: Sequence[float], low: float, high: float, uniform: Uniform
    ) -> None:
        if min(contents, default=-1.0) < 0.0 or not sum(contents) > 0.0:
            raise SetupError("a histogram to make numbers of needs contents, and none negative")
        self._contents, self._sums = list(contents), summed(contents)
        self._low, self._width, self._uniform = low, (high - low) / len(contents), uniform

    def __call__(self) -> float:
        part, into = picked(self._sums, self._uniform() * self._sums[-1])
        return self._low + (part + into / self._contents[part]) * self._width
