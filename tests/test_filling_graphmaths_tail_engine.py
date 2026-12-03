"""``filling``'s two odd corners, and the walk ``graphmaths`` takes when points are out of order.

An **integer** histogram saturates, and ``TH1::Fill`` of several entries at once is not the same as
filling them one at a time: ROOT adds each weight to the bin it lands in, and the bin saturates at
``Int_t``'s ends. A run of weights of one sign can be summed and clipped at the end; a run of both
signs may leave the limit and come back, so it has to be walked. That walk is ``filling``'s line
141, and it needs an integer histogram filled with weights of both signs in one call, which no test

A **profile** booked with a value range drops what falls outside it - and a NaN - before it counts
the entry at all: ROOT's ``TProfile::Fill`` tests ``fYmin <= y && y <= fYmax`` first. Both the array
fill and the one-entry fill have that guard, and neither had a test with a range: 9.0 in a profile
booked 0 to 5 counts, 20.0 and a NaN do not.

A ``TProfile2D`` filled one entry at a time adds a **cross moment** - ``fTsumwxy`` - which the array
fill never built, so ``one_terms``' two-coordinate line was never reached: at (2, 3) weighted 1 it
is 6.

``graphmaths``'s last three are ``Eval``'s walk, which only runs when the points are **not** in
increasing order (a sorted graph is answered by one binary search). Its arms: no point above
``x``, so the low side becomes both; no point below it, symmetrically; and two nearest points at the
same ``x``, where no slope can be drawn and ROOT answers the lower one's ``y``.

Measured on the graph ``y = x`` written as x = 2, 0, 1: ``Eval(-5)`` is -5, ``Eval(9)`` is 9 and
``Eval(0)`` is 0 - the line runs on past both ends, through the two nearest points.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from xrdroot import graphmaths
from xrdroot.filling import fill_profile_one, one_terms
from xrdroot.graph import Graph
from xrdroot.hist import Histogram
from xrdroot.profile import Profile


def test_an_integer_histogram_filled_with_both_signs_walks_them_in_turn() -> None:
    """Steps of both signs cannot be summed first: the bin may leave and come back."""
    hist = Histogram.book("i", (2, 0.0, 2.0), kind="I")
    hist.fill([0.5, 0.5, 0.5], weight=[3, -5, 4])
    assert hist.values().tolist() == [2, 0]
    assert hist.entries == 3.0


def test_a_single_sign_run_of_integer_weights_saturates_at_the_storage_s_end() -> None:
    """The clipped sum is only equal to the walk for one sign, which is why the fast path checks."""
    hist = Histogram.book("i", (2, 0.0, 2.0), kind="I")
    hist.fill([0.5, 0.5], weight=[-3, -5])
    assert hist.values().tolist() == [-8, 0]


def test_a_profile_booked_with_a_value_range_drops_what_falls_outside_it() -> None:
    """ROOT tests the range first: 9.0 is in, 20.0 and a NaN are not, so one entry is kept."""
    profile = Profile.book("p", (2, 0.0, 2.0), value_range=(0.0, 10.0))
    profile.fill([0.5, 0.5, 0.5], [9.0, 20.0, math.nan])
    assert profile.entries == 1.0
    assert profile.values().tolist() == [9.0, 0.0]
    assert profile.members["fTsumwy"] == pytest.approx(9.0)


def test_the_one_entry_fill_drops_an_out_of_range_value_and_counts_nothing() -> None:
    """The single-entry path returns the bin it would fill and leaves that bin's sums alone."""
    profile = Profile.book("p", (2, 0.0, 2.0), value_range=(0.0, 10.0))
    assert fill_profile_one(profile, [0.5], 20.0, 1.0) == 1
    assert profile.entries == 0.0


def test_the_one_entry_fill_of_a_counted_value_adds_its_sums_and_its_moment() -> None:
    """Inside the axis, so the moments are added too - the branch the array fill does not take."""
    profile = Profile.book("p", (2, 0.0, 2.0))
    assert fill_profile_one(profile, [0.5], 3.0, 1.0) == 1
    assert profile.entries == 1.0
    assert profile.values().tolist() == [3.0, 0.0]
    assert profile.members["fTsumwy"] == pytest.approx(3.0)
    assert profile.members["fTsumwy2"] == pytest.approx(9.0)


def test_a_two_coordinate_entry_adds_a_cross_moment() -> None:
    """``fTsumwxy`` is the product, which only an entry with two coordinates has: ``w*x``,
    whose last factor ``y`` is multiplied in as the sum adds it, as ROOT's ``+=`` does."""
    terms = dict(one_terms(1.0, (2.0, 3.0)))
    assert terms["fTsumwxy"] == (2.0, 3.0)
    assert terms["fTsumwx"] == (1.0, 2.0)
    assert terms["fTsumwy"] == (1.0, 3.0)
    assert terms["fTsumw"] == (1.0, None)


def test_a_profile_of_two_axes_fills_one_entry_into_the_cross_moment_it_keeps() -> None:
    """The same through ``TProfile2D``: a value per cell, four sums, one count, and a stored 4.0."""
    profile = Profile.book("p2", (2, 0.0, 2.0), (2, 0.0, 2.0))
    assert fill_profile_one(profile, [0.5, 1.5], 4.0, 1.0) == 9
    assert profile.entries == 1.0
    assert profile.values().tolist() == [[0.0, 4.0], [0.0, 0.0]]
    assert profile.members["fTsumwz"] == pytest.approx(4.0)


def _unsorted() -> Any:
    """The line ``y = x`` written out of order, which is the only way ``Eval`` walks its points."""
    return Graph.new("walked", [2.0, 0.0, 1.0], [2.0, 0.0, 1.0])


def test_evaluating_below_every_point_extrapolates_along_the_lowest_line() -> None:
    """Past the low end ROOT runs on along the lowest two points - for ``y = x``, ``y = x``."""
    assert graphmaths.evaluate(_unsorted(), -5.0) == -5.0


def test_evaluating_above_every_point_extrapolates_along_the_highest_line() -> None:
    """And past the high end: the branch where no point is above, so the low side becomes both."""
    assert graphmaths.evaluate(_unsorted(), 9.0) == 9.0


def test_evaluating_on_a_point_answers_that_point() -> None:
    """The earliest point with that exact x wins, which is the walk's first arm."""
    assert graphmaths.evaluate(_unsorted(), 0.0) == 0.0


def test_a_graph_whose_two_nearest_points_share_an_x_answers_the_first_of_them() -> None:
    """No slope can be drawn between two points at one x, so ROOT answers the lower one's y."""
    doubled = Graph.new("doubled", [1.0, 1.0], [7.0, 9.0])
    assert graphmaths.evaluate(doubled, 5.0) == 9.0


def test_a_graph_of_one_point_has_no_area() -> None:
    """``Integral`` of a range shorter than two points is 0: a polygon needs a side."""
    assert Graph.new("one", [1.0], [2.0]).integral() == 0.0


def test_an_integral_whose_range_runs_backwards_has_no_area() -> None:
    """``Integral(2, 1)`` asks for nothing, and ROOT's ``first >= last`` guard answers 0."""
    found = Graph.new("g", [0.0, 1.0, 2.0], [0.0, 10.0, 40.0])
    assert found.integral(1, 1) == 0.0
    assert found.integral(2, 1) == 0.0


def test_sorting_a_layered_graph_moves_every_layer_with_its_points() -> None:
    """A ``TGraphMultiErrors`` keeps a layer of y errors per point, and sorting must carry them."""
    row = {
        "TNamed": {"fName": "m", "fTitle": ""},
        "_core": {"fNpoints": 2, "fX": [1.0, 0.0], "fY": [3.0, 4.0]},
        "fEyL": [[0.1, 0.2]],
        "fEyH": [[0.3, 0.4]],
    }
    graph = Graph("TGraphMultiErrors", row)
    graph.sort()
    assert graph.x.tolist() == [0.0, 1.0]
    assert np.asarray(graph.members["fEyL"]).tolist() == [[0.2, 0.1]]
    assert np.asarray(graph.members["fEyH"]).tolist() == [[0.4, 0.3]]
