"""A directed graph laid out in layers, as graphviz's ``dot`` lays one out.

The four steps are Gansner, Koutsofios, North and Vo's, in "A technique for drawing directed
graphs". The edges that close a cycle are turned round; each node is given a layer, the layers
its edges cross being as few as can be; the nodes of each layer are put in an order that has few
edges cross, an edge over several layers having a node of no size in each it passes; and each is
given a place, the edges being as upright as the nodes' widths let them be.

The second step and the fourth are one problem - whole numbers for the ends of edges, each edge
at least so long, the sum of lengths by weight the least - which :func:`network_simplex` solves.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from itertools import pairwise
from typing import NamedTuple

__all__ = ["Link", "Placed", "Route", "lay_out", "network_simplex"]

#: ``dot``'s defaults, in points: a node's width and height, and the room between two nodes of
#: a layer and between two layers.
WIDTH, HEIGHT, NODE_APART, RANK_APART = 54.0, 36.0, 18.0, 36.0
#: How long an arrow is, and how far apart two edges between the same nodes are.
ARROW, PARALLEL = 11.4, 12.0
#: An edge from a node to itself: its points, how far past the node's side in points and up
#: from its middle as a share of half its height, and the room it takes beside the node.
LOOP = ((-1.6, 0.37), (9.0, 0.4), (18.0, 0.27), (18.0, 0.0), (18.0, -0.17), (9.7, -0.33))
LOOP_TIP, LOOP_ROOM = (-1.6, -0.37), 18.0
#: The room an edge takes in a layer it passes through.
PASSING = 20.0
#: How many times the layers are gone over, down and up, to undo crossings.
SWEEPS = 24
#: How much an edge is wanted upright, by what its ends are: nodes of more than one edge, of
#: one at most, or of no size, where a long edge passes a layer.
UPRIGHT = ((1, 1, 1), (1, 2, 2), (1, 2, 4))

Point = tuple[float, float]


class Link(NamedTuple):
    """An edge as the simplex sees it: ``head`` is at least ``least`` past ``tail``, and each
    step further costs ``weight``."""

    tail: int
    head: int
    least: int
    weight: int


class Route(NamedTuple):
    """An edge as it is drawn: the points of its line, from its first node, and the tip of the
    arrow that goes on from the last of them to its second."""

    points: list[Point]
    tip: Point


class Placed(NamedTuple):
    """Where everything is: the middle of each node, each edge, and how wide and high it all
    is."""

    nodes: list[Point]
    edges: list[Route]
    size: Point


# -- the network simplex ------------------------------------------------------------------


class _Simplex:
    """A feasible numbering, and the spanning tree of edges as short as they may be that the
    numbers of all the nodes follow from."""

    def __init__(self, count: int, links: Sequence[Link]) -> None:
        self.links = links
        self.at = _longest(count, links)
        self.tree = self._tight()

    def slack(self, link: Link) -> int:
        return self.at[link.head] - self.at[link.tail] - link.least

    def _reached(self) -> tuple[set[int], list[int]]:
        """The nodes joined to the first by edges with no slack, and the edges joining them."""
        reached, joining, grew = {0}, [], True
        while grew:
            grew = False
            for number, link in enumerate(self.links):
                if (link.tail in reached) != (link.head in reached) and not self.slack(link):
                    reached |= {link.tail, link.head}
                    joining.append(number)
                    grew = True
        return reached, joining

    def _tight(self) -> list[int]:
        """A spanning tree of edges with no slack, the numbers moved until there is one."""
        reached, joining = self._reached()
        while len(reached) < len(self.at):
            leaving = [link for link in self.links
                       if (link.tail in reached) != (link.head in reached)]  # fmt: skip
            nearest = min(leaving, key=self.slack)
            by = self.slack(nearest) if nearest.tail in reached else -self.slack(nearest)
            self._move(reached, by)
            reached, joining = self._reached()
        return joining

    def _move(self, nodes: Iterable[int], by: int) -> None:
        for node in nodes:
            self.at[node] += by

    def _behind(self, number: int) -> set[int]:
        """The nodes on the tail's side of the tree without its edge ``number``."""
        side, grew = {self.links[number].tail}, True
        rest = [self.links[other] for other in self.tree if other != number]
        while grew:
            grew = False
            for link in rest:
                if (link.tail in side) != (link.head in side):
                    side |= {link.tail, link.head}
                    grew = True
        return side

    def _cut(self, side: set[int]) -> int:
        """What lengthening the tree's edge out of ``side`` by one would cost."""
        out = sum(one.weight for one in self.links if one.tail in side and one.head not in side)
        back = sum(one.weight for one in self.links if one.head in side and one.tail not in side)
        return out - back

    def _entering(self, side: set[int]) -> int | None:
        """The edge back into ``side`` with the least slack, which takes a tree edge's place."""
        back = [number for number, link in enumerate(self.links)
                if link.head in side and link.tail not in side]  # fmt: skip
        return min(back, key=lambda number: self.slack(self.links[number]), default=None)

    def improve(self) -> bool:
        """Change one edge of the tree for a better one, if any is."""
        for place, number in enumerate(self.tree):
            side = self._behind(number)
            if self._cut(side) >= 0:
                continue
            entering = self._entering(side)
            assert entering is not None  # a cut below nothing has an edge the other way
            self._move(side, -self.slack(self.links[entering]))
            self.tree[place] = entering
            return True
        return False

    def centre(self) -> None:
        """Put what can move either way for nothing half way, as ``dot`` balances its places."""
        for number in self.tree:
            side = self._behind(number)
            entering = self._entering(side) if not self._cut(side) else None
            if entering is not None:
                self._move(side, -(self.slack(self.links[entering]) // 2))


def _longest(count: int, links: Sequence[Link]) -> list[int]:
    """Numbers that make every edge long enough: the longest way to each node."""
    at = [0] * count
    while short := [link for link in links if at[link.head] < at[link.tail] + link.least]:
        for link in short:
            at[link.head] = max(at[link.head], at[link.tail] + link.least)
    return at


def network_simplex(count: int, links: Sequence[Link], centred: bool = False) -> list[int]:
    """A whole number for each of ``count`` nodes, from 0, that keeps every one of ``links`` at
    its least length or over and the sum of lengths by weight the least. The links make no
    cycle, and join all the nodes."""
    solving = _Simplex(count, links)
    # Until nothing is better, or for long enough: it may go round in circles at no cost.
    any(not solving.improve() for _ in range(50 * len(links)))
    if centred:
        solving.centre()
    first = min(solving.at)
    return [number - first for number in solving.at]


# -- layers ---------------------------------------------------------------------------------


def _closing(count: int, edges: Sequence[tuple[int, int]]) -> set[int]:
    """The edges that close a cycle, found going down from each node in turn."""
    following: list[list[int]] = [[] for _ in range(count)]
    for number, (tail, _head) in enumerate(edges):
        following[tail].append(number)
    for out in following:
        out.sort(key=lambda number: edges[number][1])  # as graphviz keeps a node's edges
    closing, state = set(), [0] * count  # 0 not met, 1 being gone down from, 2 done

    def down(node: int) -> None:
        state[node] = 1
        for number in following[node]:
            head = edges[number][1]
            if state[head] == 1:
                closing.add(number)
            elif not state[head]:
                down(head)
        state[node] = 2

    for node in range(count):
        if not state[node]:
            down(node)
    return closing


def _forward(count: int, edges: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """``edges`` with those that close a cycle turned round."""
    closing = _closing(count, edges)
    return [edge[::-1] if at in closing else edge for at, edge in enumerate(edges)]


def _layered(count: int, edges: Sequence[tuple[int, int]]) -> list[int]:
    """Each node's layer, where no cycle is closed: each joined part of the graph from 0."""
    layer = [0] * count
    for members in _joined(count, edges):
        number = {node: at for at, node in enumerate(members)}
        inside = [Link(number[tail], number[head], 1, 1)
                  for tail, head in edges if tail in number and tail != head]  # fmt: skip
        for node, found in zip(members, network_simplex(len(members), inside), strict=True):
            layer[node] = found
    return layer


def _steps(chains: list[list[int]]) -> list[tuple[int, int]]:
    """Every step of an edge from one layer to the next."""
    return [step for chain in chains for step in pairwise(chain) if step[0] != step[1]]


class _Layers:
    """The nodes in their layers, each edge cut into steps of one layer by nodes of no size."""

    def __init__(self, count: int, edges: Sequence[tuple[int, int]]) -> None:
        self.real = count
        forward = _forward(count, edges)
        self.layer = _layered(count, forward)
        #: Each edge's nodes, from the upper layer to the lower.
        self.chains = [self._cut_up(tail, head) for tail, head in forward]
        #: The nodes with an edge to themselves, which is no step.
        self.looped = {chain[0] for chain in self.chains if chain[0] == chain[-1]}
        self.steps = _steps(self.chains)
        self.above = self._joined_to([(lower, upper) for upper, lower in self.steps])
        self.below = self._joined_to(self.steps)
        self.rows = min((self._ordered(way) for way in (True, False)), key=self._crossings)

    def _joined_to(self, steps: Sequence[tuple[int, int]]) -> list[list[int]]:
        """The second nodes of the steps each node is the first of."""
        joined: list[list[int]] = [[] for _ in self.layer]
        for one, other in steps:
            joined[one].append(other)
        return joined

    def _cut_up(self, tail: int, head: int) -> list[int]:
        chain = [tail]
        for layer in range(self.layer[tail] + 1, self.layer[head]):
            chain.append(len(self.layer))
            self.layer.append(layer)
        return [*chain, head]

    def _met(self, downwards: bool) -> list[list[int]]:
        """Each layer's nodes in the order they are met going out from the first layer, or last."""
        onward = self.below if downwards else self.above
        rows: list[list[int]] = [[] for _ in range(max(self.layer) + 1)]
        waiting = [node for node in range(len(self.layer))
                   if not (self.above if downwards else self.below)[node]]  # fmt: skip
        seen = set(waiting)
        for node in waiting:  # which grows as it is gone through
            rows[self.layer[node]].append(node)
            new = [one for one in dict.fromkeys(onward[node]) if one not in seen]
            seen.update(new)
            waiting.extend(new)
        return rows

    def _ordered(self, downwards: bool) -> list[list[int]]:
        """The best order found from one way of starting."""
        rows = self._met(downwards)
        best = [list(row) for row in rows]
        for sweep in range(SWEEPS):
            self._sweep(rows, downwards=sweep % 2 == 0)
            self._exchange(rows)
            if self._crossings(rows) < self._crossings(best):
                best = [list(row) for row in rows]
        return best

    def _sweep(self, rows: list[list[int]], downwards: bool) -> None:
        """Order each layer by the middle of what each node is joined to in the one before."""
        joined, step = (self.above, -1) if downwards else (self.below, 1)
        places = range(1, len(rows)) if downwards else range(len(rows) - 2, -1, -1)
        for at in places:
            before = {node: place for place, node in enumerate(rows[at + step])}
            middles = {node: _median([before[one] for one in joined[node]]) for node in rows[at]}
            rows[at] = _sorted(rows[at], middles)

    def _exchange(self, rows: list[list[int]]) -> None:
        """Exchange neighbours for as long as that undoes a crossing."""
        better = True
        while better:
            better = False
            for at, row in enumerate(rows):
                for place in range(len(row) - 1):
                    before = self._beside(rows, at)
                    row[place], row[place + 1] = row[place + 1], row[place]
                    if self._beside(rows, at) < before:
                        better = True
                    else:
                        row[place], row[place + 1] = row[place + 1], row[place]

    def _between(self, upper: list[int], lower: list[int]) -> int:
        """How many edges cross between two layers."""
        place = {node: at for at, node in enumerate(lower)}
        ends = [place[one] for node in upper for one in sorted(self.below[node], key=place.get)]  # type: ignore[arg-type]
        return sum(end > later for at, end in enumerate(ends) for later in ends[at + 1 :])

    def _beside(self, rows: list[list[int]], at: int) -> int:
        return sum(self._between(rows[one], rows[one + 1])
                   for one in (at - 1, at) if 0 <= one < len(rows) - 1)  # fmt: skip

    def _crossings(self, rows: list[list[int]]) -> int:
        return sum(self._between(*two) for two in pairwise(rows))


def _sorted(row: list[int], middles: dict[int, float]) -> list[int]:
    """A layer by its nodes' middles, those joined to nothing staying where they are."""
    moving = iter(sorted((node for node in row if middles[node] >= 0), key=middles.__getitem__))
    return [node if middles[node] < 0 else next(moving) for node in row]


def _median(places: list[int]) -> float:
    """``dot``'s weighted median: the middle of an odd number; of an even one, nearer the side
    whose places are closer together; and -1 of none."""
    places = sorted(places)
    half = len(places) // 2
    if not places:
        return -1.0
    if len(places) % 2:
        return float(places[half])
    if len(places) == 2:
        return sum(places) / 2
    left, right = places[half - 1] - places[0], places[-1] - places[half]
    if not left + right:
        return (places[half - 1] + places[half]) / 2
    return (places[half - 1] * right + places[half] * left) / (left + right)


def _pulls(layers: _Layers) -> list[Link]:
    """Each step of an edge as two links from a node of its own, which both its ends are to be
    near: the edge as upright as its weight gets it."""
    joined = [len(above) + len(below)
              for above, below in zip(layers.above, layers.below, strict=True)]  # fmt: skip
    kinds = [2 if node >= layers.real else int(links <= 1) for node, links in enumerate(joined)]
    return [Link(middle, end, 0, UPRIGHT[kinds[step[0]]][kinds[step[1]]])
            for middle, step in enumerate(layers.steps, len(joined)) for end in step]  # fmt: skip


def _across(layers: _Layers, sizes: Sequence[float]) -> list[int]:
    """Each node's place along its layer, with room between it and the one beside it."""
    count = len(layers.layer)
    widths = [*sizes, *[PASSING] * (count - layers.real)]
    links = _pulls(layers)
    for row in layers.rows:
        for left, right in pairwise(row):
            room = NODE_APART + LOOP_ROOM * (left in layers.looped)
            links.append(Link(left, right, round((widths[left] + widths[right]) / 2 + room), 0))
    return network_simplex(count + len(layers.steps), links, centred=True)[:count]


def _joined(count: int, edges: Sequence[tuple[int, int]]) -> list[list[int]]:
    """The nodes by the part of the graph they are in, each part joined up and no two."""
    part = list(range(count))
    for tail, head in edges:
        old, new = part[head], part[tail]
        part = [new if one == old else one for one in part]
    found: dict[int, list[int]] = {}
    for node, one in enumerate(part):
        found.setdefault(one, []).append(node)
    return list(found.values())


def lay_out(widths: Sequence[float], edges: Sequence[tuple[int, int]]) -> Placed:
    """Places for nodes of these widths and for ``edges`` between them, by their numbers: up is
    up, and what edges point to is below. Parts not joined stand side by side."""
    if not widths:
        return Placed([], [], (0.0, 0.0))
    count = len(widths)
    layers = _Layers(count, edges)
    spots, right = _spots(layers, widths)
    bottom, step = max(layers.layer), HEIGHT + RANK_APART
    middles = [(x, HEIGHT / 2 + (bottom - layer) * step)
               for x, layer in zip(spots, layers.layer, strict=True)]  # fmt: skip
    routes = []
    for (tail, head), chain, shift in zip(edges, layers.chains, _shifts(edges), strict=True):
        way = [middles[node] for node in (chain if chain[0] == tail else reversed(chain))]
        routes.append(_route(way, (widths[tail] / 2, widths[head] / 2), shift))
    return Placed(middles[:count], routes, (right, bottom * step + HEIGHT))


def _spots(layers: _Layers, widths: Sequence[float]) -> tuple[list[float], float]:
    """Each node's place along its layer from the left of everything, and where the right is."""
    across = _across(layers, widths)
    count = layers.real
    spots = [*map(float, across[:count]), *(x - 1.0 for x in across[count:])]
    lefts = [x - width / 2 for x, width in zip(spots, widths, strict=False)]
    rights = [x + width / 2 + LOOP_ROOM * (node in layers.looped)
              for node, (x, width) in enumerate(zip(spots, widths, strict=False))]  # fmt: skip
    start = min(lefts + spots[count:])
    return [x - start for x in spots], max(rights + spots[count:]) - start


def _shifts(edges: Sequence[tuple[int, int]]) -> list[float]:
    """How far each edge stands aside for the others between its two nodes."""
    pairs = [frozenset(edge) for edge in edges]
    return [PARALLEL * (pairs[:at].count(pair) - (pairs.count(pair) - 1) / 2)
            for at, pair in enumerate(pairs)]  # fmt: skip


def _route(way: list[Point], halves: Point, shift: float) -> Route:
    """The line through ``way``, from the rim of its first node to an arrow on the last's, the
    two nodes being ``halves`` wide to either side."""
    (x, y), (first, last) = way[0], halves
    if way[0] == way[-1]:
        looped = [(x + first + across, y + HEIGHT / 2 * up) for across, up in (*LOOP, LOOP_TIP)]
        return Route(looped[:-1], looped[-1])
    if len(way) == 2 and shift:
        way = [way[0], ((x + way[1][0]) / 2 + shift, (y + way[1][1]) / 2), way[1]]
    tip = _towards(way[-1], way[-2], last)
    back = ARROW / math.dist(tip, way[-2])
    end = (tip[0] + (way[-2][0] - tip[0]) * back, tip[1] + (way[-2][1] - tip[1]) * back)
    return Route([_towards(way[0], way[1], first), *way[1:-1], end], tip)


def _towards(middle: Point, other: Point, half: float) -> Point:
    """Where the line from a node's ``middle`` to ``other`` leaves its ellipse."""
    across, up = other[0] - middle[0], other[1] - middle[1]
    share = 1 / math.hypot(across / half, up / (HEIGHT / 2))
    return middle[0] + across * share, middle[1] + up * share
