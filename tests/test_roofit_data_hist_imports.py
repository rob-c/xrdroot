"""``RooDataHist``'s state-map imports and NumPy bridges, as rf401 and rf409 exercise them.

The map-by-state constructor, ``from_numpy``/``to_numpy`` and ``reduce`` were written
against ROOT 6.40.04's own behaviour: the sentences they refuse with are ROOT's, the
warnings are ``RooCmdConfig``'s, and the bins they fill were compared with the
tutorials ``rf401_importttreethx`` and ``rf409_NumPyPandasToRooFit`` run under the
oracle. What is pinned here is the shape of that behaviour; the byte-for-byte
comparison lives in the tutorial runs.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from xrdroot.cppstd.objects import CppInvalidArgument
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.hist import Histogram
from xrdroot.roofit.categories import RooCategory, RooThresholdCategory
from xrdroot.roofit.cmdargs import RooCmdArg
from xrdroot.roofit.data.datahist import RooDataHist
from xrdroot.roofit.messages import service
from xrdroot.roofit.variables import RooRealVar


@pytest.fixture(autouse=True)
def quiet() -> None:
    """The import paths log through the RooFit message service; start each test with it fresh."""
    service().reset()


def _evenly_filled(name: str, counts: list[float]) -> Any:
    """A histogram of ``counts``, one bin per entry, over as many units."""
    histogram = Histogram.book(name, (len(counts), 0.0, float(len(counts))))
    for index, count in enumerate(counts):
        histogram.fill(np.full(int(count), index + 0.5))
    return histogram


def _category() -> Any:
    category = RooCategory("c", "c")
    category.defineType("SampleA", 0)
    category.defineType("SampleB", 1)
    category.defineType("SampleC", 2)
    return category


def test_the_explicit_map_constructor_makes_one_grid_with_a_bin_per_state() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    dh = RooDataHist("dh", "dh", [x], _category(), {
        "SampleA": _evenly_filled("h1", [1, 2, 3, 4, 5]),
        "SampleB": _evenly_filled("h2", [5, 4, 3, 2, 1]),
    })
    counts, edges = dh.to_numpy()
    assert counts.shape == (3, 5)
    np.testing.assert_allclose(counts[0], [1, 2, 3, 4, 5])
    np.testing.assert_allclose(counts[1], [5, 4, 3, 2, 1])
    np.testing.assert_allclose(counts[2], np.zeros(5))  # a state without one is empty
    np.testing.assert_allclose(edges[0], [0, 1, 2])  # the category's states are its bins
    np.testing.assert_allclose(edges[1], np.linspace(0.0, 5.0, 6))
    assert dh.numEntries() == 15
    assert [one.GetName() for one in dh.get()] == ["c", "x"]


def test_the_kwarg_form_of_the_same_import_agrees_with_the_positional_one() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    table = {
        "SampleA": _evenly_filled("h1", [1, 1, 1, 1, 1]),
        "SampleC": _evenly_filled("h3", [2, 2, 2, 2, 2]),
    }
    by_position = RooDataHist("dh", "dh", [x], _category(), dict(table))
    by_kwarg = RooDataHist("dh", "dh", x, Index=_category(), Import=dict(table))
    np.testing.assert_allclose(by_position.to_numpy()[0], by_kwarg.to_numpy()[0])


def test_one_import_command_per_state_is_the_macros_form_of_the_same_import() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    dh = RooDataHist(
        "dh", "dh", [x],
        RooCmdArg("Import", "SampleA", _evenly_filled("h1", [1, 2, 3, 4, 5])),
        RooCmdArg("Import", "SampleB", _evenly_filled("h2", [2, 2, 2, 2, 2])),
        Index=_category(),
    )
    counts, _ = dh.to_numpy()
    np.testing.assert_allclose(counts[0], [1, 2, 3, 4, 5])
    np.testing.assert_allclose(counts[1], [2, 2, 2, 2, 2])
    np.testing.assert_allclose(counts[2], np.zeros(5))


def test_a_state_the_index_category_lacks_is_refused_with_roots_sentence() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    with pytest.raises(CppInvalidArgument, match="no such state"):
        RooDataHist("dh", "dh", [x], _category(), {"NoSample": _evenly_filled("h", [1, 1])})


def test_a_map_of_datasets_is_refused_with_what_to_do_instead() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    other = RooDataHist("other", "other", [x])
    with pytest.raises(UnsupportedFeatureError, match="one histogram per state"):
        RooDataHist("dh", "dh", [x], _category(), {"SampleA": other})


def test_a_histogram_whose_axes_differ_from_the_firsts_is_refused() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    with pytest.raises(CppInvalidArgument, match="Axes of inputs for RooDataHist"):
        RooDataHist("dh", "dh", [x], _category(), {
            "SampleA": _evenly_filled("h1", [1, 2, 3]),
            "SampleB": Histogram.book("h2", (3, 0.0, 6.0)),
        })


def test_a_histogram_of_the_wrong_dimension_is_refused() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    y = RooRealVar("y", "y", 0.0, 5.0)
    with pytest.raises(CppInvalidArgument, match="not compatible with dimensions"):
        RooDataHist("dh", "dh", [x, y], _category(), {"SampleA": _evenly_filled("h", [1, 2, 3])})


def test_from_numpy_takes_edges_a_bin_count_or_the_variables_own_binning() -> None:
    x = RooRealVar("x", "x", 0.5, 5.5)
    x.setBins(5)
    y = RooRealVar("y", "y", -2.0, 2.0)
    y.setBins(3)
    by_edges = RooDataHist.from_numpy(np.arange(9).reshape(3, 3), [x, y], bins=[
        np.linspace(0.5, 5.5, 4), np.linspace(-2.0, 2.0, 4)])
    np.testing.assert_allclose(by_edges.to_numpy()[0], np.arange(9).reshape(3, 3))
    by_count = RooDataHist.from_numpy(
        np.full(5, 2.0), x, bins=[5], ranges=[(0.0, 5.0)])
    assert by_count.numEntries() == 5
    by_own_binning = RooDataHist.from_numpy(np.full(5, 3.0), x)
    assert by_own_binning.numEntries() == 5
    np.testing.assert_allclose(by_own_binning.to_numpy()[0], np.full(5, 3.0))


def test_from_numpy_refuses_a_bin_count_without_a_range() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    with pytest.raises(ValueError, match="scalar number of bins"):
        RooDataHist.from_numpy(np.full(5, 1.0), x, bins=[5])


def test_from_numpy_refuses_non_integer_weights_without_a_squared_sum() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    x.setBins(5)
    with pytest.raises(ValueError, match="non-integer weights"):
        RooDataHist.from_numpy(np.full(5, 1.5), x)


def test_from_numpy_takes_the_square_roots_of_the_squared_sum_as_errors() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    x.setBins(2)
    made = RooDataHist.from_numpy(np.array([2.0, 3.0]), x, weights_squared_sum=[4.0, 9.0])
    np.testing.assert_allclose(made.weights_squared(), [4.0, 9.0])


def test_from_numpy_refuses_a_squared_sum_of_the_wrong_length() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    x.setBins(2)
    with pytest.raises(ValueError, match="weights_squared_sum array"):
        RooDataHist.from_numpy(np.array([2.0, 3.0]), x, weights_squared_sum=[4.0])


def test_from_numpy_refuses_counts_of_the_wrong_length() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    x.setBins(2)
    with pytest.raises(ValueError, match="hist_weights array"):
        RooDataHist.from_numpy(np.array([2.0, 3.0, 4.0]), x)


def test_reduce_regrids_over_the_variables_it_keeps() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    dh = RooDataHist("dh", "dh", [x], _category(), {
        "SampleA": _evenly_filled("h1", [1, 2, 3, 4, 5]),
        "SampleB": _evenly_filled("h2", [5, 4, 3, 2, 1]),
    })
    reduced = dh.reduce(SelectVars=[x], Name="reduced")
    assert reduced.GetName() == "reduced"
    assert [one.GetName() for one in reduced.get()] == ["x"]
    np.testing.assert_allclose(reduced.to_numpy()[0], [6, 6, 6, 6, 6])
    # the squares follow the bins too: each filled bin's Poisson error, squared
    np.testing.assert_allclose(reduced.weights_squared(), [6, 6, 6, 6, 6])


def test_reduce_keeps_only_the_bins_a_cut_keeps() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    dh = RooDataHist("dh", "dh", [x], Import=_evenly_filled("h", [1, 2, 3, 4, 5]))
    reduced = dh.reduce(Cut="x < 2.5")
    np.testing.assert_allclose(reduced.to_numpy()[0], [1, 2, 0, 0, 0])


def test_an_index_category_with_one_plain_import_leaves_it_a_plain_histogram() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    histogram = _evenly_filled("h", [1, 2, 3, 4, 5])
    dh = RooDataHist("dh", "dh", [x], Index=_category(), Import=histogram)
    counts, _ = dh.to_numpy()
    assert counts.shape == (5,)
    np.testing.assert_allclose(counts, [1, 2, 3, 4, 5])


def test_reduce_over_the_category_too_re_bins_the_events_it_keeps() -> None:
    x = RooRealVar("x", "x", 0.0, 5.0)
    dh = RooDataHist("dh", "dh", [x], _category(), {
        "SampleA": _evenly_filled("h1", [1, 2, 3, 4, 5]),
        "SampleB": _evenly_filled("h2", [5, 4, 3, 2, 1]),
    })
    reduced = dh.reduce(Cut="x < 2.5")
    counts, _ = reduced.to_numpy()
    assert counts.shape == (3, 5)
    np.testing.assert_allclose(counts[:, :2], [[1, 2], [5, 4], [0, 0]])
    np.testing.assert_allclose(counts[:, 2:], np.zeros((3, 3)))


def test_a_threshold_category_is_a_dimension_like_any_other() -> None:
    """A category that is not a plain RooCategory still bins, and sets nothing on it."""
    x = RooRealVar("x", "x", 0.0, 6.0)
    threshold = RooThresholdCategory("th", "th", x, "hi", 2)
    threshold.addThreshold(2.0, "lo", 0)
    threshold.addThreshold(4.0, "mid", 1)
    dh = RooDataHist("dh", "dh", [threshold])
    assert dh.numEntries() == 3  # its three states are its bins
    assert dh.sum() == 0.0
