"""The welcome page: the pad's place before a file is open, and the four ways to begin.

The note's welcome page is the pad alone with the two side columns hidden, and it says the whole
of how the window works in three lines. What it offers is what a newcomer needs: a file of their
own, a file behind a URL, the demo file that needs no data, and the files opened last time - and a
file dropped anywhere on the window opens it, which is the fourth way and needs no button.
"""

from __future__ import annotations

import pathlib
from typing import Any

from ..window import qt_modules

__all__ = ["HAVE_NONE", "RECENT_HEADING", "STEPS", "TITLE", "Welcome"]

#: What the page calls itself: the product's name, in the note's own words.
TITLE = "xrdroot · the workbench"

#: What the page says above the files opened before.
RECENT_HEADING = "Opened recently"

#: What it says when there are none to offer.
HAVE_NONE = "no file has been opened here yet"

#: The three lines a newcomer reads before touching anything: every one of them is a gesture the
#: window has, in the order the window expects them.
STEPS = (
    "1. Click a branch to see it.",
    "2. Drag across the plot to cut or fit.",
    "3. Watch the ROOT macro write itself below.",
)

#: The tooltip of each way in: what it does in plain words, and the kind of path it takes.
TOOLTIPS = {
    "open": "open a ROOT file from this machine (Ctrl+O)",
    "url": "open a ROOT file behind a URL: root:// for an XRootD door, https:// for a web server",
    "demo": "write a small demo file beside the working directory and draw its distribution, "
            "which needs no data of one's own",
}


def _welcome_class() -> Any:
    """The page's ``QWidget``, built the first time a window is made."""
    _core, _gui, widgets = qt_modules()

    class Welcome(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The product's name, the ways in, the recent files and the three lines of how it works."""

        def __init__(self) -> None:
            super().__init__()
            self.setObjectName("welcome")
            #: What each way in means, which is the window's business: a page that opened files
            #: itself would be a second place that knows what a URL is and where a demo goes.
            self.on_open: list[Any] = []
            self.on_url: list[Any] = []
            self.on_demo: list[Any] = []
            self.on_path: list[Any] = []
            self.heading = self._heading(widgets)
            self.open_button = self._way_in(widgets, "Open a file…", "open", primary=True)
            self.url_button = self._way_in(widgets, "Open a URL…", "url")
            self.demo_button = self._way_in(widgets, "Open the demo file", "demo")
            self.recent = widgets.QWidget()
            self.recent_layout = widgets.QVBoxLayout(self.recent)
            #: What is offered now, so that a second list can take the first one away.
            self._shown: list[Any] = []
            self._column(widgets)

        def _heading(self, widgets: Any) -> Any:
            """The product's name, in the window's largest face."""
            made = widgets.QLabel(TITLE)
            made.setObjectName("crumb")
            made.setAlignment(_core.Qt.AlignmentFlag.AlignHCenter)
            return made

        def _way_in(self, widgets: Any, label: str, kind: str, primary: bool = False) -> Any:
            """One way in: a button, named so that a test can find it without its words."""
            made = widgets.QPushButton(label)
            made.setObjectName("primary" if primary else "way")
            made.setAccessibleName(label.rstrip("…"))
            made.setToolTip(TOOLTIPS[kind])
            made.setMinimumWidth(240)
            made.clicked.connect(lambda: self._told(kind))
            return made

        def _column(self, widgets: Any) -> None:
            """One narrow column, centred: a page reads as a page and not as a wall of controls."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(40, 40, 40, 40)
            down.setSpacing(10)
            down.addStretch(1)
            down.addWidget(self.heading, 0, _core.Qt.AlignmentFlag.AlignHCenter)
            down.addSpacing(10)
            for button in (self.open_button, self.url_button, self.demo_button):
                down.addWidget(button, 0, _core.Qt.AlignmentFlag.AlignHCenter)
            down.addSpacing(12)
            heading = widgets.QLabel(RECENT_HEADING)
            heading.setObjectName("dim")
            heading.setAlignment(_core.Qt.AlignmentFlag.AlignHCenter)
            down.addWidget(heading)
            down.addWidget(self.recent, 0, _core.Qt.AlignmentFlag.AlignHCenter)
            down.addSpacing(12)
            for line in STEPS:
                step = widgets.QLabel(line)
                step.setObjectName("dim")
                step.setAlignment(_core.Qt.AlignmentFlag.AlignHCenter)
                down.addWidget(step)
            down.addStretch(2)

        def _told(self, kind: str) -> None:
            """Hand one way in to whoever asked to hear it."""
            for listener in {"open": self.on_open, "url": self.on_url, "demo": self.on_demo}[kind]:
                listener()

        def show_recent(self, paths: list[str]) -> None:
            """Offer the files opened before as links, or say there are none to offer."""
            self._emptied()
            if not paths:
                self._offered(self._none())
                return
            for path in paths:
                self._offered(self._link(path))

        def _offered(self, made: Any) -> None:
            """Add one line to the list of files opened before, and remember that it is there."""
            self.recent_layout.addWidget(made)
            self._shown.append(made)

        def _emptied(self) -> None:
            """Take the old links away: a list that is only ever added to grows without end."""
            for held in self._shown:
                held.setParent(None)
                held.deleteLater()
            self._shown = []

        def _none(self) -> Any:
            """The line that says nothing has been opened here yet."""
            made = qt_modules()[2].QLabel(HAVE_NONE)
            made.setObjectName("dim")
            made.setAccessibleName(HAVE_NONE)
            return made

        def _link(self, path: str) -> Any:
            """One recent file: its name in the accent, its whole path in the tooltip."""
            name = pathlib.Path(path).name
            made = qt_modules()[2].QPushButton(name)
            made.setObjectName("link")
            made.setToolTip(path)
            made.setAccessibleName(f"open {name}")
            made.clicked.connect(lambda *_: self._followed(path))
            return made

        def _followed(self, path: str) -> None:
            """A recent file was clicked: the path is already known, so nothing is asked for."""
            for listener in self.on_path:
                listener(path)

    return Welcome


_PAGE: list[Any] = []


def Welcome() -> Any:
    """The welcome page, its class built on the first call."""
    if not _PAGE:
        _PAGE.append(_welcome_class())
    return _PAGE[0]()
