"""The 3-D viewer's widget, driven as a user drives it: its page, its panel, its pictures.

One view is shared by the module - Qt's web engine takes a second to start - and each test
puts its settings back first. What the page shows is asked of the page itself
(``xrd.summary()``); clicks, hovers and keys are sent to it as the browser would send them.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.geom.mesh import Mesh
from xrdroot.gui.browser.qt import application
from xrdroot.gui.glviewer import DEFAULTS, GLView, Piece
from xrdroot.gui.glviewer import view as viewmodule
from xrdroot.gui.glviewer.bridge import page_class, wait_until
from xrdroot.gui.glviewer.panel import clip_of
from xrdroot.gui.window import web_engine

if web_engine() is None:
    pytest.skip("this PySide6 has no web engine", allow_module_level=True)


def _cube(x: float, y: float = 0.0, z: float = 0.0) -> Mesh:
    corners = np.array([[a, b, c] for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)], float)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return Mesh(corners + np.array([x, y, z]), faces)


#: Three cubes: A and C red and opaque, B blue and half see-through, one level deeper.
PIECES = [
    Piece("TOP/A_1", _cube(-5.0), (1.0, 0.0, 0.0), 1.0, 1, {"volume": "A"}),
    Piece("TOP/B_1", _cube(5.0), (0.0, 0.0, 1.0), 0.5, 2, {"volume": "B", "shape": "box"}),
    Piece("TOP/C_1", _cube(0.0, 0.0, 4.0), (1.0, 0.0, 0.0), 1.0, 2, {"volume": "C"}),
]


@pytest.fixture(scope="module")
def shared() -> Iterator[GLView]:
    application()
    made = GLView()
    made.widget.resize(900, 600)
    made.widget.show()
    made.load(PIECES)
    assert made.settle(60)
    yield made
    made.close()


@pytest.fixture
def view(shared: GLView) -> GLView:
    """The shared view put back: its settings, its camera, nothing hidden or picked."""
    shared.rotate(False)
    shared.show_all()
    shared.pick("")
    shared.apply(**json.loads(json.dumps(DEFAULTS)))
    shared.camera(0)
    shared.on_picked.clear()
    shared.on_depth.clear()
    assert shared.settle()
    return shared


def _page(view: GLView, script: str) -> Any:
    return view.evaluate(script)


def _status(view: GLView) -> str:
    return str(_page(view, "document.getElementById('status').textContent"))


def test_the_page_draws_one_mesh_for_each_colour_and_opacity(view: GLView) -> None:
    said = view.summary()
    assert (said["pieces"], said["shown"], said["meshes"], said["lines"]) == (3, 3, 2, 0)
    assert said["triangles"] == 36
    assert view.extent == ([-6.0, -1.0, -1.0], [6.0, 1.0, 5.0])


def test_outlined_pieces_are_filled_and_edged_and_wireframes_only_edged(view: GLView) -> None:
    view.apply(style=1)
    said = view.summary()
    assert (said["style"], said["meshes"], said["lines"]) == (1, 2, 1)
    view.apply(style=2)
    said = view.summary()
    assert (said["meshes"], said["lines"], said["triangles"]) == (0, 2, 0)  # red and blue
    assert view.panel.styles[2].isChecked()


def test_a_piece_picked_by_its_path_is_edged_in_amber_and_named(view: GLView) -> None:
    view.pick("TOP/B_1")
    said = view.summary()
    assert said["picked"] == 1 and said["lines"] == 1
    assert view.panel.picked.text() == "TOP/B_1"
    assert _status(view) == "TOP/B_1  ·  volume B  ·  shape box"
    view.pick("NOT/THERE")
    assert view.summary()["picked"] == -1


def test_a_click_on_the_page_picks_the_piece_under_it_and_tells_python(view: GLView) -> None:
    heard: list[str] = []
    view.on_picked.append(heard.append)
    # the first mesh is A and C - C's points start at 8 - the second is B
    for curve, point in ((0, 9), (1, 0), (0, 2)):
        view.call(f"document.getElementById('plot').emit('plotly_click', "
                  f"{{points: [{{curveNumber: {curve}, pointNumber: {point}}}]}})")
    assert wait_until(lambda: len(heard) == 3)
    assert heard == ["TOP/C_1", "TOP/B_1", "TOP/A_1"]
    assert view.picked == "TOP/A_1"
    view.call("document.getElementById('plot').emit('plotly_click', {points: []})")
    assert wait_until(lambda: len(heard) == 4) and heard[-1] == ""


def test_a_click_on_a_wireframe_picks_nothing(view: GLView) -> None:
    heard: list[str] = []
    view.on_picked.append(heard.append)
    view.apply(style=2)
    view.call("document.getElementById('plot').emit('plotly_click', "
              "{points: [{curveNumber: 0, pointNumber: 0}]})")
    assert wait_until(lambda: bool(heard)) and heard == [""]


def test_hovering_names_the_piece_below_the_picture_and_leaving_names_the_picked_one(
    view: GLView,
) -> None:
    view.call("document.getElementById('plot').emit('plotly_hover', "
              "{points: [{curveNumber: 1, pointNumber: 3}]})")
    assert wait_until(lambda: _status(view).startswith("TOP/B_1"))
    view.call("document.getElementById('plot').emit('plotly_unhover', {})")
    assert wait_until(lambda: _status(view) == "")
    view.pick("TOP/A_1")
    view.call("document.getElementById('plot').emit('plotly_hover', {points: []})")
    view.call("document.getElementById('plot').emit('plotly_unhover', {})")
    assert wait_until(lambda: _status(view) == "TOP/A_1  ·  volume A")


def test_the_picked_piece_can_be_hidden_or_alone_and_everything_shown_again(view: GLView) -> None:
    view.hide_picked()  # nothing picked: nothing hidden
    assert view.summary()["hidden"] == []
    view.isolate_picked()
    assert view.summary()["hidden"] == []
    view.pick("TOP/B_1")
    view.hide_picked()
    assert view.summary()["hidden"] == [1] and view.summary()["shown"] == 2
    view.isolate_picked()
    assert view.summary()["hidden"] == [0, 2]
    view.show_all()
    assert view.summary()["hidden"] == []


def test_a_clip_plane_cuts_away_what_its_normal_points_to(view: GLView) -> None:
    view.apply(clip=clip_of(1, 0.5, view.extent))  # the plane x = 0
    said = view.summary()
    assert said["clip"]["type"] == 1
    assert 12 < said["triangles"] < 36  # A whole, B gone, C halved
    view.apply(clip={"type": 2, "data": [0.0, 0.0, 4.0, 2.5, 2.5, 2.5]})  # a box round C
    assert view.summary()["triangles"] == 24
    view.apply(style=2, clip=clip_of(1, 0.0, view.extent))  # the plane x = -6: A's face left
    assert view.summary()["lines"] == 1  # B and C, wholly cut, are no traces at all
    view.apply(style=0)
    assert view.summary()["meshes"] == 1


def test_pulling_apart_fading_and_a_shallower_depth_change_what_is_drawn(view: GLView) -> None:
    view.apply(explode=0.5, opacity=0.3)
    said = view.summary()
    assert (said["explode"], said["opacity"], said["triangles"]) == (0.5, 0.3, 36)
    # Qt gives a script's array back as nothing: the page is asked for it as JSON
    opacities = json.loads(_page(view, "JSON.stringify(document.getElementById('plot').data"
                                       ".map(t => t.opacity))"))  # fmt: skip
    assert sorted(opacities) == pytest.approx([0.15, 0.3])
    view.apply(depth=1)
    assert view.summary()["shown"] == 1


def test_a_depth_asked_for_is_shown_and_told_to_who_listens(view: GLView) -> None:
    asked: list[int] = []
    view.on_depth.append(asked.append)
    view.panel.depth.setValue(1)
    assert asked == [1] and view.settings["depth"] == 1
    view.panel.show_depth(4)
    assert view.panel.depth.value() == 4 and asked == [1]


def test_guides_draw_axes_on_the_edges_or_through_the_origin_and_a_marker(view: GLView) -> None:
    view.apply(axes=1)
    assert _page(view, "document.getElementById('plot').layout.scene.xaxis.visible") is True
    view.apply(axes=2, reference=[0.0, 0.0, 0.0])
    said = view.summary()
    assert said["lines"] == 4 and said["axes"] == 2  # three axes and the marker
    assert view.panel.axes.currentIndex() == 2 and view.panel.reference.isChecked()


def test_rooted_cameras_look_from_their_side_and_go_back_when_reset(view: GLView) -> None:
    view.camera(3)
    camera = view.summary()["camera"]
    assert camera["projection"]["type"] == "orthographic"
    assert camera["eye"]["z"] == pytest.approx(2.05) and view.panel.cameras.currentIndex() == 3
    view.turn(0.5, 0.2)
    view.dolly(0.5)
    moved = view.summary()["camera"]["eye"]
    assert moved != camera["eye"]
    view.reset_camera()
    assert view.summary()["camera"]["eye"]["z"] == pytest.approx(2.05)


def test_roots_keys_set_the_style_the_colours_and_the_camera(view: GLView) -> None:
    def key(name: str) -> None:
        view.call(f"document.getElementById('plot').dispatchEvent(new KeyboardEvent('keydown', "
                  f"{{key: {json.dumps(name)}}}))")

    key("w")
    assert wait_until(lambda: view.settings["style"] == 2) and view.panel.styles[2].isChecked()
    key("T")
    assert wait_until(lambda: view.settings["style"] == 1)
    key("r")
    assert wait_until(lambda: view.settings["style"] == 0)
    key("e")
    assert wait_until(lambda: view.settings["background"] == "#000000")
    assert view.panel.dark.isChecked()
    key("e")
    assert wait_until(lambda: view.settings["background"] == "#ffffff")
    before = view.summary()["camera"]["eye"]["x"]
    for name in ("+", "j", "-", "k", "-", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "q"):
        key(name)
    assert view.summary()["camera"]["eye"]["x"] != before
    key("Home")
    assert wait_until(lambda: view.summary()["camera"]["eye"]["x"] == pytest.approx(-2.05))


def test_turning_round_starts_and_stops_and_the_panel_says_so(view: GLView) -> None:
    view.rotate(True, 0.05)
    assert view.summary()["rotating"] and view.panel.rotating.isChecked()
    first = view.summary()["camera"]["eye"]
    assert wait_until(lambda: view.summary()["camera"]["eye"] != first, 10)
    view.panel.rotating.setChecked(False)
    assert not view.summary()["rotating"]


def test_the_panel_drives_the_view(
    view: GLView, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    panel = view.panel
    panel.styles[1].setChecked(True)
    panel.cameras.setCurrentIndex(5)
    panel.dark.setChecked(True)
    panel.axes.setCurrentIndex(1)
    panel.reference.setChecked(True)
    panel.clips.setCurrentIndex(3)
    panel.clip_at.setValue(25)
    panel.explode.setValue(40)
    panel.opacity.setValue(60)
    settings = view.settings
    assert (settings["style"], view.camera_type, settings["background"], settings["axes"]) == (
        1, 5, "#000000", 1)
    assert settings["reference"] == [0.0, 0.0, 0.0]
    assert settings["clip"] == clip_of(3, 0.25, view.extent)
    assert (settings["explode"], settings["opacity"]) == (0.4, 0.6)
    panel.reference.setChecked(False)
    panel.dark.setChecked(False)
    assert settings["reference"] is None and settings["foreground"] == "#000000"
    saved = tmp_path / "panel.png"
    monkeypatch.setattr(panel.widgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *_a, **_k: (str(saved), "")))  # fmt: skip
    panel._save()
    assert saved.exists()
    monkeypatch.setattr(panel.widgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *_a, **_k: ("", "")))  # fmt: skip
    panel._save()  # cancelled: nothing saved


def test_the_panels_buttons_hide_isolate_and_show_the_picked_piece(view: GLView) -> None:
    view.pick("TOP/C_1")
    from PySide6.QtWidgets import QPushButton

    buttons = {b.text(): b for b in view.panel.widget.findChildren(QPushButton)}
    buttons["Hide"].click()
    assert view.summary()["hidden"] == [2]
    buttons["Isolate"].click()
    assert view.summary()["hidden"] == [0, 1]
    buttons["Show all"].click()
    buttons["Reset camera"].click()
    assert view.summary()["hidden"] == []


def test_a_scene_loaded_again_keeps_what_was_hidden_and_picked_by_their_paths(
    view: GLView,
) -> None:
    view.pick("TOP/C_1")
    view.hide_picked()
    view.load(list(reversed(PIECES)), reset=False)
    said = view.summary()
    assert said["hidden"] == [0] and said["picked"] == 0  # C is first now
    view.load(PIECES[:2], reset=False)  # C gone: nothing hidden, nothing picked
    assert view.summary()["hidden"] == [] and view.summary()["picked"] == -1
    view.load(PIECES)


def test_a_picture_is_saved_in_each_format_the_page_writes(view: GLView, tmp_path: Path) -> None:
    from PIL import Image

    assert view.picture(tmp_path / "a.png", 320, 200)
    with Image.open(tmp_path / "a.png") as made:
        assert made.size == (320, 200)
    assert view.picture(tmp_path / "a.jpg", 100, 80)
    assert view.picture(tmp_path / "a.svg", 100, 80)
    assert (tmp_path / "a.svg").read_text().lstrip().startswith("<svg")
    with pytest.raises(UnsupportedFeatureError, match=r"not \.bmp"):
        view.picture(tmp_path / "a.bmp")
    with pytest.raises(UnsupportedFeatureError, match="a file without a suffix"):
        view.picture(tmp_path / "plain")


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """A page's waiting made short - a stalled asking, and a ping - but not the drawing of a
    plot made again, which is real work and takes as long as it takes."""
    monkeypatch.setattr(viewmodule, "SNAPSHOT_TIMEOUT", 2.0)
    monkeypatch.setattr(viewmodule, "PING_TIMEOUT", 0.5)


def test_a_picture_the_page_never_makes_is_not_saved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Nothing answers at all, so nothing is waited on and nothing is written - on a view of
    its own, since a page that answers nothing is a page this house makes again."""
    application()
    made = GLView(panel=False)
    assert made.settle(60)
    try:
        monkeypatch.setattr(viewmodule, "wait_until", lambda ready, timeout=30.0: False)
        assert not made.picture(tmp_path / "never.png")
        assert not viewmodule._written_picture(tmp_path / "x.png", "", "png")
        viewmodule._written_picture(tmp_path / "x.svg", "data:image/svg+xml,%3Csvg%3E", "svg")
        assert (tmp_path / "x.svg").read_text() == "<svg>"
    finally:
        made.close()


def test_an_answer_to_an_earlier_snapshot_is_left_alone(view: GLView) -> None:
    """A page can answer a picture asked for before this one: that answer is not this one's."""
    view._picture_ready, view._picture_ticket = False, 7
    view._event({"event": "picture", "ticket": 6, "ok": True})
    assert not view._picture_ready
    view._event({"event": "picture", "ticket": 7, "ok": False, "reason": "gone"})
    assert view._picture_ready and view._picture_reason == "gone"
    view._event({"event": "picture", "ticket": 7, "ok": False})
    assert view._picture_reason == "the page gave no reason"
    view._event({"event": "picture", "ticket": 7})  # a page that says it made one
    assert view._picture_reason == ""


def test_a_snapshot_the_page_cannot_make_fails_at_once_and_says_why(
    view: GLView, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """The page's image is refused: waiting for it must not be waiting out a timeout, and the
    page's own words about it are ROOT's error line, twice asked and twice refused."""
    _page(view, "window.__toImage = Plotly.toImage; "
               "Plotly.toImage = () => Promise.reject(new Error('no WebGL here')); true")
    try:
        started = time.monotonic()
        assert not view.picture(tmp_path / "never.png")
        assert time.monotonic() - started < 10.0  # the page said so; nothing waited on it
        assert not (tmp_path / "never.png").exists()
    finally:
        _page(view, "Plotly.toImage = window.__toImage; true")
    assert capsys.readouterr().err.count(
        "Error in <TGLViewer::SavePicture>: no WebGL here") == 1  # fmt: skip


def test_a_snapshot_that_fails_once_is_taken_again_and_the_picture_saved(
    view: GLView, tmp_path: Path,
) -> None:
    from PIL import Image

    _page(view, "(() => { const real = Plotly.toImage; let refusals = 1;"
               "Plotly.toImage = (...args) => (refusals-- > 0)"
               " ? Promise.reject(new Error('not yet')) : real.apply(Plotly, args);"
               "return true; })()")  # fmt: skip
    assert view.picture(tmp_path / "again.png", 120, 90)
    with Image.open(tmp_path / "again.png") as made:
        assert made.size == (120, 90)


def test_a_snapshot_that_never_settles_gets_a_reloaded_plot_and_the_picture_saved(
    view: GLView, tmp_path: Path, quick: None,
) -> None:
    """The 3-D plot's picture that never settles: the page answers, so its plot - the WebGL
    context that went quiet with it - is made again, and the picture of that is saved."""
    from PIL import Image

    after = view.summary()["camera"]
    _page(view, "window.__toImage = Plotly.toImage; window.__reloads = 0;"
               "window.__reload = xrd.reloadPlot;"
               "xrd.reloadPlot = () => { window.__reloads += 1; return window.__reload(); };"
               "(() => { let stuck = 1; const real = window.__toImage;"
               "Plotly.toImage = (...args) => (stuck-- > 0)"
               " ? new Promise(() => {}) : real.apply(Plotly, args);"
               "return true; })()")  # fmt: skip
    _page(view, "document.getElementById('plot').dataset.stale = 'old'; true")
    try:
        assert view.picture(tmp_path / "reloaded.png", 140, 100)
    finally:
        _page(view, "Plotly.toImage = window.__toImage; true")
    with Image.open(tmp_path / "reloaded.png") as made:
        assert made.size == (140, 100)
    assert _page(view, "window.__reloads") == 1  # the plot made again, and only once
    assert not _page(view, "document.getElementById('plot').dataset.stale")  # a new one
    assert view.summary()["pieces"] == 3  # the same scene in it
    assert view.summary()["camera"]["eye"] == after["eye"]  # and the camera it had


def test_a_page_that_stops_answering_javascript_is_made_again_and_the_picture_saved(
    view: GLView, tmp_path: Path, quick: None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The other half of the macOS failure: a page that answers nothing, not even a ping, is
    a page to throw away - the view and its page made again, its scene loaded back, the
    picture taken of that."""
    from PIL import Image

    held = view.page
    view.load(PIECES)
    view.apply(style=1)
    assert view.settle()
    monkeypatch.setattr(held, "runJavaScript", lambda *args, **kwargs: None)  # fmt: skip
    assert view.picture(tmp_path / "rebuilt.png", 120, 90)
    with Image.open(tmp_path / "rebuilt.png") as made:
        assert made.size == (120, 90)
    assert view.page is not held and view.page.parent() is view.view  # fmt: skip
    assert view.summary()["pieces"] == 3  # the scene was loaded back into it
    assert view.summary()["style"] == 1  # and its settings kept
    assert view.summary()["camera"] is not None  # and a camera to look through


def test_a_page_that_answers_the_ping_and_cannot_reload_its_plot_is_made_again(
    view: GLView, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pinged page whose reload does not draw either: rebuilding is all that is left."""
    made: list[float] = []
    monkeypatch.setattr(view, "_answers", lambda deadline: True)
    monkeypatch.setattr(view, "_reload_plot", lambda deadline: False)
    monkeypatch.setattr(view, "_rebuild", lambda deadline: made.append(deadline) or True)
    assert view._revive(time.monotonic() + 5.0) and len(made) == 1  # fmt: skip


def test_a_page_that_does_not_answer_the_ping_is_made_again_without_a_reload(
    view: GLView, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A page that cannot answer a ping cannot reload a plot, so it is not asked to."""
    monkeypatch.setattr(view, "_answers", lambda deadline: False)
    monkeypatch.setattr(view, "_reload_plot",
                        lambda deadline: pytest.fail("a reload of a dead page"))  # fmt: skip
    monkeypatch.setattr(view, "_rebuild", lambda deadline: True)
    assert view._revive(time.monotonic() + 5.0)


def test_a_page_that_reloads_its_plot_is_not_made_again(
    view: GLView, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A page that answers and redraws is the page that went quiet, mended: not thrown away."""
    monkeypatch.setattr(view, "_answers", lambda deadline: True)
    monkeypatch.setattr(view, "_reload_plot", lambda deadline: True)
    monkeypatch.setattr(view, "_rebuild", lambda deadline: pytest.fail("a rebuilt page"))
    assert view._revive(time.monotonic() + 5.0)


def test_a_stalled_page_cannot_outlast_the_pictures_own_budget(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """The steps share one budget: an asking told to wait 10 s waits only what is left of it.

    On a view of its own, since a page given up on is a page made again."""
    application()
    made = GLView(panel=False)
    assert made.settle(60)
    try:
        monkeypatch.setattr(viewmodule, "PICTURE_TIMEOUT", 0.6)
        monkeypatch.setattr(viewmodule, "SNAPSHOT_TIMEOUT", 10.0)
        monkeypatch.setattr(viewmodule, "PING_TIMEOUT", 0.2)
        made.evaluate("window.__toImage = Plotly.toImage;"
                      "Plotly.toImage = () => new Promise(() => {}); true")
        started = time.monotonic()
        assert not made.picture(tmp_path / "never.png")
        assert time.monotonic() - started < 3.0  # 10 s of asking, were it not clamped
        made.evaluate("Plotly.toImage = window.__toImage; true")
    finally:
        made.close()
    assert "the page did not answer within 10 s" in capsys.readouterr().err


def test_a_picture_waits_no_longer_than_its_own_budget_and_never_for_ever(
    view: GLView, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Every step of a picture is given what is left of one 30 s, not a timeout of its own."""
    assert viewmodule.PICTURE_TIMEOUT <= 30.0
    assert viewmodule._budget(time.monotonic() + 0.5, 10.0) <= 0.5
    assert viewmodule._budget(time.monotonic() - 1.0, 10.0) == 0.0
    assert not view._revive(time.monotonic() - 1.0)  # no time left: none to ask again in
    monkeypatch.setattr(view, "_one_snapshot", lambda *args: (None, False))
    monkeypatch.setattr(view, "_revive", lambda deadline: False)
    started = time.monotonic()
    assert not view.picture(tmp_path / "lost.png")
    assert time.monotonic() - started < 5.0 and not (tmp_path / "lost.png").exists()
    assert "the page did not answer within" in capsys.readouterr().err


def test_a_page_made_again_that_never_draws_is_given_up_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A page made again that is not drawn either is no page to wait on: the picture is lost."""
    application()
    made = GLView(panel=False)
    assert made.settle(60)
    try:
        monkeypatch.setattr(made, "settle", lambda timeout=30.0: False)
        assert not made._rebuild(time.monotonic() + 5.0)
    finally:
        made.close()


def test_a_page_made_again_with_no_scene_loaded_has_only_its_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A view that has drawn no scene has none to load back into the page made again."""
    application()
    made = GLView(panel=False)
    assert made.settle(60)
    try:
        made.apply(style=1)
        assert made._rebuild(time.monotonic() + 20.0)
        said = made.summary()
        assert (said["pieces"], said["style"]) == (0, 1)
    finally:
        made.close()


def test_a_snapshot_asked_before_the_page_has_its_script_says_so_at_once(
    view: GLView, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """A page whose script has not run has no ``xrd`` to ask: said at once, not waited for."""
    _page(view, "window.__xrd_held = window.xrd; delete window.xrd; true")
    try:
        started = time.monotonic()
        assert not view.picture(tmp_path / "early.png")
        assert time.monotonic() - started < 10.0
    finally:
        _page(view, "window.xrd = window.__xrd_held; true")
    assert "Error in <TGLViewer::SavePicture>: the page has no script yet" in (
        capsys.readouterr().err)
    assert view.summary()["pieces"] == 3  # the page is its own again


def test_what_the_page_cannot_answer_is_no_summary(
    view: GLView,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(view, "evaluate", lambda script, timeout=30.0: None)
    assert view.summary() == {}


def test_the_page_tells_only_its_listener_and_only_what_it_says_for_python() -> None:
    application()  # a web page needs Qt's application, whichever test runs first
    heard: list[Any] = []

    class Listener:
        def told(self, event: Any) -> None:
            heard.append(event)

    listener = Listener()
    page = page_class()(listener.told, None)
    page.javaScriptConsoleMessage(0, 'xrd:{"event": "drawn", "count": 1}', 1, "x")
    page.javaScriptConsoleMessage(0, "something else", 1, "x")
    del listener
    page.javaScriptConsoleMessage(0, 'xrd:{"event": "drawn", "count": 2}', 1, "x")
    assert heard == [{"event": "drawn", "count": 1}]
    page.silence()  # a page the viewer has replaced says nothing more to it
    page.javaScriptConsoleMessage(0, 'xrd:{"event": "drawn", "count": 3}', 1, "x")
    assert heard == [{"event": "drawn", "count": 1}]
    page.deleteLater()


def test_a_view_waits_for_its_page_before_running_what_it_is_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    application()
    made = GLView(panel=False)
    made.call("1 + 1")  # before the first drawing: kept until then
    assert made._waiting == ["xrd.ticket(1, () => 1 + 1)"]
    made.call("not_a_name")  # a call that throws still answers its ticket
    assert made.settle(60) and made._waiting == []
    made._event({"event": "picked", "path": "X"})
    assert made.picked == "X"
    made.rotate(True)
    made.close()
    made.close()  # once is enough
    assert made.closed


def test_a_view_left_open_is_closed_when_the_program_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import weakref

    application()
    made = GLView(panel=False)
    # only this view: the module's shared one stays open for the tests after this
    monkeypatch.setattr(viewmodule, "_OPEN", weakref.WeakSet([made]))
    viewmodule._close_all()
    assert made.closed


def test_without_the_web_engine_the_viewer_is_refused_with_what_installs_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import xrdroot.gui.window as window

    monkeypatch.setattr(window, "web_engine", lambda: None)
    with pytest.raises(UnsupportedFeatureError, match="PySide6-Addons"):
        viewmodule._engine()


def test_a_view_without_a_panel_takes_settings_cameras_and_picks(view: GLView) -> None:
    del view
    made = GLView(panel=False)
    assert made.settle(60) and not made.panel_shown()
    made.show_panel(True)  # there is no panel to show
    assert not made.panel_shown()
    made.apply(style=1)
    made.camera(2)
    made.pick("")
    made.rotate(False)
    made.depth_asked(3)
    assert (made.settings["style"], made.camera_type, made.settings["depth"]) == (1, 2, 3)
    made.close()


def test_a_menu_entry_has_its_shortcut_and_a_window_closes_once(view: GLView) -> None:
    import shiboken6
    from PySide6.QtWidgets import QMenu

    from xrdroot.gui.glviewer.window import GLWindow, fill_menu

    menu = QMenu()
    fill_menu(menu, [("&Go", "Ctrl+G", lambda: None), None, ("Sub", [("&In", "", lambda: None)])])
    assert menu.actions()[0].shortcut().toString() == "Ctrl+G"
    made = GLView(panel=False)
    window = GLWindow(made, "t", 200, 100, lambda: [])
    shiboken6.delete(window.window)
    window.close()  # already gone: nothing to close
    made.close()


def test_the_web_engine_is_left_its_own_flags_on_a_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "minimal")
    monkeypatch.delenv("QTWEBENGINE_CHROMIUM_FLAGS", raising=False)
    assert web_engine() is not None
    assert "QTWEBENGINE_CHROMIUM_FLAGS" not in os.environ


def test_waiting_for_what_never_happens_gives_up_at_its_deadline() -> None:
    application()
    assert not wait_until(lambda: False, 0.05)
