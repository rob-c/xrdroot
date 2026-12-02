"""``BenchWindow``: the workbench's window - menus, docks, a toolbar and a status bar.

The behaviour is the workbench's (:mod:`xrdroot.gui.bench.workbench`) and the picture's is the
plot's (:mod:`xrdroot.gui.qtbench.plot`); this module is the frame around them, and nothing else.
It builds the five menus, the toolbar, the four docks and the status bar; it owns the settings
the window is remembered by - where it was left, and which files were opened in it; it takes a
dropped ``.root`` file and a ``--tree`` from the command line; and it is the window's **one**
listener on the workbench: the workbench names a topic, the same topic always redraws the same
panel, and no panel ever calls another.

The dock layout is the note's: files on the left, the plot in the middle, the selection and the
studies on the right, the rows and the macro below - which is the order somebody works in, from
"what is in this file" through "what does the selection keep" to "what does the macro say".
"""

from __future__ import annotations

import pathlib
from collections.abc import Iterable, Sequence
from typing import Any, ClassVar

from ..bench import _demo
from ..bench.workbench import Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from .bottom import BottomDock
from .files import FilesDock
from .plotpane import PlotPane
from .selection import SelectionDock
from .study import StudyDock

__all__ = ["APPLICATION", "BenchWindow", "ORGANISATION", "RECENT_LIMIT", "open_window"]

#: The settings the window is remembered under - the same pair ``TBrowser``'s window would use if
#: it kept any, so that a user has one place where a window's habits live.
ORGANISATION, APPLICATION = "xrdroot", "workbench"

#: What is kept between sessions: where the window was, and the files opened in it.
GEOMETRY, RECENT = "geometry", "recent"

#: How many recent files the File menu and the welcome page offer. A list long enough to hold
#: every file of a session is a list nobody reads; this is a week's worth of one analysis.
RECENT_LIMIT = 8

#: The size a first window opens at, and the size below which the four docks leave no plot.
FIRST_SIZE, MINIMUM_SIZE = (1240, 800), (760, 520)

#: What the File menu's Recent submenu says before anything has been opened there.
NO_RECENT = "no file opened yet"

#: What a drop of something that is not a file is answered with: a refusal, in a sentence, in
#: Messages, because a window that silently ignores a drop looks broken.
DROPPED = (
    "a window opens ROOT files and what was dropped is not a file on this machine · drop a "
    ".root file, or use File → Open…"
)

#: What *Getting started* says: the same three lines the welcome page carries, plus the two
#: commands that bring a newcomer here and take the macro away again.
GETTING_STARTED = (
    "Open a ROOT file with File → Open…, or the demo file, which needs no data of one's own.\n\n"
    "1. Click a branch in Files to draw it.\n"
    "2. Drag across the plot, then cut to the range or fit a peak in it.\n"
    "3. Read the ROOT macro in the tab below: every gesture has already been written there.\n\n"
    "Export the macro with File → Export macro…, and run it with ROOT:\n"
    "    root -l -b -q analysis.C\n\n"
    "xrdroot view data.root opens this window on a file; xrdroot view --web data.root serves "
    "the same workbench as a page instead."
)

#: What *About* says: what this window is, and where it is written down.
ABOUT = (
    "the xrdroot workbench: a window over ROOT files in which every picture is one click from\n"
    "an object, every cut is one drag from a plot, and everything done is already a ROOT macro.\n\n"
    "The behaviour is xrdroot.gui.bench and is tested without a window; this is the window.\n"
    "docs/root.md - Start here: the workbench."
)

#: The file dialogs' filters: what a reader is looking for, and everything else they may pick.
ROOT_FILTER = "ROOT files (*.root);;All files (*)"
SESSION_FILTER = "sessions (*.json);;All files (*)"
MACRO_FILTER = "ROOT macros (*.C *.cxx);;All files (*)"
PASS_FILTER = "ROOT files (*.root);;All files (*)"


class BenchWindow:
    """The workbench's window: the docks, the menus, the toolbar, the status bar, and the keys."""

    def __init__(self, workbench: Workbench | None = None, settings: Any = None) -> None:
        qtapp.application()
        self._core, self._gui, self._widgets = qt_modules()
        self.workbench = Workbench() if workbench is None else workbench
        self.settings = self._settings() if settings is None else settings
        self.window = self._widgets.QMainWindow()
        self.window.setWindowTitle("xrdroot · the workbench")
        self.window.resize(*FIRST_SIZE)
        self.window.setMinimumSize(*MINIMUM_SIZE)
        #: Every action by its label, so that a key, the toolbar and a test all press one thing.
        self.actions: dict[str, Any] = {}
        #: The docks by name, which is what the View menu's checkboxes switch.
        self.docks: dict[str, Any] = {}
        #: The keys no menu entry carries, by their sequence.
        self.keys: dict[str, Any] = {}
        #: The box a Help menu entry opened, kept so that Qt does not take it away mid-read.
        self.boxes: list[Any] = []
        #: The recent files, newest first: the File menu's submenu reads the same list.
        self.recent: list[str] = []
        self._panels()
        self._docks()
        self._menus()
        self._toolbar()
        self._status()
        self._keys()
        self.window.setAcceptDrops(True)
        self._filter = qtapp.event_filter(self.window, self._event)
        self.workbench.listeners.append(self.refresh)
        self._restored()
        self.recent = self._read_recent()
        self._fill_recent()
        self.plot_pane.show_recent(self.recent)
        self._drawn()

    # -- what the window is made of --------------------------------------------------------

    def _panels(self) -> None:
        """The four panels, wired to each other only where a gesture crosses two of them."""
        self.plot_pane = PlotPane(self.workbench)
        self.files = FilesDock(self.workbench)
        self.selection = SelectionDock(self.workbench, self.plot_pane.display)
        self.study = StudyDock(self.workbench)
        self.bottom = BottomDock(self.workbench)
        self.plot_pane.on_open.append(self.open_dialog)
        self.plot_pane.on_demo.append(self.open_demo)
        self.plot_pane.on_path.append(self._one_path)
        self.plot_pane.on_fit.append(self.study.fit_here)
        self.plot_pane.on_sideband.append(self.study.sideband_here)

    def _docks(self) -> None:
        """Files left, the plot centre, Selection over Study right, and the rest below."""
        area = self._core.Qt.DockWidgetArea
        left = self._dock("Files", self.files)
        right = self._dock("Selection", self.selection)
        study = self._dock("Study", self.study)
        below = self._dock("Rows · macro · steps · messages", self.bottom)
        self.window.addDockWidget(area.LeftDockWidgetArea, left)
        self.window.addDockWidget(area.RightDockWidgetArea, right)
        self.window.splitDockWidget(right, study, self._core.Qt.Orientation.Vertical)
        self.window.addDockWidget(area.BottomDockWidgetArea, below)
        self.window.setCentralWidget(self.plot_pane)
        left.setMinimumWidth(220)
        right.setMinimumWidth(300)
        below.setMinimumHeight(160)

    def _dock(self, name: str, panel: Any) -> Any:
        """One dock holding one panel, named so that the View menu has something to say."""
        made = self._widgets.QDockWidget(name, self.window)
        made.setObjectName(f"bench-{name.split(' ')[0].lower()}")
        made.setWidget(panel)
        self.docks[name] = made
        return made

    def _menus(self) -> None:
        """The five menus: what a file is for, what can be undone, what is shown, what is
        studied, and the two things a newcomer is told."""
        bar = self.window.menuBar()
        bar.setNativeMenuBar(False)
        self._file_menu(bar.addMenu("&File"))
        self._edit_menu(bar.addMenu("&Edit"))
        self._view_menu(bar.addMenu("&View"))
        self._study_menu(bar.addMenu("&Study"))
        help_menu = bar.addMenu("&Help")
        self._action(help_menu, "Getting started", self.getting_started)
        self._action(help_menu, "About", self.about)

    def _file_menu(self, menu: Any) -> None:
        """Open, the demo, what was opened before, the session, the macro and the pass."""
        self._action(menu, "Open…", self.open_dialog, "Ctrl+O")
        self._action(menu, "Open the demo file", self.open_demo)
        self.recent_menu = menu.addMenu("Recent")
        self._action(menu, "Open session…", self.open_session_dialog)
        self._action(menu, "Save session…", self.save_session_dialog, "Ctrl+S")
        self._action(menu, "Export macro…", self.export_macro_dialog, "Ctrl+E")
        self._action(menu, "Save pass…", self.save_pass_dialog)
        menu.addSeparator()
        self._action(menu, "Close file", self.close_file)
        self._action(menu, "Quit", self.close, "Ctrl+Q")

    def _edit_menu(self, menu: Any) -> None:
        """Undo, redo, and the picture on the clipboard: the three ways out of a mistake."""
        self._action(menu, "Undo", self.workbench.undo, "Ctrl+Z")
        self._action(menu, "Redo", self.workbench.redo, "Ctrl+Shift+Z")
        self._action(menu, "Copy picture", self.copy_picture)

    def _view_menu(self, menu: Any) -> None:
        """One checkbox per dock, and the vertical axis's scale."""
        for dock in self.docks.values():
            menu.addAction(dock.toggleViewAction())
        menu.addSeparator()
        self._action(menu, "Log y", self.workbench.set_log_y, checkable=True)

    def _study_menu(self, menu: Any) -> None:
        """The four studies, at the keyboard, with the panel's own choices behind them."""
        self._action(menu, "Fit", self.study.fit_here, "Ctrl+F")
        self._action(menu, "Side band", self.study.sideband_here)
        self._action(menu, "Subtract", self.study.subtract_here)
        self._action(menu, "Compare", self.study.compare_here)

    def _action(self, menu: Any, label: str, slot: Any, shortcut: str = "",
                checkable: bool = False) -> Any:  # fmt: skip
        """One menu entry, kept by its label; a checkable one is told yes or no, the rest no."""
        action = menu.addAction(label)
        if shortcut:
            action.setShortcut(self._gui.QKeySequence(shortcut))
            action.setShortcutContext(self._core.Qt.ShortcutContext.WindowShortcut)
        if checkable:
            action.setCheckable(True)
            action.toggled.connect(slot)
        else:
            action.triggered.connect(lambda *_: slot())
        self.actions[label] = action
        return action

    def _toolbar(self) -> None:
        """The six things a session presses most, as the menu actions themselves."""
        self.toolbar = self.window.addToolBar("Workbench")
        self.toolbar.setObjectName("bench-toolbar")
        self.toolbar.setMovable(False)
        for label in ("Open…", "Open the demo file", "Undo", "Redo", "Export macro…",
                      "Save pass…"):  # fmt: skip
            self.toolbar.addAction(self.actions[label])

    def _status(self) -> None:
        """The one line under everything: which file, which tree, how many pass, which cut."""
        self.status_label = self._widgets.QLabel()
        self.status_label.setContentsMargins(6, 0, 6, 0)
        self.window.statusBar().addWidget(self.status_label, 1)

    def _keys(self) -> None:
        """The two keys no menu carries: the cut box, and letting the selection go."""
        self._bound("Ctrl+L", self.selection.focus_cut)
        self._bound("Esc", self.workbench.clear_selection)

    def _bound(self, sequence: str, slot: Any) -> None:
        """One key press, made an action so that it is pressed the way a menu entry is."""
        action = self._gui.QAction(self.window)
        action.setShortcut(self._gui.QKeySequence(sequence))
        action.setShortcutContext(self._core.Qt.ShortcutContext.WindowShortcut)
        action.triggered.connect(lambda *_: slot())
        self.window.addAction(action)
        self.keys[sequence] = action

    # -- the listener ---------------------------------------------------------------------

    #: Which panel each topic redraws. The workbench names what changed and nothing more, so a
    #: gesture that changed three things redraws three panels and leaves the other seven alone.
    _REFRESH: ClassVar[dict[str, str]] = {
        "files": "_refresh_files",
        "plot": "_refresh_plot",
        "cuts": "_refresh_cuts",
        "study": "_refresh_study",
        "rows": "_refresh_rows",
        "macro": "_refresh_macro",
        "steps": "_refresh_steps",
        "messages": "_refresh_messages",
        "status": "_refresh_status",
        "history": "_refresh_history",
    }

    def refresh(self, topic: str) -> None:
        """Redraw the one panel ``topic`` names: the window's only place a topic is read."""
        getattr(self, self._REFRESH[str(topic)])()

    def _drawn(self) -> None:
        """Draw every panel once, which is what a window opened over a session has to do."""
        for method in self._REFRESH.values():
            getattr(self, method)()

    def _refresh_files(self) -> None:
        """The Files tree, and the recent files the welcome page offers beside it."""
        self.files.refresh()
        self._fill_recent()

    def _refresh_plot(self) -> None:
        """The plot, and the branch menus of the studies that read the same tree."""
        self.plot_pane.refresh()
        self.study.refresh()
        self.actions["Log y"].setChecked(self.workbench.log_y)

    def _refresh_cuts(self) -> None:
        """The cut list and its flow."""
        self.selection.refresh()

    def _refresh_study(self) -> None:
        """The study panel's table, message and tiles."""
        self.study.refresh()

    def _refresh_rows(self) -> None:
        """The entries that pass."""
        self.bottom.refresh("rows")

    def _refresh_macro(self) -> None:
        """The macro, which a recorded gesture has just rewritten."""
        self.bottom.refresh("macro")

    def _refresh_steps(self) -> None:
        """What has been recorded."""
        self.bottom.refresh("steps")

    def _refresh_messages(self) -> None:
        """Every refusal and every file written."""
        self.bottom.refresh("messages")

    def _refresh_status(self) -> None:
        """The status bar's one line."""
        self.status_label.setText(self.workbench.status())

    def _refresh_history(self) -> None:
        """Whether undo and redo are worth pressing, which the toolbar shows greyed out."""
        self.actions["Undo"].setEnabled(self.workbench.can_undo)
        self.actions["Redo"].setEnabled(self.workbench.can_redo)

    # -- files ----------------------------------------------------------------------------

    def open_dialog(self) -> list[str]:
        """File → Open: ask for one or more ROOT files and open every one of them."""
        chosen, _filter = self._widgets.QFileDialog.getOpenFileNames(
            self.window, "Open a ROOT file", "", ROOT_FILTER)
        self.open_paths(chosen)
        return [str(one) for one in chosen]

    def open_paths(self, paths: Iterable[Any], tree: str | None = None) -> None:
        """Open each file, make the named tree current, and remember the file was opened.

        A file's only tree becomes current by itself, which is what makes
        ``xrdroot view demo.root`` one gesture; a file of several trees is left for the Files
        panel to choose from, since guessing which one was meant is how a session starts wrong.
        """
        with qtapp.busy():
            for path in paths:
                item = self.workbench.open(path)
                if item is not None:
                    self._remember(path)
                    self._chosen(item, tree)

    def _chosen(self, item: Any, tree: str | None) -> None:
        """The tree the command line named, if it named one."""
        if tree:
            self.workbench.activate(f"{item.key}:{tree}")

    def _one_path(self, path: str) -> None:
        """A recent file's link was clicked in the welcome page."""
        self.open_paths([path])

    def open_demo(self) -> str | None:
        """File → Open the demo file: written beside the working directory, then opened."""
        folder = pathlib.Path.cwd()
        with qtapp.busy():
            item = self.workbench.open_demo(folder)
        if item is None:
            return None
        return self._remember(folder / _demo.DEMO_FILE)

    def close_file(self) -> str | None:
        """File → Close file: the current file, with everything that was done on it."""
        return self.workbench.close_file()

    def _remember(self, path: Any) -> str:
        """Put a file at the top of the recent list, and keep that list in the settings."""
        text = str(path)
        self.recent = [text, *[one for one in self.recent if one != text]][:RECENT_LIMIT]
        self.settings.setValue(RECENT, self.recent)
        self._fill_recent()
        self.plot_pane.show_recent(self.recent)
        return text

    def _read_recent(self) -> list[str]:
        """The recent files as they were left, whatever shape the backend kept them in."""
        held = self.settings.value(RECENT, [])
        if isinstance(held, str):
            return [held]
        return [str(one) for one in (held or [])]

    def _fill_recent(self) -> None:
        """The File menu's Recent submenu: one entry a remembered file, newest first."""
        self.recent_menu.clear()
        if not self.recent:
            self.recent_menu.addAction(NO_RECENT).setEnabled(False)
            return
        for path in self.recent:
            action = self.recent_menu.addAction(pathlib.Path(path).name)
            action.setStatusTip(path)
            action.triggered.connect(lambda *_args, one=path: self.open_paths([one]))

    # -- the dialogs a menu entry opens ----------------------------------------------------

    def open_session_dialog(self) -> str | None:
        """File → Open session: the JSON a previous session was saved as."""
        chosen, _filter = self._widgets.QFileDialog.getOpenFileName(
            self.window, "Open a session", "", SESSION_FILTER)
        if chosen:
            with qtapp.busy():
                self.workbench.open_session(chosen)
        return str(chosen) or None

    def save_session_dialog(self) -> str | None:
        """File → Save session: where the session goes, and Messages says it was written."""
        return self._saved("Save the session", "session.json", SESSION_FILTER,
                           self.workbench.save_session)

    def export_macro_dialog(self) -> str | None:
        """File → Export macro: the macro, as a ``.C`` file that ROOT runs unchanged."""
        return self._saved("Export the ROOT macro", "analysis.C", MACRO_FILTER,
                           self.workbench.export_macro)

    def save_pass_dialog(self) -> str | None:
        """File → Save pass: the entries the selection keeps, as a tree of their own."""
        return self._saved("Save the entries that pass", "pass.root", PASS_FILTER,
                           self.workbench.save_pass)

    def _saved(self, title: str, suggested: str, kinds: str, write: Any) -> str | None:
        """Ask where a file goes and write it there: the three saves differ only in that."""
        chosen, _filter = self._widgets.QFileDialog.getSaveFileName(
            self.window, title, suggested, kinds)
        if not chosen:
            return None
        with qtapp.busy():
            written = write(chosen)
        return None if written is None else str(written)

    def copy_picture(self) -> None:
        """Edit → Copy picture: what is on the plot, on the clipboard, as the picture it is."""
        self._widgets.QApplication.clipboard().setPixmap(self.plot_pane.picture())

    # -- what a newcomer is told -----------------------------------------------------------

    def getting_started(self) -> Any:
        """Help → Getting started: the three gestures, and the two commands."""
        return self._showed("Getting started", GETTING_STARTED)

    def about(self) -> Any:
        """Help → About: what this window is, and where it is written down."""
        return self._showed("About the workbench", ABOUT)

    def _showed(self, title: str, text: str) -> Any:
        """A box of prose that does not hold the window until it is answered: a newcomer reads
        the instructions beside the thing they are instructions for."""
        box = self._widgets.QMessageBox(self.window)
        box.setWindowTitle(title)
        box.setText(text)
        box.show()
        self.boxes.append(box)
        return box

    # -- the window itself -----------------------------------------------------------------

    def _settings(self) -> Any:
        """Where this window's habits are kept: an ordinary ``QSettings`` for the platform."""
        return self._core.QSettings(ORGANISATION, APPLICATION)

    def _restored(self) -> None:
        """Put the window back where it was left, if it was left anywhere."""
        held = self.settings.value(GEOMETRY, None)
        if held is not None:
            self.window.restoreGeometry(held)

    def show(self) -> BenchWindow:
        """Map the window, and let the event loop serve it until it is closed."""
        self.window.show()
        self.window.raise_()
        qtapp.opened(self)
        return self

    def is_visible(self) -> bool:
        """Whether the window is on the screen."""
        return bool(self.window.isVisible())

    def close(self) -> None:
        """Close the window, which is what *Quit* and the corner button both do."""
        self.window.close()

    def _event(self, event: Any) -> bool:
        """A dropped file is opened; a window closing is remembered and let go of."""
        kind = event.type()
        if kind == self._core.QEvent.Type.DragEnter:
            return self._dragged(event)
        if kind == self._core.QEvent.Type.Drop:
            return self._dropped(event)
        if kind == self._core.QEvent.Type.Close:
            self._closing()
        return False

    def _dragged(self, event: Any) -> bool:
        """A drag over the window is welcome when it carries something that claims to be a file."""
        if not event.mimeData().hasUrls():
            return False
        event.acceptProposedAction()
        return True

    def _dropped(self, event: Any) -> bool:
        """A file dropped on the window: opened, as a file named on the command line would be."""
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.toLocalFile()]
        if not paths:
            self.workbench.say(DROPPED)
            return False
        self.open_paths(paths)
        event.acceptProposedAction()
        return True

    def _closing(self) -> None:
        """Keep where the window was left, and stop serving it: the loop ends with the last."""
        self.settings.setValue(GEOMETRY, self.window.saveGeometry())
        qtapp.closed(self)


def open_window(paths: Sequence[Any] = (), tree: str | None = None,
                session: str | None = None, settings: Any = None) -> BenchWindow:  # fmt: skip
    """The window ``xrdroot view`` opens: the files, the tree, the session, and the loop.

    ``settings`` is the one thing a test has to say differently - a ``QSettings`` pointed at a
    temporary directory - and everything else about the window is the window's own business.
    """
    window = BenchWindow(settings=settings)
    window.open_paths(paths, tree)
    if session is not None:
        window.workbench.open_session(session)
    return window.show()
