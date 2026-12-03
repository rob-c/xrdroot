"""The inspector: the cuts as cards, and under them the function explorer.

A kept cut is a *card*: its switch, its name and expression, a thin bar of the share of what
reaches it that it keeps, the count in words, and a way to remove it. That is the first window's
selection panel restyled: the same debounced answer as a cut is typed, the same cut flow that
recounts when a cut is switched off, the same drag that moves a cut in the order the flow reads
in - drawn as cards rather than as rows of a list, because a cut is a thing that can be edited and
removed and a row of text says neither.

Under the cuts sits the function explorer (:mod:`~.explorer`), which is ROOT's Fit panel turned
inside out: every function of the table is already fitted to what is shown, and the tiles say so.
The first window's study panel - four tabs over one table - is gone with it, because every way of
studying a peak is now a region marked on the pad and a function kept from a tile: two side bands
and an exponential are the side-band study, and *Subtract* and *Compare* report where a fit's
numbers are reported rather than in a panel of their own.
"""

from __future__ import annotations

from typing import Any

from ..bench.theme import PAPER
from ..bench.workbench import CutRow, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules
from .explorer import Explorer

__all__ = ["CUT_HINT", "CUT_PLACEHOLDER", "CUTS_LEAST", "CUTS_SHARE", "CUTS_SLACK", "DEBOUNCE",
           "INSPECTOR_WIDTH", "Inspector", "MIME", "START_DISTANCE", "cursor_text"]  # fmt: skip

#: How long the cut box waits after a keystroke before counting: long enough that a typed word is
#: one count, short enough that the panel answers while the reader is still watching it.
DEBOUNCE = 300

#: The colour an answer that reads is written in, and the one a refusal is: both are the theme's
#: own, so that a cut that parses is the green of anything else that parses here.
READS, REFUSED = PAPER["good"], PAPER["fit"]

#: What the cut box says before a cut is typed, and what the line under it is for.
CUT_PLACEHOLDER = "try a cut, as ROOT writes it: time > 0.5 && et < 1.2"
CUT_HINT = "The plot follows as you type; Return keeps it."

#: What a drag carries: the name of the cut it started on, which is all a reordering needs.
MIME = "application/x-xrdroot-cut"

#: How far the mouse travels before a press on a card becomes a drag rather than a click.
START_DISTANCE = 8

#: The bar's height: a thin line of colour under a card's expression, not a control of its own.
BAR_HEIGHT = 4

#: The width a card's name may take before the remove button, and the room the panel leaves.
CARD_MARGIN = 6

#: The width the note gives the inspector when it opens, and how narrow it may be dragged: a
#: card, its two margins and a scroll bar; and beside that, a cut's expression still readable.
INSPECTOR_WIDTH, NARROW = 372, 300

#: The share of the column the cut cards may take before they scroll, the least they are given,
#: and the pixels left over so that the Fit panel is never squeezed to the last one it needs: a
#: reader with ten cuts still keeps the Fit panel and the card of the fit they kept.
CUTS_SHARE, CUTS_LEAST, CUTS_SLACK = 0.45, 110, 12


def cursor_text(parent: Any, title: str, value: str) -> tuple[str, bool]:
    """One line of text asked for, and whether the reader pressed OK: a dialog, named once.

    Every edit in this panel asks the same question - what should this say - so the dialog is
    asked for in one place, and a test replaces one function rather than two dialogs.
    """
    widgets = qt_modules()[2]
    asked, taken = widgets.QInputDialog.getText(parent, title, "expression or name", text=value)
    return str(asked), bool(taken)


def _card_class() -> Any:
    """One cut's card, built the first time an inspector is made."""
    core, _gui, widgets = qt_modules()

    class Card(widgets.QWidget):  # type: ignore[misc, name-defined]
        """One kept cut: switch, name, expression, bar, count, and the button that removes it."""

        def __init__(self, owner: Any, row: CutRow) -> None:
            super().__init__()
            self.setObjectName("card")
            self.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            self.owner = owner
            self.row = row
            self._core, self._gui = core, _gui
            self._pressed: Any = None
            self.switch, self.name, self.remove = self._head(widgets, row)
            self.expression = self._label(widgets, "expression", row.expression)
            self.bar = self._bar(widgets, row)
            self.count = self._label(widgets, "dim", self._counted(row))
            self._lay_out(widgets)
            self.setContextMenuPolicy(core.Qt.ContextMenuPolicy.CustomContextMenu)
            self.customContextMenuRequested.connect(lambda where: self._menu(where))

        def _head(self, widgets: Any, row: CutRow) -> tuple[Any, Any, Any]:
            """The switch, the cut's name and the way to remove it, on the card's first line."""
            switch = widgets.QCheckBox()
            switch.setAccessibleName(f"the switch of {row.name}")
            switch.setToolTip(f"switch {row.name} off, or on again: every cut below it recounts")
            switch.setChecked(bool(row.enabled))
            switch.toggled.connect(self._switched)
            name = widgets.QLabel(row.name)
            name.setObjectName("crumb")
            remove = widgets.QToolButton()
            remove.setText("\u00d7")
            remove.setObjectName("remove")
            remove.setAccessibleName(f"remove {row.name}")
            remove.setToolTip(f"remove the cut {row.name}, and let every bar below it recount")
            remove.clicked.connect(self._removed)
            return switch, name, remove

        def _label(self, widgets: Any, kind: str, text: str) -> Any:
            """One line of a card: its expression in monospace, its count in the quiet grey."""
            made = widgets.QLabel(text)
            made.setObjectName(kind)
            made.setWordWrap(True)
            return made

        def _bar(self, widgets: Any, row: CutRow) -> Any:
            """The share of what reaches this cut that it keeps, drawn to scale."""
            made = widgets.QProgressBar()
            made.setRange(0, 1000)
            made.setValue(round(max(min(row.kept, 1.0), 0.0) * 1000))
            made.setTextVisible(False)
            made.setFixedHeight(BAR_HEIGHT)
            made.setAccessibleName(f"the share {row.name} keeps")
            made.setToolTip(f"{row.name} keeps {row.kept:.1%} of what reaches it")
            return made

        def _counted(self, row: CutRow) -> str:
            """What the card says in words: how many pass, and how much of everything that is."""
            return (f"{row.passed:,} pass · keeps {row.kept:.1%} of what reaches it · "
                    f"{row.of_total:.1%} of all")

        def _lay_out(self, widgets: Any) -> None:
            """The switch and the name, the expression, the bar, the count: four short lines."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(CARD_MARGIN + 2, 4, CARD_MARGIN, 6)
            down.setSpacing(3)
            across = widgets.QHBoxLayout()
            across.setSpacing(6)
            across.addWidget(self.switch)
            across.addWidget(self.name)
            across.addStretch(1)
            across.addWidget(self.remove)
            down.addLayout(across)
            down.addWidget(self.expression)
            down.addWidget(self.bar)
            down.addWidget(self.count)

        def _switched(self, on: bool) -> None:
            """The switch: the workbench turns the cut on or off, and the pad follows."""
            with qtapp.busy():
                self.owner.workbench.switch(self.row.name, bool(on))

        def _removed(self) -> None:
            """The remove button: the cut leaves the flow and every card below it recounts."""
            with qtapp.busy():
                self.owner.workbench.remove_cut(self.row.name)

        def _menu(self, where: Any) -> None:
            """A right click on a card: the same four answers its row's menu offers."""
            menu = self.owner.menu_for(self.row.name)
            if menu is not None:
                menu.popup(self.mapToGlobal(where))

        # -- dragging a card up or down the flow -------------------------------------------

        def mousePressEvent(self, event: Any) -> None:
            """A press is remembered, because a drag and a click start the same way."""
            if event.button() == self._core.Qt.MouseButton.LeftButton:
                self._pressed = event.position()
            super().mousePressEvent(event)

        def mouseMoveEvent(self, event: Any) -> None:
            """A press that has travelled far enough becomes a drag of this card."""
            if self._pressed is None:
                return
            if (event.position() - self._pressed).manhattanLength() < START_DISTANCE:
                return
            self._pressed = None
            self.drag().exec(self._core.Qt.DropAction.MoveAction)

        def drag(self) -> Any:
            """The drag a card makes: its name, as the one thing a drop needs to know."""
            core = self._core
            made = self._gui.QDrag(self)
            carried = core.QMimeData()
            carried.setData(MIME, self.row.name.encode())
            made.setMimeData(carried)
            return made

    return Card


def _area_class() -> Any:
    """The cards' own area, built the first time an inspector is made."""
    _core, _gui, widgets = qt_modules()

    class Cards(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The column the cards stand in, which is also where a dragged card lands."""

        def __init__(self, owner: Any) -> None:
            super().__init__()
            self.setObjectName("cards")
            self.owner = owner
            self.setAcceptDrops(True)
            self.down = widgets.QVBoxLayout(self)
            self.down.setContentsMargins(0, 0, 0, 0)
            self.down.setSpacing(6)
            self.down.addStretch(1)

        def dragEnterEvent(self, event: Any) -> None:
            """A drag that carries a cut is welcome; anything else is not."""
            if event.mimeData().hasFormat(MIME):
                event.acceptProposedAction()

        def dragMoveEvent(self, event: Any) -> None:
            """A drag over the column keeps being welcome until it is dropped."""
            event.acceptProposedAction()

        def dropEvent(self, event: Any) -> None:
            """A cut dropped here moves to the place it was dropped on."""
            if not event.mimeData().hasFormat(MIME):
                return
            name = bytes(event.mimeData().data(MIME)).decode()
            self.owner.moved(name, self._landing(event.position().y()))
            event.acceptProposedAction()

        def _landing(self, where: float) -> int:
            """Which place in the flow a drop at height ``where`` means: past every card whose
            middle is above it, so that a card dropped between two lands between them."""
            return sum(1 for card in self.owner.cards if card.geometry().center().y() < where)

    return Cards


def _inspector_class() -> Any:
    """The inspector's ``QWidget``, built the first time a window is made."""
    core, _gui, widgets = qt_modules()

    class Inspector(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The cut box and its answer, the cards, and the studies under them."""

        def __init__(self, workbench: Workbench, show_plot: Any, picture: Any) -> None:
            super().__init__()
            self.setObjectName("inspector")
            self.setMinimumWidth(NARROW)
            self.workbench = workbench
            #: What to do with a plot the workbench hands over without booking it: *N-1*, and a
            #: tile's preview. ``picture`` is what the pad is showing now, which a preview is
            #: laid over instead of reading the tree again for every tile the mouse crosses.
            self.show_plot = show_plot
            self._core = core
            #: One card per kept cut, in the order the flow reads in.
            self.cards: list[Any] = []
            self.box = self._cut_box(widgets)
            self.answer = self._answer(widgets)
            self.keep_button = self._keep_button(widgets)
            self.timer = core.QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.setInterval(DEBOUNCE)
            self.heading = self._section(widgets, "Cuts")
            self.hint = self._hinted(widgets)
            self.area = Cards(self)
            self.explorer = Explorer(workbench, show_plot, picture)
            self.inner = widgets.QWidget()
            self.inner.setObjectName("inner")
            self._lay_out(widgets)
            self.scroll = self._scrolled(widgets)
            outer = widgets.QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)
            outer.addWidget(self.scroll)
            self.fit_heading = self._section(widgets, "Fit")
            outer.addWidget(self.fit_heading)
            outer.addWidget(self.explorer, 1)
            self._connect()

        def _cut_box(self, widgets: Any) -> Any:
            """The box a cut is typed into, answered as it is typed."""
            box = widgets.QLineEdit()
            box.setObjectName("cutbox")
            box.setPlaceholderText(CUT_PLACEHOLDER)
            box.setClearButtonEnabled(True)
            box.setAccessibleName("Try a cut")
            box.setToolTip(CUT_HINT)
            return box

        def _answer(self, widgets: Any) -> Any:
            """The one-line answer to the cut being typed: what it keeps, or why it does not."""
            made = widgets.QLabel()
            made.setWordWrap(True)
            made.setObjectName("answer")
            return made

        def _keep_button(self, widgets: Any) -> Any:
            """*Keep*: the cut being tried joins the flow under a name of its own."""
            made = widgets.QPushButton("Keep")
            made.setAccessibleName("Keep the cut")
            made.setToolTip("keep the cut in the box as a named step of the cut flow, and of the "
                            "macro · Return in the box keeps it too")
            return made

        def _section(self, widgets: Any, text: str) -> Any:
            """A section's heading: the two words that say what is under them."""
            made = widgets.QLabel(text)
            made.setObjectName("section")
            return made

        def _hinted(self, widgets: Any) -> Any:
            """The quiet line under the cut box that says what typing and Return do."""
            made = widgets.QLabel(CUT_HINT)
            made.setObjectName("dim")
            made.setWordWrap(True)
            return made

        def _scrolled(self, widgets: Any) -> Any:
            """The cuts' own page, which scrolls when there are more cards than the column holds.

            It is given the height its content needs, up to a share of the column, and the Fit
            panel below it takes the rest: a flow of ten cuts is what scrolls, and the card of the
            fit a reader has just kept is what must not.
            """
            made = widgets.QScrollArea()
            made.setWidgetResizable(True)
            made.setFrameShape(widgets.QFrame.Shape.NoFrame)
            made.setHorizontalScrollBarPolicy(core.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            made.setWidget(self.inner)
            made.setMinimumHeight(CUTS_LEAST)
            return made

        def _heightened(self) -> None:
            """Give the cuts the height their content needs, and the Fit panel what is left.

            A scroll area's own size hint is not the height of the page inside it, so the height
            is fixed rather than merely capped: a maximum leaves the layout free to give the cuts
            the 130 pixels a scroll area asks for, and a card of a kept cut then draws past the
            bottom of that and over the Fit panel's own heading. *Six rows of figures and the card
            they are on* is what the panel promises below, and it is the explorer's figures that
            make room for themselves - the cuts scroll when there are more of them than fit.
            """
            self.scroll.setFixedHeight(min(self.inner.sizeHint().height(), self._cuts_cap()))

        def _cuts_cap(self) -> int:
            """The most of the column the cut cards may take before they scroll instead.

            What the Fit panel below needs is not a number to guess at: it is the least its own
            parts add up to - a row, one row of tiles and a card of six figures - so the cuts are
            given what their content asks for and never more than the column has left over. A
            reader with nine cuts scrolls them; a reader with one keeps their fit's card whole.
            """
            spare = (int(self.height()) - int(self.explorer.minimumSizeHint().height())
                     - int(self.fit_heading.height()) - CUTS_SLACK)  # fmt: skip
            return max(min(int(self.height() * CUTS_SHARE), spare), CUTS_LEAST)  # fmt: skip

        def resizeEvent(self, event: Any) -> None:
            """A taller or shorter column: the cuts are given their height again."""
            super().resizeEvent(event)
            self._heightened()

        def _lay_out(self, widgets: Any) -> None:
            """The cuts, their answer and their cards: the page above the Fit panel.

            The cuts are a page of their own and not the top of one tall page: ten cards over the
            explorer make a column in which a kept fit's card is below the fold, and the reader
            who kept the fit to read its mean has to scroll for what they already asked for.
            """
            down = widgets.QVBoxLayout(self.inner)
            down.setContentsMargins(10, 10, 10, 6)
            down.setSpacing(6)
            down.addWidget(self.heading)
            across = widgets.QHBoxLayout()
            across.addWidget(self.box, 1)
            across.addWidget(self.keep_button)
            down.addLayout(across)
            down.addWidget(self.answer)
            down.addWidget(self.hint)
            down.addWidget(self.area)
            down.addStretch(1)

        def _connect(self) -> None:
            """Every gesture here: the debounce, *Keep*, the return in the box."""
            self.box.textEdited.connect(self._typed)
            self.box.returnPressed.connect(self._kept)
            self.keep_button.clicked.connect(self._kept)
            self.timer.timeout.connect(self._tried)

        # -- the cut being typed -----------------------------------------------------------

        def _typed(self, _text: str) -> None:
            """A keystroke: restart the wait, so that a word is counted once and not per letter."""
            self.timer.start()

        def _tried(self) -> None:
            """Count the cut now, and say what it keeps or why it does not read."""
            text = self.box.text()
            if not text.strip():
                self.answer.setText("")
                return
            with qtapp.busy():
                check = self.workbench.try_cut(text)
            self._answered(check)

        def _answered(self, check: Any) -> None:
            """One answer in the colour that suits it: the pass, or the refusal's sentence."""
            says = (f"passes {check.passed:,} of {check.total:,} ({check.fraction:.1%}) · "
                    "Return keeps it" if check.ok else check.message)  # fmt: skip
            self.answer.setObjectName("good" if check.ok else "bad")
            self.answer.setStyleSheet(f"color: {READS if check.ok else REFUSED}")
            self.answer.setText(says)

        def _kept(self) -> None:
            """*Keep*, or the return in the box: the cut joins the cards under its own name.

            The box is counted first, because *Keep* is pressed the instant the sentence reads
            well and the debounce may still be waiting: a reader who types a cut and presses the
            button in the same half second meant that cut, not the one before it.
            """
            text = self.box.text()
            with qtapp.busy():
                if text.strip():
                    self.workbench.try_cut(text)
                self.workbench.keep()
                self.box.clear()

        def focus_cut(self) -> None:
            """Ctrl+L: put the keyboard in the cut box, the box a reader comes back to."""
            self.box.setFocus(core.Qt.FocusReason.ShortcutFocusReason)
            self.box.selectAll()

        # -- the cards ---------------------------------------------------------------------

        def refresh(self) -> None:
            """Draw one card per kept cut, in the flow's order, and the explorer under them."""
            rows = self.workbench.cut_rows()
            self._cleared()
            for row in rows:
                self._added(Card(self, row))
            self.explored()

        def explored(self) -> None:
            """Fit every function again and put the kept study's card back: what the plot
            changed - a cut switched off, a region dragged - is a change to what is fitted.

            The cuts are measured again afterwards, because the card a kept fit is read from is
            part of what the Fit panel needs: a card taller than the six figures promised is a
            card the panel has taken room for, and the cuts give that room back.
            """
            self.explorer.refresh()
            self._heightened()

        def _cleared(self) -> None:
            """Take the old cards away: a flow that is only ever added to grows without end."""
            for card in self.cards:
                self.area.down.removeWidget(card)
                card.setParent(None)
                card.deleteLater()
            self.cards = []

        def _added(self, card: Any) -> None:
            """One card, at the foot of the flow, before the stretch that holds it up.

            Shown as it is added, because the height the panel is given is fixed from the page's
            size hint in the same breath: a card made a moment ago is not in that hint until
            something has shown it, so the panel would take the height it had *before* the card
            and draw the card cut in half by the Fit heading under it.
            """
            self.area.down.insertWidget(self.area.down.count() - 1, card)
            self.cards.append(card)
            card.show()

        def menu_for(self, name: str) -> Any:
            """The menu a card offers, built without showing it so that a test can press it."""
            held = self._row(name)
            if held is None:
                return None
            menu = widgets.QMenu(self.area)
            for label in ("Edit…", "Rename…", "Remove"):
                menu.addAction(label)
            menu.addSeparator()
            menu.addAction(f"Show all the other cuts ({max(len(self.cards) - 1, 0)})")
            self._wire(menu, held)
            return menu

        def _row(self, name: str) -> CutRow | None:
            """The kept cut called ``name``, as the flow counts it now."""
            return next((one for one in self.workbench.cut_rows() if one.name == str(name)), None)

        def _wire(self, menu: Any, held: CutRow) -> None:
            """Point each of the menu's four answers at what it does for this cut."""
            actions = menu.actions()
            actions[0].triggered.connect(lambda *_: self._edited(held, None))
            actions[1].triggered.connect(lambda *_: self._edited(held, held.name))
            actions[2].triggered.connect(lambda *_: self._removed(held))
            actions[4].triggered.connect(lambda *_: self._elsewhere(held))

        def _edited(self, held: CutRow, current: str | None) -> None:
            """*Edit…* asks for an expression, *Rename…* for a name: one dialog, two answers."""
            asked, taken = cursor_text(self.area, f"the cut {held.name}",
                                       held.expression if current is None else current)
            if not taken:
                return
            with qtapp.busy():
                if current is None:
                    self.workbench.edit_cut(held.name, expression=asked)
                else:
                    self.workbench.edit_cut(held.name, new_name=asked)

        def _removed(self, held: CutRow) -> None:
            """*Remove*: the cut leaves the flow, and every bar below it recounts."""
            with qtapp.busy():
                self.workbench.remove_cut(held.name)

        def _elsewhere(self, held: CutRow) -> None:
            """*Show all the other cuts*: the plotted expression under every cut but this one."""
            with qtapp.busy():
                self.show_plot(self.workbench.n_minus_one(held.name))

        def moved(self, name: str, index: int) -> None:
            """A card dropped at ``index``: the cut moves there and the whole flow recounts."""
            if not str(name):
                return
            with qtapp.busy():
                self.workbench.move_cut(str(name), int(index))

    return Inspector


_INSPECTOR: list[Any] = []
_CARD: list[Any] = []
_AREA: list[Any] = []


def Card(owner: Any, row: CutRow) -> Any:
    """One cut's card, its class built on the first call."""
    if not _CARD:
        _CARD.append(_card_class())
    return _CARD[0](owner, row)


def Cards(owner: Any) -> Any:
    """The column the cards stand in, its class built on the first call."""
    if not _AREA:
        _AREA.append(_area_class())
    return _AREA[0](owner)


def Inspector(workbench: Workbench, show_plot: Any, picture: Any) -> Any:
    """The inspector over one workbench, its class built on the first call."""
    if not _INSPECTOR:
        _INSPECTOR.append(_inspector_class())
    return _INSPECTOR[0](workbench, show_plot, picture)
