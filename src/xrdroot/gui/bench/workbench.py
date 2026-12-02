"""The workbench: everything the window does, with no window.

A face (the Qt window, the browser page) owns widgets and nothing else: it turns a gesture into
one call here and redraws what the listeners say changed. Keeping the behaviour here is what
makes the two faces agree, and what lets every rule - what a drag offers, what a cut row says,
what is recorded for the macro - be tested without a display.

Gestures never raise for a user's mistake. A refused formula, an empty range or a fit that
cannot start is a sentence in ``messages`` (topic ``"messages"``) and in the result's own
``message``; anything else is a bug and raises.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from ...errors import ROOTError, UnsupportedFeatureError
from ...formula.functions import TMATH
from ...treeview import TTreeViewer
from ...viewmacro import macro_text
from ...viewsession import Session, join
from ..studies import FIT_OPTION, MAX_PANELS
from ._demo import write_demo
from ._format import (
    NAMED,
    cell,
    count,
    cut_text,
    fit_rows,
    number,
    range_of,
    step_line,
)
from ._picture import (
    bars_of,
    before_of,
    cells_of,
    comparison_plot,
    counted,
    curve_of,
    graph_curve,
    side_bands,
)
from .explorer import Explorer, Item
from .models import BACKGROUNDS, MODELS
from .plotdata import Band, PlotData

#: What a listener is told changed. A face redraws the panel of that name: the Files tree,
#: the plot, the cut list, the study panel, the rows, the macro text, the steps, the messages,
#: the status bar - and ``"history"`` when undo or redo became possible or impossible.
Topic = Literal[
    "files", "plot", "cuts", "study", "rows", "macro", "steps", "messages", "status", "history"
]

#: How many undoable gestures are remembered.
HISTORY = 100

#: What the plot says when no file is open: the welcome page's own words, which the face shows
#: instead of an empty picture.
NO_FILE = "no file is open yet · open a ROOT file, or the demo file, then click a branch"

#: What a study says when nothing is drawn: every study reads the plotted expression.
NO_EXPRESSION = "no column is drawn yet · click a branch in Files, or type an expression"

#: What the range gestures say with nothing dragged on the plot: the drag *is* the range.
NO_SELECTION = "no range is on the plot · drag across it to choose one, then press again"

#: What *Keep* says when the cut box holds nothing: there is no scratch to keep.
NOTHING_TO_KEEP = (
    "there is no cut to keep · type one in the cut box, and it is tried as you type"
)

#: What undo and redo say with nothing to do, so that a dead toolbar button explains itself.
NOTHING_UNDONE = "there is nothing to undo · every gesture already undone is in the redo stack"
NOTHING_REDONE = "there is nothing to redo · press undo first, and what it undid can be redone"

#: What a comparison says when the tree has no column a distribution can be made of.
NO_NUMERIC = (
    "a comparison draws every numeric column, and this tree holds none · a column of one "
    "number per entry is what a comparison is made of"
)

#: What zooming says of an expression of two axes: it has two binnings, and a drag of one
#: axis cannot say what the other was.
NO_ZOOM_2D = (
    "a two-dimensional expression has two axes and a drag of one cannot say how far the "
    "other runs · plot one column to zoom along it"
)

#: What a user's mistake arrives as: the reader's and the engine's refusals, a formula that
#: does not read or a number that is not one (both are ``ValueError``), a path that is not
#: there, and a key a stale session names. Everything else is a bug in this package and is
#: left to raise, because a face that swallowed it would show an empty panel and no reason.
_MISTAKES = (ROOTError, OSError, ValueError, KeyError)

#: Why the system refused one path, in the words a newcomer can act on. The errno it prints is a
#: mechanism ("ENOENT", "EACCES") and Messages is read by someone who wants the consequence: what
#: went wrong with the file, and which step avoids it.
_REASONS: dict[type[OSError], str] = {
    FileNotFoundError: (
        "there is no file of that name · check the path for a typo, or open the demo file instead"
    ),
    IsADirectoryError: "that is a folder and not a file · choose a file inside it",
    NotADirectoryError: (
        "part of that path is a file and not a folder · check every folder along it"
    ),
    PermissionError: (
        "this account is not allowed to use it · choose a path you may read or write"
    ),
}


def _sentence(why: BaseException, doing: str = "opened") -> str:
    """A user's mistake as the sentence Messages shows.

    The reader and this package already refuse in full sentences. The operating system does not:
    ``[Errno 2] No such file or directory: 'demo.root'`` names the errno instead of the problem,
    and a panel of fragments is exactly what a message panel exists to spare a reader - so a
    failed path is turned into a sentence here, and every other mistake is passed through.
    """
    if not isinstance(why, OSError):
        return str(why)
    return f"{why.filename or 'the file'} could not be {doing}: {_reason(why)}"


def _reason(why: OSError) -> str:
    """Why the system refused this path, or its own words when it is a case not named above."""
    for kind, said in _REASONS.items():
        if isinstance(why, kind):
            return said
    return f"the system refused it, saying {why.strerror or why}"


def _boxed(bins: Any, low: Any, high: Any) -> tuple[int | None, float | None, float | None]:
    """The binning boxes as a count and two ends, refused in a sentence when a box is not a
    number: an empty box means the engine chooses, which is what the plot already does."""
    return _bins(bins), _number(low), _number(high)


def _bins(bins: Any) -> int | None:
    """A bin count as the engine takes it, refused unless it is a whole number of bins."""
    if bins is None or not str(bins).strip():
        return None
    counted = _number(bins)
    if counted is None or counted < 1 or counted != int(counted):
        raise ValueError(
            f"a histogram is a whole number of bins and {bins!r} is not one · type a count of "
            "one or more, or clear the box to let the engine choose"
        )
    return int(counted)


def _number(box: Any) -> float | None:
    """One box as a number, or ``None`` when it is empty."""
    if box is None or not str(box).strip():
        return None
    try:
        return float(box)
    except (TypeError, ValueError):
        raise ValueError(
            f"a binning box holds a number and {box!r} is not one · clear the box to let the "
            "engine choose the binning, or type a number"
        ) from None


def _pair(low: Any, high: Any) -> tuple[float, float]:
    """The two ends a drag covered, low first: a drag right to left covers the same range."""
    return (float(low), float(high)) if float(low) <= float(high) else (float(high), float(low))


def model_of(model: str) -> str:
    """The ROOT formula a menu's plain words stand for, or the text itself when it is one.

    The peak menu says "Gaussian + exponential" and the macro says ``gaus(0)+expo(3)``; the
    side-band menu says "Exponential" for ``expo``. A user who types a formula instead of
    choosing a menu entry gets what they typed, which is how a model the menus do not offer is
    still reachable.
    """
    text = str(model).strip()
    known = dict(MODELS) | dict(BACKGROUNDS)
    return known.get(text, text)


@dataclass(frozen=True)
class CutCheck:
    """The answer to a cut being tried: whether it reads, and if so what it keeps."""

    ok: bool
    passed: int = 0
    total: int = 0
    message: str = ""

    @property
    def fraction(self) -> float:
        """The share of entries kept, zero of an empty tree."""
        return self.passed / self.total if self.total else 0.0


@dataclass(frozen=True)
class CutRow:
    """One kept cut as the list shows it: the cut flow in place.

    ``passed`` is what is left after this cut and every enabled cut above it; ``kept`` is
    ``passed`` over what the cut was given (the enabled cuts above it), ``of_total`` over the
    tree's entries. A switched-off cut keeps its place and reports what it *would* keep.
    """

    name: str
    expression: str
    enabled: bool
    passed: int
    kept: float
    of_total: float


@dataclass(frozen=True)
class StudyResult:
    """A study's answer: a title, rows of ``(name, value)`` already formatted for reading,
    the plot it is drawn on, and - for a comparison - one small plot per branch."""

    kind: Literal["fit", "sideband", "subtract", "compare", "none"]
    title: str = ""
    rows: tuple[tuple[str, str], ...] = ()
    plot: PlotData | None = None
    panels: tuple[PlotData, ...] = ()
    message: str = ""


@dataclass(frozen=True)
class RowsPage:
    """A page of the entries that pass, as text cells, and where it sits."""

    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    start: int
    passing: int


@dataclass(frozen=True)
class _Snapshot:
    """Everything one undoable gesture can change, kept as plain data.

    The session is JSON rather than a viewer's own objects because it is what a saved session
    is: a state that came back through a file has been checked to be a state at all.
    """

    current: str | None = None
    session: str = ""
    scratch: str = ""
    expression: str = ""
    bins: int | None = None
    low: float | None = None
    high: float | None = None
    log_y: bool = False
    selection: tuple[float, float] | None = None


@dataclass
class Workbench:
    """The open files, the current tree's viewer, and every gesture the window offers."""

    explorer: Explorer = field(default_factory=Explorer)
    listeners: list[Callable[[Topic], None]] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    #: The viewers made so far, by tree key: switching back to a tree keeps its cuts and its
    #: steps, which is what makes a comparison between two samples possible at all.
    _viewers: dict[str, Any] = field(default_factory=dict)
    #: The key of the tree the window is showing, ``None`` before one is chosen.
    _current: str | None = None
    _expression: str = ""
    _bins: int | None = None
    _low: float | None = None
    _high: float | None = None
    _log_y: bool = False
    _selection: tuple[float, float] | None = None
    #: A histogram or a graph opened from the Files panel, shown as it was stored.
    _shown: PlotData | None = None
    #: The last study, and the expression it was made on: its curve and its bands belong to
    #: that expression and vanish when another one is drawn.
    _study: StudyResult | None = None
    _overlaid: str = ""
    _undo: list[_Snapshot] = field(default_factory=list)
    _redo: list[_Snapshot] = field(default_factory=list)

    # -- files -----------------------------------------------------------------------------

    def open(self, path: Any) -> Item | None:
        """Open a file; when it holds exactly one tree, make that tree current."""
        try:
            item = self.explorer.open(path)
        except _MISTAKES as why:
            self._say(_sentence(why))
            return None
        trees = [one for one in self.explorer.children(item.key) if one.kind == "tree"]
        chosen = self._choose(trees[0].key) if len(trees) == 1 else ()
        self._notify("files", "status", *chosen)
        return item

    def open_demo(self, folder: Any) -> Item | None:
        """Write the demo file (a peak on a falling background in ``m``, with ``pt``, ``eta``,
        ``nj``) into ``folder``, open it and make its tree current - the welcome page's
        *Open the demo file*."""
        try:
            path = write_demo(folder)
        except _MISTAKES as why:
            self._say(_sentence(why, "written"))
            return None
        return self.open(path)

    def close_file(self, key: str | None = None) -> str | None:
        """Close the file the key belongs to - the current one when none is named - and forget
        the viewers over its trees: the cuts and the steps belong to the file they were made on,
        and a file that is no longer open has none. The closed file's key, or ``None``.
        """
        target = self._current if key is None else str(key)
        if target is None:
            self._refused(NO_FILE)
            return None
        try:
            self.explorer.close(target)
        except _MISTAKES as why:
            self._refused(str(why))
            return None
        file_key = target.partition(":")[0]
        self._forget_file(file_key)
        self._notify("files", "plot", "cuts", "rows", "status", "macro", "steps", "history")
        return file_key

    def _forget_file(self, file_key: str) -> None:
        """Drop what was held for one closed file: its viewers, its plot and its history."""
        for held in [one for one in self._viewers if one.partition(":")[0] == file_key]:
            del self._viewers[held]
        if self._current is not None and self._current.partition(":")[0] == file_key:
            self._current = None
            self._forget_view()
        self._undo.clear()
        self._redo.clear()

    def activate(self, key: str) -> None:
        """A click in the Files panel: a tree becomes current; a branch makes its tree current
        and is plotted; a histogram or a graph is shown as it is stored."""
        try:
            item = self.explorer.item(key)
            self._activated(item)
        except _MISTAKES as why:
            self._refused(str(why))
            return
        self._notify("plot", "cuts", "rows", "status", "macro", "steps", "history")

    def _activated(self, item: Item) -> None:
        """What one click does, refused in a sentence when the item is nothing to draw."""
        if item.kind == "tree":
            self._choose(item.key)
        elif item.kind == "branch":
            self._chosen_branch(item)
        elif item.kind in ("histogram", "graph"):
            self._stored(item)
        elif item.kind == "object":
            self._say(
                f"{item.name} is a {item.detail.split(' · ')[0]} · this window draws branches, "
                "histograms and graphs, and nothing else a file holds"
            )

    def _chosen_branch(self, item: Item) -> None:
        """A branch click: its tree becomes current, and the column is drawn."""
        self._choose(item.key.rpartition("/")[0])
        if item.plottable:
            self._show(item.name)
            return
        self._say(
            f"{item.name} is a split object and not one column · plot one of the branches it "
            "holds, or type the member's own name"
        )

    @property
    def current(self) -> str | None:
        """The key of the current tree, ``None`` before one is chosen."""
        return self._current

    @property
    def expression(self) -> str:
        """The expression the plot is showing, empty before one is drawn - what the window's
        expression box reads back, so that an undo shows the expression it went back to."""
        return self._expression

    @property
    def binning(self) -> tuple[int | None, float | None, float | None]:
        """The binning the plot was asked for: bins, low and high, ``None`` where the engine
        chooses. A zoom writes all three, and the boxes beside the plot have to say so."""
        return self._bins, self._low, self._high

    @property
    def log_y(self) -> bool:
        """Whether the vertical axis is on a log scale: the two places that set it - the
        window's menu and the plot's own box - read the one state."""
        return self._log_y

    @property
    def study(self) -> StudyResult | None:
        """The last study made, ``None`` before one is and once another expression is drawn:
        a study's curve belongs to the expression it was fitted on."""
        return self._study

    @property
    def viewer(self) -> Any:
        """The current tree's ``TTreeViewer``, ``None`` before one is chosen."""
        return None if self._current is None else self._viewer(self._current)

    def _viewer(self, key: str) -> Any:
        """The viewer over one tree, made on first use so that opening a file reads no data."""
        if key not in self._viewers:
            self._viewers[key] = TTreeViewer(self.explorer.tree(key))
        return self._viewers[key]

    def completions(self, prefix: str) -> list[str]:
        """Branch names and ``TMath::`` functions starting with ``prefix``, for the
        expression and cut boxes."""
        viewer = self.viewer
        names = [one.name for one in viewer.columns()] if viewer is not None else []
        names.extend(f"TMath::{one}" for one in TMATH)
        return sorted({one for one in names if one.startswith(str(prefix))})

    # -- the plot --------------------------------------------------------------------------

    @property
    def plot_data(self) -> PlotData:
        """What the plot shows now."""
        if self._shown is not None:
            return self._shown
        if self._current is None:
            return PlotData(message=NO_FILE)
        if not self._expression:
            return PlotData(message=NO_EXPRESSION)
        return self._pictured()

    def _pictured(self) -> PlotData:
        """The plotted expression under the live selection, as the face paints it.

        A redraw can refuse - a cut typed beside one a reopened session keeps, where each reads
        alone and the two do not read together - and then the plot says why rather than raising:
        a face asked to draw must always be given something to draw.
        """
        try:
            drawn = self._draw(self._expression)
        except _MISTAKES as why:
            return PlotData(title=self._expression, message=str(why))
        if len(drawn.axes) > 1:
            return PlotData(title=self._expression, x_label=self._expression,
                            cells=cells_of(drawn), log_y=self._log_y,
                            entries=int(drawn.selected))
        return self._one_dimensional(drawn)

    def _one_dimensional(self, drawn: Any) -> PlotData:
        """A distribution: the bars, the same before the selection behind them, and whatever
        the last study drew over them."""
        curves, bands, notes = self._overlay()
        return PlotData(
            title=self._expression,
            x_label=self._expression,
            bars=self._bars_of(drawn),
            curves=curves,
            bands=self._selection_band() + bands,
            log_y=self._log_y,
            entries=int(drawn.selected),
            notes=notes,
        )

    def _bars_of(self, drawn: Any) -> tuple[Any, ...]:
        """The bars, with the distribution before the cut behind them when a cut is live."""
        bars = [bars_of(drawn, "data", self._expression)]
        if self.viewer.cut:
            bars.insert(0, before_of(self.viewer, self._expression, drawn))
        return tuple(bars)

    def _overlay(self) -> tuple[tuple[Any, ...], tuple[Band, ...], tuple[tuple[str, str], ...]]:
        """What the last study drew over this expression: its curves, its bands, its notes."""
        if self._study is None or self._study.plot is None or self._overlaid != self._expression:
            return (), (), ()
        return self._study.plot.curves, self._study.plot.bands, self._study.plot.notes

    def _selection_band(self) -> tuple[Band, ...]:
        """The drag, shaded: the gesture every button in the plot's own bar acts on."""
        if self._selection is None:
            return ()
        return (Band(self._selection[0], self._selection[1], "selection"),)

    def show(self, expression: str, bins: int | None = None, low: float | None = None,
             high: float | None = None, record: bool = False) -> PlotData:
        """Draw ``expression`` under the live selection; ``None`` binning is automatic.
        ``record`` is the *Plot* button: the plot becomes a step of the macro."""
        data = self._show(expression, bins, low, high, record)
        recorded: tuple[Topic, ...] = ("macro", "steps", "history") if record else ()
        self._notify("plot", "status", *recorded)
        return data

    def _show(self, expression: str, bins: Any = None, low: Any = None, high: Any = None,
              record: bool = False) -> PlotData:
        """Draw an expression and keep it as what the plot shows, telling no listener."""
        if self.viewer is None:
            return self._empty(NO_FILE)
        text = str(expression).strip()
        if not text:
            return self._empty(NO_EXPRESSION)
        try:
            booked, bottom, top = _boxed(bins, low, high)
        except ValueError as why:
            return self._empty(str(why))
        before = self._snapshot()
        self._expression, self._bins, self._low, self._high = text, booked, bottom, top
        self._shown, self._study, self._overlaid = None, None, ""
        try:
            self._draw(text, record)
        except _MISTAKES as why:
            return self._empty(str(why))
        if record:
            self._remember(before)
        return self.plot_data

    def _draw(self, expression: str, record: bool = False) -> Any:
        """The engine's own draw of one expression at this workbench's binning.

        A two-dimensional expression bins two axes, and one count is not half of that, so it is
        left to choose both its binnings the way a draw with no binning does.
        """
        across = ":" in str(expression)
        return self.viewer.plot(
            str(expression),
            bins=None if across else self._bins,
            low=None if across else self._low,
            high=None if across else self._high,
            record=record,
        )

    def set_log_y(self, on: bool) -> None:
        """Draw the vertical axis on a log scale.

        The scale two places set - the window's menu and the plot's own box - is one state, so
        each reads the other back and both end up asking for the same thing: asking twice is
        not a second gesture, and must not be a second step of the macro or of the history.
        """
        if bool(on) == self._log_y:
            return
        before = self._snapshot()
        self._log_y = bool(on)
        if self._shown is not None:
            self._shown = replace(self._shown, log_y=self._log_y)
        self._remember(before)
        self._notify("plot", "history")

    @property
    def selection(self) -> tuple[float, float] | None:
        """The dragged range of the plotted expression, ``None`` with none."""
        return self._selection

    def select(self, low: float, high: float) -> None:
        """A drag across the plot: the range is shaded, and the actions that use it light up."""
        try:
            ends = _pair(low, high)
        except (TypeError, ValueError):
            self._refused(
                f"a range is two numbers and {low!r} to {high!r} is not one · drag across the "
                "plot, or give the two ends"
            )
            return
        before = self._snapshot()
        self._selection = ends
        self._remember(before)
        self._notify("plot", "history")

    def clear_selection(self) -> None:
        """Escape, or *Clear*."""
        if self._selection is None:
            return
        before = self._snapshot()
        self._selection = None
        self._remember(before)
        self._notify("plot", "history")

    def zoom(self) -> None:
        """Redraw over the selection only, with the same number of bins; the selection clears."""
        ends = self._selection
        if ends is None or self.viewer is None or not self._expression:
            self._refused(NO_SELECTION if ends is None else NO_EXPRESSION)
            return
        bars = self.plot_data.bars
        if not bars:
            self._refused(self.plot_data.message or NO_ZOOM_2D)
            return
        before = self._snapshot()
        self._bins, self._low, self._high = len(bars[-1].edges) - 1, ends[0], ends[1]
        self._selection = None
        self._remember(before)
        self._notify("plot", "history")

    # -- the selection (cuts) --------------------------------------------------------------

    def try_cut(self, text: str) -> CutCheck:
        """Try a cut as it is typed: it becomes the scratch when it reads, and the plot and
        the rows redraw under it; a cut that does not read leaves the selection as it was."""
        viewer = self.viewer
        if viewer is None:
            return self._check_refused(NO_FILE)
        try:
            passed, total = counted(viewer, str(text))
        except _MISTAKES as why:
            self._say(str(why))
            return CutCheck(ok=False, total=viewer.entries, message=str(why))
        viewer.scratch = str(text)
        self._notify("plot", "cuts", "rows", "status")
        return CutCheck(ok=True, passed=passed, total=total)

    def keep(self, name: str | None = None) -> str | None:
        """Keep the scratch as a named cut (``cut 1``, ``cut 2`` … when unnamed); its name."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        if not viewer.scratch.strip():
            self._say(NOTHING_TO_KEEP)
            return None
        chosen = str(name or "").strip() or self._next_name(viewer)
        return self._added(viewer, chosen, viewer.scratch)

    def _next_name(self, viewer: Any) -> str:
        """``cut 1``, ``cut 2`` …: the first number no kept cut has taken, so that a rename
        never collides with a name this gave."""
        taken = {one.name for one in viewer.cuts}
        found = len(taken) + 1
        while f"cut {found}" in taken:
            found += 1
        return f"cut {found}"

    def _added(self, viewer: Any, name: str, expression: str,
               before: _Snapshot | None = None) -> str:  # fmt: skip
        """Keep one cut, snapshotting first: what a cut list is before is what undo goes back to.

        A gesture whose snapshot has already been taken hands it in, because what undo must put
        back is what was there when the gesture began - the dragged range included, for a range
        that became a cut.
        """
        held = self._snapshot() if before is None else before
        viewer.add_cut(name, expression)
        self._remember(held)
        self._notify("cuts", "plot", "rows", "status", "macro", "history")
        return name

    def cut_to_selection(self, name: str | None = None) -> str | None:
        """*Cut to this range*: keep ``low <= x && x < high`` of the plotted expression, named
        after it (``m range``) unless named; the selection clears."""
        if self.viewer is None:
            self._say(NO_FILE)
            return None
        if not self._expression:
            self._say(NO_EXPRESSION)
            return None
        if self._selection is None:
            self._say(NO_SELECTION)
            return None
        chosen = str(name or "").strip() or f"{self._expression} range"
        kept = cut_text(self._expression, *self._selection)
        before = self._snapshot()
        self._selection = None  # the range has become a cut, so it is no longer a drag
        return self._added(self.viewer, chosen, kept, before)

    def switch(self, name: str, on: bool) -> None:
        """A cut row's switch."""
        self._edit(lambda viewer: viewer.enable(str(name), bool(on)))

    def edit_cut(self, name: str, expression: str | None = None,
                 new_name: str | None = None) -> None:
        """Change a kept cut's expression or name where it stands."""
        self._edit(lambda viewer: self._edited(viewer, name, expression, new_name))

    def _edited(self, viewer: Any, name: str, expression: str | None,
                new_name: str | None) -> None:
        """Change one cut in place: its place in the flow is the cut's own, so a rename must
        not move it, and an expression that does not read is refused before it replaces one."""
        held = self._kept(viewer, name)
        wanted = held.name if new_name is None else str(new_name).strip() or held.name
        if wanted != held.name and any(one.name == wanted for one in viewer.cuts):
            raise UnsupportedFeatureError(
                f"a cut called {wanted!r} is already kept, so renaming {name!r} to it would make "
                "two cuts of one name; choose another name"
            )
        if expression is not None:
            viewer.scratch = str(expression)
            counted(viewer)
            viewer.scratch = ""
        held.name = wanted
        held.expression = held.expression if expression is None else str(expression)

    def _kept(self, viewer: Any, name: str) -> Any:
        """The kept cut called ``name``, refused in a sentence naming the ones that are."""
        for one in viewer.cuts:
            if one.name == str(name):
                return one
        raise UnsupportedFeatureError(
            f"no cut called {name!r} is kept; the cuts kept are "
            f"{', '.join(repr(one.name) for one in viewer.cuts) or 'none yet'}"
        )

    def remove_cut(self, name: str) -> None:
        """Remove a kept cut."""
        self._edit(lambda viewer: viewer.remove(str(name)))

    def move_cut(self, name: str, index: int) -> None:
        """Move a kept cut to ``index`` in the order the flow reads in."""
        self._edit(lambda viewer: viewer.move(str(name), self._place(viewer, index)))

    def _place(self, viewer: Any, index: Any) -> int:
        """Where a moved cut lands: inside the list, so that a drop past the end is the end."""
        return max(0, min(int(index), len(viewer.cuts) - 1))

    def _edit(self, action: Callable[[Any], None]) -> None:
        """One change to the cut list, snapshotting before it and answering a refusal with a
        sentence: a typo in a cut must not be a dialog the window cannot dismiss."""
        viewer = self.viewer
        if viewer is None:
            self._refused(NO_FILE)
            return
        before = self._snapshot()
        try:
            action(viewer)
        except _MISTAKES as why:
            self._restore(before)
            self._refused(str(why))
            return
        self._remember(before)
        self._notify("cuts", "plot", "rows", "status", "macro", "history")

    def cut_rows(self) -> list[CutRow]:
        """The kept cuts as the list shows them."""
        viewer = self.viewer
        if viewer is None:
            return []
        total = int(viewer.entries)
        above, rows = "", []
        for cut in viewer.cuts:
            given = self._counted(viewer, above)
            would = self._counted(viewer, join([above, cut.expression]))
            rows.append(CutRow(cut.name, cut.expression, cut.enabled, would,
                               would / given if given else 0.0,
                               would / total if total else 0.0))
            if cut.enabled:
                above = join([above, cut.expression])
        return rows

    def _counted(self, viewer: Any, selection: str) -> int:
        """How many entries one selection keeps, zero when it cannot be counted at all: a cut
        list is drawn from what each cut does, and a cut that does not read keeps nothing."""
        try:
            return counted(viewer, selection)[0]
        except _MISTAKES:
            return 0

    def check(self) -> CutCheck:
        """What the live selection keeps, for the status bar."""
        viewer = self.viewer
        if viewer is None:
            return self._check_refused(NO_FILE)
        try:
            passed, total = counted(viewer)
        except _MISTAKES as why:
            return CutCheck(ok=False, total=viewer.entries, message=str(why))
        return CutCheck(ok=True, passed=passed, total=total)

    def n_minus_one(self, name: str) -> PlotData:
        """The plotted expression under every enabled cut but ``name``, the region ``name``
        keeps shaded - what that one cut does."""
        if self.viewer is None:
            return self._empty(NO_FILE)
        if not self._expression:
            return self._empty(NO_EXPRESSION)
        try:
            drawn = self.viewer.n_minus_one(
                str(name), self._expression, bins=self._bins, low=self._low,
                high=self._high, record=False,
            )
            bands = self._kept_range(name)
        except _MISTAKES as why:
            return self._empty(str(why))
        return PlotData(
            title=self._expression, x_label=self._expression, bars=self._bars_of(drawn),
            bands=bands, log_y=self._log_y, entries=int(drawn.selected),
        )

    def _kept_range(self, name: str) -> tuple[Band, ...]:
        """The range a kept cut keeps, shaded when it is spelled as one and nothing otherwise."""
        ends = range_of(self._expression, self._kept(self.viewer, name).expression)
        return () if ends is None else (Band(ends[0], ends[1], "window"),)

    # -- studies ---------------------------------------------------------------------------

    def fit(self, model: str) -> StudyResult:
        """*Fit*: ``model`` is a menu label or a ROOT formula; the range is the selection, else
        the axis. Recorded."""
        return self._studied(lambda: self._fitted(model))

    def _fitted(self, model: str) -> StudyResult:
        """The peak fit itself, refused in a sentence when there is nothing to fit."""
        made = self._needs_plot().fit(
            self._expression, model_of(model), option=FIT_OPTION, fit_range=self._selection,
            bins=self._bins, low=self._low, high=self._high,
        )
        summary = made.summary()
        ends = self._selection or (float(made.histogram.axes[0].low),
                                   float(made.histogram.axes[0].high))
        notes = tuple((one, number(summary[one])) for one in NAMED if one in summary)
        plot = PlotData(title=self._expression, x_label=self._expression,
                        bars=self._bars_of(made.histogram),
                        curves=(curve_of(made.function, ends, model_of(model)),),
                        log_y=self._log_y, entries=int(made.histogram.selected), notes=notes)
        return StudyResult(kind="fit", title=f"{model} of {self._expression}",
                           rows=fit_rows(summary), plot=plot)

    def sideband(self, model: str = "expo",
                 sidebands: tuple[tuple[float, float], ...] | None = None) -> StudyResult:
        """*Side band*: the window is the selection, refused in a sentence without one. Recorded."""
        return self._studied(lambda: self._sided(model, sidebands))

    def _sided(self, model: str, sidebands: tuple[tuple[float, float], ...] | None) -> StudyResult:
        """The side-band study itself: the background fitted outside the window, read off it."""
        window = self._window()
        made = self._needs_plot().sideband(
            self._expression, window, model_of(model),
            sidebands=None if sidebands is None else [tuple(one) for one in sidebands],
            bins=self._bins, low=self._low, high=self._high,
        )
        axis = made.histogram.axes[0]
        bands = (Band(window[0], window[1], "window"),
                 *side_bands(window, (float(axis.low), float(axis.high)), sidebands))
        notes = (("signal", number(made.signal)),)
        plot = PlotData(title=self._expression, x_label=self._expression,
                        bars=self._bars_of(made.histogram), bands=bands, log_y=self._log_y,
                        entries=int(made.histogram.selected), notes=notes)
        rows = (("observed", number(made.observed)), ("expected", number(made.expected)),
                ("signal", number(made.signal)), ("model", model_of(model)))
        return StudyResult(kind="sideband", title=f"side band of {self._expression}",
                           rows=rows, plot=plot)

    def subtract(self, target: str, model: str = "expo") -> StudyResult:
        """*Subtract*: ``target`` side-band subtracted in the selected window of the plotted
        expression. Recorded."""
        return self._studied(lambda: self._subtracted(target, model))

    def _subtracted(self, target: str, model: str) -> StudyResult:
        """The subtraction itself: the target in the window, less the background's own share."""
        window = self._window()
        made = self._needs_plot().subtract(
            str(target), self._expression, window, model=model_of(model),
            bins=self._bins, low=self._low, high=self._high,
        )
        plot = PlotData(title=f"{target} in the window less {made.scale:.3g} times the side bands",
                        x_label=str(target),
                        bars=(bars_of(made.histogram, "subtracted", str(target)),),
                        log_y=self._log_y, notes=(("scale", number(made.scale)),))
        rows = (("target", str(target)), ("scale", number(made.scale)),
                ("window entries", number(float(made.signal_region.sum()))),
                ("side-band entries", number(float(made.sideband_region.sum()))))
        return StudyResult(kind="subtract", title=f"{target} with the background taken off",
                           rows=rows, plot=plot)

    def _window(self) -> tuple[float, float]:
        """The window a side-band study reads, refused in a sentence when nothing is dragged."""
        if self._selection is None:
            raise UnsupportedFeatureError(NO_SELECTION)
        return self._selection

    def _needs_plot(self) -> Any:
        """The viewer, refused in a sentence when nothing is drawn."""
        if not self._expression:
            raise UnsupportedFeatureError(NO_EXPRESSION)
        return self.viewer

    def _studied(self, make: Callable[[], StudyResult]) -> StudyResult:
        """One study: refused in a sentence, or made, recorded as a step and drawn over the bars."""
        if self.viewer is None:
            return self._study_refused(NO_FILE)
        before = self._snapshot()
        try:
            result = make()
        except _MISTAKES as why:
            self._restore(before)
            return self._study_refused(str(why))
        self._remember(before)
        self._study, self._overlaid = result, self._expression
        self._notify("plot", "study", "macro", "steps", "history")
        return result

    def compare(self, columns: list[str] | None = None) -> StudyResult:
        """*Compare*: every numeric branch (or ``columns``) before and after the selection,
        most changed first, as small plots."""
        viewer = self.viewer
        if viewer is None:
            return self._study_refused(NO_FILE)
        try:
            found = viewer.compare(columns)
        except _MISTAKES as why:
            return self._study_refused(str(why))
        if not found:
            return self._study_refused(NO_NUMERIC)
        made = self._compared(found)
        self._study, self._overlaid = made, self._expression
        self._notify("study")
        return made

    def _compared(self, found: dict[str, Any]) -> StudyResult:
        """A comparison as the study panel shows it: one row and one small plot per branch.

        A comparison records nothing - it is every branch looked at rather than one gesture
        pressed - but it is what the study panel is showing, so the panel reads it back from
        :attr:`study` like the three studies that do record.
        """
        picked = list(found.items())[:MAX_PANELS]
        return StudyResult(
            kind="compare",
            title="before and after the selection",
            rows=tuple((name, number(one.distance)) for name, one in picked),
            panels=tuple(comparison_plot(name, one, self._log_y) for name, one in picked),
        )

    # -- rows, the macro, the session ------------------------------------------------------

    def rows(self, start: int = 0, count: int = 100) -> RowsPage:
        """A page of the entries that pass, numbered among the passing ones."""
        viewer = self.viewer
        if viewer is None:
            return RowsPage(columns=(), rows=(), start=0, passing=0)
        columns = tuple(one.name for one in viewer.columns())
        held = viewer.page(0, None, list(columns))
        passing = len(next(iter(held.values()), ()))
        begin = max(0, int(start))
        stop = min(begin + max(0, int(count)), passing)
        return RowsPage(
            columns=columns,
            rows=tuple(tuple(cell(held[name][at]) for name in columns)
                       for at in range(begin, stop)),
            start=begin,
            passing=passing,
        )

    def macro(self, stem: str = "analysis") -> str:
        """The session as the ``.C`` text an export would write, the ROOT macro tab."""
        viewer = self.viewer
        if viewer is None:
            return ""
        try:
            return macro_text(viewer.session, str(stem))
        except UnsupportedFeatureError as why:
            self._say(str(why))
            return ""

    def steps(self) -> list[str]:
        """One line per recorded step, in order, as the Steps tab lists them."""
        viewer = self.viewer
        return [] if viewer is None else [step_line(one) for one in viewer.session.steps]

    def remove_step(self, index: int) -> None:
        """Forget a recorded step: the macro no longer replays it."""
        viewer = self.viewer
        if viewer is None:
            self._refused(NO_FILE)
            return
        before = self._snapshot()
        try:
            del viewer.session.steps[int(index)]
        except (IndexError, ValueError):
            self._restore(before)
            self._refused(
                f"there is no step {index} · the session holds "
                f"{count(len(viewer.session.steps))} steps, numbered from nought"
            )
            return
        self._remember(before)
        self._notify("steps", "macro", "history")

    def export_macro(self, path: Any) -> str | None:
        """Write the macro to ``path``; what was written, said in ``messages`` too."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        try:
            written = viewer.export_c(pathlib.Path(str(path)))
        except _MISTAKES as why:
            self._say(_sentence(why, "written"))
            return None
        self._say(f"wrote the macro to {written}")
        return str(written)

    def save_pass(self, path: Any) -> str | None:
        """Write the entries that pass to ``path`` as a tree; recorded."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        before = self._snapshot()
        try:
            written = viewer.save_pass(str(path))
        except _MISTAKES as why:
            self._restore(before)
            self._say(_sentence(why, "written"))
            return None
        self._remember(before)
        self._say(f"wrote the pass to {written}")
        self._notify("steps", "macro", "history")
        return str(written)

    def save_session(self, path: Any) -> str | None:
        """Save the session as JSON."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        try:
            written = viewer.save_session(str(path))
        except _MISTAKES as why:
            self._say(_sentence(why, "written"))
            return None
        self._say(f"wrote the session to {written}")
        return str(written)

    def open_session(self, path: Any) -> None:
        """Reopen a saved session: its file, its tree, its cuts and its steps."""
        try:
            viewer = TTreeViewer.open_session(path)
            item = self.explorer.open(viewer.session.file)
        except _MISTAKES as why:
            self._refused(_sentence(why))
            return
        self._viewers[f"{item.key}:{viewer.session.tree}"] = viewer
        self._current = f"{item.key}:{viewer.session.tree}"
        self._forget_view()
        self._undo.clear()
        self._redo.clear()
        self._notify("files", "plot", "cuts", "rows", "status", "macro", "steps", "history")

    # -- history and the status line -------------------------------------------------------

    def undo(self) -> None:
        """Undo the last gesture that changed the cuts, the steps or the plot."""
        if not self._undo:
            self._refused(NOTHING_UNDONE)
            return
        here = self._snapshot()
        self._restore(self._undo.pop())
        self._redo.append(here)
        self._notify("plot", "cuts", "rows", "status", "macro", "steps", "history")

    def redo(self) -> None:
        """Redo what ``undo`` undid."""
        if not self._redo:
            self._refused(NOTHING_REDONE)
            return
        here = self._snapshot()
        self._restore(self._redo.pop())
        self._undo.append(here)
        self._notify("plot", "cuts", "rows", "status", "macro", "steps", "history")

    @property
    def can_undo(self) -> bool:
        """Whether a gesture is there to undo."""
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        """Whether an undone gesture is there to redo."""
        return bool(self._redo)

    def status(self) -> str:
        """The status bar: file · tree · entries · how many pass (share) · the live cut."""
        viewer = self.viewer
        if viewer is None or self._current is None:
            return NO_FILE
        file_key, _, tree = self._current.partition(":")
        shown = next((one.name for one in self.explorer.roots() if one.key == file_key), file_key)
        check = self.check()
        said = (f"{shown} · {tree} · {count(viewer.entries)} entries · "
                f"{count(check.passed)} pass ({check.fraction:.1%})")
        return f"{said} · cut {viewer.cut}" if viewer.cut else said

    # -- the private machinery every gesture shares ----------------------------------------

    def _choose(self, key: str) -> tuple[Topic, ...]:
        """Make a tree current and forget what was shown of the last one: the plot, the
        selection and the history all belong to the tree they were made on."""
        if key == self._current:
            return ()
        self._current = key
        self._forget_view()
        self._undo.clear()
        self._redo.clear()
        return ("plot", "cuts", "rows", "macro", "steps", "history")

    def _forget_view(self) -> None:
        """Clear the plot's own state: what was drawn, how it was binned, and what was studied."""
        self._expression, self._bins, self._low, self._high = "", None, None, None
        self._log_y, self._selection = False, None
        self._shown, self._study, self._overlaid = None, None, ""

    def _stored(self, item: Item) -> None:
        """Show a histogram or a graph as the file stores it, with nothing cut and nothing
        fitted."""
        held = self.explorer.object(item.key)
        if item.kind == "graph":
            self._shown = PlotData(title=item.name, x_label=item.name,
                                   curves=(graph_curve(held, item.name),),
                                   log_y=self._log_y, entries=len(held))
            return
        self._shown = PlotData(title=item.detail, x_label=held.axes[0].label,
                               bars=(bars_of(held, "data", item.name),), log_y=self._log_y,
                               entries=int(held.entries))

    def _snapshot(self) -> _Snapshot:
        """What the workbench holds now, as the plain data undo puts back."""
        viewer = self.viewer
        return _Snapshot(
            current=self._current,
            session="" if viewer is None else viewer.session.to_json(),
            scratch="" if viewer is None else viewer.scratch,
            expression=self._expression, bins=self._bins, low=self._low, high=self._high,
            log_y=self._log_y, selection=self._selection,
        )

    def _restore(self, snapshot: _Snapshot) -> None:
        """Put one snapshot back: the session, the scratch, and what was drawn."""
        self._current = snapshot.current
        viewer = None if snapshot.current is None else self._viewers.get(snapshot.current)
        if viewer is not None:
            viewer.session = Session.from_json(snapshot.session)
            viewer.cuts = viewer.session.cuts
            viewer.scratch = snapshot.scratch
        self._expression, self._bins = snapshot.expression, snapshot.bins
        self._low, self._high = snapshot.low, snapshot.high
        self._log_y, self._selection = snapshot.log_y, snapshot.selection
        self._shown, self._study, self._overlaid = None, None, ""

    def _remember(self, before: _Snapshot) -> None:
        """Keep what a gesture changed from, and drop any redo it made obsolete."""
        self._undo.append(before)
        del self._undo[:-HISTORY]
        self._redo.clear()

    def _notify(self, *topics: Topic) -> None:
        """Tell every listener what changed, each topic once per gesture."""
        for topic in dict.fromkeys(topics):
            for listener in self.listeners:
                listener(topic)

    def _say(self, sentence: str) -> None:
        """Add a sentence to Messages, which is where every refusal and every export ends up."""
        self.messages.append(sentence)
        self._notify("messages")

    def say(self, sentence: str) -> None:
        """Put one sentence in Messages, for a refusal the workbench never saw.

        A face refuses things too - a window dropped something that is not a file - and Messages
        is where a reader looks for what happened. The sentence arrives by the same topic every
        other message does, so a panel of Messages stays one panel.
        """
        self._say(str(sentence))

    def _refused(self, sentence: str) -> None:
        """Say why a gesture did nothing, and hand back nothing: the path-returning gestures."""
        self._say(sentence)

    def _empty(self, sentence: str) -> PlotData:
        """An empty plot saying why, and the same sentence in Messages."""
        self._say(sentence)
        return PlotData(message=sentence)

    def _check_refused(self, sentence: str) -> CutCheck:
        """A cut that could not be counted at all, saying why in its own sentence."""
        self._say(sentence)
        return CutCheck(ok=False, message=sentence)

    def _study_refused(self, sentence: str) -> StudyResult:
        """A study that could not be made, saying why instead of drawing something wrong."""
        self._say(sentence)
        return StudyResult(kind="none", message=sentence)
