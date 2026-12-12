"""Drawing objects made again from the members a file kept of them.

A drawing class here is its members by ROOT's names, so one read back is the class with those
members and no constructor run: the bases a record nests - a ``TMarker``'s ``TAttMarker``, an
arrow's ``TLine`` - laid flat, as the class keeps them. A class with nothing drawn here by its
name is whatever the rest of the kit makes of its record.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from typing import Any

from ...canvas import Primitive
from ..core.wrapping import wrap
from .drawn import Drawn

__all__ = ["object_from"]


def object_from(item: Any, classname: str) -> Any:
    """What a list of drawn objects held, as the object the namespace draws."""
    if isinstance(item, Primitive):  # a drawing class read for what draws a saved canvas
        classname, item = item.classname, item.members
    kind = _drawing_class(classname)
    if kind is not None and isinstance(item, Mapping):
        made = kind.__new__(kind)
        made.members = flat(item)
        return made
    from ..core.records import _entry

    return _entry(wrap(item), classname)


def _drawing_class(classname: str) -> Any:
    """The drawing class of that name here, when there is one that is only its members."""
    found = getattr(importlib.import_module(__package__), classname, None) if classname else None
    return found if isinstance(found, type) and issubclass(found, Drawn) else None


def flat(members: Mapping[str, Any]) -> dict[str, Any]:
    """Every member by its name, whichever base of the class kept it."""
    found: dict[str, Any] = {}
    for name, value in members.items():
        if name[:1] == "T" and isinstance(value, Mapping):
            found.update(flat(value))
        else:
            found[name] = value
    return found
