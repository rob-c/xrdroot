"""The pad and what stands over it: the axis wells, the four switches and the line a drag lights.

The pad is :class:`~xrdroot.gui.qtbench.plot.PlotWidget` and paints what the workbench says; this
module is the small strip of controls above it and the one line below it, and holds no state of
its own but what a switch is set to. X, Y and Z are the same expression the Draw box writes -
``z:y:x``, in ``TTree::Draw``'s own order - so a branch dragged into a well and a branch typed into
the header are one thing drawn twice, and a redraw puts the workbench's own answer back into the
wells, which is what makes an *Undo* visible there as well as in the picture.

*Before cuts* is a switch about the painting and not about the selection: the workbench always
draws the distribution before the cuts behind the one the cuts kept, and a reader comparing two
shapes wants it, while one measuring a peak does not.

A drag lands on a pixel, and the range it stands for is rounded to six figures before it becomes
the selection: the cut a reader then keeps is a line a person can read - ``5299.96 <= mass``, not
``5299.960212201591 <= mass`` - and the picture a part in a million wider is the same picture.
Drawing another expression lets the range go, because a range belongs to the expression it was
dragged on and a band drawn over another branch says nothing about it.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..bench._format import cut_text
from ..bench.workbench import Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from .branches import BRANCH_MIME
from .plot import PlotWidget

__all__ = ["NONE", "PadPane", "SWITCHES", "WELLS"]

#: The three wells, in the order the note draws them: across, up, and into the page.
WELLS = ("X", "Y", "Z")

#: What a well says while it holds nothing: an em dash, as ROOT's own "no expression" reads.
NONE = "\u2014"

#: The four switches over the pad - what it is called, what it does, and the key it is read by.
SWITCHES = (
    ("log_y", "Log y", "draw the vertical axis on a log scale (Log z when the height is a count) · "
     "gPad->SetLogy()"),
    ("grid", "Grid", "draw dotted lines at the major ticks · gPad->SetGrid()"),
    ("stats", "Stats", "draw ROOT's statistics box in the picture's top right corner · "
     "gStyle->SetOptStat(1111)"),
    ("before", "Before cuts", "draw the distribution before the cuts behind the one they kept, "
     "scaled to the same area, so that the two shapes can be compared"),
)


def _rounded(ends: tuple[float, float]) -> tuple[float, float]:
    """A dragged range as six figures either end: what a drag across a pixel can mean."""
    return float(f"{float(ends[0]):.6g}"), float(f"{float(ends[1]):.6g}")


def let_the_selection_go(workbench: Workbench) -> None:
    """Forget the range or rectangle on the plot, before another expression replaces it.

    A range belongs to the expression it was dragged on: drawn over another branch it shades a
    part of the picture that means nothing, and offers *Fit* and *Zoom* on entries the reader did
    not choose. It is a gesture of its own - the workbench has no way to draw and forget in one -
    so undo takes it back one step at a time.
    """
    if workbench.selection is not None or workbench.box_selection is not None:
        workbench.clear_selection()


def _well_class() -> Any:
    """The axis well's ``QComboBox``, built the first time a pane is made.

    A well is two ways to fill it and one to empty it: its own list, which is every branch of the
    tree, and a branch dragged out of the Branches column and let go on it - because a reader
    looking at a shape in the column already has a hand on it.
    """
    _core, _gui, widgets = qt_modules()

    class Well(widgets.QComboBox):  # type: ignore[misc, name-defined]
        """One axis's box: it takes a dropped branch as surely as it takes a chosen one."""

        def __init__(self, owner: Any, axis: str) -> None:
            super().__init__()
            self.owner = owner
            self.axis = axis
            self.setAcceptDrops(True)

        def dragEnterEvent(self, event: Any) -> None:
            """A branch being dragged is welcome over the well it would fill."""
            if event.mimeData().hasFormat(BRANCH_MIME):
                event.acceptProposedAction()

        def dragMoveEvent(self, event: Any) -> None:
            """A branch held over the well stays welcome until it is let go."""
            event.acceptProposedAction()

        def dropEvent(self, event: Any) -> None:
            """A branch let go on the well fills it, and the picture is drawn with it there."""
            if not event.mimeData().hasFormat(BRANCH_MIME):
                return
            name = bytes(event.mimeData().data(BRANCH_MIME)).decode()
            self.owner.dropped(self.axis, name)
            event.acceptProposedAction()

    return Well


def _pane_class() -> Any:
    """The pad pane's ``QWidget``, built the first time a window is made."""
    core, _gui, widgets = qt_modules()

    class PadPane(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The wells and switches, the pad, and the line a dragged range or box lights."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.setObjectName("padpane")
            self.workbench = workbench
            self._core = core
            #: What a gesture on the bar means that is a study rather than a cut: the study
            #: panel's own model, which this pane knows nothing about.
            self.on_fit: list[Any] = []
            self.on_sideband: list[Any] = []
            self._names: tuple[str, ...] = ()
            self.wells: dict[str, Any] = {}
            self.clears: dict[str, Any] = {}
            self.switches: dict[str, Any] = {}
            self.plot = PlotWidget()
            self.plot.setAccessibleName("The pad")
            self.plot.setToolTip("drag across the picture to mark a range · double click to show "
                                 "everything again · roll the mouse over a bar to read it")
            self.bar, self.cut_label = self._bar(widgets)
            #: The range the pad last reported, kept for one turn of the loop.
            self._range: tuple[float, float] | None = None
            self.timer = core.QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.setInterval(0)
            self.timer.timeout.connect(self._settled)
            self._wells(widgets)
            self._switched(widgets)
            self._lay_out(widgets)
            self._connect()
            self.refresh()

        # -- what the pane is made of ------------------------------------------------------

        def _wells(self, widgets: Any) -> None:
            """One combo box and one clear button per axis, so a well can be filled and emptied."""
            for axis in WELLS:
                box = Well(self, axis)
                box.setObjectName(f"well{axis}")
                box.setAccessibleName(f"{axis} axis")
                box.setToolTip(f"the expression drawn {'across' if axis == 'X' else ''} the "
                               f"picture on the {axis} axis; a click on a branch fills X, and a "
                               "drop or Shift-click fills the next well")
                box.setMinimumWidth(120 if axis == "X" else 96)
                clear = widgets.QToolButton()
                clear.setText("\u00d7")
                clear.setObjectName("remove")
                clear.setAccessibleName(f"empty the {axis} axis")
                clear.setToolTip(f"empty the {axis} well, so that nothing is drawn there")
                clear.clicked.connect(lambda *_, one=axis: self._emptied(one))
                self.wells[axis] = box
                self.clears[axis] = clear

        def _switched(self, widgets: Any) -> None:
            """The four check boxes at the right of the strip."""
            for name, label, tooltip in SWITCHES:
                held = widgets.QCheckBox(label)
                held.setObjectName(f"switch-{name}")
                held.setAccessibleName(label)
                held.setToolTip(tooltip)
                self.switches[name] = held
            self.switches["stats"].setChecked(True)
            self.switches["before"].setChecked(True)

        def _bar(self, widgets: Any) -> tuple[Any, Any]:
            """The line under the pad: the cut a drag stands for, and what can be done with it."""
            made = widgets.QWidget()
            made.setObjectName("bar")
            made.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            down = widgets.QVBoxLayout(made)
            down.setContentsMargins(8, 4, 8, 4)
            down.setSpacing(4)
            label = widgets.QLabel()
            label.setObjectName("cuttext")
            label.setAccessibleName("The cut this selection stands for")
            label.setWordWrap(True)
            label.setTextInteractionFlags(core.Qt.TextInteractionFlag.TextSelectableByMouse)
            down.addWidget(label)
            across = widgets.QHBoxLayout()
            down.addLayout(across)
            across.addStretch(1)
            self.keep_button = self._offer(widgets, across, "Keep only this",
                                           "keep one cut of the entries inside the rectangle")
            self.cut_button = self._offer(widgets, across, "Cut to this range",
                                          "keep one cut of the entries in the dragged range")
            self.fit_button = self._offer(widgets, across, "Fit a peak here",
                                          "fit the study panel's model over the dragged range")
            self.sideband_button = self._offer(widgets, across, "Side bands around it",
                                               "fit the study panel's background either side of "
                                               "the range")
            self.zoom_button = self._offer(widgets, across, "Zoom",
                                           "redraw over the range or the rectangle only")
            self.clear_button = self._offer(widgets, across, "Clear",
                                            "let the selection go, as Escape does")
            made.setVisible(False)
            return made, label

        def _offer(self, widgets: Any, across: Any, label: str, tooltip: str) -> Any:
            """One button of the bar, added to it and named for a test and a screen reader."""
            made = widgets.QPushButton(label)
            made.setObjectName(f"bar-{label.split()[0].lower()}")
            made.setAccessibleName(label)
            made.setToolTip(tooltip)
            across.addWidget(made)
            return made

        def _lay_out(self, widgets: Any) -> None:
            """The wells and switches in one strip, the pad under it, the bar under that."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(8, 6, 8, 6)
            down.setSpacing(6)
            across = widgets.QHBoxLayout()
            across.setSpacing(4)
            for axis in WELLS:
                name = widgets.QLabel(axis)
                name.setObjectName("dim")
                name.setBuddy(self.wells[axis])
                across.addWidget(name)
                across.addWidget(self.wells[axis])
                across.addWidget(self.clears[axis])
                across.addSpacing(6)
            across.addStretch(1)
            for name, _label, _tooltip in SWITCHES:
                across.addWidget(self.switches[name])
            down.addLayout(across)
            down.addWidget(self.plot, 1)
            down.addWidget(self.bar)

        def _connect(self) -> None:
            """Every gesture the strip has, wired to the one call it stands for."""
            for axis, box in self.wells.items():
                box.activated.connect(lambda *_, one=axis: self._well_chosen(one))
            self.switches["log_y"].toggled.connect(self.workbench.set_log_y)
            self.switches["grid"].toggled.connect(self._repainted)
            self.switches["stats"].toggled.connect(self._repainted)
            self.switches["before"].toggled.connect(self._repainted)
            self.cut_button.clicked.connect(self.workbench.cut_to_selection)
            self.keep_button.clicked.connect(self.workbench.cut_to_selection)
            self.fit_button.clicked.connect(lambda: self._told(self.on_fit))
            self.sideband_button.clicked.connect(lambda: self._told(self.on_sideband))
            self.zoom_button.clicked.connect(self.workbench.zoom)
            self.clear_button.clicked.connect(self.workbench.clear_selection)
            self.plot.on_select.append(self._ranged)
            self.plot.on_box.append(self._boxed)
            self.plot.on_escape.append(self.workbench.clear_selection)
            self.plot.on_reset.append(self.shown_again)
            self.plot.on_hover.append(self.setToolTip)

        # -- a well, a switch and what a drag offers ---------------------------------------

        def _ranged(self, low: float, high: float) -> None:
            """A drag across the pad: kept until the gesture is over.

            A picture of two expressions reports the same drag twice - as a range of its
            horizontal axis first, and then as a rectangle once the button is let go - and a
            redraw between the two would be a redraw in the middle of the gesture, which takes
            the rectangle away before the pad can hand it over. So the range waits one turn of
            the event loop, by which time a rectangle has already become the selection.
            """
            self._range = (float(low), float(high))
            self.timer.start()

        def _settled(self) -> None:
            """The drag is over: it is a range, unless the pad made a rectangle of it."""
            held, self._range = self._range, None
            if held is None or self.workbench.box_selection is not None:
                return
            self.workbench.select(*_rounded(held))

        def _boxed(self, *ends: Any) -> None:
            """The pad's rectangle, when it has one to report: a picture redrawn during the
            same gesture has none, and a rectangle that is not there is not a selection."""
            if len(ends) == 4:
                self.workbench.select_box(*ends)

        def _well_chosen(self, axis: str) -> None:
            """A well was filled: the expression is rewritten in ``z:y:x``'s own order."""
            self._redrawn()

        def _emptied(self, axis: str) -> None:
            """A well's clear button: that axis holds nothing, and the picture is drawn without
            it."""
            self.wells[axis].setCurrentIndex(0)
            self._redrawn()

        def _redrawn(self) -> None:
            """Draw what the three wells say, and record it: a well is a gesture like any other."""
            across, up, into = self._axes()
            let_the_selection_go(self.workbench)
            with qtapp.busy():
                self.workbench.plot_axes(across, up, into, record=True)

        def _axes(self) -> tuple[str, str, str]:
            """What each well holds, with an empty well written as nothing at all."""
            held = ["" if self.wells[axis].currentIndex() <= 0
                    else str(self.wells[axis].currentText()) for axis in WELLS]
            return held[0], held[1], held[2]

        def choose_x(self, name: str) -> None:
            """A branch was clicked: it becomes X, and the picture is drawn with it across."""
            self._filled("X", name)
            self._redrawn()

        def add_axis(self, name: str) -> None:
            """Shift-click: the branch goes into the next well that is free, so that two clicks
            make a picture of one against the other and a third makes a cloud in space."""
            across, up, into = self._axes()
            if name == across:
                return
            self._filled("Y" if not up or into else "Z", name)
            self._redrawn()

        def _filled(self, axis: str, name: str) -> None:
            """Put ``name`` in one well, adding it to the wells' own list if the tree has it."""
            box = self.wells[axis]
            found = box.findText(name)
            if found < 0:
                box.addItem(name)
                found = box.count() - 1
            box.setCurrentIndex(found)

        def dropped(self, axis: str, name: str) -> None:
            """A branch let go on a well: that well holds it, and the picture is drawn."""
            self._filled(axis, name)
            self._redrawn()

        def _repainted(self, *_args: Any) -> None:
            """A switch that changes only how the picture is painted: no workbench call."""
            self.plot.set_options(grid=self.switches["grid"].isChecked(),
                                  stats=self.switches["stats"].isChecked())
            self.plot.data = self.shown()

        def shown_again(self) -> None:
            """A double click on the pad: the same expression with the engine's own binning, so
            that a zoom is undone without touching what is drawn or what was cut."""
            if not self.workbench.expression:
                return
            with qtapp.busy():
                self.workbench.show(self.workbench.expression, record=False)

        def _told(self, listeners: list[Any]) -> None:
            """Hand a study button's press to the panel whose model it is."""
            for listener in listeners:
                listener()

        # -- what the workbench says changed ------------------------------------------------

        def refresh(self) -> None:
            """Put the workbench's own answer into the wells, the switches and the pad."""
            self._wells_filled()
            self._wells_showing()
            self._switching()
            self.plot.set_options(grid=self.switches["grid"].isChecked(),
                                  stats=self.switches["stats"].isChecked())
            self.plot.data = self.shown()
            self._offered()

        def _wells_filled(self) -> None:
            """One entry per branch of the current tree, rewritten when the tree changes."""
            viewer = self.workbench.viewer
            names = tuple(one.name for one in viewer.columns()) if viewer is not None else ()
            if names == self._names:
                return
            self._names = names
            for box in self.wells.values():
                box.blockSignals(True)
                box.clear()
                box.addItem(NONE)
                box.addItems(list(names))
                box.blockSignals(False)

        def _wells_showing(self) -> None:
            """The wells say what the workbench holds, without asking it to draw it again."""
            held = ([*self.workbench.axes, "", "", ""])[: len(WELLS)]
            for axis, name in zip(WELLS, held, strict=True):
                box = self.wells[axis]
                box.blockSignals(True)
                box.setCurrentIndex(max(box.findText(name), 0))
                box.blockSignals(False)

        def _switching(self) -> None:
            """Tick *Log y* as the workbench has it - the View menu sets the same state."""
            checked = self.switches["log_y"].isChecked()
            if checked == bool(self.workbench.log_y):
                return
            self.switches["log_y"].blockSignals(True)
            self.switches["log_y"].setChecked(bool(self.workbench.log_y))
            self.switches["log_y"].blockSignals(False)

        def shown(self) -> Any:
            """What the pad paints: the workbench's picture, without what a switch takes away."""
            data = self.workbench.plot_data
            if self.switches["before"].isChecked():
                return data
            return replace(data, bars=tuple(one for one in data.bars if one.style != "before"))

        def _offered(self) -> None:
            """The line under the pad, and which of its buttons this selection is for."""
            box = self.workbench.box_selection
            ends = self.workbench.selection
            self.bar.setVisible(box is not None or ends is not None)
            for button in (self.keep_button, self.cut_button, self.fit_button,
                           self.sideband_button, self.zoom_button, self.clear_button):
                button.setVisible(False)  # fmt: skip
            if box is not None:
                self.cut_label.setText(self._box_text(box))
                for button in (self.keep_button, self.zoom_button, self.clear_button):
                    button.setVisible(True)
                return
            if ends is not None:
                self.cut_label.setText(self._range_text(ends))
                offered = [self.fit_button, self.sideband_button, self.clear_button]
                if len(self.workbench.axes) < 2:
                    offered.extend([self.cut_button, self.zoom_button])
                for button in offered:
                    button.setVisible(True)

        def _range_text(self, ends: tuple[float, float]) -> str:
            """The cut a dragged range stands for, on the expression across the picture.

            A picture of two expressions is dragged across its horizontal axis only, so the cut
            is that axis's - and a range on such a picture is not offered as a kept cut yet,
            because the engine's own cut-to-range spells it over the whole expression.
            """
            axes = self.workbench.axes
            return cut_text(axes[0] if axes else self.workbench.expression, *ends)

        def _box_text(self, box: Any) -> str:
            """The two conditions a rectangle stands for, in the macro's own spelling."""
            across, up = self.workbench.axes[0], self.workbench.axes[1]
            return (f"{cut_text(across, *box.across)} && {cut_text(up, *box.up)}")

        def display(self, data: Any) -> None:
            """Show a plot the workbench handed over without booking it - *N-1*, and nothing that
            records: what is looked at is not a step of the macro."""
            self.plot.data = data

        def picture(self) -> Any:
            """The pad as a picture, at its size on screen: what *Copy picture* hands over."""
            image = self.plot.render_image(self.plot.width() or 640, self.plot.height() or 420)
            return qt_modules()[1].QPixmap.fromImage(image)

    return PadPane


_PANE: list[Any] = []
_WELL: list[Any] = []


def Well(owner: Any, axis: str) -> Any:
    """One axis's well, its class built on the first call."""
    if not _WELL:
        _WELL.append(_well_class())
    return _WELL[0](owner, axis)


def PadPane(workbench: Workbench) -> Any:
    """The pad pane over one workbench, its class built on the first call."""
    if not _PANE:
        _PANE.append(_pane_class())
    return _PANE[0](workbench)
