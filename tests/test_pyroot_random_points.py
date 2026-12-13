"""``TF3::GetRandom3``, and the generators read back from a file.

The points are those ROOT 6.40.04 gives for the same function and the same ``TRandom3``.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pyrootsupport import fresh
from xrdroot import pyroot as ROOT
from xrdroot.cppstd.cells import Cell


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path) -> Iterator[None]:
    ROOT.gRandom.SetSeed(4357)
    yield from fresh(tmp_path)


def boxed(function: Any) -> Any:
    made = ROOT.TF3("g", function, 0, 1, 0, 2, 0, 3)
    made.SetNpx(5)
    made.SetNpy(4)
    made.SetNpz(6)
    return made


def test_a_function_of_three_variables_gives_roots_random_points() -> None:
    function = boxed(lambda v, p: (v[0] + 1) * (v[1] * v[1] + 0.1) * math.exp(-v[2]))
    assert function.GetRandom3() == pytest.approx(
        (0.83258197507821, 1.64130890264641, 2.97360054100864), rel=1e-14)  # fmt: skip
    x, y, z = Cell(0.0), Cell(0.0), Cell(0.0)
    function.GetRandom3(x, y, z)
    assert (x.value, y.value, z.value) == pytest.approx(
        (0.296994722867385, 1.9787384782685, 0.372152671567164), rel=1e-14)  # fmt: skip
    drawn = function.GetRandom3(x, y, z, ROOT.TRandom3(4357))
    assert drawn == pytest.approx((0.83258197507821, 1.64130890264641, 2.97360054100864))


def test_a_function_of_three_variables_with_no_integral_has_no_points(
    capfd: pytest.CaptureFixture[str],
) -> None:
    x, y, z = Cell(7.0), Cell(7.0), Cell(7.0)
    assert boxed(lambda v, p: 0.0).GetRandom3(x, y, z) == (0.0, 0.0, 0.0)
    assert (x.value, y.value, z.value) == (7.0, 7.0, 7.0)
    boxed(lambda v, p: v[0] - 0.5).GetRandom3(x, y, z)
    heard = "".join(capfd.readouterr())
    assert "Integral of function is zero" in heard
    assert "48 negative values: abs assumed" in heard


def test_a_generator_written_goes_on_where_it_was_when_it_is_read() -> None:
    generator = ROOT.TRandom3(17)
    generator.SetName("mine")
    generator.Rndm()
    file = ROOT.TFile("r.root", "recreate")
    generator.Write("kept")
    file.Close()
    wanted = [generator.Rndm() for _ in range(700)]
    read = ROOT.TFile("r.root").Get("kept")
    assert isinstance(read, ROOT.TRandom3) and read.GetName() == "mine"
    assert [read.Rndm() for _ in range(700)] == wanted


def test_the_older_generators_are_read_by_the_members_a_file_has_of_them() -> None:
    """The seed ROOT 6.40.04 wrote of a ``TRandom`` that had made one number, and its next."""
    from xrdroot.pyroot.core.randoms import TRandom, _read

    named = {"fName": "Random", "fTitle": "Default"}
    first = ROOT.TRandom()
    first.Rndm()
    read = _read(TRandom)({"TNamed": named, "fSeed": first._xrd.state["fSeed"]})
    assert read.Rndm() == 0.42324515851214595 and read.GetTitle() == "Default"
