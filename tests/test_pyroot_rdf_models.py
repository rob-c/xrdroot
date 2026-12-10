"""A histogram given to a frame as its model is ROOT's model of it: name, title and bins.

ROOT converts the ``TH1D`` given to ``Histo1D`` to a ``TH1DModel``, and books the result
from what that keeps. Each test states what ROOT 6.40.04 gives for a frame of ten entries,
``x0`` the entry's number and ``x1 = x0/2 + 1/4``: the model's own entry, its axes' titles,
its squared weights, the range set on its axis, its minimum and its line's colour are none of
them the result's - while a model given as the constructor's arguments titles every axis, the
ones the histogram is not binned along too.
"""

from __future__ import annotations

from typing import Any

import numpy as np

import xrdroot.pyroot as ROOT
from xrdroot.hist import Histogram
from xrdroot.profile import Profile
from xrdroot.pyroot.rdf.histmodels import of_histogram


def _frame() -> Any:
    return ROOT.RDataFrame(10).Define("x0", "rdfentry_ * 1.0").Define("x1", "x0 * 0.5 + 0.25")


def _titles(hist: Any) -> list[str]:
    return [hist.GetXaxis().GetTitle(), hist.GetYaxis().GetTitle(), hist.GetZaxis().GetTitle()]


def test_a_histogram_as_a_model_gives_its_name_title_and_bins_and_nothing_else() -> None:
    """ROOT: ``TH1D 'h1' 'one'``, its axes untitled, line colour 602, no squared weights, ten
    entries, the whole axis in range and no minimum stored."""
    model = ROOT.TH1D("h1", "one;x;y", 5, 0.0, 10.0)
    model.SetLineColor(ROOT.kRed)
    model.Sumw2()
    model.Fill(1.0)
    model.GetXaxis().SetRange(2, 3)
    model.SetMinimum(-3.0)
    filled = _frame().Histo1D(model, "x0").GetValue()
    assert (filled.ClassName(), filled.GetName(), filled.GetTitle()) == ("TH1D", "h1", "one")
    assert _titles(filled) == ["", "", ""]
    assert (filled.GetLineColor(), filled.GetSumw2N(), filled.GetEntries()) == (602, 0, 10.0)
    assert (filled.GetXaxis().GetFirst(), filled.GetXaxis().GetLast()) == (1, 5)
    assert filled.GetMinimumStored() == -1111.0
    assert (model.GetEntries(), model.GetXaxis().GetTitle()) == (1.0, "x")  # left as it was


def test_a_model_of_uneven_bins_keeps_their_edges() -> None:
    """ROOT, of ``TH1D("hv", "var;x", 3, {0, 1, 4, 10})``: three bins at 0, 1, 4 and 10."""
    model = ROOT.TH1D("hv", "var;x", 3, np.array([0.0, 1.0, 4.0, 10.0]))
    axis = _frame().Histo1D(model, "x0").GetXaxis()
    assert [axis.GetBinLowEdge(at) for at in (1, 2, 3)] == [0.0, 1.0, 4.0]
    assert (axis.GetNbins(), axis.GetBinUpEdge(3), axis.GetTitle()) == (3, 10.0, "")


def test_models_of_two_and_three_axes_are_untitled_too() -> None:
    """ROOT: ``TH2D 'two'`` of three uneven y bins, the second ending at 4, and ``TH3D
    'three'``, each of ten entries and no axis titled."""
    frame = _frame()
    edges = np.array([0.0, 1.0, 4.0, 10.0])
    two = frame.Histo2D(ROOT.TH2D("h2", "two;x;y;z", 5, 0.0, 10.0, 3, edges), "x0", "x1").GetValue()
    assert (two.ClassName(), two.GetTitle(), _titles(two)) == ("TH2D", "two", ["", "", ""])
    assert (two.GetNbinsY(), two.GetYaxis().GetBinUpEdge(2), two.GetEntries()) == (3, 4.0, 10.0)
    cube = ROOT.TH3D("h3", "three;x;y;z", 5, 0.0, 10.0, 4, 0.0, 8.0, 2, 0.0, 10.0)
    three = frame.Histo3D(cube, "x0", "x1", "x0").GetValue()
    assert (three.ClassName(), three.GetTitle(), _titles(three)) == ("TH3D", "three", ["", "", ""])
    assert three.GetEntries() == 10.0


def test_a_profile_as_a_model_keeps_the_range_it_averages_and_its_error_option() -> None:
    """ROOT: ``TProfile 'prof'`` from 0.5 to 3 with option ``s``, five entries - the values
    outside the range left out - and ``TProfile2D 'prof2'`` from 1 to 9, ``i``, nine."""
    frame = _frame()
    one = ROOT.TProfile("p1", "prof;x;mean", 5, 0.0, 10.0, 0.5, 3.0, "s")
    first = frame.Profile1D(one, "x0", "x1").GetValue()
    assert (first.ClassName(), first.GetTitle()) == ("TProfile", "prof")
    assert _titles(first) == ["", "", ""]
    assert (first.GetYmin(), first.GetYmax(), first.GetErrorOption()) == (0.5, 3.0, "s")
    assert first.GetEntries() == 5.0
    two = ROOT.TProfile2D("p2", "prof2;x;y;mean", 5, 0.0, 10.0, 4, 0.0, 8.0, 1.0, 9.0, "i")
    second = frame.Profile2D(two, "x0", "x1", "x0").GetValue()
    assert (second.ClassName(), second.GetTitle()) == ("TProfile2D", "prof2")
    assert (second.GetZmin(), second.GetZmax(), second.GetErrorOption()) == (1.0, 9.0, "i")
    assert (_titles(second), second.GetEntries()) == (["", "", ""], 9.0)


def test_the_constructors_arguments_title_the_axes_not_binned_along_too() -> None:
    """ROOT, of ``{"t1", "tuple;x;y", 5, 0., 10.}``: a y axis titled ``y``; of a profile's
    ``"tprof;x;mean"`` one titled ``mean``; and of a ``TH2D``'s ``"tuple2;x;y;z"`` a z."""
    frame = _frame()
    one = frame.Histo1D(("t1", "tuple;x;y", 5, 0.0, 10.0), "x0").GetValue()
    assert _titles(one) == ["x", "y", ""]
    profile = frame.Profile1D(("tp", "tprof;x;mean", 5, 0.0, 10.0, 0.5, 3.0, "s"), "x0", "x1")
    assert _titles(profile.GetValue()) == ["x", "mean", ""]
    two = frame.Histo2D(("t2", "tuple2;x;y;z", 5, 0.0, 10.0, 4, 0.0, 8.0), "x0", "x1").GetValue()
    assert _titles(two) == ["x", "y", "z"]


def test_the_model_of_a_histogram_is_the_arguments_of_its_constructor() -> None:
    even = Histogram.book("h", (5, 0.0, 10.0), [0.0, 1.0, 4.0], title="t;x;y")
    assert of_histogram(even) == ("h", "t", 5, 0.0, 10.0, 2, [0.0, 1.0, 4.0])
    ranged = Profile.book(
        "p", (5, 0.0, 10.0), title="p;x", value_range=(0.5, 3.0), error_option="s"
    )
    assert of_histogram(ranged) == ("p", "p", 5, 0.0, 10.0, 0.5, 3.0, "s")


def test_a_profile_of_two_or_three_axes_says_the_range_of_what_it_averages() -> None:
    """``TProfile2D::GetZmin`` and ``TProfile3D::GetTmin``, as ``TProfile::GetYmin``."""
    flat = ROOT.TProfile2D("p2", "", 5, 0.0, 10.0, 4, 0.0, 8.0, 1.0, 9.0)
    assert (flat.GetZmin(), flat.GetZmax()) == (1.0, 9.0)
    solid = ROOT.TProfile3D("p3", "", 2, 0.0, 1.0, 2, 0.0, 1.0, 2, 0.0, 1.0)
    assert (solid.GetTmin(), solid.GetTmax()) == (0.0, 0.0)
