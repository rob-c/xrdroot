"""The pad and what stands over and under it: the axis wells, the switches and the region line.

The pad is :class:`~xrdroot.gui.qtbench.plot.PlotWidget` and paints what the workbench says; this
module is the small strip of controls above it and the line beneath it, and holds no state of its
own but what a switch is set to. X, Y and Z are the same expression the Draw box writes -
``z:y:x``, in ``TTree::Draw``'s own order - so a branch dragged into a well and a branch typed into
the header are one thing drawn twice, and a redraw puts the workbench's own answer back into the
wells, which is what makes an *Undo* visible there as well as in the picture.

*Before cuts* is a switch about the painting and not about the selection: the workbench always
draws the distribution before the cuts behind the one the cuts kept, and a reader comparing two
shapes wants it, while one measuring a peak does not.

Under the pad is the region line (:mod:`~xrdroot.gui.qtbench.regionline`), which is what a drag
across the picture makes and what the first window's one-range bar used to be: a drag marks a
region, as many as the study needs, and the line says what they hold and what can be done with all
of them at once. The pad reports the whole set of regions after every gesture and
:func:`~xrdroot.gui.qtbench.regionline.follow` turns that report into workbench calls, so a drag,
an edge, a typed label and a cross are one path through this pane.

A drag lands on a pixel, and the range it stands for is rounded to six figures before it becomes
the selection: the cut a reader then keeps is a line a person can read - ``5299.96 <= mass``, not
``5299.960212201591 <= mass`` - and the picture a part in a million wider is the same picture.
Drawing another expression lets the range go, because a range belongs to the expression it was
dragged on and a band drawn over another branch says nothing about it.

A picture of two expressions is marked by the same mouse, and the shapes it marks arrive here the
same way: a rectangle through the pad's box - which is the workbench's own verb for one, because
a rectangle is also what the picture's bar acts on - and an ellipse, a polygon, a dragged shape
and a pressed cross through the whole set of shapes the pad reports. The pad reports a rectangle
on both lists, so only the box is wired for it: two reports of one drag must be one region and
one entry on the undo stack.

The margins above and beside a flat picture are the workbench's own projections, drawn when there
are regions to project; *Margins* in the View menu is the switch that takes them away again, and a
click on one draws the expression it projects, with the regions carried over. While a region is
dragged the part inside it follows the hand, from the same reading the line beneath the pad makes:
a strip still filled where the shape was a moment ago is a picture of two different moments.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..bench.workbench import Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from .branches import BRANCH_MIME
from .plot import PlotWidget
from .regionline import RegionLine, follow, follow_shapes, rounded, wanted, wanted_shapes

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


def let_the_selection_go(workbench: Workbench) -> None:
    """Forget the range or rectangle on the plot, before another expression replaces it.

    A range belongs to the expression it was dragged on: drawn over another branch it shades a
    part of the picture that means nothing, and offers *Zoom* on entries the reader did not
    choose. It is a gesture of its own - the workbench has no way to draw and forget in one -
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
        """The wells and switches, the pad, and the line the regions are read from."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.setObjectName("padpane")
            self.workbench = workbench
            self._core = core
            #: What a click on the data means: the explorer's own menu, which this pane knows
            #: nothing about - the point it landed on and where to open the menu there.
            self.on_data_click: list[Any] = []
            self._names: tuple[str, ...] = ()
            self.wells: dict[str, Any] = {}
            self.clears: dict[str, Any] = {}
            self.switches: dict[str, Any] = {}
            #: Whether a flat picture's margins are drawn: on while there are regions to project
            #: into them, and the View menu's *Margins* is the switch that takes them away.
            self.margins = True
            self.plot = PlotWidget()
            self.plot.setAccessibleName("The pad")
            self.plot.setToolTip("drag across the picture to mark a region · on a picture of two "
                                 "expressions a drag is a rectangle, Alt-drag an ellipse and "
                                 "Shift-clicks a polygon · click the data to fit a peak there · "
                                 "double click to show everything again")
            self.regionline = RegionLine(workbench)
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

        def _lay_out(self, widgets: Any) -> None:
            """The wells and switches in one strip, the pad under it, the region line under that."""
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
            down.addWidget(self.regionline)

        def _connect(self) -> None:
            """Every gesture the strip has, wired to the one call it stands for."""
            for axis, box in self.wells.items():
                box.activated.connect(lambda *_, one=axis: self._well_chosen(one))
            self.switches["log_y"].toggled.connect(self.workbench.set_log_y)
            self.switches["grid"].toggled.connect(self._repainted)
            self.switches["stats"].toggled.connect(self._repainted)
            self.switches["before"].toggled.connect(self._repainted)
            self.plot.on_bands.append(self._banded)
            self.plot.on_bands_dragged.append(self._dragging)
            self.plot.on_shapes.append(self._shaped)
            self.plot.on_shapes_dragged.append(self._shaping)
            self.plot.on_box.append(self._boxed)
            self.plot.on_margin.append(self._margined)
            self.plot.on_escape.append(self.workbench.clear_regions)
            self.plot.on_data_click.append(self._clicked)
            self.plot.on_reset.append(self.shown_again)
            self.plot.on_hover.append(self.setToolTip)

        # -- a well, a switch, a drag and a click ------------------------------------------

        def _banded(self, bands: Any) -> None:
            """The pad's whole set of regions, made the workbench's: a drag, an edge, a label."""
            with qtapp.busy():
                follow(self.workbench, bands)

        def _shaped(self, shapes: Any) -> None:
            """The shapes the pad reports, made the workbench's: an ellipse, a corner, a cross."""
            with qtapp.busy():
                follow_shapes(self.workbench, shapes)

        def _dragging(self, bands: Any) -> None:
            """A band's gesture in flight: the line reads what it would hold if let go.

            Nothing is marked, recorded or replayed here - the count is the exact one, looked up
            in the values the picture has already read, and the cut is the string the same ends
            write - so that the region line follows an edge at the speed of the mouse, says the
            number the release will leave, and the macro still records the drag once, when it
            ends. The margins follow the same reading, because a band of a flat picture's scale
            is a window the strips beside it are projected under.
            """
            would = wanted(self.workbench, bands)
            self.regionline.preview(would)
            self._answered(regions=would)

        def _shaping(self, shapes: Any) -> None:
            """A shape's gesture in flight: the same reading, over the shapes it would leave."""
            would = wanted_shapes(self.workbench, shapes)
            self.regionline.preview_shapes(would)
            self._answered(shapes=would)

        def _answered(self, regions: Any = None, shapes: Any = None) -> None:
            """The margins answer the hand while a region is dragged over a flat picture.

            The filled part of each strip is the entries inside the regions *as they are now*, so
            a rectangle carried across a heat map carries its own shadow with it instead of
            leaving the strip drawn from where it was a moment ago. Only while the picture has
            strips already: a first region's own drag would otherwise call the two strips into
            being under the hand, and the frame they stand outside would jump away from the shape
            being dragged in the same movement - so the strips arrive with the release, which is
            the picture the workbench draws then.
            """
            if self.plot.data.margins is None:
                return
            self.plot.set_margins_in_flight(self.workbench.projections(regions=regions,
                                                                      shapes=shapes))  # fmt: skip

        def _boxed(self, *ends: Any) -> None:
            """The pad's rectangle, when it has one to report: a picture redrawn during the
            same gesture has none, and a rectangle that is not there is not a selection.

            The pad hands over a rectangle as ``_rect`` makes one - across, then up, each low
            before high, because that is the order a painter reads - while the workbench's own
            verb takes both ends of one axis and then both of the other. Handing the four numbers
            across unsorted was a rectangle with its two axes shuffled, which is why the
            rectangle a reader dragged appeared to be somewhere nobody had dragged. The ends are
            rounded to six figures first, as a dragged band's are: the cut a reader keeps reads
            ``5249.85 <= mass``, and the shape the pad then draws is the one it reported, so no
            second call is needed to round it after it has been marked.
            """
            if len(ends) == 4:
                across = rounded((float(ends[0]), float(ends[2])))
                up = rounded((float(ends[1]), float(ends[3])))
                self.workbench.select_box(across[0], across[1], up[0], up[1])

        def _margined(self, axis: str) -> None:
            """A click on a margin: the expression it projects, drawn alone, with the regions.

            The regions come with it and are drawn in amber, which is the side-band study of any
            other branch without a study - so they are *not* let go the way a range is when
            another expression is drawn, and the rectangle a drag marked stays the region it is.
            """
            axes = self.workbench.axes
            named = axes[0] if axis == "x" else (axes[1] if len(axes) > 1 else "")
            if not named:
                return
            with qtapp.busy():
                self.workbench.show(named, record=True)

        def _clicked(self, x: float, where: Any) -> None:
            """A click on the data: the menu of what can be fitted there belongs to the explorer."""
            for told in self.on_data_click:
                told(float(x), where)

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

        # -- what the workbench says changed ------------------------------------------------

        def refresh(self) -> None:
            """Put the workbench's own answer into the wells, the switches and the pad."""
            self._wells_filled()
            self._wells_showing()
            self._switching()
            self.plot.set_options(grid=self.switches["grid"].isChecked(),
                                  stats=self.switches["stats"].isChecked())
            self.plot.data = self.shown()
            self.regionline.refresh()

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

        def set_margins(self, on: bool) -> None:
            """Show or hide the margins of a flat picture: the View menu's own switch.

            A margin is the projection of everything the picture shows, with the part inside the
            regions filled: it is answerable to the drag while there are shapes, and it is also
            room the picture does not have when a reader wants the heat map as large as it goes.
            So it is drawn by default and this one switch takes it away, which is the menu entry
            and not a fifth switch over the pad - the note gives the strip four.
            """
            self.margins = bool(on)
            self._repainted()

        def shown(self) -> Any:
            """What the pad paints: the workbench's picture, without what a switch takes away."""
            data = self.workbench.plot_data
            if not self.switches["before"].isChecked():
                data = replace(data, bars=tuple(one for one in data.bars
                                                if one.style != "before"))  # fmt: skip
            if not self.margins:
                data = replace(data, margins=None)
            return data

        def display(self, data: Any) -> None:
            """Show a plot the workbench handed over without booking it - *N-1*, a preview, and
            nothing that records: what is looked at is not a step of the macro."""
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
