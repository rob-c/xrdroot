"""Histograms of many axes, filled the way ROOT fills them: the engine of ``THnSparse`` and
``THn``, without a file and without the ``pyroot`` layer.

Every expectation here that is a number ROOT gives was printed by ROOT 6.40.04 from the same
fills - the donor macro of ``tests/data/sparse-6.40.root``, in ``tests/data/README.md``, and
``tree143_drawsparse.C``'s histogram - so the engine is held to ROOT's bin numbers, its
rounding and its sums, not to a reading of its source.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from xrdroot.fillrandom import AXIS_RANGE
from xrdroot.ndhist import (
    DenseHistogram,
    NDHistogram,
    Part,
    booked_axis,
    caster,
    find_bin,
    first_last,
    low_edge,
    up_edge,
)
from xrdroot.sparse import SparseHistogram


def _rows() -> list[dict[str, object]]:
    """The donor's three axes: four bins on 0..4, three on -1..2 and 300 on 0..30."""
    return [booked_axis(0, 4, 0, 4), booked_axis(1, 3, -1, 2), booked_axis(2, 300, 0, 30)]


def _points() -> list[list[float]]:
    """The donor's twenty points."""
    return [[k % 5 - 0.5, (k * 7 % 11) / 4.0 - 1.2, k * 1.7] for k in range(20)]


def _sparse(held: str = "TArrayD", chunk: int = 4) -> SparseHistogram:
    return SparseHistogram.booked(held, {"fName": "s", "fTitle": "sparse"}, _rows(), chunk)


def _ranged(row: dict, first: int, last: int) -> None:
    row["fFirst"], row["fLast"] = first, last
    row["TNamed"]["fBits"] = AXIS_RANGE


def test_an_axis_finds_the_bin_its_own_edges_say_a_value_is_in():
    """ROOT 6.40's ``FindBin`` moves a bin either way when the division rounds across an
    edge: 0.3 of ten bins on 0..1 is below bin 4's low edge as ROOT works it out,
    ``0.1 * 3``, so ROOT says bin 3 where ``1 + int(10 * 0.3)`` says bin 4 - and 0.6 is
    in bin 6, not 7. The oracle's ``TAxis(10, 0., 1.).FindBin`` gives 3 and 6."""
    row = booked_axis(0, 10, 0.0, 1.0)
    assert (find_bin(row, 0.3), find_bin(row, 0.6)) == (3, 6)
    assert 1 + int(10 * (0.3 - 0.0) / 1.0) == 4  # the division alone rounds across the edge
    assert find_bin(booked_axis(0, 7, 0.0, 1.0), 0.7142857142857142) == 6
    assert (find_bin(row, -0.1), find_bin(row, 1.0), find_bin(row, math.nan)) == (0, 11, 11)
    assert find_bin(booked_axis(0, 3, 0, 0, [0.0, 1.0, 5.0, 6.0]), 4.9) == 2


def test_an_axis_says_where_its_bins_start_and_end_the_flow_bins_too():
    even, uneven = booked_axis(0, 4, 0.0, 2.0), booked_axis(1, 0, 0, 0, [0.0, 1.0, 3.0])
    assert (low_edge(even, 0), up_edge(even, 0), low_edge(even, 5)) == (-0.5, 0.0, 2.0)
    assert (low_edge(uneven, 2), up_edge(uneven, 2), up_edge(uneven, 3)) == (1.0, 3.0, 4.5)
    assert (uneven["fNbins"], uneven["fXmin"], uneven["fXmax"]) == (2, 0.0, 3.0)
    assert first_last(even) == (1, 4)
    _ranged(even, 2, 3)
    assert first_last(even) == (2, 3)


def test_a_value_is_stored_as_the_array_its_histogram_keeps_rounds_it():
    assert caster("TArrayD")(0.1) == 0.1
    assert caster("TArrayF")(0.1) == float(np.float32(0.1))
    assert caster("TArrayC")(130.7) == -126.0  # cut towards zero, then round a byte
    assert caster("TArrayS")(-2.9) == -2.0
    assert repr(Part("TAxis", {})) == "<Part TAxis>"


def test_a_sparse_histogram_numbers_its_bins_in_the_order_they_were_first_filled():
    sparse = _sparse()
    for x in _points():
        sparse.fill(x)
    assert len(sparse) == sparse.count() == 20
    assert sparse.coordinates_of(0) == (0, 0, 1) and sparse.coordinates_of(2) == (2, 1, 34)
    assert sparse.coordinates_of(20) is None
    assert sparse.bin((0, 0, 1)) == 0 and sparse.bin((1, 1, 1)) == -1
    assert sparse.chunks() == 5  # twenty bins in chunks of four
    assert (sparse.entries, sparse.tsumw, sparse.errors) == (20.0, 0.0, False)
    assert sparse.content(1) == 1.0 and sparse.content(-1) == 0.0
    assert sparse.error2(1) == 1.0  # without errors, the content


@pytest.mark.usefixtures("fused")
def test_a_sparse_histogram_with_errors_keeps_rooots_fused_sums():
    """The squares and the sums along each axis are a multiply and an add ROOT's compiler
    fuses: the second axis's sum of ``w*x*x`` is 6.5625 in one rounding, where two give
    6.562500000000001."""
    sparse = _sparse()
    sparse.enable_errors()
    sparse.enable_errors()  # kept already: nothing changes
    for x in _points():
        sparse.fill(x, 0.5)
    assert sparse.tsumwx2[1] == 6.5625
    assert (sparse.tsumw, sparse.tsumw2) == (10.0, 5.0)
    assert sparse.error2(0) == 0.25 and sparse.error2(99) == 0.0
    sparse.set_error2(0, 4.0)
    sparse.add_error2(0, 1.0)
    assert sparse.variances()[0] == 5.0 and sparse.weighted


def test_errors_asked_for_late_start_from_what_each_bin_holds():
    sparse = _sparse()
    bin = sparse.bin((1, 1, 1), allocate=True)
    sparse.add_content(bin, 3.0)
    sparse.set_error2(bin, 2.0)  # asking for an error turns errors on, from the contents
    assert sparse.errors and sparse.error2(bin) == 2.0
    other = sparse.bin((2, 2, 2), allocate=True)
    assert sparse.error2(other) == 0.0


def test_setting_a_bin_counts_an_entry_as_rooots_sparse_histogram_does():
    sparse = _sparse("TArrayI")
    bin = sparse.bin((1, 2, 3), allocate=True)
    sparse.set_content(bin, 2.7)
    assert (sparse.content(bin), sparse.entries) == (2.0, 1.0)
    sparse.reset()
    assert (len(sparse), sparse.entries, sparse.tsumw2) == (0, 0.0, -1.0)


def test_a_sparse_histogram_is_written_in_chunks_of_packed_coordinates():
    sparse = _sparse("TArrayF")
    sparse.enable_errors()
    for x in _points()[:5]:
        sparse.fill(x)
    members = sparse.members["THnSparse"]
    assert (members["fChunkSize"], members["fFilledBins"]) == (4, 5)
    chunks = [part.members for part in members["fBinContent"]]
    assert [chunk["fCoordinatesSize"] for chunk in chunks] == [8, 2]  # two bytes a bin
    assert chunks[1]["fContent"].classname == "TArrayF"
    assert len(chunks[1]["fContent"].members) == 4  # a chunk's contents are as long as it
    assert chunks[1]["fSumw2"].classname == "TArrayD"
    base = members["THnBase"]
    assert [axis.classname for axis in base["fAxes"]] == ["TAxis"] * 3


def test_a_sparse_histogram_reads_back_from_what_it_is_written_as():
    sparse = _sparse("TArrayF")
    sparse.enable_errors()
    for x in _points()[:5]:
        sparse.fill(x)
    again = SparseHistogram("THnSparseT<TArrayF>", sparse.members)
    assert np.array_equal(again.coordinates(), sparse.coordinates())
    assert again.weighted
    assert again.chunk_size == 4


def test_a_sparse_histogram_says_how_full_it_is_as_rooot_does():
    """``tree143_drawsparse.C``'s histogram fills 26517 of its bins: ROOT prints
    ``4.07778e-05 of bins filled using 0.000204239 of memory``; this is the same sum."""
    rows = [booked_axis(d, n, 0, 1) for d, n in enumerate((10, 10, 5, 30, 10, 4, 18, 12))]
    sparse = SparseHistogram.booked("TArrayD", {"fName": "hs"}, rows)
    assert sparse.fraction_memory() == -1.0  # nothing filled: no type to measure
    sparse._values = [1.0] * 26517
    assert f"{sparse.fraction_bins():g}" == "4.07778e-05"
    assert f"{sparse.fraction_memory():g}" == "0.000204239"
    sparse._squares = [1.0] * 26517
    assert sparse.fraction_memory() > 0.000204239  # the squares take memory too


def test_a_projection_sums_the_bins_in_range_in_rooots_global_bin_order():
    sparse = _sparse()
    for x in _points():
        sparse.fill(x)
    found = sparse.project([0, 1])
    assert [axis[:3] for axis in found.axes] == [(4, 0.0, 4.0), (3, -1.0, 2.0)]
    grid = found.values.reshape(5, 6).T  # y outer, x inner: ROOT's global bins
    assert grid.sum() == 20.0 and found.squares is None and not found.skipped
    assert grid[1, 2] == 1.0  # the bin x=1, y=2 one point fell in
    _ranged(sparse.rows[1], 2, 3)
    cut = sparse.project([1])
    assert cut.axes[0][:3] == (2, 0.0, 2.0) and cut.skipped
    assert cut.values.sum() == 11.0  # the points in the two bins of y kept: ROOT's 11
    whole = sparse.project([1], keep=True, errors=True)
    assert whole.axes[0][0] == 3 and whole.squares is not None
    every = sparse.project([1], ignore=True)
    assert every.values.sum() == 20.0 and not every.skipped


def test_a_projection_of_an_uneven_axis_keeps_its_edges_in_range():
    rows = [booked_axis(0, 0, 0, 0, [0.0, 1.0, 3.0, 6.0])]
    sparse = SparseHistogram.booked("TArrayD", {"fName": "u", "fTitle": "u;x"}, rows)
    sparse.fill([2.0], 2.0)
    _ranged(rows[0], 2, 5)
    found = sparse.project([0])
    assert found.axes[0][3].tolist() == [1.0, 3.0, 6.0]
    assert found.values.tolist() == [0.0, 2.0, 0.0, 0.0]


def test_projection_errors_are_added_as_rooots_square_root_and_square_round_them():
    sparse = _sparse()
    sparse.enable_errors()
    for x in _points():
        sparse.fill(x, 0.3)
    found = sparse.project([0], errors=True)
    assert found.squares is not None
    expected = [0.0] * 6
    for where, err in zip(sparse._bins, sparse._squares, strict=True):
        expected[where[0]] = math.sqrt(expected[where[0]] + err) ** 2
    assert found.squares.tolist() == expected


def test_a_projection_is_named_and_titled_as_rooots_is():
    sparse = _sparse()
    sparse.rows[1]["TNamed"]["fTitle"] = "y"
    assert sparse.projection_name([1, 0]) == ("s_proj_1_0", "sparse projection y")
    sparse.named["fTitle"] = "a;b"  # a ';' in the title, which only '#;' leaves there
    sparse.rows[0]["TNamed"]["fTitle"] = "x"
    assert sparse.projection_name([1, 0])[1] == "a projection x, y;b"


def test_a_projection_onto_many_axes_is_a_histogram_of_the_same_kind():
    sparse = _sparse()
    sparse.enable_errors()
    for x in _points():
        sparse.fill(x)
    _ranged(sparse.rows[2], 10, 20)
    made = sparse.project_nd([2, 0], errors=True)
    assert isinstance(made, SparseHistogram) and made.name == "s_proj_2_0"
    assert made.rows[0]["fNbins"] == 11 and not made.rows[0]["TNamed"]["fBits"]
    assert made.entries == 20.0 and made.errors
    assert len(made) == 1 and made._values == [1.0]  # ROOT's: one bin, of one entry
    kept = sparse.project_nd([2], keep=True)
    assert (kept.rows[0]["fFirst"], kept.rows[0]["fLast"]) == (1, 300)


def test_an_integral_is_every_bin_added_up_or_only_those_in_range():
    sparse = _sparse()
    assert sparse.integral(False) == 0.0
    for x in _points():
        sparse.fill(x, 0.1)
    _ranged(sparse.rows[0], 1, 2)
    assert sparse.integral(False) == pytest.approx(2.0)
    assert sparse.integral(True) < sparse.integral(False)


def test_the_kinds_of_histogram_leave_what_they_keep_to_their_subclass():
    plain = NDHistogram("THnBase", {}, [])
    for call in (lambda: NDHistogram.booked("TArrayD", {}, []), lambda: plain.bin(()),
                 lambda: plain.fill_bin(0, 1.0), plain.filled,
                 plain.count, lambda: plain.add_error2(0, 1.0),
                 lambda: plain.add_content(0, 1.0)):  # fmt: skip
        with pytest.raises(NotImplementedError):
            call()
    assert (plain.name, plain.title, plain.dimensions, plain.shape) == ("", "", 0, ())


def test_a_dense_histogram_keeps_every_cell_and_makes_them_when_first_written():
    dense = DenseHistogram.booked("TArrayF", {"fName": "d", "fTitle": "dense"}, _rows())
    assert dense.classname == "THnT<float>" and dense.data is None
    assert dense.content(0) == 0.0 and dense.members["fArray"]["fData"].size == 0
    for x in _points():
        dense.fill(x)
    assert dense.count() == 6 * 5 * 302 and dense.data is not None
    bin = dense.bin((0, 0, 1))
    assert dense.coordinates_of(bin) == (0, 0, 1) and dense.content(bin) == 1.0
    dense.set_content(bin, 2.5)
    dense.add_content(bin, 1.0)
    assert dense.content(bin) == 3.5 and dense.entries == 20.0  # THn counts no entry
    assert "THnT<float> 'd' of 3 dimensions" in repr(dense)
    sizes = dense.members["THn"]["fSumw2"]["TNDArray"]["fSizes"]
    assert sizes.tolist() == [9060, 1510, 302, 1]


def test_a_dense_histogram_keeps_errors_as_thn_does():
    dense = DenseHistogram.booked("TArrayD", {"fName": "d"}, _rows())
    assert dense.error2(3) == 0.0
    _, _, none = dense.filled()
    assert none is None
    dense.set_error2(3, 4.0)  # errors on, the squares made from the contents
    assert dense.errors and dense.error2(3) == 4.0
    dense.add_error2(3, 1.0)
    dense.fill([0.5, 0.5, 0.5], 2.0)
    _, values, squares = dense.filled()
    assert squares is not None and squares[3] == 5.0 and values.sum() == 2.0
    dense.reset()
    assert dense.data is not None and not dense.data.any() and dense.entries == 1.0
    late = DenseHistogram.booked("TArrayD", {"fName": "late"}, _rows())
    late.tsumw2 = 0.0  # errors kept, nothing yet in them
    assert late.error2(0) == 0.0
    assert late.filled()[2] is not None
    late.add_error2(0, 1.0)
    late.reset()


def test_a_dense_histogram_read_back_without_cells_has_none():
    members = DenseHistogram.booked("TArrayD", {"fName": "d"}, _rows()).members
    members["fArray"] = None
    assert DenseHistogram("THnT<double>", members).data is None


def test_a_dense_histogram_keeping_errors_already_starts_none_afresh():
    dense = DenseHistogram.booked("TArrayD", {"fName": "d"}, _rows())
    dense.reset()  # nothing made yet: nothing to empty
    dense.enable_errors()
    dense.fill([0.5, 0.5, 0.5], 3.0)
    dense.enable_errors()  # kept already: the squares made again from the contents
    dense.set_error2(dense.bin((1, 1, 6)), 2.0)
    assert dense.error2(dense.bin((1, 1, 6))) == 2.0
    assert dense.tsumw2 == 9.0
