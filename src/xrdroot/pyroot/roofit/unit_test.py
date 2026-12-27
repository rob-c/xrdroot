"""``RooUnitTest``: the regression harness RooFit's stress and plot tests inherit.

ROOT's RooUnitTest is a base class whose subclasses plot or fit in
``testCode()``, register what they want compared with :meth:`regPlot`,
:meth:`regResult`, :meth:`regValue`, :meth:`regTable`, :meth:`regTH` and
:meth:`regWS`, and then run ``runTest()`` against a reference ROOT file.  The
same contract is here: a registered plot is compared item by item with the
benchmark in the reference file, a value within ``vtol()``, and a histogram by
its Kolmogorov distance.  The reference file is read with the file classes
already in the kit; a RooFit result or table is refused by name because this
kit does not reconstruct one from its record yet.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

import numpy as np

from ...errors import UnsupportedFeatureError
from ...roofit import cout, messages
from ...roofit.messages import RooMsgService
from ...roofit.plot.curve import RooCurve
from ...roofit.rng import RooRandom
from ..core.randoms import gRandom

__all__ = ["RooUnitTest"]


def _record_of(value: Any) -> dict[str, Any] | None:
    """The member record of an object read from a reference file, or ``None``."""
    if isinstance(value, Mapping):
        return dict(value)
    record = getattr(value, "_xrd", None)
    return dict(record) if isinstance(record, Mapping) else None


def _named_in(entry: Any) -> str:
    """The ``fName`` of the ``TNamed`` inside a benchmark plot item, or ``""``."""
    if not isinstance(entry, Mapping):
        return ""
    named = entry.get("TNamed")
    if isinstance(named, Mapping):
        return str(named.get("fName", ""))
    for value in entry.values():
        if isinstance(value, Mapping):
            found = _named_in(value)
            if found:
                return found
    return ""


def _benchmark_items(record: Mapping[str, Any]) -> list[Any]:
    """The plotted items of a benchmark ``RooPlot`` record."""
    items = record.get("_items", {})
    if isinstance(items, Mapping):
        items = items.get("TList", ())
    return list(items or ())


def _find_named(items: list[Any], name: str) -> Any:
    """The benchmark item whose ``TNamed`` is called ``name``, or ``None``."""
    for item in items:
        if _named_in(item) == name:
            return item
    return None


def _reference_curve(item: Mapping[str, Any]) -> RooCurve | None:
    """A live :class:`RooCurve` holding a benchmark ``TGraph``'s points."""
    graph = item.get("TGraph")
    if not isinstance(graph, Mapping):
        return None
    named = graph.get("TNamed") or {}
    name = str(named.get("fName", "")) if isinstance(named, Mapping) else ""
    title = str(named.get("fTitle", "")) if isinstance(named, Mapping) else ""
    made = RooCurve(
        name,
        title,
        np.asarray(graph.get("fX", ()), dtype=float),
        np.asarray(graph.get("fY", ()), dtype=float),
    )
    plotable = item.get("RooPlotable")
    if isinstance(plotable, Mapping):
        made.y_label = str(plotable.get("_yAxisLabel", ""))
    return made


def _ks_distance(first: np.ndarray, second: np.ndarray) -> float:
    """TH1::KolmogorovTest's maximum distance between two bin-content sequences."""
    ours = np.cumsum(np.asarray(first, dtype=float))
    theirs = np.cumsum(np.asarray(second, dtype=float))
    if len(ours) == 0 or len(theirs) == 0:
        return 0.0
    ours = ours / (ours[-1] or 1.0)
    theirs = theirs / (theirs[-1] or 1.0)
    size = min(len(ours), len(theirs))
    return float(np.max(np.abs(ours[:size] - theirs[:size])))


class RooUnitTest:
    """The regression-test base class ROOT's ``stressRooFit`` and plot tests inherit."""

    #: Where ``gDirectory`` was when the test started, restored between results.
    gMemDir: ClassVar[Any] = None

    def __init__(
        self, name: str, refFile: Any, writeRef: bool, verbose: int
    ) -> None:
        self._name = str(name)
        self._refFile = refFile
        self._debug = False
        self._write = bool(writeRef)
        self._verb = int(verbose)
        self._regPlots: list[tuple[Any, str]] = []
        self._regResults: list[tuple[Any, str]] = []
        self._regValues: list[tuple[float, str]] = []
        self._regTables: list[tuple[Any, str]] = []
        self._regWS: list[tuple[Any, str]] = []
        self._regTH: list[tuple[Any, str]] = []

    def GetName(self) -> str:
        """``GetName()``: the test's name, as ``TNamed`` gives it."""
        return self._name

    def GetTitle(self) -> str:
        """``GetTitle()``: the test's name, as ``TNamed`` gives it."""
        return self._name

    def ClassName(self) -> str:
        """``ClassName()``: ``RooUnitTest``."""
        return "RooUnitTest"

    def setDebug(self, flag: bool) -> None:
        """``setDebug``: whether ``runCompTests`` keeps its comparison plots."""
        self._debug = bool(flag)

    def htol(self) -> float:
        """The histogram comparison tolerance (a Kolmogorov distance, not a probability)."""
        return 5e-4

    def ctol(self) -> float:
        """The curve comparison tolerance, as ROOT's non-fast-math build has it."""
        return 4e-3

    def fptol(self) -> float:
        """The fit-parameter comparison tolerance."""
        return 1e-5

    def fctol(self) -> float:
        """The fit-correlation comparison tolerance."""
        return 1e-4

    def vtol(self) -> float:
        """The scalar-value comparison tolerance."""
        return 1e-3

    def isTestAvailable(self) -> bool:
        """``isTestAvailable``: every test this kit can express is available."""
        return True

    def testCode(self) -> bool:
        """``testCode``: the test body a subclass writes."""
        raise NotImplementedError(
            "RooUnitTest.testCode is a pure virtual method; a RooUnitTest subclass must "
            "define testCode()."
        )

    def setSilentMode(self) -> None:
        """``setSilentMode``: silence every stream below the error level."""
        service = RooMsgService.instance()
        service.setSilentMode(True)
        for index in range(service.numStreams()):
            if service.getStream(index).minLevel < messages.ERROR:
                service.setStreamStatus(index, False)

    def clearSilentMode(self) -> None:
        """``clearSilentMode``: turn every stream back on."""
        service = RooMsgService.instance()
        service.setSilentMode(False)
        for index in range(service.numStreams()):
            service.setStreamStatus(index, True)

    def _inform(self, text: str) -> None:
        """Print a comparison diagnostic when the test's verbosity allows it."""
        if self._verb >= 0:
            cout.line(text)

    def _memory_directory(self) -> Any:
        """The saved ``gMemDir``, or ``None`` before a caller has set it."""
        return type(self).gMemDir

    def _save_result(self, store: str, value: Any, refName: str) -> None:
        """Register one object for comparison while a reference file is open."""
        if self._refFile is not None:
            getattr(self, store).append((value, str(refName)))

    def regPlot(self, frame: Any, refName: str) -> None:
        """``regPlot``: compare ``frame`` with the benchmark called ``refName``."""
        if self._refFile is not None:
            frame.SetName(str(refName))
        self._save_result("_regPlots", frame, refName)

    def regResult(self, result: Any, refName: str) -> None:
        """``regResult``: compare a fit result with the benchmark called ``refName``."""
        self._save_result("_regResults", result, refName)

    def regValue(self, value: float, refName: str) -> None:
        """``regValue``: compare a scalar with the benchmark called ``refName``."""
        self._save_result("_regValues", float(value), refName)

    def regTable(self, table: Any, refName: str) -> None:
        """``regTable``: compare a table with the benchmark called ``refName``."""
        self._save_result("_regTables", table, refName)

    def regWS(self, workspace: Any, refName: str) -> None:
        """``regWS``: register a workspace (ROOT only writes these, never compares them)."""
        self._save_result("_regWS", workspace, refName)

    def regTH(self, hist: Any, refName: str) -> None:
        """``regTH``: compare a histogram with the benchmark called ``refName``."""
        self._save_result("_regTH", hist, refName)

    def getWS(self, refName: str) -> Any:
        """``getWS``: the workspace called ``refName`` in the reference file."""
        if self._refFile is None:
            return None
        workspace = self._refFile.Get(str(refName))
        if workspace is None:
            self._inform(
                f"RooUnitTest ERROR: cannot retrieve RooWorkspace {refName} "
                "from reference file, skipping "
            )
        return workspace

    def areTHidentical(self, htest: Any, href: Any) -> bool:
        """``areTHidentical``: whether two histograms agree within ``htol()``."""
        if htest.GetDimension() != href.GetDimension():
            return False
        if htest.GetDimension() == 1:
            distance = float(htest.KolmogorovTest(href, "M"))
        else:
            distance = _ks_distance(htest.values(), href.values())
        if distance <= self.htol():
            return True
        self._inform(f"KS distances = {distance}")
        if htest.GetNcells() != href.GetNcells():
            return False
        for index in range(htest.GetNcells()):
            left = htest.GetBinContent(index)
            right = href.GetBinContent(index)
            if abs(left - right) > self.htol():
                self._inform(f"htest[{index}] = {left} href[{index}] = {right}")
        return False

    def _compare_curve(self, live: Any, benchmark: Mapping[str, Any]) -> bool:
        """Compare one live curve with its benchmark item."""
        reference = _reference_curve(benchmark)
        if reference is None:
            return False
        return bool(live.isIdentical(reference, self.ctol(), self._verb >= 0))

    def _compare_hist(self, live: Any, benchmark: Mapping[str, Any]) -> bool:
        """Compare one live data histogram with its benchmark item."""
        graph = benchmark.get("TGraphAsymmErrors")
        if not isinstance(graph, Mapping):
            return False
        reference = np.asarray(graph.get("fY", ()), dtype=float)
        distance = _ks_distance(np.asarray(live.y, dtype=float), reference)
        if distance > self.htol():
            if self._verb >= 0:
                cout.line(
                    f"RooHist::isIdentical() tolerance exceeded M={distance} "
                    f"(tol={self.htol()})"
                )
            return False
        return True

    def _compare_item(self, live: Any, benchmark: Mapping[str, Any]) -> bool:
        """Compare one item drawn on a frame with its benchmark item."""
        kind = str(live.ClassName())
        if kind == "RooCurve":
            return self._compare_curve(live, benchmark)
        if kind == "RooHist":
            return self._compare_hist(live, benchmark)
        raise UnsupportedFeatureError(
            f"RooUnitTest cannot compare a {kind} drawn on a RooPlot; only RooCurve and "
            "RooHist plot items are compared so far."
        )

    def _compare_plot(self, frame: Any, refName: str) -> bool:
        """Compare every registered item of one frame with its benchmark plot."""
        benchmark = self._refFile.Get(refName)
        record = _record_of(benchmark)
        if record is None:
            self._inform(
                f"RooUnitTest ERROR: cannot retrieve RooPlot {refName} "
                "from reference file, skipping "
            )
            return False
        items = _benchmark_items(record)
        result = True
        for live, _option, _hidden in frame.items:
            name = str(live.GetName())
            reference = _find_named(items, name)
            if reference is None:
                self._inform(
                    f"RooUnitTest ERROR: cannot retrieve reference object {name} "
                    f"from benchmark RooPlot {refName}, skipping"
                )
                return False
            if not self._compare_item(live, reference):
                self._inform(
                    f"RooUnitTest ERROR: comparison of object {live.ClassName()}::{name} "
                    f"fails comparison with counterpart in reference RooPlot {refName}"
                )
                result = False
        return result

    def _compare_value(self, value: float, refName: str) -> bool:
        """Compare one scalar with its ``RooDouble`` benchmark."""
        benchmark = self._refFile.Get(refName)
        record = _record_of(benchmark)
        if record is None or "_value" not in record:
            self._inform(
                f"RooUnitTest ERROR: cannot retrieve RooDouble {refName} "
                "from reference file, skipping "
            )
            return False
        reference = float(record["_value"])
        if abs(value - reference) > self.vtol():
            named = _named_in(record)
            self._inform(
                f"RooUnitTest ERROR: comparison of value {value} "
                f"fails comparison with reference {named}"
            )
            return False
        return True

    def _compare_th(self, hist: Any, refName: str) -> bool:
        """Compare one histogram with its benchmark in the reference file."""
        benchmark = self._refFile.Get(refName)
        if benchmark is None or not hasattr(benchmark, "GetDimension"):
            self._inform(
                f"RooUnitTest ERROR: cannot retrieve TH1 {refName} "
                "from reference file, skipping "
            )
            return False
        if not self.areTHidentical(hist, benchmark):
            self._inform(
                f"RooUnitTest ERROR: comparison of object {hist.ClassName()}::"
                f"{hist.GetName()} fails comparison with counterpart in reference TH1 "
                f"{refName}"
            )
            return False
        return True

    def _compare_result(self, result: Any, refName: str) -> bool:
        """Compare one fit result with its benchmark (not yet read back)."""
        raise UnsupportedFeatureError(
            f"RooUnitTest cannot read the RooFitResult {refName} from the reference file: "
            "the file reader does not reconstruct a RooFitResult yet."
        )

    def _compare_table(self, table: Any, refName: str) -> bool:
        """Compare one table with its benchmark (not yet read back)."""
        raise UnsupportedFeatureError(
            f"RooUnitTest cannot read the RooTable {refName} from the reference file: "
            "the file reader does not reconstruct a RooTable yet."
        )

    def _compare_plots(self) -> bool:
        """Compare every registered plot, keeping a failure from hiding the rest."""
        result = True
        for frame, refName in self._regPlots:
            result = self._compare_plot(frame, refName) and result
        return result

    def _compare_results(self) -> bool:
        """Compare every registered fit result."""
        result = True
        for fit_result, refName in self._regResults:
            result = self._compare_result(fit_result, refName) and result
        return result

    def _compare_values(self) -> bool:
        """Compare every registered scalar."""
        result = True
        for value, refName in self._regValues:
            result = self._compare_value(value, refName) and result
        return result

    def _compare_tables(self) -> bool:
        """Compare every registered table."""
        result = True
        for table, refName in self._regTables:
            result = self._compare_table(table, refName) and result
        return result

    def _compare_things(self) -> bool:
        """Compare every registered histogram."""
        result = True
        for hist, refName in self._regTH:
            result = self._compare_th(hist, refName) and result
        return result

    def runCompTests(self) -> bool:
        """``runCompTests``: compare everything registered with the reference file."""
        if self._write:
            raise UnsupportedFeatureError(
                "RooUnitTest writeRef mode is not supported: this kit only compares "
                "against an existing reference file."
            )
        return all(
            (
                self._compare_plots(),
                self._compare_results(),
                self._compare_values(),
                self._compare_tables(),
                self._compare_things(),
            )
        )

    def runTest(self) -> bool:
        """``runTest``: seed, run the body in silent mode, then compare its results."""
        directory = self._memory_directory()
        if directory is not None:
            directory.cd()
        if self._verb < 2:
            self.setSilentMode()
        else:
            cout.line("*** Begin of output of Unit Test at normal verbosity *************")
        service = RooMsgService.instance()
        service.clearErrorCount()
        gRandom.SetSeed(12345)
        RooRandom.randomGenerator().SetSeed(12345)
        if not self.testCode():
            return False
        if self._verb < 2:
            self.clearSilentMode()
        else:
            cout.line("*** End of output of Unit Test at normal verbosity ***************")
        if service.errorCount() > 0:
            self._inform("RooUnitTest: ERROR messages were logged, failing test")
            return False
        return self.runCompTests()

    @staticmethod
    def setMemDir(memDir: Any) -> None:
        """``setMemDir``: the directory a test returns to after reading the reference file."""
        RooUnitTest.gMemDir = memDir
