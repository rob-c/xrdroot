"""``THn::CreateHn`` and ``THnSparse::CreateSparse``: a histogram made from another one.

roottest's ``hist/assertSparseToTHn.C`` reads a ``THnSparseF`` out of a file and asks for a
dense ``THn`` of it, then checks that the two hold as many entries. Both are the public halves
of ROOT's ``THnBase::CreateHnAny``, which copies the axes - a ``TH1``'s as an even grid of
their ends, losing uneven bins as ROOT does - and fills the new histogram from the old.

The expectations are ROOT 6.40's for the same histograms. The created histogram keeps the
title it was given whole, `;` and all: ROOT's ``Init`` sets the string and leaves the axes'
titles to the axes it copies, where ``SetTitle`` would split it.
"""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as R


def _sparse() -> R.THnSparseF:
    """A 5 by 3 sparse histogram titled on both axes, holding 1, 2.5 and 1 in its two bins."""
    made = R.THnSparseF("sp", "sp", 2, [5, 3], [0.0, 0.0], [5.0, 3.0])
    made.GetAxis(0).SetTitle("ax")
    made.GetAxis(1).SetTitle("ay")
    made.Fill([1.5, 0.5])
    made.Fill([1.5, 0.5], 2.5)
    made.Fill([3.5, 2.5])
    return made


def _two_dimensional() -> R.TH2F:
    """A ``TH2F`` of 4 by 3 with 1 in its first bin and 3.5 in the bin at (2, 2)."""
    made = R.TH2F("q", "q;x;y", 4, 0, 4, 3, 0, 3)
    made.SetBinContent(1, 1, 1.0)
    made.SetBinContent(2, 2, 3.5)
    return made


def test_a_sparse_histogram_is_made_into_a_dense_one_holding_the_same_entries() -> None:
    """The roottest's own check, on a histogram it builds rather than reads: the same entries,
    and each bin's content and error carried over."""
    sparse = _sparse()
    dense = R.THn.CreateHn("foo", "bar", sparse)
    assert (sparse.GetEntries(), dense.GetEntries()) == (3.0, 3.0)
    assert dense.GetBinContent([2, 1]) == sparse.GetBinContent([2, 1]) == 3.5
    assert dense.GetBinError([2, 1]) == sparse.GetBinError([2, 1]) == pytest.approx(math.sqrt(3.5))


def test_the_histogram_made_keeps_its_own_title_and_the_axes_of_the_one_given() -> None:
    """``THnF`` of 5 by 3 bins - 35 with the flow bins a dense ``THn`` counts - titled on its
    axes as the sparse one is, and with the whole title it was given."""
    dense = R.THn.CreateHn("foo", "bar;t1;t2", _sparse())
    assert dense.ClassName() == "THnT<float>"
    assert (dense.GetName(), dense.GetTitle()) == ("foo", "bar;t1;t2")
    assert (dense.GetNdimensions(), dense.GetNbins()) == (2, 35)
    assert [dense.GetAxis(dim).GetNbins() for dim in (0, 1)] == [5, 3]
    assert [dense.GetAxis(dim).GetTitle() for dim in (0, 1)] == ["ax", "ay"]


def test_a_histogram_made_from_a_th1_takes_its_axes_titles_and_not_the_titles_in_its_own() -> None:
    """ROOT builds the axes from the ``TH1``'s ends and then gives each the source axis' title,
    so the ``xa`` and ``xb`` of the title it was given are dropped. The entries stay at none,
    as ``Add`` of a ``TH1`` sets bins rather than adding fills."""
    made = R.THn.CreateHn("f2", "t;xa;xb", _two_dimensional())
    assert made.ClassName() == "THnT<float>"
    assert [made.GetAxis(dim).GetNbins() for dim in (0, 1)] == [4, 3]
    assert [made.GetAxis(dim).GetTitle() for dim in (0, 1)] == ["x", "y"]
    assert (made.GetEntries(), made.GetBinContent([2, 2])) == (0.0, 3.5)
    assert made.GetBinError([2, 2]) == pytest.approx(math.sqrt(3.5))


def test_a_dense_histogram_is_made_into_a_sparse_one_of_the_bins_that_hold_anything() -> None:
    """Two of the sparse one's bins hold something, and a sparse histogram made from a dense one
    of 35 keeps only those - in chunks of the size it is told, ``16384`` unless told otherwise."""
    dense = R.THn.CreateHn("foo", "bar", _sparse())
    made = R.THnSparse.CreateSparse("s2", "t2", dense)
    assert (made.ClassName(), made.GetEntries(), made.GetNbins()) == ("THnSparseT<TArrayF>", 3.0, 2)
    assert made.GetChunkSize() == 16384
    assert R.THnSparse.CreateSparse("s3", "t3", _sparse(), 137).GetChunkSize() == 137


def test_a_th1_of_whole_contents_makes_a_sparse_histogram_of_whole_contents() -> None:
    """ROOT's storage letter comes from the class name, so a ``TH1I`` makes a ``THnSparseI``."""
    counted = R.TH1I("r", "r;x", 7, 0, 7)
    counted.SetBinContent(3, 4)
    counted.SetBinError(3, 2)
    made = R.THnSparse.CreateSparse("f3", "t", counted)
    assert (made.ClassName(), made.GetNdimensions(), made.GetAxis(0).GetNbins()) == (
        "THnSparseT<TArrayI>",
        1,
        7,
    )
    assert (made.GetBinContent([3]), made.GetBinError([3])) == (4.0, 2.0)


def _warned(lines: list[str]) -> list[str]:
    """The lines of ROOT's message stream about making a histogram, without whatever else the
    histograms another test made are saying."""
    return [line for line in lines if "CreateHnAny" in line]


class _FourAxes:
    """A histogram of four axes. No ``TH1`` of ROOT's has more than three, so only a stand-in
    can reach the guard ROOT's ``TH1`` overload carries against a fourth."""

    def GetDimension(self) -> int:
        return 4

    def ClassName(self) -> str:
        return "TH4F"


def test_a_histogram_of_four_axes_is_refused_as_root_refuses_one(capsys) -> None:
    assert R.THn.CreateHn("w", "w", _FourAxes()) is None
    assert _warned(capsys.readouterr().err.splitlines()) == [
        "Error in <THnBase::CreateHnAny>: Can only handle 1..3 dimensional histograms!",
    ]


def test_a_histogram_of_no_known_storage_is_refused_with_roots_warning(capsys) -> None:
    """A ``TProfile`` is no ``TH1``-of-numbers that ROOT knows how to copy, and neither half
    takes it - with ROOT's message, which names ``THnSparse`` either way."""
    profile = R.TProfile("createhn_profile", "p", 4, 0, 4)
    profile.Fill(1.5, 2.0)
    assert R.THn.CreateHn("a", "b", profile) is None
    assert R.THnSparse.CreateSparse("a", "b", profile) is None
    assert _warned(capsys.readouterr().err.splitlines()) == [
        "Warning in <THnSparse::CreateHnAny>: Unknown Type of Histogram",
    ] * 2


def test_nothing_to_make_a_histogram_from_is_an_error(capsys) -> None:
    assert R.THn.CreateHn("z", "z", None) is None
    assert _warned(capsys.readouterr().err.splitlines()) == [
        "Error in <THnBase::CreateHnAny>: Input parameter `h` is null, no histogram was "
        "provided upon creation",
    ]
