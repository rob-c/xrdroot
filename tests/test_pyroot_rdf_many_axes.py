"""``RDataFrame::HistoND`` and ``HistoNSparseD`` by ROOT's names, and ``THnDModel``.

What ROOT 6.40.04 gives is stated in each test, for the frame of
``test_rdf_many_axes``: ten entries, their columns exact in binary. The model
is the arguments of ``THnD``'s constructor, which title the axes as they do
anywhere, or a ``THnD`` already made, of which ROOT keeps the name, the title
and the bins.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import messages

#: The columns the histogram's axes are filled from.
AXES = ["x0", "x1", "x2"]
#: ``nbins``, ``xmin`` and ``xmax`` of the three axes, as the constructor takes them.
BINS = ([5, 4, 2], [0.0, 0.0, 0.0], [10.0, 4.0, 10.0])
#: ROOT's ``Warning in <HistoND>`` of a weight given as the last of the columns.
DEPRECATED = (
    "Passing the column with the weights as the last column in the list is deprecated. "
    "Instead, pass it as a separate argument, e.g. '{}(model, cols, weightCol)'."
)


def _frame() -> Any:
    frame = ROOT.RDataFrame(10).Define("x0", "rdfentry_ * 1.0").Define("x1", "x0 * 0.5 + 0.25")
    return frame.Define("x2", "9.5 - x0").Define("w", "0.5 + 0.25 * x0")


@pytest.fixture
def heard() -> Iterator[list[tuple[int, bool, str, str]]]:
    """A handler in the default one's place, and the messages it was given."""
    said: list[tuple[int, bool, str, str]] = []
    before = ROOT.SetErrorHandler(lambda *message: said.append(message))
    yield said
    ROOT.SetErrorHandler(before)


def test_the_constructors_arguments_are_a_model_and_title_the_axes() -> None:
    """ROOT, of ``{"b", "braced;a;b", 3, nbins, xmin, xmax}``: a ``THnT<double>`` titled
    ``braced`` whose axes are ``a``, ``b`` and untitled, ten entries, ``(1 1 2) = 2``."""
    booked = _frame().HistoND(("b", "braced;a;b", 3, *BINS), AXES)
    filled = booked.GetValue()
    assert isinstance(filled, ROOT.THnD)
    assert (filled.ClassName(), filled.GetName()) == ("THnT<double>", "b")
    assert filled.GetTitle() == "braced"
    assert [filled.GetAxis(at).GetTitle() for at in range(3)] == ["a", "b", ""]
    assert (booked.GetEntries(), filled.GetBinContent([1, 1, 2])) == (10.0, 2.0)
    assert (filled.GetWeightSum(), filled.GetCalculateErrors()) == (0.0, False)


def test_a_histogram_is_a_model_by_its_name_title_and_bins_alone() -> None:
    """ROOT's ``THnDModel(const THnD &)``: titled ``hist``, its axes untitled, and nothing the
    histogram held; with a weight ``fTsumw`` is 16.25 and ``fTsumw2`` 31.5625."""
    model = ROOT.THnD("h", "hist;a;b", 3, *BINS)
    model.Fill(1.0, 1.0, 1.0)
    filled = _frame().HistoND(model, AXES, "w").GetValue()
    assert filled is not model and model.GetEntries() == 1.0
    assert (filled.GetName(), filled.GetTitle()) == ("h", "hist")
    assert [filled.GetAxis(at).GetTitle() for at in range(3)] == ["", "", ""]
    assert (filled.GetEntries(), filled.GetWeightSum(), filled.GetSumw2()) == (10.0, 16.25, 31.5625)
    assert filled.GetCalculateErrors()
    assert (filled.GetBinContent([3, 3, 1]), filled.GetBinError2(85)) == (1.75, 3.0625)


def test_a_model_object_is_either_and_books_as_what_it_was_made_from() -> None:
    """``THnDModel m("m", "model;a;b", ...)`` titles the axes; ``THnDModel(h)`` does not."""
    of_arguments = ROOT.RDF.THnDModel("m", "model;a;b", 3, *BINS)
    titled = _frame().HistoND(of_arguments, AXES).GetValue()
    assert (titled.GetTitle(), titled.GetAxis(0).GetTitle()) == ("model", "a")
    made = ROOT.THnD("h", "hist;a;b", 3, *BINS)
    assert ROOT.RDF.THnDModel(made) is made
    untitled = _frame().HistoND(ROOT.RDF.THnDModel(made), AXES).GetValue()
    assert (untitled.GetTitle(), untitled.GetAxis(0).GetTitle()) == ("hist", "")


def test_a_sparse_histogram_is_booked_from_its_own_models() -> None:
    """ROOT's ``HistoNSparseD``: a ``THnSparseT<TArrayD>`` of six bins, its chunk size the
    model's - 1024 here, and ROOT's 16384 from the constructor's arguments without one."""
    model = ROOT.THnSparseD("s", "sparse;a", 3, *BINS, 1024)
    filled = _frame().HistoNSparseD(model, AXES, "w").GetValue()
    assert isinstance(filled, ROOT.THnSparseD)
    assert (filled.ClassName(), filled.GetNbins(), filled.GetChunkSize()) == (
        "THnSparseT<TArrayD>", 6, 1024)  # fmt: skip
    assert (filled.GetAxis(0).GetTitle(), filled.GetWeightSum()) == ("", 16.25)
    assert [filled.GetBinContent(at) for at in range(6)] == [1.25, 2.25, 1.5, 1.75, 4.25, 5.25]
    plain = _frame().HistoNSparseD(("t", "sparse;a;b", 3, *BINS), AXES).GetValue()
    assert (plain.GetChunkSize(), plain.GetEntries()) == (16384, 10.0)
    assert plain.GetAxis(1).GetTitle() == "b"


def test_a_macros_template_arguments_book_the_same_histogram() -> None:
    """``d.HistoND<double, double, double>(model, columns)``, as a translated macro calls it."""
    templated = _frame().HistoND["double", "double", "double"](("b", "b", 3, *BINS), AXES)
    assert templated.GetEntries() == 10.0


def test_a_weight_as_the_last_column_is_warned_of_where_only_a_handler_hears_it(
    heard: list[tuple[int, bool, str, str]],
) -> None:
    """ROOT makes the warning inside an ``RIgnoreErrorLevelRAII(kError)``, so a handler in
    the default's place is given it - as a test's ``ROOT_EXPECT_WARNING`` is."""
    frame = _frame()
    dense = frame.HistoND(("b", "b", 3, *BINS), [*AXES, "w"]).GetValue()
    sparse = frame.HistoNSparseD(("t", "t", 3, *BINS), [*AXES, "w"]).GetValue()
    assert (dense.GetWeightSum(), sparse.GetWeightSum()) == (16.25, 16.25)
    assert heard == [
        (ROOT.kWarning, False, "HistoND", DEPRECATED.format("HistoND")),
        (ROOT.kWarning, False, "HistoNSparseD", DEPRECATED.format("HistoNSparseD")),
    ]
    frame.HistoND(("b", "b", 3, *BINS), AXES, "w")  # the weight named apart: no warning
    assert len(heard) == 2


def test_the_warning_of_a_weight_as_the_last_column_is_not_printed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """ROOT's own handler prints nothing of it: ``gErrorIgnoreLevel`` is ``kError`` there."""
    assert messages.GetErrorHandler() is messages.DefaultErrorHandler
    filled = _frame().HistoND(("b", "b", 3, *BINS), [*AXES, "w"]).GetValue()
    assert filled.GetSumw2() == 31.5625
    assert capsys.readouterr().err == ""


def test_a_weight_given_both_ways_is_an_invalid_argument_in_roots_words() -> None:
    with pytest.raises(ValueError) as refused:
        _frame().HistoND(("b", "b", 3, *BINS), [*AXES, "w"], "w")
    assert str(refused.value) == (
        "The weight column was passed as an argument and at the same time the list of input "
        "columns contains one column more than the number of dimensions of the histogram. "
        "Call as 'HistoND(model, cols, weightCol)'."
    )


def test_a_one_axis_model_made_from_a_histogram_books_as_the_histogram_does() -> None:
    """``TH1DModel m1(::TH1D("m1", "m1", 10, 0, 10))``, then ``Histo1D(m1, "x", "w")``."""
    made = ROOT.TH1D("m1", "m1", 5, 0.0, 10.0)
    model = ROOT.RDF.TH1DModel(made)
    assert model is made
    filled = _frame().Histo1D(model, "x0", "w").GetValue()
    assert (filled.GetName(), filled.GetEntries(), filled.GetSumOfWeights()) == ("m1", 10.0, 16.25)
