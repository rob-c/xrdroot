"""What an ``RNTupleReader`` prints: the summary box of ``PrintInfo`` and the JSON of ``Show``.

The box is ROOT's, 80 characters wide: the name and the number of entries,
then a line per field - a member's indented under its parent, numbered
``1.1`` - with each label padded to the longest one's width and three
more. ``Show`` writes an entry as ROOT's JSON does: numbers as the C++
stream it writes to prints them in its present state, strings in quotes,
``true`` and ``false``, a vector's items in brackets and a record's members
in braces.

``Show`` walks the descriptor's field tree, as ROOT's visitor does, so that a
member is named as the file names it - a base class's record being ``:_0`` to
ROOT, not the class it holds - and so that a ``std::byte`` member of a record
is written in hexadecimal like one outside a record.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from ...cppstd.streams import cout, ostream
from ...errors import UnsupportedFeatureError
from .fields import field_type, is_base

__all__ = ["Field", "field_tree", "info_text", "json_text"]

#: How wide ROOT's box is.
WIDTH = 80

#: The container types a file keeps as a run of ``first``/``second`` pairs, which ROOT's
#: JSON shows as a collection of ``{"_0": …, "_1": …}`` records rather than as an object.
PAIRS = ("std::map<", "std::multimap<", "std::unordered_map<", "std::unordered_multimap<")


class Field:
    """One field of a descriptor's tree, as ``Show`` walks it: ROOT's name for it - a base
    class's record being ``:_N`` - the schema's spelling of its type, and its members.

    The type is resolved to the type this layer reads a value of only where it is asked
    for, because a record's members are numerable from the schema alone and a field of a
    type nothing here models is still one ROOT shows.
    """

    __slots__ = ("kind", "members", "name", "spelling")

    def __init__(
        self, name: str, spelling: str = "", members: list[Field] | None = None, kind: Any = None
    ) -> None:
        self.name, self.spelling, self.members = name, spelling, members or []
        self.kind = _resolved(spelling) if kind is None else kind


def _resolved(spelling: str) -> Any:
    """The type a schema spelling names, and ``None`` for a type this layer reads no value
    of - which is still shown, its members from the schema's own tree."""
    try:
        return field_type(spelling)
    except UnsupportedFeatureError:
        return None


def field_tree(ntuple: Any) -> dict[str, Field]:
    """Every top-level field of an RNTuple, its members under it as the schema has them."""
    schema = ntuple._store.schema
    fields = schema.fields

    def shown(field: Any) -> Field:
        children = [shown(fields[child]) for child in field.children if child != field.id]
        return Field(field.name, field.type, children)

    return {field.name: shown(field) for field in schema.tops()}


def _boxed(text: str) -> str:
    return f"* {text:<{WIDTH - 4}} *\n"


def _shown_type(spelling: str) -> str:
    """A field's type as ``PrintInfo`` writes it beside its name, in brackets, or nothing.

    A projection, an untyped record and a collection made untyped - ROOT's
    ``RVectorField::CreateUntyped`` over a record - have no C++ type of their own: the file
    records none, and the writer here records the empty argument list a name would carry
    one in, ``std::vector<>``, which is no type any C++ line could spell. Either way the
    field is shown by its name alone, as ROOT shows it.
    """
    return "" if not spelling or spelling.endswith("<>") else f" ({spelling})"


def _rows(fields: list[Any], ids: list[int], prefix: str, depth: int) -> list[tuple[str, str]]:
    """Each field under ``ids`` and its members: its label, and its name and type."""
    rows = []
    for at, field_id in enumerate(ids, start=1):
        field = fields[field_id]
        number = f"{prefix}{at}"
        rows.append((f"{'  ' * depth}Field {number}", f"{field.name}{_shown_type(field.type)}"))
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


def _kind(node: Any) -> Any:
    """The type a node of the tree names, where it is one this layer reads values of."""
    return None if node is None else getattr(node, "kind", None)


def _scalar_value(value: Any, stream: ostream) -> str | None:
    """Format a JSON scalar (bool, number or string), or ``None`` for containers."""
    if isinstance(value, (bool, np.bool_)):
        return "true" if value else "false"
    if isinstance(value, (float, np.floating)):
        return stream.format(float(value))
    if isinstance(value, (int, np.integer)):
        return stream.format(int(value))
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return None


def _container_value(value: Any, stream: ostream, node: Any, kind: Any) -> str:
    """Format a record, map or sequence on one JSON line."""
    if isinstance(value, Mapping):
        if _is_pairs(kind):
            return _pairs(value, stream, kind)
        inside = ", ".join(
            f'"{name}": {_value(item, stream, member)}'
            for name, item, member in _members(value, node)
        )
        return "{" + inside + "}"
    under = getattr(kind, "item", None) or getattr(kind, "leaf", None)
    return "[" + ", ".join(_value(item, stream, under) for item in value) + "]"


def _value(value: Any, stream: ostream, node: Any = None) -> str:
    """One value as ROOT's JSON writes it on one line, as an item of a collection is: a
    record's members in braces, a collection's items in brackets.

    ``node`` is the field's type where it is known, which is what tells a ``std::byte``
    from the number it holds - ROOT's visitor writes a byte in hexadecimal, ``0x89`` - a
    ``std::bitset`` from the flags it holds, which ROOT writes as the bit string it is -
    and a map from the record it is stored as, which ROOT writes as its pairs.
    """
    if value is None:  # a std::unique_ptr that holds nothing shows as JSON's null
        return "null"
    kind = _kind(node)
    if getattr(kind, "cxx", "") == "std::byte":
        return f"0x{int(value) & 0xFF:02x}"
    if getattr(kind, "bits", 0):
        #: A reader hands the bits over lowest first, as the column stores them; ROOT
        #: prints a ``std::bitset``'s text with the highest bit first.
        return '"' + "".join("1" if flag else "0" for flag in reversed(value)) + '"'
    scalar = _scalar_value(value, stream)
    if scalar is not None:
        return scalar
    return _container_value(value, stream, node, kind)


def _is_pairs(kind: Any) -> bool:
    """Whether a container's items are ROOT's two-member records - a map's ``first``/``second``."""
    if str(getattr(kind, "cxx", "")).startswith(PAIRS):
        return True
    return bool(getattr(getattr(kind, "item", None), "product", False))


def _pairs(value: Mapping[Any, Any], stream: ostream, kind: Any) -> str:
    """A map as ROOT shows it: its pairs in key order, each a record of ``_0`` and ``_1``."""
    pair = getattr(kind, "item", None)
    ordered = sorted(value.items(), key=lambda item: item[0])
    as_records: list[str] = [_value({"_0": key, "_1": item}, stream, pair) for key, item in ordered]
    return "[" + ", ".join(as_records) + "]"


def _where(member: Any) -> str:
    """Where a reader puts a member's value: under its own name, and a base class's record
    under the class the reader read it as - which is the name ROOT's field tree gives it."""
    return str(member.spelling if is_base(member.name) else member.name)


def _members(value: Mapping[Any, Any], node: Any) -> list[tuple[str, Any, Any]]:
    """A record's members in the order ROOT's field tree has them: the name ROOT gives
    each, the value a reader found it at, and that member's field.

    The names come from the descriptor's tree where ``Show`` walked one, and from the
    values alone where it did not - ``json_text`` called by hand, as the tests of it do.
    """
    nodes = _nodes(node)
    if not nodes:
        return [(name, item, None) for name, item in value.items()]
    found = []
    for member in nodes:
        at = _where(member)
        if at in value:
            found.append((member.name, value[at], member))
    return found


def _nodes(node: Any) -> list[Any]:
    """A record's members as tree nodes, its type being the schema's or a parsed one."""
    members = getattr(node, "members", None) or ()
    if members and isinstance(members[0], tuple):  # a parsed record's ``(name, type)`` pairs
        return [Field(name, found.cxx, kind=found) for name, found in members]
    return list(members)


def _field(name: str, value: Any, level: int, stream: ostream, node: Any = None) -> str:
    """One field as ROOT's JSON writes it ``level`` deep: a record over a line per member,
    its closing brace indented as its name is - also when it has no members at all."""
    indent = "  " * level
    if not isinstance(value, Mapping) or _is_pairs(_kind(node)):
        return f'{indent}"{name}": {_value(value, stream, node)}'
    members = ",\n".join(
        _field(member, item, level + 1, stream, found)
        for member, item, found in _members(value, node)
    )
    inside = f"\n{members}\n" if members else ""
    return f'{indent}"{name}": {{{inside}{indent}}}'


def json_text(values: dict[str, Any], stream: ostream | None = None, tree: Any = None) -> str:
    """``Show(i)``'s JSON of one entry's values, by field name.

    ROOT writes each number to the stream it shows the entry on, so a number takes that
    stream's format state: after ``PrintInfo(kStorageDetails)`` has left ``std::cout``
    fixed at two places, a double shows as ``-0.15``.
    """
    stream = cout if stream is None else stream
    lines = ",\n".join(
        _field(name, value, 1, stream, None if tree is None else tree.get(name))
        for name, value in values.items()
    )
    return "{" + (f"\n{lines}\n" if lines else "") + "}\n"
