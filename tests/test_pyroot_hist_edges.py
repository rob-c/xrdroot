"""``TAxis::FindBin`` of a value on an edge, and the bins such values are filled in.

ROOT 6.40 divides by the bin width and then asks the bin's two edges, so a value that is the
lower edge of a bin is in that bin whichever way the division rounds.
"""

from __future__ import annotations

import array

import numpy as np
import pytest

import xrdroot.pyroot as ROOT

#: Where ROOT 6.40.04 puts -5, -4.8 ... 4.8 on 50 bins from -5 to 5: arm64, each read from its
#: decimals. The ones a bin low are a double below the axis' own edge.
ON_EDGES = [
    1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 11, 12, 12, 14, 14, 15, 16, 17, 19, 19, 20, 21, 22, 23, 24, 25,
    26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 37, 37, 38, 39, 40, 41, 42, 43, 44, 45, 47, 48, 48, 49,
]  # fmt: skip
VALUES = [round(-5 + 0.2 * at, 6) for at in range(50)]


@pytest.fixture
def fusing(monkeypatch):
    from pymaths import contraction

    monkeypatch.setattr(contraction, "CONTRACTS", True)


def counted() -> list[int]:
    return np.bincount(ON_EDGES, minlength=52).tolist()


def contents(h) -> list[float]:
    return [h.GetBinContent(bin) for bin in range(52)]


def test_a_value_on_an_edge_is_found_in_the_bin_root_finds(fusing) -> None:
    axis = ROOT.TAxis(50, -5, 5)
    h = ROOT.TH1D("h", "", 50, -5, 5)
    assert [axis.FindBin(x) for x in VALUES] == ON_EDGES
    assert [axis.FindFixBin(x) for x in VALUES] == ON_EDGES
    assert [h.FindBin(x) for x in VALUES] == ON_EDGES
    assert [h.Fill(x) for x in VALUES] == ON_EDGES


def test_every_way_of_filling_puts_values_on_edges_where_root_puts_them(fusing) -> None:
    numbers, ones = array.array("d", VALUES), array.array("d", [1.0] * 50)
    h = ROOT.TH1D("h", "", 50, -5, 5)
    h.FillN(50, numbers, ones)
    plane = ROOT.TH2D("plane", "", 1, 0, 1, 50, -5, 5)
    for x in VALUES:
        plane.Fill(0.5, x)
    profile = ROOT.TProfile("profile", "", 50, -5, 5)
    for x in VALUES:
        profile.Fill(x, 1.0)
    found = [contents(h), contents(plane.ProjectionY())]
    found.append([profile.GetBinEntries(bin) for bin in range(52)])
    assert found == [counted()] * 3


def test_a_tree_and_a_data_frame_fill_by_the_same_rule(fusing) -> None:
    tree = ROOT.TTree("t", "")
    x = array.array("d", [0.0])
    tree.Branch("x", x, "x/D")
    for x[0] in VALUES:
        tree.Fill()
    h = ROOT.TH1D("drawn", "", 50, -5, 5)
    tree.Draw("x >> drawn", "", "goff")
    booked = ROOT.RDataFrame(tree).Histo1D(("made", "", 50, -5.0, 5.0), "x")
    assert (contents(h), contents(booked)) == (counted(), counted())
