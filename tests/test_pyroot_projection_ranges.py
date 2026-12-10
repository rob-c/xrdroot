"""Projections of histograms whose axes have ranges set on them, as ROOT 6.40.04 makes them.

Every number asserted here is one ROOT printed: a macro filled the same histograms from the
same pattern - no random stream in it - set the same ranges with ``TAxis::SetRange``, and
printed each projection's name, axis, entries and every cell, flow bins and all. roottest's
``runProjections`` compares the same projections with each other and passes with these.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def cube(ranged: bool = False) -> Any:
    """ROOT's ``TH3F("cube", ...)`` of 5 by 4 by 3 bins, filled four hundred times."""
    made = ROOT.TH3F("cube", "cube", 5, 0.0, 1.0, 4, 0.0, 2.0, 3, -1.0, 1.0)
    for i in range(400):
        x = abs(math.sin(0.37 * i)) * 1.2 - 0.1
        y = abs(math.cos(0.53 * i)) * 2.4 - 0.2
        made.Fill(x, y, math.sin(0.71 * i) * 1.2)
    if ranged:
        made.GetXaxis().SetRange(2, 4)
        made.GetYaxis().SetRange(2, 3)
        made.GetZaxis().SetRange(1, 2)
    return made


def plane(ranged: bool = False) -> Any:
    """ROOT's ``TH2D("plane", ...)`` of 6 by 4 bins, filled three hundred times."""
    made = ROOT.TH2D("plane", "plane", 6, 0.0, 3.0, 4, -1.0, 1.0)
    for i in range(300):
        made.Fill(abs(math.sin(0.41 * i)) * 3.6 - 0.3, math.sin(0.67 * i) * 1.2)
    if ranged:
        made.GetXaxis().SetRange(2, 5)
        made.GetYaxis().SetRange(2, 3)
    return made


def cells(made: Any) -> list[float]:
    return [made.GetBinContent(cell) for cell in range(made.GetNcells())]


def axis(made: Any, letter: str = "X") -> tuple[int, float, float]:
    found = getattr(made, f"Get{letter}axis")()
    return found.GetNbins(), found.GetXmin(), found.GetXmax()


def test_project3d_keeps_one_axis_over_the_bins_selected_on_all_three() -> None:
    x = cube(ranged=True).Project3D("x")
    assert (x.GetName(), x.GetTitle(), axis(x)) == ("cube_x", "cube x projection", (3, 0.2, 0.8))
    assert cells(x) == [0, 5, 7, 8, 0]
    assert x.GetEntries() == 20
    assert x.GetStats()[:4] == pytest.approx([20, 20, 10.6, 6.12], rel=1e-12)


def test_project3d_keeps_two_axes_each_cut_to_its_range() -> None:
    h3 = cube(ranged=True)
    yx = h3.Project3D("yx")
    assert (axis(yx), axis(yx, "Y")) == ((3, 0.2, 0.8), (2, 0.5, 1.5))
    assert cells(yx) == [0, 0, 0, 0, 0, 0, 2, 4, 3, 0, 0, 3, 3, 5, 0, 0, 0, 0, 0, 0]
    zy = h3.Project3D("zy")
    assert axis(zy) == (2, 0.5, 1.5)
    assert axis(zy, "Y") == pytest.approx((2, -1.0, 1 / 3), rel=1e-15)
    assert cells(zy) == [0, 0, 0, 0, 0, 3, 9, 0, 0, 6, 2, 0, 0, 0, 0, 0]
    assert zy.GetEntries() == 20


def test_project3d_keeps_the_original_axes_when_its_option_has_an_o() -> None:
    h3 = cube(ranged=True)
    x = h3.Project3D("d_xo")
    assert (x.GetName(), axis(x)) == ("cube_d_x", (5, 0.0, 1.0))
    assert cells(x) == [0, 0, 5, 7, 8, 0, 0]
    yx = h3.Project3D("f_yxo")
    assert (yx.GetName(), axis(yx), axis(yx, "Y")) == ("cube_f_yx", (5, 0.0, 1.0), (4, 0.0, 2.0))
    assert [yx.GetBinContent(bx, by) for by in (2, 3) for bx in (2, 3, 4)] == [2, 4, 3, 3, 3, 5]
    assert yx.GetEntries() == 20


def test_project3d_leaves_the_underflow_or_the_overflow_out_and_keeps_errors_when_told() -> None:
    h3 = cube()
    no_under = h3.Project3D("a_xNUF")
    assert no_under.GetName() == "cube_a_x"
    assert cells(no_under) == [18, 31, 35, 38, 45, 61, 82]
    assert no_under.GetEntries() == 310
    no_over = h3.Project3D("b_yNOF")
    assert cells(no_over) == [12, 38, 29, 38, 54, 69]
    assert no_over.GetEntries() == 240
    neither = h3.Project3D("c_zyNUFNOF")
    assert (neither.GetName(), neither.GetEntries()) == ("cube_c_zy", 118)
    kept = h3.Project3D("xze")
    assert (kept.GetName(), kept.GetSumw2N(), kept.GetEntries()) == ("cube_xz", 35, 172)
    assert h3.Project3D("xz").GetSumw2N() == 0


def test_a_th3_is_projected_along_one_axis_whatever_ranges_the_other_two_have() -> None:
    h3 = cube(ranged=True)
    px = h3.ProjectionX()  # every bin of y and z and their flow, whatever their ranges
    assert (px.GetName(), px.GetTitle()) == ("cube_px", "cube ( Projection X )")
    assert (axis(px), cells(px), px.GetEntries()) == ((3, 0.2, 0.8), [0, 45, 49, 59, 0], 153)
    py = h3.ProjectionY("namedy")
    assert (py.GetName(), py.GetTitle()) == ("namedy", "cube ( Projection Y )")
    assert (axis(py), cells(py), py.GetEntries()) == ((2, 0.5, 1.5), [0, 56, 67, 0], 123)
    assert (h3.ProjectionY().GetName(), h3.ProjectionZ().GetName()) == ("cube_py", "cube_pz")
    assert cells(h3.ProjectionZ()) == [0, 88, 72, 0]


def test_a_th3_is_projected_over_the_bins_asked_of_the_other_two_axes() -> None:
    h3 = cube(ranged=True)
    pz = h3.ProjectionZ("pz1", 1, 5, 1, 4)  # every bin and no flow
    assert (pz.GetTitle(), pz.GetEntries()) == ("cube ( Projection Z )", 88)
    assert cells(pz) == [0, 50, 38, 0]
    assert cells(h3.ProjectionX("pxc", 2, 3, 0, 2)) == [0, 8, 9, 10, 0]
    # two bins that name no range are all of the axis, as by default
    assert cells(h3.ProjectionX("px00", 0, 0, 0, 0)) == cells(h3.ProjectionX())


def test_a_th3s_projection_reads_e_and_o_in_its_option() -> None:
    h3 = cube(ranged=True)
    kept = h3.ProjectionY("pye", 0, -1, 0, -1, "e")
    assert (cells(kept), kept.GetSumw2N(), kept.GetEntries()) == ([0, 56, 67, 0], 4, 123)
    whole = h3.ProjectionZ("pzo", 0, -1, 0, -1, "o")
    assert (axis(whole), whole.GetEntries()) == ((3, -1.0, 1.0), 160)
    assert cells(whole) == [0, 88, 72, 0, 0]
    assert whole.GetStats()[:4] == pytest.approx([160, 160, -176 / 3, 352 / 9], rel=1e-12)


def test_a_th2_is_projected_within_the_ranges_set_on_its_axes() -> None:
    h2 = plane(ranged=True)
    px = h2.ProjectionX()
    assert (px.GetName(), axis(px), cells(px)) == ("plane_px", (4, 0.5, 2.5), [0, 8, 8, 9, 8, 0])
    assert px.GetEntries() == 33
    assert px.GetStats()[:4] == pytest.approx([33, 33, 49.75, 85.0625], rel=1e-12)
    py = h2.ProjectionY()
    assert (py.GetName(), axis(py), cells(py)) == ("plane_py", (2, -0.5, 0.5), [0, 17, 16, 0])
    assert cells(h2.ProjectionX("px23", 2, 3)) == [0, 8, 8, 9, 8, 0]
    every = h2.ProjectionY("py07", 0, 7)  # bins asked for are summed, not the x axis's range
    assert (cells(every), every.GetEntries()) == ([0, 39, 42, 0], 81)
    assert every.GetStats()[:4] == pytest.approx([81, 81, 0.75, 5.0625], rel=1e-12)


def test_a_th2s_projection_reads_e_and_o_in_its_option_and_not_in_the_name_of_a_cut() -> None:
    h2 = plane(ranged=True)
    whole = h2.ProjectionX("pxo", 0, -1, "o")
    assert (axis(whole), cells(whole)) == ((6, 0.0, 3.0), [0, 0, 8, 8, 9, 8, 0, 0])
    kept = h2.ProjectionY("pye", 0, -1, "e")
    assert (cells(kept), kept.GetSumw2N(), kept.GetEntries()) == ([0, 17, 16, 0], 4, 33)
    named = h2.ProjectionX("pcut", 0, -1, "[one]")  # the cut's name has an o and an e in it
    assert (axis(named), named.GetSumw2N()) == ((4, 0.5, 2.5), 0)


def test_the_sums_of_a_histogram_with_a_range_are_of_the_bins_in_range() -> None:
    h2 = plane()
    whole = h2.GetStats()
    h2.GetXaxis().SetRange(2, 5)
    h2.GetYaxis().SetRange(2, 3)
    assert h2.GetStats()[:4] == pytest.approx([33, 33, 49.75, 85.0625], rel=1e-12)
    h2.GetXaxis().SetRange()
    h2.GetYaxis().SetRange()
    assert h2.GetStats() == whole
