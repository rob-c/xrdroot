"""``TF2`` and ``TF3`` over a box, against what ROOT 6.40.04 answers on an arm64 Mac."""

from __future__ import annotations

import platform
from ctypes import c_double
from typing import Any

import pytest
from pymaths.contraction import contracts

import xrdroot.pyroot as ROOT

#: ROOT fuses a product into the sum after it on arm64 alone: elsewhere a few roundings more.
REL = 0.0 if contracts(platform.machine()) else 1e-11


def near(found: Any, value: Any) -> bool:
    return bool(found == pytest.approx(value, rel=REL, abs=0.0))


def test_points_of_two_variables_are_drawn_from_the_integral_of_each_cell():
    function = ROOT.TF2("f", "x*exp(-y)+0.1", 0, 3, -1, 2)
    function.SetNpx(7)
    function.SetNpy(5)
    rng = ROOT.TRandom3(4)
    assert near(function.GetRandom2(rng=rng), (1.7195300913653697, 1.9403728728182612))
    assert near(function.GetRandom2(rng=rng), (1.7600708630763333, -0.2963828050065786))


def test_points_of_three_variables_are_drawn_from_the_middle_of_each_cell(capsys):
    """Each axis by a number of its own, where two variables share one with the cell's."""
    function = ROOT.TF3("g", "x*exp(-y)+z", 0, 3, -1, 2, 0, 3)
    for axis, count in (("x", 7), ("y", 9), ("z", 5)):
        getattr(function, f"SetNp{axis}")(count)
    rng, seen = ROOT.TRandom3(4), [c_double(), c_double(), c_double()]
    for _ in range(6):  # ROOT had drawn three points of two variables before these
        rng.Rndm()
    first = function.GetRandom3(*seen, rng)
    assert near(first, (0.26101525633462835, -0.76742372522130609, 2.7585337234195322))
    assert [one.value for one in seen] == list(first)
    second = function.GetRandom3(rng=rng)
    assert near(second, (0.48919893122677288, 0.6587581515777855, 0.73470355602912607))
    assert capsys.readouterr().err == ""


def test_a_function_negative_in_the_middle_of_a_cell_is_drawn_by_its_size(capsys):
    below = ROOT.TF3("below", "x-1", 0, 2, 0, 1, 0, 1)
    below.SetNpx(2)
    assert 0 <= below.GetRandom3(rng=ROOT.TRandom3(1))[0] <= 2
    said = "Warning in <TF3::GetRandom3>: function:below has 900 negative values: abs assumed"
    assert said in capsys.readouterr().err


def test_a_function_of_nought_draws_nothing_and_says_so(capsys):
    """What was to hold the point is left as it was."""
    x, y = c_double(5), c_double(6)
    assert ROOT.TF2("nought", "0*x*y", 0, 1, 0, 1).GetRandom2(x, y) == (0.0, 0.0)
    assert (x.value, y.value) == (5.0, 6.0)
    assert "Error in <TF2::GetRandom2>: Integral of function is zero" in capsys.readouterr().err


class Given:
    """A generator whose numbers are known."""

    def __init__(self, *numbers: float) -> None:
        self.numbers = iter(numbers)

    def rndm(self) -> float:
        return next(self.numbers)


def test_a_number_on_the_edge_of_two_cells_picks_the_upper_one():
    flat = ROOT.TF2("flat", "1+0*x*y", 0, 4, 0, 1)
    flat.SetNpx(4)
    flat.SetNpy(1)
    assert flat.GetRandom2(rng=Given(0.5, 0.25)) == (2.0, 0.25)
    assert flat.GetRandom2(rng=Given(0.625, 0.25)) == (2.5, 0.25)


def test_an_integral_that_gives_out_says_how_far_it_came(capsys):
    spike = ROOT.TF2("spike", "1/(1e-9+abs(x-0.3)+abs(y-0.2))", 0, 1, 0, 1)
    assert near(spike.Integral(0, 1, 0, 1, 1e-13), 2.4941741507191195)
    assert capsys.readouterr().err == (
        "Warning in <TF2::Integral>: failed for spike code=1, maxpts=100000, epsrel=1e-13, "
        "nfnevl=99977, relerr=2.83427e-08 \n"
    )


def test_a_tolerance_of_nought_is_the_one_every_integrator_starts_with():
    function = ROOT.TF3("g", "x*y+z", 0, 1, 0, 1, 0, 1)
    assert function.Integral(0, 1, 0, 1, 0, 1, 0) == pytest.approx(0.75, rel=1e-12)


@pytest.mark.parametrize(("formula", "value"), [("x*y", 0.25), ("0*x*y", 0.0)])
def test_an_integral_is_by_the_rule_a_program_made_the_default(formula, value):
    options = ROOT.Math.IntegratorMultiDimOptions
    options.SetDefaultIntegrator("Plain")
    options.SetDefaultNCalls(1000)
    try:
        found = ROOT.TF2("f", formula, 0, 1, 0, 1).Integral(0, 1, 0, 1)
    finally:
        options.SetDefaultIntegrator("Adaptive")
        options.SetDefaultNCalls(100000)
    assert found == pytest.approx(value, abs=0.05)
    assert value == 0.0 or found != value
