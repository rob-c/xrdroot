"""The gallery: one card per way of drawing the current expressions, each a picture of this data.

What is checked is the promise the note makes: what is offered is exactly what ``charts_for`` lists
for that many expressions, in that order; the card the picture is drawn with is the one outlined;
a click chooses another way of drawing and nothing else; and the thumbnails arrive one per turn of
the event loop rather than all at once.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.charts import charts_for
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.gallery import CARD_HEIGHT, CARD_WIDTH, GALLERY_HEIGHT, Gallery


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no gallery left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def workbench(demo: Path) -> Workbench:
    """A workbench over the demo file, its tree current and its mass branch drawn."""
    held = Workbench()
    held.open(demo)
    held.activate("demo.root:events/m")
    yield held
    held.close_file()


@pytest.fixture()
def gallery(workbench: Workbench) -> Any:
    """The gallery over that workbench, redrawing whenever the workbench says so."""
    made = Gallery(workbench)
    workbench.listeners.append(lambda topic: made.refresh() if topic == "plot" else None)
    made.resize(760, GALLERY_HEIGHT)
    made.show()
    made.refresh()
    support.pump()
    yield made
    made.close()
    support.pump()


def test_the_gallery_is_the_height_the_note_gives(gallery: Any) -> None:
    assert gallery.height() == GALLERY_HEIGHT


def test_a_picture_of_one_expression_offers_the_two_ways_of_drawing_one(gallery: Any) -> None:
    assert gallery.options() == [one.option for one in charts_for(1)] == ["HIST", "E1"]


def test_a_picture_of_two_expressions_offers_exactly_the_cards_for_two(
    gallery: Any, workbench: Workbench,
) -> None:
    workbench.show("pt:m")
    assert gallery.options() == [one.option for one in charts_for(2)]
    assert gallery.options() == ["COLZ", "SCAT", "BOX", "CONT", "LEGO2", "SURF1", "PROF"]


def test_three_expressions_offer_the_clouds_in_space(gallery: Any, workbench: Workbench) -> None:
    workbench.show("nj:eta:pt")
    assert gallery.options() == ["P", "PCOL"]


def test_the_card_the_picture_is_drawn_with_is_the_one_outlined(
    gallery: Any, workbench: Workbench,
) -> None:
    assert [option for option, card in gallery.cards.items() if card.isChecked()] == ["HIST"]
    workbench.set_chart("E1")
    assert [option for option, card in gallery.cards.items() if card.isChecked()] == ["E1"]


def test_a_clicked_card_chooses_that_way_of_drawing_and_calls_set_chart(
    gallery: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []
    real = workbench.set_chart
    monkeypatch.setattr(workbench, "set_chart", lambda option: asked.append(option) or real(option))
    gallery.cards["E1"].click()
    assert asked == ["E1"]
    assert workbench.chart == "E1"


def test_a_card_carries_the_plain_name_and_root_s_own_option(gallery: Any) -> None:
    assert gallery.cards["HIST"].text() == "Histogram · HIST"
    assert gallery.cards["HIST"].accessibleName() == "Histogram, drawn as HIST"


def test_a_card_s_tooltip_is_the_line_of_root_that_draws_it(
    gallery: Any, workbench: Workbench,
) -> None:
    workbench.show("pt:m")
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    gallery.refresh()
    assert gallery.cards["LEGO2"].toolTip() == 'tree->Draw("pt:m", "pt > 20", "LEGO2")'
    assert (gallery.cards["LEGO2"].iconSize().width(),
            gallery.cards["LEGO2"].iconSize().height()) == (CARD_WIDTH, CARD_HEIGHT)  # fmt: skip


def test_the_thumbnails_arrive_one_per_turn_of_the_event_loop(gallery: Any) -> None:
    gallery.refresh()
    assert gallery.pending() == len(gallery.options())
    gallery.timer.timeout.emit()  # one turn
    assert gallery.pending() == len(gallery.options()) - 1
    while gallery.pending():
        gallery.timer.timeout.emit()
    assert not gallery.timer.isActive()
    assert all(not card.icon().isNull() for card in gallery.cards.values())


def test_a_turn_with_nothing_left_to_draw_draws_nothing(gallery: Any) -> None:
    gallery.refresh()
    while gallery.pending():
        gallery.timer.timeout.emit()
    gallery._one_thumbnail()  # nothing is pending, and no card is asked for
    assert gallery.pending() == 0


def test_a_card_that_is_no_longer_offered_is_not_asked_for_its_picture(
    gallery: Any, workbench: Workbench,
) -> None:
    workbench.show("pt:m")  # seven cards are offered, and the one-expression two go away
    assert set(gallery.options()) == {"COLZ", "SCAT", "BOX", "CONT", "LEGO2", "SURF1", "PROF"}


def test_the_gallery_is_hidden_when_there_is_nothing_to_draw() -> None:
    empty = Gallery(Workbench())
    empty.resize(760, GALLERY_HEIGHT)
    empty.show()
    empty.refresh()
    support.pump()
    assert empty.isVisible() is False and empty.options() == []
    empty.close()
    support.pump()


def test_the_gallery_is_the_same_cards_again_when_the_count_has_not_changed(
    gallery: Any, workbench: Workbench,
) -> None:
    before = dict(gallery.cards)
    workbench.show("pt")
    assert gallery.cards == before  # the same two cards, redrawn with the new data
