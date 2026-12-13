"""The path of a charged particle: a helix stepped through a magnetic field, out to a cylinder.

The step is an angle of the helix, small enough that the line drawn strays no further from the
helix than asked and that no step is too long. The field is asked for again at each point unless
it is the same everywhere, so a track bends one way inside a solenoid and the other way outside.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from . import rungekutta
from .algebra import Vector, added, crossed, dot, length, minus, single, times, unit
from .rungekutta import Flight
from .trans import from_to

__all__ = ["Field", "Limits", "Propagator", "Stepper", "outside"]

#: The field at a place.
Field = Callable[[Vector], Vector]

#: The curvature of one unit of charge and momentum in one of field, in centimetres.
CURVATURE = 0.299792458e-2

#: The least curvature, and the least square of a transverse momentum, that make a helix.
LEAST_CURVATURE, LEAST_PT_SQUARED = 1e-5, 1e-20

#: The momentum along the field below which a track is taken to get nowhere along it, and how
#: near a track has to pass a point to have gone through it.
LEAST_LENGTHWISE, NEAR = 1e-5, 1e-3


#: How long a Runge-Kutta step is until one has been measured.
FIRST_STEP = 20.0


@dataclass
class Limits:
    """How far a track is followed, and how finely it is drawn."""

    radius: float = 350.0
    depth: float = 450.0
    points: int = 4096
    orbits: float = 0.5
    angle: float = 45.0
    step: float = 20.0
    delta: float = 0.1
    runge_kutta: bool = False


def outside(point: Vector, limits: Limits) -> bool:
    """Is ``point`` past the cylinder tracks are followed to?"""
    flat = point[0] * point[0] + point[1] * point[1]
    return abs(point[2]) > limits.depth or flat > limits.radius * limits.radius


def _turn(radius: float, steepness: float, limits: Limits, exact: bool) -> float:
    """The angle of a step around a circle: one whose chord strays as little from the circle,
    and whose path is as short, as the limits say - or, when ``exact``, is that long."""
    turn = math.radians(limits.angle)
    if radius > limits.delta:
        turn = min(turn, 2.0 * math.acos(1.0 - limits.delta / radius))
    step = radius * turn * steepness
    return turn * limits.step / step if step > limits.step or exact else turn


@dataclass
class Stepper:
    """The helix at a point: its frame - along the field, along the transverse momentum, and
    across both - and, from when it was last measured, its radius, how far it goes along the
    field for each unit it goes round, and the angle of one step."""

    along: Vector = (0.0, 0.0, 0.0)
    forward: Vector = (0.0, 0.0, 0.0)
    across: Vector = (0.0, 0.0, 0.0)
    lengthwise: float = 0.0
    transverse: float = 0.0
    radius: float = 0.0
    turn: float = 0.0
    slope: float = 1.0
    curved: bool = False
    met: Vector = (0.0, 0.0, 0.0)
    step: float = FIRST_STEP

    def aim(self, p: Vector, b: Vector, charge: int) -> None:
        """Take the frame from the momentum and the field."""
        self.along, self.met = unit(b), b
        self.lengthwise = dot(p, self.along)
        flat = minus(p, times(self.along, self.lengthwise))
        self.transverse = length(flat)
        self.forward = unit(flat)
        self.across = times(crossed(self.along, self.forward), 1.0 if charge < 0 else -1.0)

    def measure(self, b: Vector, charge: int, limits: Limits, exact: bool) -> None:
        """Work out the radius and the angle of a step - or find the path all but straight."""
        curvature = CURVATURE * length(b) * abs(charge)
        self.curved = curvature > LEAST_CURVATURE and self.transverse**2 > LEAST_PT_SQUARED
        if not self.curved:
            return
        self.radius = self.transverse / curvature
        self.slope = self.lengthwise / self.transverse
        self.turn = _turn(self.radius, math.hypot(1.0, self.slope), limits, exact)

    def stride(self, p: Vector, charge: int, limits: Limits, exact: bool) -> None:
        """How long a Runge-Kutta step is: an arc of the circle the whole momentum would go
        round, going as far along the field for each unit around it as the last helix did -
        as far as around, where there was none."""
        self.curved = charge != 0
        curvature = CURVATURE * length(self.met) * abs(charge)
        self.step = limits.step
        if curvature > LEAST_CURVATURE:
            radius = length(p) / curvature
            steepness = math.hypot(1.0, self.slope)
            self.step = radius * _turn(radius, steepness, limits, exact) * steepness

    def advance(self, v: Vector, p: Vector, step: float) -> tuple[Vector, Vector]:
        """The place and the momentum a step on; ``step`` is how long it is on a straight path."""
        if not self.curved:
            return added(v, times(p, step / length(p))), p
        s, c = math.sin(self.turn), math.cos(self.turn)
        moved = added(times(self.forward, self.radius * s),
                      times(self.across, self.radius * (1 - c)))  # fmt: skip
        moved = added(moved, times(self.along, self.radius * self.turn * self.slope))
        turned = added(times(self.forward, self.transverse * c),
                       times(self.across, self.transverse * s))  # fmt: skip
        return added(v, moved), added(times(self.along, self.lengthwise), turned)


class _Last(NamedTuple):
    """The last step towards a target: the first point made on the way, where the step is from
    and to, how far it had been, what share of the step was left, and whether it got outside."""

    first: int
    v: Vector
    p: Vector
    ahead: Vector
    gone: float
    share: float
    lost: bool = False


def _along(start: Vector, way: Vector, v: Vector) -> float:
    """What share of the piece of a line from ``start`` as far as ``way`` is beside ``v``."""
    return dot(way, minus(v, start)) / dot(way, way)


def _nearest(start: Vector, way: Vector, v: Vector) -> Vector:
    """The point nearest ``v`` of such a piece."""
    return added(start, times(way, _share_of(_along(start, way, v))))


def _between(start: Vector, way: Vector, v: Vector, p: Vector) -> Vector:
    """The point of a piece of a line nearest the straight line from ``v`` along ``p``."""
    apart, a, b, c = minus(start, v), dot(way, way), dot(way, p), dot(p, p)
    beside = a * c - b * b
    part = (b * dot(p, apart) - c * dot(way, apart)) / beside if beside else 0.0
    return added(start, times(way, _share_of(part)))


def _share_of(part: float) -> float:
    """A share of the whole: no less than none of it and no more than all of it."""
    return min(1.0, max(0.0, part))


@dataclass
class Propagator:
    """One track being followed: where it is, and the points it has gone through."""

    magnet: Field
    constant: bool
    limits: Limits
    charge: int
    place: Vector
    points: list[Vector] = field(default_factory=list)
    stepper: Stepper = field(default_factory=Stepper)
    turned: float = 0.0
    gone: float = 0.0
    lengths: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._arrive(self.place)

    def _update(self, v: Vector, p: Vector, full: bool = False, exact: bool = False) -> None:
        b = self.magnet(v)
        self.stepper.aim(p, b, self.charge)
        if self.limits.runge_kutta:
            if full:
                self.stepper.stride(p, self.charge, self.limits, exact)
        elif full or not self.constant:
            self.stepper.measure(b, self.charge, self.limits, exact)

    def _step(self, v: Vector, p: Vector) -> tuple[Vector, Vector]:
        if self.limits.runge_kutta and self.charge:
            return self._runge_kutta(v, p)
        self.turned += self.stepper.turn if self.stepper.curved else 0.0
        return self.stepper.advance(v, p, self.limits.step)

    def _runge_kutta(self, v: Vector, p: Vector) -> tuple[Vector, Vector]:
        """A step through a field that changes, of the length a step may have."""
        size = length(p)
        flight = Flight(self.magnet, v, times(p, 1 / size), self.stepper.met,
                        -rungekutta.CURVATURE * self.charge / size)  # fmt: skip
        flight.step(self.stepper.step)
        self.stepper.met = flight.field
        self.turned += flight.turned
        return flight.place, times(flight.way, size)

    def to_bounds(self, p: Vector) -> Vector:
        """Follow the track until it leaves the cylinder or has gone round often enough: the
        momentum it last had inside."""
        self._update(self.place, p, full=True)
        if self.stepper.curved:
            return self._loop(p)
        self._line(p)
        return p

    def _loop(self, p: Vector) -> Vector:
        v, most = self.place, self.limits.orbits * 2 * math.pi
        while self.turned < most and len(self.points) < self.limits.points:
            ahead, momentum = self._step(v, p)
            if outside(ahead, self.limits):
                self._arrive(self._cut(v, ahead))
                return p
            v, p = ahead, momentum
            self._update(v, p)
            self._keep(v, 0.0)
        return p

    def _cut(self, v: Vector, ahead: Vector) -> Vector:
        """Where the step from ``v`` to ``ahead`` leaves the cylinder."""
        near, far = math.hypot(v[0], v[1]), math.hypot(ahead[0], ahead[1])
        if far > self.limits.radius:
            part = (self.limits.radius - near) / (far - near)
        else:
            part = (self.limits.depth - abs(v[2])) / abs(ahead[2] - v[2])
        return added(v, times(minus(ahead, v), part))

    def _line(self, p: Vector) -> None:
        """Go straight to the end or the side of the cylinder, whichever is nearer."""
        v, limits = self.place, self.limits
        time = (math.copysign(limits.depth, p[2]) - v[2]) / p[2] if p[2] else 0.0
        a, b = p[0] * p[0] + p[1] * p[1], 2.0 * (v[0] * p[0] + v[1] * p[1])
        c = v[0] * v[0] + v[1] * v[1] - limits.radius * limits.radius
        if a and (d := b * b - 4.0 * a * c) >= 0:
            side = (-b + math.sqrt(d)) / (2.0 * a)
            time = min(side, time) if p[2] else side
        self._arrive(added(v, times(p, time)))

    def _arrive(self, v: Vector) -> None:
        self.place = v
        self._keep(v, 0.0)

    def _keep(self, v: Vector, gone: float) -> None:
        """Draw the track through ``v``, so far from where it was last sure of its place."""
        self.points.append(v)
        self.lengths.append(gone)

    def to_vertex(self, target: Vector, p: Vector) -> tuple[Vector, bool]:
        """Follow the track to where it passes ``target``, turning it there to end on it: the
        momentum it then has, and whether it got there before it left the cylinder."""
        self._update(self.place, p, full=True)
        if not self.stepper.curved:
            self._arrive(target)
            return p, True
        last = self._until(p, lambda v, _: self._left(target, v))
        return self._ended(last, target, last.share)

    def _left(self, target: Vector, v: Vector) -> float:
        """How far ``target`` still is ahead: along the field, or, for a track that goes round
        without getting anywhere along it, along its path."""
        ahead, stepper = minus(target, v), self.stepper
        if abs(stepper.lengthwise) > LEAST_LENGTHWISE:
            return math.copysign(1.0, stepper.lengthwise) * dot(stepper.along, ahead)
        return dot(stepper.forward, ahead)

    def to_segment(self, start: Vector, way: Vector, p: Vector) -> tuple[Vector, bool]:
        """Follow the track to where it is nearest a line, and have it end on the piece of it
        there is."""
        self._update(self.place, p, full=True)
        if not self.stepper.curved:
            self._arrive(_between(start, way, self.place, p))
            return p, True

        def left(v: Vector, p: Vector) -> float:
            return dot(p, added(minus(start, v), times(way, _along(start, way, v))))

        last = self._until(p, left)
        chord = minus(last.ahead, last.v)
        aim = _between(start, way, last.v, chord)
        return self._ended(last, aim, dot(minus(aim, last.v), chord) / (dot(chord, chord) or 1.0))

    def _until(self, p: Vector, left: Callable[[Vector, Vector], float]) -> _Last:
        """Step until nothing is ``left``: the step that went too far, and what share of it was
        left, or the one that left the cylinder."""
        first, v, gone = len(self.points), self.place, 0.0
        before = now = 0.0
        ahead = v
        while len(self.points) < self.limits.points:
            ahead, momentum, step = *self._step(v, p), self._length()
            self._update(ahead, momentum)
            now = left(ahead, momentum)
            if now < 0:
                break
            if outside(ahead, self.limits):
                self.place = v
                return _Last(first, v, p, ahead, gone, 0.0, lost=True)
            v, p, before, gone = ahead, momentum, now, gone + step
            self._keep(v, gone)
        share = before / (before - now) if before != now else 0.0
        return _Last(first, v, p, ahead, gone, share)

    def _ended(self, last: _Last, aim: Vector, share: float) -> tuple[Vector, bool]:
        """Make the share of the last step that was left, and share out what the track then
        misses its target by along the way it came."""
        v, p, gone = last.v, last.p, last.gone
        if last.lost:
            return p, False
        if len(self.points) == last.first or length(minus(aim, v)) <= NEAR:
            self._arrive(aim)
            return p, True
        if share > 0:
            v, p, gone = self._part(v, p, gone, share * length(minus(last.ahead, v)))
        return self._share(minus(aim, v), last.first, aim, gone, p), True

    def _part(self, v: Vector, p: Vector, gone: float, step: float) -> tuple[Vector, Vector, float]:
        """One step of a length of its own."""
        whole, self.limits = self.limits, replace(self.limits, step=step)
        self._update(v, p, full=True, exact=True)
        v, p = self._step(v, p)
        gone += self._length()
        self._keep(v, gone)
        self.limits = whole
        return v, p, gone

    def _share(self, missed: Vector, first: int, target: Vector, gone: float,
               p: Vector) -> Vector:  # fmt: skip
        """Move every point since ``first`` by its part of what was missed, and turn the
        momentum as the last of the path turned."""
        before = unit(minus(self.points[-1], self.points[-2]))
        for at in range(first, len(self.points)):
            self.points[at] = added(self.points[at], times(missed, self.lengths[at] / gone))
        after = unit(minus(self.points[-1], self.points[-2]))
        self.place = target
        turn = from_to(before, after)[:3, :3]
        x, y, z = (float(row[0] * p[0] + row[1] * p[1] + row[2] * p[2]) for row in turn)
        return x, y, z

    def _length(self) -> float:
        """How long the step just made counts for when a miss is shared out: as far as it went
        along the field, as the display has it. A track across the field goes nowhere along it,
        and its points come out as no numbers there; here each step counts for its path."""
        if self.limits.runge_kutta:
            return self.stepper.step
        return abs(self.stepper.radius * self.stepper.turn * (self.stepper.slope or 1.0))

    def to_crossing(self, point: Vector, normal: Vector, p: Vector) -> Vector | None:
        """Where the track crosses a plane, without going there; nothing where it goes further
        from it.

        In a field that is the same everywhere the steps are still as long, and as bent, as
        those of the track before, or straight where there was none: the display takes the
        measure of the helix only when it sets out to go somewhere.
        """
        v = self.place
        distance = dot(minus(v, point), normal)
        if not self.charge or p[0] * p[0] + p[1] * p[1] <= LEAST_PT_SQUARED:
            towards = dot(p, normal)
            time = -distance / towards if towards else -1.0
            return added(v, times(p, time)) if time >= 0 else None
        side = -1.0 if distance > 0 else 1.0  # it is come to from the side it is on
        for _ in range(self.limits.points):
            self._update(v, p)
            ahead, p = self._step(v, p)
            there = dot(minus(ahead, point), normal)
            if (there - distance) * side < 0:
                return None
            if there * side > 0:
                return added(v, times(minus(ahead, v), distance / (distance - there)))
            v, distance = ahead, there
        return None

    def rounded(self) -> list[Vector]:
        """The points as the single-precision numbers they are drawn from."""
        return [(single(x), single(y), single(z)) for x, y, z in self.points]
