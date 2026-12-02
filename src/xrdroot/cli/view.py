"""``xrdroot view``: a tree in a browser, as the analysis workbench.

    $ xrdroot view data.root                     # the file's only tree, on port 8050
    $ xrdroot view data.root events --port 8060  # one named tree, another port
    $ xrdroot view --session study.json          # a session saved from the page, reopened

The page is :mod:`xrdroot.gui.treeviewer`'s workbench: drag a region on the plot for a fit
range or a side-band window, keep cuts by name and switch them off while watching the flow,
fit a peak, subtract another branch's side bands, compare every branch before and after, read
the rows, and export the session as a ROOT macro that replays it — the cut flow, the pass, and
every study — together with the entries the selection keeps.

A tree is the one thing the page needs, so it is the file's only tree when none is named, as
``rootbrowse`` picks one; a file holding several is refused by name rather than guessed at.
The command prints the URL before it serves, because a page nobody can find is not a page.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

from ..errors import UnsupportedFeatureError

__all__ = ["PORT", "add_parser", "run"]

#: The port the workbench is served on unless ``--port`` says otherwise, Dash's own default.
PORT = 8050


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "view",
        help="serve a tree in the browser workbench, where a selection is found",
        description="Serve the tree viewer's workbench in a browser: the plot and the grid, "
        "the cut list with its cut flow, the peak fit, side-band and subtraction studies, the "
        "comparison of every branch, and the export of the session as a ROOT macro.",
    )
    parser.add_argument(
        "file", nargs="?", metavar="FILE", help="the ROOT file holding the tree"
    )
    parser.add_argument(
        "tree", nargs="?", metavar="TREE",
        help="the tree to browse; the file's only tree if omitted",
    )
    parser.add_argument(
        "--port", type=int, default=PORT, metavar="N",
        help=f"the port to serve on ({PORT} unless told)",
    )
    parser.add_argument(
        "--session", metavar="S.json",
        help="reopen a session saved from the page, instead of a file",
    )


def run(args: argparse.Namespace) -> int:
    """Serve the viewer the arguments name, print where it is, and return when it is closed."""
    from ..gui import treeviewer

    viewer = _viewer(args)
    app = treeviewer.serve(viewer)
    sys.stdout.write(f"the tree viewer is at http://127.0.0.1:{int(args.port)}/\n")
    app.run(port=int(args.port), debug=False)
    return 0


def _viewer(args: argparse.Namespace) -> Any:
    """The viewer the page is served over: the session named, or the file's tree.

    With no tree named the file's only tree is taken, and a file holding several is refused in
    a sentence naming them — which is what ``Directory.tree`` already answers, so the command
    keeps one spelling of that refusal rather than a second one that could drift from it.
    """
    from ..file import open_root
    from ..treeview import TTreeViewer

    if args.session and args.file:
        raise UnsupportedFeatureError(
            f"both {args.file!r} and a session are named, and a session already names the file it "
            "was made on; give the file to browse, or the session to reopen, not both"
        )
    if args.session:
        return TTreeViewer.open_session(args.session)
    if not args.file:
        raise UnsupportedFeatureError(
            "xrdroot view serves one tree and neither a file nor a session is named; give the "
            "file to browse, as `xrdroot view data.root`, or --session for a saved session"
        )
    return TTreeViewer(open_root(args.file).tree(args.tree))
