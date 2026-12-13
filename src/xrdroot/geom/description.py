"""A geometry told as a list of its nodes, and which of them a drawing of it shows.

A page that draws a geometry is sent each node once, however many places the tree has it in,
and then the places that are seen: the way down to each, its number among all the places there
are, and a shape to draw there. Two limits - how many places, how many faces - keep the drawing
small: the nodes are taken largest first until a limit is met, so what is left out is what
would be seen least.

This is that list and the rules for going through it; what the nodes are called in a file and
how they are written for a page is the business of whoever asks.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

__all__ = ["Description", "Entry", "Place", "WrongChild"]

#: How a node is seen: at every depth, only at the deepest one drawn, or never.
ALWAYS, AT_THE_BOTTOM, NEVER = 99, 1, 0
#: How deep a drawing goes where nobody has said, and the deepest it can be asked to.
DEPTH, DEEPEST = 4, 97


class WrongChild(LookupError):
    """A way down the tree that the tree does not have."""


@dataclass
class Entry:
    """One node, told once: where its children are in the list, how it looks, how big it is."""

    number: int
    name: str
    children: list[int] = field(default_factory=list)
    visible: int = NEVER
    closed: bool = False
    color: str = ""
    material: str = ""
    matrix: list[float] = field(default_factory=list)
    volume: float = 0.0
    faces: int = 0
    opacity: float = 1.0
    #: Its place among all the nodes from the largest down, and how many places are below it.
    rank: int = 0
    below: int = -1

    @property
    def drawable(self) -> bool:
        return self.volume > 0 and self.faces > 0


@dataclass(frozen=True)
class Place:
    """One place of the tree a scan came to: the node there, the way to it, whether it is seen,
    and its number among all the places, seen or not."""

    entry: Entry
    way: tuple[int, ...]
    seen: bool
    sequence: int


class Description:
    """The nodes of a geometry, the first of them its top."""

    def __init__(self, entries: list[Entry]) -> None:
        self.entries = entries
        #: Places whose node is shown or hidden there alone, by the way to them.
        self.shown: dict[tuple[int, ...], bool] = {}
        #: The way to the only part of the tree that is drawn; none for all of it.
        self.chosen: tuple[int, ...] = ()
        #: The nodes' numbers from the largest down, which is the order they are drawn in.
        self.order = [e.number for e in sorted(entries, key=lambda e: -e.volume)]
        for rank, number in enumerate(self.order):
            entries[number].rank = rank
        if entries:
            self._count_below(entries[0])

    def _count_below(self, entry: Entry) -> int:
        """How many places ``entry`` is the top of, itself among them."""
        if entry.below < 0:
            entry.below = sum(self._count_below(self.entries[i]) for i in entry.children)
        return entry.below + 1

    # -- the places of the tree

    def places(self, depth: int, *, all_of_them: bool = False) -> Iterator[Place]:
        """The places a drawing ``depth`` deep shows, or - ``all_of_them`` - every one there is."""
        if self.entries:
            scan = _Scan(min(depth or DEPTH, DEEPEST), all_of_them)
            yield from self._below(scan, 0, (), scan.depth, inside=False)

    def _below(self, scan: _Scan, number: int, way: tuple[int, ...], depth: int, *, inside: bool
               ) -> Iterator[Place]:  # fmt: skip
        """The place at ``way`` and those below it, ``depth`` more of them down and ``inside``
        the part of the tree that is drawn. That part is as deep as a whole tree would be."""
        entry = self.entries[number]
        if way == self.chosen:
            depth, inside = scan.depth, True
        depth = self._deep(entry, way, depth)
        seen = inside and self._seen_at(entry, way, depth)
        if seen or scan.everything:
            yield Place(entry, way, seen, scan.sequence)
        children = self._opened(scan, entry, way, inside and depth > 0)
        scan.sequence += 1 if children else 1 + entry.below
        for at, child in enumerate(children):
            yield from self._below(scan, child, (*way, at), depth - 1, inside=inside)

    def _deep(self, entry: Entry, way: tuple[int, ...], depth: int) -> int:
        """How much further down there may be anything to see: no further than a node that is
        closed, or hidden there."""
        return min(depth, 0) if entry.closed or self.shown.get(way) is False else depth

    def _seen_at(self, entry: Entry, way: tuple[int, ...], depth: int) -> bool:
        """Is there anything of a node to be seen, ``depth`` above the deepest that are?"""
        return entry.faces > 0 and depth >= 0 and self.visible_at(entry, way) > depth

    def _opened(self, scan: _Scan, entry: Entry, way: tuple[int, ...], drawn: bool) -> list[int]:
        """The nodes to go through below a place: those it has where they are ``drawn``, or all
        are wanted, or the place is on the way to the part that is drawn."""
        leads_on = len(way) < len(self.chosen) and self.chosen[: len(way)] == way
        return entry.children if drawn or scan.everything or leads_on else []

    def visible_at(self, entry: Entry, way: tuple[int, ...]) -> int:
        """How a node is seen at one place, where something may have been said of it alone."""
        said = self.shown.get(way)
        if said is None:
            return entry.visible
        if not said:
            return NEVER
        return AT_THE_BOTTOM if entry.children and not entry.closed else ALWAYS

    def counted(self, places: Iterator[Place]) -> dict[int, int]:
        """How many of the places each node is in."""
        counts: dict[int, int] = {}
        for place in places:
            counts[place.entry.number] = counts.get(place.entry.number, 0) + 1
        return counts

    def fitting(self, depth: int, limit: int) -> tuple[int, dict[int, int]]:
        """The depth at which no more places than ``limit`` are seen, no deeper than ``depth``,
        and how many places each node is seen in there."""
        counts = self.counted(self.places(depth))
        while limit > 0 and sum(counts.values()) > limit and depth > 1:
            depth -= 1
            counts = self.counted(self.places(depth))
        return depth, counts

    def within(self, counts: dict[int, int], faces_of: Callable[[int], int], *, nodes: int,
               faces: int, skipped: int = 0) -> tuple[int, bool]:  # fmt: skip
        """How far down the order from the largest the limits let a drawing go, and whether
        that is all the way; ``skipped`` of them are drawn already."""
        all_faces = all_nodes = 0
        for rank, number in enumerate(self.order[skipped:], start=skipped):
            times = counts.get(number, 0)
            if not times:
                continue
            all_faces += faces_of(number) * times
            all_nodes += times
            if 0 < faces < all_faces or 0 < nodes < all_nodes:
                return rank + 1, False
        return len(self.order), True

    # -- ways down it

    def numbers(self, way: Sequence[int]) -> list[int]:
        """The nodes on the way down, the top's among them."""
        numbers = [0]
        for at in way:
            children = self.entries[numbers[-1]].children
            if not 0 <= at < len(children):
                raise WrongChild(f"Wrong child index {at} of node {numbers[-1]}")
            numbers.append(children[at])
        return numbers

    def way_by_numbers(self, numbers: Sequence[int]) -> tuple[int, ...]:
        """The way down through the nodes given, the top first."""
        way = []
        for above, number in pairwise(numbers):
            if number not in self.entries[above].children:
                raise WrongChild(f"Wrong id {number} not a child of {above} - fail to find "
                                 f"stack num {len(self.entries[above].children)}")  # fmt: skip
            way.append(self.entries[above].children.index(number))
        return tuple(way)

    def way_by_names(self, names: Sequence[str]) -> tuple[int, ...] | None:
        """The way down through the nodes of the names given, the top's first; ``None`` where
        there is no such way."""
        if not self.entries or not names or names[0] != self.entries[0].name:
            return None
        way, number = [], 0
        for name in names[1:]:
            children = self.entries[number].children
            at = next((i for i, c in enumerate(children) if self.entries[c].name == name), None)
            if at is None:
                return None
            way.append(at)
            number = children[at]
        return tuple(way)

    def names(self, way: Sequence[int]) -> list[str]:
        """The names of the nodes on the way down, the top's among them."""
        return [self.entries[number].name for number in self.numbers(way)]

    def on_the_way(self, places: Sequence[Place]) -> list[Entry]:
        """Every node on the way to any of the places, each once, in the order it is come to."""
        found: dict[int, None] = {}
        for place in places:
            found.update(dict.fromkeys(self.numbers(place.way)))
        return [self.entries[number] for number in found]


@dataclass
class _Scan:
    """One going through the tree: how deep, whether every place is wanted, and how many are
    behind."""

    depth: int
    everything: bool
    sequence: int = 0
