"""Where a pad's points are among its canvas's pixels, beside what ROOT 6.40.04 says they are.

``data/padpixels.C`` asks of a canvas, of a pad in it, of one with a range of its own and of one
painted with axes, and ``data/padpixels.txt`` is ROOT's answer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.pycint import run

DATA = Path(__file__).parent / "data"


def test_every_pad_has_its_points_at_the_pixels_root_has_them_at(capsys: Any) -> None:
    run(DATA / "padpixels.C")
    printed = capsys.readouterr()
    assert printed.out == (DATA / "padpixels.txt").read_text()
    assert printed.err == (
        "Error in <TPad::RangeAxis>: illegal axis coordinates range: "
        "xmin=2.000000, ymin=0.000000, xmax=1.000000, ymax=5.000000\n")


def test_a_pad_in_no_canvas_has_no_pixels() -> None:
    pad = ROOT.TPad("alone", "", 0.0, 0.0, 1.0, 1.0)
    expect((pad.GetWw(), 0), (pad.GetWh(), 0))


def test_a_range_given_after_painting_is_the_pads_until_it_is_painted_again() -> None:
    canvas = ROOT.TCanvas("c", "c", 304, 228)
    histogram = ROOT.TH1F("h", "h", 10, 0, 4)
    histogram.Fill(1)
    histogram.Draw()
    canvas.Update()
    painted = canvas.GetX1()
    canvas.Range(0, 0, 10, 10)
    given = canvas.GetX2()
    canvas.Update()
    ends = np.zeros(4)
    canvas.GetRange(ends[:1], ends[1:2], ends[2:3], ends[3:])
    assert ends.tolist() == list(canvas.GetRange())
    expect((painted, -0.5), (given, 10.0), (canvas.GetX2(), 4.5))
