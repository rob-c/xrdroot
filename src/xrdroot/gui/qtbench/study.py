"""The Study dock: the four studies an analysis asks for, one tab each, one results table.

A study is a gesture with a menu in front of it: choose a model in plain words - *Gaussian +
exponential*, not ``gaus(0)+expo(3)``, which is the tooltip and what the macro will say - and
press the button. The range comes from the plot: a drag is the fit range of a peak and the window
of a side band, and with nothing dragged a fit takes the whole axis and a side band says why it
needs a window.

The four tabs share one table and one message, because a reader compares what one study answered
with what the next did and should not have to look in four places to do it. *Compare* is the one
that answers with pictures: a tile per numeric branch, the most changed first, each a click away
from being the plot in the middle of the window.
"""

from __future__ import annotations

from typing import Any

from ..bench.models import BACKGROUNDS, MODELS
from ..bench.plotdata import PlotData
from ..bench.theme import PAPER
from ..bench.workbench import StudyResult, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from ..workbench import numeric
from .plot import PlotWidget

__all__ = ["COLUMNS", "ROWS", "TILE", "StudyDock"]

#: How the comparison's tiles are laid out: two across, and how many rows are drawn before the
#: rest are left to the scroll area - a hundred branches is a wall, not a comparison.
COLUMNS, ROWS = 2, 6

#: The size one comparison tile is given, big enough for a shape and small enough that four are
#: in view at once.
TILE = (240, 170)

#: What the two side-band boxes are told: a window is dragged on the plot, the side bands are
#: named when the whole axis outside the window is not the background one wants.
BAND_PLACEHOLDER = "from"

#: The headers of the two columns: what the number is, and the number.
HEADINGS = ("what", "value")


def _dock_class() -> Any:
    """The dock's ``QWidget``, built the first time a window is made."""
    core, _gui, widgets = qt_modules()

    class StudyDock(widgets.QWidget):  # type: ignore[misc, name-defined]
        """Four study tabs over one results table, and the message a refusal comes back in."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.workbench = workbench
            self._core = core
            #: The branch each comparison tile stands for, in the order the tiles are made.
            self.tiles: list[Any] = []
            #: The numeric branches the target menu was last filled with, so that a redraw of
            #: the plot does not repopulate a menu the reader may be using.
            self._held: list[str] = []
            self.tabs = widgets.QTabWidget()
            self.tabs.addTab(self._fit_tab(widgets), "Fit")
            self.tabs.addTab(self._sideband_tab(widgets), "Side band")
            self.tabs.addTab(self._subtract_tab(widgets), "Subtract")
            self.tabs.addTab(self._compare_tab(widgets), "Compare")
            self.title = widgets.QLabel()
            self.title.setWordWrap(True)
            self.table = widgets.QTableWidget(0, len(HEADINGS))
            self.table.setHorizontalHeaderLabels(list(HEADINGS))
            self.table.verticalHeader().setVisible(False)
            self.table.setEditTriggers(widgets.QAbstractItemView.EditTrigger.NoEditTriggers)
            self.message = widgets.QLabel()
            self.message.setWordWrap(True)
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(4, 4, 4, 4)
            down.addWidget(self.tabs)
            down.addWidget(self.title)
            down.addWidget(self.table, 1)
            down.addWidget(self.message)

        # -- the four tabs ----------------------------------------------------------------

        def _fit_tab(self, widgets: Any) -> Any:
            """The peak's model menu, in plain words, with ROOT's own spelling as the tooltip."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            self.fit_model = widgets.QComboBox()
            for label, formula in MODELS:
                self.fit_model.addItem(label)
                self.fit_model.setItemData(self.fit_model.count() - 1, formula,
                                           self._core.Qt.ItemDataRole.ToolTipRole)
            self.fit_button = widgets.QPushButton("Fit")
            hint = widgets.QLabel("the range dragged on the plot, or the whole axis")
            down.addWidget(self.fit_model)
            down.addWidget(self.fit_button)
            down.addWidget(hint)
            down.addStretch(1)
            self.fit_button.clicked.connect(self.fit_here)
            return page

        def _sideband_tab(self, widgets: Any) -> Any:
            """The background's shape, and the two boxes that name a side band of their own."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            self.background = widgets.QComboBox()
            for label, formula in BACKGROUNDS:
                self.background.addItem(label)
                self.background.setItemData(self.background.count() - 1, formula,
                                            self._core.Qt.ItemDataRole.ToolTipRole)
            self.band_low, self.band_high = widgets.QLineEdit(), widgets.QLineEdit()
            for box in (self.band_low, self.band_high):
                box.setPlaceholderText(BAND_PLACEHOLDER)
                box.setMaximumWidth(80)
            self.sideband_button = widgets.QPushButton("Run")
            across = widgets.QHBoxLayout()
            across.addWidget(self.band_low)
            across.addWidget(self.band_high)
            across.addStretch(1)
            down.addWidget(self.background)
            down.addLayout(across)
            down.addWidget(self.sideband_button)
            down.addStretch(1)
            self.sideband_button.clicked.connect(self.sideband_here)
            return page

        def _subtract_tab(self, widgets: Any) -> Any:
            """The other branch, whose side bands are taken off this one's window."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            self.target = widgets.QComboBox()
            self.subtract_button = widgets.QPushButton("Run")
            down.addWidget(self.target)
            down.addWidget(self.subtract_button)
            down.addStretch(1)
            self.subtract_button.clicked.connect(self.subtract_here)
            return page

        def _compare_tab(self, widgets: Any) -> Any:
            """Every numeric branch before and after the selection, as a grid of small plots."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            self.compare_button = widgets.QPushButton("Run")
            self.grid = widgets.QWidget()
            self.grid_layout = widgets.QGridLayout(self.grid)
            held = widgets.QScrollArea()
            held.setWidgetResizable(True)
            held.setWidget(self.grid)
            down.addWidget(self.compare_button)
            down.addWidget(held, 1)
            self.compare_button.clicked.connect(self.compare_here)
            return page

        # -- the gestures -----------------------------------------------------------------

        def fit_here(self) -> StudyResult:
            """*Fit*: the chosen model, over the range dragged or the whole axis."""
            return self._studied(lambda: self.workbench.fit(self.fit_model.currentText()))

        def sideband_here(self) -> StudyResult:
            """*Run*: the background fitted outside the window the plot holds."""
            try:
                bands = self._bands()
            except ValueError as why:
                return self._shown(StudyResult(kind="none", message=str(why)))
            return self._studied(
                lambda: self.workbench.sideband(self.background.currentText(), bands))

        def _bands(self) -> tuple[tuple[float, float], ...] | None:
            """The side band the boxes name, or ``None`` when either is empty - and a refusal
            in a sentence when one holds something that is not a number."""
            low, high = self.band_low.text().strip(), self.band_high.text().strip()
            if not low or not high:
                return None
            try:
                return ((float(low), float(high)),)
            except ValueError:
                raise ValueError(
                    f"a side band is two numbers and {low!r} to {high!r} is not one · clear the "
                    f"two boxes to fit the background to everything outside the window, or "
                    f"type the two ends"
                ) from None

        def subtract_here(self) -> StudyResult:
            """*Run*: the target's distribution less the background's own share of it."""
            return self._studied(lambda: self.workbench.subtract(self.target.currentText()))

        def compare_here(self) -> StudyResult:
            """*Run*: every numeric branch, most sculpted by the selection first."""
            return self._studied(self.workbench.compare)

        def _studied(self, gesture: Any) -> StudyResult:
            """One study: the watch cursor, the workbench's own answer, and the table."""
            with qtapp.busy():
                result = gesture()
            return self._shown(result)

        # -- what the panel shows ---------------------------------------------------------

        def refresh(self) -> None:
            """Fill the branch menu and drop a study that the plot no longer holds.

            A study's curve belongs to the expression it was fitted on, so drawing another one
            lets go of it in the workbench; the table has to let go of it too rather than keep
            saying what the plot no longer shows.
            """
            self._branches()
            if self.workbench.study is None:
                self.clear()

        def _branches(self) -> None:
            """The numeric branches the subtraction can be told to take side bands from."""
            viewer = self.workbench.viewer
            names = [] if viewer is None else numeric(viewer)
            if names == self._held:
                return
            self._held = names
            self.target.clear()
            self.target.addItems(names)

        def _shown(self, result: StudyResult) -> StudyResult:
            """One study's answer in the table, the message under it, and its tiles."""
            self.title.setText(result.title)
            self.message.setText(result.message)
            self.message.setStyleSheet(f"color: {PAPER['fit']}" if result.message else "")
            self._rows(result.rows)
            self._tiles(result)
            return result

        def _rows(self, rows: tuple[tuple[str, str], ...]) -> None:
            """The two columns of the table: what the number is, and the number."""
            widgets = qt_modules()[2]
            self.table.setRowCount(len(rows))
            for at, (name, value) in enumerate(rows):
                for column, text in enumerate((name, value)):
                    self.table.setItem(at, column, widgets.QTableWidgetItem(str(text)))

        def _tiles(self, result: StudyResult) -> None:
            """One small plot per comparison panel, each a click from being the plot itself."""
            self._emptied()
            for at, data in enumerate(result.panels):
                self._tile(at, data, result.rows[at][0] if at < len(result.rows) else "")

        def _tile(self, at: int, data: PlotData, branch: str) -> None:
            """One tile: the branch before and after the selection, titled with its distance."""
            tile = PlotWidget()
            tile.setMinimumSize(*TILE)
            tile.data = data
            tile.on_click.append(lambda _x, name=branch: self.workbench.show(name))
            self.grid_layout.addWidget(tile, at // COLUMNS, at % COLUMNS)
            self.tiles.append(tile)

        def _emptied(self) -> None:
            """Take the last comparison's tiles out of the grid: they belong to that selection."""
            for tile in self.tiles:
                tile.setParent(None)
            self.tiles.clear()

        def clear(self) -> None:
            """Nothing is being studied: no title, no rows, no tiles, nothing said."""
            self._shown(StudyResult(kind="none"))

    return StudyDock


_DOCK: list[Any] = []


def StudyDock(workbench: Workbench) -> Any:
    """The Study dock over one workbench, its class built on the first call."""
    if not _DOCK:
        _DOCK.append(_dock_class())
    return _DOCK[0](workbench)
