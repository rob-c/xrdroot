"""``THLimitsFinder`` through ROOT's name: the by-reference limits macros call."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.pycint.execute import run_source


def test_optimize_limits_keeps_the_integer_range_around_a_large_central_value() -> None:
    central = 3711308690032
    new_bins = Cell(-1, "int")
    xmin = Cell(float(central - 5), "double")
    xmax = Cell(float(central + 5), "double")
    ROOT.THLimitsFinder.OptimizeLimits(10, new_bins, xmin, xmax, True)
    assert (new_bins.value, xmin.value, xmax.value) == (
        10,
        3711308690022.0,
        3711308690042.0,
    )


def test_optimize_limits_rounds_a_decimal_range_to_whole_bins() -> None:
    new_bins = Cell(-1, "int")
    xmin = Cell(0.0, "double")
    xmax = Cell(99.0, "double")
    ROOT.THLimitsFinder.OptimizeLimits(100, new_bins, xmin, xmax, False)
    assert (new_bins.value, xmin.value, xmax.value) == (100, -0.99, 108.0)


def test_a_translated_call_fills_the_bin_count_and_range_through_its_references(
    capfd: pytest.CaptureFixture[str],
) -> None:
    source = (
        "void t() {\n"
        "   Int_t newBins = -1;\n"
        "   Double_t xmin = 10.0;\n"
        "   Double_t xmax = 99.0;\n"
        "   THLimitsFinder::OptimizeLimits(100, newBins, xmin, xmax, false);\n"
        '   printf("%d %.17g %.17g\\n", newBins, xmin, xmax);\n'
        "}\n"
    )
    run_source(source, "t.C", root=ROOT)
    assert capfd.readouterr().out == "100 2 106\n"
