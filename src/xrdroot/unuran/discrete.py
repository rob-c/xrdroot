"""Random integers: from a table of probabilities, or from a function of any integer."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from .setup import SetupError, Uniform, picked, summed

__all__ = ["AliasTable", "GuideTable", "RejectionInversion", "probabilities"]

#: A probability function of the integers, its sum left open.
Mass = Callable[[int], float]

#: The probability left out at each end of a table of infinitely many, as a part of the whole.
NEGLIGIBLE = 1e-18


def probabilities(mass: Mass, mode: int, domain: tuple[int, float]) -> tuple[int, list[float]]:
    """The first integer and the probabilities from there, out from the mode to where nothing
    is left that a double's uniform number could reach."""
    low, high = domain
    values, first = [mass(mode)], mode
    while first > low and (before := mass(first - 1)) > NEGLIGIBLE * values[mode - first]:
        values.insert(0, before)
        first -= 1
    last = mode
    while last < high and (after := mass(last + 1)) > NEGLIGIBLE * values[
            mode - first]:  # fmt: skip
        values.append(after)
        last += 1
    return first, values


class GuideTable:
    """``dgt``: the integer a uniform number is the cumulative probability of."""

    def __init__(self, values: Sequence[float], uniform: Uniform, first: int = 0) -> None:
        _checked(values)
        self._uniform, self._first, self._sums = uniform, first, summed(values)

    def __call__(self) -> int:
        return self._first + picked(self._sums, self._uniform() * self._sums[-1])[0]


class AliasTable:
    """``dau``: as many strips as integers, all the same width, each shared by two of them."""

    def __init__(self, values: Sequence[float], uniform: Uniform, first: int = 0) -> None:
        _checked(values)
        self._uniform, self._first = uniform, first
        whole, count = sum(values), len(values)
        self._share = [value * count / whole for value in values]
        self._alias = list(range(count))
        self._shared()

    def _shared(self) -> None:
        """Fill every strip that its own integer does not from one that has more than a strip."""
        poor = [i for i, share in enumerate(self._share) if share < 1.0]
        rich = [i for i, share in enumerate(self._share) if share >= 1.0]
        while poor and rich:  # the last rich one fills a poor one's strip, and may be poor then
            one, giver = poor.pop(), rich[-1]
            self._alias[one] = giver
            self._share[giver] -= 1.0 - self._share[one]
            if self._share[giver] < 1.0:
                poor.append(rich.pop())

    def __call__(self) -> int:
        at = self._uniform() * len(self._share)
        strip = int(at)
        own = at - strip <= self._share[strip] or self._alias[strip] == strip
        return self._first + (strip if own else self._alias[strip])


def _checked(values: Sequence[float]) -> None:
    if not values or min(values) < 0.0 or not 0.0 < math.fsum(values) < math.inf:
        raise SetupError("the probabilities are none, or are not all non-negative numbers")


class _Side:
    """The bars on one side of the mode, at distances 1, 2, ... from it, under their hat.

    ``-1/sqrt(p)`` being concave, the straight line through two bars next to each other is over
    every other bar; taken back, ``1/(h + s*d)**2`` is a hat, and, being convex, has at least as
    much area over a bar's width as the bar is high. Near the mode the hat is cut off at the
    mode's height, to the end of a bar.
    """

    def __init__(self, bar: Callable[[int], float], top: float, far: float, out: int) -> None:
        self._bar, self._top = bar, top
        self._touched(far, out)
        self._height, self._slope, self._from = 1.0 / math.sqrt(top), 0.0, 0.0
        if self._far and 0.0 < (two := bar(self._at)) < top:
            self._slope = 1.0 / math.sqrt(two) - 1.0 / math.sqrt(bar(self._at - 1))
            self._height = 1.0 / math.sqrt(two) - self._slope * self._at  # at the mode itself
            self._from = (1.0 / math.sqrt(top) - self._height) / self._slope
        elif math.isinf(self._far):
            raise SetupError("the probabilities do not fall off from the mode")
        far = self._far
        self.flat = float(min(far, max(0, math.floor(self._from)) if self._slope else far))
        self._start, self._end = self._hat(self.flat + 0.5), self._hat(far + 0.5)
        self.area = self.flat * top + (self._end - self._start if far > self.flat else 0.0)

    def _touched(self, far: float, out: int) -> None:
        """Find the further of the two bars the hat touches, ``out`` steps from the mode if that
        one is lower than the mode and not nothing - and how far there are bars at all, where
        the ones as high as the mode end at once."""
        self._far, self._at = far, int(min(far, max(out, 1)))
        while self._at > 1 and not self._bar(self._at) > 0.0:
            self._at //= 2
        if not self._bar(self._at) > 0.0:
            self._far = 0
        while self._bar(self._at) >= self._top and self._at < min(self._far, 2.0**40):
            nothing = self._further(int(min(self._far, 2 * self._at)))
            if nothing == self._at + 1:
                self._far = self._at

    def _further(self, there: int) -> int:
        """Go on to ``there`` if it has a bar, else to the last one before it that is as high as
        the mode or the first found lower; the nearest place known to have none, if any."""
        if self._bar(there) > 0.0:
            self._at = there
            return 0
        while there - self._at > 1 and self._bar(self._at) >= self._top:
            middle = (self._at + there) // 2
            if self._bar(middle) > 0.0:
                self._at = middle
            else:
                there = middle
        return there if self._bar(self._at) >= self._top else 0

    def _hat(self, d: float) -> float:
        """The integral of the hat up to a distance, less one that is the same for all."""
        if not self._slope:
            return 0.0
        return -1.0 / (self._slope * (self._height + self._slope * d))

    def __call__(self, into: float) -> int | None:
        """The distance of the bar that a part of the hat's area is in, or ``None`` beside it."""
        flat = self.flat * self._top
        if into < flat:
            step, beside = divmod(into, self._top)
            return int(step) + 1 if beside <= self._bar(int(step) + 1) else None
        at = self._start + into - flat
        d = round((-1.0 / (self._slope * at) - self._height) / self._slope)
        return d if self._hat(d + 0.5) - at <= self._bar(d) else None


class RejectionInversion:
    """``dari``: a hat over the bars of a probability function, inverted; what falls beside the
    bar of its integer is rejected. It needs the mode, and ``-1/sqrt(p)`` concave.

    ``whole`` is the sum of the probabilities, or nearly: the hat touches the bars where that
    makes it closest, two thirds of the way out that bars of the mode's height would reach.
    """

    def __init__(
        self, mass: Mass, uniform: Uniform, mode: int, domain: tuple[int, float],
        whole: float = 1.0,
    ) -> None:  # fmt: skip
        self._uniform, self._mode = uniform, mode
        self._top = top = mass(mode)
        if not top > 0.0:
            raise SetupError("the probability of the mode is zero")
        out = 1 + int(0.664 * whole / top)
        low, high = domain
        self._sides = [
            (way, _Side(lambda d, way=way: mass(mode + way * d), top, far, out))  # type: ignore[misc]
            for way, far in ((1, high - mode), (-1, mode - low)) if far > 0
        ]  # fmt: skip
        self._sums = summed([top, *(side.area for _, side in self._sides)])

    def __call__(self) -> int:
        """An integer of the distribution."""
        while True:
            part, into = picked(self._sums, self._uniform() * self._sums[-1])
            if part == 0:
                return self._mode
            way, side = self._sides[part - 1]
            if (d := side(into)) is not None:
                return self._mode + way * d
