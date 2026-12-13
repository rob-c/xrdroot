"""``TGraphQQ`` and ``TF1::GetQuantiles``: the numbers ROOT 6.40.04 prints, and the line drawn."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.graphics import hook

X = [3, 1, 2.5, 0.2, -1, 4, 0.7, 0.9, 1.1, -0.3, 2.2, 0.05]
Y = [0.1, 0.5, -0.3, 2, 1.2, 0.9, -1]
REL = 1e-12


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def quartiles(graph) -> list[float]:
    return [graph.GetXq1(), graph.GetXq2(), graph.GetYq1(), graph.GetYq2()]


def near(*values: float):
    return pytest.approx(values, rel=REL, abs=1e-15)


def test_data_are_held_to_a_normal_distribution_by_its_own_quantiles() -> None:
    f = ROOT.TF1("f", "TMath::Gaus(x,0,1)", -10, 10)
    graph = ROOT.TGraphQQ(12, X, f)
    assert quartiles(graph) == near(-0.67448975019608171, 0.67448975019608171, 0.1625, 2.275)
    assert graph.GetY().tolist() == sorted(X)
    assert graph.GetX()[:3].tolist() == near(
        -1.6350392668017106, -1.113937215356688, -0.79163860774337447
    )
    assert (graph.GetF(), graph.GetName(), graph.GetTitle()) == (f, "Graph", "Graph")


def test_data_are_held_to_any_other_by_its_integral() -> None:
    f = ROOT.TF1("e", "exp(-x)", 0, 10)
    many, few = ROOT.TGraphQQ(12, X, f), ROOT.TGraphQQ(7, Y, f)
    assert quartiles(many) == near(0.2876599540268216, 1.3861507831874662, 0.1625, 2.275)
    assert many.GetX()[11] == pytest.approx(3.1770020429476751, rel=REL)
    assert few.GetX()[0] == pytest.approx(0.090140685625766853, rel=REL)


def test_a_distribution_may_be_given_later() -> None:
    graph = ROOT.TGraphQQ(7, Y)
    assert quartiles(graph) == [0.0] * 4
    assert graph.GetX().tolist() == [0.0] * 7
    graph.SetFunction(None)
    graph.SetFunction(ROOT.TF1("f", "gaus", -10, 10))
    assert graph.GetX()[0] == pytest.approx(-1.3644887481703281, rel=REL)
    assert ROOT.TGraphQQ().GetN() == 0


def test_two_data_sets_are_held_to_each_other_the_longer_interpolated() -> None:
    more = ROOT.TGraphQQ(12, X, 7, Y)
    assert quartiles(more) == near(0.1625, 2.275, -0.1, 1.05)
    assert more.GetX()[:3].tolist() == near(-1, -0.0083333333333333558, 0.53333333333333321)
    less = ROOT.TGraphQQ(7, Y, 12, X)  # whose longer set ROOT leaves in the order it came
    assert quartiles(less) == near(0.775, 0.75, -0.1, 1.05)
    assert less.GetX()[:3].tolist() == near(3, 2.25, -0.6)
    same = ROOT.TGraphQQ(7, Y, 7, X)
    assert quartiles(same) == near(0.45, 2.75, -0.1, 1.05)
    assert same.GetX().tolist() == sorted(X[:7])


def test_the_line_through_the_quartiles_is_painted_over_the_points() -> None:
    hook.install()
    canvas = ROOT.TCanvas("k", "", 700, 500)
    graph = ROOT.TGraphQQ(12, X, ROOT.TF1("f", "TMath::Gaus(x,0,1)", -10, 10))
    graph.Draw("AP")
    (found, option), *lines = graph.pieces(canvas)
    assert (found, option) == (graph, "AP")
    assert [line.GetLineStyle() for line, _ in lines] == [2, 1, 2]
    middle = lines[1][0]
    assert [middle.GetX1(), middle.GetX2(), middle.GetY1(), middle.GetY2()] == quartiles(graph)
    assert lines[0][0].GetY1() == pytest.approx(-1.5)  # where the line leaves by the frame's foot
    assert graph.GetXaxis().GetTitle() == "theoretical quantiles"
    assert graph.GetYaxis().GetTitle() == "data quantiles"


def test_two_data_sets_name_no_axis_and_a_line_with_no_slope_is_not_drawn(capsys) -> None:
    hook.install()
    canvas = ROOT.TCanvas("k", "", 700, 500)
    same = ROOT.TGraphQQ(7, Y, 7, X)
    level = ROOT.TGraphQQ(4, [1, 1, 1, 1], 4, [1, 2, 3, 4])
    empty = ROOT.TGraphQQ()
    for graph in (same, level, empty):
        graph.Draw("P SAME")
    assert len(same.pieces(canvas)) == 4
    assert same.GetXaxis().GetTitle() == ""
    assert len(level.pieces(canvas)) == 1
    assert empty.pieces(canvas) == []
    assert "2nd dataset or theoretical function not specified" in capsys.readouterr().err


def test_a_negative_function_is_taken_at_its_size_and_one_of_nothing_has_no_quantiles(
    capsys,
) -> None:
    found = [0.0] * 3
    cube = ROOT.TF1("cube", "x*x*x", -1, 1)
    assert cube.GetQuantiles(3, found, [0.01, 0.25, 0.9]) == 3
    assert found == near(-0.98342023212968499, -0.84017327131593589, 0.9457420000658685)
    assert ROOT.TF1("none", "0*x", 0, 1).GetQuantiles(3, found, [0.1, 0.2, 0.3]) == 0
    assert capsys.readouterr().err.splitlines() == [
        "Warning in <TF1::GetQuantiles>: function:cube has 50 negative values: abs assumed",
        "Error in <TF1::GetQuantiles>: Integral of function is zero",
    ]
