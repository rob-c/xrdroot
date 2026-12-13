"""Transformed density rejection: numbers from between the tangents and the secants of ``T(f)``.

Where ``T(f)`` is concave - ``T`` being ``log``, or ``-1/sqrt`` that more densities allow - its
tangents lie above it and its secants below. Transformed back they are a hat over the density
and a squeeze under it, both with integrals that are inverted in closed form.
"""

from __future__ import annotations

import itertools
import math
from typing import NamedTuple

from .setup import LEAST, Density, SetupError, Uniform, derivative_of, picked, starts, summed

__all__ = ["Tangents"]

#: How far over its secant, as a part of itself, a point of ``T(f)`` may fall under a tangent
#: before the density is said not to be concave: what its numerical slopes can be out by.
SLACK = 1e-5

#: The least a density may be where a tangent is drawn, as a part of its highest.
SEEN = 1e-16


class _Line(NamedTuple):
    """A straight line ``height + slope*(x - at)``, in the transformed scale."""

    at: float
    height: float
    slope: float

    def __call__(self, x: float) -> float:
        return self.height + self.slope * (x - self.at)


class _Root:
    """``T(f) = -1/sqrt(f)``, whose inverse is ``1/t**2``."""

    @staticmethod
    def forward(f: float, slope: float) -> tuple[float, float]:
        return -1.0 / math.sqrt(f), 0.5 * slope / (f * math.sqrt(f))

    @staticmethod
    def back(t: float) -> float:
        return 1.0 / (t * t) if t < 0.0 else math.inf

    @staticmethod
    def area(line: _Line, x: float) -> float:
        """The integral of the line transformed back, from where it was drawn to ``x``."""
        if math.isinf(x):
            return 1.0 / (line.height * line.slope)
        return (x - line.at) / (line.height * line(x))

    @staticmethod
    def inverse(line: _Line, area: float) -> float:
        """Where that integral is ``area``."""
        square = line.height * line.height
        return line.at + area * square / (1.0 - area * line.height * line.slope)


class _Log:
    """``T(f) = log(f)``, whose inverse is ``exp(t)``."""

    @staticmethod
    def forward(f: float, slope: float) -> tuple[float, float]:
        return math.log(f), slope / f

    back = staticmethod(math.exp)

    @staticmethod
    def area(line: _Line, x: float) -> float:
        if math.isinf(x):
            return -math.exp(line.height) / line.slope
        if line.slope == 0.0:
            return math.exp(line.height) * (x - line.at)
        return math.exp(line.height) * math.expm1(line.slope * (x - line.at)) / line.slope

    @staticmethod
    def inverse(line: _Line, area: float) -> float:
        part = area / math.exp(line.height)
        return line.at + (math.log1p(part * line.slope) / line.slope if line.slope else part)


#: The transformations, by UNU.RAN's number ``c`` for each.
TRANSFORMATIONS: dict[float, type[_Root] | type[_Log]] = {-0.5: _Root, 0.0: _Log}


class _Piece(NamedTuple):
    """The hat from where one tangent is drawn to where it meets the next, and the squeeze."""

    line: _Line
    end: float
    area: float
    secant: _Line | None


class Tangents:
    """``tdr``: a generator for a density that is concave when it is transformed."""

    def __init__(
        self, density: Density, uniform: Uniform, *, domain: tuple[float, float],
        center: float = 0.0, slope: Density | None = None, c: float = -0.5,
        ratio: float = 0.99, most: int = 100,
    ) -> None:  # fmt: skip
        if c not in TRANSFORMATIONS:
            raise SetupError(f"tdr has the transformations c = -0.5 and c = 0, and not c = {c:g}")
        self._density, self._uniform, self._domain = density, uniform, domain
        self._by, self._slope = TRANSFORMATIONS[c], slope or derivative_of(density)
        lines = [line for x in starts(domain, center) if (line := self._line(x)) is not None]
        if not lines:
            raise SetupError("the density is zero wherever the set-up looked for it")
        self._refined(lines, ratio, most)

    def _line(self, x: float) -> _Line | None:
        """The tangent of the transformed density at ``x``, or none where the density is zero."""
        f = self._density(x)
        if not LEAST < f < math.inf:
            return None
        return _Line(x, *self._by.forward(f, self._slope(x)))

    def _refined(self, lines: list[_Line], ratio: float, most: int) -> None:
        """Add tangents where the hat is furthest over the squeeze, until it is close enough."""
        more = lines
        while more:
            lines = self._seen(lines)
            self._built(lines)
            if self.squeeze >= ratio * self.area or len(lines) >= most:
                break
            gap = (self.area - self.squeeze) / len(lines)
            more = [line for x in self._wide(lines, gap) if (line := self._line(x)) is not None]
            lines = sorted({line.at: line for line in (*lines, *more)}.values())
        if math.isinf(self.area):
            raise SetupError("the hat over the density has no finite area")

    def _seen(self, lines: list[_Line]) -> list[_Line]:
        """The tangents where the density is not next to nothing beside its highest: a secant
        between two heights as far apart as that is rounded to no height at all."""
        most = max(self._by.back(line.height) for line in lines)
        return [line for line in lines if self._by.back(line.height) >= SEEN * most]

    def _wide(self, lines: list[_Line], gap: float) -> list[float]:
        """A point between each two tangents whose hat and squeeze are at least ``gap`` apart,
        and one beyond the last where the hat's tail is."""
        low, high = self._domain
        ends = [(low, lines[0].at), *((a.at, b.at) for a, b in itertools.pairwise(lines)),
                (lines[-1].at, high)]  # fmt: skip
        return [_between(*end) for end, lost in zip(ends, self._gaps, strict=True) if lost >= gap]

    def _built(self, lines: list[_Line]) -> None:
        """The pieces of the hat, and the areas under it and under the squeeze."""
        low, high = self._domain
        pieces = [self._tail(lines[0], low)]
        self._gaps, self.squeeze = [pieces[0].area], 0.0
        for left, right in itertools.pairwise(lines):
            inner, under = self._inner(left, right)
            pieces += inner
            self._gaps.append(sum(piece.area for piece in inner) - under)
            self.squeeze += under
        pieces.append(self._tail(lines[-1], high))
        self._gaps.append(pieces[-1].area)
        self._pieces, self._sums = pieces, summed([piece.area for piece in pieces])
        self.area = self._sums[-1]

    def _tail(self, line: _Line, end: float) -> _Piece:
        """The hat beyond the first or the last tangent drawn."""
        if math.isinf(end) and not line.slope * end < 0.0:  # level, or rising to an endless end
            return _Piece(line, end, math.inf, None)
        return _Piece(line, end, self._under(line, end), None)

    def _under(self, line: _Line, end: float) -> float:
        """The area under a tangent transformed back, from where it is drawn to ``end`` -
        infinite where it gets to nought, which is what ``-1/sqrt`` takes infinity to."""
        if self._by is _Root and math.isfinite(end) and line(end) >= 0.0:
            return math.inf
        return abs(self._by.area(line, end))

    def _inner(self, left: _Line, right: _Line) -> tuple[list[_Piece], float]:
        """The hat between two tangents, up to where they meet, and the squeeze's area."""
        secant = _Line(left.at, left.height,
                       (right.height - left.height) / (right.at - left.at))  # fmt: skip
        slack = SLACK * (abs(secant.slope) + abs(left.slope) + abs(right.slope))
        if left.slope < secant.slope - slack or right.slope > secant.slope + slack:
            raise SetupError("the density is not concave when it is transformed")
        turn = left.slope - right.slope
        meet = 0.5 * (left.at + right.at)
        if turn > slack:
            meet = left.at + (right(left.at) - left.height) / turn
            meet = min(max(meet, left.at), right.at)
        halves = [_Piece(line, meet, self._under(line, meet), secant)
                  for line in (left, right)]  # fmt: skip
        return halves, abs(self._by.area(secant, right.at))

    def __call__(self) -> float:
        """A number: one under the hat, kept if it is under the density too."""
        while True:
            part, into = picked(self._sums, self._uniform() * self.area)
            piece = self._pieces[part]
            x = self._by.inverse(piece.line, math.copysign(into, piece.end - piece.line.at))
            height = self._uniform() * self._by.back(piece.line(x))
            if piece.secant is not None and height <= self._by.back(piece.secant(x)):
                return x
            if height <= self._density(x):
                return x

    @property
    def intervals(self) -> int:
        """How many intervals the tangents part the domain into."""
        return len(self._gaps)


def _between(a: float, b: float) -> float:
    """The point half the angle between two, as :func:`~.setup.starts` spreads them."""
    return math.tan(0.5 * (math.atan(a) + math.atan(b)))
