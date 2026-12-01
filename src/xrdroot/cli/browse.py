"""``xrdroot browse``: files opened in ROOT's browser window - ROOT's ``rootbrowse``.

    $ xrdroot browse hsimple.root          # the file under ROOT Files, ready to open
    $ xrdroot browse a.root b.root
    $ xrdroot browse                       # the browser on the working directory

Each file is opened as ``TFile::Open`` opens it, then a ``TBrowser`` window is
opened on the session and served until it is closed, as ``rootbrowse`` does
with ``gApplication->Run()``. A window needs somewhere to be shown: with no
display the command refuses, saying so.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

__all__ = ["add_parser", "run"]

#: The exit status when the browser cannot be opened.
TROUBLE = 2


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "browse",
        help="open files in the TBrowser window, as rootbrowse does",
        description="Open ROOT files and show them in ROOT's object browser window - its "
        "file tree, a canvas, an editor and a command prompt.",
    )
    parser.add_argument("files", nargs="*", metavar="FILE", help="ROOT files to open first")


def run(args: argparse.Namespace) -> int:
    """Open the files, open the browser, and serve it until its window is closed."""
    from ..gui.browser.qt import has_display
    from ..gui.browser.qt import run as serve
    from ..pyroot import TBrowser, TFile, gROOT

    if not has_display():
        sys.stderr.write(
            "xrdroot browse opens a window, and there is no display to show it on: set "
            "DISPLAY, or run with QT_QPA_PLATFORM=offscreen to open it unseen\n"
        )
        return TROUBLE
    for name in args.files:
        if TFile.Open(name) is None:
            sys.stderr.write(f"xrdroot browse: cannot open {name}\n")
            return TROUBLE
    gROOT.SetBatch(False)
    browser = TBrowser()
    status = serve()
    browser.Destructor()
    return status
