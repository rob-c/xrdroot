"""A PyROOT script's standard output into a pipe: Python's buffer and C's, in ROOT's order."""

from __future__ import annotations

import io
import os
import re
import sys
from array import array
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import stdio
from xrdroot.roofit import cout


@contextmanager
def piped(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """``sys.stdout`` a pipe, block-buffered as Python makes one; what came out, after."""
    read, write = os.pipe()
    stream = io.TextIOWrapper(io.BufferedWriter(io.FileIO(write, "w")), encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", stream)
    out: list[str] = []
    try:
        yield out
    finally:
        monkeypatch.undo()
        stream.close()
        with io.FileIO(read, "r") as pipe:
            out.append(pipe.readall().decode())


def split_run(monkeypatch: pytest.MonkeyPatch, body: Callable[[], None]) -> str:
    with piped(monkeypatch) as out:
        with stdio.split():
            body()
    return out[0]


def test_a_minimisation_prints_before_the_scripts_own_earlier_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NumericalMinimization.py: ROOT's output has Minuit2's lines first, the script's last."""
    from xrdroot import pyroot as ROOT

    def script() -> None:
        minimizer = ROOT.Math.Factory.CreateMinimizer("Minuit2", "")
        minimizer.SetMaxFunctionCalls(1000000)
        minimizer.SetTolerance(0.001)
        minimizer.SetPrintLevel(1)
        f = ROOT.Math.Functor(lambda v: (v[1] - v[0] ** 2) ** 2 + (1 - v[0]) ** 2, 2)
        print("f(-1,1.2) = ", f([-1.0, 2.0]))
        minimizer.SetFunction(f)
        minimizer.SetVariable(0, "x", -1.0, 0.01)
        minimizer.SetVariable(1, "y", 1.2, 0.01)
        minimizer.Minimize()
        print("done")

    lines = split_run(monkeypatch, script).splitlines()
    assert lines[:2] == [
        "Minuit2Minimizer: Minimize with max-calls 1000000 convergence for edm < 0.001 strategy 1",
        "Minuit2Minimizer : Valid minimum - status = 0",
    ]
    assert lines[-2:] == ["f(-1,1.2) =  5.0", "done"]


def test_a_histograms_print_is_printf_and_follows_the_scripts_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``TH1::Print`` is never flushed: C's 4 KiB buffer goes out when full, the rest last.

    ROOT printed this very sequence - 400 summaries, each followed by a line of
    the script's - as 36864 bytes of summaries (nine full buffers), the script's
    2800 bytes, then the last 336 bytes of summaries.
    """
    from xrdroot import pyroot as ROOT

    def script() -> None:
        h = ROOT.TH1F("h" * 48, "h", 10, 0, 1)
        for i in range(400):
            h.Print()
            print(f"py{i:04d}")

    out = split_run(monkeypatch, script)
    summary = "TH1.Print Name  = " + "h" * 48 + ", Entries= 0, Total sum= 0\n"
    summaries = summary * 400
    python = "".join(f"py{i:04d}\n" for i in range(400))
    assert out == summaries[:36864] + python + summaries[36864:]


def test_a_cut_flow_report_is_printed_after_the_scripts_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """df004_cutFlowReport.py: the lines ROOT writes to ``std::cout`` come after ``All
    stats:``, each name in the twenty columns ROOT 6.40 gives one."""
    from xrdroot.rdf.report import CutFlowReport, CutInfo

    def script() -> None:
        print("All stats:")
        CutFlowReport([CutInfo("Cut1", 24, 50)]).Print()
        CutFlowReport([]).Print()

    assert split_run(monkeypatch, script) == (
        "All stats:\n"
        f"{'Cut1':<20}: pass=24         all=50         -- eff=48.00 % cumulative eff=48.00 %\n"
    )


def test_roofits_unflushed_line_waits_for_the_next_flushed_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """rf602_chi2fit.py's order: a line ended ``"\\n"`` waits; ``std::endl``'s takes it along."""

    def script() -> None:
        cout.write_unflushed("held\n")
        print("mine")
        cout.line("flushed")
        cout.write_unflushed("last\n")

    assert split_run(monkeypatch, script) == "held\nflushed\nmine\nlast\n"


def test_a_fits_table_is_roots_though_an_engine_of_its_own_prints_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """multifit.py: the fit's lines come from pyfit, and are out before the script's even so.
    The test's come from pyhist and are ``printf``'s, which wait until after it, as in ROOT."""
    from xrdroot import pyroot as ROOT

    def script() -> None:
        h = ROOT.TH1D("h", "h", 4, 0, 4)
        for x, weight in ((0.5, 1.0), (1.5, 2.0), (2.5, 3.0), (3.5, 5.0)):
            h.Fill(x, weight)
        print("the script, first")
        h.Fit("pol1", "0")
        h.KolmogorovTest(h, "D")

    lines = split_run(monkeypatch, script).splitlines()
    assert lines[0] == "****************************************"
    assert lines[5].startswith("p1 ")
    assert lines[6] == "the script, first"
    assert [line.split("=")[0].rstrip() for line in lines[7:]] == [
        " Kolmo Prob  h1", " Kolmo Prob  h2", " Kolmo Prob",
    ]  # fmt: skip


def test_code_run_under_no_module_name_is_the_scripts(monkeypatch: pytest.MonkeyPatch) -> None:
    """``exec`` in a namespace whose ``__name__`` is no string is nobody's engine."""

    def script() -> None:
        exec("print('nameless')", {"__name__": None})
        stdio.cwrite("ROOT's\n")

    assert split_run(monkeypatch, script) == "ROOT's\nnameless\n"


def test_flushing_is_the_writers_own_buffer_and_the_rest_is_pythons_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A script's ``flush`` empties Python's buffer; xrdroot's, C's; attributes are Python's."""

    root_side: dict[str, Any] = {"__name__": "xrdroot.somewhere"}
    exec("import sys\ndef flush():\n    sys.stdout.flush()\n", root_side)

    def script() -> None:
        print("first")
        sys.stdout.flush()
        stdio.printf("c side\n")
        print("second")
        root_side["flush"]()
        assert sys.stdout.encoding == "utf-8"

    assert split_run(monkeypatch, script) == "first\nc side\nsecond\n"


def test_on_a_terminal_or_a_stream_with_no_file_nothing_is_split(
    monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Line buffering on both sides keeps a terminal's order; a test's capture has no pipe."""
    with stdio.split():
        assert not stdio.active()
        stdio.printf("plain\n")
        with stdio.unflushed():
            stdio.cwrite("still plain\n")
    assert capsys.readouterr().out == "plain\nstill plain\n"
    read, write = os.pipe()
    with io.TextIOWrapper(io.FileIO(write, "w")) as terminal:
        monkeypatch.setattr(os, "isatty", lambda fd: True)
        monkeypatch.setattr(sys, "stdout", terminal)
        with stdio.split():
            assert not stdio.active()
        monkeypatch.undo()
    os.close(read)


def test_a_method_marked_unflushed_is_still_xrdroots_own_code() -> None:
    """``contextlib``'s wrapper is not, and one such method of ``TH1`` had every batched fill
    of a histogram, which asks whose the class's methods are, refused."""
    from xrdroot.pyroot import TH1F

    @stdio.unflushed_call
    def doubled(value: int, *, more: int = 0) -> int:
        """Twice."""
        return 2 * value + more

    assert (doubled(4, more=1), doubled.__name__, doubled.__doc__) == (9, "doubled", "Twice.")
    assert TH1F.KolmogorovTest.__code__.co_filename == stdio.__file__


def test_a_script_run_into_a_pipe_prints_its_own_lines_after_roots(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """rs301_splot.py: ``xrdroot run`` leaves print's lines in Python's buffer until the end, as
    PyROOT does, though what RooFit says between them is out at once."""
    from xrdroot.cli import main

    script = tmp_path / "said.py"
    script.write_text(
        "from xrdroot.roofit import cout\n"
        "print('the script, first')\n"
        "cout.line('RooFit, between')\n"
        "print('the script, last')\n"
    )
    with piped(monkeypatch) as out:
        assert main(["run", str(script)]) == 0
    assert out[0].splitlines() == ["RooFit, between", "the script, first", "the script, last"]


def test_every_engine_split_out_of_xrdroot_writes_on_roots_side() -> None:
    """``cout`` is an engine's: one left out would have its lines kept back with ``print``'s."""
    pinned = Path(__file__).parents[1].joinpath("pyproject.toml").read_text()
    engines = set(re.findall(r'^ *"(py\w+) @ git\+https://github.com/rob-c/', pinned, re.M))
    assert "pycxx" in engines
    assert engines <= stdio.ROOT_SIDE


def test_what_a_line_of_cpp_prints_comes_before_the_scripts_earlier_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """df038_NumbaDeclare.py: both lines ``cout`` ends with ``endl`` come first in ROOT's run."""
    from xrdroot import pyroot as ROOT

    def script() -> None:
        ROOT.gInterpreter.ProcessLine('cout << "one" << endl;')
        print("the script's")
        ROOT.gInterpreter.ProcessLine('cout << "two" << endl;')

    assert split_run(monkeypatch, script) == "one\ntwo\nthe script's\n"


#: A line of C++ for :func:`ordered` to find in the output: ``TH1::Print`` flushes nothing.
PRINTED = "TH1.Print Name  = h, Entries= 0, Total sum= 0\n"


def ordered(monkeypatch: pytest.MonkeyPatch, act: Callable[[Any], Any], again: bool = False) -> str:
    """Whether ``act`` flushes what ``TH1::Print`` left in C's buffer, said as ROOT 6.40.04 was
    asked: the size of the output before and after. ``again`` is of the second time."""
    from xrdroot import pyroot
    from xrdroot.cli.shims import RootModule

    ROOT: Any = RootModule(pyroot)  # as a script imports it, and not installed for others
    sizes: list[int] = []
    histogram = ROOT.TH1F("h", "", 3, 0, 3)

    def script() -> None:
        stream: Any = sys.stdout
        assert ROOT.TH1F is type(histogram)  # and bound, as it is in ROOT's probe
        for _ in range(1 + again):
            stream.c.flush()
            histogram.Print()
            act(ROOT)
            sizes.append(len(stream.c.pending))

    with monkeypatch.context() as patch:
        assert split_run(patch, script) == PRINTED * (1 + again)
    assert sizes[-1] in (0, len(PRINTED))
    return "kept" if sizes[-1] else "flushed"


def counted(text: str = "") -> Callable[[Any], Any]:
    """An event loop, with or without a string for cling to compile, after a ``Count`` has been
    booked once: what the loop itself does, and not the first ``RResultPtr``."""

    def act(ROOT: Any) -> None:
        frame = ROOT.RDataFrame(3)
        (frame.Filter(text) if text else frame).Count().GetValue()

    return act


@pytest.mark.parametrize(
    ("act", "first", "second"),
    [
        (lambda ROOT: None, "kept", "kept"),
        (lambda ROOT: ROOT.gInterpreter.ProcessLine("1;"), "flushed", "flushed"),
        (lambda ROOT: ROOT.gROOT.ProcessLineFast("1;"), "flushed", "flushed"),
        (lambda ROOT: ROOT.gInterpreter.Calc("1+1"), "flushed", "flushed"),
        (lambda ROOT: ROOT.gInterpreter.Declare("int held_by();"), "kept", "kept"),
        (counted(), "flushed", "kept"),
        (counted("rdfentry_ > 1"), "flushed", "kept"),
        (lambda ROOT: ROOT.RDataFrame(3).Describe(), "flushed", "kept"),
        (lambda ROOT: ROOT.TGraph, "flushed", "kept"),
        (lambda ROOT: ROOT.TLatex, "kept", "kept"),
        (lambda ROOT: ROOT.gStyle, "kept", "kept"),
    ],
)
def test_the_buffer_goes_out_after_a_line_cling_runs_and_not_after_one_it_declares(
    monkeypatch: pytest.MonkeyPatch, act: Callable[[Any], Any], first: str, second: str
) -> None:
    """Each as ROOT has it. An event loop runs no line; binding ``RResultPtr<ULong64_t>`` or
    ``TGraph`` for Python does, once."""
    assert ordered(monkeypatch, act) == first
    assert ordered(monkeypatch, act, again=True) == second


def test_a_macro_run_flushes_and_one_loaded_does_not(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    macro = tmp_path / "flushing.C"
    macro.write_text("void flushing() { int a = 1; }\n")
    assert ordered(monkeypatch, lambda ROOT: ROOT.gROOT.LoadMacro(str(macro))) == "kept"
    assert ordered(monkeypatch, lambda ROOT: ROOT.gROOT.Macro(str(macro))) == "flushed"


def test_opening_a_file_runs_the_macros_of_its_plugins_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from xrdroot.pyroot import TFile

    name = str(tmp_path / "opened.root")
    TFile(name, "recreate").Close()
    assert ordered(monkeypatch, lambda ROOT: TFile.Open(name).Close()) == "flushed"
    assert ordered(monkeypatch, lambda ROOT: TFile.Open(name).Close(), again=True) == "kept"


def test_each_type_of_result_is_bound_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``Mean`` and ``Max`` are both ``RResultPtr<double>``; a histogram's pointer, a
    ``Snapshot``'s and ``AsNumpy``'s are others."""
    from xrdroot import pyroot

    frame = pyroot.RDataFrame(3).Define("x", "1. * rdfentry_")
    out = str(tmp_path / "snap.root")

    def after(*booked: Callable[[], Any]) -> str:
        def act(ROOT: Any) -> None:
            stream: Any = sys.stdout
            for each in booked[:-1]:
                each()
            stream.c.flush()
            stdio.printf(PRINTED)
            booked[-1]()

        def script() -> None:
            act(pyroot)
            kept.append(bool(sys.stdout.c.pending))  # type: ignore[attr-defined]

        kept: list[bool] = []
        with monkeypatch.context() as patch:
            split_run(patch, script)
        return "kept" if kept[0] else "flushed"

    def mean() -> Any:
        return frame.Mean("x")

    assert after(mean) == "flushed"
    assert after(mean, lambda: frame.Max("x")) == "kept"
    assert after(mean, lambda: frame.Histo1D("x")) == "flushed"
    assert after(mean, lambda: frame.Take["double"]("x")) == "flushed"
    assert after(lambda: frame.Histo1D("x"), lambda: frame.Histo1D("x")) == "kept"
    assert after(mean, lambda: frame.Snapshot("t", out)) == "flushed"
    assert after(mean, lambda: frame.AsNumpy(["x"])) == "flushed"


def test_a_short_describe_left_last_comes_after_the_scripts_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """df033_Describe.py: ``Describe``'s text waits in the buffer. ``Mean`` sends the first out,
    nothing sends the second, and Python's buffer is written before C's at the end."""
    from xrdroot import pyroot as ROOT

    frame = ROOT.RDataFrame(3).Define("x", "1. * rdfentry_")
    described = []

    def script() -> None:
        described.append(frame.Describe())
        described[0].Print()
        print(f"mean {frame.Mean('x').GetValue()}")
        frame.Describe().Print(shortFormat=True)

    out = split_run(monkeypatch, script)
    assert out == f"{described[0]}mean 1.0\n{described[0].AsString(True)}"
    assert out.endswith("Empty dataframe filling 3 rows")


def test_a_caller_with_no_module_name_is_not_roots_side() -> None:
    made: dict[str, Any] = {"__name__": None, "writer": stdio._writer}
    exec("answer = writer(0)", made)
    assert made["answer"] == ""
    assert stdio._root_side(made["answer"]) is False


#: The actions of a script that print, by whether what they print is left in C's buffer, as
#: ROOT 6.40.04 was asked: the size of the output before and after each.
PRINTERS = {
    "now": """v.ls() l.Print() n.Print() n.ls() r.Print() lv.Print() cut.Print() ax.Print()
        t.Print() t.Scan("b","b>0") ROOT.said() ROOT.sent() ROOT.gROOT.ls() h.Fit("pol0")""",
    "held": """v.Print() m.Print() f1.Print() ROOT.TFormula("fz","x+3").Print() g.Print() ge.Print()
        g2.Print() mg.Print() empty.Print() leg.ls() d.Print() h.Print("all") pf.Print() t.Show(1)
        t.Scan("b") h.Chi2Test(h2,"P") h.KolmogorovTest(h2,"D") h.AndersonDarlingTest(h2,"D")
        ROOT.waits() ROOT.formatted() ROOT.put()""",
}


@pytest.fixture(scope="module")
def printing() -> Iterator[dict[str, Any]]:
    """Something of each class that prints, and functions of C++ that end their lines two ways."""
    from xrdroot import pyroot as ROOT

    two = np.array([1.0, 2.0])
    h, h2 = (ROOT.TH1F(name, "", 3, 0, 3) for name in ("h", "h2"))
    # gROOT.ls() needs an entry even if an earlier test left another directory current.
    h.SetDirectory(ROOT.gROOT)
    for x in (0.5, 0.5, 1.5, 2.5):
        h.Fill(x)
        h2.Fill(x / 1.1)
    t, b = ROOT.TTree("t", "t"), array("d", [1.0])
    t.Branch("b", b, "b/D")
    t.Fill()
    t.Fill()
    g, mg = ROOT.TGraph(2, two, two), ROOT.TMultiGraph()
    full, n = ROOT.TList(), ROOT.TNamed("n", "n")
    mg.Add(g)
    full.Add(n)
    g2 = ROOT.TGraph2D(2, two, two, two)
    ROOT.gInterpreter.Declare("""
        void said() { std::cout << 1.5 << std::endl; }
        void sent() { std::cout << "a" << std::flush; }
        void waits() { std::cout << "a\\n"; } void formatted() { printf("a\\n"); }
        void put() { puts("a"); }""")  # fmt: skip
    pf = ROOT.TProfile("pf", "pf", 2, 0, 1)
    try:
        yield {
            "ROOT": ROOT, "h": h, "h2": h2, "t": t, "g": g, "mg": mg, "l": full, "n": n,
            "g2": g2,        "empty": ROOT.TList(), "v": ROOT.TVectorD(2), "m": ROOT.TMatrixD(2, 2),
            "f1": ROOT.TF1("f1", "x*[0]", 0, 1), "ge": ROOT.TGraphErrors(2, two, two, two, two),
            "r": h.Fit("pol0", "QS"), "lv": ROOT.TLorentzVector(1, 2, 3, 4),
            "cut": ROOT.TCut("a", "b"), "ax": h.GetXaxis(),
            "leg": ROOT.TLegend(0, 0, 1, 1), "d": ROOT.TDatime(2000, 1, 1, 1, 1, 1),
            "pf": pf,
        }  # fmt: skip
    finally:
        for histogram in (h, h2, pf):
            histogram.SetDirectory(None)


def test_the_printing_fixture_takes_its_histograms_out_of_the_directory() -> None:
    """A module-scoped fixture's histograms must not stay in ``gROOT`` for later modules."""
    made_iter = printing.__wrapped__()
    made = next(made_iter)
    try:
        assert [made[name].GetDirectory() is not None for name in ("h", "h2", "pf")] == [
            True, True, True]
    finally:
        with pytest.raises(StopIteration):
            next(made_iter)
    assert [made[name].GetDirectory() is None for name in ("h", "h2", "pf")] == [
        True, True, True]


@pytest.mark.parametrize(
    ("line", "when"),
    [(line, when) for when, lines in PRINTERS.items() for line in lines.split()],
)
def test_what_is_printed_waits_where_root_does_not_flush_it(
    printing: dict[str, Any], monkeypatch: pytest.MonkeyPatch, line: str, when: str
) -> None:
    left: list[bytes] = []

    def script() -> None:
        stream: Any = sys.stdout
        stream.c.flush()
        eval(line, printing)
        left.append(stream.c.pending)

    with monkeypatch.context() as patch:
        out = split_run(patch, script)
    assert out
    assert (left[0].decode(), when) == (out if when == "held" else "", when)


def _plugins(ROOT: Any) -> dict[str, Callable[[], Any]]:
    """The actions ROOT first looks for a plugin in."""
    pad = ROOT.TCanvas("plugged", "", 100, 100)
    line, h = ROOT.TLine(0, 0, 1, 1), ROOT.TH1F("drawn", "", 3, 0, 3)
    t, b = ROOT.TTree("t", "t"), array("d", [1.0])
    t.Branch("b", b, "b/D")
    t.Fill()
    return {
        "line": lambda: (pad.cd(), line.Draw(), pad.Update()),
        "histogram": lambda: (pad.cd(), h.Draw(), pad.Update()),
        "pdf": lambda: pad.SaveAs("a.pdf"), "png": lambda: pad.SaveAs("a.png"),
        "svg": lambda: pad.SaveAs("a.svg"), "macro": lambda: pad.SaveAs("a.C"),
        "root": lambda: pad.SaveAs("a.root"), "count": lambda: t.GetEntries("b>0"),
        "project": lambda: t.Project("drawn", "b"), "all": lambda: t.GetEntries(),
        "formula": lambda: ROOT.TFormula("fa", "x+2"),
        "function": lambda: ROOT.TF1("fb", "x+3", 0, 1),
        "another": lambda: ROOT.TF1("fc", "x+4", 0, 1),
    }  # fmt: skip


@pytest.mark.parametrize(
    "acts",
    [
        "line kept histogram flushed histogram kept pdf flushed png flushed svg kept macro kept"
        " root flushed",
        "png flushed pdf kept png kept",
        "all kept count flushed project kept",
        "project flushed count kept",
        "function flushed another kept formula flushed",
        "formula flushed function flushed",
    ],
)
def test_the_first_use_of_a_plugin_has_cling_run_its_handlers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, acts: str
) -> None:
    """Asked of ROOT 6.40.04 in a fresh process for each line of these."""
    from xrdroot import pyroot
    from xrdroot.cli.shims import RootModule

    ROOT: Any = RootModule(pyroot)
    monkeypatch.chdir(tmp_path)
    plugins, said = _plugins(pyroot), acts.split()
    found: list[str] = []

    def script() -> None:
        stream: Any = sys.stdout
        for name in said[::2]:
            stream.c.write("left", flush=False)
            if name in ("formula", "function", "another"):  # bound as a script looks it up
                _ = ROOT.TFormula if name == "formula" else ROOT.TF1
            plugins[name]()
            found.extend((name, "kept" if stream.c.pending else "flushed"))
            stream.c.flush()

    with monkeypatch.context() as patch:
        split_run(patch, script)
    assert found == said


def test_a_graph_in_space_prints_its_points_and_a_tree_projects_into_a_histogram(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from xrdroot import pyroot as ROOT

    one, two = np.array([1.0]), np.array([2e7])
    ROOT.TGraph2D(1, one, two, one).Print()
    ROOT.TGraph2DErrors(1, one, two, one, one, one, two).Print()
    assert capsys.readouterr().out == (
        "x[0]=1, y[0]=2e+07, z[0]=1\nx[0]=1, y[0]=2e+07, z[0]=1, ex[0]=1, ey[0]=1, ez[0]=2e+07\n"
    )
    t, b = ROOT.TTree("t", "t"), array("d", [0.0])
    t.Branch("b", b, "b/D")
    for b[0] in (0.5, 1.5, 1.5):
        t.Fill()
    into = ROOT.TH1F("into", "", 2, 0, 2)
    assert t.Project("into", "b", "b>1") == 2
    assert [into.GetBinContent(at) for at in (1, 2)] == [0, 2]
