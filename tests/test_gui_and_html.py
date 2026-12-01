"""The HTML, window, Dash and gVirtualX additions: what each answers, and what it refuses."""

from __future__ import annotations

import os
from typing import Any, ClassVar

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
    assert system.GetName() == "TVirtualX"
    assert system.GetDisplay() == ""
    assert system.InheritsFrom("TVirtualX") is True
    assert system.InheritsFrom("TGQt") is False
    assert system.NAME == "batch"
    assert "BatchVirtualX" in repr(system)


def test_the_qt_window_system_reports_itself_as_tgqt() -> None:
    system = QtVirtualX()
    assert system.IsBatch() is False
    assert system.GetName() == "TGQt"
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
        assert set_virtual_x("qt").GetName() == "TGQt"
        assert virtual_x().GetName() == "TGQt"
        assert set_virtual_x("batch").IsBatch() is True
        with pytest.raises(UnsupportedFeatureError, match="is not a window system"):
            set_virtual_x("x11")
    finally:
        set_virtual_x(previous.NAME)


# -- stage 3: HTML -------------------------------------------------------------


def test_a_histogram_writes_html_that_shows_it() -> None:
    page = html_of(histogram())
    assert "<div" in page
    assert "plotly" in page.lower()


def test_write_html_writes_the_file_and_returns_it(tmp_path: Any) -> None:
    written = write_html(histogram(), tmp_path / "h.html")
    assert (tmp_path / "h.html").read_text(encoding="utf-8") == written
    assert len(written) > 1000
    assert write_html(histogram()).startswith("<div")  # no path: the page itself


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


def test_a_qt_session_answers_tgqt_while_its_window_is_open_and_batch_after() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xrdroot.pyroot.graphics import virtualx

    before = virtualx.gVirtualX.NAME
    set_virtual_x("qt")
    opened = CanvasWindow(histogram())
    try:
        assert virtualx.gVirtualX.GetName() == "TGQt"
        assert virtualx.gVirtualX.IsBatch() is False
        assert virtualx.gVirtualX.InheritsFrom("TGQt") is True
    finally:
        opened.close()
        set_virtual_x(before)
    assert virtualx.gVirtualX.GetName() == "TVirtualX"
    assert virtualx.gVirtualX.IsBatch() is True


class _FakeDash:
    """A Dash stand-in: records the layout and the callbacks this module registers."""

    callbacks: ClassVar[list[tuple[Any, Any]]] = []

    def __init__(self, name: str) -> None:
        self.name = name
        self.layout: Any = None


def _fake_dash_modules() -> tuple[Any, Any, Any]:
    """``(dash, dash.html, dash.dcc)`` modules shaped as the real ones are used."""
    import sys
    import types

    dash = types.ModuleType("dash")
    html = types.ModuleType("dash.html")
    dcc = types.ModuleType("dash.dcc")

    class Div:
        def __init__(self, children: Any = None, **rest: Any) -> None:
            self.children = children

    class Graph:
        def __init__(self, figure: Any = None, **rest: Any) -> None:
            self.figure = figure

    def callback(*outputs: Any) -> Any:
        def wrap(function: Any) -> Any:
            _FakeDash.callbacks.append((outputs, function))
            return function

        return wrap

    def Input(component: str, prop: str) -> tuple[str, str, str]:
        return ("in", component, prop)

    def Output(component: str, prop: str) -> tuple[str, str, str]:
        return ("out", component, prop)

    dcc.Input = Div
    html.Div = Div
    html.Input = Div
    dcc.Graph = Graph
    dash.Input = Input
    dash.Output = Output
    dash.Dash = _FakeDash
    dash.html = html
    dash.dcc = dcc
    dash.callback = callback
    sys.modules["dash"] = dash
    sys.modules["dash.html"] = html
    sys.modules["dash.dcc"] = dcc
    return dash, html, dcc


def test_serving_with_dash_builds_a_page_with_the_figure(monkeypatch: Any) -> None:
    dash_module, _, _ = _fake_dash_modules()
    monkeypatch.setitem(__import__("sys").modules, "dash", dash_module)
    _FakeDash.callbacks.clear()
    app = dash.serve(histogram())
    assert isinstance(app, _FakeDash)
    assert app.layout is not None
    graph = app.layout.children[0]
    assert sorted({trace.type for trace in graph.figure.data})


def test_a_served_page_offers_a_redraw_callback_that_carries_the_option(monkeypatch: Any) -> None:
    dash_module, _, _ = _fake_dash_modules()
    monkeypatch.setitem(__import__("sys").modules, "dash", dash_module)
    _FakeDash.callbacks.clear()
    dash.serve(histogram(), option="HIST")
    assert _FakeDash.callbacks, "serve must register the option callback"
    _, function = _FakeDash.callbacks[-1]
    redrawn = function("HIST")
    assert redrawn is not None


def test_the_packages_own_namespace_hands_out_its_parts_lazily() -> None:
    import xrdroot.gui as gui

    assert gui.CanvasWindow is CanvasWindow
    assert callable(gui.figure_json)
    assert callable(gui.serve)
    with pytest.raises(AttributeError, match="no_such_part"):
        gui.no_such_part  # noqa: B018


def test_the_menus_slots_flip_a_scale_and_save_the_picture(monkeypatch: Any, tmp_path: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.chdir(tmp_path)
    import xrdroot.gui as gui

    opened = gui.show(histogram())
    try:
        assert opened.visible is True
        opened._toggle("y")()  # the slot a menu action connects to
        assert opened.log("y") is True
        opened._save_clicked()
        assert (tmp_path / "xrdroot-canvas.png").read_bytes()[:4] == b"\x89PNG"
    finally:
        opened.close()
