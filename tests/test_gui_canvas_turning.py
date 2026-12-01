"""A pad's 3-D view turned by dragging it, as ``TView3D::ExecuteRotateView`` turns ROOT's.

The browser's canvas tab reports a left-button drag - where it started, each move, where
it ended - and the canvas frame turns the pad's view by ROOT's rule: 180 degrees of
longitude across the pad's width, 90 of latitude up its height, the pad drawn again as
the mouse moves.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from xrdroot.gui.browser import qt
from xrdroot.gui.browser.canvastab import CanvasTab
from xrdroot.gui.browser.qt import application
from xrdroot.pyroot.graphics.browserframes import CanvasFrame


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


def _mouse(widget: Any, kind: Any, x: int, y: int, button: Any, held: Any) -> None:
    at = QPointF(x, y)
    QApplication.sendEvent(widget, QMouseEvent(kind, at, widget.mapToGlobal(at), button, held,
                                               Qt.KeyboardModifier.NoModifier))  # fmt: skip


def _drag(widget: Any, start: tuple[int, int], end: tuple[int, int]) -> None:
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    _mouse(widget, QEvent.Type.MouseButtonPress, *start, left, left)
    _mouse(widget, QEvent.Type.MouseMove, *end, none, left)
    _mouse(widget, QEvent.Type.MouseButtonRelease, *end, left, none)


def test_a_left_drag_is_reported_from_where_it_started_to_where_it_ended() -> None:
    application()
    tab = CanvasTab(lambda width, height: b"")
    tab.widget.resize(200, 100)
    heard: list[tuple[str, int, int]] = []
    tab.on_drag.append(lambda phase, px, py: heard.append((phase, px, py)))
    _drag(tab.widget, (10, 20), (60, 40))
    none = Qt.MouseButton.NoButton
    _mouse(tab.widget, QEvent.Type.MouseMove, 70, 50, none, none)  # no button held: no drag
    middle = Qt.MouseButton.MiddleButton
    _mouse(tab.widget, QEvent.Type.MouseButtonPress, 5, 5, middle, middle)
    _mouse(tab.widget, QEvent.Type.MouseButtonRelease, 5, 5, middle, none)
    assert heard == [("start", 10, 20), ("move", 60, 40), ("end", 60, 40)]
    QApplication.sendEvent(tab.widget, QEvent(QEvent.Type.Enter))  # nothing listens for it


class Browser:
    """Enough of a browser for a canvas frame: a status bar and a context menu."""

    def SetStatusText(self, text: str, column: int) -> None:
        del text, column

    def ContextMenu(self, x: int, y: int, obj: Any) -> None:
        del x, y, obj


def test_dragging_a_geometrys_pad_turns_its_view_as_root_does() -> None:
    application()
    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager.Import(str(DATA / "geom-placed-6.40.root"))
    canvas = ROOT.TCanvas("turned", "turned", 300, 200)
    geometry.GetTopVolume().Draw()
    frame = CanvasFrame(canvas, Browser())
    frame.widget.resize(300, 200)
    view = canvas.GetView()
    longitude, latitude = view.GetLongitude(), view.GetLatitude()
    frame.turn("move", 10, 10)  # no drag started: nothing turns
    assert view.GetLongitude() == longitude
    _drag(frame.widget, (100, 150), (175, 100))  # a quarter across, a quarter up
    assert view.GetLongitude() == pytest.approx(longitude - 45.0)
    assert view.GetLatitude() == pytest.approx(latitude + 22.5)
    assert canvas.members["fPhi"] == pytest.approx(-90 - view.GetLongitude())
    assert canvas.members["fTheta"] == pytest.approx(90 - view.GetLatitude())
    assert frame._turning is None


def test_dragging_a_pad_with_no_3d_view_moves_nothing() -> None:
    application()
    canvas = ROOT.TCanvas("flat", "flat", 300, 200)
    ROOT.TH1F("flat_h", "", 4, 0, 4).Draw()
    frame = CanvasFrame(canvas, Browser())
    frame.turn("start", 1, 1)
    assert frame._turning is None and canvas.GetView() is None
