"""``xrdroot hist2workspace``: ROOT's program that makes RooFit models of histograms.

    $ xrdroot hist2workspace config/example.xml       # results/example_..._model.root
    $ xrdroot hist2workspace -v config/example.xml    # saying everything it does

The XML document names the channels' own documents, where their histograms are,
and the measurements to make of them; each measurement's workspace is written to
a file, and each channel's. The options, the output and what is refused are
ROOT's. A configuration that is wrong ends ROOT's program by an exception, so the
status is then what a shell gives for that, 134.
"""

from __future__ import annotations

import argparse
from typing import Any

from .tooling import Log, raw_parser

__all__ = ["add_parser", "run"]

#: A shell's status for a program that ``abort()`` ended, as an uncaught exception does.
ABORTED = 134


def add_parser(subparsers: Any) -> None:
    raw_parser(subparsers, "hist2workspace", "make RooFit workspaces of HistFactory's XML")


def run(args: argparse.Namespace) -> int:
    """Run the program; a configuration it cannot build is said, the sentence last."""
    from ..histfactory.program import hist2workspace
    from ..histfactory.systematics import HistFactoryError

    try:
        return hist2workspace(args.argv)
    except HistFactoryError as why:
        Log("hist2workspace").error(str(why))
        return ABORTED
