"""RNTuples merged and copied: every input's entries, read and written again.

The on-file schema determines the output even if the first input has no
entries. Rebuild logical fields in bounded batches so the writer can
recompress pages without losing the dictionary of a streamed class. What a
source may say that the first did not is ROOT's own merging mode's to decide:
``Filter``, ``Strict`` or ``Union``.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

import numpy as np

from pyntuple import fields as nodes
from pyntuple.schema import TYPE_CHECKSUM

from ..errors import UnsupportedFeatureError
from ..rntuple.writer import (
    ENCODINGS,
    FUNDAMENTALS,
    LOW_PRECISION,
    ArraySpec,
    CollectionSpec,
    LowPrecisionSpec,
    RecordSpec,
    StreamerSpec,
    VariantSpec,
    WrapperSpec,
)

if TYPE_CHECKING:  # pragma: no cover - for the type checker, not for running
    from ..rntuple import RNTuple, WritableRNTuple
    from ..writer import WritableDirectory

__all__ = ["FILTER", "STRICT", "UNION", "NtupleMerge", "NtupleMergeRefusal"]

#: How many entries an RNTuple is read at a time.
STEP = 100_000

#: ROOT's three merging modes, as ``ROOT::Experimental::Internal::ENTupleMergingMode``
#: numbers them.
FILTER, STRICT, UNION = 0, 1, 2

#: The C++ type a string field holds, as a field's type name spells it.
STRING = "std::string"


class NtupleMergeRefusal(ValueError):
    """A source a merge will not take in, in the words ROOT's own merger refuses it in."""


def _listed(head: str, fields: Mapping[str, str]) -> str:
    """ROOT's report of the fields it names: the sentence, then each field's name and type."""
    return head + "".join(f"\n  {name} : {kind}" for name, kind in fields.items())


def _fields_only_in(one: Mapping[str, str], other: Mapping[str, str]) -> dict[str, str]:
    """The fields of one schema the other has not, by name and C++ type."""
    return {name: kind for name, kind in one.items() if name not in other}


def _incompatible(one: Mapping[str, str], other: Mapping[str, str]) -> str | None:
    """Why a field both schemas have is not the same field, in ROOT's words, or ``None``."""
    for name, kind in one.items():
        theirs = other.get(name)
        if theirs is not None and theirs != kind:
            return (f"Field `{name}` has a type incompatible with a previously-seen field "
                    f"with the same name: (old: {kind}, new: {theirs})")  # fmt: skip
    return None


def _refusal(one: Mapping[str, str], other: Mapping[str, str], mode: int) -> str | None:
    """Why a source is not the model's, as ROOT's merger reports it, or ``None``.

    A shared field of another C++ type is refused whatever the mode, its pages not being
    the model's to read; a field of the model the source does not have is refused in
    ``Filter`` and ``Strict`` alike, and ``Strict`` refuses a source field the model does
    not have as well. ``Union`` has nothing to refuse: it widens the model instead.
    """
    why = _incompatible(one, other)
    if why is not None:
        return why
    if mode == UNION:
        return None
    missing = _fields_only_in(one, other)
    if missing:
        return _listed("Source RNTuple is missing the following fields:", missing)
    extra = _fields_only_in(other, one)
    if mode != STRICT or not extra:
        return None
    return _listed("Source RNTuple has extra fields that the destination RNTuple doesn't "
                   "have:", extra)  # fmt: skip


def _default_values(name: str, kind: str, count: int) -> Any:
    """``count`` values of a field's type, for a source that has none of that field.

    ROOT's union merge gives the entries of a source that has no field of the model's the
    type's default value, which is zero for a number and empty for a string. A default of
    any other type is a guess about a layout, and a guess is refused rather than written.
    """
    dtype = FUNDAMENTALS.get(kind)
    if dtype is not None:
        return np.zeros(count, dtype)
    if kind == STRING:
        return [""] * count
    raise UnsupportedFeatureError(
        f"a union merge gives the entries of a source that has no {name!r} field the "
        f"default value of a {kind}, and this merge writes the default of a number and of "
        f"a string only; merge that source in Filter mode, where its extra fields are "
        f"passed over"
    )


@contextmanager
def _with_compression(
    directory: WritableDirectory, setting: tuple[str | None, int | None] | None
) -> Iterator[None]:
    """Run an RNTuple write step under an override compression, restoring the file's own."""
    if setting is None:
        yield
        return
    file = directory._file
    saved = (file._algorithm, file._level)
    file._algorithm, file._level = setting
    try:
        yield
    finally:
        file._algorithm, file._level = saved


#: Column encoding names in the writer's vocabulary.
PRECISION = {value: key for key, value in LOW_PRECISION.items()}


def _source_path(schema: Any, index: int) -> str:
    """Projection targets have local field numbers which can differ between inputs."""
    parts = []
    while index >= 0:
        field = schema.fields[index]
        parts.append(field.name)
        if field.top:
            break
        index = field.parent
    return ".".join(reversed(parts))


def _layout_of(schema: Any, field: Any) -> tuple[Any, ...]:
    """Two fields of the same C++ type can have different members or storage roles."""
    children = tuple(_layout_of(schema, schema.fields[i]) for i in field.children)
    return (
        field.name,
        field.type,
        field.role,
        field.array_size,
        field.type_version,
        field.checksum,
        _source_path(schema, field.source),
        children,
    )


def _layouts(ntuple: RNTuple) -> dict[str, tuple[Any, ...]]:
    return {n: _layout_of(ntuple._store.schema, col.node.field) for n, col in ntuple.fields.items()}


def _stamp(field: Any) -> tuple[int, int] | None:
    return (field.type_version, field.checksum) if field.flags & TYPE_CHECKSUM else None


def _declaration(node: Any, schema: Any) -> Any:
    """Retain the physical representation of records and the type of an empty collection."""
    field = node.field
    if isinstance(node, nodes.Wrapper):
        return WrapperSpec(
            field.type, _declaration(node.inner, schema), node.inner.field.name, _stamp(field)
        )
    if field.role == nodes.STREAMER:
        return StreamerSpec(field.type, _stamp(field))
    if isinstance(node, nodes.Record):
        members = [(child.field.name, _declaration(child, schema)) for child in node.members]
        return RecordSpec(field.type, members, _stamp(field))
    if isinstance(node, nodes.Array):
        return ArraySpec(field.type, _declaration(node.item, schema), node.size)
    if isinstance(node, nodes.Collection):
        return CollectionSpec(field.type, _declaration(node.item, schema))
    if isinstance(node, nodes.Variant):
        return VariantSpec(*(_declaration(choice, schema) for choice in node.alternatives))
    return _scalar(node, schema)


def _scalar(node: Any, schema: Any) -> Any:
    if isinstance(node, (nodes.String, nodes.Bitset)) or node.field.type == "std::byte":
        return node.field.type
    if not isinstance(node, nodes.Leaf):
        raise UnsupportedFeatureError(
            f"Cannot merge the RNTuple field {node.field.name!r} of type {node.field.type!r}. "
            "Project it to a supported scalar or record before merging."
        )
    column = schema.columns[node.reps[0][0]]
    encoding = PRECISION.get(ENCODINGS[column.type].name)
    if encoding is None:
        return node.dtype
    return LowPrecisionSpec(node.dtype, encoding, column.bits, column.low, column.high)


def _project(written: WritableRNTuple, schema: Any) -> None:
    """A vector projection points at a collection and its item points at the member."""
    for field in schema.tops():
        if field.source >= 0:
            target = schema.fields[field.children[0]] if field.children else field
            written.project(field.name, field.type, _source_path(schema, target.source))


def _record_row(node: Any, row: Any) -> dict[str, Any]:
    """The reader names a base by its class. The writer needs its numbered field name."""
    values = row if isinstance(node, nodes.Tuple) else (row[name] for name in node.names)
    return {
        child.field.name: _row(child, value)
        for child, value in zip(node.members, values, strict=True)
    }


def _row(node: Any, value: Any) -> Any:
    """Adapt products recursively without losing a nullable or variant discriminator."""
    if value is None:
        return None
    if isinstance(node, nodes.Record):
        return _record_row(node, value)
    if isinstance(node, nodes.Variant):
        tag, selected = value
        return tag, _row(node.alternatives[tag], selected)
    if isinstance(node, nodes.Optional):
        return _row(node.item, value)
    if isinstance(node, nodes.Map):
        return [_record_row(node.item, pair) for pair in value.items()]
    if isinstance(node, (nodes.Collection, nodes.Array)):
        return [_row(node.item, item) for item in value]
    return value


def _values(column: Any, start: int, stop: int) -> Any:
    values = column.array(start, stop, tagged=True)
    if column.node.jagged or isinstance(values, np.ndarray):
        return values
    return [_row(column.node, row) for row in values]


def _batch(ntuple: RNTuple, start: int, names: set[str]) -> dict[str, Any]:
    """Use variant tags even for alternatives with indistinguishable Python values."""
    stop = min(start + STEP, len(ntuple))
    return {
        n: _values(col, start, stop)
        for n, col in ntuple.fields.items()
        if n in names and col.node.field.source < 0
    }


def _field_types(ntuple: RNTuple) -> dict[str, str]:
    return {n: col.node.field.type for n, col in ntuple.fields.items()}


class NtupleMerge:
    """One RNTuple being written from one or more read, each after the one before."""

    def __init__(
        self,
        directory: WritableDirectory,
        name: str,
        first: RNTuple,
        mode: int = FILTER,
        *,
        compression: tuple[str | None, int | None] | None = None,
    ) -> None:
        self.directory = directory
        self.name = name
        self.types = _field_types(first)
        self.layouts = _layouts(first)
        self.description = first.description
        self.compression = compression
        #: How a source whose fields are not these is taken in, as ROOT's mode says.
        self.mode = int(mode)
        self.written: WritableRNTuple | None = None

    def _declared(self, ntuple: RNTuple) -> WritableRNTuple:
        schema = ntuple._store.schema
        if self.written is None:
            fields = {
                n: _declaration(col.node, schema)
                for n, col in ntuple.fields.items()
                if col.node.field.source < 0
            }
            self.written = self.directory.rntuple(self.name, fields, description=self.description)
            _project(self.written, schema)
        retained = self.written.extra_type_info
        for info in schema.extra_type_info:
            if info not in retained:
                retained.append(info)
        return self.written

    def _widened(
        self, ntuple: RNTuple, theirs: Mapping[str, str], layouts: Mapping[str, tuple[Any, ...]]
    ) -> None:
        """The model grown by the fields only this source has, as ROOT's union merge does.

        A field added partway through is the writer's own late model extension: the
        entries written before it existed read as its type's default value, and the footer
        records what the header did not.
        """
        extra = _fields_only_in(theirs, self.types)
        if self.written is not None and extra:
            schema = ntuple._store.schema
            specs = {n: _declaration(ntuple.fields[n].node, schema) for n in extra}
            self.written.add_fields(specs)
        self.types = {**self.types, **extra}
        self.layouts = {**self.layouts, **{n: layouts[n] for n in extra}}

    def _under_every_field(self, batch: Mapping[str, Any], count: int) -> dict[str, Any]:
        """One source's values under every field the model holds.

        A union merge has fields this source has none of, and every entry the writer is
        given holds a value for each of them: the type's default, which is what those
        entries read as.
        """
        filled = dict(batch)
        for name, kind in self.types.items():
            if name not in filled and name not in self._projected():
                filled[name] = _default_values(name, kind, count)
        return filled

    def _projected(self) -> set[str]:
        return {name for name, layout in self.layouts.items() if layout[6]}

    def add(self, ntuple: RNTuple, where: str) -> None:
        """Take in one more RNTuple's entries, after those taken in before."""
        theirs = _field_types(ntuple)
        theirs_layouts = _layouts(ntuple)
        if theirs_layouts != self.layouts:
            refused = _refusal(self.types, theirs, self.mode)
            if refused is not None:
                raise NtupleMergeRefusal(refused)
            shared = set(self.types) & set(theirs)
            differ = sorted(n for n in shared if theirs_layouts[n] != self.layouts[n])
            if differ:
                raise NtupleMergeRefusal(
                    f"the RNTuple {where} does not have the fields of the first one merged into "
                    f"it ({', '.join(differ)} differ); RNTuples are merged only when their "
                    f"fields are the same"
                )
            self._widened(ntuple, theirs, theirs_layouts)
        names = set(self.types) & set(theirs)
        with _with_compression(self.directory, self.compression):
            written = self._declared(ntuple)
            for start in range(0, len(ntuple), STEP):
                count = min(STEP, len(ntuple) - start)
                written.extend(self._under_every_field(_batch(ntuple, start, names), count))

    def finish(self) -> None:
        """Finish the RNTuple under its own compression before the output file closes."""
        if self.written is None or self.compression is None:
            return
        file = self.directory._file
        with _with_compression(self.directory, self.compression):
            file._finished.add(id(self.written))
            self.written._finish()
