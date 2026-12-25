"""``TH2Poly::Merge``: a collection of the same polygons, added into these one by one.

roottest's ``hist/th2PolyMerge.C`` is the reference: eleven histograms of a thousand fills
over three polygons hold 4548 entries between them - a fill on the sea outside every polygon
is kept nowhere - and merging ten more of the same answers 4548. A histogram with a bin more,
or with one vertex moved, stops the merge at once and answers 0, with the message ROOT prints.
"""

from __future__ import annotations

import xrdroot.pyroot as R

#: ROOT's seed in the roottest, so that the same thousand points land in the same polygons.
SEED = 10

#: The bins the macro's three polygons have, and the bins of a ``TList`` of them.
BINS = (1, 2, 3)


def _poly(diff_contour: bool = False) -> R.TH2Poly:
    """The macro's ``CreatePoly``: three polygons and a thousand fills into them."""
    made = R.TH2Poly()
    made.AddBin(3, [0, 5, 6], [0, 0, 5])
    made.AddBin(4, [0, -1, -1, 0], [0, 0, -1, 3])
    made.AddBin(5, [4, 3, 0, 1, 2.4], [4, 3.7, 1.2 if diff_contour else 1, 3.7, 2.5])
    for _ in range(1000):
        made.Fill(R.gRandom.Uniform(), R.gRandom.Uniform(), R.gRandom.Uniform())
    return made


def _the_macros_histograms() -> tuple[R.TH2Poly, R.TList]:
    """Seed 10, one histogram of the polygons, then ten more off the same random stream."""
    R.gRandom.SetSeed(SEED)
    into = _poly()
    found = R.TList()
    for _ in range(10):
        found.Add(_poly())
    return into, found


def _collection(count: int = 10) -> R.TList:
    """``count`` more of the same polygons, as the macro's ``TList`` holds them."""
    found = R.TList()
    for _ in range(count):
        found.Add(_poly())
    return found


def test_a_collection_of_the_same_polygons_is_merged_into_these_ones() -> None:
    """The eleven histograms of the roottest answer 4548 entries, and each bin holds its own
    fills plus the ten others' - a bin's content is summed once per histogram merged."""
    into, polys = _the_macros_histograms()
    assert into.GetEntries() == 421.0
    added = [into.GetBinContent(bin) for bin in BINS]
    for other in polys:
        added = [mine + other.GetBinContent(bin) for mine, bin in zip(added, BINS, strict=True)]
    assert into.Merge(polys) == 4548
    assert into.GetEntries() == 4548.0
    assert [into.GetBinContent(bin) for bin in BINS] == added


def test_a_collection_with_a_bin_more_stops_the_merge_and_answers_nothing(capsys) -> None:
    """``Add`` refuses a histogram whose bins are not as many as these, so the merge stops
    there rather than adding the rest of the collection. Adding a polygon that is already a bin
    makes a bin of its own, as ROOT's ``AddBin`` does, which is how the macro makes four."""
    R.gRandom.SetSeed(SEED)
    into = _poly()
    extra = _poly()
    extra.AddBin(3, [0, 5, 6], [0, 0, 5])
    assert extra.Merge(_collection()) == 0
    assert capsys.readouterr().err == (
        "Error in <TH2Poly::Add>: Attempt to add histograms with different number of bins\n"
        "Warning in <TH2Poly::Merge>: An issue was encountered during the merge operation.\n"
    )
    assert (into.GetNumberOfBins(), extra.GetNumberOfBins()) == (3, 4)
    assert into.GetEntries() == 421.0


def test_a_polygon_with_one_vertex_moved_is_not_that_bin(capsys) -> None:
    """``Add`` compares each bin's box, so a polygon of the same number of vertices with one of
    them moved is a different bin, and the merge stops at it as at a bin count that differs."""
    R.gRandom.SetSeed(SEED)
    into = _poly(diff_contour=True)
    assert into.Merge(_collection()) == 0
    assert capsys.readouterr().err == (
        "Error in <TH2Poly::Add>: Attempt to add histograms with different bin limits\n"
        "Warning in <TH2Poly::Merge>: An issue was encountered during the merge operation.\n"
    )
    assert into.GetEntries() == 421.0


def test_merging_nothing_answers_the_entries_the_histogram_already_has() -> None:
    """An empty collection has nothing to refuse, so the answer is the entries these hold."""
    R.gRandom.SetSeed(SEED)
    assert _poly().Merge(R.TList()) == 421
