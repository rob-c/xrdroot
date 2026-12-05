#!/usr/bin/env python3
"""Turn ROOT's ``etc/pdg_table.txt`` into the table xrdroot ships, once.

``TDatabasePDG::ReadPDGTable`` reads ROOT's file with ``fscanf``, a fixed set of fields a
line: the index, the name, the code and the anti column, then for a particle the class
number, the class name, the charge in units of |e|/3, the mass and the width in GeV, six
integers ROOT parses and does not keep, and the number of decay channels whose lines follow.
An antiparticle's line is its index, its name, its negative code and a fourth field nothing
else reads, and its particle's lines came before it.

Reading that file at run time would mean shipping a copy of it or needing a ROOT
installation, so it is turned into a tab-separated table here, once - the fields ROOT keeps
and the decay channels, one line each. Nothing needs ROOT to read the result.

With ROOT 6.40.04's file to hand:

    python tools/make_pdg_table.py ~/.local/root-oracle/etc/pdg_table.txt \\
        > src/xrdroot/pyroot/particles/pdg_table.tsv
"""

from __future__ import annotations

import sys
from pathlib import Path

#: What the generated table opens with, so a reader knows what a column is.
HEADER = """\
# xrdroot's particle table, made from ROOT 6.40.04's etc/pdg_table.txt by
# tools' make_pdg_table.py (read once; no ROOT is needed to read this file).
#
#   name  kf  anti  class  charge  mass  width  tracking
#   decay  type  branching  daughter-code ...
#
# 'anti' is 1 when the particle has an antiparticle; a particle's decay
# channels follow it, one line each, and an antiparticle's are ROOT's CPT
# conjugate of its own.
"""

#: How many fields a particle's line has before the count of its decay channels: the index,
#: the name, the code, the anti column, the class number, the class, the charge, the mass,
#: the width, isospin, i3, spin, flavour and the tracking code.
BEFORE_CHANNELS = 14


def _rows(path: str) -> list[list[str]]:
    """ROOT's file as fields, its comments and blank lines aside."""
    text = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    return [line.split() for line in text if line.strip() and not line.lstrip().startswith("#")]


def _particle_row(fields: list[str]) -> str:
    """One particle's row: what ROOT keeps of its line - an antiparticle's own four fields."""
    name, code, anti = fields[1], fields[2], fields[3]
    if int(code) < 0:
        return f"{name}\t{code}\t{anti}\n"
    charge, mass, width, tracking = fields[6], fields[7], fields[8], fields[13]
    return (f"{name}\t{code}\t{anti}\t{fields[5]}\t{charge}\t"
            f"{float(mass)!r}\t{float(width)!r}\t{tracking}\n")  # fmt: skip


def _decay_row(fields: list[str]) -> str:
    """One decay channel's row: PYTHIA's code, the branching ratio, the daughters' codes."""
    daughters = ",".join(fields[4 : 4 + int(fields[3])])
    return f"decay\t{fields[1]}\t{float(fields[2])!r}\t{daughters}\n"


def table(path: str) -> str:
    """The whole table, ROOT's file turned into this one's columns."""
    rows = _rows(path)
    text = HEADER
    at = 0
    while at < len(rows):
        fields = rows[at]
        text += _particle_row(fields)
        channels = int(fields[BEFORE_CHANNELS]) if int(fields[2]) > 0 else 0
        for step in range(1, channels + 1):
            text += _decay_row(rows[at + step])
        at += channels + 1
    return text


def main(argv: list[str]) -> int:
    """Write the table for the ROOT file named on the command line."""
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    sys.stdout.write(table(argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
