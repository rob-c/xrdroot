"""The gallery: every way the current expressions can be drawn, each as a picture of this data.

"Show, then name" is the note's rule, and this is where it is kept: a card is a 108 by 66 thumbnail
of *this* selection drawn that way, its plain name and ROOT's own option beside it, and the chosen
card outlined in the accent. The thumbnails are drawn one per turn of the event loop after the pad
has been, so that choosing a branch is never held up by ten small pictures of it, and a card's
tooltip is the line of ROOT that would draw it - ``tree->Draw("time:mass", "", "LEGO2")``.
"""

from __future__ import annotations

from typing import Any

from ..bench.charts import charts_for
from ..bench.workbench import Workbench
from ..window import qt_modules
from .plot import thumbnail

__all__ = ["CARD_HEIGHT", "CARD_WIDTH", "GALLERY_HEIGHT", "Gallery"]

#: The size of the picture on a card, and of the card itself: the picture, its plain name and
#: ROOT's option in one line beneath it.
CARD_WIDTH, CARD_HEIGHT = 108, 66
CARD_SIZE = (118, 98)

#: The height the gallery takes under the pad: a card and the margin either side of it.
GALLERY_HEIGHT = 112


def _card(core: Any, gui: Any, widgets: Any, chart: Any, owner: Any) -> Any:
    """One card: a thumbnail over the chart's two names, tickable because it is one of a set."""
    made = widgets.QToolButton()
    made.setObjectName("chart")
    made.setCheckable(True)
    made.setAutoExclusive(True)
    made.setToolButtonStyle(core.Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    made.setIconSize(core.QSize(CARD_WIDTH, CARD_HEIGHT))
    made.setFixedSize(*CARD_SIZE)
    made.setText(f"{chart.name} · {chart.option}")
    made.setAccessibleName(f"{chart.name}, drawn as {chart.option}")
    made.clicked.connect(lambda *_: owner.choose(chart.option))
    return made


def _gallery_class() -> Any:
    """The gallery's ``QWidget``, built the first time a window is made."""
    core, gui, widgets = qt_modules()

    class Gallery(widgets.QWidget):  # type: ignore[misc, name-defined]
        """One card per way of drawing the current expressions, the current one outlined."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.setObjectName("gallery")
            self.setFixedHeight(GALLERY_HEIGHT)
            self.workbench = workbench
            #: The cards by ROOT's option, in the gallery's order, and the ones not yet drawn.
            self.cards: dict[str, Any] = {}
            self._pending: list[str] = []
            self._across = widgets.QHBoxLayout(self)
            self._across.setContentsMargins(6, 4, 6, 4)
            self._across.setSpacing(6)
            self._across.addStretch(1)
            self.timer = core.QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.setInterval(0)
            self.timer.timeout.connect(self._one_thumbnail)

        # -- what is offered ----------------------------------------------------------------

        def options(self) -> list[str]:
            """ROOT's options the gallery is offering, in the order the cards are laid out."""
            return list(self.cards)

        def refresh(self, plotted: Any = None) -> None:
            """Offer the ways of drawing *this* many expressions, mark the chosen one, redraw.

            ``plotted`` is the picture the pad has just been given, when it has one: a picture
            with nothing in it - a refusal - has no way of drawing to offer, and asking the
            workbench for the data again would be a second draw of the same tree.
            """
            data = self.workbench.plot_data if plotted is None else plotted
            offered = (charts_for(len(self.workbench.axes))
                       if self._drawable() and not data.empty else ())  # fmt: skip
            wanted = [str(one.option) for one in offered]
            self.setVisible(bool(wanted))
            if wanted != self.options():
                self._rebuild(offered)
            self._marked()
            self._tipped()
            self._pending = wanted
            self._schedule()

        def _drawable(self) -> bool:
            """Whether there is a picture to offer a way of drawing at all."""
            return self.workbench.viewer is not None and bool(self.workbench.expression)

        def _rebuild(self, offered: Any) -> None:
            """Take the old cards away and lay out one per offering, in the note's order."""
            for card in self.cards.values():
                card.setParent(None)
                card.deleteLater()
            self.cards = {}
            for chart in offered:
                made = _card(core, gui, widgets, chart, self)
                self._across.insertWidget(self._across.count() - 1, made)
                self.cards[chart.option] = made

        def _root_line(self, option: str) -> str:
            """What a card's tooltip says: the line of ROOT that draws this, cut included."""
            cut = self.workbench.viewer.cut if self.workbench.viewer is not None else ""
            return f'tree->Draw("{self.workbench.expression}", "{cut}", "{option}")'

        def _marked(self) -> None:
            """Outline the card the picture is drawn with, and only that one."""
            chosen = self.workbench.chart
            for option, card in self.cards.items():
                card.setChecked(option == chosen)

        def _tipped(self) -> None:
            """Say, on every card, the line of ROOT that would draw it - cut and all, which
            changes as a cut is kept without any card being replaced."""
            for option, card in self.cards.items():
                card.setToolTip(self._root_line(option))

        # -- the thumbnails, one per turn of the loop --------------------------------------

        def _schedule(self) -> None:
            """Ask the loop for the first thumbnail, and stop asking when there is none left."""
            if self._pending and not self.timer.isActive():
                self.timer.start()

        def _one_thumbnail(self) -> None:
            """Draw one card's picture from the workbench's own preview of it."""
            if not self._pending:
                return
            option = self._pending.pop(0)
            self.cards[option].setIcon(gui.QIcon(gui.QPixmap.fromImage(
                thumbnail(self.workbench.preview(option), CARD_WIDTH, CARD_HEIGHT))))
            if self._pending:
                self.timer.start()
            else:
                self.timer.stop()

        def pending(self) -> int:
            """How many thumbnails are still to be drawn: what a test counts down."""
            return len(self._pending)

        # -- the click ---------------------------------------------------------------------

        def choose(self, option: str) -> Any:
            """A card was clicked: the same expressions, drawn that way."""
            return self.workbench.set_chart(option)

    return Gallery


_GALLERY: list[Any] = []


def Gallery(workbench: Workbench) -> Any:
    """The gallery over one workbench, its class built on the first call."""
    if not _GALLERY:
        _GALLERY.append(_gallery_class())
    return _GALLERY[0](workbench)
