"""What an ``RNTupleReader`` prints: the summary box of ``PrintInfo`` and the JSON of ``Show``.

The box is ROOT's, 80 characters wide: the name and the number of entries,
then a line per field - a member's indented under its parent, numbered
``1.1`` - with each label padded to the longest one's width and three
more. ``Show`` writes an entry as ROOT's JSON does: numbers as the C++
stream it writes to prints them in its present state, strings in quotes,
``true`` and ``false``, a vector's items in brackets and a record's members
in braces.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from ...cppstd.streams import cout, ostream

__all__ = ["info_text", "json_text"]

#: How wide ROOT's box is.
WIDTH = 80


def _boxed(text: str) -> str:
    return f"* {text:<{WIDTH - 4}} *\n"


def _rows(fields: list[Any], ids: list[int], prefix: str, depth: int) -> list[tuple[str, str]]:
    """Each field under ``ids`` and its members: its label, and its name and type."""
    rows = []
    for at, field_id in enumerate(ids, start=1):
        field = fields[field_id]
        number = f"{prefix}{at}"
        typed = f" ({field.type})" if field.type else ""  # an untyped record or collection
        rows.append((f"{'  ' * depth}Field {number}", f"{field.name}{typed}"))
        children = [child for child in field.children if child != field_id]
        rows.extend(_rows(fields, children, f"{number}.", depth + 1))
    return rows


def info_text(ntuple: Any) -> str:
    """``PrintInfo()``'s summary box of an RNTuple's fields."""
    schema = ntuple._store.schema
    rows = _rows(schema.fields, [field.id for field in schema.tops()], "", 0)
    width = max((len(label) for label, _ in rows), default=0) + 3
    stars = "*" * WIDTH + "\n"
    text = "*" * 36 + " NTUPLE " + "*" * 36 + "\n"
    text += _boxed(f"N-Tuple : {ntuple.name}") + _boxed(f"Entries : {len(ntuple)}") + stars
    text += "".join(_boxed(f"{label:<{width}}: {what}") for label, what in rows)
    return text + stars


def _value(value: Any, stream: ostream, kind: Any = None) -> str:
    """One value as ROOT's JSON writes it on one line, as an item of a collection is: a
    record's members in braces, a collection's items in brackets.

    ``kind`` is the field's type where it is known, which is what tells a ``std::byte``
    from the number it holds: ROOT's visitor writes a byte in hexadecimal, ``0x89``.
    """
    if getattr(kind, "cxx", "") == "std::byte":
        return f"0x{int(value) & 0xFF:02x}"
    if isinstance(value, (bool, np.bool_)):
        return "true" if value else "false"
    if isinstance(value, (float, np.floating)):
        return stream.format(float(value))
    if isinstance(value, (int, np.integer)):
        return stream.format(int(value))
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, Mapping):
        inside = ", ".join(
            f'"{name}": {_value(item, stream, _member(kind, name))}'
            for name, item in value.items()
        )
        return "{" + inside + "}"
    under = getattr(kind, "item", None) or getattr(kind, "leaf", None)
    return "[" + ", ".join(_value(item, stream, under) for item in value) + "]"


def _member(kind: Any, name: str) -> Any:
    """The type of a record's member, where the record's type is known."""
    for member, found in getattr(kind, "members", None) or ():
        if member == name:
            return found
    return None


def _field(name: str, value: Any, level: int, stream: ostream, kind: Any = None) -> str:
    """One field as ROOT's JSON writes it ``level`` deep: a record over a line per member,
    its closing brace indented as its name is - also when it has no members at all."""
    indent = "  " * level
    if not isinstance(value, Mapping):
        return f'{indent}"{name}": {_value(value, stream, kind)}'
    members = ",\n".join(
        _field(member, item, level + 1, stream, _member(kind, member))
        for member, item in value.items()
    )
    inside = f"\n{members}\n" if members else ""
    return f'{indent}"{name}": {{{inside}{indent}}}'


def json_text(
    values: dict[str, Any], stream: ostream | None = None, kinds: Any = None
) -> str:
    """``Show(i)``'s JSON of one entry's values, by field name.

    ROOT writes each number to the stream it shows the entry on, so a number takes that
    stream's format state: after ``PrintInfo(kStorageDetails)`` has left ``std::cout``
    fixed at two places, a double shows as ``-0.15``.
    """
    stream = cout if stream is None else stream
    lines = ",\n".join(
        _field(name, value, 1, stream, None if kinds is None else kinds.get(name))
        for name, value in values.items()
    )
    return "{" + (f"\n{lines}\n" if lines else "") + "}\n"
