"""``HistoND`` and ``HistoNSparseD``: a frame's histograms of many axes.

Each test states what ROOT 6.40.04 gives for a frame of ten entries whose
columns are exact in binary - ``x0`` the entry's number, ``x1 = x0/2 + 1/4``,
``x2 = 9.5 - x0`` and the weight ``w = 1/2 + x0/4`` - so that every sum is the
same number whether or not the machine fuses a multiply into its add.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from xrdroot.ndhist import DenseHistogram, booked_axis
from xrdroot.rdf import RDataFrame
from xrdroot.rdf.distributed import rebook
from xrdroot.sparse import SparseHistogram

#: The columns the histogram's axes are filled from.
AXES = ["x0", "x1", "x2"]

#: ROOT's weighted bins: each one's number in a dense histogram, coordinates, content and
#: squared error.
WEIGHTED = [
    (30, (1, 1, 2), 1.25, 0.8125),
    (58, (2, 2, 2), 2.25, 2.5625),
    (85, (3, 3, 1), 1.75, 3.0625),
    (86, (3, 3, 2), 1.5, 2.25),
    (113, (4, 4, 1), 4.25, 9.0625),
    (141, (5, 5, 1), 5.25, 13.8125),
]


def _frame() -> RDataFrame:
    frame = RDataFrame(10).Define("x0", "rdfentry_ * 1.0").Define("x1", "x0 * 0.5 + 0.25")
    return frame.Define("x2", "9.5 - x0").Define("w", "0.5 + 0.25 * x0")


def _rows() -> list[dict[str, Any]]:
    return [booked_axis(0, 5, 0.0, 10.0), booked_axis(1, 4, 0.0, 4.0), booked_axis(2, 2, 0.0, 10.0)]


def _dense() -> Any:
    """A ``THnD("h", "title;a", 3, {5, 4, 2}, {0, 0, 0}, {10, 4, 10})`` of one entry, which
    a model does not keep."""
    made = DenseHistogram.booked("TArrayD", {"fName": "h", "fTitle": "title"}, _rows())
    made.rows[0]["TNamed"]["fTitle"] = "a"
    made.fill([1.0, 1.0, 1.0])
    return made


def _bins(hist: Any) -> list[tuple[int, tuple[int, ...], float, float]]:
    """Every bin holding something: its number, coordinates, content and squared error."""
    coordinates, contents, _ = hist.filled()
    return [
        (int(at), tuple(int(c) for c in coordinates[at]), float(contents[at]), hist.error2(int(at)))
        for at in np.nonzero(contents)[0]
    ]


def test_a_histogram_of_many_axes_is_filled_a_column_an_axis() -> None:
    """ROOT: 10 entries, no sums kept, and ``(1 1 2) = 2``, ``(2 2 2) = 2``, ``(3 3 1) = 1``,
    ``(3 3 2) = 1``, ``(4 4 1) = 2``, ``(5 5 1) = 2``."""
    model = _dense()
    filled = _frame().HistoND(model, AXES).GetValue()
    assert (filled.classname, filled.name, filled.title) == ("THnT<double>", "h", "title")
    assert (filled.entries, filled.tsumw, filled.tsumw2, filled.errors) == (10.0, 0.0, -1.0, False)
    assert [(at, where, content) for at, where, content, _ in _bins(filled)] == [
        (30, (1, 1, 2), 2.0),
        (58, (2, 2, 2), 2.0),
        (85, (3, 3, 1), 1.0),
        (86, (3, 3, 2), 1.0),
        (113, (4, 4, 1), 2.0),
        (141, (5, 5, 1), 2.0),
    ]


def test_a_model_gives_its_bins_and_titles_and_nothing_it_holds() -> None:
    """The entry the model held is not in the result, and the model is left as it was;
    ROOT, of the entries past 6.5: three, ``(4 4 1) = 1`` and ``(5 5 1) = 2``."""
    model = _dense()
    filled = _frame().Filter("x0 > 6.5").HistoND(model, AXES).GetValue()
    assert filled is not model and model.entries == 1.0
    assert [row["TNamed"]["fTitle"] for row in filled.rows] == ["a", "", ""]
    assert [(row["fNbins"], row["fXmin"], row["fXmax"]) for row in filled.rows] == [
        (5, 0.0, 10.0),
        (4, 0.0, 4.0),
        (2, 0.0, 10.0),
    ]
    assert filled.entries == 3.0
    assert [(where, content) for _, where, content, _ in _bins(filled)] == [
        ((4, 4, 1), 1.0),
        ((5, 5, 1), 2.0),
    ]


@pytest.mark.parametrize(
    ("columns", "weight"), [(AXES, "w"), ([*AXES, "w"], None)], ids=["named apart", "last column"]
)
def test_a_weight_is_a_column_named_apart_or_one_more_than_the_axes(
    columns: list[str], weight: str | None
) -> None:
    """ROOT, either way: ``fTsumw`` 16.25, ``fTsumw2`` 31.5625, the sums along the axes
    93.75, 50.9375 and 60.625 - of the squares 648.75, 186.641 and 334.062 - and the
    squared weights kept, bin by bin."""
    filled = _frame().HistoND(_dense(), columns, weight).GetValue()
    assert (filled.entries, filled.tsumw, filled.tsumw2) == (10.0, 16.25, 31.5625)
    assert filled.errors
    assert filled.tsumwx == [93.75, 50.9375, 60.625]
    assert filled.tsumwx2 == [648.75, 186.640625, 334.0625]
    assert _bins(filled) == WEIGHTED


def test_an_axis_of_uneven_bins_is_booked_with_its_edges() -> None:
    """ROOT, of ``{0, 1, 4, 10}``, ``{0, 2, 4}`` and ``{0, 5, 10}``: ``(1 1 2) = 0.5``,
    ``(2 1 2) = 3``, ``(3 2 1) = 6``, ``(3 2 2) = 1.5`` and ``(3 3 1) = 5.25``."""
    edges = [[0.0, 1.0, 4.0, 10.0], [0.0, 2.0, 4.0], [0.0, 5.0, 10.0]]
    rows = [booked_axis(at, len(each) - 1, 0.0, 1.0, each) for at, each in enumerate(edges)]
    model = DenseHistogram.booked("TArrayD", {"fName": "u", "fTitle": "uneven"}, rows)
    filled = _frame().HistoND(model, AXES, "w").GetValue()
    assert [row["fXbins"].tolist() for row in filled.rows] == edges
    assert _bins(filled) == [
        (22, (1, 1, 2), 0.5, 0.25),
        (38, (2, 1, 2), 3.0, 3.125),
        (57, (3, 2, 1), 6.0, 12.125),
        (58, (3, 2, 2), 1.5, 2.25),
        (61, (3, 3, 1), 5.25, 13.8125),
    ]


def test_a_sparse_histogram_numbers_its_bins_in_the_order_the_entries_fill_them() -> None:
    """ROOT's ``HistoNSparseD``: six bins, ``(3 3 2)`` before ``(3 3 1)`` as the entries
    come, the model's chunk size kept."""
    model = SparseHistogram.booked("TArrayD", {"fName": "s", "fTitle": "sparse"}, _rows(), 1024)
    model.fill([1.0, 1.0, 1.0])
    filled = _frame().HistoNSparseD(model, AXES, "w").GetValue()
    assert (filled.classname, filled.name, filled.chunk_size) == ("THnSparseT<TArrayD>", "s", 1024)
    assert (filled.entries, filled.tsumw, filled.tsumw2) == (10.0, 16.25, 31.5625)
    coordinates, contents, squares = filled.filled()
    assert [tuple(each) for each in coordinates.tolist()] == [
        (1, 1, 2), (2, 2, 2), (3, 3, 2), (3, 3, 1), (4, 4, 1), (5, 5, 1)]  # fmt: skip
    assert contents.tolist() == [1.25, 2.25, 1.5, 1.75, 4.25, 5.25]
    assert squares.tolist() == [0.8125, 2.5625, 2.25, 3.0625, 9.0625, 13.8125]


def test_a_histogram_booked_again_is_filled_apart_from_the_first() -> None:
    """ROOT's ``CloneResultAndAction`` makes the booking again with a histogram of its own,
    so the two - dense or sparse, weighted or not - come from one loop each filled once."""
    frame = _frame()
    for what, weight in (("HistoND", None), ("HistoNSparseD", "w")):
        first = getattr(frame, what)(_dense(), ["x0", "x1", "x2"], weight)
        second = rebook(first)
        filled, again = first.GetValue(), second.GetValue()
        assert filled is not again
        assert (filled.entries, again.entries) == (10.0, 10.0)
        assert (filled.errors, again.errors) == (bool(weight), bool(weight))
        assert _bins(filled) == _bins(again)


def test_the_snake_case_names_book_the_same_histograms() -> None:
    frame = _frame()
    sparse = SparseHistogram.booked("TArrayD", {"fName": "t", "fTitle": "t"}, _rows())
    assert _bins(frame.histo_nd(_dense(), AXES, "w").GetValue()) == WEIGHTED
    assert frame.histo_n_sparse_d(sparse, AXES).GetValue().entries == 10.0


def test_a_weight_given_both_ways_is_refused_in_roots_words() -> None:
    """ROOT throws ``std::invalid_argument``, naming the method that was called."""
    said = (
        "The weight column was passed as an argument and at the same time the list of input "
        "columns contains one column more than the number of dimensions of the histogram. "
        "Call as '{}(model, cols, weightCol)'."
    )
    frame = _frame()
    with pytest.raises(ValueError) as dense:
        frame.HistoND(_dense(), [*AXES, "w"], "w")
    assert str(dense.value) == said.format("HistoND")
    model = SparseHistogram.booked("TArrayD", {"fName": "s", "fTitle": ""}, _rows())
    with pytest.raises(ValueError) as sparse:
        frame.HistoNSparseD(model, [*AXES, "w"], "w")
    assert str(sparse.value) == said.format("HistoNSparseD")


def test_columns_that_are_not_the_axes_or_one_more_are_refused_in_roots_words() -> None:
    with pytest.raises(ValueError) as few:
        _frame().HistoND(_dense(), ["x0", "x1"])
    assert str(few.value) == "Wrong number of columns for the specified number of histogram axes."
    with pytest.raises(ValueError, match="Wrong number of columns"):
        _frame().HistoND(_dense(), [*AXES, "w", "w"])


def test_a_model_may_be_left_untitled_as_roots_model_of_a_histogram_is() -> None:
    from xrdroot.rdf.models import many_axes

    made = many_axes(_dense(), "HistoND", titled=False)
    assert (made.name, made.title, made.entries) == ("h", "title", 0.0)
    assert [row["TNamed"]["fTitle"] for row in made.rows] == ["", "", ""]


def test_a_model_that_is_no_histogram_of_many_axes_is_refused_in_a_sentence() -> None:
    with pytest.raises(TypeError, match="HistoND takes a histogram of many axes already booked"):
        _frame().HistoND(("h", "title", 3), AXES)
