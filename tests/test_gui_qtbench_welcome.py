"""The welcome page: the four ways in, and the three lines that say how the window works.

It is the page a newcomer sees before a file is open, so what is checked is that every way in is
there, that each asks the window rather than opening anything itself, and that the recent files
are offered as links that do not grow without end.
"""

from __future__ import annotations

from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.welcome import HAVE_NONE, RECENT_HEADING, STEPS, TITLE, Welcome


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no page left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture()
def page() -> Any:
    """The welcome page, shown so that its widgets have a size."""
    made = Welcome()
    made.resize(900, 600)
    made.show()
    support.pump()
    yield made
    made.close()
    support.pump()


def _links(page: Any) -> list[str]:
    """The recent files offered, in the order they are offered."""
    from PySide6.QtWidgets import QPushButton

    return [one.text() for one in page.recent.findChildren(QPushButton)]


def test_the_page_carries_the_product_s_name_and_the_ways_in(page: Any) -> None:
    assert page.heading.text() == TITLE
    assert [page.open_button.text(), page.url_button.text(), page.demo_button.text()] == [
        "Open a file…", "Open a URL…", "Open the demo file"]
    for button in (page.open_button, page.url_button, page.demo_button):
        assert button.isVisible() and button.accessibleName() and button.toolTip()


def test_the_url_button_says_which_kinds_of_url_it_takes(page: Any) -> None:
    assert "root://" in page.url_button.toolTip() and "https://" in page.url_button.toolTip()


def test_the_three_gestures_are_the_window_s_own_order() -> None:
    assert STEPS == ("1. Click a branch to see it.",
                     "2. Drag across the plot to cut or fit.",
                     "3. Watch the ROOT macro write itself below.")


def test_each_way_in_asks_the_window_and_opens_nothing_itself(page: Any) -> None:
    asked: list[str] = []
    page.on_open.append(lambda: asked.append("open"))
    page.on_url.append(lambda: asked.append("url"))
    page.on_demo.append(lambda: asked.append("demo"))
    page.open_button.click()
    page.url_button.click()
    page.demo_button.click()
    assert asked == ["open", "url", "demo"]


def test_an_empty_recent_list_says_nothing_has_been_opened_here(page: Any) -> None:
    page.show_recent([])
    texts = [one.text() for one in page.recent.findChildren(type(page.heading))]
    assert texts == [HAVE_NONE]


def test_the_recent_files_are_links_that_say_their_whole_path(page: Any) -> None:
    page.show_recent(["/data/one.root", "/data/two.root"])
    assert _links(page) == ["one.root", "two.root"]
    names = [one.accessibleName() for one in page.recent.findChildren(
        __import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton)]  # fmt: skip
    assert names == ["open one.root", "open two.root"]


def test_clicking_a_recent_file_follows_the_path_it_already_knows(page: Any) -> None:
    asked: list[str] = []
    page.on_path.append(asked.append)
    page.show_recent(["/data/one.root"])
    from PySide6.QtWidgets import QPushButton

    page.recent.findChildren(QPushButton)[0].click()
    assert asked == ["/data/one.root"]


def test_a_second_recent_list_replaces_the_first_rather_than_growing(page: Any) -> None:
    page.show_recent(["/data/one.root", "/data/two.root"])
    page.show_recent(["/data/three.root"])
    assert _links(page) == ["three.root"]


def test_the_page_says_what_the_recent_files_are(page: Any) -> None:
    labels = [one.text() for one in page.findChildren(type(page.heading))]
    assert RECENT_HEADING in labels
