"""``TCutG``: a polygon of the plane, points inside it, and histograms drawn within it.

``fit2d.C`` fills only the points ``IsInside`` its cut; ``hist018_TH2_cutg.C``
draws a histogram ``"col [cut]"``. The polygon's sums are ROOT's, worked
here on a unit square whose answers are known.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401
from pyrootsupport import expect
from xrdroot.pyroot.graphics.cutg import cut_drawn

#: A unit square, closed, anticlockwise.
SQUARE = (np.array([0.0, 1.0, 1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0, 1.0, 0.0]))


def square(name: str = "cut") -> Any:
    return ROOT.TCutG(name, 5, *SQUARE)


def test_a_point_is_inside_by_the_crossings_of_a_ray_from_it() -> None:
    cut = square()
    expect((cut.IsInside(0.5, 0.5), 1), (cut.IsInside(1.5, 0.5), 0), (cut.IsInside(0.5, -0.1), 0),
           (cut.IsInside(0.0, 0.5), 0), (cut.IsInside(1.0, 0.5), 1))  # fmt: skip
    # (a point on the left edge is out and one on the right in, as ROOT's crossing test has it)


def test_a_point_level_with_a_corner_is_where_root_s_crossing_test_puts_it() -> None:
    """ROOT reads a side as running from an end below the point to one level with it or above,
    so a point on a square's left or bottom is out and one on its top or right is in."""
    cut = square()
    levels = [(0.5, 0.5, 1), (0.5, 0.0, 0), (0.5, 1.0, 1), (0.0, 0.5, 0), (1.0, 0.5, 1),
              (0.0, 0.0, 0), (1.0, 0.0, 0), (0.0, 1.0, 0), (1.0, 1.0, 1)]  # fmt: skip
    expect(*[(cut.IsInside(x, y), inside) for x, y, inside in levels])


def test_a_cut_s_variables_are_empty_until_they_are_set() -> None:
    """ROOT's ``TString`` members start empty, which is what a cut with neither is refused by."""
    cut = square()
    expect((cut.GetVarX(), ""), (cut.GetVarY(), ""))


def test_a_cut_s_area_and_centre_are_its_polygon_s() -> None:
    cut = square()
    cx, cy = np.zeros(1), np.zeros(1)
    expect((cut.Area(), 1.0), (cut.Center(cx, cy), (0.5, 0.5)), (float(cx[0]), 0.5))


def test_a_cut_is_kept_by_name_and_a_new_one_of_that_name_replaces_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    first = square()
    first.SetVarX("px")
    first.SetVarY("py")
    second = square()
    expect((ROOT.gROOT.GetListOfSpecials().FindObject("cut"), second),
           ((first.GetVarX(), first.GetVarY()), ("px", "py")))  # fmt: skip
    assert "Replacing existing TCutG: cut" in capsys.readouterr().err


def filled() -> Any:
    h = ROOT.TH2F("h", "h", 4, -1, 3, 4, -1, 3)
    for i in range(1, 5):
        for j in range(1, 5):
            h.SetBinContent(i, j, 1.0)
    return h


def test_a_histogram_s_integral_within_a_cut_is_of_the_cells_whose_centres_it_holds() -> None:
    cut = ROOT.TCutG("big", 5, SQUARE[0] * 2 - 0.1, SQUARE[1] * 2 - 0.1)
    h = filled()
    assert (cut.IntegralHist(h), cut.IntegralHist(h, "width")) == (4.0, 4.0)


def test_a_histogram_drawn_with_a_cut_keeps_only_the_cells_inside_or_outside_it() -> None:
    ROOT.TCutG("big", 5, SQUARE[0] * 2 - 0.1, SQUARE[1] * 2 - 0.1)
    h = filled()
    inside, option = cut_drawn(h, "col [big]")
    outside, _ = cut_drawn(h, "col [-big]")
    unknown, _ = cut_drawn(h, "col [nothing]")
    expect((option, "col "), (float(inside.values().sum()), 4.0),
           (float(outside.values().sum()), 12.0),
           (float(unknown.values().sum()), 16.0), (cut_drawn(h, "col"), (h, "col")),
           (cut_drawn(ROOT.TH1F("one", "one", 2, 0, 1), "[big]")[1], ""))  # fmt: skip


def test_a_histogram_with_a_cut_is_painted(tmp_path: Any) -> None:
    square()
    ROOT.TCanvas("c", "c", 200, 200)
    filled().Draw("col [cut]")
    ROOT.gPad.SaveAs(str(tmp_path / "cut.png"))
    assert (tmp_path / "cut.png").exists()


def _square(name: str = "cut") -> Any:
    """A cut round the middle of :func:`_steps`."""
    made = ROOT.TCutG(name, 5)
    for i, (x, y) in enumerate(((1, 1), (3, 1), (3, 3), (1, 3), (1, 1))):
        made.SetPoint(i, x, y)
    return made


def _steps() -> Any:
    h = ROOT.TH2F("steps", "", 4, 0, 4, 4, 0, 4)
    for i in range(16):
        h.SetBinContent(i % 4 + 1, i // 4 + 1, i + 1)
    return h


INNER = [[False] * 4, [False, True, True, False], [False, True, True, False], [False] * 4]


@pytest.mark.parametrize(("option", "outside"), [("surf1 [cut]", False), ("lego2 [-cut]", True)])
def test_a_surface_drawn_with_a_cut_leaves_bins_out_and_keeps_their_contents(
    option: str, outside: bool
) -> None:
    cut, h = _square(), _steps()
    drawn, stripped = cut_drawn(h, option)
    assert "[" not in stripped and cut.GetName() == "cut"
    assert np.array_equal(~drawn.outside, np.array(INNER) != outside)
    assert np.array_equal(drawn.values(), h._xrd.values())


def test_a_function_of_two_variables_is_drawn_within_a_cut_as_the_histogram_it_fills() -> None:
    cut, f = _square(), ROOT.TF2("f", "x+y", 0, 4, 0, 4)
    f.SetNpx(4)
    f.SetNpy(4)
    drawn, _option = cut_drawn(f, "surf1 same bb [cut]")
    assert np.array_equal(~drawn.outside, INNER) and cut.IsInside(2, 2)
    flat, _option = cut_drawn(f, "col [cut]")
    assert np.array_equal(flat.values() != 0, INNER)


def test_a_cut_there_is_none_of_or_a_drawing_of_one_axis_is_drawn_whole() -> None:
    _square()
    h, line = _steps(), ROOT.TH1F("line", "", 4, 0, 4)
    assert cut_drawn(h, "surf1 [none]") == (h, "surf1 ")
    assert cut_drawn(line, "hist [cut]") == (line, "hist ")


@pytest.mark.parametrize(
    ("option", "first", "second"),
    [
        ("surf1 same", "surf1 ", "surf1 same"),
        ("SAME lego", " lego", "SAME lego"),
        ("col [same]", "col [same]", "col [same]"),
    ],
)
def test_a_histogram_drawn_same_on_a_pad_as_it_was_made_has_axes_of_its_own(
    option: str, first: str, second: str
) -> None:
    """``TH1::Draw``: there is nothing to be the same as, unless ``same`` is a cut's name."""
    canvas = ROOT.TCanvas("first", "", 200, 200)
    _steps().Draw(option)
    _steps().Draw(option)
    options = [one for _obj, one in canvas.primitives]
    assert options == ([first] if "[" in option else [first, second])
