"""``xrdroot prepareHistFactory``: ROOT's script that lays out a place to run HistFactory in.

    $ xrdroot prepareHistFactory work            # work/config, work/data, work/results
    $ cd work && xrdroot hist2workspace config/example.xml

It copies the example configurations from ROOT's tutorials - ``ROOT_TUTORIAL_DIR``
says where those are - and the schema they name, and makes the example histograms
by running the tutorials' ``makeExample.C`` where it is started, as ROOT does.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Any

from .tooling import raw_parser

__all__ = ["add_parser", "run"]

#: The documents' schema, in ROOT's ``etc``.
SCHEMA = "HistFactorySchema.dtd"

#: The configurations copied: into ``config``, and into ``config/examples``.
EXAMPLE = ("example", "example_channel")
EXAMPLES = (
    "example_Expression",
    "example_Expression_channel",
    "example_ShapeSys",
    "example_ShapeSys_channel",
    "example_ShapeSys2D",
    "example_ShapeSys2D_channel",
    "example_DataDriven",
    "example_DataDriven_signalRegion",
    "example_DataDriven_controlRegion",
)

#: The files ``makeExample.C`` writes.
DATA = ("ShapeSys", "ShapeSys2D", "StatError", "dataDriven", "example")


def add_parser(subparsers: Any) -> None:
    raw_parser(subparsers, "prepareHistFactory", "lay out a directory for hist2workspace")


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _examples(tutorials: str) -> Path:
    """The tutorials' HistFactory directory, which everything copied is in."""
    found = Path(tutorials) / "roofit" / "histfactory"
    if not (found / "makeExample.C").is_file():
        raise FileNotFoundError(
            f"prepareHistFactory copies ROOT's HistFactory examples, and {found} does not have "
            "them; set ROOT_TUTORIAL_DIR to the tutorials directory of a ROOT source or "
            "installation"
        )
    return found


def _configurations(source: Path, config: Path, names: tuple[str, ...]) -> None:
    """The schema and the documents ``names``, copied into ``config``."""
    from ..pyroot.core.paths import ETC

    shutil.copy(ETC / SCHEMA, config)
    for name in names:
        shutil.copy(source / f"{name}.xml", config)


def run(args: argparse.Namespace) -> int:
    """Make the directories, copy the configurations and make the histograms."""
    from ..pyroot.core.paths import ETC, tutorials
    from . import main

    source = _examples(tutorials())
    _say(f"Using etcdir {ETC}")
    _say(f"Using tutorials dir {tutorials()}")
    if len(args.argv) == 1:
        place = Path(args.argv[0])
        _say(f"HistFactory workplace will be created in:  {args.argv[0]}")
    else:
        place = Path()
        _say("HistFactory workplace will be created in the current directory")
    _say("Creating directory structure...")
    for name in ("config/examples", "data", "results"):
        (place / name).mkdir(parents=True, exist_ok=True)
    _say("Copying skeleton configuration files...")
    _configurations(source, place / "config", EXAMPLE)
    _configurations(source, place / "config" / "examples", EXAMPLES)
    status = main(["root", "-b", "-q", str(source / "makeExample.C")])
    if status:
        return status
    for name in DATA:
        shutil.move(f"{name}.root", place / "data" / f"{name}.root")
    _say("Done!")
    return 0
