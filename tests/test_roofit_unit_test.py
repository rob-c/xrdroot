"""``RooUnitTest``: the comparison harness RooFit's stress and plot tests use."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.roofit.unit_test import (
    RooUnitTest,
    _benchmark_items,
    _find_named,
    _ks_distance,
    _named_in,
    _record_of,
    _reference_curve,
)
from xrdroot.roofit.messages import ERROR, RooMsgService
from xrdroot.roofit.plot.curve import RooCurve
from xrdroot.roofit.plot.hist import RooHist


class _RefFile:
    """A reference file holding plain records under their key names."""

    def __init__(self, objects: dict[str, Any]) -> None:
        self.objects = objects

    def Get(self, name: str) -> Any:
        return self.objects.get(name)


class _Frame:
    """Just enough of a RooPlot for a comparison: a name and drawn items."""

    def __init__(self, *items: Any) -> None:
        self.items = [(item, "", False) for item in items]
        self.name = ""

    def SetName(self, name: str) -> None:
        self.name = name


class _FakeHist:
    """A histogram exposing the handful of TH1 methods ``areTHidentical`` calls."""

    def __init__(
        self,
        values: list[float],
        distance: float = 0.0,
        dimension: int = 1,
        name: str = "h",
    ) -> None:
        self._values = values
        self._distance = distance
        self._dimension = dimension
        self._name = name
        self.ClassName = lambda: "TH1F"

    def GetDimension(self) -> int:
        return self._dimension

    def GetNcells(self) -> int:
        return len(self._values)

    def GetBinContent(self, index: int) -> float:
        return self._values[index]

    def KolmogorovTest(self, other: Any, option: str) -> float:
        return self._distance

    def values(self) -> np.ndarray[Any, Any]:
        return np.asarray(self._values, dtype=float)

    def GetName(self) -> str:
        return self._name


class _NamedItem:
    """A plot item whose class name is the one a test wants to compare."""

    def __init__(self, kind: str, name: str = "item") -> None:
        self._kind = kind
        self._name = name

    def ClassName(self) -> str:
        return self._kind

    def GetName(self) -> str:
        return self._name


@pytest.fixture(autouse=True)
def _restore_messages() -> Any:
    service = RooMsgService.instance()
    before = service.silentMode()
    service.saveState()
    try:
        yield
    finally:
        service.restoreState()
        service.setSilentMode(before)
        service.clearErrorCount()


def _plot_record(*items: Any) -> dict[str, Any]:
    return {"_items": {"TList": list(items)}}


def _curve_item(name: str, x: Any, y: Any, title: str = "Projection of ") -> dict[str, Any]:
    return {
        "TGraph": {
            "TNamed": {"fName": name, "fTitle": title},
            "fX": np.asarray(x, dtype=float),
            "fY": np.asarray(y, dtype=float),
        },
        "RooPlotable": {"_yAxisLabel": title},
    }


def _hist_item(name: str, y: Any) -> dict[str, Any]:
    return {
        "TGraphAsymmErrors": {
            "TNamed": {"fName": name, "fTitle": "Projection of "},
            "fY": np.asarray(y, dtype=float),
        },
        "RooPlotable": {"_yAxisLabel": "Projection of "},
    }


def _curve(name: str, x: Any, y: Any, title: str = "Projection of ") -> RooCurve:
    made = RooCurve(name, title, np.asarray(x, dtype=float), np.asarray(y, dtype=float))
    made.y_label = title
    return made


def _hist(name: str, x: Any, y: Any) -> RooHist:
    zeros = [0.0] * len(list(y))
    return RooHist(
        name,
        "",
        list(x),
        list(y),
        zeros,
        zeros,
        zeros,
        zeros,
    )


def test_a_unit_test_is_a_named_available_test_with_roofits_tolerances() -> None:
    test = RooUnitTest("Plotting", None, False, 0)
    assert ROOT.RooUnitTest is RooUnitTest
    assert (test.GetName(), test.GetTitle(), test.ClassName()) == (
        "Plotting",
        "Plotting",
        "RooUnitTest",
    )
    assert test.isTestAvailable() is True
    assert (test.htol(), test.ctol(), test.fptol(), test.fctol(), test.vtol()) == (
        5e-4,
        4e-3,
        1e-5,
        1e-4,
        1e-3,
    )
    test.setDebug(True)
    assert test._debug is True
    with pytest.raises(NotImplementedError, match="pure virtual"):
        test.testCode()


def test_without_a_reference_file_registration_keeps_nothing() -> None:
    test = RooUnitTest("no reference", None, False, 0)
    frame = _Frame(_curve("c", [0, 1], [0, 1]))
    test.regPlot(frame, "plot")
    test.regResult(object(), "fit")
    test.regValue(1, "value")
    test.regTable(object(), "table")
    test.regWS(object(), "ws")
    test.regTH(_FakeHist([0.0]), "th")
    assert test._regPlots == []
    assert test._regResults == []
    assert test._regValues == []
    assert test._regTables == []
    assert test._regWS == []
    assert test._regTH == []
    assert test.getWS("ws") is None
    assert frame.name == ""


def test_with_a_reference_file_registration_names_the_plot_and_keeps_every_kind() -> None:
    reference = _RefFile({"ws": {"kind": "workspace"}})
    test = RooUnitTest("with reference", reference, False, 0)
    frame = _Frame()
    test.regPlot(frame, "plot")
    test.regResult("fit", "fit")
    test.regValue(2, "value")
    test.regTable("table", "table")
    test.regWS("ws", "ws")
    test.regTH("th", "th")
    assert frame.name == "plot"
    assert test._regPlots == [(frame, "plot")]
    assert test._regResults == [("fit", "fit")]
    assert test._regValues == [(2.0, "value")]
    assert test._regTables == [("table", "table")]
    assert test._regWS == [("ws", "ws")]
    assert test._regTH == [("th", "th")]
    assert test.getWS("ws") == {"kind": "workspace"}
    assert test.getWS("missing") is None


def test_records_are_found_in_plain_and_wrapped_members() -> None:
    assert _record_of({"a": 1}) == {"a": 1}
    assert _record_of(SimpleNamespace(_xrd={"b": 2})) == {"b": 2}
    assert _record_of(None) is None
    assert _record_of(SimpleNamespace(_xrd=3)) is None


def test_names_are_found_in_plain_and_nested_members() -> None:
    assert _named_in({"TNamed": {"fName": "flat"}}) == "flat"
    assert _named_in({"TGraph": {"TNamed": {"fName": "nested"}}}) == "nested"
    assert _named_in({"TGraph": {"TNamed": {}}}) == ""
    assert _named_in({"TGraph": {"RooPlotable": {}}}) == ""
    assert _named_in({"TNamed": {"fName": "good"}, "Other": {}}) == "good"
    assert _named_in({"Other": 1}) == ""
    assert _named_in([]) == ""
    assert _named_in({}) == ""


def test_plot_items_are_found_by_name_from_a_tlist_or_a_plain_list() -> None:
    first = {"TNamed": {"fName": "one"}}
    second = {"TNamed": {"fName": "two"}}
    assert _benchmark_items({"_items": {"TList": [first, second]}}) == [first, second]
    assert _benchmark_items({"_items": [first]}) == [first]
    assert _benchmark_items({}) == []
    assert _benchmark_items({"_items": []}) == []
    assert _find_named([first, second], "two") is second
    assert _find_named([first], "absent") is None
    assert _find_named([], "absent") is None


def test_a_reference_curve_is_made_from_its_tgraph() -> None:
    item = _curve_item("c", [0.0, 1.0, 2.0], [0.0, 2.0, 4.0], "Projection of nll")
    curve = _reference_curve(item)
    assert curve is not None
    assert (curve.GetName(), curve.y_label) == ("c", "Projection of nll")
    assert (curve.x.tolist(), curve.y.tolist()) == ([0.0, 1.0, 2.0], [0.0, 2.0, 4.0])


def test_a_reference_curve_handles_missing_and_plain_metadata() -> None:
    assert _reference_curve({"TGraph": []}) is None
    bare = _reference_curve(
        {"TGraph": {"TNamed": 7, "fX": [0.0], "fY": [1.0]}}
    )
    assert bare is not None
    assert bare.GetName() == ""
    plain = _reference_curve({"TGraph": {"fX": [0.0], "fY": [1.0]}, "RooPlotable": 5})
    assert plain is not None
    assert plain.y_label == ""


def test_the_kolmogorov_distance_of_bins_scales_each_histogram() -> None:
    assert _ks_distance(np.array([]), np.array([])) == 0.0
    assert _ks_distance(np.array([0.0, 0.0]), np.array([0.0, 0.0])) == 0.0
    assert _ks_distance(np.array([1.0, 1.0]), np.array([1.0, 1.0])) == 0.0
    assert _ks_distance(np.array([1.0, 1.0]), np.array([1.0, 3.0])) == pytest.approx(0.25)


def test_a_plot_with_matching_curve_and_hist_compares_true() -> None:
    x = np.linspace(0.0, 1.0, 10)
    y = 2.0 * x
    reference = _RefFile(
        {
            "plot": _plot_record(
                _curve_item("c", x, y),
                _hist_item("h", [1.0, 2.0, 1.0]),
            )
        }
    )
    test = RooUnitTest("plots", reference, False, 0)
    frame = _Frame(_curve("c", x, y), _hist("h", [0.0, 1.0, 2.0], [1.0, 2.0, 1.0]))
    test.regPlot(frame, "plot")
    assert test.runCompTests() is True


def test_a_curve_that_differs_from_its_benchmark_fails_and_informs() -> None:
    x = np.linspace(0.0, 1.0, 10)
    y = 2.0 * x
    reference = _RefFile({"plot": _plot_record(_curve_item("c", x, y + 10.0))})
    test = RooUnitTest("plots", reference, False, 0)
    test.regPlot(_Frame(_curve("c", x, y)), "plot")
    assert test.runCompTests() is False


def test_a_hist_that_differs_from_its_benchmark_fails() -> None:
    reference = _RefFile({"plot": _plot_record(_hist_item("h", [1.0, 2.0, 1.0]))})
    test = RooUnitTest("plots", reference, False, 0)
    frame = _Frame(_hist("h", [0.0, 1.0, 2.0], [5.0, 2.0, 1.0]))
    test.regPlot(frame, "plot")
    assert test.runCompTests() is False


def test_a_hist_mismatch_is_silent_below_normal_verbosity(
    capsys: pytest.CaptureFixture[str],
) -> None:
    reference = _RefFile({"plot": _plot_record(_hist_item("h", [1.0, 2.0, 1.0]))})
    test = RooUnitTest("plots", reference, False, -1)
    test.regPlot(_Frame(_hist("h", [0.0, 1.0, 2.0], [5.0, 2.0, 1.0])), "plot")
    assert test.runCompTests() is False
    assert capsys.readouterr().out == ""


def test_a_plot_item_without_its_benchmark_or_its_record_fails() -> None:
    x = np.linspace(0.0, 1.0, 10)
    y = 2.0 * x
    missing_plot = RooUnitTest("plots", _RefFile({}), False, 0)
    missing_plot.regPlot(_Frame(_curve("c", x, y)), "plot")
    assert missing_plot.runCompTests() is False
    missing_item = RooUnitTest(
        "plots", _RefFile({"plot": _plot_record(_curve_item("other", x, y))}), False, 0
    )
    missing_item.regPlot(_Frame(_curve("c", x, y)), "plot")
    assert missing_item.runCompTests() is False
    no_graph = RooUnitTest(
        "plots",
        _RefFile({"plot": _plot_record({"TNamed": {"fName": "c"}, "TGraph": []})}),
        False,
        0,
    )
    no_graph.regPlot(_Frame(_curve("c", x, y)), "plot")
    assert no_graph.runCompTests() is False
    no_hist_graph = RooUnitTest(
        "plots",
        _RefFile({"plot": _plot_record({"TNamed": {"fName": "h"}, "TGraphAsymmErrors": []})}),
        False,
        0,
    )
    no_hist_graph.regPlot(_Frame(_hist("h", [0.0], [1.0])), "plot")
    assert no_hist_graph.runCompTests() is False


def test_a_plot_in_a_reference_wrapped_as_an_other_object_and_an_empty_frame() -> None:
    x = np.linspace(0.0, 1.0, 10)
    y = 2.0 * x
    wrapped = SimpleNamespace(_xrd=_plot_record(_curve_item("c", x, y)))
    test = RooUnitTest("plots", _RefFile({"plot": wrapped}), False, -1)
    test.regPlot(_Frame(_curve("c", x, y)), "plot")
    assert test.runCompTests() is True
    empty = RooUnitTest("plots", _RefFile({"plot": wrapped}), False, -1)
    empty.regPlot(_Frame(), "plot")
    assert empty.runCompTests() is True


def test_a_plot_item_of_an_unknown_class_is_refused() -> None:
    reference = _RefFile({"plot": _plot_record({"TNamed": {"fName": "item"}})})
    test = RooUnitTest("plots", reference, False, 0)
    test.regPlot(_Frame(_NamedItem("TH1")), "plot")
    with pytest.raises(UnsupportedFeatureError, match="TH1"):
        test.runCompTests()


def test_values_are_compared_with_the_value_tolerance() -> None:
    reference = _RefFile(
        {
            "good": {"TNamed": {"fName": "3.127581"}, "_value": 3.127581},
            "bad": {"TNamed": {"fName": "3.127581"}, "_value": 3.2},
            "empty": {"TNamed": {"fName": "empty"}},
        }
    )
    test = RooUnitTest("values", reference, False, 0)
    test.regValue(3.127581, "good")
    assert test.runCompTests() is True
    wrong = RooUnitTest("values", reference, False, 0)
    wrong.regValue(3.127581, "bad")
    assert wrong.runCompTests() is False
    no_value = RooUnitTest("values", reference, False, 0)
    no_value.regValue(1.0, "empty")
    assert no_value.runCompTests() is False
    missing = RooUnitTest("values", reference, False, 0)
    missing.regValue(1.0, "missing")
    assert missing.runCompTests() is False


def test_histograms_are_compared_by_dimension_distance_cells_and_bins() -> None:
    test = RooUnitTest("histograms", None, False, 0)
    assert test.areTHidentical(_FakeHist([0.0, 1.0]), _FakeHist([0.0, 1.0], dimension=2)) is False
    assert (
        test.areTHidentical(
            _FakeHist([0.0, 1.0], distance=0.0),
            _FakeHist([0.0, 1.0], distance=0.0),
        )
        is True
    )
    assert (
        test.areTHidentical(
            _FakeHist([0.0, 1.0], distance=0.5),
            _FakeHist([0.0, 1.0, 2.0], distance=0.5),
        )
        is False
    )
    assert (
        test.areTHidentical(
            _FakeHist([0.0, 1.0, 0.0], distance=1.0),
            _FakeHist([0.0, 0.0, 0.0], distance=1.0),
        )
        is False
    )
    assert (
        test.areTHidentical(
            _FakeHist([0.0, 1.0], dimension=2),
            _FakeHist([0.0, 1.0], dimension=2),
        )
        is True
    )
    assert (
        test.areTHidentical(
            _FakeHist([0.0, 2.0], dimension=2),
            _FakeHist([0.0, 0.0], dimension=2),
        )
        is False
    )


def test_histogram_comparison_retrieves_its_benchmark_and_reports_failures() -> None:
    good = _FakeHist([1.0, 2.0])
    reference = _RefFile(
        {"good": good, "bad": _FakeHist([1.0, 0.0], distance=1.0), "plain": object()}
    )
    test = RooUnitTest("histograms", reference, False, 0)
    test.regTH(_FakeHist([1.0, 2.0]), "good")
    assert test.runCompTests() is True
    wrong = RooUnitTest("histograms", reference, False, 0)
    wrong.regTH(_FakeHist([1.0, 2.0], distance=1.0), "bad")
    assert wrong.runCompTests() is False
    missing = RooUnitTest("histograms", reference, False, 0)
    missing.regTH(_FakeHist([1.0, 2.0]), "absent")
    assert missing.runCompTests() is False
    plain = RooUnitTest("histograms", reference, False, 0)
    plain.regTH(_FakeHist([1.0, 2.0]), "plain")
    assert plain.runCompTests() is False


def test_results_tables_and_write_mode_are_refused_by_full_sentences() -> None:
    reference = _RefFile({})
    result = RooUnitTest("refused", reference, False, 0)
    result.regResult(object(), "fit")
    with pytest.raises(UnsupportedFeatureError, match="RooFitResult fit"):
        result.runCompTests()
    table = RooUnitTest("refused", reference, False, 0)
    table.regTable(object(), "table")
    with pytest.raises(UnsupportedFeatureError, match="RooTable table"):
        table.runCompTests()
    writing = RooUnitTest("write", reference, True, 0)
    with pytest.raises(UnsupportedFeatureError, match="writeRef mode"):
        writing.runCompTests()


class _Passing(RooUnitTest):
    def testCode(self) -> bool:
        return True


class _Failing(RooUnitTest):
    def testCode(self) -> bool:
        return False


class _LoggingError(RooUnitTest):
    def testCode(self) -> bool:
        RooMsgService.instance().errors = 1
        return True


def test_run_test_seeds_runs_in_silent_mode_and_returns_to_its_directory() -> None:
    calls: list[int] = []

    class Directory:
        def cd(self) -> None:
            calls.append(1)

    RooUnitTest.setMemDir(Directory())
    try:
        test = _Passing("passing", None, False, 0)
        assert test.runTest() is True
    finally:
        RooUnitTest.setMemDir(None)
    assert calls == [1]
    assert ROOT.gRandom.GetSeed() == 12345
    assert RooMsgService.instance().silentMode() is False


def test_run_test_at_high_verbosity_prints_both_banners(capsys: pytest.CaptureFixture[str]) -> None:
    test = _Passing("verbose", None, False, 2)
    assert test.runTest() is True
    output = capsys.readouterr().out
    assert "*** Begin of output of Unit Test" in output
    assert "*** End of output of Unit Test" in output


def test_a_failing_test_code_stops_before_clearing_silent_mode() -> None:
    test = _Failing("failing", None, False, 0)
    assert test.runTest() is False
    assert RooMsgService.instance().silentMode() is True


def test_an_error_logged_by_the_test_fails_it_even_below_normal_verbosity(
    capsys: pytest.CaptureFixture[str],
) -> None:
    test = _LoggingError("erroring", None, False, -1)
    assert test.runTest() is False
    assert capsys.readouterr().out == ""


def test_setting_and_clearing_silent_mode_keeps_an_error_stream_active() -> None:
    service = RooMsgService.instance()
    error_index = service.addStream(ERROR)
    test = RooUnitTest("silent", None, False, 0)
    test.setSilentMode()
    assert service.silentMode() is True
    assert service.getStreamStatus(error_index) is True
    assert service.getStreamStatus(0) is False
    test.clearSilentMode()
    assert service.silentMode() is False
    assert service.getStreamStatus(error_index) is True
    assert service.getStreamStatus(0) is True


def test_a_successful_test_with_an_error_count_is_reported_at_normal_verbosity(
    capsys: pytest.CaptureFixture[str],
) -> None:
    test = _LoggingError("erroring", None, False, 0)
    assert test.runTest() is False
    assert "ERROR messages were logged" in capsys.readouterr().out
