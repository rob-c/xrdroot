"""``TMVA::ROCCurve`` in each of the five ways it is made, against ROOT 6.40.04's numbers."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT

SIGNAL, BACKGROUND = [0.9, 0.4, 0.7, 0.4], [0.1, 0.4, 0.8]
#: What each signal and each background event weighs.
HEAVY, LIGHT = [1.0, 0.5, 2.0, 0.25], [1.0, 0.5, 0.25]
#: The area, the signal efficiency where the background's is 0.3, and the fourth point.
WEIGHTED = (0.8857142857142858, 0.8366666666666667, (0.8666666666666667, 0.5714285714285714))
MADE = {
    "two": (0.6666666666666666, 0.475, (0.75, 0.3333333333333333)),
    "two weighted": WEIGHTED,
    "flags": (0.6666666666666666, 0.475, (0.75, 0.3333333333333333)),
    "flags weighted": WEIGHTED,
    "tuples": (0.9238095238095239, 0.97, (0.9333333333333333, 0.8571428571428571)),
}


def made(way: str):
    vector = ROOT.std.vector
    outputs, flags = [*SIGNAL, *BACKGROUND], [True] * 4 + [False] * 3
    weights = [*HEAVY, *LIGHT]
    tuples = vector["tuple<float,float,bool>"]()
    for one in sorted(zip(outputs, weights, flags, strict=True)):
        tuples.emplace_back(*one)
    floats = vector["float"]
    given = {
        "two": (floats(SIGNAL), floats(BACKGROUND)),
        "two weighted": tuple(map(floats, (SIGNAL, BACKGROUND, HEAVY, LIGHT))),
        "flags": (floats(outputs), vector["bool"](flags)),
        "flags weighted": (floats(outputs), vector["bool"](flags), floats(weights)),
        "tuples": (tuples,),
    }
    return ROOT.TMVA.ROCCurve(*given[way])


@pytest.mark.parametrize("way", list(MADE))
def test_a_curve_has_roots_area_and_efficiencies(way):
    area, efficiency, points = MADE[way]
    curve = made(way)
    assert curve.GetROCIntegral() == pytest.approx(area, rel=1e-15)
    assert curve.GetEffSForEffB(0.3) == pytest.approx(efficiency, rel=1e-14)
    graph = curve.GetROCCurve()
    assert graph.GetN() == 9
    assert (graph.GetPointX(3), graph.GetPointY(3)) == pytest.approx(points, rel=1e-15)


def test_a_curve_of_two_points_is_its_two_ends():
    curve = made("two")
    assert curve.GetROCIntegral(2) == 0.5
    assert curve.GetROCCurve(2).GetN() == 2


def test_a_curves_events_are_told_in_its_order():
    first = made("tuples").GetMvas()[0]
    assert (first[0], first[1], first[2]) == (pytest.approx(0.1, rel=1e-7), 1.0, False)
