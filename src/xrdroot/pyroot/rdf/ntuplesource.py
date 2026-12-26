"""A frame's RNTuple with the columns ROOT's ``RNTupleDS`` adds beside its fields.

ROOT's data source over an RNTuple offers every field the file declares and, beside each
field that is a sequence, the column that counts its elements - ``R_rdf_sizeof_jets``, which
a frame also knows as ``#jets``. A collection of records gets one column per member, as
``VecElectron.pt`` is the ``ROOT::VecOps::RVec<float>`` of every electron's ``pt``, and that
column a count of its own. The file's own fields and a record's members are what the engine
reads; the counting columns and the members of a *collection* of records are made here, from
the rows the engine gives.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from ...rdf.sources import NTUPLES, Source, Table
from ...tree import Jagged
from ..stl import string
from .readers import RDataSource

__all__ = ["RNTupleDS", "RNTupleSource", "counted", "rntuple_source", "short_name",
           "size_name"]

#: What ROOT prefixes the size of a collection with: ``R_rdf_sizeof_var`` is ``#var``'s column.
SIZE_PREFIX = "R_rdf_sizeof_"

#: The C++ element type a projected member's values are of, by their NumPy dtype.
ELEMENTS = {"f4": "float", "f8": "double", "i1": "std::int8_t", "i2": "std::int16_t",
            "i4": "std::int32_t", "i8": "std::int64_t", "u1": "std::uint8_t",
            "u2": "std::uint16_t", "u4": "std::uint32_t", "u8": "std::uint64_t",
            "b1": "bool"}  # fmt: skip

#: How a field's C++ type says it is a sequence of something - what a count is offered of.
SEQUENCES = ("std::vector<", "ROOT::VecOps::RVec<", "RVec<", "ROOT::RVec<",
             "std::array<", "std::set<", "std::multiset<", "std::list<", "std::deque<",
             "std::map<", "std::unordered_map<")  # fmt: skip

#: What ROOT's name of a projected count starts with: the type of the count it holds.
CARDINALITY = "ROOT::RNTupleCardinality<"

#: The type ROOT gives a counting column: ``std::size_t`` renormalised, as ``typeid`` names it.
SIZE_TYPE = "std::uint64_t"

#: The element types that are a value of their own, so a sequence of them holds no member to
#: project: everything else a collection holds is a record.
PLAIN = ("bool", "char", "std::string", "std::byte")  # fmt: skip


def size_name(column: str) -> str:
    """The column that counts ``column``'s elements: ``R_rdf_sizeof_var`` for ``var``."""
    return f"{SIZE_PREFIX}{column}"


def short_name(column: str) -> str:
    """``#var``: the name ROOT's frame knows the counting column by."""
    return f"#{column}"


def counted(kind: str | None) -> bool:
    """Whether a column of this C++ type is a sequence, and so counted: however it nests."""
    return str(kind or "").rstrip("*& ").startswith(SEQUENCES)


#: The sequences a collection of records is written as: one column per member of an element.
RECORDS = ("std::vector<", "std::set<", "std::multiset<", "std::list<", "std::deque<")


def _element_of(kind: str) -> str:
    """The type a collection of this C++ type holds: ``Electron`` for ``std::vector<Electron>``."""
    if not kind.startswith(RECORDS) or not kind.endswith(">"):
        return ""
    inner = kind[kind.index("<") + 1 : -1].strip()
    return "" if inner.startswith(("std::", "RVec<")) else inner


def _is_record(kind: str) -> bool:
    """Whether a collection of this type holds records, whose members are columns too."""
    inner = _element_of(kind)
    if not inner or inner in PLAIN:
        return False
    from ..ntuple.fields import field_type

    try:
        return field_type(inner).members is not None
    except Exception:  # a type no field can be made of is no record to project
        return False


def _member_types(kind: str) -> dict[str, str]:
    """The C++ type of each member of a collection's record, as its dictionary declares it."""
    from ..ntuple.fields import field_type

    found = field_type(_element_of(kind))
    return {str(name): member.cxx for name, member in (found.members or ())}


def _renamed(kind: Any) -> str:
    """A field's type as ROOT's data source reports it: a projected count is the type it counts.

    ``ROOT::RNTupleCardinality<std::uint64_t>`` is a projected ``std::uint64_t`` field, and a
    frame reads the column as the count it is.
    """
    text = str(kind or "")
    if text.startswith(CARDINALITY) and text.endswith(">"):
        return text[len(CARDINALITY) : -1]
    return text


def _sequence_element(kind: str) -> str:
    """The type a sequence holds, however it is spelled; empty for anything else."""
    for head in SEQUENCES:
        if kind.startswith(head) and kind.endswith(">"):
            inner = kind[len(head) : -1].strip()
            return inner.rsplit(",", 1)[0].strip() if head == "std::array<" else inner
    return ""


def _converted_value(kind: str, value: Any) -> Any:
    """One row as ROOT reads it: records as objects, collections item by item."""
    element = _sequence_element(kind)
    if element and isinstance(value, list):
        return [_converted_value(element, item) for item in value]
    if _record_members(kind) is not None:
        made = _object(kind, value)
        return value if made is None else made
    return value


def _needs_objects(kind: str) -> bool:
    """Whether a type, or anything a sequence of it holds at any depth, is a record."""
    if _record_members(kind) is not None:
        return True
    element = _sequence_element(kind)
    return bool(element and _needs_objects(element))


def _converted(kind: str, rows: Any) -> Any:
    """Rows as ROOT reads them: a record as an object of its class, and a collection's
    elements too.

    The file holds a record's members, and ROOT hands a program the class's own object to
    read them from - ``e.pt``, not ``e["pt"]``. A class nobody here declared keeps its
    members alone, which is what the reader gives.
    """
    if _record_members(kind) is not None:
        return [row if (made := _object(kind, row)) is None else made for row in rows]
    if _needs_objects(kind):
        return [_converted_value(kind, row) for row in rows]
    return rows


def _object(kind: str, row: Any) -> Any:
    """One record's members as an object of its class, default-constructed."""
    if not isinstance(row, dict):
        return row
    from ..ntuple.fields import _default_object

    made = _default_object(kind)
    if made is None:
        return None
    for name, member in (_record_members(kind) or ()):
        if name in row:
            setattr(made, name, _values_as(member, row[name]))
    return made


def _values_as(kind: str, value: Any) -> Any:
    """One member's value as its own field's type reads it: a record as its object too."""
    element = _sequence_element(kind)
    if element and isinstance(value, list):
        return [_values_as(element, item) for item in value]
    made = _object(kind, value)
    return value if made is None else made


def _record_members(kind: str) -> tuple[tuple[str, str], ...] | None:
    """The members of a record's C++ type, and each one's type; ``None`` when it is no record."""
    if not kind or counted(kind):
        return None
    from ..ntuple.fields import field_type

    try:
        found = field_type(kind)
    except Exception:  # a type no field can be made of holds no record here
        return None
    if found.members is None:
        return None
    return tuple((str(name), member.cxx) for name, member in found.members)


def _member_of(item: Any, member: str) -> Any:
    """One element of a collection of records, read for the member ``member``."""
    if isinstance(item, dict):
        return item[member]
    return getattr(item, member)


def _item_members(item: Any) -> list[str]:
    """Member names exposed by a single element of a record collection."""
    if isinstance(item, dict):
        return [str(name) for name in item]
    layout = getattr(type(item), "_cxx_layout_", None)
    if layout is not None and len(layout) > 2:
        return [str(name) for name, *_ in layout[2]]
    return sorted(name for name in vars(item) if not name.startswith("_"))


def _members_of(rows: Any) -> list[str]:
    """The members a collection's elements hold, by the names a projection is written with."""
    for row in rows:
        for item in row:
            return _item_members(item)
    return []


def _project(rows: Any, member: str) -> Jagged:
    """A collection's elements' member as the ``RVec`` a frame reads: the values in one array
    and where each row of them starts, as every collection column holds them."""
    values: list[Any] = []
    offsets = [0]
    for row in rows:
        values.extend(_member_of(item, member) for item in row)
        offsets.append(len(values))
    return Jagged(np.asarray(values), np.asarray(offsets, dtype=np.int64))


def _lengths(rows: Any) -> np.ndarray:
    """How many elements each row holds, as ROOT's counting column holds one per entry."""
    if isinstance(rows, Jagged):
        return np.asarray(rows.lengths(), dtype=np.uint64)
    return np.asarray([len(row) for row in rows], dtype=np.uint64)


def _variable(kind: Any) -> bool:
    """Whether a field's type is, or holds, a sequence the file does not fix the length of."""
    if kind is None:
        return False
    return bool(kind.vector or kind.collection or (kind.array and _variable(kind.item)))


def _counted(kind: Any, row: Any) -> Any:
    """One entry's counts: the lengths of the innermost varying level, nested as ROOT nests.

    ROOT counts the level whose length the file does not fix - a ``std::vector``'s or an
    ``RVec``'s items - and nests that count under each element of the levels above it, so a
    ``std::vector<std::vector<float>>`` is counted by its rows' inner lengths and a
    ``std::array<RVec<int>,3>`` by its three ``RVec``s' lengths. A field with no such level
    is counted by its own length, which is its type's.
    """
    item = None if kind.vector else kind.item
    if _variable(item):
        return [_counted(item, each) for each in row]
    return len(row)


def _counts_inside(kind: Any) -> bool:
    """Whether a count of this field's items is itself a row of counts, as a nested one is."""
    return _variable(None if kind is None or kind.vector else kind.item)


def _counting_column(kind: Any, rows: Any) -> Any:
    """A counting column's values for a column's rows, as a frame reads a collection."""
    if not _counts_inside(kind):
        return _lengths(rows)
    counted = [_counted(kind, row) for row in rows]
    depth = _depth(counted[0]) if counted else 1
    if depth == 1:
        elements = [each for row in counted for each in row]
        offsets = np.concatenate([[0], np.cumsum([len(row) for row in counted])])
        return Jagged(np.asarray(elements, dtype=np.uint64),
                      offsets.astype(np.int64))
    return [_leaves(row) for row in counted]


def _depth(values: Any) -> int:
    """How many levels of rows one entry's counts hold: one for a row of numbers, two for a
    row of rows of them, ``std::vector<std::vector<float>>``'s counts."""
    found = 1
    while isinstance(values, list) and values and isinstance(values[0], list):
        found += 1
        values = values[0]
    return found


def _leaves(values: Any) -> Any:
    """A nested count with every innermost row an array, as a reader gives a nested collection."""
    if values and isinstance(values[0], list):
        return [_leaves(each) for each in values]
    return np.asarray(values, dtype=np.uint64)


def _as_rvec(kind: str) -> str:
    """Spell a projected collection member as ``ROOT::VecOps::RVec<T>``, at every depth."""
    if kind.startswith(("std::vector<", "ROOT::VecOps::RVec<", "ROOT::RVec<")) and kind.endswith(
        ">"
    ):
        return f"ROOT::VecOps::RVec<{_as_rvec(kind[kind.index('<') + 1 : -1])}>"
    return kind


def _ntuple_table(source: Any) -> Any:
    """The underlying ``RNTuple`` for a single-file ``Table`` or multi-file ``Joined``."""
    table = getattr(source, "table", None)
    if table is not None:
        return table
    parts = getattr(source, "parts", None)
    held = parts() if callable(parts) else ()
    return getattr(held[0], "table", None) if held else None


def _node_of(table: Any, name: str) -> Any:
    """Schema node for ``name`` inside ``table``, or ``None`` if unavailable."""
    if table is None or name not in table:
        return None
    return getattr(table[name], "node", None)


class RNTupleSource(Table):
    """An RNTuple read with ROOT's data-source columns beside the fields the file declares.

    The fields, a record's members and the rows are the engine's; what is here is the
    counting columns and the members of a collection of records, which ROOT's ``RNTupleDS``
    makes from the same rows.
    """

    data_source = NTUPLES
    owned = True

    def __init__(self, source: Source) -> None:
        self.source = source
        self._table = _ntuple_table(source)
        self._fields: list[str] = []
        self._types: dict[str, str] = {}
        self._projected: dict[str, str] = {}
        self._kinds: dict[str, Any] = {}
        self._counted: list[str] = []
        self._discover()

    @property
    def table(self) -> Any:
        return self._table

    def _discover(self) -> None:
        """Classify fields, untyped collections, projected members and counting columns."""
        raw_names = list(self.source.names())
        collection_parents = self._collection_parents(raw_names)
        for name in raw_names:
            kind = self._resolved_type(name, collection_parents)
            if kind is None:
                continue
            self._fields.append(name)
            self._types[name] = kind
        for name in self._fields:
            if not counted(self._types[name]):
                continue
            self._counted.append(name)
            if _is_record(self._types[name]):
                self._survey(name, self._types[name])
        for name in self._projected:
            if name not in self._counted and counted(self._projected[name]):
                self._counted.append(name)

    def _collection_parents(self, raw_names: list[str]) -> set[str]:
        """Top-level fields whose schema node is a collection."""
        parents: set[str] = set()
        for name in raw_names:
            if "." not in name and type(_node_of(self._table, name)).__name__ == "Collection":
                parents.add(name)
        return parents

    def _resolved_type(self, name: str, collection_parents: set[str]) -> str | None:
        """C++ type ROOT's ``RNTupleDS`` exposes for ``name``, or ``None`` if hidden."""
        kind = _renamed(self.source.cxx_type(name))
        head, dot, _ = name.partition(".")
        if dot and head in collection_parents:
            return _as_rvec(kind)
        if not kind:
            node = _node_of(self._table, name)
            if type(node).__name__ == "Collection":
                item = getattr(node, "item", None)
                item_type = getattr(item, "type", "") or getattr(
                    getattr(item, "field", None), "type", ""
                )
                if type(item).__name__ == "Record" and not item_type:
                    return None
                if item_type:
                    return f"ROOT::VecOps::RVec<{item_type}>"
        return kind

    def _survey(self, name: str, kind: str) -> None:
        """One column per member of ``name``, a collection of records."""
        members = _member_types(kind)
        if members:
            for member, element in members.items():
                self._projected[f"{name}.{member}"] = f"ROOT::VecOps::RVec<{element}>"
            return
        rows = self.source.read(name, 0, 1)
        for member in _members_of(rows):
            found = np.asarray(_project(rows, member).content).dtype.str[1:]
            element = ELEMENTS.get(found, "float")
            self._projected[f"{name}.{member}"] = f"ROOT::VecOps::RVec<{element}>"

    def _counting_type(self, name: str) -> str:
        """The type of a counting column: the count itself, or an ``RVec`` of the counts of a
        field whose own items are sequences."""
        counted = _counts_inside(self._kind(name))
        return f"ROOT::VecOps::RVec<{SIZE_TYPE}>" if counted else SIZE_TYPE

    def _kind(self, name: str) -> Any:
        """The field type of a column, for the counts its length decides."""
        if name not in self._kinds:
            from ..ntuple.fields import field_type

            try:
                self._kinds[name] = field_type(self._types.get(name, ""))
            except Exception:  # a column of no field type is counted by its rows alone
                self._kinds[name] = None
        return self._kinds[name]

    def names(self) -> list[str]:
        extra = [name for name in self._projected if name not in self._fields]
        return [*self._fields, *extra,
                *(size_name(name) for name in self._counted),
                *(short_name(name) for name in self._counted)]  # fmt: skip

    def readable(self) -> list[str]:
        """The columns read when nobody says which: a count is a data source's column, not a
        field a file holds."""
        extra = [name for name in self._projected if name not in self._fields]
        return [*self._fields, *extra]

    def ntuple_spec(self, name: str) -> Any:
        if name in self._fields:
            return self.source.ntuple_spec(name)
        return None

    @property
    def missing_file(self) -> str | None:
        """The chain member the loop finds missing, which this source is asked for."""
        return getattr(self.source, "missing_file", None)

    @missing_file.setter
    def missing_file(self, path: str | None) -> None:
        target: Any = self.source
        target.missing_file = path

    def __len__(self) -> int:
        return len(self.source)

    def boundaries(self) -> list[int]:
        return self.source.boundaries()

    def sample(self, index: int) -> Any:
        return self.source.sample(index)

    def expect(self, names: Sequence[str], entry: int) -> None:
        self.source.expect([name for name in names if name in self._fields], entry)

    def available(self, name: str, start: int, stop: int) -> Any:
        return self.source.available(name, start, stop)

    def cxx_type(self, name: str) -> str | None:
        if name in self._projected:
            return self._projected[name]
        if name in self._types:
            return self._types[name]
        if name.startswith((SIZE_PREFIX, "#")):
            return self._counting_type(name.removeprefix(SIZE_PREFIX).removeprefix("#"))
        return _renamed(self.source.cxx_type(name))

    def read(self, name: str, start: int, stop: int) -> Any:
        if name.startswith((SIZE_PREFIX, "#")):
            counted_name = name.removeprefix(SIZE_PREFIX).removeprefix("#")
            kind = self._kind(counted_name)
            rows = self.read(counted_name, start, stop)
            return _counting_column(kind, rows)
        if name in self._projected and name not in self._fields:
            collection, _, member = name.partition(".")
            return _project(self.source.read(collection, start, stop), member)
        return _converted(self._types.get(name, ""), self.source.read(name, start, stop))

    def describe(self) -> str:
        return self.source.describe()

    def close(self) -> None:
        self.source.close()

    def __del__(self) -> None:
        source = getattr(self, "source", None)
        if source is not None:
            try:
                source.close()
            except Exception:
                pass


def rntuple_source(name: Any, files: Any) -> RNTupleSource:
    """The RNTuple ``name`` in ``files``, as ROOT's ``RNTupleDS`` offers it to a frame."""
    from ...rdf.sources import open_named

    return RNTupleSource(open_named(str(name), files))


class RNTupleDS(RDataSource):
    """``ROOT::RDF::RNTupleDS``: the RNTuple ``name`` in ``files`` as a data source.

    ROOT's source is what a program hands a frame - ``RDataFrame(std::make_unique<RNTupleDS>(
    name, files))`` - and what it asks of it directly: every column the RNTuple holds, each
    with the type the file declares, counting columns and projected members included.
    """

    def __init__(self, name: Any, files: Any) -> None:
        from .frame import RDataFrame

        super().__init__()
        self._frame = RDataFrame(str(name), files)
        if not isinstance(self._xrd, RNTupleSource):
            self._frame.close()
            raise RuntimeError(f'RNTupleDS: "{name}" is not an RNTuple')
        self._files_count = self._frame.GetNFiles()
        #: ROOT lists a counting column by its long name alone; ``#var`` is a frame's.
        self._names = [col for col in self._xrd.names() if not col.startswith("#")]
        self._configured = False

    def GetLabel(self) -> str:
        return NTUPLES

    def GetTopLevelFieldNames(self) -> Any:
        from ..stl import std

        table = self._xrd.table
        names = [str(name) for name in table.keys()] if table is not None else []
        return std.vector("string")(names)

    @property
    def _xrd(self) -> Any:
        return self._frame._inner._graph.source

    def close(self) -> None:
        self._frame.close()

    def GetColumnNames(self) -> Any:
        """Every column the source offers, as ROOT lists them: a counting column by the name
        ``R_rdf_sizeof_var``, and not the ``#var`` a frame also knows it by."""
        from ..stl import std

        return std.vector("string")(self._names)

    def _types(self) -> dict[str, str]:
        return {name: str(self._xrd.cxx_type(name) or "") for name in self._names}

    def GetTypeName(self, name: Any) -> Any:
        """The type the file declares the column as, ROOT's own name for it."""
        if not self.HasColumn(name):
            raise RuntimeError(f'RNTupleDS: There is no column with name "{name}"')
        return string(self._types()[str(name)])

    def GetNFiles(self) -> int:
        return self._files_count

    def SetNSlots(self, slots: int) -> None:
        super().SetNSlots(slots)
        self._configured = True

    def _value(self, name: str, row: int) -> Any:
        """The slot's current row of a column, as the C++ type its reader names."""
        from ...rdf.values import Objects

        rows = self._xrd.read(name, row, row + 1)
        return rows.rows[0] if isinstance(rows, Objects) else rows[0]

    def _wrong_type(self, name: str, expected: str) -> str:
        return f'The type of column "{name}" is {expected} but a different one has been selected.'
