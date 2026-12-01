"""What a ``TRootBrowser`` tab holds: a canvas, an editor or a prompt, with its own menus.

ROOT embeds a whole main frame in each tab - a ``TRootCanvas``, a
``TGTextEditor``, a ``TGCommandPlugin`` - and the browser borrows the embedded
frame's menu bar when its tab is in front. Each frame here is the Qt tab of
:mod:`xrdroot.gui.browser` joined to the ROOT object behind it, and answers
for its menus in the browser's menu bar: a canvas's *File Edit View Options
Tools*, an editor's *File Edit Search Tools*.
"""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
from collections.abc import Callable
from typing import Any

from ...gui.browser.canvastab import CanvasTab
from ...gui.browser.command import CommandTab
from ...gui.browser.editor import EditorTab
from ..core.messages import Error
from ..core.troot import gROOT

__all__ = ["CanvasFrame", "CommandFrame", "EditorFrame", "object_at", "object_info", "run_line"]

#: The formats a canvas's *File > Save* menu offers, as ROOT's does, less ``.root``: a
#: canvas here cannot yet be written into a ROOT file.
SAVE_FORMATS = ("ps", "eps", "pdf", "gif", "jpg", "png", "svg", "C")


def run_line(line: str) -> str:
    """A line of C++ run as the prompt runs it, and everything it printed, as text.

    A failure is printed as ROOT prints an error, so the command tab shows it as
    the terminal would.
    """
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
        try:
            gROOT.ProcessLine(line)
        except Exception as failure:  # whatever the line did wrong is the line's to report
            Error("TGCommandPlugin::HandleCommand", "%s", str(failure))
    return printed.getvalue()


class CanvasFrame:
    """A canvas in a tab: painted at the tab's size, redrawn as it changes."""

    kind = "canvas"

    def __init__(self, canvas: Any, browser: Any) -> None:
        self.canvas = canvas
        self.browser = browser
        self.tab = CanvasTab(self.render, canvas.GetName())
        self.widget = self.tab.widget
        self.name = canvas.GetName()
        self.auto_resize = True
        self._signature: Any = None
        #: Where a drag that turns the view started, and the view's angles then.
        self._turning: tuple[int, int, float, float] | None = None
        self.tab.on_motion.append(self.EventInfo)
        self.tab.on_context.append(self._context)
        self.tab.on_drag.append(self.turn)

    def render(self, width: int, height: int) -> bytes:
        """The canvas painted at ``width`` by ``height``, as its batch picture is."""
        from .output import png_bytes

        if self.auto_resize and self.widget.isVisible() and width > 10 and height > 10:
            self.canvas.SetCanvasSize(width, height)
        self._signature = self.signature()
        try:
            return png_bytes(self.canvas)
        except Exception as failure:  # what the pad holds failed to draw: say so, show nothing
            Error("TCanvas::Paint", "%s", str(failure))
            return b""

    def signature(self) -> Any:
        """What the picture depends on that a program changes: what is drawn, and how."""
        members = self.canvas.members
        drawn = [(id(obj), str(option)) for obj, option in self.canvas.primitives]
        settings = tuple(members.get(name) for name in ("fLogx", "fLogy", "fLogz", "fGridx",
                                                        "fGridy", "fTickx", "fTicky"))  # fmt: skip
        return drawn, settings

    def refresh_if_changed(self) -> bool:
        """Redraw when the canvas has changed since it was last drawn; whether it was."""
        if self.signature() == self._signature:
            return False
        self.tab.refresh()
        return True

    def refresh(self) -> None:
        self.tab.refresh()

    def close(self) -> None:
        """The tab's canvas closed with it, as closing ROOT's embedded canvas deletes it."""
        self.canvas.Close()

    def EventInfo(self, px: int, py: int) -> None:
        """``TRootBrowser::EventInfo``: the status bar told what is under the mouse."""
        if px < 0:
            for column in range(4):
                self.browser.SetStatusText("", column)
            return
        selected = object_at(self.canvas, px, py)
        self.browser.SetStatusText(_title(selected), 0)
        self.browser.SetStatusText(selected.GetName(), 1)
        self.browser.SetStatusText(f"{px},{py}", 2)
        self.browser.SetStatusText(object_info(self.canvas, selected, px, py), 3)

    def turn(self, phase: str, px: int, py: int) -> None:
        """``TView3D::ExecuteRotateView``: a drag across a pad with a 3-D view turns it - 180
        degrees of longitude across the pad, 90 of latitude up it - and the pad is drawn
        again as the mouse moves, as ROOT's opaque rotation draws it."""
        view = self.canvas.GetView()
        if view is None:
            return
        if phase == "start":
            self._turning = (px, py, view.GetLongitude(), view.GetLatitude())
            return
        if self._turning is not None:
            x0, y0, longitude, latitude = self._turning
            width, height = self.tab.size()
            turned = longitude - 180.0 * (px - x0) / max(width, 1)
            raised = latitude + 90.0 * (y0 - py) / max(height, 1)
            view.SetView(turned, raised, view.GetPsi())
            self.canvas.members["fPhi"], self.canvas.members["fTheta"] = -90 - turned, 90 - raised
            self.tab.refresh()
        if phase == "end":
            self._turning = None

    def _context(self, px: int, py: int, screen_x: int, screen_y: int) -> None:
        self.browser.ContextMenu(screen_x, screen_y, object_at(self.canvas, px, py))

    # -- the canvas's own menus ----------------------------------------------------------

    def menus(self) -> list[tuple[str, list[Any]]]:
        """``TRootCanvas``'s menus, as the browser shows them over an embedded canvas."""
        from .style import gStyle

        name = self.canvas.GetName()
        saves = [(f"{name}.{suffix}", "", self._saver(f"{name}.{suffix}"))
                 for suffix in SAVE_FORMATS]  # fmt: skip
        return [
            ("&File", [("&New Canvas", "", self.browser.new_canvas),
                       ("&Open...", "", self.browser.open_file), None,
                       ("&Save", saves), ("Save &As...", "", self.save_as)]),
            ("&Edit", [("C&lear", [("&Pad", "", self._clear_pad),
                                   ("&Canvas", "", self._clear_canvas)])]),
            ("&View", [("Event &Statusbar", "", self.browser.toggle_status_bar,
                        self.browser.status_bar_shown()),
                       ("&Iconify", "", self.browser.Iconify)]),
            ("&Options", [("&Auto Resize Canvas", "", self._toggle_resize, self.auto_resize),
                          ("&Refresh", "", self.refresh), None,
                          ("&Statistics", "", self._style("SetOptStat", "GetOptStat", 1111),
                           bool(gStyle.GetOptStat())),
                          ("Histogram &Title", "", self._style("SetOptTitle", "GetOptTitle", 1),
                           bool(gStyle.GetOptTitle())),
                          ("&Fit Parameters", "", self._style("SetOptFit", "GetOptFit", 111),
                           bool(gStyle.GetOptFit()))]),
            ("&Tools", [("Start &Browser", "", self.browser.new_browser)]),
        ]  # fmt: skip

    def _saver(self, filename: str) -> Callable[[], None]:
        def save() -> None:
            self.save(filename)

        return save

    def save(self, filename: str) -> None:
        """The canvas written to ``filename``, in the format its suffix names."""
        self.canvas.SaveAs(filename)
        self.browser.SetStatusText(f"saved {filename}", 0)

    def save_as(self) -> None:
        chosen = self.browser.ask_save_file(f"{self.canvas.GetName()}.png")
        if chosen:
            self.save(chosen)

    def _clear_pad(self) -> None:
        from .pads import current

        (current() or self.canvas).Clear()
        self.refresh()

    def _clear_canvas(self) -> None:
        self.canvas.Clear()
        self.refresh()

    def _toggle_resize(self) -> None:
        self.auto_resize = not self.auto_resize
        self.browser.SwitchMenus()

    def _style(self, setter: str, getter: str, on: int) -> Callable[[], None]:
        """A slot flipping one of ``gStyle``'s options, as the canvas's *Options* menu does."""
        from .style import gStyle

        def flip() -> None:
            getattr(gStyle, setter)(0 if getattr(gStyle, getter)() else on)
            self.canvas.Modified()
            self.refresh()
            self.browser.SwitchMenus()

        return flip


class EditorFrame:
    """``TGTextEditor`` in a tab: a macro written, saved, and run by the interpreter."""

    kind = "editor"

    def __init__(self, name: str, browser: Any) -> None:
        self.browser = browser
        self.name = name
        self.editor = EditorTab(name)
        self.widget = self.editor.widget
        kinds = "Macro files (*.C *.cxx);;All (*)"
        self.editor.ask_open = lambda: str(browser.ask_open_file(kinds))
        self.editor.ask_save = lambda: str(browser.ask_save_file("macro.C"))
        self.editor.on_execute.append(self.execute)

    def execute(self, text: str, filename: str) -> None:
        """``ExecuteMacro``: the text run as ``.x`` runs a macro - saved first when it has a
        file, else run from a file of its own beside the others the session made."""
        if filename:
            self.editor.SaveFile(filename)
            path = filename
        else:
            path = os.path.join(tempfile.mkdtemp(prefix="xrdroot-editor-"), "Untitled.C")
            with open(path, "w", encoding="utf-8") as written:
                written.write(text)
        gROOT.ProcessLine(f".x {path}")
        self.browser.refresh_canvases()

    def close(self) -> None:
        """Nothing to close: the text goes with the tab, as ROOT's editor's does."""

    def menus(self) -> list[tuple[str, list[Any]]]:
        """``TGTextEditor``'s menus: *File Edit Search Tools*."""
        tools = self.editor.actions
        return [
            ("&File", [("&New", "", self.editor.New), ("&Open...", "", self.editor.Open),
                       ("&Save", "", self.editor.Save),
                       ("Save &As...", "", self.editor.SaveAs)]),
            ("&Edit", [("Cu&t", "", tools["Cut"].trigger), ("&Copy", "", tools["Copy"].trigger),
                       ("&Paste", "", tools["Paste"].trigger), None,
                       ("Select &All", "", tools["Select All"])]),
            ("&Search", [("&Find...", "", self.find), ("Find &Next", "", self.find_next),
                         ("&Goto Line...", "", self.goto_line)]),
            ("&Tools", [("&Execute Macro", "", self.editor.Execute)]),
        ]  # fmt: skip

    def find(self) -> None:
        wanted = self.browser.ask_text("Find", "Find:", getattr(self, "_wanted", ""))
        if wanted:
            self._wanted = wanted
            self.find_next()

    def find_next(self) -> bool:
        """The next place the text searched for is found, selected; whether there was one."""
        wanted = getattr(self, "_wanted", "")
        return bool(wanted and self.editor.text.find(wanted))

    def goto_line(self) -> None:
        typed = self.browser.ask_text("Goto", "Line number:", "1")
        if typed and typed.strip().isdigit():
            block = self.editor.text.document().findBlockByNumber(max(int(typed) - 1, 0))
            cursor = self.editor.text.textCursor()
            cursor.setPosition(block.position())
            self.editor.text.setTextCursor(cursor)


class CommandFrame:
    """``TGCommandPlugin`` in a tab: a line of C++, run, and what it printed."""

    kind = "command"

    def __init__(self, browser: Any) -> None:
        self.browser = browser
        self.name = "Command"
        self.command = CommandTab()
        self.widget = self.command.widget
        self.command.run = self.run

    def run(self, line: str) -> str:
        printed = run_line(line)
        self.browser.refresh_canvases()
        return printed

    def close(self) -> None:
        """Nothing to close: the history goes with the tab."""

    def menus(self) -> list[tuple[str, list[Any]]]:
        return []


def _frame_box(pad: Any) -> tuple[float, float, float, float]:
    """The frame's corners in the pad's fractions: left, bottom, right, top."""
    return (pad.GetLeftMargin(), pad.GetBottomMargin(),
            1.0 - pad.GetRightMargin(), 1.0 - pad.GetTopMargin())  # fmt: skip


def _fractions(pad: Any, px: int, py: int) -> tuple[float, float]:
    width, height = max(pad.GetWw(), 1), max(pad.GetWh(), 1)
    return px / width, 1.0 - py / height


def object_at(pad: Any, px: int, py: int) -> Any:
    """What a click at ``(px, py)`` selects: the histogram or graph in the frame, else the pad."""
    x, y = _fractions(pad, px, py)
    left, bottom, right, top = _frame_box(pad)
    if left <= x <= right and bottom <= y <= top:
        for obj, _option in pad.primitives:
            if callable(getattr(obj, "GetXaxis", None)) or _is_graph(obj):
                return obj
    return pad


def _is_graph(obj: Any) -> bool:
    return callable(getattr(obj, "GetN", None)) and callable(getattr(obj, "GetX", None))


def pixel_to_user(pad: Any, px: int, py: int) -> tuple[float, float]:
    """``PadtoX(AbsPixeltoX(px))``, and the same for ``y``: the axis values under a pixel."""
    x, y = _fractions(pad, px, py)
    left, bottom, right, top = _frame_box(pad)
    ux = pad.GetUxmin() + (x - left) / (right - left) * (pad.GetUxmax() - pad.GetUxmin())
    uy = pad.GetUymin() + (y - bottom) / (top - bottom) * (pad.GetUymax() - pad.GetUymin())
    return (10.0**ux if pad.GetLogx() else ux), (10.0**uy if pad.GetLogy() else uy)


def object_info(pad: Any, obj: Any, px: int, py: int) -> str:
    """``GetObjectInfo``: ROOT's words for what is under the mouse.

    A histogram of one dimension says ``(x=, y=, binx=, binc=, Sum=)``, a profile
    its bin's error and entries, a histogram of two its two bins; anything else
    ``x=, y=``, as ``TObject::GetObjectInfo`` says.
    """
    x, y = pixel_to_user(pad, px, py)
    dimension = getattr(obj, "GetDimension", None)
    if not callable(dimension):
        return f"x={x:g}, y={y:g}"
    if dimension() == 1:
        return _one_dimension(obj, x, y)
    if dimension() == 2:
        binx, biny = obj.GetXaxis().FindFixBin(x), obj.GetYaxis().FindFixBin(y)
        return (f"(x={x:g}, y={y:g}, binx={binx}, biny={biny}, "
                f"binc={obj.GetBinContent(binx, biny):g} bine={obj.GetBinError(binx, biny):g})")
    return f"(x={x:g}, y={y:g})"


def _one_dimension(obj: Any, x: float, y: float) -> str:
    binx = obj.GetXaxis().FindFixBin(x)
    content = obj.GetBinContent(binx)
    if obj.InheritsFrom("TProfile"):
        return (f"(x={x:g}, y={y:g}, binx={binx}, binc={content:g}, "
                f"bine={obj.GetBinError(binx):g}, binn={int(obj.GetBinEntries(binx))})")
    first = obj.GetXaxis().GetFirst()
    total = sum(obj.GetBinContent(at) for at in range(first, binx + 1))
    return f"(x={x:g}, y={y:g}, binx={binx}, binc={content:g}, Sum={total:g})"


def _title(obj: Any) -> str:
    getter = getattr(obj, "GetTitle", None)
    return str(getter()) if callable(getter) else ""
