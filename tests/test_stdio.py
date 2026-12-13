"""A PyROOT script's standard output into a pipe: Python's buffer and C's, in ROOT's order."""

from __future__ import annotations

import io
import os
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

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
    """multifit.py: the fit's lines come from pyfit, and are out before the script's even so."""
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
    assert lines[-2].startswith(" Kolmo Prob ")
    assert lines[-1] == "the script, first"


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


def test_a_caller_with_no_module_name_is_not_roots_side() -> None:
    made: dict[str, Any] = {"__name__": None, "side": stdio._root_side}
    exec("answer = side(0)", made)
    assert made["answer"] is False
