"""Binning schemes for distributions of several variables, laid end to end.

An unfolding works on one long vector of bins, while what is measured is a distribution in
several variables - perhaps several of them, a signal's and a background's, each with its own.
A :class:`Scheme` is a tree of nodes: each may hold a distribution, over axes or over bins that
only have names, and the bins of every node are numbered one after the other. The global number
runs fastest along a node's first axis, and underflow and overflow are bins like the others
where an axis says it has them.

How the bins go into a histogram is *steered* by a text such as ``"pt[C];eta[UO]"``: which axes
are summed over (``C``), which lose their underflow (``U``) or overflow (``O``), and which single
bins are kept (``0`` to ``9``); ``*`` stands for every axis.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple, TypeVar

import numpy as np

from .inversion import Matrix

__all__ = ["Axis", "Layout", "Neighbours", "Scheme", "Steering"]


@dataclass(frozen=True)
class Axis:
    """One variable's bins: its name, its edges, and whether what is outside them is counted."""

    name: str
    edges: tuple[float, ...]
    underflow: bool = False
    overflow: bool = False

    @classmethod
    def even(cls, name: str, count: int, low: float, high: float, underflow: bool,
             overflow: bool) -> Axis:  # fmt: skip
        """``count`` bins of one width."""
        step = (high - low) / count
        return cls(name, tuple(low + i * step for i in range(count + 1)), underflow, overflow)

    @property
    def inner(self) -> int:
        """How many bins there are between the edges."""
        return len(self.edges) - 1

    @property
    def total(self) -> int:
        """How many bins there are, underflow and overflow included where they are counted."""
        return self.inner + self.underflow + self.overflow

    def find(self, x: float) -> int:
        """The bin ``x`` is in: ``-1`` below the first edge, :attr:`inner` at and above the last."""
        if not x >= self.edges[0]:
            return -1
        if not x < self.edges[-1]:
            return self.inner
        return bisect.bisect_right(self.edges, x) - 1

    def width(self, at: int) -> float:
        """A bin's width; outside the edges, that of the bin next to it."""
        at = min(max(at, 0), self.inner - 1)
        return self.edges[at + 1] - self.edges[at]

    def centre(self, at: int) -> float:
        """A bin's centre; outside the edges, as if the bin had the width of the one next to it."""
        if at < 0:
            return self.edges[0] - 0.5 * self.width(at)
        if at >= self.inner:
            return self.edges[-1] + 0.5 * self.width(at)
        return 0.5 * (self.edges[at + 1] + self.edges[at])

    def mean_width(self, underflow: bool, overflow: bool) -> float:
        """The mean width, over the bins outside the edges too where asked and counted."""
        widths = [self.edges[-1] - self.edges[0]]
        if underflow and self.underflow:
            widths.append(self.width(-1))
        if overflow and self.overflow:
            widths.append(self.width(self.inner))
        return sum(widths) / (self.inner + len(widths) - 1)

    def label(self, at: int) -> str:
        """A bin, as a message names it."""
        if at < 0:
            return f"{self.name}[ufl]"
        if at >= self.inner:
            return f"{self.name}[ofl]"
        return f"{self.name}[{self.edges[at]:.3g},{self.edges[at + 1]:.3g}]"


class Steering(NamedTuple):
    """For each option letter, the axes it was given for, and the patterns that say nothing."""

    axes: dict[str, frozenset[int]]
    malformed: tuple[str, ...]

    def has(self, letter: str, axis: int) -> bool:
        """Whether ``letter`` was given for ``axis``."""
        return axis in self.axes[letter]


class Layout(NamedTuple):
    """How bins go into a histogram: the axes it has, or how many plain bins instead."""

    axes: tuple[int, ...]
    bins: tuple[int, ...]


class Neighbours(NamedTuple):
    """The bins before and after one along an axis, ``-1`` for none, and how far away they are."""

    before: int
    distance_before: float
    after: int
    distance_after: float
    #: What is wrong with wrapping round this axis: 1 for an underflow bin, 2 for an overflow.
    fault: int = 0


class _Place(NamedTuple):
    """Where a global bin is: its node, and its bin along each axis."""

    node: Any
    bins: tuple[int, ...]


#: A scheme, or what a layer above makes of one: its children are of the same kind.
S = TypeVar("S", bound="Scheme")


def _brackets(pattern: str) -> tuple[str, str] | None:
    """A pattern's axis and its options, where it ends with options at all."""
    opened = pattern.rfind("[")
    if opened <= 0 or not pattern.endswith("]"):
        return None
    return pattern[:opened], pattern[opened + 1 : -1]


class Scheme:
    """A node of a binning scheme: its own bins, and the nodes below it."""

    def __init__(self, label: str = "", names: Sequence[str] = (), size: int = 0) -> None:
        self.label = label
        self.axes: list[Axis] = []
        self.names = list(names)
        self.size = size
        self.parent: Any = None
        self.children: list[Any] = []
        self.first = 1
        #: What a layer above makes of this node, for it to find its own objects by.
        self.owner: Any = None
        #: A function of the bin's centre along each axis, one value for each bin, or nothing.
        self.weight: Callable[[Sequence[float]], float] | Sequence[float] | None = None
        self.constant = 1.0
        self.renumber()

    # - the tree

    @property
    def root(self) -> Any:
        """The node at the top."""
        node = self
        while node.parent is not None:
            node = node.parent
        return node

    @property
    def last(self) -> int:
        """One past the last bin of this node and everything below it."""
        return self.first + sum(node.size for node in self.walk())

    def walk(self: S) -> Iterator[S]:
        """This node and every one below it, in the order their bins are numbered."""
        yield self
        for child in self.children:
            yield from child.walk()

    def renumber(self) -> None:
        """Number the bins of the whole tree from its root.

        They start at one, as a histogram's do - but at zero where the scheme is a single axis
        with an underflow bin, which then is the histogram's underflow.
        """
        root = self.root
        alone = not root.children and len(root.axes) == 1 and root.axes[0].underflow
        first = 0 if alone else 1
        for node in root.walk():
            node.first = first
            first += node.size

    def add_axis(self, axis: Axis) -> None:
        """One more variable in this node's distribution."""
        self.axes.append(axis)
        self.size = (self.size or 1) * axis.total
        self.renumber()

    def add_child(self, child: S) -> S:
        """A node below this one, its bins after every other's."""
        child.parent = self
        self.children.append(child)
        self.renumber()
        return child

    def find(self: S, label: str | None) -> S | None:
        """The first node of this name - this one, where none is given."""
        if label is None:
            return self
        return next((node for node in self.walk() if node.label == label), None)

    @property
    def only(self) -> Any:
        """The one node below that has bins of its own, or nothing if several have, or none."""
        filled = [node for node in self.walk() if node.size > 0]
        return filled[0] if len(filled) == 1 else None

    # - global bin numbers

    def locate(self, bin_number: int) -> _Place | None:
        """The node a global bin belongs to, and its place there."""
        for node in self.walk():
            offset = bin_number - node.first
            if 0 <= offset < node.size:
                return _Place(node, node.unravel(offset))
        return None

    def unravel(self, offset: int) -> tuple[int, ...]:
        """A bin of this node, counted from its first, as a bin along each axis."""
        if not self.axes:
            return (offset,)
        bins = []
        for axis in self.axes:
            offset, at = divmod(offset, axis.total)
            bins.append(at - axis.underflow)
        return tuple(bins)

    def ravel(self, bins: Sequence[int]) -> int:
        """The global number of a place in this node, or ``-1`` outside it."""
        if not self.axes:
            return self.first + bins[0]
        number = 0
        for axis, at in reversed(list(zip(self.axes, bins, strict=True))):
            at += axis.underflow
            if not 0 <= at < axis.total:
                return -1
            number = number * axis.total + at
        return self.first + number

    def outside(self, bins: Sequence[int]) -> tuple[int, int]:
        """The axes along which a place falls below and above what is counted, as bits."""
        below = above = 0
        for at, (axis, place) in enumerate(zip(self.axes, bins, strict=True)):
            below |= (place + axis.underflow < 0) << at
            above |= (place + axis.underflow >= axis.total) << at
        return below, above

    # - what a bin is

    def size_of(self, bin_number: int) -> float:
        """A bin's volume in the variables it is in: nothing for a bin that only has a name."""
        place = self.locate(bin_number)
        if place is None or not place.node.axes:
            return 0.0
        return math.prod(axis.width(at) for axis, at in zip(*_placed(place), strict=True))

    def factor_of(self, bin_number: int) -> float:
        """The factor a user gave this bin, for the regularisation to weigh it with."""
        place = self.locate(bin_number)
        if place is None:
            return 0.0
        node = place.node
        if node.constant == 0.0 or node.weight is None:
            return float(node.constant)
        if not callable(node.weight):
            return float(node.weight[bin_number - self.first])
        centres = [axis.centre(at) for axis, at in zip(*_placed(place), strict=False)]
        return float(node.constant * node.weight(centres or [float(place.bins[0])]))

    def name_of(self, bin_number: int) -> str:
        """A bin, as messages name it: its number, its node and its range along each axis."""
        place = self.locate(bin_number)
        if place is None:
            return f"#{bin_number}"
        node = place.node
        if node.axes:
            ranges = [axis.label(at) for axis, at in zip(*_placed(place), strict=True)]
            return f"#{bin_number} ({node.label}" + "".join(f":{r}" for r in ranges[::-1]) + ")"
        at = place.bins[0]
        return f"#{bin_number} ({node.label}{node.names[at] if at < len(node.names) else f' {at}'})"

    def outer_status(self, bin_number: int) -> tuple[int, int]:
        """The axes along which a bin is an underflow, and an overflow, as bits."""
        place = self.locate(bin_number)
        if place is None:
            return 0, 0
        pairs = list(zip(*_placed(place), strict=False))
        under = sum(1 << i for i, (_, at) in enumerate(pairs) if at < 0)
        over = sum(1 << i for i, (axis, at) in enumerate(pairs) if at >= axis.inner)
        return under, over

    def neighbours(self, bin_number: int, axis: int, periodic: bool = False) -> Neighbours:
        """The bins on either side of one along ``axis``, the last next to the first if it wraps."""
        place = self.locate(bin_number)
        if place is None or not 0 <= axis < len(place.node.axes):
            return Neighbours(-1, 0.0, -1, 0.0)
        along, fault = place.node.axes[axis], 0
        if periodic:
            fault = along.underflow + 2 * along.overflow
        before = _beside(place, axis, -1, periodic and not along.underflow)
        after = _beside(place, axis, 1, periodic and not along.overflow)
        return Neighbours(*before, *after, fault)

    # - histograms

    def steering(self, text: str | None, letters: str) -> Steering:
        """Which axes each of ``letters`` was given for, in a text such as ``"pt[C];*[UO]"``."""
        patterns = [(each, _brackets(each)) for each in (text or "").split(";") if each]
        found = [read for _each, read in patterns if read is not None]
        malformed = tuple(each for each, read in patterns if read is None)
        return Steering({letter: self._steered(found, letter) for letter in letters}, malformed)

    def _steered(self, found: list[tuple[str, str]], letter: str) -> frozenset[int]:
        """The axes named in a bracket that holds ``letter``, or all of them for a ``*``."""
        names = {name for name, options in found if letter in options}
        every = "*" in names
        return frozenset(i for i, label in enumerate(self.labels) if every or label in names)

    @property
    def labels(self) -> list[str]:
        """What this node's axes - or its bins, where it has none - are called."""
        return [axis.name for axis in self.axes] or self.names

    def layout(self, most: int, text: str | None) -> Layout:
        """What histogram, of no more than ``most`` axes, the bins below this node fit in.

        They keep their axes where one node holds them all and few enough are left after the
        steering; otherwise they are a row of plain bins.
        """
        only = self.only
        if only is None:
            return Layout((), (sum(node.plain_bins(text) for node in self.walk()),))
        kept = only.kept_axes(text)
        if 0 < len(kept) <= most:
            return Layout(kept, tuple(only.axes[i].inner for i in kept))
        return Layout((), (only.plain_bins(text),))

    def kept_axes(self, text: str | None) -> tuple[int, ...]:
        """The axes of this node that are not summed over."""
        collapsed = self.steering(text, "C").axes["C"]
        return tuple(i for i in range(len(self.axes)) if i not in collapsed)

    def plain_bins(self, text: str | None) -> int:
        """How many plain bins this node's own distribution takes."""
        if not self.axes:
            return self.size
        steer = self.steering(text, "UO")
        return math.prod(_kept_bins(self.axes[i], i, steer) for i in self.kept_axes(text))

    def empty_map(self) -> Matrix:
        """Where each global bin goes, before any has been sent anywhere: ``-1``."""
        return np.full(self.root.last + 1, -1, dtype=np.int32)

    def map_plain(self, text: str | None, start: int, into: Matrix) -> int:
        """Send this node's bins, and those below, to plain bins from ``start``: how many."""
        used = 0
        for node in self.walk():
            used += node.map_own(text, start + used, into)
        return used

    def map_own(self, text: str | None, start: int, into: Matrix) -> int:
        """Send this node's bins, without those below, to plain bins from ``start``."""
        self.map_node(text, _plain_target(self, text, start), into)
        return self.plain_bins(text)

    def map_axes(self, text: str | None, number: Callable[[Sequence[int]], int],
                 into: Matrix) -> None:  # fmt: skip
        """Send the one filled node's bins to a histogram with the axes :meth:`layout` kept."""
        only = self.only
        kept = only.kept_axes(text)
        only.map_node(text, lambda bins: number([bins[i] + 1 for i in kept]), into)

    def map_node(self, text: str | None, target: Callable[[Sequence[int]], int],
                 into: Matrix) -> None:  # fmt: skip
        """Send each of this node's own bins that the steering keeps to ``target`` of its place."""
        steer = self.steering(text, "UO0123456789")
        for offset in range(self.size):
            bins = self.unravel(offset)
            if all(_keeps(axis, i, bins[i], steer) for i, axis in enumerate(self.axes)):
                into[self.first + offset] = target(bins)


def _placed(place: _Place) -> tuple[list[Axis], tuple[int, ...]]:
    """A place's axes beside its bins, to be read in pairs."""
    return place.node.axes, place.bins


def _beside(place: _Place, axis: int, step: int, wraps: bool) -> tuple[int, float]:
    """The bin a step away along one axis, and how far away its centre is."""
    along, bins = place.node.axes[axis], list(place.bins)
    here = bins[axis]
    there = here + step
    if wraps and along.inner >= 3 and there in (-1, along.inner):
        there %= along.inner
    bins[axis] = there
    found = place.node.ravel(bins)
    return found, along.centre(there) - along.centre(here) if found >= 0 else 0.0


def _kept_bins(axis: Axis, at: int, steer: Steering) -> int:
    """How many bins of an axis the steering leaves."""
    under = axis.underflow and not steer.has("U", at)
    over = axis.overflow and not steer.has("O", at)
    return axis.inner + under + over


def _keeps(axis: Axis, at: int, place: int, steer: Steering) -> bool:
    """Whether the steering keeps one bin of an axis."""
    if place < 0:
        return not steer.has("U", at)
    if place >= axis.inner:
        return not steer.has("O", at)
    chosen = {letter for letter in "0123456789" if steer.has(letter, at)}
    return not chosen or str(place) in chosen


def _plain_target(node: Scheme, text: str | None, start: int) -> Callable[[Sequence[int]], int]:
    """Which plain bin, counting from ``start``, a place in ``node`` goes to."""
    if not node.axes:
        return lambda bins: start + bins[0]
    steer, kept = node.steering(text, "UO"), node.kept_axes(text)

    def target(bins: Sequence[int]) -> int:
        number = 0
        for i in reversed(kept):
            axis = node.axes[i]
            shift = axis.underflow and not steer.has("U", i)
            number = number * _kept_bins(axis, i, steer) + bins[i] + shift
        return start + number

    return target
