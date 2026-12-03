"""The function explorer: every function of the table fitted already, as a tile, and the one kept.

This is ROOT's Fit panel turned inside out, and it is what stands under the cut cards where the
first window had a menu of six names. Instead of choosing a function and then finding out what it
does, the reader is shown every function as a small picture of *this* data with that function's
fit over it, its plain name and its chi-square per degree of freedom: the cheapest way to know
which shape describes the bins is to look at all of them at once. A function that cannot be
trusted is greyed with *does not fit* and says why in its tooltip - never a number - and the best
of the rest carries a star.

Nothing is recorded by looking: the tiles are :meth:`~.workbench.Workbench.explore`'s answers and
are thrown away when the regions, the cuts or the expression move on. Keeping one is a click, and
a kept fit is the workbench's own recorded step with its curve, its pulls and its numbers; the
card under the tiles is where those numbers are read, and it is where *Subtract* and *Compare*
report too, because a reader compares what one study said with what the next did and should not
look in three places to do it.

Two things here are the mouse rather than a menu. Hovering a tile lays its curve dashed over the
pad, and leaving takes it away, so that a shape can be tried without being kept. A click on the
data opens a short menu at the pointer: a peak fitted where it was clicked, and the same peak
marked as a region - the one gesture a side-band study is made of.

The tiles arrive one per turn of the event loop. The fits themselves are one workbench call, but
painting nine thumbnails in the moment a cut is switched off is what makes a window feel dead, so
each tile is made - picture and all - on a turn of its own.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from ..bench import functions
from ..bench.plotdata import PlotData
from ..bench.theme import PAPER
from ..bench.workbench import StudyResult, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from ..workbench import numeric
from .plot import PlotWidget, thumbnail

__all__ = ["CARD_HINT", "COLUMNS", "Comparison", "DEBOUNCE", "Explorer", "HERE", "MARKED",
           "NO_TARGET", "NO_TILES", "NO_WINDOW", "TILE", "name_of", "score_of", "tipped"]

#: The size of a tile's picture - the note's own - and how many tiles stand in a row.
TILE = (96, 44)
COLUMNS = 3

#: How long the explorer waits after the plot changes before fitting everything again: a burst
#: of workbench calls is one refit, and a drag that ends is one more.
DEBOUNCE = 150

#: What a click on the data offers, in the note's words: a peak fitted where it was clicked, the
#: same peak marked as a region, and a smooth function fitted to everything shown.
HERE, EVERYWHERE, MARKED = " peak here", "through everything shown", "Mark this peak as a region"

#: What the card says a kept fit's numbers are, and how a poor chi-square is owned up to.
HEADINGS = ("what", "value")
POOR = "a poor description of these bins"

#: What a study that needs a window says when the regions give it none, in the words of what to
#: do about it: the line has no dragged range any more - a drag across the pad marks a region.
NO_WINDOW = (
    "there is no window to read · drag two regions across the pad: the gap between them is the "
    "signal window and the regions either side are its background"
)

#: What *Subtract* says when there is no numeric branch to take side bands from.
NO_TARGET = "there is no branch to subtract · open a tree with numeric columns first"

#: What *Fit* says when the tiles have not been fitted yet - a fit is asked for before the
#: explorer has had a turn of the event loop to fit anything.
NO_TILES = (
    "nothing has been fitted yet · wait a moment for the tiles under this line, then a click on "
    "one of them keeps its fit"
)

#: What a smooth function is until a reader keeps another one: the shape every falling
#: background under a peak is described by first.
SMOOTH = "expo"

#: What the card says before anything is kept and after a kept fit is removed.
CARD_HINT = "click a tile to keep that fit · its curve, its pulls and its numbers follow"


def name_of(attempt: Any, best: bool) -> str:
    """A tile's label: the function's plain name, and a star on the best description."""
    return f"\u2605 {attempt.name}" if best else str(attempt.name)


def score_of(attempt: Any) -> str:
    """A tile's second line: its chi-square per degree of freedom, or that it does not fit.

    A refused fit shows no numbers anywhere, so the tile says the one thing that is true of it
    and the reason is its tooltip - a reader who is shown a chi-square is entitled to trust it.
    """
    if not attempt.ok:
        return "does not fit"
    return f"\u03c7\u00b2/ndf {attempt.chi2:,.0f} / {attempt.ndf}"


def tipped(attempt: Any) -> str:
    """A tile's tooltip: the line of ROOT that would make the same fit, or why there is none."""
    return attempt.reason if not attempt.ok else f'h->Fit("{attempt.formula}")'


def _poor(result: StudyResult) -> bool:
    """Whether a kept fit is a bad description of its bins, at ROOT's own threshold of three."""
    return dict(result.summary).get("chi2/ndf", 0.0) > 3.0


def _tile_class() -> Any:
    """One tile's ``QWidget``, built the first time an explorer is made."""
    core, _gui, widgets = qt_modules()

    class Tile(widgets.QWidget):  # type: ignore[misc, name-defined]
        """One function fitted: its picture, its name and its chi-square per degree of freedom."""

        def __init__(self, owner: Any, attempt: Any, best: bool) -> None:
            super().__init__()
            self.setObjectName("tile")
            self.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            self.owner = owner
            self.attempt = attempt
            self.picture = self._picture(widgets, owner, attempt)
            self.name = self._line(widgets, "crumb", name_of(attempt, best))
            self.fit = self._line(widgets, "dim", score_of(attempt))
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(2, 2, 2, 3)
            down.setSpacing(1)
            for made in (self.picture, self.name, self.fit):
                down.addWidget(made)
            self.setToolTip(tipped(attempt))
            self.setCursor(core.Qt.CursorShape.PointingHandCursor)
            self.setEnabled(bool(attempt.ok))  # a refused fit is greyed, and says why above

        def _picture(self, widgets: Any, owner: Any, attempt: Any) -> Any:
            """The thumbnail of the bars with this function's own fit over them."""
            made = widgets.QLabel()
            made.setPixmap(owner.painted(attempt))
            made.setFixedSize(*TILE)
            return made

        def _line(self, widgets: Any, kind: str, text: str) -> Any:
            """One line under the picture: the name, or the number."""
            made = widgets.QLabel(text)
            made.setObjectName(kind)
            made.setWordWrap(True)
            return made

        def mousePressEvent(self, event: Any) -> None:
            """A click keeps this fit - a refused one keeps nothing and says why."""
            if event.button() == core.Qt.MouseButton.LeftButton:
                self.owner.kept(self.attempt)
                return
            super().mousePressEvent(event)

        def enterEvent(self, _event: Any) -> None:
            """The mouse is on the tile: its curve, dashed, over the picture the pad holds."""
            self.owner.previewed(self.attempt)

        def leaveEvent(self, _event: Any) -> None:
            """The mouse has left: the preview goes and the workbench's own picture comes back."""
            self.owner.unpreviewed()

    return Tile


def _explorer_class() -> Any:
    """The explorer's ``QWidget``, built the first time an inspector is made."""
    core, _gui, widgets = qt_modules()

    class Explorer(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The stand menu, a tile per function, and the card a kept study is read from."""

        def __init__(self, workbench: Workbench, show_plot: Any, picture: Any) -> None:
            super().__init__()
            self.setObjectName("explorer")
            self.workbench = workbench
            #: What to do with a plot the workbench never booked: a preview, and putting the
            #: workbench's own picture back when the preview is over.
            self.show_plot = show_plot
            #: What the pad is showing now, asked for rather than read again: a preview is laid
            #: over the picture that is on the screen, and reading it afresh is a pass over the
            #: tree for every pixel the mouse crosses.
            self.picture = picture
            self._core = core
            #: One tile per function, in the order the tiles were made.
            self.tiles: list[Any] = []
            #: The menu a click on the data opened, kept while it is on the screen.
            self.menu: Any = None
            #: What *Compare* means: the window puts its grid where the drawer was.
            self.on_compare: list[Callable[[StudyResult], Any]] = []
            self._attempts: tuple[Any, ...] = ()
            self._best: Any = None
            self._pending: list[Any] = []
            #: The smooth function fitted last, which is the background *Fit the background in
            #: them* fits over the regions: an exponential until a reader has kept another.
            self._smooth = SMOOTH
            self.stand = self._stands(widgets)
            self.grid, self.area = self._grid(widgets)
            self.card, self.card_parts = self._card(widgets)
            self.timer = self._timer(core, DEBOUNCE, self._fitted)
            self.painter = self._timer(core, 0, self._one)
            self._lay_out(widgets)
            self.stand.currentIndexChanged.connect(self._chosen_stand)

        # -- what the explorer is made of ---------------------------------------------------

        def _stands(self, widgets: Any) -> Any:
            """What a peak stands on: nothing, a line, an exponential or a parabola."""
            made = widgets.QComboBox()
            made.setObjectName("stand")
            made.setAccessibleName("A peak stands on")
            made.setToolTip("what a peak's tile adds beneath the peak: a peak fitted alone "
                            "answers with a width that is the background's")
            for stand in functions.STANDS:
                made.addItem(stand.plain)
                made.setItemData(made.count() - 1, functions.formula(functions.FUNCTIONS[0],
                                                                     stand),
                                 core.Qt.ItemDataRole.ToolTipRole)  # fmt: skip
            made.setCurrentText(functions.DEFAULT_STAND)
            return made

        def _grid(self, widgets: Any) -> tuple[Any, Any]:
            """The three-across grid the tiles stand in, inside a widget a layout can carry."""
            area = widgets.QWidget()
            area.setObjectName("tiles")
            made = widgets.QGridLayout(area)
            made.setContentsMargins(0, 0, 0, 0)
            made.setSpacing(4)
            return made, area

        def _card(self, widgets: Any) -> tuple[Any, dict[str, Any]]:
            """The card a kept study is read from: its title, its rows, its sentence, Remove."""
            card = widgets.QWidget()
            card.setObjectName("card")
            card.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            parts: dict[str, Any] = {
                "title": self._line(widgets, "crumb"),
                "message": self._line(widgets, "dim"),
                "hint": self._line(widgets, "dim", CARD_HINT),
                "rows": self._table(widgets),
            }
            parts["remove"] = self._remove(widgets)
            down = widgets.QVBoxLayout(card)
            down.setContentsMargins(8, 6, 8, 6)
            down.setSpacing(4)
            across = widgets.QHBoxLayout()
            across.addWidget(parts["title"], 1)
            across.addWidget(parts["remove"])
            down.addLayout(across)
            down.addWidget(parts["rows"])
            down.addWidget(parts["message"])
            down.addWidget(parts["hint"])
            return card, parts

        def _line(self, widgets: Any, kind: str, text: str = "") -> Any:
            """One line of text in the card, in the face that suits what it says."""
            made = widgets.QLabel(text)
            made.setObjectName(kind)
            made.setWordWrap(True)
            return made

        def _table(self, widgets: Any) -> Any:
            """The rows of a study: what the number is on the left, the number on the right.

            The value's column takes what is left of the card, because a side-band estimate is a
            sentence of four numbers and half a card is not room for it.
            """
            made = widgets.QTableWidget(0, len(HEADINGS))
            made.setHorizontalHeaderLabels(list(HEADINGS))
            made.verticalHeader().setVisible(False)
            made.setWordWrap(True)
            made.setEditTriggers(widgets.QAbstractItemView.EditTrigger.NoEditTriggers)
            made.setColumnWidth(0, NAME_WIDTH)
            made.horizontalHeader().setStretchLastSection(True)
            made.setMaximumHeight(CARD_ROWS)
            return made

        def _remove(self, widgets: Any) -> Any:
            """*Remove*: the kept fit goes, and with it its curve, its pulls and its numbers."""
            made = widgets.QPushButton("Remove")
            made.setAccessibleName("Remove the kept fit")
            made.setToolTip("take the kept fit off the pad and out of the macro, leaving the "
                            "bins as they were")
            made.clicked.connect(lambda *_args: self.removed())
            return made

        def _timer(self, core: Any, interval: int, slot: Any) -> Any:
            """One of the explorer's two clocks: the wait after a change, and the next tile."""
            made = core.QTimer(self)
            made.setSingleShot(True)
            made.setInterval(interval)
            made.timeout.connect(slot)
            return made

        def _lay_out(self, widgets: Any) -> None:
            """A peak stands on …, then the tiles, then the card of whatever was kept."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(0, 0, 0, 0)
            down.setSpacing(6)
            across = widgets.QHBoxLayout()
            label = widgets.QLabel("A peak stands on")
            label.setObjectName("dim")
            label.setBuddy(self.stand)
            across.addWidget(label)
            across.addWidget(self.stand, 1)
            down.addLayout(across)
            down.addWidget(self.area)
            down.addWidget(self.card)
            self.card.setVisible(False)

        # -- fitting everything, one tile per turn of the loop ------------------------------

        def refresh(self) -> None:
            """Fit everything again after the plot moved, and put the kept study's card back.

            Debounced, because one gesture is often several workbench calls - marking two regions
            is two - and nine fits per call is nine fits for one gesture. A drag refits when it
            ends and not while it is in progress, since the pad reports a region when the button
            is let go.
            """
            self.cleared()
            self.showing(self.workbench.study)
            self.timer.start()

        def _fitted(self) -> None:
            """Ask the workbench for every function fitted, then make a tile per turn.

            The tiles the last set left are taken away first: a second fit queued while the
            first was being made would otherwise leave two tiles standing for one function.
            """
            self.cleared()
            with qtapp.busy():
                self._attempts = tuple(self.workbench.explore(self.stand.currentText()))
            self._best = self._the_best()
            self._pending = list(self._attempts)
            self._one()

        def _the_best(self) -> Any:
            """The fitted tile with the smallest chi-square per degree of freedom, if any."""
            fitted = [one for one in self._attempts if one.ok]
            return min(fitted, key=self._score, default=None)

        @staticmethod
        def _score(attempt: Any) -> float:
            """A tile's chi-square per degree of freedom, which is how the tiles are ranked."""
            return float(attempt.chi2 / attempt.ndf) if attempt.ndf else float("inf")

        def _one(self) -> None:
            """Make the next tile, and ask the loop for another turn if any are left."""
            if not self._pending:
                return
            attempt = self._pending.pop(0)
            self._added(Tile(self, attempt, attempt is self._best))
            if self._pending:
                self.painter.start()
            else:
                self.painter.stop()

        def _added(self, tile: Any) -> None:
            """Put one tile in the grid, at the foot of what is already there."""
            at = len(self.tiles)
            self.grid.addWidget(tile, at // COLUMNS, at % COLUMNS)
            self.tiles.append(tile)

        def cleared(self) -> None:
            """Take every tile away: they belong to the picture they were fitted to."""
            for tile in self.tiles:
                self.grid.removeWidget(tile)
                tile.setParent(None)
                tile.deleteLater()
            self.tiles, self._pending = [], []

        def pending(self) -> int:
            """How many tiles are still to be made: what a test counts down."""
            return len(self._pending)

        def attempts(self) -> tuple[Any, ...]:
            """What the workbench answered the last time everything was fitted."""
            return self._attempts

        def _chosen_stand(self, *_args: Any) -> None:
            """Another background under a peak: everything is fitted again with it there."""
            self.timer.start()

        # -- the tiles' pictures and the preview -------------------------------------------

        def painted(self, attempt: Any) -> Any:
            """A tile's picture: a thumbnail of the bars with that function's fit over them."""
            held = self.picture()
            curves = () if attempt.curve is None else (attempt.curve,)
            data = PlotData(bars=held.bars, curves=curves, entries=held.entries)
            return qt_modules()[1].QPixmap.fromImage(thumbnail(data, *TILE))

        def previewed(self, attempt: Any) -> None:
            """A tile under the mouse: its curve dashed over the picture the pad is showing."""
            if attempt.curve is None:
                return
            held = self.picture()
            self.show_plot(replace(held, curves=(*held.curves, attempt.curve)))

        def unpreviewed(self) -> None:
            """The mouse has left the tiles: the workbench's own picture comes back."""
            self.show_plot(self.picture())

        # -- keeping one ------------------------------------------------------------------

        def kept(self, attempt: Any) -> StudyResult:
            """A tile clicked: that fit is kept, or its reason says why there is none to keep."""
            if not attempt.ok:
                return self.shown(StudyResult(kind="none", message=attempt.reason))
            self._kept_smooth(attempt)
            with qtapp.busy():
                result = self.workbench.fit(attempt.formula)
            return self.shown(result)

        def fit_best(self) -> StudyResult:
            """*Fit*, at the keyboard: the best description of the bins, kept."""
            if self._best is None:
                return self.shown(StudyResult(kind="none", message=NO_TILES))
            return self.kept(self._best)

        def fit_in_regions(self) -> StudyResult:
            """*Fit the background in them*, from the region line: the smooth function last used,
            fitted to the bins inside the regions only so that the gaps can be read off it.

            An exponential until a reader has kept another smooth function, which is what the
            note asks for: the background under a peak falls, and a line asked to describe a
            falling background bends the peak to help it.
            """
            return self.fit_whole(self._smooth)

        def _kept_smooth(self, attempt: Any) -> None:
            """Remember which smooth function was kept last, since that is the background."""
            shape = functions.shape_of(attempt.formula)
            if shape is not None and shape.kind == "smooth":
                self._smooth = str(attempt.formula)

        def removed(self) -> None:
            """*Remove*: the kept fit goes off the pad and out of the macro, and nothing else."""
            viewer = self.workbench.viewer
            steps = [] if viewer is None else list(viewer.session.steps)
            if steps and str(steps[-1].kind) == "peak":
                self.workbench.remove_step(len(steps) - 1)
            with qtapp.busy():
                self.workbench.show(self.workbench.expression, record=False)

        # -- the click on the data --------------------------------------------------------

        def clicked(self, x: float, where: Any) -> Any:
            """A click on the data: the short menu of what can be fitted here, at the pointer."""
            self.menu = self.data_menu(x)
            if self.menu is not None:
                self.menu.popup(where)
            return self.menu

        def data_menu(self, x: float) -> Any:
            """The menu a click on the data opens, built without showing it so a test can press
            it: a peak fitted where the click landed, the whole-distribution shapes, and the
            same peak marked as a region."""
            menu = qt_modules()[2].QMenu(self)
            for shape in functions.FUNCTIONS:
                if shape.kind == "peak":
                    self._wired(menu, f"A {shape.plain}{HERE}",
                                lambda name=shape.root: self.fit_at(x, name))
            menu.addSeparator()
            for shape in functions.FUNCTIONS:
                if shape.kind == "smooth":
                    self._wired(menu, f"{shape.plain} {EVERYWHERE}",
                                lambda name=shape.root: self.fit_whole(name))
            menu.addSeparator()
            self._wired(menu, MARKED, lambda: self.workbench.mark_peak(x))
            return menu

        @staticmethod
        def _wired(menu: Any, label: str, slot: Any) -> Any:
            """One entry of the click menu, pointing at what pressing it does."""
            added = menu.addAction(label)
            added.triggered.connect(lambda *_args: slot())
            return added

        def fit_at(self, x: float, model: str) -> StudyResult:
            """*A Gaussian peak here*: a peak fitted in the window the click describes."""
            with qtapp.busy():
                result = self.workbench.fit_at(x, str(model))
            return self.shown(result)

        def fit_whole(self, model: str) -> StudyResult:
            """A shape of the whole distribution, fitted to everything the pad is showing."""
            with qtapp.busy():
                result = self.workbench.fit(str(model))
            return self.shown(result)

        # -- the two studies that are not a fit -------------------------------------------

        def sideband_here(self) -> StudyResult:
            """*Side band*: the background read off the bins outside the regions' window."""
            return self._studied(self.workbench.sideband, "expo")

        def subtract(self, target: str) -> StudyResult:
            """*Subtract*: ``target``'s side bands taken off the window the regions leave."""
            return self._studied(lambda: self.workbench.subtract(str(target)))

        def _studied(self, study: Any, *args: Any) -> StudyResult:
            """One study that reads a window: the window is the regions', and without one the
            card says what to drag."""
            if self._window() is None:
                return self.shown(StudyResult(kind="none", message=NO_WINDOW))
            with qtapp.busy():
                return self.shown(study(*args))

        def _window(self) -> tuple[float, float] | None:
            """Put the window a side band or a subtraction reads on the plot, as the regions.

            Two regions are two side bands and the gap between them is the signal window; one
            region is the window of a single drag, which is what the first window's range was.
            """
            held = self.workbench.regions
            ends = None
            if len(held) >= 2:
                ends = (held[0].high, held[1].low)
            elif held:
                ends = (held[0].low, held[0].high)
            if ends is None:
                return None
            with qtapp.busy():
                self.workbench.select(*ends)
            return ends

        def targets_menu(self) -> Any:
            """*Subtract*'s menu: one entry per numeric branch, each the target of the
            subtraction - the branch whose side bands are taken off this one."""
            viewer = self.workbench.viewer
            names = [] if viewer is None else numeric(viewer)
            menu = qt_modules()[2].QMenu(self)
            for name in names:
                self._wired(menu, str(name), lambda one=name: self.subtract(str(one)))
            self.menu = menu if names else None
            return self.menu

        def ask_subtract(self) -> Any:
            """*Subtract*, from the Study menu: the branch is chosen, then the study runs."""
            menu = self.targets_menu()
            if menu is None:
                self.shown(StudyResult(kind="none", message=NO_TARGET))
                return None
            menu.popup(self.mapToGlobal(self.rect().center()))
            return menu

        def compare_here(self) -> StudyResult:
            """*Compare*: every numeric branch before and after the selection, most changed
            first - its rows in the card, and its grid where the drawer was."""
            with qtapp.busy():
                result = self.workbench.compare()
            self.shown(result)
            for listener in self.on_compare:
                listener(result)
            return result

        # -- the card ---------------------------------------------------------------------

        def showing(self, result: StudyResult | None) -> None:
            """Show what the workbench has studied, or nothing at all when it has nothing."""
            if result is None or not (result.title or result.rows or result.message):
                self.card.setVisible(False)
                self.card_parts["hint"].setVisible(True)
                self.card_parts["rows"].setVisible(False)
                return
            self.shown(result)

        def shown(self, result: StudyResult) -> StudyResult:
            """One study's answer in the card: its title, its rows and its sentence.

            A refused study is the sentence alone - its rows are empty by construction, so a
            reader is never shown a number the workbench would not stand behind - and only a kept
            fit offers *Remove*, because a fit is the one study that is a recorded gesture with a
            curve and a macro step to take back.
            """
            parts = self.card_parts
            self.card.setVisible(True)
            parts["title"].setText(result.title)
            parts["message"].setText(result.message)
            parts["message"].setVisible(bool(result.message))
            parts["hint"].setVisible(not result.rows and not result.message)
            parts["remove"].setVisible(result.kind == "fit" and bool(result.rows))
            parts["rows"].setVisible(bool(result.rows))
            self._rowed(result)
            return result

        def _rowed(self, result: StudyResult) -> None:
            """The two columns of the card: what the number is, and the number.

            A chi-square per degree of freedom above ROOT's own threshold of three is written in
            the region colour with its sentence beside it, because a number a reader is shown
            without a warning is a number they will believe.
            """
            widgets = qt_modules()[2]
            table = self.card_parts["rows"]
            table.setRowCount(len(result.rows))
            poor = _poor(result)
            for at, (name, value) in enumerate(result.rows):
                for column, text in enumerate((name, value)):
                    table.setItem(at, column, widgets.QTableWidgetItem(str(text)))
                if poor and name == "chi2/ndf":
                    table.item(at, 1).setForeground(qt_modules()[1].QColor(PAPER["region"]))
                    table.item(at, 1).setToolTip(POOR)
            table.resizeRowsToContents()

    return Explorer


def _comparison_class() -> Any:
    """The comparison grid's ``QWidget``, built the first time a window is made."""
    core, _gui, widgets = qt_modules()

    class Comparison(widgets.QWidget):  # type: ignore[misc, name-defined]
        """Every numeric branch before and after the selection, as a grid of small pictures."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.setObjectName("comparison")
            self.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            self.workbench = workbench
            self._core = core
            #: What to do when *Close* is pressed: the window gives the drawer its place back.
            self.on_close: list[Callable[[], Any]] = []
            #: One small plot per compared branch, in the order the rows are listed.
            self.tiles: list[Any] = []
            self.title = widgets.QLabel()
            self.title.setObjectName("crumb")
            self.close_button = widgets.QPushButton("Close")
            self.close_button.setAccessibleName("Close the comparison")
            self.close_button.setToolTip("put the drawer back in the comparison's place")
            self.close_button.clicked.connect(lambda *_args: self.closed())
            self.grid = widgets.QWidget()
            self.area = widgets.QGridLayout(self.grid)
            self.held = widgets.QScrollArea()
            self.held.setWidgetResizable(True)
            self.held.setFrameShape(widgets.QFrame.Shape.NoFrame)
            self.held.setWidget(self.grid)
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(8, 6, 8, 6)
            across = widgets.QHBoxLayout()
            across.addWidget(self.title, 1)
            across.addWidget(self.close_button)
            down.addLayout(across)
            down.addWidget(self.held, 1)

        def show_result(self, result: StudyResult) -> None:
            """Fill the grid with one picture per compared branch, a click from being the pad's."""
            self.cleared()
            self.title.setText(result.title)
            for at, data in enumerate(result.panels):
                self._tile(at, data, result.rows[at][0] if at < len(result.rows) else "")

        def _tile(self, at: int, data: PlotData, branch: str) -> None:
            """One branch before and after the selection, titled by what changed it most."""
            made = PlotWidget()
            made.setMinimumSize(*COMPARED)
            made.data = data
            made.on_click.append(lambda _x, one=branch: self.shown(one))
            self.area.addWidget(made, at // COMPARED_COLUMNS, at % COMPARED_COLUMNS)
            self.tiles.append(made)

        def shown(self, branch: str) -> None:
            """A tile clicked: that branch becomes the plot in the middle of the window."""
            with qtapp.busy():
                self.workbench.show(branch)

        def cleared(self) -> None:
            """Take the last comparison's pictures away: they belong to that selection."""
            for tile in self.tiles:
                self.area.removeWidget(tile)
                tile.setParent(None)
                tile.deleteLater()
            self.tiles = []

        def closed(self) -> None:
            """*Close*: the grid goes and the window puts what it covered back."""
            for listener in self.on_close:
                listener()

    return Comparison


#: The size of one compared branch's picture, and how many stand in a row.
COMPARED, COMPARED_COLUMNS = (240, 170), 4

#: What the card's first column takes before the number beside it has the rest: the longest
#: name a study has is "Entries in the peak", and a column narrower than that wraps it.
NAME_WIDTH = 116

#: How many rows of a study's numbers the card shows before it scrolls, in pixels: a peak's
#: card is eight rows and a smooth function's six, and a card that scrolls a reader past the
#: number they kept the fit for is a card that hid it.
CARD_ROWS = 250

_TILE: list[Any] = []
_EXPLORER: list[Any] = []
_COMPARISON: list[Any] = []


def Tile(owner: Any, attempt: Any, best: bool) -> Any:
    """One tile, its class built on the first call."""
    if not _TILE:
        _TILE.append(_tile_class())
    return _TILE[0](owner, attempt, best)


def Explorer(workbench: Workbench, show_plot: Any, picture: Any) -> Any:
    """The explorer over one workbench, its class built on the first call."""
    if not _EXPLORER:
        _EXPLORER.append(_explorer_class())
    return _EXPLORER[0](workbench, show_plot, picture)


def Comparison(workbench: Workbench) -> Any:
    """The comparison grid over one workbench, its class built on the first call."""
    if not _COMPARISON:
        _COMPARISON.append(_comparison_class())
    return _COMPARISON[0](workbench)
