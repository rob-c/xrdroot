"""``TRootBrowser``: ROOT's browser window - plugins in tabs, menus, a status bar.

``new TBrowser`` outside batch mode opens a ``TRootBrowser``: a *Files* tab on
the left (a ``TGFileBrowser``), a canvas and an editor on the right, a command
prompt underneath, and the *Browser* menu, as ``Browser.Options: FCEI`` asks.
Each tab is a *plugin* - a line of C++ or a macro whose frame is embedded in
the tab it was started in - and the right-hand tab in front lends the window
its menus. This class is that window's behaviour, method for method, over the
Qt frame of :mod:`xrdroot.gui.browser`.

ROOT embeds whatever frame a plugin's line creates. Here the plugins ROOT
itself starts - a file browser, a canvas, an editor, a command prompt - are
made as Qt tabs, and any other line is run and a canvas it makes is embedded;
the HTML browser and the OpenGL viewer are not available, as ROOT's are not
when their libraries are missing.

In batch mode, or with no display, no window is opened and the object records
what was asked of it, as the recorded windows of :mod:`.guinames` do.
"""

from __future__ import annotations

import os
import re
import weakref
from collections.abc import Callable
from typing import Any

from ..core.collections import TList
from ..core.environ import gEnv
from ..core.messages import Error
from ..core.objects import TNamed
from ..core.troot import gROOT
from .guinames import _Recorded

__all__ = ["TBrowserPlugin", "TRootBrowser"]

#: Listeners to every browser's signals, as ``TQObject::Connect("TRootBrowser", signal, ...)``
#: makes them - a geometry's, for the checkboxes. Held weakly: a geometry dropped is let go.
CLASS_SIGNALS: dict[str, list[weakref.WeakMethod[Any]]] = {}


#: The browser filling a tab now, between ``StartEmbedding`` and ``StopEmbedding``: a viewer
#: made then goes in that tab, as ROOT's frames made then are put in it.
_EMBEDDING: list[Any] = []


def embedding_browser() -> Any:
    """The browser filling a tab now, or ``None``."""
    return _EMBEDDING[0] if _EMBEDDING else None


def connect_class(signal: str, slot: Any) -> None:
    """``TQObject::Connect`` on the class: ``slot`` - a bound method - hears ``signal`` from
    every browser, once however often it is connected."""
    listeners = CLASS_SIGNALS.setdefault(signal.split("(")[0], [])
    listeners[:] = [held for held in listeners if held() is not None]
    if all(held() != slot for held in listeners):
        listeners.append(weakref.WeakMethod(slot))


#: ``TRootBrowser::EInsertPosition``.
kLeft, kRight, kBottom = 0, 1, 2

# fmt: off
#: ``TRootBrowser::ENewBrowserMessages``: the *Browser* menu's commands.
(kBrowse, kOpenFile, kClone, kHelpAbout, kHelpOnBrowser, kHelpOnCanvas, kHelpOnMenus,
 kHelpOnGraphicsEd, kHelpOnObjects, kHelpOnPS, kHelpOnRemote, kNewEditor, kNewCanvas,
 kNewHtml, kExecPluginMacro, kExecPluginCmd, kCloseTab, kCloseWindow,
 kQuitRoot) = range(11011, 11030)
# fmt: on

#: The plugins ``Browser.Options`` starts when ``.rootrc`` does not say, as ROOT's own does.
DEFAULT_OPTIONS = "FCEI"

#: How often the browser's timer looks at its refresh flag and its canvases, in milliseconds.
TIMER_MS = 1000

#: How often the canvas in front is looked at for a change to redraw, in milliseconds.
WATCH_MS = 300

#: The help each *Help* entry shows: its title and its text.
HELP = {
    kHelpAbout: ("About ROOT...", "xrdroot: ROOT's classes, files and programs in Python.\n\n"
                 "This browser is ROOT's TRootBrowser, drawn with Qt."),
    kHelpOnBrowser: ("Help on Browser...", "The Files tab lists what there is to look at: "
                     "double click a folder or a file to open it, a histogram to draw it, a "
                     "leaf to draw it from its tree. A right click shows the object's menu. "
                     "The Draw Option box sets the option browsed objects are drawn with."),
    kHelpOnCanvas: ("Help on Canvas...", "The canvas tab shows a pad as it is drawn: move the "
                    "mouse over it to read the object and the values in the status bar, and "
                    "right click for the object's or the pad's menu."),
    kHelpOnMenus: ("Help on Menus...", "The Browser menu opens files, starts plugins and new "
                   "tabs; the menus after it belong to the tab in front."),
    kHelpOnGraphicsEd: ("Help on Graphics Editor...", "The graphics editor is not available "
                        "here; use an object's right-click menu to change it."),
    kHelpOnObjects: ("Help on Objects...", "Every object answers a right click with the "
                     "methods its class offers in a menu."),
    kHelpOnPS: ("Help on PostScript...", "A canvas is saved as PostScript, PDF, SVG or a "
                "picture from its File menu."),
    kHelpOnRemote: ("Help on Browser...", "Remote sessions are not available here."),
}


class TBrowserPlugin(TNamed):
    """``TBrowserPlugin``: a plugin's name, its line, and the tab it was started in."""

    classname = "TBrowserPlugin"

    def __init__(self, name: Any = "", cmd: Any = "", tab: int = kRight, sub: int = -1) -> None:
        super().__init__(str(name), str(cmd))
        self.fTab, self.fSubTab, self.fCommand = int(tab), int(sub), str(cmd)

    def SetTab(self, tab: int) -> None:
        self.fTab = int(tab)

    def SetSubTab(self, sub: int) -> None:
        self.fSubTab = int(sub)

    def SetCommand(self, cmd: Any) -> None:
        self.fCommand = str(cmd)


def _live() -> bool:
    """Whether a window can open: not in batch mode, and with somewhere to show it."""
    from ...gui.browser.qt import has_display

    return not gROOT.IsBatch() and has_display()


class TRootBrowser(_Recorded):
    """``TRootBrowser``: the browser window, its plugins, menus, tabs and status bar."""

    TITLE = "ROOT Browser"
    classname = "TRootBrowser"

    def __init__(self, b: Any = None, name: Any = "ROOT Browser", *given: Any,
                 title: Any = None) -> None:  # fmt: skip
        super().__init__(b, *given, title=title or name)
        self._browser = b
        self.fBrowser = b
        self.fPlugins = TList()
        self.fActBrowser: Any = None
        self.fNbInitPlugins = 0
        self.fNbTab = [0, 0, 0]
        self.fCrTab = [-1, -1, -1]
        self.fEditPos = self.fEditSubPos = -1
        self.fShowCloseTab = True
        self.frame: Any = None
        self._frames: tuple[list[Any], list[Any], list[Any]] = ([], [], [])
        #: The signals ROOT emits: ``BrowseObj``, ``DoubleClicked``, ``Checked``,
        #: ``ExecuteDefaultAction`` - each a list of callables taking what ROOT passes.
        self.signals: dict[str, list[Callable[..., Any]]] = {
            "BrowseObj": [], "DoubleClicked": [], "Checked": [], "ExecuteDefaultAction": [],
        }  # fmt: skip
        if not _live():
            return
        width, height, x, y, opt, initshow = _geometry(given)
        self._open(str(name), width, height, x, y)
        if initshow:
            self.InitPlugins(opt)
            self.Show()

    def ClassName(self) -> str:
        return self.classname

    # -- the window -----------------------------------------------------------------------

    def _open(self, name: str, width: int, height: int, x: int | None, y: int | None) -> None:
        from ...gui.browser.mainframe import BrowserWindow
        from ...gui.window import qt_modules
        from .contextmenu import TContextMenu

        self.frame = BrowserWindow(name, width, height)
        if x is not None and y is not None:
            self.frame.window.move(int(x), int(y))
        self.frame.set_browser_menu(self._browser_menu(), self._help_menu())
        self.frame.on_tab_selected.append(self._tab_selected)
        self.frame.on_close_tab.append(self.CloseTab)
        self.frame.on_close.append(self.CloseWindow)
        self.context_menu = TContextMenu("BrowserContextMenu")
        self.context_menu.after.append(self._after_menu)
        if gROOT.GetDefCanvasName() == "c1":
            gROOT.SetDefCanvasName("Canvas_1")
        core = qt_modules()[0]
        self._timer = core.QTimer(self.frame.window)
        self._timer.timeout.connect(lambda: _guarded("Refresh", self._tick))
        self._timer.start(TIMER_MS)
        self._watch = core.QTimer(self.frame.window)
        self._watch.timeout.connect(lambda: _guarded("Update", self.refresh_canvases))
        self._watch.start(WATCH_MS)
        self._activate = False
        self.ask_text: Callable[[str, str, str], str | None] = _ask_text
        self.ask_open_file: Callable[[str], str] = _ask_open_file
        self.ask_save_file: Callable[[str], str] = _ask_save_file
        self.show_help: Callable[[str, str], None] = _show_help
        self.terminate: Callable[[int], None] = _terminate

    def _browser_menu(self) -> list[Any]:
        """The *Browser* menu, entry for entry as ``CreateBrowser`` makes it."""
        menu = self._menu_slot
        return [
            ("&Browse...", "Ctrl+B", menu(kBrowse)), ("&Open...", "Ctrl+O", menu(kOpenFile)), None,
            ("Browser Help...", self._help_menu()), None,
            ("&Clone", "Ctrl+N", menu(kClone)), None,
            ("New &Editor", "Ctrl+E", menu(kNewEditor)),
            ("New &Canvas", "Ctrl+C", menu(kNewCanvas)),
            ("New &HTML", "Ctrl+H", None), None,
            ("Execute &Plugin...", [("&Macro...", "", menu(kExecPluginMacro)),
                                    ("&Command...", "", menu(kExecPluginCmd))]), None,
            ("Close &Tab", "Ctrl+T", menu(kCloseTab)),
            ("Close &Window", "Ctrl+W", menu(kCloseWindow)),
            None, ("&Quit Root", "Ctrl+Q", menu(kQuitRoot)),
        ]  # fmt: skip

    def _help_menu(self) -> list[Any]:
        menu = self._menu_slot
        return [("&About ROOT...", "", menu(kHelpAbout)), None,
                *[(HELP[which][0], "", menu(which)) for which in
                  (kHelpOnBrowser, kHelpOnCanvas, kHelpOnMenus, kHelpOnGraphicsEd,
                   kHelpOnObjects, kHelpOnPS, kHelpOnRemote)]]  # fmt: skip

    def _menu_slot(self, which: int) -> Callable[[], None]:
        def chosen() -> None:
            self.HandleMenu(which)

        return chosen

    def Show(self) -> None:
        """``Show``: the window mapped and raised; recorded when there is none."""
        super().Show()
        if self.frame is not None:
            from ...gui.browser.qt import opened

            self.frame.show()
            opened(self)

    def Iconify(self) -> None:
        self.calls.append("Iconify")
        if self.frame is not None:
            self.frame.iconify()

    def GetMainFrame(self) -> Any:
        return self.frame

    def IsWebGUI(self) -> bool:
        """``IsWebGUI``: whether ``Gui.Factory`` asks for the web GUI, which this is not."""
        return "web" in str(gEnv.GetValue("Gui.Factory", "native")).lower()

    def CloseWindow(self) -> None:
        """``CloseWindow``: every tab closed, the window gone, and the browser told so."""
        self.CloseTabs()
        self.visible = False
        if self.frame is not None:
            from ...gui.browser.qt import closed

            self._timer.stop()
            self._watch.stop()
            self.frame.close()
            closed(self)
        self.ReallyDelete()

    def Close(self) -> None:
        super().Close()
        self.CloseWindow()

    def ReallyDelete(self) -> None:
        """``ReallyDelete``: the browser left without an implementation, as ROOT leaves it."""
        setter = getattr(self.fBrowser, "SetBrowserImp", None)
        if callable(setter):
            setter(None)

    def CloseTabs(self) -> None:
        """``CloseTabs``: what each tab holds closed - its canvas, its editor."""
        for frames in self._frames:
            for frame in frames:
                if frame is not None:
                    frame.close()
            frames.clear()
        self.fPlugins.Clear()

    # -- TBrowserImp ------------------------------------------------------------------------

    def SetActBrowser(self, b: Any) -> None:
        self.fActBrowser = b

    def GetActBrowser(self) -> Any:
        return self.fActBrowser

    def GetBrowser(self) -> Any:
        return self._browser

    def Open(self, *given: Any) -> None:
        """The recorded window's ``Open``, kept for the programs that call it: noted only."""
        del given
        self.calls.append("Open")

    def Add(self, obj: Any, name: Any = None, check: int = -1) -> None:
        """``Add``: passed to the file browser in front, unless the object is a spy."""
        if obj is not None and _class(obj) == "TObjectSpy":
            return
        if self.fActBrowser is not None:
            self.fActBrowser.Add(obj, name, check)

    def BrowseObj(self, obj: Any) -> None:
        if self.fActBrowser is not None:
            self.fActBrowser.BrowseObj(obj)
        self._emit("BrowseObj", obj)

    def ExecuteDefaultAction(self, obj: Any) -> None:
        """``ExecuteDefaultAction``: only the signal, as ROOT's does."""
        self._emit("ExecuteDefaultAction", obj)

    def DoubleClicked(self, obj: Any) -> None:
        self._emit("DoubleClicked", obj)

    def Checked(self, obj: Any, checked: bool) -> None:
        self._emit("Checked", obj, checked)

    def _emit(self, signal: str, *args: Any) -> None:
        for listener in list(self.signals[signal]):
            listener(*args)
        for held in list(CLASS_SIGNALS.get(signal, ())):
            slot = held()
            if slot is not None:
                slot(*args)

    def Connect(self, signal: str, slot: Callable[..., Any]) -> None:
        """Listen to one of the signals, named as ROOT names it (``"Checked(TObject*,Bool_t)"``)."""
        self.signals[signal.split("(")[0]].append(slot)

    def RecursiveRemove(self, obj: Any) -> None:
        if self.fActBrowser is not None:
            self.fActBrowser.RecursiveRemove(obj)

    def Refresh(self, force: bool = False) -> None:
        if self.fActBrowser is not None:
            self.fActBrowser.Refresh(force)

    def GetDrawOption(self) -> str:
        return str(self.fActBrowser.GetDrawOption()) if self.fActBrowser is not None else ""

    def SetDrawOption(self, option: Any = "") -> None:
        """``SetDrawOption``: nothing, as ``TBrowserImp``'s - ROOT's browser draws with what
        its *Draw Option* box says, which only the box changes."""
        del option

    def SetStatusText(self, txt: Any, col: int = 0) -> None:
        self.calls.append("SetStatusText")
        if self.frame is not None:
            self.frame.SetStatusText(txt, col)

    def GetStatusText(self, col: int = 0) -> str:
        return self.frame.GetStatusText(col) if self.frame is not None else ""

    # -- plugins and tabs -------------------------------------------------------------------

    def InitPlugins(self, opt: Any = "") -> None:
        """``InitPlugins``: the plugins ``opt`` names - ``F`` files, ``C`` canvas, ``E``
        editor, ``H`` HTML, ``G`` OpenGL, ``I`` command - started where ROOT starts them."""
        opt = str(opt or gEnv.GetValue("Browser.Options", DEFAULT_OPTIONS))
        if "F" in opt:
            self._init("Files", self._file_browser_line(), kLeft)
        for letter in opt:
            if letter == "E":
                self._init("Editor 1", "new TGTextEditor((const char *)0, gClient->GetRoot());",
                           kRight)  # fmt: skip
            elif letter == "C":
                self._init("c1", "new TCanvas();", kRight)
        if "I" in opt:
            self._init("Command", "new TGCommandPlugin(gClient->GetRoot(), 700, 300);", kBottom)
        for position in (kLeft, kRight, kBottom):
            self.SetTab(position, 0)
        self.SwitchMenus()

    def _file_browser_line(self) -> str:
        address = f"(TBrowser *)0x{id(self.fBrowser):x}"
        return f"new TGFileBrowser(gClient->GetRoot(), {address}, 200, 500);"

    def _init(self, name: str, line: str, position: int) -> None:
        self.ExecPlugin(name, None, line, position)
        self.fNbInitPlugins += 1

    def ExecPlugin(self, name: Any = None, fname: Any = None, cmd: Any = None,
                   pos: int = kRight, subpos: int = -1) -> int:  # fmt: skip
        """``ExecPlugin``: a line or a macro run with what it makes embedded in a tab.

        The tab is named after the plugin - or after the canvas, for a line that
        makes one - and the plugin is remembered, so that *Clone* starts it again.
        """
        if cmd:
            command = str(cmd)
            pname = str(name) if name else f"Plugin {self.fPlugins.GetSize()}"
        elif fname:
            pname = str(name) if name else os.path.splitext(os.path.basename(str(fname)))[0]
            command = f'gROOT->Macro("{fname}");'
        else:
            return 0
        if self.frame is None:
            self.calls.append("ExecPlugin")
            return _int(gROOT.ProcessLine(command))
        plugin = TBrowserPlugin(pname, command, pos, subpos)
        self.StartEmbedding(pos, subpos)
        self.fPlugins.Add(plugin)
        made, retval = self._run_plugin(command, pname)
        if made is not None and made.kind == "canvas":
            pname = made.name
            plugin.SetName(pname)
        self.SetTabTitle(pname, pos, subpos)
        self.StopEmbedding()
        return retval

    def _run_plugin(self, command: str, name: str) -> tuple[Any, int]:
        """Make the frame the plugin's line asks for, and put it in the tab being filled.

        ROOT's own plugins - a file browser, an editor, a command prompt - are made as
        tabs, and so is the OpenGL viewer; the HTML browser is refused; any other line is
        run, and a canvas it makes is embedded.
        """
        made = re.search(r"new\s+(\w+)", command)
        maker = self._makers().get(made.group(1)) if made is not None else None
        if maker is not None:
            return self._embed(maker(name)), 0
        if made is not None and made.group(1) == "TGHtmlBrowser":
            Error("TRootBrowser::ExecPlugin", "%s is not available: there is no HTML browser "
                  "to embed here", command)  # fmt: skip
            return None, 0
        return self._run_line(command)

    def _makers(self) -> dict[str, Callable[[str], Any]]:
        """The frames of ROOT's own plugins, by the class their line makes."""
        from .browserframes import CommandFrame, EditorFrame
        from .filebrowser import TGFileBrowser
        from .glwindows import TGLEmbeddedViewer, TGLSAViewer

        return {
            "TGFileBrowser": lambda name: _FileFrame(TGFileBrowser(self.fBrowser, self)),
            "TGTextEditor": lambda name: EditorFrame(name, self),
            "TGCommandPlugin": lambda name: CommandFrame(self),
            "TGLSAViewer": lambda name: TGLSAViewer().GetFrame(),
            "TGLEmbeddedViewer": lambda name: TGLEmbeddedViewer().GetFrame(),
        }

    def _run_line(self, command: str) -> tuple[Any, int]:
        """A line run by the interpreter, and the canvas it made embedded, if it made one."""
        before = {id(canvas) for canvas in gROOT.GetListOfCanvases()}
        retval = _int(gROOT.ProcessLine(command))
        made = [canvas for canvas in gROOT.GetListOfCanvases() if id(canvas) not in before]
        return (self._embed_canvas(made[-1]) if made else None), retval

    def _embed(self, frame: Any) -> Any:
        position, index = self.fEditPos, self.fEditSubPos
        if position < 0 or self._frames[position][index] is frame:
            return frame
        holder = self.frame.tabs[position].widget(index)
        holder.layout().addWidget(frame.widget)
        self._frames[position][index] = frame
        return frame

    def _embed_canvas(self, canvas: Any) -> Any:
        from .browserframes import CanvasFrame

        frame = self._embed(CanvasFrame(canvas, self))
        frame.refresh()
        return frame

    def StartEmbedding(self, pos: int = kRight, subpos: int = -1) -> None:
        """``StartEmbedding``: a new tab - or tab ``subpos`` - made the one being filled."""
        if self.frame is None or pos not in (kLeft, kRight, kBottom):
            return
        self.fEditPos, self.fEditSubPos = pos, subpos
        if subpos == -1:
            self.fCrTab[pos] = self.fNbTab[pos]
            self.fNbTab[pos] += 1
            index = self.frame.AddTab(pos, _holder(), f"Tab {self.fNbTab[pos]}")
            self._frames[pos].append(None)
            self.fEditSubPos = index
        else:
            self.fCrTab[pos] = subpos
        self.frame.SetTab(pos, self.fEditSubPos)
        self._before = {id(canvas) for canvas in gROOT.GetListOfCanvases()}
        _EMBEDDING[:] = [self]

    def StopEmbedding(self, name: Any = None, layout: Any = None) -> None:
        """``StopEmbedding``: the tab named, brought to the front, and its menus shown."""
        del layout
        if self.frame is None or self.fEditPos < 0:
            return
        if self._frames[self.fEditPos][self.fEditSubPos] is None:
            made = [canvas for canvas in gROOT.GetListOfCanvases()
                    if id(canvas) not in getattr(self, "_before", set())]  # fmt: skip
            if made:
                self._embed_canvas(made[-1])
        if name:
            self.SetTabTitle(str(name), self.fEditPos, self.fEditSubPos)
        self.frame.SetTab(self.fEditPos, self.fEditSubPos)
        if self.fEditPos == kRight:
            self.SwitchMenus()
        self.fEditPos = self.fEditSubPos = -1
        _EMBEDDING.clear()

    def file_browser(self) -> Any:
        """The *Files* tab's ``TGFileBrowser``, or ``None`` before it is made."""
        frames = [frame for row in self._frames for frame in row]
        return next((frame.browser for frame in frames
                     if frame is not None and frame.kind == "files"), None)  # fmt: skip

    def GetTab(self, pos: int) -> Any:
        """``GetTab``: the Qt tab area at ``pos``: 0 left, 1 right, 2 bottom."""
        return self.frame.tabs[pos] if self.frame is not None and pos in (0, 1, 2) else None

    def GetTabLeft(self) -> Any:
        return self.GetTab(kLeft)

    def GetTabRight(self) -> Any:
        return self.GetTab(kRight)

    def GetTabBottom(self) -> Any:
        return self.GetTab(kBottom)

    def SetTab(self, pos: int = kRight, subpos: int = -1) -> None:
        if self.frame is None:
            return
        self.frame.SetTab(pos, self.fCrTab[pos] if subpos == -1 else subpos)
        if pos == kRight:
            self.SwitchMenus()

    def SetTabTitle(self, title: Any, pos: int = kRight, subpos: int = -1) -> None:
        if self.frame is None:
            return
        index = self.fCrTab[pos] if subpos == -1 else subpos
        if 0 <= index < self.frame.GetNumberOfTabs(pos):
            self.frame.SetTabTitle(str(title), pos, index)

    def RemoveTab(self, pos: int, subpos: int) -> None:
        """``RemoveTab``: the tab's plugin forgotten and what it held closed."""
        if self.frame is None or not 0 <= subpos < self.frame.GetNumberOfTabs(pos):
            return
        title = self.frame.GetTabTitle(pos, subpos)
        plugin = self.fPlugins.FindObject(title)
        if plugin is not None:
            self.fPlugins.Remove(plugin)
        frame = self._frames[pos].pop(subpos)
        if frame is not None:
            frame.close()
        self.fNbTab[pos] -= 1
        self.frame.RemoveTab(pos, subpos)
        self.SwitchMenus()

    def CloseTab(self, id: int) -> None:
        """``CloseTab``: the right-hand tab ``id`` closed, as its close button closes it."""
        self.RemoveTab(kRight, id)

    def _tab_selected(self, position: int, index: int) -> None:
        if position == kRight:
            self.DoTab(index)

    def DoTab(self, id: int) -> None:
        """``DoTab``: a right-hand tab in front - its menus shown, its canvas redrawn."""
        self.fCrTab[kRight] = id
        self.SwitchMenus()
        frame = self.current_frame()
        if frame is not None and frame.kind == "canvas":
            frame.refresh_if_changed()

    def current_frame(self) -> Any:
        """What the right-hand tab in front holds, or ``None``."""
        if self.frame is None:
            return None
        index = self.frame.GetCurrent(kRight)
        frames = self._frames[kRight]
        return frames[index] if 0 <= index < len(frames) else None

    def current_editor(self) -> Any:
        """The editor in front, which a double-clicked text file is loaded into."""
        frame = self.current_frame()
        return frame.editor if frame is not None and frame.kind == "editor" else None

    def SwitchMenus(self, *_from: Any) -> None:
        """``SwitchMenus``: the menus of the right-hand tab in front, after *Browser*."""
        if self.frame is None:
            return
        frame = self.current_frame()
        self.frame.set_tab_menus(frame.menus() if frame is not None else [])

    # -- what the menus do ------------------------------------------------------------------

    def HandleMenu(self, id: int) -> None:
        """``HandleMenu``: one of the *Browser* menu's commands."""
        handlers: dict[int, Callable[[], Any]] = {
            kBrowse: self.new_browser, kOpenFile: self.open_file, kClone: self.CloneBrowser,
            kNewEditor: self.new_editor, kNewCanvas: self.new_canvas,
            kExecPluginMacro: self._macro_plugin, kExecPluginCmd: self._command_plugin,
            kCloseTab: lambda: self.CloseTab(self.frame.GetCurrent(kRight)),
            kCloseWindow: self.CloseWindow, kQuitRoot: self._quit,
        }  # fmt: skip
        if id in HELP:
            self.show_help(*HELP[id])
        elif id in handlers:
            _guarded("HandleMenu", handlers[id])

    def new_browser(self) -> Any:
        """*Browse...*: another browser, as ``new TBrowser`` makes."""
        from .browser import TBrowser

        return TBrowser()

    def open_file(self) -> None:
        """*Open...*: a ROOT file chosen, opened, and shown under *ROOT Files*."""
        chosen = self.ask_open_file("ROOT files (*.root);;All files (*)")
        if not chosen:
            return
        gROOT.ProcessLine(f'new TFile("{chosen}");')
        selected = getattr(self.fActBrowser, "Selected", None)
        if callable(selected):
            selected()

    def new_editor(self) -> None:
        self._editors = getattr(self, "_editors", 1) + 1
        line = "new TGTextEditor((const char *)0, gClient->GetRoot())"
        self.ExecPlugin(f"Editor {self._editors}", "", line, kRight)

    def new_canvas(self) -> None:
        self.ExecPlugin("", "", "new TCanvas()", kRight)

    def _macro_plugin(self) -> None:
        chosen = self.ask_open_file("ROOT macros (*.C);;All files (*)")
        if chosen:
            self.ExecPlugin(None, chosen, None, kRight)

    def _command_plugin(self) -> None:
        typed = self.ask_text("Execute Plugin", "Enter plugin command line:",
                              "new TGLSAViewer(gClient->GetRoot(), 0);")  # fmt: skip
        if typed:
            self.ExecPlugin("User", None, typed, kRight)

    def _quit(self) -> None:
        """*Quit Root*: the window closed, and the program ended, as ``Terminate(0)`` ends it."""
        self.CloseWindow()
        self.terminate(0)

    def CloneBrowser(self) -> Any:
        """``CloneBrowser``: a new browser, with the plugins started after the first ones."""
        from .browser import TBrowser

        made = TBrowser()
        for at, plugin in enumerate(self.fPlugins, start=1):
            if at > self.fNbInitPlugins:
                made.ExecPlugin(plugin.GetName(), "", plugin.fCommand, plugin.fTab,
                                plugin.fSubTab)
        return made

    def ContextMenu(self, x: int, y: int, obj: Any) -> Any:
        """``fContextMenu->Popup``: the object's menu shown at the screen position."""
        if self.frame is None:
            return None
        return self.context_menu.Popup(x, y, obj, self.fBrowser)

    def _after_menu(self, obj: Any) -> None:
        del obj
        self.refresh_canvases(force=True)

    def EventInfo(self, event: int, px: int, py: int, selected: Any) -> None:
        """``EventInfo``: the status bar told the object, its name, the place and its info."""
        del event
        if selected is None:
            for column in range(4):
                self.SetStatusText("", column)
            return
        self.SetStatusText(selected.GetTitle(), 0)
        self.SetStatusText(selected.GetName(), 1)
        self.SetStatusText(f"{px},{py}", 2)
        self.SetStatusText(selected.GetObjectInfo(px, py), 3)

    # -- canvases -------------------------------------------------------------------------

    def PadModified(self) -> None:
        """``TGFileBrowser::PadModified``: the tab of the canvas just drawn on brought to the
        front, and drawn again."""
        from .pads import current

        pad = current()
        canvas = pad.GetCanvas() if pad is not None else None
        for index, frame in enumerate(self._frames[kRight]):
            if frame is not None and frame.kind == "canvas" and frame.canvas is canvas:
                self.frame.SetTab(kRight, index)
                frame.refresh()
                return

    def refresh_canvases(self, force: bool = False) -> None:
        """Redraw the canvas in front when it has changed - or anyway, when ``force``."""
        frame = self.current_frame()
        if frame is None or frame.kind != "canvas":
            return
        if force:
            frame.refresh()
        else:
            frame.refresh_if_changed()

    def _tick(self) -> None:
        """``TBrowserTimer::Notify``: a refresh asked for is done on the tick after next."""
        flag = getattr(self.fBrowser, "GetRefreshFlag", lambda: False)()
        if flag:
            self.fBrowser.SetRefreshFlag(False)
            self._activate = True
        elif self._activate:
            self._activate = False
            self.Refresh()

    def toggle_status_bar(self) -> None:
        bar = self.frame.window.statusBar()
        bar.setVisible(not bar.isVisible())
        self.SwitchMenus()

    def status_bar_shown(self) -> bool:
        return bool(self.frame.window.statusBar().isVisible()) if self.frame is not None else False


class _FileFrame:
    """The *Files* tab: a ``TGFileBrowser``, which has no menus of its own."""

    kind = "files"

    def __init__(self, browser: Any) -> None:
        self.browser = browser
        self.widget = browser.panel.widget
        self.name = "Files"

    def close(self) -> None:
        """Nothing to close: the tree goes with the tab."""

    def menus(self) -> list[tuple[str, list[Any]]]:
        return []


def _holder() -> Any:
    """An empty tab for a plugin's frame to be embedded in."""
    from ...gui.window import qt_modules

    widgets = qt_modules()[2]
    made = widgets.QWidget()
    layout = widgets.QVBoxLayout(made)
    layout.setContentsMargins(0, 0, 0, 0)
    return made


def _geometry(given: tuple[Any, ...]) -> tuple[int, int, int | None, int | None, str, bool]:
    """The size, place, options and whether to show, from either constructor's arguments:
    ``(width, height, opt, initshow)`` or ``(x, y, width, height, opt, initshow)``."""
    place, size = _placed([int(value) for value in given if _number(value)])
    return size[0], size[1], place[0], place[1], _first(given, str, ""), _first(given, bool, True)


def _placed(numbers: list[int]) -> tuple[list[int | None], list[int]]:
    """``(x, y)`` and ``(width, height)``: four numbers place and size, fewer only size, and
    a size not given is ROOT's 800 by 500."""
    if len(numbers) >= 4:
        return [numbers[0], numbers[1]], numbers[2:4]
    return [None, None], (numbers + [800, 500][len(numbers):])[:2]


def _first(given: tuple[Any, ...], kind: type, default: Any) -> Any:
    """The first argument of ``kind``, or ``default`` when there is none."""
    return next((value for value in given if isinstance(value, kind)), default)


def _number(value: Any) -> bool:
    """A size or a place: a number, which a ``bool`` - ``initshow`` - is not."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _class(obj: Any) -> str:
    named = getattr(obj, "ClassName", None)
    return str(named()) if callable(named) else type(obj).__name__


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _guarded(where: str, slot: Callable[[], Any]) -> Any:
    """Run a menu's slot; a failure is reported as ROOT reports an error, and the window lives."""
    try:
        return slot()
    except Exception as failure:  # a menu runs whatever was picked; say why it failed
        Error(f"TRootBrowser::{where}", "%s", str(failure))
        return None


def _ask_text(title: str, question: str, default: str) -> str | None:
    from .filebrowser import _ask_text as asked

    return asked(title, question, default)


def _ask_open_file(kinds: str) -> str:
    """A file chosen to open, as ``TGFileDialog`` chooses one; empty when cancelled."""
    from ...gui.window import qt_modules

    widgets = qt_modules()[2]
    chosen, _kind = widgets.QFileDialog.getOpenFileName(None, "Open", os.getcwd(), kinds)
    return str(chosen)


def _ask_save_file(suggested: str) -> str:
    from ...gui.window import qt_modules

    widgets = qt_modules()[2]
    where = os.path.join(os.getcwd(), suggested)
    chosen, _kind = widgets.QFileDialog.getSaveFileName(None, "Save As", where)
    return str(chosen)


def _show_help(title: str, text: str) -> None:
    from ...gui.window import qt_modules

    widgets = qt_modules()[2]
    widgets.QMessageBox.information(None, title, text)


def _terminate(status: int) -> None:
    """``gApplication->Terminate(status)``: the program ends with ``status``."""
    from ...gui.browser.qt import application

    application().quit()
    raise SystemExit(int(status))
