"""``RNTupleJoinTable``: which entry of a secondary RNTuple a set of key values is at.

A join table is what an RNTuple processor joins on: it is told the fields whose
values identify an entry - a run number and an event number, say - and then, for
each secondary page source it is given, reads those fields of every entry and
keeps what entry each set of values is at. Processing a primary entry then costs
one lookup rather than a scan of the secondary.

ROOT allows only integral join fields, because a key is compared as a number and
nothing else is exact; a string or a class is refused where the source is added,
in a sentence naming the field and its type.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .metrics import _field_named
from .model import RException

__all__ = ["RNTupleJoinTable", "kInvalidNTupleIndex"]

#: ``ROOT::kInvalidNTupleIndex``: what a lookup that found nothing answers, as ROOT does.
kInvalidNTupleIndex = 2**64 - 1

#: The types a join field may have: ROOT's integral types, and ``bool`` with them.
INTEGRAL = frozenset({
    "bool", "char", "signed char", "unsigned char", "short", "unsigned short",
    "int", "unsigned int", "long", "unsigned long", "long long", "unsigned long long",
    "std::int8_t", "std::uint8_t", "std::int16_t", "std::uint16_t",
    "std::int32_t", "std::uint32_t", "std::int64_t", "std::uint64_t",
    "std::byte",
})  # fmt: skip


def _value(held: Any) -> Any:
    """The value a join key was given: a translated ``&x`` is a cell holding it."""
    return getattr(held, "value", held)


class RNTupleJoinTable:
    """``ROOT::RNTupleJoinTable``: the key values of each entry, kept by one or more sources."""

    def __init__(self, fields: Any) -> None:
        self._fields = [str(name) for name in fields]
        #: What entry each set of join values is at, gathered from every source added.
        self._entries: dict[tuple[Any, ...], int] = {}

    def __repr__(self) -> str:
        return f"<RNTupleJoinTable on {', '.join(self._fields)}>"

    @staticmethod
    def Create(fields: Any) -> RNTupleJoinTable:
        """``Create({field, ...})``: a table joining on those fields of a secondary RNTuple."""
        return RNTupleJoinTable(fields)

    def Add(self, source: Any) -> None:
        """``Add(pageSource)``: read the join fields of every entry of ``source``."""
        ntuple = _source_ntuple(source)
        schema = ntuple._store.schema
        for name in self._fields:
            _check_join_field(schema, name)
        for index, values in enumerate(_columns(ntuple, self._fields)):
            self._entries.setdefault(values, index)

    def GetEntryIndex(self, values: Any) -> int:
        """``GetEntryIndex({&v, ...})``: the entry those values are at, or ROOT's invalid index."""
        given = list(values)
        if len(given) != len(self._fields):
            raise RException(
                "number of value pointers must match number of join fields "
                f"({len(given)} given, {len(self._fields)} joined on)"
            )
        return self._entries.get(tuple(_value(held) for held in given), kInvalidNTupleIndex)


def _source_ntuple(source: Any) -> Any:
    """The RNTuple behind a page source, or behind a reader handed in its place.

    A source is attached first - twice is harmless, and a source a test made with a
    descriptor of its own is already attached - so that a caller need not remember
    which of ``Create`` and ``Attach`` left it readable.
    """
    attached = getattr(source, "Attach", None)
    if attached is not None:
        attached()
    opening = getattr(source, "_attached", None)
    if opening is not None:
        return opening()._ntuple
    return source._ntuple


def _check_join_field(schema: Any, name: str) -> None:
    """Refuse a join field that is not there, or is not of a type a key may be compared as."""
    field = _field_named(schema, name)
    if field is None:
        raise RException(f'cannot use field "{name}" in join table: it is not in the RNTuple')
    if str(field.type) not in INTEGRAL:
        raise RException(
            f'cannot use field "{name}" with type "{field.type}" in join table: '
            "only integral types are allowed"
        )


def _columns(ntuple: Any, names: Sequence[str]) -> Any:
    """Each entry's join values, one tuple per entry, read a field at a time."""
    return zip(*(_values(ntuple, name) for name in names), strict=True)


def _values(ntuple: Any, name: str) -> list[int]:
    """One field's values, every entry's, as whole numbers - how ROOT compares a key."""
    return [int(value) for value in ntuple[name].array(tagged=True)]
