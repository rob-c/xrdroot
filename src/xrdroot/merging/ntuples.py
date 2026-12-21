"""RNTuples merged and copied: every input's entries, read and written again.

The on-file schema determines the output even if the first input has no
entries. Rebuild logical fields in bounded batches so the writer can
recompress pages without losing the dictionary of a streamed class.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

import numpy as np

from pyntuple import fields as nodes
from pyntuple.schema import TYPE_CHECKSUM

from ..errors import UnsupportedFeatureError
from ..rntuple.writer import (
    ENCODINGS,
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

__all__ = ["NtupleMerge"]

#: How many entries an RNTuple is read at a time.
STEP = 100_000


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


def _batch(ntuple: RNTuple, start: int) -> dict[str, Any]:
    """Use variant tags even for alternatives with indistinguishable Python values."""
    stop = min(start + STEP, len(ntuple))
    return {
        n: _values(col, start, stop)
        for n, col in ntuple.fields.items()
        if col.node.field.source < 0
    }


class NtupleMerge:
    """One RNTuple being written from one or more read, each after the one before."""

    def __init__(
        self,
        directory: WritableDirectory,
        name: str,
        first: RNTuple,
        *,
        compression: tuple[str | None, int | None] | None = None,
    ) -> None:
        self.directory = directory
        self.name = name
        self.types = _layouts(first)
        self.description = first.description
        self.compression = compression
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

    def add(self, ntuple: RNTuple, where: str) -> None:
        """Take in one more RNTuple's entries, after those taken in before."""
        theirs = _layouts(ntuple)
        if theirs != self.types:
            differ = sorted(
                name
                for name in set(theirs) | set(self.types)
                if theirs.get(name) != self.types.get(name)
            )
            raise ValueError(
                f"the RNTuple {where} does not have the fields of the first one merged into "
                f"it ({', '.join(differ)} differ); RNTuples are merged only when their "
                f"fields are the same"
            )
        with _with_compression(self.directory, self.compression):
            written = self._declared(ntuple)
            for start in range(0, len(ntuple), STEP):
                written.extend(_batch(ntuple, start))

    def finish(self) -> None:
        """Finish the RNTuple under its own compression before the output file closes."""
        if self.written is None or self.compression is None:
            return
        file = self.directory._file
        with _with_compression(self.directory, self.compression):
            file._finished.add(id(self.written))
            self.written._finish()
