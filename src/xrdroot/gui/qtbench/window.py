"""``BenchWindow``: the workbench's one window - a header, three columns, a drawer, a footer.

The note's second design is a quiet native window with nothing that can be torn off: the file and
the tree and the Draw box in a 48-pixel header, a Branches column, the pad with its axis wells and
its gallery of ways of drawing, an inspector of cut cards and studies, a drawer with the macro in
it, and a footer that says what passes. There are no docks - a column is hidden from the View menu
and never floats - because a panel that can be lost is a panel a newcomer loses.

This module is the frame and nothing else: every gesture is one workbench call, the workbench
names what changed (:data:`~xrdroot.gui.bench.workbench.Topic`), and the topic decides which panel
is redrawn. It owns the settings the window is remembered by - where it was left, and the files
opened in it - and the dialogs a menu entry opens.
"""

from __future__ import annotations

import pathlib
from collections.abc import Iterable, Sequence
from typing import Any, ClassVar

from ..bench import _demo
from ..bench.workbench import Topic, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from ..workbench import numeric
from .branches import NARROW as BRANCHES_NARROW
from .branches import Branches
from .drawer import DRAWER_HEIGHT, TABS, Drawer
from .explorer import Comparison
from .gallery import Gallery
from .header import HEADER_HEIGHT, Header
from .inspector import NARROW as INSPECTOR_NARROW
from .inspector import Inspector
from .padpane import PadPane
from .style import apply as apply_style
from .welcome import Welcome

__all__ = ["APPLICATION", "BenchWindow", "FOOTER_HEIGHT", "ORGANISATION", "RECENT_LIMIT",
           "TAB_KEYS", "open_window"]  # fmt: skip

#: The settings the window is remembered under - the same pair ``TBrowser``'s window would use if
#: it kept any, so that a user has one place where a window's habits live.
ORGANISATION, APPLICATION = "xrdroot", "workbench"

#: What is kept between sessions: where the window was, the files opened in it, and how wide the
#: two side columns were dragged - a reader who studies a column and a pad for an afternoon
#: should not have to widen them again the next morning.
GEOMETRY, RECENT, COLUMNS = "geometry", "recent", "columns"

#: The widths the two side columns open at, and the least each may be dragged to: the note's own
#: numbers, and what a name, its type and a sparkline need before the column stops saying anything.
FIRST_COLUMNS = (250, 372)
LEAST_COLUMN = (BRANCHES_NARROW, INSPECTOR_NARROW)

#: How many recent files the welcome page and the File menu offer.
RECENT_LIMIT = 8

#: The size the window opens at - the note's own - and the size below which the pad is a slit.
FIRST_SIZE, MINIMUM_SIZE = (1480, 920), (1020, 640)

#: The footer's height, in pixels, and what the drawer's four tabs are pressed with.
FOOTER_HEIGHT = 28
TAB_KEYS = {"1": TABS[0], "2": TABS[1], "3": TABS[2], "4": TABS[3]}

#: The height *Compare*'s grid takes where the drawer was: two rows of small pictures, and the
#: body's splitter leaves a reader to drag it taller.
COMPARISON_HEIGHT = 420

#: What the File menu's Recent submenu says before anything has been opened there.
NO_RECENT = "no file opened yet"

#: What the footer says before a tree is current.
NO_FILE = "no file is open yet · open a ROOT file, or the demo file"

#: What a drop of something that is not a file is answered with: a refusal, in a sentence, in
#: Messages, because a window that silently ignores a drop looks broken.
DROPPED = (
    "a window opens ROOT files and what was dropped is not a file on this machine · drop a "
    ".root file, or use File → Open…"
)

#: What *Getting started* says: the three gestures the welcome page carries, and the two commands
#: that bring a newcomer here and take the macro away again.
GETTING_STARTED = (
    "Open a ROOT file with File → Open…, or the demo file, which needs no data of one's own.\n\n"
    "1. Click a branch in Branches to draw it; Shift-click it for the next axis.\n"
    "2. Drag across the pad to cut the range or fit a peak in it.\n"
    "3. Read the ROOT macro in the drawer below: every gesture has already been written there.\n\n"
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

#: What the URL box asks for, and what a URL with no scheme is refused with.
URL_TITLE = "Open a ROOT file behind a URL"
URL_PROMPT = "root:// for an XRootD door, https:// for a web server"
URL_SCHEMES = ("root://", "https://", "http://")


def _format_bytes(size: int) -> str:
    """Compact human-readable byte count for the footer cache readout."""
    value = float(max(0, int(size)))
    for unit in ("B", "KiB", "MiB"):
        if value < 1024.0:
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GiB"


class BenchWindow:
    """The workbench's window: the shell's panels, the menus, the footer, and the keys."""

    def __init__(
        self,
        workbench: Workbench | None = None,
        settings: Any = None,
        budget: int | None = None,
    ) -> None:
        qtapp.application()
        self._core, self._gui, self._widgets = qt_modules()
        apply_style(self._widgets.QApplication.instance())
        self.workbench = Workbench() if workbench is None else workbench
        if budget is not None:
            self.workbench.budget = int(budget)
        self.settings = self._settings() if settings is None else settings
        self.window = self._widgets.QMainWindow()
        self.window.setWindowTitle("xrdroot · the workbench")
        self.window.resize(*FIRST_SIZE)
        self.window.setMinimumSize(*MINIMUM_SIZE)
        #: Every action by its label, so that a key, a menu entry and a test all press one thing.
        self.actions: dict[str, Any] = {}
        #: What can be hidden from the View menu, by the name the note gives it.
        self.panels: dict[str, Any] = {}
        #: The keys, by their sequence: the menu's own and the ones only the keyboard carries.
        self.keys: dict[str, Any] = {}
        #: The box a Help menu entry opened, kept so that Qt does not take it away mid-read.
        self.boxes: list[Any] = []
        #: The recent files, newest first: the File menu's submenu reads the same list.
        self.recent: list[str] = []
        #: The widths the two side columns are given when the window is shown: the reader's
        #: own, remembered with the window's place, or the note's two numbers.
        self._widths: tuple[int, int] = FIRST_COLUMNS
        #: Whether the columns have been given those widths yet: they are given once, and a
        #: reader's drag afterwards is not undone by the next file that is opened.
        self._sized = False
        self._panels()
        self._laid_out()
        self._menus()
        self._keys()
        self.window.setAcceptDrops(True)
        self._filter = qtapp.event_filter(self.window, self._event)
        self.workbench.listeners.append(self.refresh)
        self._restored()
        self.recent = self._read_recent()
        self._fill_recent()
        self.welcome.show_recent(self.recent)
        self._drawn()

    # -- what the window is made of --------------------------------------------------------

    def _panels(self) -> None:
        """The six panels, wired to each other only where a gesture crosses two of them."""
        self.header = Header(self.workbench)
        self.branches = Branches(self.workbench)
        self.padpane = PadPane(self.workbench)
        self.gallery = Gallery(self.workbench)
        self.inspector = Inspector(self.workbench, self.padpane.display, self.padpane.shown)
        self.comparison = Comparison(self.workbench)
        self.drawer = Drawer(self.workbench)
        self.welcome = Welcome()
        self.header.on_undo.append(self.workbench.undo)
        self.header.on_redo.append(self.workbench.redo)
        self.header.on_save_pass.append(self.save_pass_dialog)
        self.header.on_export.append(self.export_macro_dialog)
        self.branches.on_pick.append(self._picked)
        self.padpane.on_data_click.append(self.inspector.explorer.clicked)
        self.padpane.regionline.on_fit.append(self.inspector.explorer.fit_in_regions)
        self.inspector.explorer.on_compare.append(self._compared)
        self.comparison.on_close.append(self._compared_closed)
        self.welcome.on_open.append(self.open_dialog)
        self.welcome.on_url.append(self.open_url_dialog)
        self.welcome.on_demo.append(self.open_demo)
        self.welcome.on_path.append(self._one_path)

    def _picked(self, item: Any, shift: bool) -> None:
        """A branch in Branches was clicked: it fills X, or with Shift the next free well."""
        if shift:
            self.padpane.add_axis(item.name)
        else:
            self.padpane.choose_x(item.name)

    def _laid_out(self) -> None:
        """The header, the three columns over the drawer, and the footer: nothing floatable."""
        centre = self._centre()
        self.columns = self._widgets.QSplitter(self._core.Qt.Orientation.Horizontal)
        self.columns.setObjectName("columns")
        self.columns.addWidget(self.branches)
        self.columns.addWidget(centre)
        self.columns.addWidget(self.inspector)
        self.columns.setStretchFactor(1, 1)
        self.columns.setChildrenCollapsible(True)
        #: The widths below which a side column stops saying anything: a splitter drags, a fixed
        #: width does not, so the note's two numbers are a minimum here and an opening size
        #: above - and they are remembered with the window.
        for at, least in enumerate(LEAST_COLUMN):
            self.columns.widget(at * 2).setMinimumWidth(least)
        self.body = self._widgets.QSplitter(self._core.Qt.Orientation.Vertical)
        self.body.setObjectName("body")
        self.body.addWidget(self.columns)
        self.body.addWidget(self.drawer)
        self.body.addWidget(self.comparison)
        self.body.setStretchFactor(0, 1)
        self.body.setSizes([FIRST_SIZE[1] - HEADER_HEIGHT - FOOTER_HEIGHT - DRAWER_HEIGHT,
                            DRAWER_HEIGHT, 0])  # fmt: skip
        self.comparison.setVisible(False)
        root = self._widgets.QWidget()
        root.setObjectName("bench")
        down = self._widgets.QVBoxLayout(root)
        down.setContentsMargins(0, 0, 0, 0)
        down.setSpacing(0)
        down.addWidget(self.header)
        down.addWidget(self.body, 1)
        down.addWidget(self._footer())
        self.window.setCentralWidget(root)
        #: Which columns the reader wants to see, which is not the same as which are shown: the
        #: welcome page hides them all and gives them back when a tree is opened.
        self._wanted: dict[str, bool] = {}
        for name, panel in (("Branches", self.branches), ("Inspector", self.inspector),
                            ("Drawer", self.drawer)):  # fmt: skip
            self.panels[name] = panel
            self._wanted[name] = True

    def _centre(self) -> Any:
        """The welcome page or the pad, and the gallery under the pad."""
        self.stack = self._widgets.QStackedWidget()
        self.stack.setObjectName("centre")
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.padpane)
        made = self._widgets.QWidget()
        made.setObjectName("centre")
        down = self._widgets.QVBoxLayout(made)
        down.setContentsMargins(0, 0, 0, 0)
        down.setSpacing(0)
        down.addWidget(self.stack, 1)
        down.addWidget(self.gallery)
        return made

    def _footer(self) -> Any:
        """The one line under everything, and a thin bar of the share that passes."""
        made = self._widgets.QWidget()
        made.setObjectName("footer")
        made.setFixedHeight(FOOTER_HEIGHT)
        across = self._widgets.QHBoxLayout(made)
        across.setContentsMargins(10, 0, 10, 0)
        across.setSpacing(10)
        self.status_label = self._widgets.QLabel()
        self.status_label.setObjectName("status")
        self.status_label.setAccessibleName("What is open and what passes")
        self.pass_bar = self._widgets.QProgressBar()
        self.pass_bar.setRange(0, 1000)
        self.pass_bar.setTextVisible(False)
        self.pass_bar.setFixedWidth(160)
        self.pass_bar.setAccessibleName("The share of the entries that pass")
        self.pass_bar.setToolTip("the share of the tree the kept cuts pass, drawn to scale")
        self.cache_label = self._widgets.QLabel()
        self.cache_label.setObjectName("dim")
        self.cache_label.setAccessibleName("Cached column memory")
        self.cache_label.setToolTip(
            "memory held by cached columns and cut masks · use View -> Clear cache to release it"
        )
        across.addWidget(self.status_label, 1)
        across.addWidget(self.cache_label)
        across.addWidget(self.pass_bar)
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
        self._action(menu, "Open a URL…", self.open_url_dialog)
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
        """One checkbox per column, the pad's four switches, and the two boxes a key focuses."""
        for name in self.panels:
            added = menu.addAction(name)
            added.setCheckable(True)
            added.setChecked(True)
            added.toggled.connect(lambda on, one=name: self._column(one, bool(on)))
            self.actions[name] = added
        menu.addSeparator()
        self._action(menu, "Focus the branch filter", self.focus_filter, "Ctrl+F")
        self._action(menu, "Focus the Draw box", self.header.focus_draw, "Ctrl+L")
        menu.addSeparator()
        for name, label in (("log_y", "Log y"), ("grid", "Grid"), ("stats", "Stats"),
                            ("before", "Before cuts")):  # fmt: skip
            self._toggling(menu, label, self.padpane.switches[name])
        self._margins(menu)
        menu.addSeparator()
        self._action(menu, "Clear cache", self.workbench.clear_cache)

    def _margins(self, menu: Any) -> None:
        """*Margins*: whether a flat picture draws the projections its regions are read against.

        The strip over the pad carries the four switches the note gives it, so the margins are
        not a fifth: they are drawn while there are regions to project into them, and this entry
        is the one place that takes them away - a heat map given the whole pad is what a reader
        comparing two colours asked for.
        """
        added = menu.addAction("Margins")
        added.setCheckable(True)
        added.setChecked(self.padpane.margins)
        added.setToolTip("draw the projection of everything a flat picture shows above it and "
                         "beside it, with the part inside the regions filled · a click on one "
                         "draws the expression it projects")
        added.toggled.connect(lambda on: self.padpane.set_margins(bool(on)))
        self.actions["Margins"] = added

    def _toggling(self, menu: Any, label: str, box: Any) -> None:
        """A menu entry that is the pad's own switch, so that the two are one state."""
        added = menu.addAction(label)
        added.setCheckable(True)
        added.setChecked(box.isChecked())
        added.toggled.connect(box.setChecked)
        box.toggled.connect(added.setChecked)
        self.actions[label] = added

    def _study_menu(self, menu: Any) -> None:
        """The four studies, at the keyboard, with the explorer's own choices behind them.

        *Fit* keeps the best of the tiles, *Side band* reads the background off the bins outside
        the window the regions hold, *Subtract* takes another branch's side bands off this one,
        and *Compare* draws every numeric branch before and after the selection - whose grid
        takes the drawer's place, because a wall of small pictures is not a table.
        """
        self._action(menu, "Fit", self.inspector.explorer.fit_best)
        self._action(menu, "Side band", self.inspector.explorer.sideband_here)
        self._action(menu, "Subtract", self.inspector.explorer.ask_subtract)
        self._action(menu, "Compare", self.inspector.explorer.compare_here)

    def _action(self, menu: Any, label: str, slot: Any, shortcut: str = "") -> Any:
        """One menu entry, kept by its label; a shortcut on it is kept as a key as well."""
        action = menu.addAction(label)
        if shortcut:
            action.setShortcut(self._gui.QKeySequence(shortcut))
            action.setShortcutContext(self._core.Qt.ShortcutContext.WindowShortcut)
            self.keys[shortcut] = action
        action.triggered.connect(lambda *_: slot())
        self.actions[label] = action
        return action

    def _keys(self) -> None:
        """The keys no menu carries: the drawer's four tabs, and letting the regions go."""
        for sequence, which in TAB_KEYS.items():
            self._bound(sequence, lambda one=which: self.drawer.show_tab(one))
        self._bound("Ctrl+K", self.header.focus_draw)
        self._bound("Esc", self._escape)

    def _escape(self) -> None:
        """Escape removes every region marked on the plot, and lets a selection go with them.

        The pad does the same on its own key press: a region is a gesture of the plot, and the
        key that takes it back has to work whichever of the two has the keyboard. A shape marked
        on a picture of two expressions is a region too, and goes the same way.
        """
        if self.workbench.regions or self.workbench.shapes:
            self.workbench.clear_regions()
            return
        self.workbench.clear_selection()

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

    def refresh(self, topic: Topic) -> None:
        """Redraw the one panel ``topic`` names: the window's only place a topic is read."""
        getattr(self, self._REFRESH[str(topic)])()

    def _drawn(self) -> None:
        """Draw every panel once, which is what a window opened over a session has to do."""
        for method in self._REFRESH.values():
            getattr(self, method)()

    def _refresh_files(self) -> None:
        """The Branches column, the recent files, and which face the centre shows."""
        self.branches.refresh()
        self._fill_recent()
        self.welcome.show_recent(self.recent)
        self._faced()

    def _faced(self) -> None:
        """The welcome page until a tree is current, and the pad with its gallery after.

        The welcome page is the centre alone: the note gives it the two side columns hidden, and
        the drawer too, because an empty Branches column, an empty inspector and an empty macro
        around a page that says "open a file" are three panels a newcomer has to rule out.
        """
        open_now = self.workbench.current is not None or bool(self.workbench.explorer.roots())
        self.stack.setCurrentIndex(1 if open_now else 0)
        for name in self.panels:
            self._column(name, open_now and self._wanted[name], remember=False)
        self._columned()
        self.gallery.refresh()

    def _refresh_plot(self) -> None:
        """The pad, the gallery of ways of drawing it, and the explorer over it."""
        self.padpane.refresh()
        self.gallery.refresh(self.padpane.plot.data)
        self.inspector.explored()
        self.actions["Log y"].setChecked(self.workbench.log_y)

    def _refresh_cuts(self) -> None:
        """The cards of the kept cuts."""
        self.inspector.refresh()

    def _refresh_study(self) -> None:
        """The explorer's tiles, its card and the sentence under them."""
        self.inspector.explored()

    def _compared(self, result: Any) -> None:
        """*Compare*'s grid, in the drawer's place: a wall of small pictures is not a table."""
        self.comparison.show_result(result)
        self.drawer.setVisible(False)
        self.comparison.setVisible(True)
        sizes = self.body.sizes()
        self.body.setSizes([sizes[0], sizes[1] + sizes[2], COMPARISON_HEIGHT])

    def _compared_closed(self) -> None:
        """The comparison's *Close*: the grid goes, and the drawer comes back if it was wanted."""
        self.comparison.setVisible(False)
        self._column("Drawer", self._wanted.get("Drawer", True))

    def _refresh_rows(self) -> None:
        """The entries that pass."""
        self.drawer.refresh("rows")

    def _refresh_macro(self) -> None:
        """The macro, which a recorded gesture has just rewritten."""
        self.drawer.refresh("macro")

    def _refresh_steps(self) -> None:
        """What has been recorded."""
        self.drawer.refresh("steps")

    def _refresh_messages(self) -> None:
        """Every refusal and every file written, with the drawer opened on them."""
        self.drawer.refresh("messages")
        if self.workbench.messages:
            self.drawer.show_tab(TABS[3])

    def _refresh_cache(self) -> None:
        """Update the footer cache usage label."""
        used = _format_bytes(self.workbench.cache_bytes)
        limit = _format_bytes(self.workbench.budget)
        self.cache_label.setText(f"Cache {used} / {limit}")

    def _refresh_status(self) -> None:
        """The footer's sentence and its bar of the share that passes.

        With no tree current the footer says so itself rather than asking the workbench: the
        workbench's own status counts the passing entries, and counting them with no tree is a
        refusal it would write into Messages - a window opened on its welcome page must not have
        one message in it already.
        """
        self._refresh_cache()
        if self.workbench.viewer is None:
            roots = self.workbench.explorer.roots()
            self.status_label.setText(
                f"{roots[0].name} · {roots[0].detail}" if roots else NO_FILE
            )
            self.pass_bar.setVisible(False)
            return
        self.status_label.setText(self.workbench.status())
        check = self.workbench.check()
        self.pass_bar.setValue(round(max(min(check.fraction, 1.0), 0.0) * 1000))
        self.pass_bar.setVisible(check.ok)

    def _refresh_history(self) -> None:
        """Whether undo and redo are worth pressing: the header's buttons and the menu's two
        entries are the same state, so a dead entry explains itself by being grey."""
        self.header.refresh()
        self.actions["Undo"].setEnabled(self.workbench.can_undo)
        self.actions["Redo"].setEnabled(self.workbench.can_redo)

    def _column(self, name: str, shown: bool, remember: bool = True) -> None:
        """A column is hidden or shown, and never closed: the View menu and the welcome page are
        the same one state, so a column's checkbox always says whether it is on the screen.

        ``remember`` is the View menu's click, which is the reader's wish and outlives the
        welcome page; the welcome page's own hiding is not a wish and does not.
        """
        if remember:
            self._wanted[name] = bool(shown)
        self.panels[name].setVisible(bool(shown))
        action = self.actions.get(name)
        if action is not None and action.isChecked() != bool(shown):
            action.blockSignals(True)
            action.setChecked(bool(shown))
            action.blockSignals(False)

    def focus_filter(self) -> None:
        """Ctrl+F: the keyboard goes to the branch filter, and what is there is selected."""
        self.branches.filter.setFocus(self._core.Qt.FocusReason.ShortcutFocusReason)
        self.branches.filter.selectAll()

    # -- files ----------------------------------------------------------------------------

    def _reading(self, what: str) -> None:
        """Say in the footer what is being read, because a read that shows nothing looks dead."""
        self.status_label.setText(f"reading {what}…" if what else "reading…")

    def open_dialog(self) -> list[str]:
        """File → Open: ask for one or more ROOT files and open every one of them."""
        chosen, _filter = self._widgets.QFileDialog.getOpenFileNames(
            self.window, "Open a ROOT file", "", ROOT_FILTER)
        self.open_paths(chosen)
        return [str(one) for one in chosen]

    def open_url_dialog(self) -> str | None:
        """File → Open a URL: a ROOT file behind an XRootD door or a web server, opened."""
        asked, taken = self._widgets.QInputDialog.getText(
            self.window, URL_TITLE, URL_PROMPT)
        url = str(asked).strip()
        if not taken or not url:
            return None
        if not url.startswith(URL_SCHEMES):
            self.workbench.say(
                f"{url!r} does not say how to reach it · begin the URL with root:// for an "
                "XRootD door or https:// for a web server, or open a file on this machine")
            return None
        self.open_paths([url])
        return url

    def open_paths(self, paths: Iterable[Any], tree: str | None = None) -> None:
        """Open each file, make the named tree current, and remember the file was opened.

        A file's only tree becomes current by itself, which is what makes
        ``xrdroot view demo.root`` one gesture; a file of several trees is left for the Branches
        column to choose from, since guessing which one was meant is how a session starts wrong.
        """
        for path in paths:
            self._reading(pathlib.Path(str(path)).name)
            with qtapp.busy():
                item = self.workbench.open(path)
            if item is not None:
                self._remember(path)
                self._chosen(item, tree)
        self._refresh_status()

    def _chosen(self, item: Any, tree: str | None) -> None:
        """The tree the command line named, if it named one: a name counts as well as a path."""
        if tree:
            self.workbench.choose_tree(item.key, tree)

    def _one_path(self, path: str) -> None:
        """A recent file was clicked in the welcome page."""
        self.open_paths([path])

    def open_demo(self) -> str | None:
        """Open the demo file: written beside the working directory, opened, and drawn."""
        folder = pathlib.Path.cwd()
        self._reading(_demo.DEMO_FILE)
        with qtapp.busy():
            item = self.workbench.open_demo(folder)
        if item is None:
            self._refresh_status()
            return None
        remembered = self._remember(folder / _demo.DEMO_FILE)
        self._draw_first()
        return remembered

    def _draw_first(self) -> None:
        """Draw the first branch of the tree just opened, so that "Open the demo file" shows a
        picture and not only a list of branches."""
        viewer = self.workbench.viewer
        names = [] if viewer is None else numeric(viewer)
        if names and not self.workbench.expression:
            with qtapp.busy():
                self.workbench.show(names[0])

    def close_file(self) -> str | None:
        """File → Close file: the current file, with everything that was done on it."""
        return self.workbench.close_file()

    def _remember(self, path: Any) -> str:
        """Put a file at the top of the recent list, and keep that list in the settings."""
        text = str(path)
        self.recent = [text, *[one for one in self.recent if one != text]][:RECENT_LIMIT]
        self.settings.setValue(RECENT, self.recent)
        self._fill_recent()
        self.welcome.show_recent(self.recent)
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
        """Edit → Copy picture: what is on the pad, on the clipboard, as the picture it is."""
        self._widgets.QApplication.clipboard().setPixmap(self.padpane.picture())

    # -- what a newcomer is told -----------------------------------------------------------

    def getting_started(self) -> Any:
        """Help → Getting started: the three gestures, and the two commands."""
        return self._showed("Getting started", GETTING_STARTED)

    def about(self) -> Any:
        """Help → About: what this window is, and where it is written down."""
        return self._showed("About the workbench", ABOUT)

    def _showed(self, title: str, text: str) -> Any:
        """A box of prose that does not hold the window until it is answered."""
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
        """Put the window back where it was left, if it was left anywhere - columns and all."""
        held = self.settings.value(GEOMETRY, None)
        if held is not None:
            self.window.restoreGeometry(held)
        self._widths = self._column_widths()

    def _columned(self) -> None:
        """Give the two side columns the widths they were left at, or the note's own.

        A splitter has no sizes until it has a size, and no column has one while the welcome page
        is up: set before either, every column collapses to nothing. So the widths are asked for
        at the first moment there is a window with both columns on the screen - and once only,
        because a reader who drags a column wider means it and the next file opened must not put
        it back.
        """
        sides = ("Branches", "Inspector")
        total = self.columns.width()
        if self._sized or total <= 0 or not all(self.panels[one].isVisible() for one in sides):
            return
        first, second = self._widths
        self.columns.setSizes([first, max(total - first - second, 320), second])
        self._sized = True

    def _column_widths(self) -> tuple[int, int]:
        """How wide the two side columns were dragged, or the widths the note opens them at.

        A settings backend may hand back the two numbers as strings, as a single string, or as
        nothing at all - a window opened for the first time - so what comes back is read as two
        numbers when it is two and replaced by the note's own when it is not.
        """
        held = self.settings.value(COLUMNS, FIRST_COLUMNS)
        if isinstance(held, str):
            held = held.split(",")
        try:
            first, second = (int(one) for one in list(held)[:2])
        except (TypeError, ValueError):
            return FIRST_COLUMNS
        return max(first, LEAST_COLUMN[0]), max(second, LEAST_COLUMN[1])

    def show(self) -> BenchWindow:
        """Map the window, and let the event loop serve it until it is closed."""
        self.window.show()
        self._columned()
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
        """Keep where the window was left, shut its files, and stop serving it: the loop ends
        with the last."""
        self.settings.setValue(GEOMETRY, self.window.saveGeometry())
        self.settings.setValue(COLUMNS, [self.branches.width(), self.inspector.width()])
        self.shut()
        qtapp.closed(self)
        self.window.deleteLater()

    def shut(self) -> None:
        """Close every file this window opened, and stop listening to its workbench.

        A file is the window's while the window is open and nobody's once it has closed: closing
        the current one alone leaves every other handle to a finaliser that runs in whichever
        test or process the collector happens to answer in, and what the finaliser reports is a
        ``ResourceWarning`` about a file the window itself was still holding. So every file the
        workbench has goes, not only the current one, and what referred to each of them goes with
        it. The listener that made the window and the workbench refer to each other is taken off
        as well - the panels hold the workbench and the workbench holds this window's ``refresh``
        - so that a dropped window is plain unreachable data rather than a cycle the collector
        has to break before a file can be shut. Closing twice is closing once: the files of a
        window already shut are no files at all.
        """
        listeners = self.workbench.listeners
        self.workbench.listeners = [one for one in listeners if one != self.refresh]
        self.workbench.close_files()


def open_window(paths: Sequence[Any] = (), tree: str | None = None,
                session: str | None = None, settings: Any = None,
                budget: int | None = None) -> BenchWindow:  # fmt: skip
    """The window ``xrdroot view`` opens: the files, the tree, the session, and the loop.

    ``settings`` is the one thing a test has to say differently - a ``QSettings`` pointed at a
    temporary directory - and everything else about the window is the window's own business.
    """
    window = BenchWindow(settings=settings, budget=budget)
    window.open_paths(paths, tree)
    if session is not None:
        window.workbench.open_session(session)
    return window.show()
