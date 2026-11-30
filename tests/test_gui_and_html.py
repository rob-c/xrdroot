"""The HTML, window, Dash and gVirtualX additions: what each answers, and what it refuses."""

from __future__ import annotations

import os
from typing import Any

import pytest

from xrdroot import Histogram, TRandom3
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui import dash, window
from xrdroot.gui.window import CanvasWindow, qt_modules
from xrdroot.plot.html import html_of, write_html
from xrdroot.pyroot.graphics.virtualx import (
    BatchVirtualX,
    QtVirtualX,
    set_virtual_x,
    virtual_x,
)

#: Qt needs a window system even when it has no display; the offscreen platform is it.
OFFSCREEN = {"QT_QPA_PLATFORM": "offscreen"}


def histogram(n: int = 300) -> Any:
    """A small Gaussian histogram to draw."""
    booked = Histogram.book("h", (20, -3, 3))
    booked.fill(TRandom3(1).gaus(0, 1, n=n))
    return booked


# -- stage 1: the gVirtualX seam ----------------------------------------------


def test_the_default_window_system_is_batch_and_says_so() -> None:
    system = BatchVirtualX()
    assert system.IsBatch() is True
    assert system.GetName() == "batch"
    assert system.GetDisplay() == ""
    assert system.InheritsFrom("TVirtualX") is True
    assert system.InheritsFrom("TGQt") is False
    assert "batch" in repr(system)


def test_the_qt_window_system_reports_itself_as_tgqt() -> None:
    system = QtVirtualX()
    assert system.IsBatch() is False
    assert system.GetName() == "qt"
    assert system.GetDisplay() == "qt"
    assert system.InheritsFrom("TGQt") is True
    assert system.InheritsFrom("TVirtualX") is True
    assert system.InheritsFrom("TGCocoa") is False


def test_qt_records_what_a_window_would_have_been_asked() -> None:
    system = QtVirtualX()
    system.SetTitle("canvas")
    system.MapWindow(1)
    system.Flush(1)
    system.SetCursor()
    assert system.GetTitle() == "canvas"
    assert [name for name, _ in system.calls] == ["SetTitle", "MapWindow", "Flush", "SetCursor"]


def test_the_window_system_can_be_chosen_and_a_stranger_is_refused() -> None:
    previous = virtual_x()
    try:
        assert set_virtual_x("qt").GetName() == "qt"
        assert virtual_x().GetName() == "qt"
        assert set_virtual_x("batch").IsBatch() is True
        with pytest.raises(UnsupportedFeatureError, match="is not a window system"):
            set_virtual_x("x11")
    finally:
        set_virtual_x(previous.GetName())


# -- stage 3: HTML -------------------------------------------------------------


def test_a_histogram_writes_html_that_shows_it() -> None:
    page = html_of(histogram())
    assert "<div" in page
    assert "plotly" in page.lower()


def test_write_html_writes_the_file_and_returns_it(tmp_path: Any) -> None:
    written = write_html(histogram(), tmp_path / "h.html")
    assert (tmp_path / "h.html").read_text(encoding="utf-8") == written
    assert len(written) > 1000


def test_a_backend_that_cannot_serialise_refuses_by_name() -> None:
    with pytest.raises(UnsupportedFeatureError, match="matplotlib backend cannot write HTML"):
        html_of(histogram(), backend="matplotlib")


# -- stage 2: the Qt window ----------------------------------------------------


def test_the_window_shows_the_object_it_was_given() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    opened = CanvasWindow(histogram())
    try:
        assert opened.show().visible is True
        assert "h" in opened._window.windowTitle()
        assert opened._window.centralWidget() is not None
    finally:
        opened.close()
    assert opened.visible is False


def test_the_window_edits_a_scale_and_saves_the_picture(tmp_path: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    opened = CanvasWindow(histogram())
    try:
        assert opened.log("y") is False
        opened.set_log("y", True)
        assert opened.log("y") is True
        written = opened.save(tmp_path / "canvas.png")
        assert (tmp_path / "canvas.png").read_bytes()[:4] == b"\x89PNG"
        assert written.endswith("canvas.png")
    finally:
        opened.close()


def test_qt_missing_is_refused_in_a_sentence(monkeypatch: Any) -> None:
    monkeypatch.setitem(__import__("sys").modules, "PySide6", None)
    with pytest.raises(UnsupportedFeatureError, match="pip install xrdroot"):
        qt_modules()


# -- stage 4: the Dash adapter -------------------------------------------------


def test_the_dash_figure_is_plotly_json() -> None:
    described = dash.figure_json(histogram())
    assert '"data"' in described
    assert "scatter" in described or "bar" in described


def test_serving_without_dash_is_refused_in_a_sentence() -> None:
    with pytest.raises(UnsupportedFeatureError, match="serving a plot as a page needs Dash"):
        dash.serve(histogram())


def test_window_module_is_the_one_exported() -> None:
    assert window.CanvasWindow is CanvasWindow


# -- stage 6: TRI over the bin centres ----------------------------------------


def two_dimensional() -> Any:
    """A small two-dimensional histogram to triangulate."""
    booked = Histogram.book("h2tri", (9, -3, 3), (9, -3, 3))
    rng = TRandom3(3)
    booked.fill(rng.gaus(0, 1, n=800), rng.gaus(0, 1.2, n=800))
    return booked


def test_tri_draws_a_delaunay_mesh_in_plotly() -> None:
    pytest.importorskip("plotly")
    drawn = two_dimensional().plot(backend="plotly", option="TRI")
    kinds = sorted({trace.type for trace in drawn.data})
    assert kinds == ["mesh3d"]
    assert len(drawn.data[0].x) == 81


def test_tri_on_a_backend_without_a_third_dimension_refuses_by_name() -> None:
    pytest.importorskip("matplotlib")
    with pytest.raises(UnsupportedFeatureError, match="draw it with backend='plotly'"):
        two_dimensional().plot(backend="matplotlib", option="TRI")
