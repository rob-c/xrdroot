"""A graph in layers stands where graphviz puts it, as ROOT 6.40.04's TGraphStruct says."""

from __future__ import annotations

import itertools
import math
import random

import pytest

from xrdroot.layered import Link, network_simplex
from xrdroot.layered import lay_out as laid_out

TUTORIAL = [(0, 1), (0, 6), (1, 7), (4, 6), (3, 9), (6, 8), (7, 2), (8, 3), (2, 3), (9, 0),
            (1, 4), (1, 6), (2, 5), (3, 6), (4, 5)]  # fmt: skip

#: Each graph's edges, and what ROOT's ``TGraphStruct`` with graphviz gives: every node's
#: middle, and the size of it all.
GRAPHS = {
    "tree": ([(0, 1), (0, 2), (1, 3), (1, 4), (2, 5), (2, 6)],
             [(135, 162), (99, 90), (171, 90), (27, 18), (99, 18), (171, 18), (243, 18)],
             (270, 180)),
    "chain": ([(0, 1), (1, 2)], [(27, 162), (27, 90), (27, 18)], (54, 180)),
    "skip": ([(0, 1), (1, 2), (2, 3), (0, 3)], [(54, 234), (27, 162), (27, 90), (54, 18)],
             (81, 252)),
    "diamond": ([(0, 1), (0, 2), (1, 3), (2, 3)], [(63, 162), (27, 90), (99, 90), (63, 18)],
                (126, 180)),
    "fan": ([(0, n) for n in range(1, 6)],
            [(171, 90), (27, 18), (99, 18), (171, 18), (243, 18), (315, 18)], (342, 108)),
    "in": ([(n, 4) for n in range(4)],
           [(27, 90), (99, 90), (171, 90), (243, 90), (135, 18)], (270, 108)),
    "k33": ([(a, b) for a in range(3) for b in range(3, 6)],
            [(27, 90), (99, 90), (171, 90), (27, 18), (99, 18), (171, 18)], (198, 108)),
    "loop": ([(0, 1), (1, 0)], [(27, 90), (27, 18)], (54, 108)),
    "long": ([(0, 1), (1, 2), (2, 3), (3, 4), (0, 4), (1, 4)],
             [(92, 306), (65, 234), (27, 162), (27, 90), (82, 18)], (119, 324)),
    "itself": ([(0, 0), (0, 1), (0, 1)], [(27, 90), (27, 18), (117, 90)], (144, 108)),
}  # fmt: skip


def lay_out(count, edges):
    """``count`` nodes of the width graphviz gives one of a short name."""
    return laid_out([54.0] * count, edges)


@pytest.mark.parametrize("name", GRAPHS)
def test_each_node_stands_where_graphviz_puts_it(name):
    edges, middles, size = GRAPHS[name]
    placed = lay_out(len(middles), edges)
    assert placed.nodes == middles and placed.size == size


def test_one_node_stands_alone_and_no_nodes_take_no_room():
    assert lay_out(1, []).nodes == [(27, 18)] and lay_out(1, []).size == (54, 36)
    assert lay_out(0, []) == ([], [], (0.0, 0.0))


def test_the_tutorials_graph_has_graphvizs_layers_and_the_order_of_nodes_along_each():
    """Its places are graphviz's but for those of 3, 5, 8 and 9, where others are as good."""
    placed = lay_out(10, TUTORIAL)
    rows = {}
    for node, (x, y) in enumerate(placed.nodes):
        rows.setdefault(y, []).append((x, node))
    assert {y: [node for _, node in sorted(row)] for y, row in rows.items()} == {
        450: [0], 378: [1], 306: [7, 4], 234: [2, 6], 162: [5, 8], 90: [3], 18: [9],
    }  # fmt: skip
    roots = {0: 192, 1: 118, 2: 27, 4: 99, 6: 154, 7: 27}
    assert {node: placed.nodes[node][0] for node in roots} == roots


def test_an_edge_goes_from_the_rim_of_its_first_node_to_an_arrow_at_its_seconds():
    (points, tip), *_ = lay_out(2, [(0, 1)]).edges
    assert points == [(27, 72), (27, pytest.approx(47.4))] and tip == (27, 36)
    up = lay_out(3, [(0, 1), (1, 2), (2, 0)]).edges[2]  # back up, beside the node it passes
    assert [y for _, y in up.points] == sorted(y for _, y in up.points)
    assert len(up.points) == 3 and up.points[1][1] == 90 and up.points[1][0] != 27


def test_two_edges_between_the_same_nodes_stand_apart_and_one_to_itself_goes_round():
    itself, one, other = lay_out(2, [(0, 0), (0, 1), (0, 1)]).edges
    assert [route.points[1] for route in (one, other)] == [(21, 54), (33, 54)]
    assert len(itself.points) == 6 and max(x for x, _ in itself.points) == 72
    assert itself.points[0][1] > 90 > itself.tip[1]


def test_edges_as_many_to_one_node_as_to_another_leave_theirs_between_the_two():
    """The weighted median of places in pairs has nothing on either side to weigh."""
    doubled = [(0, 2), (0, 2), (1, 2), (1, 2), (0, 3), (1, 3)]
    middles = lay_out(4, doubled).nodes
    assert sorted(x for x, _ in middles[:2]) == sorted(x for x, _ in middles[2:]) == [27, 99]


def test_the_simplex_finds_the_least_sum_of_lengths_there_is():
    """As trying every numbering finds it, for small graphs of any shape that are joined up."""
    made = random.Random(7)
    for _ in range(60):
        links = [Link(made.randrange(head), head, made.randint(0, 2), made.randint(0, 4))
                 for head in range(1, 5)]  # fmt: skip
        links += [Link(*sorted(made.sample(range(5), 2)), made.randint(0, 2), made.randint(0, 4))
                  for _ in range(4)]  # fmt: skip
        for centred in (False, True):
            found = network_simplex(5, links, centred)
            assert min(found) == 0 and _cost(found, links) == _least(links)


def _cost(at, links):
    assert all(at[one.head] - at[one.tail] >= one.least for one in links)
    return sum(one.weight * (at[one.head] - at[one.tail]) for one in links)


def _least(links):
    fits = (at for at in itertools.product(range(9), repeat=5)
            if all(at[one.head] - at[one.tail] >= one.least for one in links))  # fmt: skip
    return min(_cost(at, links) for at in fits)


@pytest.mark.parametrize("seed", range(40))
def test_any_graph_without_a_cycle_has_its_nodes_apart_and_its_edges_down(seed):
    count, edges = _any_graph(seed)
    downward = [tuple(sorted(edge)) for edge in edges]
    middles = lay_out(count, downward).nodes
    pairs = itertools.combinations(middles, 2)
    assert all(up != high or abs(x - other) >= 72 for (x, up), (other, high) in pairs)
    assert all(middles[tail][1] > middles[head][1] for tail, head in downward)


@pytest.mark.parametrize("seed", range(40))
def test_any_graph_at_all_has_each_edge_go_from_its_first_node_to_its_second(seed):
    count, edges = _any_graph(seed)
    placed = lay_out(count, edges)
    for (tail, head), (points, tip) in zip(edges, placed.edges, strict=True):
        assert math.dist(points[0], placed.nodes[tail]) < 27.1
        assert math.dist(tip, placed.nodes[head]) < 27.1


def _any_graph(seed):
    made = random.Random(seed)
    count = made.randint(4, 11)
    return count, [tuple(made.sample(range(count), 2)) for _ in range(made.randint(3, 16))]
