"""Random numbers by inversion: where a cumulative distribution is a uniform number."""

from __future__ import annotations

import math

from .setup import Density, SetupError, Uniform

__all__ = ["Inverse"]


class Inverse:
    """``hinv`` and ``ninv``: UNU.RAN tabulates the inverse or searches for it; it is searched
    for here, down to neighbouring doubles, so the numbers are as exact as the function."""

    def __init__(self, cdf: Density, uniform: Uniform, *, domain: tuple[float, float]) -> None:
        self._cdf, self._uniform, self._domain = cdf, uniform, domain
        self._low = 0.0 if math.isinf(domain[0]) else cdf(domain[0])
        self._high = 1.0 if math.isinf(domain[1]) else cdf(domain[1])
        if not self._high > self._low:
            raise SetupError("the cumulative distribution does not rise over its domain")

    def __call__(self) -> float:
        wanted = self._low + self._uniform() * (self._high - self._low)
        low, high = self._bracketed(wanted)
        while low < (middle := 0.5 * (low + high)) < high:
            low, high = (middle, high) if self._cdf(middle) < wanted else (low, middle)
        return high

    def _bracketed(self, wanted: float) -> tuple[float, float]:
        """Two places the wanted one is between: the ends of the domain, or where an endless one
        is far enough out from nought, in steps that double."""
        first, last = self._domain
        low = min(0.0, last) if math.isinf(first) else first
        high = max(0.0, first) if math.isinf(last) else last
        step = 1.0
        while low > first and self._cdf(low) >= wanted:
            low, step = low - step, 2.0 * step
        step = 1.0
        while high < last and self._cdf(high) < wanted:
            high, step = high + step, 2.0 * step
        return low, high
