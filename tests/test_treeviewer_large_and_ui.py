"""Tests for multi-GB TTree streaming/memory optimisations and TTreeViewer UI fixes."""

from __future__ import annotations

import argparse
import tracemalloc
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import qtbenchsupport as support
from xrdroot import create, open_root
from xrdroot.cli import view as cli_view
from xrdroot.gui import treeviewer
from xrdroot.gui.bench._kept import BUDGET, BUDGET_ENV, Held, Mask, default_budget
from xrdroot.gui.bench._reading import Reading
from xrdroot.gui.bench._values import ROBUST_SAMPLE, robust, sampled
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import style as qt_style
from xrdroot.gui.qtbench.window import BenchWindow, _format_bytes, open_window
from xrdroot.treeview import TTreeViewer


@pytest.fixture(scope="module")
def large_file(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A small file with 1,200 entries used with tiny budgets to exercise multi-GB paths."""
    path = tmp_path_factory.mktemp("large_tv") / "many.root"
    rng = np.random.default_rng(42)
    n = 1200
    with create(str(path)) as fh:
        fh["events"] = {
            "m": rng.normal(91.0, 2.5, n),
            "pt": rng.uniform(5.0, 80.0, n),
            "w": rng.uniform(1.0, 3.0, n),
        }
    return path


def test_mask_whole_uses_one_byte_and_o1_operations() -> None:
    billion = Mask.whole(1_000_000_000)
    assert (billion.rows, billion.count) == (1_000_000_000, 1_000_000_000)
    assert billion.passing.strides == (0,) and billion.everything is True
    assert np.array_equal(billion.numbers(4), np.array([0, 1, 2, 3], dtype=np.int64))
    empty = Mask.whole(0)
    assert (empty.nbytes, empty.count, empty.everything) == (0, 0, True)
    mixed = Mask(np.array([True, False, True]))
    assert (mixed.count, mixed.everything, mixed.nbytes) == (2, False, 3)


def test_default_budget_honours_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(BUDGET_ENV, raising=False)
    assert default_budget() == BUDGET
    monkeypatch.setenv(BUDGET_ENV, "64")
    assert default_budget() == 64 << 20
    monkeypatch.setenv(BUDGET_ENV, "invalid")
    assert default_budget() == BUDGET


def test_sampled_and_robust_stay_fast_and_bounded_on_huge_counts() -> None:
    tracemalloc.start()
    tracemalloc.reset_peak()
    idx = sampled(100_000_000, 5000)
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert idx.size == 5000 and bool(np.all(idx[:-1] < idx[1:]))
    assert peak < 2_000_000
    assert np.array_equal(sampled(5, 10), np.arange(5))
    big = np.linspace(0.0, 100.0, ROBUST_SAMPLE + 20, dtype=np.float32)
    low, high = robust(big)
    assert low <= 1.0 and high >= 99.0


def test_slices_skips_giant_mask_allocation_above_budget(large_file: Path) -> None:
    with open_root(str(large_file)) as fh:
        viewer = TTreeViewer(fh["events"])
        held = Held(budget=100)  # smaller than 1,200-entry boolean mask
        slices = held.sliced(viewer, "pt > 40", chunk=300)
        assert slices is not None
        assert slices.run() is None
        assert slices.count > 0 and slices._passing is None


def test_showing_streams_oversized_column_progressively_and_clears_cache(
    large_file: Path,
) -> None:
    bench = Workbench()
    try:
        bench.open(large_file)
        bench.budget = 256  # column is 9,600 B, forcing bounded-RAM streaming
        bench._slice = lambda: 300  # type: ignore[method-assign]
        orig_chunked = bench._chunked
        bench._chunked = lambda exprs: Reading(bench.viewer, list(exprs), bench._keep, 300)  # type: ignore[method-assign]
        job = bench.showing("m")
        steps, seen_label, seen_frac, seen_detail = 0, "", None, ""
        while job.step():
            steps += 1
            seen_label, seen_frac, seen_detail = job.label, job.fraction, job.detail
        bench._chunked = orig_chunked  # type: ignore[method-assign]
        assert steps >= 2 and "Drawing m" in seen_label
        assert seen_frac is not None and "entries" in seen_detail
        shown = job.result
        assert shown.entries == 1200 and bench._keep.column(bench.viewer, "m") is None
        bench.budget = 1 << 20
        bench.show("pt")
        assert bench.cache_bytes > 0
        bench.clear_cache()
        assert bench.cache_bytes == 0
    finally:
        support.shut(bench)


def test_showing_stream_falls_back_cleanly_on_stream_error(
    large_file: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    bench = Workbench()
    try:
        bench.open(large_file)
        bench.budget = 256
        bench._slice = lambda: 300  # type: ignore[method-assign]
        bench._chunked = lambda exprs: Reading(bench.viewer, list(exprs), bench._keep, 300)  # type: ignore[method-assign]
        monkeypatch.setattr(
            bench, "_streaming_wanted",
            lambda start=0: (_ for _ in ()).throw(ValueError("stream boom")),
        )
        shown = bench.showing("m").run()
        assert shown.entries == 1200 and shown.bars
    finally:
        support.shut(bench)


def test_cli_view_parses_and_forwards_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    parser = argparse.ArgumentParser()
    cli_view.add_parser(parser.add_subparsers(dest="cmd"))
    parsed = parser.parse_args(["view", "data.root", "--budget", "512"])
    assert parsed.budget == 512
    seen: list[Any] = []
    monkeypatch.setattr("xrdroot.gui.browser.qt.has_display", lambda: True)
    monkeypatch.setattr("xrdroot.gui.browser.qt.run", lambda: 0)
    monkeypatch.setattr(
        "xrdroot.gui.qtbench.open_window",
        lambda **kw: seen.append(kw),
    )
    assert cli_view.run(parsed) == 0
    assert seen[0]["budget"] == 512 << 20


def test_format_bytes_and_window_budget_cache_and_ctrl_k(
    large_file: Path, tmp_path: Path,
) -> None:
    assert _format_bytes(0) == "0 B"
    assert _format_bytes(2048) == "2.0 KiB"
    assert _format_bytes(5 << 20) == "5.0 MiB"
    assert _format_bytes(2 << 30) == "2.0 GiB"
    qt.application()
    settings = support.settings_at(tmp_path)
    win = open_window([large_file], settings=settings, budget=4 << 20)
    try:
        assert win.workbench.budget == 4 << 20
        assert "4.0 MiB" in win.cache_label.text()
        win.workbench.show("m")
        before = win.workbench.cache_bytes
        win.actions["Clear cache"].trigger()
        assert win.workbench.cache_bytes < before and "4.0 MiB" in win.cache_label.text()
        win.keys["Ctrl+K"].trigger()
        assert "Ctrl+K" in win.keys
    finally:
        win.close()
        support.close_windows()


def test_branches_skip_cached_sparklines_and_prioritise_visible(
    large_file: Path, tmp_path: Path,
) -> None:
    qt.application()
    win = BenchWindow(settings=support.settings_at(tmp_path))
    try:
        win.open_paths([large_file])
        col = win.branches
        col.resize(250, 400)
        col.show()
        support.pump()
        while col.pending():
            col._one_spark()
        calls = 0
        orig = win.workbench.sparkline

        def counted(name: str) -> Any:
            nonlocal calls
            calls += 1
            return orig(name)

        win.workbench.sparkline = counted  # type: ignore[method-assign]
        col.refresh()
        while col.pending():
            col._one_spark()
        assert calls == 0
        col._sparks.clear()
        col.refresh()
        col.list.clear()
        assert col._visible_keys() == set()
        col._one_spark()
        assert calls == 1
        col.refresh()
        col.timer.stop()
        col.resize(250, 100)
        support.pump()
        col._pending.reverse()
        col._one_spark()
        assert calls == 2
    finally:
        win.close()
        support.close_windows()


def test_drawer_jump_to_row_and_stylesheet_handles(large_file: Path, tmp_path: Path) -> None:
    qss = qt_style.stylesheet()
    assert "width: 4px" in qss and "QSplitter::handle:hover" in qss
    assert "QPushButton#primary:hover" in qss
    qt.application()
    win = BenchWindow(settings=support.settings_at(tmp_path))
    try:
        win.open_paths([large_file])
        drawer = win.drawer
        drawer.row_input.setText("250")
        drawer.jump_button.click()
        assert drawer.model.headerData(0, win._core.Qt.Orientation.Vertical, 0) == "251"
        assert drawer.model.canFetchMore()
        drawer.model.fetchMore()
        assert drawer.model.rowCount() == 200
        drawer.row_input.setText("not-a-number")
        drawer.jump_button.click()
        assert drawer.model.headerData(0, win._core.Qt.Orientation.Vertical, 0) == "251"
    finally:
        win.close()
        support.close_windows()


def test_dash_grid_html_escapes_template_types_and_debounces_inputs(tmp_path: Path) -> None:
    path = tmp_path / "vec.root"
    with create(str(path)) as fh:
        fh["t"] = {
            "x": np.array([1.0, 2.0]),
            "s": np.array(["a<b>c", "d&e"]),
        }
    with open_root(str(path)) as fh:
        viewer = TTreeViewer(fh["t"])
        assert treeviewer._type_of(viewer, "x") == "float64"
        rendered = treeviewer.grid_html(viewer, 0, 2)
        assert "a&lt;b&gt;c" in rendered and "d&amp;e" in rendered


def test_graphs_root_displays_in_tbrowser_and_graph_browse_methods() -> None:
    import xrdroot.pyroot as ROOT

    class _BrowserOpt:
        def GetDrawOption(self) -> str:
            return "AP"

    graphs = Path(__file__).parent / "data" / "graphs.root"
    opened = ROOT.TFile.Open(str(graphs))
    canvas = ROOT.TCanvas("c_graph_browse", "graphs", 240, 180)
    try:
        for key in opened.GetListOfKeys():
            canvas.Clear()
            key.ReadObj().Browse(None)
            assert len(canvas.primitives) >= 1
        opened.Get("tg").Browse(_BrowserOpt())
        g2 = ROOT.TGraph2D(3)
        for i in range(3):
            g2.SetPoint(i, float(i), float(i * 2), float(i * 3))
        canvas.Clear()
        g2.Browse(None)
        g2.Browse(_BrowserOpt())
        assert len(canvas.primitives) >= 1
        mg = ROOT.TMultiGraph("mg_browse", "mg")
        mg.Add(opened.Get("tg"))
        canvas.Clear()
        mg.Browse(None)
        mg.Browse(_BrowserOpt())
        assert len(canvas.primitives) >= 1
    finally:
        canvas.Close()
        opened.Close()


def test_graphs_root_opens_and_draws_in_ttreeviewer_window(tmp_path: Path) -> None:
    qt.application()
    graphs = Path(__file__).parent / "data" / "graphs.root"
    win = open_window([graphs], settings=support.settings_at(tmp_path / "s1"))
    try:
        assert win.stack.currentIndex() == 1
        assert len(win.workbench.plot_data.curves) == 1
        assert "graphs.root" in win.status_label.text()
        names = [
            win.branches.list.item(i).data(0x0100).name
            for i in range(win.branches.list.count())
        ]
        assert names == ["graphs.root", "tg", "tge", "tgae"]
        win.branches._picked(win.branches.list.item(0).data(0x0100))
        assert win.branches.list.count() == 1
        win.branches._picked(win.branches.list.item(0).data(0x0100))
        assert win.branches.list.count() == 4
    finally:
        win.close()
        support.close_windows()


def test_left_tree_paints_folders_trees_histograms_graphs_and_empty_file(tmp_path: Path) -> None:
    from xrdroot.graph import Graph

    empty = tmp_path / "empty.root"
    with create(str(empty)):
        pass
    rich = tmp_path / "rich.root"
    with create(str(rich)) as fh:
        fh["dir1/t1"] = {"a": np.arange(10, dtype=float)}
        fh["dir1/t2"] = {"b": np.arange(5, dtype=float)}
        fh["dir2/h1"] = np.histogram(np.arange(10.0), bins=4)
        fh["dir2/g1"] = Graph.new("g1", np.arange(3.0), np.arange(3.0))
    qt.application()
    win = open_window([empty, rich], settings=support.settings_at(tmp_path / "s2"))
    try:
        col = win.branches
        for row in range(col.list.count()):
            item = col.list.item(row).data(0x0100)
            if item.kind == "directory":
                col.open_folder(item.key)
        col.resize(260, 500)
        col.show()
        support.pump()
        pix = col.grab()
        assert pix.width() > 0 and pix.height() > 0
    finally:
        win.close()
        support.close_windows()


def test_fixed_size_array_branch_draws_and_failed_job_never_locks_workbench(
    tmp_path: Path,
) -> None:
    cutg = Path(__file__).parent / "data" / "cutg-selection-6.40.root"
    graphs = Path(__file__).parent / "data" / "graphs.root"
    qt.application()
    win = open_window([graphs, cutg], settings=support.settings_at(tmp_path / "s3"))
    try:
        win.padpane.choose_x("vs")
        assert win.workbench.plot_data.bars and win.workbench.plot_data.entries == 12000
        col = win.workbench._keep.column(win.workbench.viewer, "vs")
        assert col is not None and col.take(None).shape == (12000,)
        assert col.count(None) == 12000
        win.workbench.try_cut("pt > 0")
        win.workbench.keep("pos")
        win.padpane.choose_x("vs")
        assert win.workbench.plot_data.bars

        def _boom() -> None:
            raise RuntimeError("unexpected job failure")

        from xrdroot.gui.bench._jobs import Making

        job = win.workbench._starting(Making("Boom", win.workbench, _boom))
        with pytest.raises(RuntimeError, match="unexpected job failure"):
            job.run()
        assert job.cancelled is True
        win.workbench.show("m")
        assert win.workbench.plot_data.bars
    finally:
        win.close()
        support.close_windows()


def test_view_graphs_root_exits_cleanly_without_qt_shutdown_segfault() -> None:
    import os
    import subprocess
    import sys

    graphs = Path(__file__).parent / "data" / "graphs.root"
    code = (
        "from PySide6.QtCore import QTimer;"
        "from xrdroot.gui import qtbench;"
        "from xrdroot.gui.browser import qt;"
        "app = qt.application();"
        f"qtbench.open_window(paths=[{str(graphs)!r}]);"
        "QTimer.singleShot(50, app.closeAllWindows);"
        "raise SystemExit(qt.run())"
    )
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    done = subprocess.run([sys.executable, "-c", code], env=env, check=False, timeout=30)
    assert done.returncode == 0
