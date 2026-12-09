"""``xrdroot view``: the analysis workbench - a Qt window, or the page a browser shows.

    $ xrdroot view                              # the window, on its welcome page
    $ xrdroot view data.root                    # the window, on the file's only tree
    $ xrdroot view data.root --tree events      # one named tree
    $ xrdroot view --session study.json         # a session saved from the window, reopened
    $ xrdroot view data.root --web --port 8060  # the same workbench as a page, on another port

Without ``--web`` it is :mod:`xrdroot.gui.qtbench`, the window: files on the left, the plot in
the middle, the selection and the studies on the right, the rows and the ROOT macro below. With
``--web`` it is :mod:`xrdroot.gui.treeviewer`, the same workbench served by Dash to a browser,
which is the answer for a machine with no display - so a machine with no display is refused in a
sentence naming ``--web`` rather than by a window toolkit that aborts the process.

A tree is the one thing a *page* needs, so with ``--web`` the file's only tree is taken when
none is named, as ``rootbrowse`` picks one; a file holding several is refused by name rather than
guessed at. The window opens every file named and lets the Files panel choose between trees.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

from ..errors import UnsupportedFeatureError

__all__ = ["PORT", "add_parser", "run"]

#: The port the workbench is served on unless ``--port`` says otherwise, Dash's own default.
PORT = 8050

#: What the refusal says on a machine with no display: the option that still serves a workbench.
NO_DISPLAY = (
    "this machine has no display to open a window on, and the workbench is a window; serve it "
    "to a browser instead with `xrdroot view --web FILE`, which needs no display here"
)

#: What ``--web`` says when more than one file is named: one page shows one tree of one file.
ONE_FILE = (
    "xrdroot view --web serves one tree of one file, and {count} files are named: give the one "
    "file to serve, or leave --web off, when the window opens them all"
)


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "view",
        help="open the analysis workbench on a ROOT file - a window, or a page",
        description="Open the tree viewer's workbench: the plot, the cut list with its cut "
        "flow, the peak fit, side-band and subtraction studies, the comparison of every "
        "branch, and the export of the session as a ROOT macro. It is a native window, and "
        "--web serves the same workbench as a page for a machine with no display.",
    )
    parser.add_argument(
        "files", nargs="*", metavar="FILE",
        help="the ROOT files to open; with --web, exactly one, holding the tree to serve",
    )
    parser.add_argument(
        "--tree", metavar="NAME",
        help="the tree to show; a file's only tree if omitted",
    )
    parser.add_argument(
        "--session", metavar="S.json",
        help="reopen a saved session instead of, or after, the files named",
    )
    parser.add_argument(
        "--web", action="store_true",
        help="serve the workbench as a page in a browser instead of opening a window",
    )
    parser.add_argument(
        "--port", type=int, default=PORT, metavar="N",
        help=f"the port --web serves on ({PORT} unless told)",
    )
    parser.add_argument(
        "--budget", type=int, default=None, metavar="MB",
        help="memory budget in MiB for cached columns and masks (default 1024)",
    )


def run(args: argparse.Namespace) -> int:
    """Open the workbench the arguments name, and return when it is closed."""
    return _served(args) if args.web else _opened(args)


def _opened(args: argparse.Namespace) -> int:
    """The window: every file, the tree named, the session, and the loop until it closes."""
    from ..gui import qtbench
    from ..gui.browser import qt

    if not qt.has_display():
        raise UnsupportedFeatureError(NO_DISPLAY)
    budget_mb = getattr(args, "budget", None)
    if budget_mb is not None and int(budget_mb) > 0:
        qtbench.open_window(
            paths=list(args.files), tree=args.tree, session=args.session,
            budget=int(budget_mb) << 20,
        )
    else:
        qtbench.open_window(paths=list(args.files), tree=args.tree, session=args.session)
    return int(qt.run())


def _served(args: argparse.Namespace) -> int:
    """The page: the viewer built, the URL printed, and the server run until it is stopped."""
    from ..gui import treeviewer

    viewer = _viewer(args)
    app = treeviewer.serve(viewer)
    sys.stdout.write(f"the tree viewer is at http://127.0.0.1:{int(args.port)}/\n")
    app.run(port=int(args.port), debug=False)
    return 0


def _viewer(args: argparse.Namespace) -> Any:
    """The viewer the page is served over: the session named, or the one file's tree.

    With no tree named the file's only tree is taken, and a file holding several is refused in
    a sentence naming them — which is what ``Directory.tree`` already answers, so the command
    keeps one spelling of that refusal rather than a second one that could drift from it. With a
    tree named, a name that only one tree of the file has is enough, which is what
    ``Explorer.tree_key`` answers for both this command and the window.
    """
    from ..treeview import TTreeViewer

    if args.session and args.files:
        raise UnsupportedFeatureError(
            f"both {args.files[0]!r} and a session are named, and a session already names the "
            "file it was made on; give the file to browse, or the session to reopen, not both"
        )
    if args.session:
        return TTreeViewer.open_session(args.session)
    if not args.files:
        raise UnsupportedFeatureError(
            "xrdroot view serves one tree and neither a file nor a session is named; give the "
            "file to browse, as `xrdroot view data.root`, or --session for a saved session"
        )
    if len(args.files) > 1:
        raise UnsupportedFeatureError(ONE_FILE.format(count=len(args.files)))
    return _opened_on(args.files[0], args.tree)


def _opened_on(path: str, name: str | None) -> Any:
    """The viewer over the tree a file holds, named by ``--tree`` or the only one there is.

    A name counts as well as a path, for the reason the window's ``--tree`` does: an analysis
    file keeps its tree in a folder, and the reader who was told its name should not have to
    know which one. ``--web`` and the window then find a tree the same way, and refuse the same
    way when a name the file has twice cannot say which tree was meant.
    """
    from ..file import open_root
    from ..gui.bench.explorer import Explorer
    from ..treeview import TTreeViewer

    holder = Explorer()
    item = holder.open(path)
    if name is None:
        return TTreeViewer(open_root(path).tree())
    try:
        key = holder.tree_key(item.key, name)
    except UnsupportedFeatureError:
        holder.close(item.key)  # nothing is going to read the file, so say so now and not later
        raise
    viewer = TTreeViewer(holder.tree(key))
    viewer.session.tree = key.partition(":")[2]  # what TFile::Get takes, folder and all
    return viewer
