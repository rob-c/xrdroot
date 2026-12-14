"""A drawing in a file on its own: ``line->Write()``, and the ``TLine`` a key of one gives.

A pad's record holds what the pad draws, and :mod:`.padfile` makes a record of each of those.
A drawing written by itself is the same record behind a key of its own, or in a branch, and is
made by the same code. Read back, its members are what a drawing here is, so the object is a
new one of its class given them - the bases' beside its own, since a drawing keeps them flat.
"""

from __future__ import annotations

import importlib
from functools import partial
from typing import Any

from ...writer import typed_members
from ..core.records import MEMBERS
from ..core.wrapping import flat_members, register_members, wrap
from .drawn import HEAP
from .padfile import drawn_entry, drawn_record
from .paves import TPave

#: The drawing classes whose objects ROOT writes by their members, as a file of them has them.
ALONE = (
    "TAnnotation", "TArc", "TArrow", "TBox", "TCrown", "TCurlyArc", "TCurlyLine", "TDiamond",
    "TEllipse", "TFrame", "TGaxis", "TLatex", "TLegend", "TLegendEntry", "TLine", "TMarker",
    "TMathText", "TPave", "TPaveLabel", "TPaveStats", "TPaveText", "TPolyLine", "TPolyMarker",
    "TText", "TWbox",
)  # fmt: skip


def _written(obj: Any, writer: Any) -> dict[str, Any]:
    """The members of a drawing on its own. A stats box has no histogram to point back at."""
    boxed = obj.classname == "TPaveStats"
    record = drawn_record(obj, fParent=None) if boxed else drawn_entry(obj, writer)
    return typed_members(record.classname, record.members)


def _read(classname: str, members: Any) -> Any:
    """The drawing a record's members describe, with any lines of text it holds made again."""
    made = getattr(importlib.import_module("xrdroot.pyroot"), classname)()
    made.members.update(flat_members(members))
    made.members["fBits"] = int(made.members["fBits"]) | HEAP
    if isinstance(made, TPave):
        made.placed_as_made()
    for held in ("fLines", "fPrimitives"):
        if held in made.members:
            made.members[held] = [_line(one) for one in made.members[held] or ()]
    return made


def _line(one: Any) -> Any:
    """One object a pave holds - a line of its text, an entry of a legend - as its class, and
    what an entry stands for as the namespace has it."""
    made = _read(one.classname, one.members)
    if "fObject" in made.members:
        made.members["fObject"] = wrap(made.members["fObject"])
    return made


for _name in ALONE:
    MEMBERS[_name] = _written
    register_members(_name, partial(_read, _name))
