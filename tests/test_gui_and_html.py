"""The HTML, window, Dash and gVirtualX additions: what each answers, and what it refuses."""

from __future__ import annotations

import os
import sys
from typing import Any, ClassVar

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot import Graph, Histogram, TRandom3
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui import dash, window
from xrdroot.gui.window import CanvasWindow, qt_modules
from xrdroot.plot.html import html_of, write_html
from xrdroot.pyroot.graphics.compare import compare_images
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


def filled() -> Any:
    """A drawn histogram on its own canvas, for the window to be given."""
    made = ROOT.TH1F("hw", "", 20, -3.0, 3.0)
    for value in (-2, -1, -1, 0, 0, 0, 1, 2):
        made.Fill(float(value))
    made.Draw()
    return made


# -- stage 1: the gVirtualX seam ----------------------------------------------


def test_the_default_window_system_is_batch_and_says_so() -> None:
    system = BatchVirtualX()
    assert system.IsBatch() is True
    assert system.GetName() == "batch"
    assert system.GetDisplay() == ""
    assert system.InheritsFrom("TVirtualX") is True
    assert system.InheritsFrom("TGQt") is False
    assert "batch" in repr(system)


def test_the_session_s_window_system_shows_itself_as_the_one_it_delegates_to() -> None:
    """``gVirtualX`` is a proxy a macro holds once; printed, it is the system now chosen."""
    from xrdroot.canvas.virtualx import gVirtualX as session

    assert repr(session) == repr(session._chosen)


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


def test_a_fixed_histogram_s_html_is_the_same_twice() -> None:
    """The page a picture makes is a diff test: the same picture twice is the same page."""
    assert html_of(histogram()) == html_of(histogram())
    assert 'id="picture"' in html_of(histogram())


def test_write_html_writes_the_file_and_returns_it(tmp_path: Any) -> None:
    written = write_html(histogram(), tmp_path / "h.html")
    assert (tmp_path / "h.html").read_text(encoding="utf-8") == written
    assert len(written) > 1000


def test_write_html_without_a_path_returns_the_page_and_writes_nothing(tmp_path: Any,
                                                                     monkeypatch: Any) -> None:
    monkeypatch.chdir(tmp_path)
    assert write_html(histogram()) == html_of(histogram())
    assert list(tmp_path.iterdir()) == []


def test_a_backend_that_cannot_serialise_refuses_by_name() -> None:
    with pytest.raises(UnsupportedFeatureError, match="matplotlib backend cannot write HTML"):
        html_of(histogram(), backend="matplotlib")


def test_the_hover_says_the_bin_and_its_content() -> None:
    figure = histogram().plot(backend="plotly")
    assert "x: %{x:G}" in figure.data[0].hovertemplate
    assert "content: %{y:G}" in figure.data[0].hovertemplate


def test_the_hover_names_a_graph_s_value_by_its_axis() -> None:
    made = Graph.new("g", [1, 2, 3], [2, 3, 1])
    hover = made.plot(backend="plotly", option="AP").data[0].hovertemplate
    assert "y: %{y:G}" in hover


def test_a_time_axis_gets_a_rangeslider_under_it() -> None:
    made = ROOT.TH1F("ht", "", 10, 0.0, 10.0)
    made.Fill(1.0)
    made.GetXaxis().SetTimeDisplay(True)
    assert made._xrd.plot(backend="plotly").layout.xaxis.rangeslider.visible is True


def test_the_rangeslider_is_asked_for_by_keyword_too() -> None:
    figure = histogram().plot(backend="plotly", timex=True)
    assert figure.layout.xaxis.rangeslider.visible is True


def test_tri_draws_the_delaunay_mesh_in_plotly() -> None:
    """The stage-6 pin: ``TRI`` is a mesh, a vertex a bin."""
    h2 = Histogram.book("h2", (9, 0.0, 9.0), (9, 0.0, 9.0))
    xs, ys = np.meshgrid(np.arange(9) + 0.5, np.arange(9) + 0.5, indexing="ij")
    h2.fill(xs.ravel(), ys.ravel(), weight=(1.0 + 0.5 * xs + 0.25 * ys).ravel())
    figure = h2.plot(backend="plotly", option="TRI")
    assert [trace.type for trace in figure.data] == ["mesh3d"]
    assert len(figure.data[0].x) == 81


def test_the_package_s_lazy_parts_resolve_and_a_stranger_does_not() -> None:
    """Everything ``xrdroot.gui`` exports arrives by ``__getattr__``, lazily."""
    import xrdroot.gui as gui

    assert gui.CanvasWindow is CanvasWindow
    assert gui.Node is not None and gui.node_of is not None
    assert gui.backends is not None and gui.render_3d is not None
    assert callable(gui.figure_json) and callable(gui.serve)
    with pytest.raises(AttributeError):
        _ = gui.nonesuch


def test_show_opens_a_window_over_a_canvas_and_hands_it_back() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import xrdroot.gui as gui

    shown = ROOT.TCanvas("opened", "", 700, 500)
    filled()
    opened = gui.show(shown)
    try:
        assert opened.visible is True
    finally:
        opened.close()


# -- stage 2: the Qt window ----------------------------------------------------


def test_the_window_shows_the_canvas_it_was_given() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    filled()
    opened = CanvasWindow(ROOT.gPad, title="mine")
    try:
        assert opened.show().visible is True
        assert opened._window.windowTitle() == "mine"
        assert opened._window.centralWidget() is not None
    finally:
        opened.close()
    assert opened.visible is False


def test_the_window_renders_a_deep_pad_by_the_page_that_turns() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xrdroot.gui.window import web_engine

    if web_engine() is None:
        pytest.skip("PySide6 without its web engine")
    import shiboken6

    canvas = ROOT.TCanvas("deep", "", 400, 300)
    surface = ROOT.TH2F("h2", "", 3, 0.0, 3.0, 3, 0.0, 3.0)
    surface.Fill(1.0, 1.0)
    surface.Draw("SURF")
    opened = CanvasWindow(canvas)
    try:
        assert opened._interactive() is False  # the raster until it is asked
        opened.SetRendering("auto")
        assert opened._interactive() is True
        view = opened._window.centralWidget()
        assert type(view).__name__ == "QWebEngineView"
        opened.refresh()  # the view is already made: the page is loaded again
        opened.SetRendering("raster")
        assert type(opened._window.centralWidget()).__name__ == "QLabel"
        assert not shiboken6.isValid(view)  # the view went when the raster came back
    finally:
        opened.close()


def test_a_closed_window_destroys_its_page_and_can_be_closed_again() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xrdroot.gui.window import web_engine

    if web_engine() is None:
        pytest.skip("PySide6 without its web engine")
    import shiboken6

    filled()
    opened = CanvasWindow(ROOT.gPad)
    opened.SetRendering("interactive")
    view = opened._window.centralWidget()
    window = opened._window
    try:
        assert shiboken6.isValid(view) and shiboken6.isValid(window)
    finally:
        opened.close()
    assert opened.visible is False
    assert not shiboken6.isValid(view)
    assert not shiboken6.isValid(window)
    opened.close()
    assert opened.visible is False


def test_the_window_renders_interactively_when_it_is_asked_for_by_name() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xrdroot.gui.window import web_engine

    if web_engine() is None:
        pytest.skip("PySide6 without its web engine")
    filled()
    opened = CanvasWindow(ROOT.gPad)
    try:
        opened.SetRendering("interactive")  # a plain pad, asked for by name, turns too
        assert opened._interactive() is True
        assert type(opened._window.centralWidget()).__name__ == "QWebEngineView"
        opened.SetRendering("auto")
        assert opened._interactive() is False  # plain data: auto is the raster
    finally:
        opened.close()


def test_set_rendering_refuses_a_word_it_does_not_know() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    filled()
    opened = CanvasWindow(ROOT.gPad)
    try:
        with pytest.raises(UnsupportedFeatureError, match="is not a rendering this window knows"):
            opened.SetRendering("canvas")
    finally:
        opened.close()


def test_the_interactive_rendering_names_the_engine_it_lacks(monkeypatch: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xrdroot.gui import window as wired

    filled()
    opened = CanvasWindow(ROOT.gPad)
    try:
        monkeypatch.setattr(wired, "web_engine", lambda: None)
        with pytest.raises(UnsupportedFeatureError, match="does not ship it"):
            opened.SetRendering("interactive")
    finally:
        opened.close()


def test_the_window_names_itself_after_the_pad_it_shows() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    opened = CanvasWindow(ROOT.TCanvas("named", "", 700, 500))
    try:
        assert "named" in opened._window.windowTitle()
    finally:
        opened.close()


def test_the_window_edits_the_pad_and_saves_what_the_batch_saves(tmp_path: Any) -> None:
    """The acceptance: open, set ``logy``, save, and compare with the batch picture."""
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    plain = ROOT.TCanvas("plain", "", 700, 500)
    drawn = filled()
    plain.SaveAs(tmp_path / "plain.png")
    shown = ROOT.TCanvas("shown", "", 700, 500)
    drawn.Draw()
    opened = CanvasWindow(shown)
    try:
        assert opened.log("y") is False
        opened.set_log("y", True)
        assert opened.log("y") is True
        opened.set_range("x", (-1.0, 0.5))
        written = opened.save(tmp_path / "window.png")
        assert written.endswith("window.png")
        assert (tmp_path / "window.png").read_bytes()[:4] == b"\x89PNG"
    finally:
        opened.close()
    shown.SaveAs(tmp_path / "batch.png")
    assert compare_images(tmp_path / "window.png", tmp_path / "batch.png") == pytest.approx(1.0)
    assert compare_images(tmp_path / "plain.png", tmp_path / "window.png") < 0.99


def test_the_window_shows_an_engine_pad_and_edits_its_members(tmp_path: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from xrdroot.canvas.model import Pad

    pad = Pad("TPad", {"TNamed": {"fName": "p", "fTitle": ""}, "fX1": 0.0, "fY1": 0.0,
                       "fX2": 1.0, "fY2": 1.0})  # fmt: skip
    opened = CanvasWindow(pad)
    try:
        assert "p" in opened._window.windowTitle()
        assert opened.log("y") is False
        opened.set_log("y", True)
        assert pad.members["fLogy"] == 1
        opened.set_range("x", (0.2, 0.8))
        assert (pad.members["fUxmin"], pad.members["fUxmax"]) == (0.2, 0.8)
        opened.save(tmp_path / "engine.png")
        assert (tmp_path / "engine.png").stat().st_size > 100
    finally:
        opened.close()


def test_the_window_takes_the_members_of_a_pad_and_a_stranger_is_refused(tmp_path: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    members = {"TNamed": {"fName": "m", "fTitle": ""}, "fX1": 0.0, "fY1": 0.0,
               "fX2": 1.0, "fY2": 1.0}  # fmt: skip
    opened = CanvasWindow(members)
    try:
        assert "canvas" in opened._window.windowTitle()
        opened.set_log("x", True)
        assert members["fLogx"] == 1
        with pytest.raises(ValueError, match="a pad ranges over x or y"):
            opened.set_range("z", (0.0, 1.0))
        opened.set_range("x", (0.1, 0.9))
        assert (members["fUxmin"], members["fUxmax"]) == (0.1, 0.9)
        opened.save(tmp_path / "members.png")
        assert (tmp_path / "members.png").stat().st_size > 100
    finally:
        opened.close()
    with pytest.raises(TypeError, match="only a canvas or a pad can be rendered"):
        CanvasWindow(histogram())


def test_the_menu_slots_flip_a_scale_ask_a_range_and_save(monkeypatch: Any, tmp_path: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    shown = ROOT.TCanvas("menus", "", 700, 500)
    filled()
    opened = CanvasWindow(shown)
    try:
        opened._toggle("y")()
        assert opened.log("y") is True
        monkeypatch.setattr(
            opened._QtWidgets.QInputDialog, "getText",
            staticmethod(lambda *_args, **_rest: ("-1, 0.5", True)),
        )  # fmt: skip
        opened._range_edit("x")()
        assert (shown.members["fUxmin"], shown.members["fUxmax"]) == (-1.0, 0.5)
        monkeypatch.chdir(tmp_path)
        opened._save_clicked()
        assert (tmp_path / "xrdroot-canvas.png").read_bytes()[:4] == b"\x89PNG"
    finally:
        opened.close()


def test_a_range_dialog_cancelled_or_mistyped_leaves_the_pad_alone(monkeypatch: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    shown = ROOT.TCanvas("menus2", "", 700, 500)
    filled()
    opened = CanvasWindow(shown)
    try:
        for answer in (("", False), ("one two", True)):
            monkeypatch.setattr(
                opened._QtWidgets.QInputDialog, "getText",
                staticmethod(lambda *_a, _answer=answer, **_k: _answer),
            )  # fmt: skip
            opened._range_edit("x")()
        assert "fUxmin" not in shown.members
    finally:
        opened.close()


def test_the_web_engine_is_absent_where_the_binding_ships_without_it(monkeypatch: Any) -> None:
    import builtins

    from xrdroot.gui.window import web_engine

    real_import = builtins.__import__

    def without_web_engine(name: str, *arguments: Any, **given: Any) -> Any:
        fromlist = arguments[2] if len(arguments) > 2 else given.get("fromlist", ())
        # `from PySide6 import QtWebEngineWidgets` imports the parent with the engine
        # named in the fromlist: a binding that ships without it answers from here.
        if "QtWebEngineWidgets" in (fromlist or ()):
            raise ImportError(name)
        return real_import(name, *arguments, **given)

    monkeypatch.setattr(builtins, "__import__", without_web_engine)
    assert web_engine() is None  # the window falls back to the raster, silently


def test_qt_missing_is_refused_in_a_sentence(monkeypatch: Any) -> None:
    monkeypatch.setitem(sys.modules, "PySide6", None)
    with pytest.raises(UnsupportedFeatureError, match="pip install xrdroot"):
        qt_modules()


def test_the_style_provider_reaches_the_session_s_own_gstyle() -> None:
    """``display.style`` is the window's way up to ``gStyle`` without an upward import."""
    from xrdroot.plugins import lookup
    from xrdroot.pyroot.graphics.style import current_style

    assert callable(lookup("display.style"))
    assert lookup("display.style")() is current_style()
    assert repr(ROOT.gStyle) == repr(current_style())


def test_the_window_writes_style_options_back_through_gstyle() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    shown = ROOT.TCanvas("styled", "", 700, 500)
    filled()
    opened = CanvasWindow(shown)
    try:
        assert opened.opt("stat") is True and opened.opt("title") is True
        opened._flip_opt("stat")()
        assert opened.opt("stat") is False and ROOT.gStyle.GetOptStat() == 0
        opened.set_opt("title", False)
        assert ROOT.gStyle.GetOptTitle() == 0
        with pytest.raises(ValueError, match="the style options are stat and title"):
            opened.opt("colour")
        with pytest.raises(ValueError, match="the style options are stat and title"):
            opened.set_opt("colour", True)
    finally:
        opened.set_opt("stat", True)
        opened.set_opt("title", True)
        opened.close()


def test_turning_the_stat_box_off_changes_the_picture(tmp_path: Any) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    shown = ROOT.TCanvas("boxed", "", 700, 500)
    filled()
    opened = CanvasWindow(shown)
    try:
        opened.save(tmp_path / "boxed.png")
        opened.set_opt("stat", False)
        opened.save(tmp_path / "boxless.png")
    finally:
        opened.set_opt("stat", True)
        opened.close()
    assert compare_images(tmp_path / "boxed.png", tmp_path / "boxless.png") < 1.0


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


def test_the_window_makes_the_graphics_system_qt_and_closing_puts_batch_back() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    system = ROOT.gVirtualX

    before = system.GetName()
    shown = ROOT.TCanvas("switcher", "", 700, 500)
    filled()
    opened = CanvasWindow(shown)
    try:
        assert system.GetName() == "qt"
        assert system.IsBatch() is False
        assert system.InheritsFrom("TGQt") is True
    finally:
        opened.close()
    assert system.GetName() == before
    assert system.IsBatch() is True


class _FakeDash:
    """A Dash stand-in: records the layout and the callbacks this module registers."""

    callbacks: ClassVar[list[tuple[Any, Any]]] = []
    runs: ClassVar[list[tuple[int, bool]]] = []

    def __init__(self, name: str) -> None:
        self.name = name
        self.layout: Any = None

    def run(self, port: int = 8050, debug: bool = False) -> None:
        """Where the port a command asked for is checked: a served page is never started."""
        _FakeDash.runs.append((int(port), bool(debug)))


def _fake_dash_modules() -> tuple[Any, Any, Any]:
    """``(dash, dash.html, dash.dcc)`` modules shaped as the real ones are used."""
    import types

    dash = types.ModuleType("dash")
    html = types.ModuleType("dash.html")
    dcc = types.ModuleType("dash.dcc")

    class Div:
        def __init__(self, children: Any = None, **rest: Any) -> None:
            self.children = children
            self.kwargs = rest

    class Graph:
        def __init__(self, figure: Any = None, **rest: Any) -> None:
            self.figure = figure
            self.kwargs = rest

    class Control:
        """The option box, the slider, the checklist, the menu and the store alike: it
        records what it was given."""

        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    class Button(Control):
        """A button: its caption is its children, and what it records is its id and clicks."""

        def __init__(self, children: Any = None, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.children = children

    class Triggered:
        """``dash.ctx``: which control fired, set by the test that calls the callback."""

        triggered_id: str | None = None

    def callback(*wired: Any) -> Any:
        def wrap(function: Any) -> Any:
            _FakeDash.callbacks.append((wired, function))
            return function

        return wrap

    def Input(component: str, prop: str) -> tuple[str, str, str]:
        return ("in", component, prop)

    def Output(component: str, prop: str) -> tuple[str, str, str]:
        return ("out", component, prop)

    def State(component: str, prop: str) -> tuple[str, str, str]:
        return ("state", component, prop)

    def send_file(path: str) -> dict[str, str]:
        """``dcc.send_file``: the download a page sends, cut down to where the file is."""
        return {"filename": path}

    dcc.Input = Control
    dcc.RangeSlider = Control
    dcc.Checklist = Control
    dcc.Dropdown = Control
    dcc.Store = Control
    dcc.Download = Control
    dcc.send_file = send_file
    html.Div = Div
    html.Button = Button
    dcc.Graph = Graph
    dash.Input = Input
    dash.Output = Output
    dash.State = State
    dash.ctx = Triggered()
    dash.Dash = _FakeDash
    dash.html = html
    dash.dcc = dcc
    dash.callback = callback
    sys.modules["dash"] = dash
    sys.modules["dash.html"] = html
    sys.modules["dash.dcc"] = dcc
    return (dash, html, dcc)


def _callback(*outputs: str) -> Any:
    """The function a served page registered for the outputs named, in their order.

    Both pages below are found this way rather than by position: what is under test is that
    a control's callback leaves the right things on the page, not the order Dash was handed
    them in.
    """
    for wired, function in _FakeDash.callbacks:
        if [end[1] for end in wired[: len(outputs)]] == list(outputs):
            return function
    raise AssertionError(f"no callback writes {outputs}: {_FakeDash.callbacks}")


def test_the_served_page_is_one_callback_with_the_option_box_and_a_range_slider(
    monkeypatch: Any,
) -> None:
    dash_module, _, _ = _fake_dash_modules()
    monkeypatch.setitem(sys.modules, "dash", dash_module)
    _FakeDash.callbacks.clear()
    app = dash.serve(histogram(), option="HIST")
    assert isinstance(app, _FakeDash)
    graph, box, slider = app.layout.children
    assert graph.figure is not None
    assert box.kwargs["value"] == "HIST"
    low, high = slider.kwargs["min"], slider.kwargs["max"]
    assert low < high and slider.kwargs["value"] == [low, high]
    (wired, _), = _FakeDash.callbacks
    assert [end[1] for end in wired[1:]] == ["option", "range"]


def test_the_one_callback_redraws_after_a_range_change(monkeypatch: Any) -> None:
    dash_module, _, _ = _fake_dash_modules()
    monkeypatch.setitem(sys.modules, "dash", dash_module)
    _FakeDash.callbacks.clear()
    dash.serve(histogram())
    (_, function), = _FakeDash.callbacks
    redrawn = function("HIST", (-1.0, 0.5))
    assert list(redrawn.layout.xaxis.range) == pytest.approx([-1.0, 0.5])


def test_a_page_over_an_object_with_no_x_range_skips_the_slider(monkeypatch: Any) -> None:
    dash_module, _, _ = _fake_dash_modules()
    monkeypatch.setitem(sys.modules, "dash", dash_module)
    _FakeDash.callbacks.clear()
    empty = Histogram.book("e", (2, 0, 1), (2, 0, 1), (2, 0, 1))
    app = dash.serve(empty)
    graph, box = app.layout.children
    assert graph.figure is not None
    assert "value" in box.kwargs
    (wired, function), = _FakeDash.callbacks
    assert [end[1] for end in wired[1:]] == ["option"]
    assert function("BOX") is not None
