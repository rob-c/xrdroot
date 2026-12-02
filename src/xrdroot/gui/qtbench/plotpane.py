"""The centre of the window: the welcome page at first, and then the plot with its gestures.

Nothing to type before the first picture is the point of the whole window, so the centre has two
faces. Until a tree is current it is the *welcome page*: open a file, open the demo, or take one
of the files opened last time, and three lines saying what to do after that. Once a tree is
current it is the plot - the expression box, the binning boxes, the picture
(:class:`~xrdroot.gui.qtbench.plot.PlotWidget`) and, while a range is dragged, the bar of things
a range is for.

Every gesture here is one workbench call. The pane holds no state of its own except what a text
box was last given: what is drawn, how it is binned, whether the axis is logarithmic and what
range is selected are the workbench's, and :meth:`PlotPane.refresh` reads them back - which is
what makes *Undo* put the expression box back the way it was.
"""

from __future__ import annotations

import pathlib
from typing import Any

from ..bench.plotdata import PlotData
from ..bench.workbench import Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from .plot import PlotWidget

__all__ = ["HEADING", "STEPS", "PlotPane"]

#: What the welcome page says above its buttons: the two things this window is for.
HEADING = "xrdroot · the workbench"

#: The three lines a newcomer reads before touching anything: every one of them is a gesture
#: the window has, in the order the window expects them.
STEPS = (
    "1. Click a branch to see it.",
    "2. Drag across the plot to cut or fit.",
    "3. Watch the ROOT macro write itself below.",
)

#: What the binning boxes say while the engine chooses the binning - a placeholder, so that an
#: empty box reads as "automatic" rather than as "unset".
AUTOMATIC = "auto"


def _pane_class() -> Any:
    """The pane's ``QWidget``, built the first time a window is made."""
    core, _gui, widgets = qt_modules()

    class PlotPane(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The welcome page, or the plot and the gestures that act on one range of it."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.workbench = workbench
            self._core = core
            #: What to do when the welcome page asks for a file: a dialog, a demo, or a path
            #: the recent list already knows. The window supplies all three.
            self.on_open: list[Any] = []
            self.on_demo: list[Any] = []
            self.on_path: list[Any] = []
            #: What *Fit a peak here* and *Side bands around it* mean, which is the study
            #: panel's model and nothing this pane knows about.
            self.on_fit: list[Any] = []
            self.on_sideband: list[Any] = []
            self.expression = self._expression_box()
            self.bins, self.low, self.high = self._binning_boxes(widgets)
            self.plot_button = widgets.QPushButton("Plot")
            self.log_y = widgets.QCheckBox("log y")
            self.plot = PlotWidget()
            self.bar = self._selection_bar(widgets)
            self.stack = widgets.QStackedWidget()
            self.stack.addWidget(self._welcome(widgets))
            self.stack.addWidget(self._plotted(widgets))
            self._lay_out(widgets)
            self._connect()

        # -- what the pane is made of ------------------------------------------------------

        def _expression_box(self) -> Any:
            """The expression box: a combo box so that the expressions tried are remembered, and
            completing the tree's branches and ``TMath::`` the way an analysis tool does."""
            widgets = qt_modules()[2]
            core = self._core
            box = widgets.QComboBox()
            box.setEditable(True)
            box.setInsertPolicy(widgets.QComboBox.InsertPolicy.NoInsert)
            box.setMinimumWidth(240)
            box.lineEdit().setPlaceholderText("a branch, or an expression of branches")
            self.completer = widgets.QCompleter(box)
            self.completer.setCaseSensitivity(core.Qt.CaseSensitivity.CaseSensitive)
            self.completer.setCompletionMode(widgets.QCompleter.CompletionMode.PopupCompletion)
            box.setCompleter(self.completer)
            return box

        def _binning_boxes(self, widgets: Any) -> tuple[Any, Any, Any]:
            """The three boxes beside the expression: how many bins, and the two ends."""
            made = []
            for name in ("bins", "from", "to"):
                box = widgets.QLineEdit()
                box.setPlaceholderText(AUTOMATIC)
                box.setMaximumWidth(70 if name == "bins" else 80)
                box.setToolTip(f"{name}: empty lets the engine choose")
                made.append(box)
            return made[0], made[1], made[2]

        def _selection_bar(self, widgets: Any) -> Any:
            """The bar a dragged range lights up: the five things a range is for."""
            bar = widgets.QWidget()
            across = widgets.QHBoxLayout(bar)
            across.setContentsMargins(0, 0, 0, 0)
            self.cut_button = widgets.QPushButton("Cut to this range")
            self.fit_button = widgets.QPushButton("Fit a peak here")
            self.sideband_button = widgets.QPushButton("Side bands around it")
            self.zoom_button = widgets.QPushButton("Zoom")
            self.clear_button = widgets.QPushButton("Clear")
            for button in (self.cut_button, self.fit_button, self.sideband_button,
                           self.zoom_button, self.clear_button):
                across.addWidget(button)
            across.addStretch(1)
            bar.setVisible(False)
            return bar

        def _welcome(self, widgets: Any) -> Any:
            """The page a newcomer starts on: what this is, how to open a file, what to do next."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            down.setContentsMargins(24, 24, 24, 24)
            down.setSpacing(10)
            heading = widgets.QLabel(f"<h2>{HEADING}</h2>")
            self.open_button = widgets.QPushButton("Open a ROOT file…")
            self.demo_button = widgets.QPushButton("Open the demo file")
            self.recent_label = widgets.QLabel()
            self.recent_label.setOpenExternalLinks(False)
            self.recent_label.setTextFormat(self._core.Qt.TextFormat.RichText)
            for one in (heading, self.open_button, self.demo_button, self.recent_label):
                down.addWidget(one)
            down.addSpacing(8)
            for line in STEPS:
                step = widgets.QLabel(line)
                step.setWordWrap(True)
                down.addWidget(step)
            down.addStretch(1)
            return page

        def _plotted(self, widgets: Any) -> Any:
            """The page the plot is on, which is what the centre shows once a tree is current."""
            page = widgets.QWidget()
            down = widgets.QVBoxLayout(page)
            down.setContentsMargins(0, 0, 0, 0)
            down.addWidget(self.plot)
            return page

        def _lay_out(self, widgets: Any) -> None:
            """The controls above, then the two-faced centre, then the bar the drag lights up."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(4, 4, 4, 4)
            across = widgets.QHBoxLayout()
            across.addWidget(self.expression, 1)
            for box in (self.bins, self.low, self.high):
                across.addWidget(box)
            across.addWidget(self.plot_button)
            across.addWidget(self.log_y)
            down.addLayout(across)
            down.addWidget(self.stack, 1)
            down.addWidget(self.bar)

        def _connect(self) -> None:
            """Every gesture the pane has, wired to the one call it stands for."""
            self.plot_button.clicked.connect(self._pressed_plot)
            self.log_y.toggled.connect(self.workbench.set_log_y)
            self.expression.editTextChanged.connect(self._completions_changed)
            self.expression.lineEdit().returnPressed.connect(self._pressed_plot)
            self.open_button.clicked.connect(self._asked_for_file)
            self.demo_button.clicked.connect(self._asked_for_demo)
            self.recent_label.linkActivated.connect(self._asked_for_path)
            self.cut_button.clicked.connect(self.workbench.cut_to_selection)
            self.fit_button.clicked.connect(self._pressed_fit)
            self.sideband_button.clicked.connect(self._pressed_sideband)
            self.zoom_button.clicked.connect(self.workbench.zoom)
            self.clear_button.clicked.connect(self.workbench.clear_selection)
            self.plot.on_select.append(self.workbench.select)
            self.plot.on_escape.append(self.workbench.clear_selection)
            self.plot.on_reset.append(self._reset)
            self.plot.on_hover.append(self.setToolTip)

        # -- what a gesture does -----------------------------------------------------------

        def _pressed_plot(self) -> None:
            """*Plot*: draw what the boxes say, and record it as a step of the macro."""
            self._draw(record=True)

        def _draw(self, record: bool) -> None:
            """Draw the expression with the binning typed beside it, ``auto`` being empty."""
            text = self.expression.currentText()
            with qtapp.busy():
                drawn = self.workbench.show(text, self.bins.text(), self.low.text(),
                                            self.high.text(), record=record)  # fmt: skip
            if not drawn.message:
                self._kept_in_the_box(text)

        def _kept_in_the_box(self, text: str) -> None:
            """An expression that drew something joins the box's own list, so the second time
            it is wanted it is one arrow key away rather than a line of typing."""
            wanted = str(text).strip()
            if wanted and self.expression.findText(wanted) < 0:
                self.expression.addItem(wanted)

        def _reset(self) -> None:
            """A double click on the plot: draw the same expression with the engine's own
            binning again, which is what *show it all again* means after a zoom."""
            for box in (self.bins, self.low, self.high):
                box.clear()
            if self.workbench.expression:
                self._draw(record=False)

        def _completions_changed(self, text: str) -> None:
            """Feed the completer the branches and functions that start with what is typed."""
            self.completer.setModel(self._core.QStringListModel(
                list(self.workbench.completions(str(text)))))

        def _asked_for_file(self) -> None:
            """*Open a ROOT file…*: whatever the window does about that is the window's."""
            for listener in self.on_open:
                listener()

        def _asked_for_demo(self) -> None:
            """*Open the demo file*: the one picture that needs no data of one's own."""
            for listener in self.on_demo:
                listener()

        def _asked_for_path(self, link: str) -> None:
            """A recent file's link was followed, so the path is already known."""
            for listener in self.on_path:
                listener(str(link))

        def _pressed_fit(self) -> None:
            """*Fit a peak here*: the study panel's own model over the range just dragged."""
            for listener in self.on_fit:
                listener()

        def _pressed_sideband(self) -> None:
            """*Side bands around it*: the study panel's background shape, around the range."""
            for listener in self.on_sideband:
                listener()

        # -- what the workbench says changed ------------------------------------------------

        def refresh(self) -> None:
            """Draw what the workbench holds: the welcome page or the plot, and the bar's state."""
            self.stack.setCurrentIndex(0 if self.workbench.current is None else 1)
            self.plot.data = self.workbench.plot_data
            self.expression.setCurrentText(self.workbench.expression)
            self._show_binning()
            self._show_log(self.workbench.log_y)
            self.bar.setVisible(self.workbench.selection is not None)

        def _show_binning(self) -> None:
            """The binning the workbench holds, in the boxes that asked for it."""
            bins, low, high = self.workbench.binning
            for box, value in zip((self.bins, self.low, self.high), (bins, low, high),
                                  strict=True):
                box.setText("" if value is None else f"{value:g}")

        def _show_log(self, on: bool) -> None:
            """Tick *log y* without asking the workbench to redraw what it just drew."""
            if self.log_y.isChecked() == bool(on):
                return
            self.log_y.blockSignals(True)
            self.log_y.setChecked(bool(on))
            self.log_y.blockSignals(False)

        def display(self, data: PlotData) -> None:
            """Show a plot the workbench handed over without booking it - *N-1*, and nothing
            that records: what is looked at is not a step of the macro."""
            self.plot.data = data

        def show_recent(self, paths: list[str]) -> None:
            """The recent files as links, or a line saying there are none to offer."""
            if not paths:
                self.recent_label.setText("no file has been opened here yet")
                return
            lines = [f'<a href="{pathlib.Path(one)}">{pathlib.Path(one).name}</a> - '
                     f"{pathlib.Path(one)}" for one in paths]
            self.recent_label.setText("opened recently:<br>" + "<br>".join(lines))

        def picture(self) -> Any:
            """The plot as a picture, at its size on screen: what *Copy picture* hands over."""
            image = self.plot.render_image(self.plot.width() or 640, self.plot.height() or 420)
            return qt_modules()[1].QPixmap.fromImage(image)

    return PlotPane


_PANE: list[Any] = []


def PlotPane(workbench: Workbench) -> Any:
    """The centre of the window over one workbench, its class built on the first call."""
    if not _PANE:
        _PANE.append(_pane_class())
    return _PANE[0](workbench)
