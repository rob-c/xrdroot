"""``TGLViewer`` and its windows: ROOT's OpenGL viewer of a pad, as a program and a user use it.

``vol->Draw("ogl")`` gives the pad a ``TGLSAViewer``; ``gPad->GetViewer3D()`` returns it,
and the program sets its style, camera, colours, guides and clip and saves pictures.
In batch nothing opens until a picture is asked for. With a screen - here Qt's
offscreen one - the viewer is a window of ROOT's name and menus, or a browser's tab
that follows the browser's tree.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.browser import qt
from xrdroot.gui.window import web_engine
from xrdroot.pyroot.graphics import glviewer, glwindows
from xrdroot.pyroot.graphics.glviewer import (
    TGLAutoRotator,
    TGLClip,
    TGLRnrCtx,
    TGLUtil,
    TGLViewer,
    TViewer3DPad,
)

if web_engine() is None:
    pytest.skip("this PySide6 has no web engine", allow_module_level=True)

#: The geometry ROOT wrote with every kind of placement.
PLACED = DATA / "geom-placed-6.40.root"


@pytest.fixture(autouse=True)
def tidied() -> Iterator[None]:
    """Each test leaves nothing for the next: no window, browser, canvas or file open, and
    the default canvas name ROOT's again - a browser makes it ``Canvas_1``, as ROOT's does."""
    yield
    for open_window in list(qt.OPEN):
        open_window.CloseWindow()
    for listed in list(ROOT.gROOT.GetListOfBrowsers()):
        ROOT.gROOT.GetListOfBrowsers().Remove(listed)
    for canvas in list(ROOT.gROOT.GetListOfCanvases()):
        canvas.Close()
    for left_open in list(ROOT.gROOT.GetListOfFiles()):
        left_open.Close()
    ROOT.gROOT.SetDefCanvasName()
    ROOT.gROOT.SetBatch(True)
    ROOT.gROOT.cd()


def pump(times: int = 5) -> None:
    for _ in range(times):
        qt.process_events()
        time.sleep(0.01)


@pytest.fixture
def batch() -> Iterator[None]:
    ROOT.gROOT.SetBatch(True)
    yield
    ROOT.gROOT.SetBatch(True)


@pytest.fixture
def drawn(batch: None) -> Iterator[TGLViewer]:
    """The placed geometry drawn with ``"ogl"`` in batch, and the viewer that gave it."""
    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager.Import(str(PLACED))
    ROOT.TCanvas("gl_canvas", "gl", 400, 300)
    geometry.GetTopVolume().Draw("ogl")
    viewer = ROOT.gPad.GetViewer3D()
    yield viewer
    viewer.Close()


def _summary(viewer: TGLViewer) -> dict[str, Any]:
    view = viewer.GetView()
    viewer.RequestDraw()
    return view.summary()


def test_drawing_with_ogl_gives_the_pad_its_viewer_and_in_batch_opens_nothing(
    drawn: TGLViewer,
) -> None:
    assert type(drawn) is glwindows.TGLSAViewer and drawn.ClassName() == "TGLSAViewer"
    assert drawn._view is None and drawn._window is None
    assert ROOT.gPad.GetViewer3D("ogl") is drawn and ROOT.gPad.GetViewer3D("gl") is drawn
    assert not drawn.IsColorSetDark()  # a pad's viewer takes the pad's white
    assert drawn.CurrentCamera().IsPerspective() and drawn.Style() == TGLRnrCtx.kFill


def test_a_pad_without_a_gl_viewer_is_its_own_and_x3d_is_refused(batch: None) -> None:
    pad = ROOT.TCanvas("plain_pad", "plain", 200, 200)
    own = pad.GetViewer3D()
    assert isinstance(own, TViewer3DPad) and pad.GetViewer3D("pad") is own
    assert not own.PreferLocalFrame()
    own.BeginScene()
    own.EndScene()
    own.PadPaint(pad)
    with pytest.raises(UnsupportedFeatureError, match="X3D"):
        pad.GetViewer3D("x3d")


def test_a_picture_shows_what_the_pad_drew_at_the_viewers_size(
    drawn: TGLViewer,
    tmp_path: Path,
) -> None:
    from PIL import Image

    assert drawn.SavePicture(str(tmp_path / "placed.png"))
    with Image.open(tmp_path / "placed.png") as made:
        assert made.size == (574, 643)  # the GL area, a point a pixel off a screen
    # the leaves ROOT paints: four boxes, six slices in phi, four in z - not the hidden box
    assert drawn.GetView().summary()["pieces"] == 14


def test_a_picture_is_saved_at_a_width_a_height_a_scale_or_as_a_gif(
    drawn: TGLViewer,
    tmp_path: Path,
) -> None:
    from PIL import Image

    assert drawn.SavePictureWidth(str(tmp_path / "w.png"), 287)
    assert drawn.SavePictureHeight(str(tmp_path / "h.png"), 100)
    assert drawn.SavePictureScale(str(tmp_path / "s.png"), 0.5)
    with Image.open(tmp_path / "w.png") as wide, Image.open(tmp_path / "s.png") as half:
        assert wide.size == (287, 322) and half.size == (287, 322)
    drawn.SetPictureFileName(str(tmp_path / "named.jpg"))
    assert drawn.GetPictureFileName().endswith("named.jpg") and drawn.SavePicture()


def test_a_picture_is_saved_as_a_gif(
    drawn: TGLViewer,
    tmp_path: Path,
) -> None:
    from PIL import Image

    assert drawn.SavePicture(str(tmp_path / "a.gif"))
    with Image.open(tmp_path / "a.gif") as gif:
        assert gif.format == "GIF"
    assert not list(tmp_path.glob("*.xrdroot-tmp.png"))


def test_a_gif_without_pillow_is_refused_with_what_installs_it(
    drawn: TGLViewer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import builtins

    real = builtins.__import__

    def without_pillow(name: str, *args: Any, **named: Any) -> Any:
        if name == "PIL":
            raise ImportError(name)
        return real(name, *args, **named)

    monkeypatch.setattr(builtins, "__import__", without_pillow)
    with pytest.raises(UnsupportedFeatureError, match="pip install pillow"):
        drawn.SavePicture(str(tmp_path / "a.gif"))


def test_a_gif_whose_picture_fails_is_not_saved(
    drawn: TGLViewer, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = drawn.GetView()
    monkeypatch.setattr(view, "picture", lambda *_a: False)
    assert not drawn.SavePicture(str(tmp_path / "b.gif"))


def test_the_style_camera_colours_and_guides_reach_the_page(drawn: TGLViewer) -> None:
    drawn.SetStyle(TGLRnrCtx.kWireFrame)
    drawn.SetCurrentCamera(TGLViewer.kCameraOrthoXOY)
    drawn.SetClearColor(ROOT.kRed)
    drawn.SetGuideState(TGLUtil.kAxesOrigin, False, True, [1.0, 2.0, 3.0])
    said = _summary(drawn)
    assert (said["style"], said["background"], said["axes"]) == (2, "#ff0000", 2)
    assert said["camera"]["projection"]["type"] == "orthographic"
    assert drawn.CurrentCamera().IsOrthographic()
    assert drawn.GetView().settings["reference"] == [1.0, 2.0, 3.0]
    drawn.SetGuideState(TGLUtil.kAxesNone, False, False)
    drawn.SetDrawCameraCenter(True)  # the middle of what is shown, where the camera looks
    assert drawn.GetView().settings["reference"] == list(glviewer._centre(drawn._extent))
    drawn.SetDrawCameraCenter(False)
    assert drawn.GetView().settings["reference"] is None
    drawn.UseDarkColorSet()
    assert drawn.IsColorSetDark()
    drawn.SwitchColorSet()
    assert not drawn.IsColorSetDark()
    drawn.SwitchColorSet()
    assert _summary(drawn)["background"] == "#000000"


def test_an_unknown_camera_is_an_error_and_the_camera_is_kept(
    drawn: TGLViewer,
    capsys: pytest.CaptureFixture[str],
) -> None:
    drawn.SetCurrentCamera(42)
    assert "Error in <TGLViewer::SetCurrentCamera>: invalid camera type" in capsys.readouterr().err
    assert drawn.CurrentCamera().IsPerspective()


def test_the_camera_is_turned_moved_and_put_back(drawn: TGLViewer) -> None:
    start = _summary(drawn)["camera"]["eye"]
    camera = drawn.CurrentCamera()
    assert camera.RotateRad(0.4, 0.1) and camera.Dolly(5) and camera.Zoom(-2, True, False)
    assert camera.Dolly(1, False, True)
    assert _summary(drawn)["camera"]["eye"] != start
    camera.Reset()
    assert _summary(drawn)["camera"]["eye"]["x"] == pytest.approx(start["x"])
    other = drawn.RefCamera(TGLViewer.kCameraOrthoZOY)
    other.RotateRad(1.0, 0.0)  # not the camera in use: nothing moves
    other.Reset()
    other.Dolly(3)
    assert _summary(drawn)["camera"]["eye"]["x"] == pytest.approx(start["x"])
    camera.SetExternalCenter(True)
    camera.SetCenterVec(1, 2, 3)
    assert camera.GetExternalCenter()
    camera.Configure(30.0, 0.0, [0, 0, 0], 0.3, 0.0)
    drawn.ResetCurrentCamera()
    drawn.ResetCameras()


def test_the_clip_set_keeps_a_plane_and_a_box_and_clips_with_the_one_chosen(
    drawn: TGLViewer,
) -> None:
    clips = drawn.GetClipSet()
    assert clips.GetClipType() == TGLClip.kClipNone
    clips.SetClipState(TGLClip.kClipPlane, [0.0, 0.0, 1.0, 0.0])  # cuts away z > 0
    clips.SetClipType(TGLClip.kClipPlane)
    said = _summary(drawn)
    assert said["clip"] == {"type": 1, "data": [0.0, 0.0, 1.0, 0.0, 0.0, 0.0]}
    got = [9.0] * 6
    clips.GetClipState(TGLClip.kClipBox, got)
    assert got == [0.0, 0.0, 0.0, 1.0, 1.0, 1.0]
    clips.GetClipState(7, got)  # no such clip: nothing
    assert got == [0.0] * 6
    clips.SetClipState(7, [1.0] * 6)
    clips.SetAutoUpdate(False)
    clips.SetShowManip(False)
    clips.SetShowClip(True)
    assert not clips.GetAutoUpdate() and not clips.GetShowManip() and clips.GetShowClip()
    clips.SetClipType(TGLClip.kClipNone)
    assert _summary(drawn)["clip"]["type"] == 0


def test_an_orthographic_camera_is_one_and_says_whether_it_may_turn(drawn: TGLViewer) -> None:
    assert type(drawn.CurrentCamera()) is ROOT.TGLPerspectiveCamera
    drawn.SetCurrentCamera(TGLViewer.kCameraOrthoXOY)
    camera = drawn.CurrentCamera()
    assert type(camera) is ROOT.TGLOrthoCamera and camera.IsOrthographic()
    assert (camera.GetEnableRotate(), camera.GetDollyToZoom()) == (False, True)
    camera.SetEnableRotate(True)
    camera.SetDollyToZoom(False)
    assert (camera.GetEnableRotate(), camera.GetDollyToZoom()) == (True, False)


def test_the_lamps_are_put_out_one_at_a_time_as_roots_are(
    drawn: TGLViewer, capfd: pytest.CaptureFixture[str]
) -> None:
    """What ROOT 6.40.04's ``TGLLightSet`` answers to the same calls."""
    lights = drawn.GetLightSet()
    assert lights is drawn.GetLightSet() and lights.GetLightState() == 31
    lights.SetLight(ROOT.TGLLightSet.kLightLeft, False)
    lights.ToggleLight(ROOT.TGLLightSet.kLightTop)
    assert lights.GetLightState() == 21
    lights.ToggleLight(ROOT.TGLLightSet.kLightSpecular)
    assert not lights.GetUseSpecular()
    lights.SetLight(ROOT.TGLLightSet.kLightSpecular, True)
    assert lights.GetUseSpecular() and lights.GetLightState() == 277
    lights.SetLight(31, True)
    lights.ToggleLight(31)
    assert capfd.readouterr().err == (
        "Error in <TGLLightSet::TGLViewer::ToggleLight>: invalid light type\n"
        "Error in <TGLLightSet::TGLLightSet::ToggleLight>: invalid light type\n"
    )
    lights.SetUseSpecular(False)
    powers = lights.GetFrontPower(), lights.GetSidePower(), lights.GetSpecularPower()
    assert powers == (0.4, 0.7, 0.8)
    for number, name in enumerate(("Front", "Side", "Specular")):
        getattr(lights, f"Set{name}Power")(number)
        assert getattr(lights, f"Get{name}Power")() == number
    assert not lights.GetUseSpecular()


def test_the_auto_rotator_turns_the_camera_until_stopped(drawn: TGLViewer) -> None:
    rotator = drawn.GetAutoRotator()
    assert rotator is drawn.GetAutoRotator()
    drawn.GetView()
    rotator.Start()
    assert rotator.IsRunning() and _summary(drawn)["rotating"]
    rotator.SetWPhi(1.0)
    rotator.SetDt(0.02)
    rotator.SetWTheta(0.2)
    rotator.SetATheta(0.3)
    rotator.SetWDolly(0.4)
    rotator.SetADolly(0.5)
    asked = (rotator.GetWPhi(), rotator.GetDt(), rotator.GetWTheta(), rotator.GetATheta(),
             rotator.GetWDolly(), rotator.GetADolly())  # fmt: skip
    assert asked == (1.0, 0.02, 0.2, 0.3, 0.4, 0.5)
    rotator.Stop()
    rotator.SetWPhi(0.4)  # stopped: not started again
    assert not rotator.IsRunning() and not _summary(drawn)["rotating"]
    other = TGLAutoRotator(drawn)
    drawn.SetAutoRotator(other)
    assert drawn.GetAutoRotator() is other


def test_rooted_enumerations_are_rooted_numbers() -> None:
    assert (TGLRnrCtx.kFill, TGLRnrCtx.kOutline, TGLRnrCtx.kWireFrame) == (0, 1, 2)
    assert TGLRnrCtx.StyleName(2) == "WireFrame" and TGLRnrCtx.StyleName(9) == "Oogaa-Booga"
    assert (TGLViewer.kCameraPerspXOZ, TGLViewer.kCameraOrthoZnOX) == (0, 10)
    assert (TGLClip.kClipPlane, TGLClip.kClipBox, TGLUtil.kAxesEdge) == (1, 2, 1)
    assert ROOT.TGLSAViewer is glwindows.TGLSAViewer and ROOT.TGLViewer is TGLViewer


def test_a_piece_picked_is_the_node_a_program_is_told_of(drawn: TGLViewer) -> None:
    heard: list[Any] = []
    drawn.Connect("Clicked(TObject*)", heard.append)
    drawn.GetView()
    drawn.RequestDraw()
    drawn.Pick("TOP/BOX_3")
    drawn.RequestDraw()
    picked = drawn.GetSelected()
    assert picked.GetName() == "BOX_3" and picked.GetNumber() == 3
    drawn._picked("TOP/BOX_3")
    assert heard == [picked]
    slices = ROOT.gGeoManager.GetVolume("PHIS")
    assert drawn.path_of(slices) == "TOP/TUBE_1/PHIS_1"  # the first piece placing it
    tube = ROOT.gGeoManager.GetVolume("TUBE")  # divided, so not painted: its first slice
    assert drawn.path_of(tube) == "TOP/TUBE_1/PHIS_1"
    assert drawn.path_of(ROOT.TNamed("x", "")) == ""


def test_a_viewer_with_no_view_has_nothing_selected() -> None:
    assert TGLViewer().GetSelected() is None


def test_hiding_isolating_and_the_looks_beyond_roots_reach_the_page(drawn: TGLViewer) -> None:
    drawn.GetView()
    drawn.RequestDraw()
    drawn.Pick("TOP/BOX_1")
    drawn.HidePicked()
    assert _summary(drawn)["hidden"] == [0]  # the first piece: the top is not painted
    drawn.IsolatePicked()
    drawn.ShowAll()
    drawn.SetExplode(0.3)
    drawn.SetOpacity(0.5)
    said = _summary(drawn)
    assert (said["hidden"], said["explode"], said["opacity"]) == ([], 0.3, 0.5)
    panel = drawn.GetView().panel  # the panel's sliders say what the program set
    assert (panel.explode.value(), panel.opacity.value()) == (30, 50)
    drawn.SetVisLevel(1)
    assert _summary(drawn)["pieces"] == 6  # the daughters but the hidden one
    assert drawn.GetView().panel.depth.value() == 1


def test_a_volume_hidden_by_the_browsers_checkbox_leaves_the_viewer(drawn: TGLViewer) -> None:
    drawn.GetView()
    before = _summary(drawn)["pieces"]
    geometry = ROOT.gGeoManager
    geometry.SetVisibility(geometry.GetVolume("BOX"), False)
    pump()
    assert _summary(drawn)["pieces"] == before - 4
    geometry.SetVisibility(geometry.GetVolume("BOX"), True)
    ROOT.gPad.Update()  # the pad's update paints the viewer too
    pump()
    assert _summary(drawn)["pieces"] == before


def test_the_camera_goes_back_only_when_the_scene_changes_size(drawn: TGLViewer) -> None:
    drawn.GetView()
    drawn.RequestDraw()
    drawn.CurrentCamera().RotateRad(0.5, 0.0)
    turned = _summary(drawn)["camera"]["eye"]
    drawn.UpdateScene()
    assert _summary(drawn)["camera"]["eye"] == turned  # the same scene: the camera stays
    drawn.SetResetCamerasOnUpdate(False)
    assert not drawn.GetResetCamerasOnUpdate()
    drawn.ResetCamerasAfterNextUpdate()
    drawn.UpdateScene(False)
    drawn.DoDraw()
    assert _summary(drawn)["camera"]["eye"] != turned


def test_an_old_geometry_and_a_histogram_on_the_same_pad_show_only_the_geometry(
    batch: None,
) -> None:
    ROOT.TGeometry("old", "an old geometry")
    ROOT.TBRIK("BRIK", "BRIK", "void", 10, 10, 10)
    pad = ROOT.TCanvas("old_pad", "old", 300, 300)
    ROOT.TNode("TOP", "TOP", "BRIK").Draw()
    ROOT.TH1F("old_h", "", 4, 0, 4).Draw("same")
    viewer = pad.GetViewer3D("ogl")
    assert _summary(viewer)["pieces"] == 1
    assert viewer.path_of(pad.GetListOfPrimitives().At(0)).startswith("TOP/")
    viewer.Close()


def test_a_viewer_shown_an_object_shows_it_whatever_the_pad(batch: None) -> None:
    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager.Import(str(PLACED))
    viewer = TGLViewer()
    assert viewer.IsColorSetDark()  # a viewer of no pad is dark
    viewer.GetView()
    viewer.show_object(geometry)
    assert _summary(viewer)["pieces"] == 14
    viewer.show_object(geometry.GetTopVolume().GetNode(4))  # the tube's node: its slices
    assert _summary(viewer)["pieces"] == 6
    viewer.show_object(ROOT.TNamed("not", "3-D"))
    assert _summary(viewer)["pieces"] == 0
    viewer.Close()
    viewer.Close()


def test_a_viewer_made_with_its_place_and_size_saves_pictures_that_size(
    batch: None,
    tmp_path: Path,
) -> None:
    from PIL import Image

    viewer = TGLViewer(None, 0, 0, 200, 100)
    viewer.UpdateScene()
    assert viewer.SavePicture(str(tmp_path / "small.png"))
    with Image.open(tmp_path / "small.png") as made:
        assert made.size == (200, 100)
    viewer.Close()


def test_without_a_screen_the_viewer_draws_off_one(monkeypatch: pytest.MonkeyPatch) -> None:
    import xrdroot.gui.browser.qt as qtmodule

    monkeypatch.setattr(qtmodule, "has_display", lambda: False)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    glviewer._application()
    assert os.environ["QT_QPA_PLATFORM"] == "offscreen"


# -- the window -------------------------------------------------------------------------------


@pytest.fixture
def window(monkeypatch: pytest.MonkeyPatch) -> Iterator[glwindows.TGLSAViewer]:
    """The placed geometry drawn with ``"ogl"`` with a screen: ROOT's GL viewer's window."""
    ROOT.gROOT.SetBatch(False)
    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager.Import(str(PLACED))
    ROOT.TCanvas("window_canvas", "gl", 400, 300)
    geometry.GetTopVolume().Draw("ogl")
    viewer = ROOT.gPad.GetViewer3D()
    monkeypatch.setattr(glwindows, "_told", lambda title, text: told.append((title, text)))
    told.clear()
    yield viewer
    viewer.CloseWindow()
    ROOT.gROOT.SetBatch(True)


#: What the viewer's help and about boxes said.
told: list[tuple[str, str]] = []


def _menu(viewer: glwindows.TGLSAViewer, title: str) -> dict[str, Any]:
    bar = viewer.GetFrame().window.menuBar()
    menu = next(action.menu() for action in bar.actions() if action.text() == title)
    return {action.text(): action for action in menu.actions() if action.text()}


def test_the_window_is_roots_gl_viewer_with_its_menus(window: glwindows.TGLSAViewer) -> None:
    frame = window.GetFrame()
    assert frame.window.windowTitle() == "ROOT's GL viewer"
    assert (frame.window.width(), frame.window.height()) == (780, 670)
    assert list(_menu(window, "&File")) == ["&Hide Menus", "&Edit Object", "&Close Viewer",
                                            "&Save", "Save &As...", "&Quit ROOT"]  # fmt: skip
    cameras = _menu(window, "&Camera")
    assert next(iter(cameras)) == "Perspective (Floor XOZ)"
    assert cameras["Perspective (Floor XOZ)"].isChecked()
    assert "Ortho allow dolly" in cameras
    assert list(_menu(window, "&Help")) == ["Help on GL Viewer...", "&About ROOT..."]


def test_a_program_is_told_when_the_window_is_closed(window: glwindows.TGLSAViewer) -> None:
    """``sav->GetFrame()->Connect("CloseWindow()", "TTimer", &timer, "TurnOff()")``."""
    timer = ROOT.TTimer(25)
    timer.TurnOn()
    assert window.GetFrame().Connect("CloseWindow()", "TTimer", timer, "TurnOff()")
    window.CloseWindow()
    assert not timer.IsRunning()


def test_the_menus_change_the_camera_and_say_which_is_in_use(
    window: glwindows.TGLSAViewer,
) -> None:
    _menu(window, "&Camera")["Orthographic (ZOX)"].trigger()
    assert window.CurrentCamera().IsOrthographic()
    assert _menu(window, "&Camera")["Orthographic (ZOX)"].isChecked()
    _menu(window, "&Camera")["Ortho allow rotate"].trigger()
    _menu(window, "&Camera")["Ortho allow dolly"].trigger()
    assert _menu(window, "&Camera")["Ortho allow rotate"].isChecked()


def test_the_file_menu_hides_the_menus_and_the_editor_and_saves(
    window: glwindows.TGLSAViewer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _menu(window, "&File")["&Edit Object"].trigger()
    assert not window.GetView().panel_shown()
    window.ToggleEditObject()
    assert window.GetView().panel_shown()
    window.EnableMenuBarHiding()
    assert not window.GetFrame().window.menuBar().isVisible()
    window.EnableMenuBarHiding()  # already hidden
    window.DisableMenuBarHiding()
    window.DisableMenuBarHiding()  # already shown
    assert not window._menus_hidden
    saves = _menu(window, "&File")["&Save"].menu().actions()
    assert [action.text() for action in saves] == list(glwindows.SAVES)
    saves[0].trigger()
    assert (tmp_path / "viewer.png").exists()
    from PySide6 import QtWidgets

    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *_a, **_k: (str(tmp_path / "as.png"), "")))  # fmt: skip
    window.save_as()
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *_a, **_k: ("", "")))  # fmt: skip
    window.save_as()
    assert (tmp_path / "as.png").exists()
    window.DisableCloseMenuEntries()


def test_help_and_about_say_how_the_viewer_is_used(window: glwindows.TGLSAViewer) -> None:
    _menu(window, "&Help")["Help on GL Viewer..."].trigger()
    _menu(window, "&Help")["&About ROOT..."].trigger()
    assert [title for title, _text in told] == ["Help on GL Viewer", "About ROOT"]
    assert "R filled, T outlined, W wireframe" in told[0][1]


def test_closing_the_window_lets_the_pad_have_a_new_viewer(window: glwindows.TGLSAViewer) -> None:
    pad = window.fPad
    _menu(window, "&File")["&Close Viewer"].trigger()
    assert window._window is None and pad._viewer3d is None
    again = pad.GetViewer3D("ogl")
    assert again is not window
    again.CloseWindow()


def test_quitting_from_the_viewer_ends_the_program(
    window: glwindows.TGLSAViewer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.pyroot.graphics import rootbrowser

    ended: list[int] = []
    monkeypatch.setattr(rootbrowser, "_terminate", ended.append)
    window.quit_root()
    assert ended == [0]


def test_the_embedded_viewer_made_with_no_browser_opens_as_a_window() -> None:
    ROOT.gROOT.SetBatch(False)
    try:
        viewer = ROOT.TGLEmbeddedViewer()
        assert viewer.GetFrame().window.isVisible()
        viewer.CloseWindow()
    finally:
        ROOT.gROOT.SetBatch(True)


# -- in the browser ---------------------------------------------------------------------------


@pytest.fixture
def browsed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Any]:
    """A browser window with the placed geometry's file open, and an OpenGL tab."""
    monkeypatch.chdir(tmp_path)
    ROOT.gEnv.SetValue("Browser.ExpandDirectories", "no")
    ROOT.gROOT.SetBatch(False)
    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager.Import(str(PLACED))
    browser = ROOT.TBrowser("gl_browser", "ROOT Object Browser")
    window = browser.GetBrowserImp()
    window.ExecPlugin("OpenGL", "", "new TGLSAViewer(gClient->GetRoot(), 0);",
                      glwindows_right())  # fmt: skip
    pump()
    yield window, geometry
    for open_window in list(qt.OPEN):
        open_window.CloseWindow()
    for listed in list(ROOT.gROOT.GetListOfBrowsers()):
        ROOT.gROOT.GetListOfBrowsers().Remove(listed)
    ROOT.gROOT.SetBatch(True)
    ROOT.gEnv.SetValue("Browser.ExpandDirectories", "yes")


def glwindows_right() -> int:
    from xrdroot.pyroot.graphics.rootbrowser import kRight

    return kRight


def _gl_frame(window: Any) -> Any:
    return next(frame for row in window._frames for frame in row
                if frame is not None and frame.kind == "opengl")  # fmt: skip


def test_the_browsers_opengl_plugin_is_a_tab_with_the_viewers_menus(browsed: Any) -> None:
    window, _geometry = browsed
    frame = _gl_frame(window)
    position, index = frame.place()
    assert window.frame.tabs[position].tabText(index) == "OpenGL"
    assert [title for title, _entries in frame.menus()] == ["&File", "&Camera"]
    window.SwitchMenus()
    frame.viewer.SetCurrentCamera(TGLViewer.kCameraOrthoXOY)  # the tab's menus follow
    frame.refresh()


def test_a_geometry_double_clicked_in_the_tree_is_shown_and_one_clicked_is_picked(
    browsed: Any,
) -> None:
    window, geometry = browsed
    frame = _gl_frame(window)
    tree = frame._tree
    entry = tree.AddItem(None, "TUBE", geometry.GetVolume("TUBE"))
    other = tree.AddItem(None, "plain", ROOT.TNamed("plain", ""))
    empty = tree.AddItem(None, "empty")
    for item in (other, empty):
        frame._double_clicked(item)
    assert frame.viewer._shown == []
    tree.on_double_clicked[-1](entry, 1)
    assert _summary(frame.viewer)["pieces"] == 6
    top = tree.AddItem(None, "TOP", geometry.GetTopVolume())
    frame._double_clicked(top)
    tree.on_clicked[-1](entry, 1, 0, 0)  # a divided volume: the first slice beneath it
    assert _summary(frame.viewer)["picked"] >= 0
    frame._clicked(other)  # nothing shown is it: nothing picked
    assert frame.viewer.GetView().picked == "TOP/TUBE_1/PHIS_1"


def test_a_piece_picked_in_the_viewer_is_highlighted_in_the_tree(browsed: Any) -> None:
    window, geometry = browsed
    frame = _gl_frame(window)
    tree = frame._tree
    entry = tree.AddItem(None, "BOX", geometry.GetVolume("BOX"))
    frame.viewer.show_object(geometry)
    frame.viewer.RequestDraw()
    frame.viewer._picked("TOP/BOX_2")  # a node: found by its volume
    assert tree.GetSelected() is entry
    frame._picked(None)
    frame._picked(ROOT.TNamed("nowhere", ""))
    assert tree.GetSelected() is entry


def test_closing_the_opengl_tab_closes_its_viewer(browsed: Any) -> None:
    window, _geometry = browsed
    frame = _gl_frame(window)
    frame.viewer.CloseWindow()
    assert frame.viewer._view is None
    frame.close()


def test_a_tab_follows_no_tree_when_the_browser_has_no_files_tab(browsed: Any) -> None:
    window, _geometry = browsed
    frame = _gl_frame(window)
    bare = glwindows._GLFrame.__new__(glwindows._GLFrame)
    bare._tree = None

    class NoFiles:
        def file_browser(self) -> None:
            return None

    bare._follow(NoFiles())
    bare._picked(frame.viewer)
    assert bare._tree is None


def test_a_files_geometry_key_double_clicked_shows_the_geometry_reading_it_made(
    browsed: Any,
) -> None:
    window, geometry = browsed

    class Key:
        """A file's key, as the tree holds one: its name and its object's class."""

        def __init__(self, name: str, kind: str) -> None:
            self.name, self.kind = name, kind

        def GetName(self) -> str:
            return self.name

        def GetClassName(self) -> str:
            return self.kind

    assert glwindows._geometry_of(Key("placed", "TGeoManager")) is geometry
    assert glwindows._geometry_of(Key("elsewhere", "TGeoManager")) is None
    assert glwindows._geometry_of(Key("placed", "TH1F")) is None
    assert glwindows._geometry_of(None) is None
    frame = _gl_frame(window)
    frame._double_clicked(frame._tree.AddItem(None, "placed;1", Key("placed", "TGeoManager")))
    assert _summary(frame.viewer)["pieces"] == 14
    assert frame.viewer.GetView().panel.depth.value() == 2  # the depth drawn: ROOT's automatic


def test_a_geometry_key_with_no_geometry_read_shows_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.pyroot.geom import manager

    monkeypatch.setattr(manager, "_CURRENT", [])

    class Key:
        def GetName(self) -> str:
            return "x"

        def GetClassName(self) -> str:
            return "TGeoManager"

    assert glwindows._geometry_of(Key()) is None


# -- the corners ------------------------------------------------------------------------------


def test_a_colour_the_table_has_not_is_found_by_its_index_alone() -> None:
    from xrdroot.colors import rgb

    assert glviewer._colour(424242) == rgb(424242)
    assert glviewer._centre(None) == (0.0, 0.0, 0.0)


def test_a_viewer_with_no_view_yet_takes_what_it_is_told_and_draws_it_later(
    batch: None,
) -> None:
    viewer = TGLViewer()
    viewer._geometry_changed(None)  # nothing to draw into yet
    viewer.SetVisLevel(2)
    viewer.SetDrawCameraCenter(True)  # nothing shown: the origin
    assert viewer._reference == [0.0, 0.0, 0.0] and viewer._depth == 2
    viewer.Close()


def test_the_top_volume_painted_itself_is_a_piece_with_no_copy_number(batch: None) -> None:
    from xrdroot.pyroot.graphics.glpieces import pieces_of

    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager.Import(str(PLACED))
    geometry.SetTopVisible(True)
    named: dict[str, Any] = {}
    made = pieces_of(geometry, None, named)
    assert made[0].path == "TOP" and "copy" not in made[0].details
    assert named["TOP"] is geometry.GetTopVolume()


def test_the_help_box_is_qts_message_box(monkeypatch: pytest.MonkeyPatch) -> None:
    from xrdroot.gui.window import qt_modules

    shown: list[tuple[str, str]] = []
    boxes = qt_modules()[2].QMessageBox
    monkeypatch.setattr(boxes, "information", staticmethod(lambda _p, t, x: shown.append((t, x))))
    glwindows._told("Title", "Text")
    assert shown == [("Title", "Text")]


def test_a_geometry_key_clicked_once_is_not_read(browsed: Any) -> None:
    window, _geometry = browsed
    files = window.file_browser()
    opened = ROOT.TFile.Open(str(PLACED))
    key = next(k for k in opened.GetListOfKeys() if k.GetClassName() == "TGeoManager")
    item = files.fListTree.AddItem(None, "placed;1", key)
    files.Clicked(item, 1, 0, 0)
    assert item.GetUserData() is key and ROOT.gGeoManager.GetName() == "placed"
    opened.Close()


def test_a_class_listener_let_go_is_not_called() -> None:
    from xrdroot.pyroot.graphics import rootbrowser

    heard: list[Any] = []

    class Listener:
        def told(self, obj: Any, on: bool) -> None:
            heard.append((obj, on))

    listener = Listener()
    rootbrowser.connect_class("Gone(TObject*,Bool_t)", listener.told)
    held = rootbrowser.CLASS_SIGNALS["Gone"]
    browser = rootbrowser.TRootBrowser.__new__(rootbrowser.TRootBrowser)
    browser.signals = {"Gone": []}
    browser._emit("Gone", 1, True)
    del listener
    browser._emit("Gone", 2, True)
    assert heard == [(1, True)]
    held.clear()


def test_the_html_browser_plugin_is_refused_as_root_refuses_it(
    browsed: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    window, _geometry = browsed
    assert window.ExecPlugin("HTML", "", "new TGHtmlBrowser(\"x\");", glwindows_right()) == 0
    assert "there is no HTML browser to embed here" in capsys.readouterr().err


def test_a_viewer_let_go_is_not_told_the_geometry_changed(batch: None) -> None:
    from xrdroot.pyroot.geom.manager import on_modified

    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager.Import(str(PLACED))
    heard: list[Any] = []

    class Listener:
        def changed(self, changed: Any) -> None:
            heard.append(changed)

    listener = Listener()
    on_modified(listener.changed)
    del listener
    geometry.ModifiedPad()
    assert heard == []
    TGLViewer().RequestDraw()  # no view yet: nothing to draw


def test_the_tabs_menus_hide_with_no_window_to_hide_them_in(browsed: Any) -> None:
    window, _geometry = browsed
    viewer = _gl_frame(window).viewer
    viewer.ToggleMenuBarHiding()
    assert viewer._menus_hidden and viewer._window is None
    viewer.ToggleMenuBarHiding()
