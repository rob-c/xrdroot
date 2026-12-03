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
from ..bench._format import THROUGH
from ..bench.plotdata import PlotData
from ..bench.theme import PAPER
from ..bench.workbench import StudyResult, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from ..workbench import numeric
from .plot import PlotWidget, thumbnail

__all__ = ["CARD_HINT", "CARD_ROWS", "COLUMNS", "Comparison", "DEBOUNCE", "Explorer", "HERE",
           "KINDS", "KNOTS", "KNOT_DEBOUNCE", "KNOT_ROWS", "LABEL_PIXELS", "MARKED",
           "SIX_ROWS",
           "NARROW_COLUMNS", "NO_TARGET", "NO_TILES", "NO_WINDOW", "THUMB", "TILE",
           "name_of", "said_of", "score_of", "tipped"]  # fmt: skip

#: The size of a tile's picture as it is rendered, and how tall it is drawn: a tile is four
#: across the column the inspector opens at and three once it is dragged narrower, so the picture
#: is as wide as the tile it stands over and its two lines of text are as wide as the tile too.
TILE = (96, 44)
THUMB = 30

#: How many tiles stand in a row, and the column width at which one more fits: the inspector opens
#: at 372, which is four across, and every width below it is three.
COLUMNS, NARROW_COLUMNS = 4, 3
FOUR_ACROSS = 330

#: How wide a tile is given whatever is left, and how much room the gaps between them take.
LEAST_TILE, GAP = 44, 4

#: The size a tile's two lines of text are drawn at: the name and the chi-square are one line
#: each and must not wrap, so they are small enough that ``Crystal Ball`` and ``487 / 81`` fit.
LABEL_PIXELS = 11

#: The least height the grid of tiles is given: the top of one row of them, so that a short window
#: scrolls the tiles rather than squeezing the card under them off the panel. A sliver of a
#: thumbnail is a picture a reader can scroll; a card cut in half is a number they cannot read.
TILE_MINIMUM = 40

#: How many figures a card always shows whichever column it stands in: a peak's mean, its sigma,
#: its area, its chi-square and the degrees of freedom it was made over, and one more for a smooth
#: function's slope. Six is what the note asks a card to show without scrolling, so a panel with no
#: room for them scrolls the tiles and never the figures above the sixth row.
SIX_ROWS = 200

#: The space the panel's own parts take between them: between its row, the grid and the card.
LAYOUT_SPACING = 8

#: How long the explorer waits after the plot changes before fitting everything again: a burst
#: of workbench calls is one refit, and a drag that ends is one more.
DEBOUNCE = 150

#: How long it waits after the knot slider moves before fitting the spline again: dragging a
#: slider is a stream of values a few milliseconds apart, and a fit per value would be a hundred
#: fits for one gesture. Forty is under three frames of a screen, so the curve still follows the
#: hand while the fits stay as far apart as a reader can see.
KNOT_DEBOUNCE = 40

#: What the knots row says, and the two words the order of a spline is chosen by: ROOT's own
#: ``TSpline3`` and ``TSpline5``, named as the note names them.
KNOTS = "Knots"
KINDS = ("cubic", "quintic")

#: How wide the number beside the slider is given: wide enough for the most knots a spline is
#: offered, so that the slider does not move under the hand as its own number grows.
COUNT_WIDTH = 28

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
    A spline with a knot on every bin has no degrees of freedom left and so no ratio to show: it
    says that its line goes through the points, which is what such a curve is.

    The number is written ``487 / 81`` and not ``chi2/ndf 487 / 81`` because a tile is four to a
    column of 372 pixels and a line that does not fit is a line that wraps: what the two numbers
    are is the tile's own tooltip, and the card under the tiles says it in words.
    """
    if not attempt.ok:
        return "does not fit"
    if attempt.through:
        return THROUGH
    return f"{attempt.chi2:,.0f} / {attempt.ndf}"


def said_of(attempt: Any) -> str:
    """What a tile's second line means, spelled out: the one place the words ``chi2/ndf`` live.

    A reader looking at a tile reads a ratio and a count of degrees of freedom; a reader who
    wants to know what they are of asks the tile, and a screen reader says it instead of the
    number alone. The card under the tiles names the same ratio in full.
    """
    if not attempt.ok:
        return str(attempt.reason)
    if attempt.through:
        return "the spline passes through every point, so there is no chi-square per ndf"
    return f"chi2 / ndf {attempt.chi2:,.1f} / {attempt.ndf}"


def tipped(attempt: Any) -> str:
    """A tile's tooltip: the line of ROOT that would make the same fit, or why there is none."""
    return attempt.reason if not attempt.ok else f'h->Fit("{attempt.formula}")'


def _poor(result: StudyResult) -> bool:
    """Whether a kept fit is a bad description of its bins, at ROOT's own threshold of three."""
    return dict(result.summary).get("chi2/ndf", 0.0) > 3.0


def _elided(text: str, width: int, font: Any) -> str:
    """``text`` as much of it as ``width`` pixels of ``font`` hold, with an ellipsis if not all.

    A tile's two lines are one line each, so what will not fit is cut and marked as cut: a name
    folded onto a second line puts one tile's number where the next tile's name should be, and a
    grid of those cannot be read down a column.
    """
    core, gui, _widgets = qt_modules()
    return str(gui.QFontMetrics(font).elidedText(
        str(text), core.Qt.TextElideMode.ElideRight, max(int(width) - 4, LEAST_TILE)))  # fmt: skip


def _tile_class() -> Any:
    """One tile's ``QWidget``, built the first time an explorer is made."""
    core, _gui, widgets = qt_modules()

    class Tile(widgets.QWidget):  # type: ignore[misc, name-defined]
        """One function fitted: its picture, its name and its chi-square per degree of freedom.

        The three are one line each and none of them wraps: a tile is a column of the grid the
        reader scans for the best description of the bins, and a name folded onto two lines puts
        one tile's number at the height of the next one's name. Text too wide for the tile is
        elided rather than wrapped, because ``Crystal Ba\u2026`` says which function it is and a
        wrapped one says nothing until the eye has found the second line.
        """

        def __init__(self, owner: Any, attempt: Any, best: bool) -> None:
            super().__init__()
            self.setObjectName("tile")
            self.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            self.owner = owner
            self.attempt = attempt
            #: What the two lines say in full, kept so that a tile given a new width says as much
            #: of them as fits instead of eliding what was elided once already.
            self.said = name_of(attempt, best)
            self.scored = score_of(attempt)
            self.picture = self._picture(widgets, owner, attempt)
            self.name = self._line(widgets, "crumb", self.said)
            self.fit = self._line(widgets, "dim", self.scored)
            self.fit.setAccessibleName(said_of(attempt))
            self.fit.setToolTip(said_of(attempt))
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(2, 2, 2, 3)
            down.setSpacing(1)
            for made in (self.picture, self.name, self.fit):
                down.addWidget(made)
            self.setToolTip(tipped(attempt))
            self.setCursor(core.Qt.CursorShape.PointingHandCursor)
            self.setEnabled(bool(attempt.ok))  # a refused fit is greyed, and says why above
            #: A tile is as tall as its three lines and no taller. The grid of them is given the
            #: whole column's height until a fit is kept, and a row stretched to fill it puts one
            #: tile's name at the height of the next one's ratio - a column of numbers no eye can
            #: read down. The slack belongs under the last row, where it says the list has ended.
            self.setSizePolicy(widgets.QSizePolicy.Policy.Fixed,
                               widgets.QSizePolicy.Policy.Fixed)  # fmt: skip

        def _picture(self, widgets: Any, owner: Any, attempt: Any) -> Any:
            """The thumbnail of the bars with this function's own fit over them.

            Rendered once at the tile's largest size and scaled down by the label: a column
            dragged narrower re-lays every tile, and painting nine thumbnails per pixel of a
            splitter drag is what makes a window feel dead.
            """
            made = widgets.QLabel()
            made.setPixmap(owner.painted(attempt))
            made.setFixedSize(*TILE)
            made.setScaledContents(True)
            return made

        def _line(self, widgets: Any, kind: str, text: str) -> Any:
            """One line under the picture: the name, or the number, and never a wrapped one."""
            made = widgets.QLabel(text)
            made.setObjectName(kind)
            made.setWordWrap(False)
            face = made.font()
            face.setPixelSize(LABEL_PIXELS)
            made.setFont(face)
            return made

        def sized(self, width: int) -> None:
            """Give the tile the width its column has, and elide what no longer fits of it."""
            self.setFixedWidth(int(width))
            self.picture.setFixedSize(int(width), THUMB)
            self.name.setText(_elided(self.said, int(width), self.name.font()))
            self.fit.setText(_elided(self.scored, int(width), self.fit.font()))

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
            #: The study whose answer the card is showing, kept so that a card measured at one
            #: width can be measured again at another: a row is as tall as the text that wraps
            #: in it, so a narrower column makes every row taller and its card taller with them.
            self._result: StudyResult | None = None
            self._pending: list[Any] = []
            #: The smooth function fitted last, which is the background *Fit the background in
            #: them* fits over the regions: an exponential until a reader has kept another.
            self._smooth = SMOOTH
            #: The two order switches of a spline, by the word each is chosen by.
            self.orders: dict[str, Any] = {}
            self.stand = self._stands(widgets)
            self.grid, self.area, self.tiles_scroll = self._grid(widgets)
            self.knots_row, self.slider, self.count = self._knots(widgets)
            self.card, self.card_parts, self.card_down = self._card(widgets)
            self.timer = self._timer(core, DEBOUNCE, self._fitted)
            self.painter = self._timer(core, 0, self._one)
            self.knot_timer = self._timer(core, KNOT_DEBOUNCE, self._knot_fitted)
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

        def _grid(self, widgets: Any) -> tuple[Any, Any, Any]:
            """The grid the tiles stand in, the widget it fills, and the area that scrolls it.

            The tiles scroll and the card does not: a kept fit's figures are why the reader is in
            this panel at all, so the grid gives up its height when the window is short and the
            card keeps its own - a card squeezed to one visible row is a fit whose mean has to be
            scrolled for.
            """
            area = widgets.QWidget()
            area.setObjectName("tiles")
            made = widgets.QGridLayout(area)
            made.setContentsMargins(0, 0, 0, 0)
            made.setSpacing(GAP)
            held = widgets.QScrollArea()
            held.setObjectName("tilescroll")
            held.setWidgetResizable(True)
            held.setFrameShape(widgets.QFrame.Shape.NoFrame)
            held.setHorizontalScrollBarPolicy(core.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            held.setWidget(area)
            held.setMinimumHeight(TILE_MINIMUM)
            return made, area, held

        def _knots(self, widgets: Any) -> tuple[Any, Any, Any]:
            """The row a kept spline is steered from: how many knots, or Auto, and which order.

            A spline is the one tile whose shape is a number rather than a formula, and moving
            that number is how a reader finds the fewest knots that describe the bins - the
            slider is the spreadsheet's smoothing made ROOT's, because what it fits is a
            ``TSpline3``. *Auto* hands the choice back to the bins, and the two switches make
            the spline cubic or quintic, which is ``TSpline3`` or ``TSpline5``.

            The column a panel is given is narrower than the row the note draws, so the slider
            keeps the line its number is read on and the three gestures that go with it stand
            under it: a slider squeezed into what is left of a single line is a control that
            cannot be dragged to a number.
            """
            core, _gui, widgets = qt_modules()
            row = widgets.QWidget()
            row.setObjectName("knotsrow")
            down = widgets.QVBoxLayout(row)
            down.setContentsMargins(0, 0, 0, 0)
            down.setSpacing(2)
            across = widgets.QHBoxLayout()
            across.setSpacing(6)
            label = widgets.QLabel(KNOTS)
            label.setObjectName("dim")
            self.slider = widgets.QSlider(core.Qt.Orientation.Horizontal)
            self.slider.setObjectName("knots-slider")
            self.slider.setAccessibleName(KNOTS)
            self.slider.setMinimumWidth(120)
            self.slider.setToolTip("how many places the spline is free to bend at · three is a "
                                   "gentle trend and one knot per bin is the line through every "
                                   "point")
            label.setBuddy(self.slider)
            count = widgets.QLabel("")
            count.setObjectName("knots-count")
            count.setMinimumWidth(COUNT_WIDTH)
            count.setAlignment(core.Qt.AlignmentFlag.AlignRight
                               | core.Qt.AlignmentFlag.AlignVCenter)  # fmt: skip
            across.addWidget(label)
            across.addWidget(self.slider, 1)
            across.addWidget(count)
            under = widgets.QHBoxLayout()
            under.setSpacing(6)
            under.addWidget(self._automatic(widgets))
            for kind in KINDS:
                under.addWidget(self._order(widgets, kind))
            under.addStretch(1)
            down.addLayout(across)
            down.addLayout(under)
            self.slider.valueChanged.connect(self._slid)
            row.setVisible(False)
            return row, self.slider, count

        def _automatic(self, widgets: Any) -> Any:
            """*Auto*: as many knots as the bins ask for, which is where a spline starts."""
            made = widgets.QPushButton("Auto")
            made.setObjectName("knots-auto")
            made.setAccessibleName("Fit the spline with the knots the bins ask for")
            made.setToolTip("choose the fewest knots whose fit describes the bins · the smallest "
                            "number whose chi-square probability is above one per cent")
            made.clicked.connect(lambda *_args: self._knots_auto())
            self.auto = made
            return made

        def _order(self, widgets: Any, kind: str) -> Any:
            """One switch of the spline's order: cubic (``TSpline3``) or quintic (``TSpline5``)."""
            made = widgets.QRadioButton(kind)
            made.setObjectName(f"knots-{kind}")
            made.setAccessibleName(f"Fit the spline as a {kind}")
            made.setToolTip({"cubic": "ROOT's TSpline3: three derivatives continuous between "
                                       "the knots, the gentler line a background is read with",
                             "quintic": "ROOT's TSpline5: five derivatives continuous between "
                                         "the knots, so a sharp turn in the bins is followed "
                                         "more closely"}[kind])  # fmt: skip
            made.toggled.connect(lambda checked, one=kind: self._kinded(one) if checked else None)
            self.orders[kind] = made
            return made

        def _card(self, widgets: Any) -> tuple[Any, dict[str, Any], Any]:
            """The card a kept study is read from: its title, its rows, its sentence, Remove."""
            card = widgets.QWidget()
            card.setObjectName("card")
            card.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            parts: dict[str, Any] = {
                "title": self._line(widgets, "crumb"),
                "message": self._line(widgets, "dim"),
                "hint": self._line(widgets, "dim", CARD_HINT),
                "rows": self._table(widgets),
                "knots": self._table(widgets),
            }
            parts["knots"].setObjectName("knotsrows")
            parts["knots"].setMaximumHeight(KNOT_ROWS)
            parts["knots"].setVisible(False)
            parts["remove"] = self._remove(widgets)
            down = widgets.QVBoxLayout(card)
            down.setContentsMargins(8, 4, 8, 4)
            down.setSpacing(3)
            across = widgets.QHBoxLayout()
            across.addWidget(parts["title"], 1)
            across.addWidget(parts["remove"])
            down.addLayout(across)
            down.addWidget(parts["rows"])
            down.addWidget(parts["knots"])
            down.addWidget(parts["message"])
            down.addWidget(parts["hint"])
            return card, parts, down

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
            """A peak stands on …, then the tiles, the knots of a spline, then the card.

            The tiles take whatever height is left over and the card keeps its own, because the
            card is what the reader kept the fit for: a grid of nine thumbnails pushed against a
            card squeezed to one row is a panel that hides the number it exists to show.
            """
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(0, 0, 0, 0)
            down.setSpacing(4)
            across = widgets.QHBoxLayout()
            label = widgets.QLabel("A peak stands on")
            label.setObjectName("dim")
            label.setBuddy(self.stand)
            across.addWidget(label)
            across.addWidget(self.stand, 1)
            down.addLayout(across)
            down.addWidget(self.tiles_scroll, 1)
            down.addWidget(self.knots_row)
            down.addWidget(self.card)
            self.card.setVisible(False)

        def _columns(self) -> int:
            """How many tiles stand in a row: four across the column's own width, else three."""
            return COLUMNS if self.width() >= FOUR_ACROSS else NARROW_COLUMNS

        def _tile_width(self) -> int:
            """How wide one tile is: what the column leaves, shared out over the row."""
            held = int(self.tiles_scroll.viewport().width())
            width = held if held > 0 else int(self.width())
            return max((width - GAP * (self._columns() - 1)) // self._columns(), LEAST_TILE)

        def resizeEvent(self, event: Any) -> None:
            """A column dragged wider or narrower: the tiles are shared out, the card measured."""
            super().resizeEvent(event)
            self._relaid()
            self._remeasured()

        def _remeasured(self) -> None:
            """Measure the card's figures again at the width the column has now.

            A row of a table is as tall as the text that wraps inside it, so a narrower column
            makes every row taller: a card whose height was worked out at the old width is a card
            with rows hidden below it that nothing says are there.
            """
            if self._result is not None and self._result.rows:
                self._rowed(self._result)
                self._heightened()

        def _relaid(self) -> None:
            """Give every tile the width the column now has, and its place in the row of them."""
            width = self._tile_width()
            for at, tile in enumerate(self.tiles):
                tile.sized(width)
                self._placed(tile, at)

        def _placed(self, tile: Any, at: int) -> None:
            """Put one tile in the grid at ``at``, with the column's slack under the last row.

            A grid whose rows are all filled stretches every one of them when it is given more
            height than its tiles need, which is what the column has while no fit is kept: a
            stretch on the row *after* the last one takes that height instead, and the tiles stay
            the compact things four of which a reader can compare at a glance.
            """
            row = at // self._columns()
            self.grid.addWidget(tile, row, at % self._columns())
            self.grid.setRowStretch(row, 0)
            self.grid.setRowStretch(row + 1, 1)

        # -- fitting everything, one tile per turn of the loop ------------------------------

        def refresh(self) -> None:
            """Fit everything again after the plot moved, and put the kept study's card back.

            Debounced, because one gesture is often several workbench calls - marking two regions
            is two - and nine fits per call is nine fits for one gesture. A drag refits when it
            ends and not while it is in progress, since the pad reports a region when the button
            is let go. The knots of a kept spline are read here and not per tile, because the
            row under the tiles is one question about the picture and not nine.
            """
            self.cleared()
            self.showing(self.workbench.study)
            self._knots_synced()
            self.timer.start()

        def _fitted(self) -> None:
            """Ask the workbench for every function fitted, then make a tile per turn.

            The tiles the last set left are taken away first: a second fit queued while the
            first was being made would otherwise leave two tiles standing for one function.

            A picture of two expressions has no tiles here: every function in this table is a
            function of one variable, and a fit of one to ``time:mass`` is not a picture of
            anything - it is the *Fit the background in them* of another phase of the note.
            """
            self.cleared()
            if len(self.workbench.axes) > 1:
                return  # a function of two variables fitted to a picture of two: not these tiles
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
            self.tiles.append(tile)
            tile.sized(self._tile_width())
            self._placed(tile, at)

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

        # -- the knots of a kept spline -----------------------------------------------------

        def splines(self) -> tuple[Any, ...]:
            """The kept curves on the pad that are a spline's: the ones carrying their knots.

            A fit's curve says how it was made: a formula's is a formula, and a spline's brings
            the knots it was free to bend at, which is the one fact this row is for. Reading it
            off the picture means the row appears when the curve does and goes when the curve
            does - including when an *Undo* takes the fit away - without a second record of
            which fit is kept that could disagree with the first.
            """
            return tuple(one for one in self.picture().curves
                         if one.knots is not None and not one.preview)  # fmt: skip

        def _slid(self, count: int) -> None:
            """The slider moved: the number beside it follows at once, the fit waits its turn."""
            self.count.setText(str(int(count)))
            self.knot_timer.start()

        def _knot_fitted(self) -> None:
            """Fit the spline with the knots the slider is on, once the drag has paused."""
            if self.knots_row.isVisible():
                self.workbench.set_spline_knots(self.slider.value())

        def _knots_auto(self) -> None:
            """*Auto*: the fewest knots that describe the bins, found from them."""
            self.workbench.set_spline_knots(None)

        def _kinded(self, kind: str) -> None:
            """One of the two order switches: the spline is refitted as a cubic or a quintic."""
            self.workbench.set_spline_kind(kind)

        def _knots_synced(self) -> None:
            """Show the row while a spline is kept, and say what the workbench has fitted."""
            kept = bool(self.splines())
            self.knots_row.setVisible(kept)
            if not kept:
                return
            low, high = self.workbench.spline_knot_limits
            count = self.workbench.spline_knots
            for which in (self.slider, *self.orders.values()):
                which.blockSignals(True)
            self.slider.setRange(int(low), int(high))
            self.slider.setValue(int(count))
            self.count.setText(str(int(count)))
            self.orders[self.workbench.spline_kind].setChecked(True)
            for which in (self.slider, *self.orders.values()):
                which.blockSignals(False)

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
                self.card.setMinimumHeight(0)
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
            self._result = result
            self._rowed(result)
            self._heightened()
            self._core.QTimer.singleShot(0, self._remeasured)
            return result

        def _heightened(self) -> None:
            """Keep the card at least as tall as the six figures a reader kept the fit to read.

            A card inside a layout that has run out of room is a card squeezed to one visible row,
            and the reader who kept a fit to read its mean scrolls for the number they already
            asked for. So the card is promised the height of six figures and of its own title: the
            rest of its figures follow when the column has the room, and the grid of tiles above
            it - which scrolls, and is a picture of what the card is for - takes what is left.
            """
            table = self.card_parts["rows"]
            six = table.horizontalHeader().height() + SIX_ROWS * table.sizeHintForRow(0)
            least = self.card_down.sizeHint().height() - int(table.height()) + min(
                int(table.height()), int(six))  # fmt: skip
            self.card.setMinimumHeight(int(least))

        def _figures_room(self) -> int:
            """The height the card's figures may take and still stand in the panel whole.

            The card is the reason the reader is in this panel, so what gives way is the grid of
            tiles: the room left is what the panel has, less its own row, one row of tiles, the
            card's title and margins, and the knots of a spline when there are any. Never fewer
            than six rows, because those are the figures a fit was kept to read and the table
            under them scrolls when there are more.
            """
            table = self.card_parts["rows"]
            chrome = int(self.card_down.sizeHint().height()) - int(table.height())
            others = (int(self.stand.sizeHint().height()) + TILE_MINIMUM + chrome
                      + LAYOUT_SPACING)  # fmt: skip
            if self.knots_row.isVisible():
                others += KNOT_ROWS
            return max(min(CARD_ROWS, int(self.height()) - others), SIX_ROWS)

        def _rowed(self, result: StudyResult) -> None:
            """The two columns of the card: what the number is, and the number.

            A chi-square per degree of freedom above ROOT's own threshold of three is written in
            the region colour with its sentence beside it, because a number a reader is shown
            without a warning is a number they will believe. A spline's rows are split: its
            figures stand on the card and its knots scroll under them, so that the chi-square a
            reader decides by is still there when they have scrolled to the fortieth knot.
            """
            figures, knots = self._split(result)
            self._filled_rows(self.card_parts["rows"], figures, _poor(result),
                              self._figures_room())  # fmt: skip
            self._filled_rows(self.card_parts["knots"], knots, False, KNOT_ROWS)
            self.card_parts["knots"].setVisible(bool(knots))

        def _split(self, result: StudyResult) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
            """A study's rows, with a spline's knot rows parted from the figures above them.

            Which rows are the knots is the kept curve's own answer - one row per knot it was
            fitted through - so no row's name has to be read for it, and a card of forty knots
            pushes nothing off itself: the figures keep their place and the knots scroll.
            """
            rows = tuple(result.rows)
            kept = self.splines()
            many = len(kept[0].knots[0]) if kept and result.kind == "fit" else 0
            if not many or many >= len(rows):
                return rows, ()
            return rows[:-many], rows[-many:]

        def _filled_rows(self, table: Any, rows: tuple[Any, ...], poor: bool, cap: int) -> None:
            """One table of the card: its rows, and a poor chi-square in the warning colour.

            The table is made exactly as tall as its rows, up to ``cap``, so that a reader
            scrolls the knots and never a figure: a table given the room it happens to have
            would leave the figures floating with paper under them and the knots a whisker away.
            """
            widgets = qt_modules()[2]
            table.setRowCount(len(rows))
            for at, (name, value) in enumerate(rows):
                for column, text in enumerate((name, value)):
                    table.setItem(at, column, widgets.QTableWidgetItem(str(text)))
                if poor and name == "chi2/ndf":
                    table.item(at, 1).setForeground(qt_modules()[1].QColor(PAPER["region"]))
                    table.item(at, 1).setToolTip(POOR)
            table.resizeRowsToContents()
            #: A fixed height, and not only a maximum: a ``QTableWidget``'s own size hint is a
            #: size it was given once and not the height of the rows in it, so a layout left to
            #: ask would give the card a table four rows shorter than the one measured here.
            table.setFixedHeight(_table_height(table, len(rows), cap))  # fmt: skip

    return Explorer


def _table_height(table: Any, rows: int, cap: int) -> int:
    """How tall a table of ``rows`` rows is, never past ``cap``: no paper, and no hidden row.

    A table shown taller than its content is a table with paper under its numbers and a
    scrollbar that scrolls nothing, and one shown shorter than its content hides a figure the
    reader kept the fit for.
    """
    tall = table.horizontalHeader().height() + sum(table.rowHeight(at) for at in range(rows))
    return int(min(cap, tall + 4))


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

#: The most of the card a spline's knots take before they scroll: a spline of forty knots is an
#: ordinary spline, and forty rows given their heads would push the figures off the window.
KNOT_ROWS = 132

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
