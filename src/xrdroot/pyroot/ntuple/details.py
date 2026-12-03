"""``PrintInfo(kStorageDetails)``: what an RNTuple's pages take, as ROOT's descriptor prints it.

ROOT's ``RNTupleDescriptor::PrintInfo`` sums every page of every physical
column - what it takes on disk, its locator's size, and what its elements take
in memory - over the whole RNTuple, per cluster and per column, and prints the
ratios as single-precision quotients with ``std::fixed`` and two or three
places. It sets those on the stream it writes to and never sets them back, so
whatever that stream prints next - a ``Show``, a macro's own ``std::cout <<
x`` - is fixed at two places too; the text here is written through the same
stream, with the same manipulators, so that it is.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...cppstd.streams import endl, fixed, ostream, setprecision, setw
from ...rntuple import encoding

__all__ = ["print_details", "memory_size", "qualified_name"]

#: The rules ROOT draws between the parts, sixty characters each.
DOUBLE, SINGLE, DOTTED = "=" * 60, "-" * 60, "." * 60

#: How many bytes one element takes in memory, for the column types where that is not what
#: it takes on disk: ROOT reads a float stored in fewer bits into a ``float``, and a
#: variant's switch into an ``RColumnSwitch`` of an index and a tag, padded to sixteen.
IN_MEMORY = {"Real16": 4, "Real32Trunc": 4, "Real32Quant": 4, "Switch": 16}


def memory_size(code: int) -> int:
    """What one element of the column type numbered ``code`` takes in memory: an offset
    is ROOT's 64-bit ``RColumnIndex`` whichever width the file keeps it in."""
    kind = encoding(code)
    if kind.index:
        return 8
    return IN_MEMORY.get(kind.name, int(kind.dtype.itemsize))


def qualified_name(fields: list[Any], field_id: int) -> str:
    """A field's name with its parents', dotted - ``v3.fX`` - as ROOT names a column's field."""
    field = fields[field_id]
    if field.top:
        return str(field.name)
    return qualified_name(fields, field.parent) + "." + str(field.name)


@dataclass
class _Column:
    """One physical column's totals over every cluster, and how ROOT labels it."""

    column: Any
    name: str
    index: int
    description: str
    elements: int = 0
    pages: int = 0
    stored: int = 0

    @property
    def key(self) -> tuple[str, int, int]:
        """ROOT's order: by field name, then representation, then the column's place in it."""
        return self.name, int(self.column.rep), self.index


@dataclass
class _Cluster:
    first: int
    entries: int
    pages: int = 0
    stored: int = 0
    memory: int = 0


@dataclass
class _Totals:
    pages: int = 0
    stored: int = 0
    memory: int = 0
    compression: int = -1


def _clusters(store: Any) -> Iterator[Any]:
    for group in range(len(store.groups)):
        yield from store.clusters(group)


def _labelled(schema: Any, column: Any) -> _Column:
    field = schema.fields[column.field]
    index = field.columns[column.rep].index(column.id)
    return _Column(column, qualified_name(schema.fields, column.field), index, field.description)


def _gathered(store: Any) -> tuple[list[_Column], list[_Cluster], _Totals]:
    """Every column's and every cluster's pages added up, and the RNTuple's in all."""
    schema = store.schema
    columns = [_labelled(schema, column) for column in schema.columns]
    clusters, totals = [], _Totals()
    for cluster in _clusters(store):
        made = _Cluster(int(cluster.first_entry), int(cluster.entries))
        for info, pages in zip(columns, cluster.columns, strict=False):
            _add(info, pages, made, totals)
        clusters.append(made)
    clusters.sort(key=lambda one: one.first)
    return sorted(columns, key=lambda one: one.key), clusters, totals


def _add(info: _Column, pages: Any, cluster: _Cluster, totals: _Totals) -> None:
    """One column's pages in one cluster, counted wherever ROOT counts them."""
    if pages.suppressed:
        return
    if totals.compression == -1:
        totals.compression = int(pages.compression)
    size = memory_size(info.column.type)
    stored, memory = sum(pages.sizes), size * sum(pages.counts)
    info.elements += sum(pages.counts)
    info.pages += len(pages.counts)
    info.stored += stored
    cluster.pages += len(pages.counts)
    cluster.stored += stored
    cluster.memory += memory
    totals.pages += len(pages.counts)
    totals.stored += stored
    totals.memory += memory


def _ratio(top: int, bottom: int) -> float:
    """``float(top) / float(bottom)`` in single precision, as ROOT divides - a page-less
    RNTuple's being C++'s ``inf`` or ``nan`` rather than an error."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return float(np.float32(top) / np.float32(bottom))


def print_details(ntuple: Any, out: ostream) -> None:
    """The storage details of ``ntuple`` written to ``out``, line for line as ROOT's."""
    store = ntuple._store
    columns, clusters, totals = _gathered(store)
    _summary(ntuple, store, totals, out)
    out << SINGLE + "\n" << "CLUSTER DETAILS\n" << SINGLE << endl
    for number, cluster in enumerate(clusters):
        _cluster(number, cluster, out)
    out << SINGLE + "\n" << "COLUMN DETAILS\n" << SINGLE + "\n"
    for column in columns:
        _column(column, out)


#: The summary's lines under its rule: the label, what it shows, the unit after it, and for a
#: ratio how many places ``std::fixed`` gives it.
SUMMARY = (
    ("  # Entries:        ", "entries", "", None),
    ("  # Fields:         ", "fields", "", None),
    ("  # Columns:        ", "columns", "", None),
    ("  # Alias Columns:  ", "aliases", "", None),
    ("  # Pages:          ", "pages", "", None),
    ("  # Clusters:       ", "clusters", "", None),
    ("  Size on storage:  ", "stored", " B", None),
    ("  Compression rate: ", "rate", "", 2),
    ("  Header size:      ", "header", " B", None),
    ("  Footer size:      ", "footer", " B", None),
    ("  Metadata / data:  ", "metadata", "", 3),
)

#: A cluster's lines under its entry range, each indented under the range's number.
CLUSTER = (
    ("            # Pages:         ", "pages", "", None),
    ("            Size on storage: ", "stored", " B", None),
    ("            Compression:     ", "rate", "", 2),
)

#: A column's lines under its name and type.
COLUMN = (
    ("    # Elements:          ", "elements", "", None),
    ("    # Pages:             ", "pages", "", None),
    ("    Avg elements / page: ", "per_page", "", None),
    ("    Avg page size:       ", "page_size", " B", None),
    ("    Size on storage:     ", "stored", " B", None),
    ("    Compression:         ", "rate", "", 2),
)

#: One line of a part: its label, what it shows, its unit, and a ratio's places.
Row = tuple[str, str, str, int | None]


def _lines(out: ostream, rows: tuple[Row, ...], values: dict[str, Any]) -> None:
    """``rows`` written with ``values``, a ratio after the ``std::fixed`` that ROOT leaves."""
    for label, key, unit, places in rows:
        out << label
        if places is not None:
            out << fixed << setprecision(places)
        out << values[key] << unit << "\n"


def _summary_values(ntuple: Any, store: Any, totals: _Totals) -> dict[str, Any]:
    """What the summary shows: the footer's size is the footer's and every page list's."""
    schema = store.schema
    header = int(store.anchor.header.size)
    footer = int(store.anchor.footer.size) + sum(int(g.page_list.size) for g in store.groups)
    return {
        "entries": len(ntuple), "fields": len(schema.fields) + 1,
        "columns": len(schema.columns), "aliases": len(schema.aliases),
        "pages": totals.pages, "clusters": int(ntuple.num_clusters), "stored": totals.stored,
        "rate": _ratio(totals.memory, totals.stored), "header": header, "footer": footer,
        "metadata": _ratio(header + footer, totals.stored),
    }  # fmt: skip


def _summary(ntuple: Any, store: Any, totals: _Totals, out: ostream) -> None:
    out << DOUBLE + "\n" << "NTUPLE:      " << str(ntuple.name) << "\n"
    out << "Compression: " << totals.compression << "\n" << SINGLE + "\n"
    _lines(out, SUMMARY, _summary_values(ntuple, store, totals))


def _cluster(number: int, cluster: _Cluster, out: ostream) -> None:
    last = cluster.first + cluster.entries - 1
    out << "  # " << setw(5) << number << "   Entry range:     [" << cluster.first << ".."
    out << last << "]  --  " << cluster.entries << "\n"
    values = {"pages": cluster.pages, "stored": cluster.stored,
              "rate": _ratio(cluster.memory, cluster.stored)}  # fmt: skip
    _lines(out, CLUSTER, values)


def _label(column: _Column) -> str:
    """``  v3.fX [#0]  --  SplitReal64``, a second representation's number after the index."""
    other = f" / R.{column.column.rep}" if column.column.rep > 0 else ""
    return f"  {column.name} [#{column.index}{other}]  --  {encoding(column.column.type).name}"


def _column(column: _Column, out: ostream) -> None:
    label = _label(column)
    out << label << setw(max(60 - len(label), 0)) << "{id:" + str(column.column.id) + "}" << "\n"
    if column.description:
        out << "    Description:         " << column.description << "\n"
    pages, memory = column.pages, memory_size(column.column.type) * column.elements
    values = {
        "elements": column.elements, "pages": pages, "stored": column.stored,
        "per_page": column.elements // pages if pages else 0,
        "page_size": column.stored // pages if pages else 0,
        "rate": _ratio(memory, column.stored),
    }  # fmt: skip
    _lines(out, COLUMN, values)
    out << DOTTED << endl
