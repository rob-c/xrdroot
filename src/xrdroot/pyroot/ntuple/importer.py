"""``RNTupleImporter``: a tree copied into an RNTuple, as ROOT's importer lays it out.

Each branch of one number becomes a field of the same type. The arrays a
leaf counts - ``Muon_pt[nMuon]`` - are gathered by their count leaf, in the
order of the count leaves' names, each group into an untyped collection,
``_collection0``, of an untyped record of the arrays' items; every array is
then a projected field over its collection, ``ROOT::VecOps::RVec<T>``, and
the count leaf a projected ``ROOT::RNTupleCardinality<std::uint32_t>``, so a
reader of the RNTuple finds the tree's names. What is imported is announced
a line a field, as ROOT announces it, and the end with the entries written.
"""

from __future__ import annotations

import os
import sys
from typing import Any, NamedTuple

import numpy as np

from ...chain import Chain
from ...errors import UnsupportedFeatureError
from ...rntuple.writer import CXX, ENCODINGS, CollectionSpec, RecordSpec
from ...wclasses import TYPES
from ..core.messages import message
from . import model
from .fields import field_type, part
from .model import ENTupleColumnType, RException, RField, RResult
from .reading import RNTupleDescriptor, kInvalidDescriptorId
from .writing import RNTupleWriteOptions

__all__ = ["RNTupleExporter", "RNTupleImporter", "RNTupleInspector", "RNTupleMergeOptions",
           "RNTupleMerger"]  # fmt: skip

#: The type of the projected field a collection's count leaf becomes.
CARDINALITY = "ROOT::RNTupleCardinality<std::uint32_t>"
#: How many entries are read from the tree and written at a time.
STEP = 1 << 16


class _Record(NamedTuple):
    """The on-file layout, independent of dictionaries loaded into this session."""

    cxx: str
    members: tuple[tuple[str, str | _Record], ...]
    stamp: tuple[int, int] | None
    depth: int = 0

    @property
    def typename(self) -> str:
        return "std::vector<" * self.depth + self.cxx + ">" * self.depth

    def entries(self, rows: Any) -> Any:
        return [self._convert(row) for row in rows]

    def _convert(self, row: Any) -> Any:
        if not self.depth:
            return self._one(row)
        if self.depth == 1:
            items = _row_items(row)
            return items if self.stamp is None else [self._one(x) for x in items]
        child = self._replace(depth=self.depth - 1)
        return [child._convert(item) for item in row]

    def _one(self, row: Any) -> dict[str, Any]:
        """A stored base has a class name in a tree and a numbered field in an RNTuple."""
        def member(name: str) -> Any:
            return row[name] if isinstance(row, dict) else part(row, name)

        if self.cxx.startswith("pair<"):
            return {"_0": member("first"), "_1": member("second")}
        result = {}
        for key, item in self.members:
            if isinstance(item, _Record):
                base = key.startswith(":") and isinstance(row, dict)
                result[key] = item._convert(member(item.cxx if base else key))
            else:
                result[key] = member(key)
        return result

    def spec(self) -> Any:
        if self.stamp is None or self.cxx.startswith(("pair<", "tuple<")):
            return field_type(self.typename).spec
        fields = [(name, item.spec() if isinstance(item, _Record) else item)
                  for name, item in self.members]
        spec: Any = RecordSpec(self.cxx, fields, self.stamp)
        for level in range(1, self.depth + 1):
            spec = CollectionSpec(self._replace(depth=level).typename, spec)
        return spec


def _row_items(row: Any) -> list[Any]:
    """Extract elements of a depth-1 record sequence, transposing columnar pairs if needed."""
    from ..trees.rebuild import _objects

    items = _objects(row)
    if items and all(isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], str) for x in items):
        return _objects(dict(items))
    return items


def _stamp(source: Any, name: str) -> tuple[int, int]:
    """A vector's branch describes the container. Its elements have a separate version."""
    from ...streamers import read_layouts

    layouts = read_layouts(source).get(name, ())
    if len(layouts) != 1:
        raise UnsupportedFeatureError(
            f"Cannot determine a unique stored layout for {name}. Import its leaves separately."
        )
    checksum, version, _ = layouts[0]
    return version, checksum


def _member_type(source: Any, member: Any, owner: str, seen: frozenset[str]) -> str | _Record:
    if not member.dims and not member.count:
        text = member.typename.removeprefix("std::")
        if text in TYPES or text == "string":
            return field_type(text).cxx
        found = _nested_type(source, member.name if text == "BASE" else text, seen)
        if found is not None:
            return found
    raise UnsupportedFeatureError(
        f"Cannot import {owner}::{member.name}. Import the required leaves separately."
    )


def _nested_type(source: Any, text: str, seen: frozenset[str]) -> str | _Record | None:
    target, depth = _element(text)
    if target in seen:
        return None
    if target in source.streamers():
        return _layout(source, target, _stamp(source, target), seen, depth)
    if depth > 1:
        return _Record(field_type(target).cxx, (), None, depth)
    return field_type(text).cxx if depth else None


def _element(name: str) -> tuple[str, int]:
    """Count the independent offsets above a stored class or scalar."""
    depth = 0
    while name.startswith("vector<") and name.endswith(">"):
        name = name[7:-1].strip().removeprefix("std::")
        depth += 1
    return name, depth


def _layout(source: Any, name: str, stamp: tuple[int, int], seen: frozenset[str],
            depth: int = 0) -> _Record:
    members = source.streamers()[name].values()
    fields = []
    base = 0
    for member in members:
        key = member.name
        if member.typename == "BASE":
            key = f":_{base}"
            base += 1
        fields.append((key, _member_type(source, member, name, seen | {name})))
    return _Record(name, tuple(fields), stamp, depth)


def _record(branch: Any) -> _Record:
    record = branch.record
    name = record.classname.removeprefix("std::")
    name, depth = _element(name)
    if depth > 1 and name in TYPES:
        return _Record(field_type(name).cxx, (), None, depth)
    source = branch._source
    if not source.streamers().get(name) or not record.element:
        raise UnsupportedFeatureError(
            f"Cannot import {branch.name!r} without a class layout. Import its leaves separately."
        )
    checksum, version = record.element[2:4]
    stamp = _stamp(source, name) if depth else (version, checksum)
    return _layout(source, name, stamp, frozenset(), depth)


class _Plan:
    """What a tree becomes: its plain fields, and its collections by count leaf."""

    def __init__(self, tree: Any, convert_dots: bool) -> None:
        self.plain: dict[str, tuple[str, str]] = {}
        self.collections: dict[str, dict[str, tuple[str, str]]] = {}
        self.records: dict[str, _Record] = {}
        self.groups: dict[str, dict[str, tuple[str, str]]] = {}
        leaves = self._group(tree, convert_dots)
        counters = {count for _, count, _ in leaves}
        names = set(self.groups)
        for branch, count, cxx in leaves:
            field = _field_name(branch, convert_dots)
            if field in names:
                raise RException(f"More than one branch would produce the field '{field}'.")
            names.add(field)
            if count is not None:
                key = _field_name(count, convert_dots)
                self.collections.setdefault(key, {})[field] = (branch, cxx)
            elif branch not in counters:
                self.plain[field] = (branch, cxx)
        self.collections = dict(sorted(self.collections.items()))

    def _group(self, tree: Any, convert: bool) -> list[tuple[str, str | None, str]]:
        """Keep a leaf list together under its branch name as an anonymous record."""
        single = []
        for name, count, cxx in _named_leaves(tree, self.records):
            branch = tree.branches[name]
            if len(branch.record.leaves) < 2:
                single.append((name, count, cxx))
                continue
            field = _field_name(branch.record.name, convert)
            member = _field_name(branch.leaf.name, convert)
            group = self.groups.setdefault(field, {})
            if count is not None or member in group:
                raise RException(f"Cannot import duplicate or counted leaf '{name}' in a record.")
            group[member] = (name, cxx)
        return single

    def fields(self) -> dict[str, Any]:
        """Every field the RNTuple is declared with, projections apart."""
        declared = {name: _spec(cxx) for name, (_, cxx) in self.plain.items()}
        for name, (source, _) in self.plain.items():
            if source in self.records:
                declared[name] = self.records[source].spec()
        for key, group in self.groups.items():
            declared[key] = RecordSpec("", [(n, _spec(t)) for n, (_, t) in group.items()])
        for at, members in enumerate(self.collections.values()):
            record = RecordSpec("", [(name, cxx) for name, (_branch, cxx) in members.items()])
            declared[f"_collection{at}"] = CollectionSpec("", record)
        return declared

    def batch(self, arrays: dict[str, Any]) -> dict[str, Any]:
        """One batch of the tree's branches as the fields' values."""
        values = {}
        for name, (branch, _) in self.plain.items():
            rows = arrays[branch]
            record = self.records.get(branch)
            values[name] = record.entries(rows) if record else rows
        for key, group in self.groups.items():
            values[key] = {name: arrays[branch] for name, (branch, _) in group.items()}
        for at, members in enumerate(self.collections.values()):
            values[f"_collection{at}"] = {name: arrays[branch]
                                         for name, (branch, _cxx) in members.items()}  # fmt: skip
        return values

    def branches(self) -> list[str]:
        named = [branch for branch, _cxx in self.plain.values()]
        for members in (*self.groups.values(), *self.collections.values()):
            named += [branch for branch, _cxx in members.values()]
        return named


def _spec(cxx: str) -> Any:
    """A fixed array needs its repetition count in the physical field description."""
    return field_type(cxx).spec if cxx.startswith("std::array<") else cxx


def _field_name(name: str, convert: bool) -> str:
    if "." in name and not convert:
        raise RException(f"Branch '{name}' contains a dot. Use SetConvertDotsInBranchNames(true).")
    return name.replace(".", "_")


def _imported(leaf: Any) -> str:
    """The type an imported leaf becomes, as ROOT's importer spells it.

    A tree's one 8-bit signed leaf is ROOT's ``Char_t``, which ROOT's importer names
    ``char`` - its own leaf type, which its field factory then keeps as declared - while
    every other number keeps the ``<cstdint>`` spelling its factory normalises to. The
    oracle at 6.40.04 writes exactly these, verified field by field.
    """
    return "char" if leaf == "int8" else str(CXX[leaf])


def _field_type(name: str, branch: Any) -> str:
    """A TLeafC's length bounds the string buffer, not the number of strings."""
    leaf = branch.leaf
    if leaf is not None:
        if leaf.typename == "str":
            return "std::string"
        if leaf.typename in CXX:
            if leaf.length == 1:
                return _imported(leaf.typename)
            if leaf.typename.startswith(("int", "uint")):
                return f"std::array<{_imported(leaf.typename)},{leaf.length}>"
        if branch.is_jagged and branch.typename in CXX and leaf.count is None:
            return f"std::vector<{_imported(branch.typename)}>"
    raise UnsupportedFeatureError(
        f"the branch {name!r} is not imported into an RNTuple. Supply a single numeric "
        "leaf, a string, a numeric vector, a fixed integer array or a leaf-counted array."
    )


def _children(branch: Any) -> set[int]:
    """A split record already contains all its descendants, including nested split records."""
    children = set()
    for child in branch.branches:
        children.add(id(child))
        children.update(_children(child))
    return children


def _named_leaves(tree: Any, records: dict[str, _Record]) -> list[tuple[str, str | None, str]]:
    """Keep the name of the source branch separate from the destination field."""
    found: list[tuple[str, str | None, str]] = []
    children = set().union(*(_children(top) for top in tree.records))
    for name, branch in tree.branches.items():
        if id(branch.record) in children:
            continue
        if branch.typename in ("dict", "list") or str(branch.typename).startswith("list[list["):
            records[name] = _record(branch)
            found.append((name, None, records[name].typename))
            continue
        cxx = _field_type(name, branch)
        count = branch.leaf.count
        found.append((name, count.name if count is not None else None, cxx))
    return found


def _destination(path: str, options: RNTupleWriteOptions) -> Any:
    """The file the RNTuple is appended to - added to if it is there, made if it is not."""
    from ...writer import create
    from ...wupdate import update

    return update(path) if os.path.exists(path) else create(path, **options.file_options())


class RNTupleImporter:
    """``ROOT::Experimental::RNTupleImporter``: a tree's entries written as an RNTuple."""

    def __init__(
        self, source: str, tree: str, destination: str, *, live_tree: Any = None
    ) -> None:
        self._source, self._tree, self._destination = source, tree, destination
        self._live_tree = live_tree
        self._modifier: Any = None
        self._ntuple_name = tree
        self._options = RNTupleWriteOptions()
        self._quiet = False
        self._convert_dots = False
        self._max_entries: int | None = None

    @staticmethod
    def Create(*args: Any) -> RNTupleImporter:
        """``Create(sourceFile, treeName, destFile)`` or ``Create(tree, destFile)``."""
        if len(args) == 2 and not isinstance(args[0], str):
            tree = args[0]
            name = str(tree.GetName())
            if not name and getattr(tree, "_files", None):
                name = tree._files[0][1]
            return RNTupleImporter("", name, str(args[1]), live_tree=tree)
        if len(args) != 3:
            raise UnsupportedFeatureError(
                "RNTupleImporter::Create is supported with the source file's name, the tree's "
                "name and the destination file's name; give those rather than a TTree."
            )
        return RNTupleImporter(*(str(arg) for arg in args))

    def SetNTupleName(self, name: Any) -> None:
        self._ntuple_name = str(name)

    def SetWriteOptions(self, options: RNTupleWriteOptions) -> None:
        self._options = options

    def GetWriteOptions(self) -> RNTupleWriteOptions:
        return self._options

    def SetFieldModifier(self, modifier: Any) -> None:
        """Apply field customisation before opening the destination file."""
        self._modifier = modifier

    def _fields(self, plan: _Plan) -> dict[str, Any]:
        specs = plan.fields()
        if self._modifier is not None:
            for name, spec in specs.items():
                if isinstance(spec, str):
                    field = RField(name, spec)
                    self._modifier(field)
                    specs[name] = field.kind().spec
        return specs

    def SetIsQuiet(self, quiet: Any) -> None:
        self._quiet = bool(quiet)

    def SetConvertDotsInBranchNames(self, convert: Any) -> None:
        self._convert_dots = bool(convert)

    def SetMaxEntries(self, entries: Any) -> None:
        self._max_entries = int(entries) if int(entries) >= 0 else None

    def _say(self, text: str) -> None:
        if not self._quiet:
            print(text)

    def Import(self) -> None:
        """``Import()``: the tree's entries written as the RNTuple, announced as ROOT does."""
        self._check_destination_available()
        if self._live_tree is not None:
            self._import_live(self._live_tree)
            return
        from ...file import open_root
        from ..core.files import _fetched

        with open_root(_fetched(self._source)) as opened:
            self._import_tree(opened[self._tree])

    def _import_live(self, tree: Any) -> None:
        """Release files opened solely for this import, including on a schema error."""
        from ..trees import TChain

        temporary = isinstance(tree, TChain) and tree._source is None
        try:
            self._import_tree(tree._backing())
        finally:
            if temporary:
                tree._release_source()

    def _check_destination_available(self) -> None:
        """Refuse overwriting an existing key of the same name in ``self._destination``."""
        if not os.path.exists(self._destination):
            return
        from ...file import open_root

        with open_root(self._destination) as existing:
            if self._ntuple_name in existing:
                raise RException(
                    f"destination file '{self._destination}' already contains '{self._ntuple_name}'"
                )

    def _plan(self, tree: Any) -> _Plan:
        """Check a chain before opening the destination so a mismatched file cannot truncate it."""
        if not isinstance(tree, Chain):
            return _Plan(tree, self._convert_dots)
        first = _Plan(tree.tree(0), self._convert_dots)
        for index in range(1, len(tree.counts)):
            other = _Plan(tree.tree(index), self._convert_dots)
            if (first.plain, first.collections, first.records, first.groups) != (
                other.plain, other.collections, other.records, other.groups
            ):
                raise RException(f"Tree {index} has a different schema from the first tree.")
        return first

    def _import_tree(self, tree: Any) -> None:
        plan = self._plan(tree)
        total = tree.num_entries if self._max_entries is None else min(
            tree.num_entries, self._max_entries)  # fmt: skip
        self._write(tree, plan, total)
        self._say(f"Done, wrote {total // 1000 // 1000}MB, {total} entries")

    def _write(self, tree: Any, plan: _Plan, total: int) -> None:
        """The RNTuple declared, announced, filled a batch at a time, and its file closed."""
        fields = self._fields(plan)
        with _destination(self._destination, self._options) as out:
            ntuple = out.rntuple(
                self._ntuple_name, fields, allow_empty=True,
                page_checksums=self._options.GetEnablePageChecksums(),
                merge_pages=self._options.GetEnableSamePageMerging(), **self._sizes(),
            )
            for name, (_branch, cxx) in plan.plain.items():
                self._say(f"Importing '{name}' [{cxx}]")
            for at, (counter, members) in enumerate(plan.collections.items()):
                for name, (_branch, cxx) in members.items():
                    rvec = f"ROOT::VecOps::RVec<{cxx}>"
                    ntuple.project(name, rvec, f"_collection{at}._0.{name}")
                    self._say(f"Importing (projected) '{name}' [{rvec}]")
                ntuple.project(counter, CARDINALITY, f"_collection{at}")
                self._say(f"Importing (projected) '{counter}' [{CARDINALITY}]")
            branches = plan.branches()
            for start in range(0, total, STEP):
                stop = min(start + STEP, total)
                if branches:
                    arrays = tree.arrays(branches, entry_start=start, entry_stop=stop)
                    ntuple.extend(plan.batch(arrays))
                else:
                    ntuple.extend([{}] * (stop - start))

    def _sizes(self) -> dict[str, int]:
        return {"cluster_size": max(self._options.GetApproxZippedClusterSize(), 1),
                "page_size": max(self._options.GetMaxUnzippedPageSize(), 1)}  # fmt: skip


class ENTupleInspectorPrintFormat:
    """``ROOT::Experimental::ENTupleInspectorPrintFormat``: how the column-type table is laid
    out - as markdown's own table, or as comma-separated values."""

    kTable = 0
    kCSV = 1


class ENTupleInspectorHist:
    """``ROOT::Experimental::ENTupleInspectorHist``: which number a column type's histogram
    counts - how many columns it has, how many elements, or the bytes they take on disk or
    in memory."""

    kCount = 0
    kNElems = 1
    kCompressedSize = 2
    kUncompressedSize = 3


#: ``RColumnElementBase::GetColumnTypeName``: an encoding is named by its enumerator without
#: the ``k``, which is what a table and a histogram's bins read.
COLUMN_TYPE_NAMES: dict[int, str] = {
    value: name[1:]
    for name, value in vars(ENTupleColumnType).items()
    if name.startswith("k") and isinstance(value, int)
}

#: ``RColumnElementBase::Generate(type)->GetSize()``: the bytes one element of a column takes
#: in memory, which is the width of the C++ type ROOT reads that encoding as. It is not the
#: bits on storage: a bit-packed column spends one bit an element and holds a whole number of
#: them, and each column of a split representation holds half of its element's bytes.
ELEMENT_SIZES: dict[str, int] = {
    "Bit": 1, "Byte": 1, "Char": 1, "Int8": 1, "UInt8": 1,
    "Int16": 2, "UInt16": 2, "Real16": 4, "Switch": 12,
    "Index32": 8, "Index64": 8, "Int32": 4, "UInt32": 4,
    "Real32": 4, "Real32Trunc": 4, "Real32Quant": 4,
    "Int64": 8, "UInt64": 8, "Real64": 8,
}  # fmt: skip


def _named_as_encoding(which: Any) -> bool:
    """Whether an argument is an encoding's enumerator rather than a column's id.

    C++ resolves ``GetPageSizeDistribution``'s overloads by the argument's *static type* and
    Python has the one integer for both readings: a file of six columns makes ``7`` either
    the id the id overload must refuse or the encoding ``kReal64``, and ``ntuple_inspector``
    asks for each in consecutive lines. What tells them apart is the model's enumeration
    giving its members a type of their own - ``model._ColumnType``, a plain ``int`` that is
    nothing more than a name for ``isinstance`` - which is what this asks for. Until the
    enumeration carries one, a bare number is neither and the caller's own reading decides.
    """
    return isinstance(which, _column_type())


def _column_type() -> Any:
    """``model``'s type for an ``ENTupleColumnType`` member, or ``None`` while its members
    are still bare integers - in which case no argument can be told from a column's id.

    Asked of the module each time rather than held: this file is imported by the model's own
    package, so a copy taken at import would be the copy from before the enumeration was
    given its type.
    """
    return getattr(model, "_ColumnType", None)


def column_type_name(column_type: Any) -> str:
    """The name ROOT gives an encoding, or the enumeration's spelling of an unknown one."""
    return COLUMN_TYPE_NAMES.get(int(column_type), "Unknown")


def element_size(column_type: Any, bits: int = 0) -> int:
    """How many bytes an element of a column takes in memory, as ROOT's element reports it.

    A split representation keeps the width of the element it splits - a ``kSplitInt64``
    column's element is a 64-bit integer, even though each of its two columns carries 32
    bits - and an encoding this library does not know falls back to its bits on disk.
    """
    name = column_type_name(column_type)
    if name in ELEMENT_SIZES:
        return ELEMENT_SIZES[name]
    unsplit = name.removeprefix("Split")
    if unsplit in ELEMENT_SIZES:
        return ELEMENT_SIZES[unsplit]
    return max((int(bits) + 7) // 8, 1)


class RColumnInspector:
    """``RNTupleInspector::RColumnInspector``: one column's pages, elements and encoding."""

    def __init__(self, descriptor: Any, page_sizes: list[int], in_memory: int,
                 elements: int) -> None:  # fmt: skip
        self._descriptor = descriptor
        self._page_sizes = page_sizes
        self._element_size = in_memory
        self._elements = elements

    def GetDescriptor(self) -> Any:
        return self._descriptor

    def GetCompressedPageSizes(self) -> list[int]:
        """``GetCompressedPageSizes()``: the bytes each of the column's pages takes on disk."""
        return list(self._page_sizes)

    def GetNPages(self) -> int:
        return len(self._page_sizes)

    def GetCompressedSize(self) -> int:
        return sum(self._page_sizes)

    def GetUncompressedSize(self) -> int:
        return self._element_size * self._elements

    def GetElementSize(self) -> int:
        return self._element_size

    def GetNElements(self) -> int:
        return self._elements

    def GetType(self) -> int:
        return int(self._descriptor.GetType())


class RFieldTreeInspector:
    """``RNTupleInspector::RFieldTreeInspector``: a field's storage and its subfields'."""

    def __init__(self, descriptor: Any, on_disk: int, in_memory: int) -> None:
        self._descriptor = descriptor
        self._compressed = on_disk
        self._uncompressed = in_memory

    def GetDescriptor(self) -> Any:
        return self._descriptor

    def GetCompressedSize(self) -> int:
        return self._compressed

    def GetUncompressedSize(self) -> int:
        return self._uncompressed


class RNTupleInspector:
    """``ROOT::Experimental::RNTupleInspector``: storage and schema statistics for an RNTuple.

    What a file costs is counted the way ROOT counts it: every physical column's pages, as
    the footer lists them, give the bytes on disk, and every page's elements times the size
    of the element they hold give the bytes in memory. A field's tree adds up the columns of
    the field and of every subfield, and the compression is the one the page ranges agree
    on - ``unknown`` for an RNTuple that was written with no cluster at all.
    """

    def __init__(self, descriptor: Any) -> None:
        self._descriptor = descriptor
        self._compression: int | None = None
        self._compressed = 0
        self._uncompressed = 0
        self._columns: dict[int, RColumnInspector] = {}
        self._fields: dict[int, RFieldTreeInspector] = {}
        self._collect_columns()
        for field in descriptor.GetTopLevelFields():
            self._collect_tree(field.GetId())

    @staticmethod
    def Create(*args: Any) -> RNTupleInspector:
        """``Create(ntuple)``, or ``Create(ntupleName, path)``: an inspector of either.

        ROOT makes its inspector over a page source, from an ``RNTuple`` a file handed out
        or from a name and the location it lies at; both answer the same report, so both
        are made from the descriptor, which is where this library's storage numbers live.
        """
        from .reading import RNTupleReader

        if len(args) == 1 and hasattr(args[0], "GetDescriptor"):
            return RNTupleInspector(args[0].GetDescriptor())
        name, path = (str(each) for each in args)
        return RNTupleInspector(RNTupleReader.Open(name, path).GetDescriptor())

    def GetDescriptor(self) -> Any:
        return self._descriptor

    def GetFieldCount(self) -> int:
        """The fields the RNTuple holds, every subfield counted, the field zero not.

        ROOT counts fields of a type or a class (:meth:`GetFieldCountByType`), which is not
        what a first look at a file wants; this is the whole schema's count, and it is the
        number :meth:`GetColumnCount` is read beside.
        """
        return len(self._fields)

    def GetColumnCount(self) -> int:
        """The columns the file stores, as ``GetDescriptor().GetNPhysicalColumns()`` counts."""
        return len(self._columns)


    def _collect_columns(self) -> None:
        """Every physical column's pages, elements and compression, as ROOT walks them."""
        clusters = list(self._descriptor.GetClusterIterable())
        for column in self._descriptor.GetColumnIterable():
            if column.IsAliasColumn():
                continue
            number = column.GetPhysicalId()
            in_memory = element_size(column.GetType(), column.GetBitsOnStorage())
            elements, pages, in_bytes = 0, [], 0
            for cluster in clusters:
                if not cluster.ContainsColumn(number):
                    continue
                held = cluster.GetColumnRange(number)
                if held.IsSuppressed():
                    continue
                elements += held.GetNElements()
                self._note_compression(held.GetCompressionSettings(), number)
                for page in cluster.GetPageRange(number).GetPageInfos():
                    pages.append(page.GetLocator().GetNBytesOnStorage())
                    in_bytes += page.GetNElements() * in_memory
            self._compressed += sum(pages)
            self._uncompressed += in_bytes
            self._columns[number] = RColumnInspector(
                column, pages, in_memory, elements
            )

    def _note_compression(self, settings: int | None, column: int) -> None:
        """Keep the compression the file was written with, refusing two that disagree.

        Every cluster and column of a file written here has the same settings, so a second
        one that differs is a file this reader cannot describe - which is what ROOT raises
        at the same place, rather than reporting one of the two numbers.
        """
        if settings is None:
            return
        if self._compression is None:
            self._compression = int(settings)
        elif self._compression != int(settings):
            raise RException(
                f"compression setting mismatch between column ranges ({self._compression} vs "
                f"{int(settings)}) for column with physical ID {column}"
            )

    def _collect_tree(self, field: int) -> RFieldTreeInspector:
        """A field's storage and its subfields', gathered from the leaves up."""
        on_disk = in_memory = 0
        for column in self._descriptor.GetColumnIterable(field):
            held = self._column_info(column.GetPhysicalId())
            on_disk += held.GetCompressedSize()
            in_memory += held.GetUncompressedSize()
        for subfield in self._descriptor.GetFieldIterable(field):
            sub = self._collect_tree(subfield.GetId())
            on_disk += sub.GetCompressedSize()
            in_memory += sub.GetUncompressedSize()
        made = RFieldTreeInspector(
            self._descriptor.GetFieldDescriptor(field), on_disk, in_memory
        )
        self._fields[field] = made
        return made

    def _column_info(self, column: int) -> RColumnInspector:
        """``GetColumnInspector(id)``, which ROOT refuses for a column it does not hold."""
        found = self._columns.get(int(column))
        if found is None:
            raise RException(f"No column with physical ID {int(column)} present")
        return found

    def GetCompressionSettings(self) -> int | None:
        """``GetCompressionSettings()``: the setting, as ROOT's ``std::optional`` holds it.

        The number is ``algorithm * 100 + level``, and it is empty for an RNTuple with no
        cluster - as ROOT's is, since there is no page range to read it from. A macro reads
        it through ``*``, which is the number itself here, and ``operator bool`` of an
        optional nothing holds, which is ``None``.
        """
        return self._compression

    def GetCompressionSettingsAsString(self) -> str:
        """``GetCompressionSettingsAsString()``: ``"LZMA (level 7)"``, or ``"unknown"``."""
        from ..core.compressions import RCompressionSetting

        if self._compression is None:
            return "unknown"
        algorithm, level = divmod(self._compression, 100)
        named = RCompressionSetting.AlgorithmToString(algorithm)
        return f"{named} (level {level})"

    def GetCompressedSize(self) -> int:
        return self._compressed

    def GetUncompressedSize(self) -> int:
        return self._uncompressed

    def GetCompressionFactor(self) -> float:
        """``GetCompressionFactor()``: the bytes in memory over the bytes on disk."""
        if not self._compressed:
            return float("inf") if self._uncompressed else float("nan")
        return self._uncompressed / self._compressed

    def GetColumnInspector(self, column: Any) -> RColumnInspector:
        """``GetColumnInspector(id)``: ROOT refuses a number past the columns it holds."""
        if int(column) > self._descriptor.GetNPhysicalColumns():
            raise RException(f"No column with physical ID {int(column)} present")
        return self._column_info(column)

    def GetColumnCountByType(self, column_type: Any) -> int:
        return len(self.GetColumnsByType(column_type))

    def GetColumnsByType(self, column_type: Any) -> list[int]:
        """``GetColumnsByType(type)``: the physical ids of every column of that encoding."""
        return [
            number for number, held in self._columns.items()
            if held.GetType() == int(column_type)
        ]  # fmt: skip

    def GetAllColumnsOfField(self, field: Any) -> list[int]:
        """``GetAllColumnsOfField(id)``: the field's columns and its subfields', walked."""
        found: list[int] = []
        queue = [int(field)]
        while queue:
            here = queue.pop(0)
            found.extend(
                column.GetPhysicalId() for column in self._descriptor.GetColumnIterable(here)
                if not column.IsAliasColumn()
            )  # fmt: skip
            queue.extend(each.GetId() for each in self._descriptor.GetFieldIterable(here))
        return found

    def GetColumnTypes(self) -> list[int]:
        """``GetColumnTypes()``: every encoding the file uses, each once, in order."""
        return sorted({held.GetType() for held in self._columns.values()})

    def PrintColumnTypeInfo(self, fmt: Any = ENTupleInspectorPrintFormat.kTable,
                            output: Any = None) -> None:  # fmt: skip
        """``PrintColumnTypeInfo([format[, os]])``: a row a column type, as ROOT writes it."""
        from ...cppstd.streams import cout

        stream = cout if output is None else output
        counted = self._by_type()
        if int(fmt) == ENTupleInspectorPrintFormat.kCSV:
            stream.write("columnType,count,nElements,compressedSize,uncompressedSize,"
                         "compressionFactor,nPages\n")  # fmt: skip
            for column_type, held in counted.items():
                stream.write(f"{column_type_name(column_type)},{held['count']},"
                             f"{held['elements']},{held['on_disk']},{held['in_memory']},"
                             f"{_factor(held):.3f},{held['pages']}\n")  # fmt: skip
            return
        stream.write(
            " column type    | count   | # elements  | compressed bytes | uncompressed "
            "bytes | compression ratio | # pages \n----------------|---------|-----------"
            "--|------------------|--------------------|-------------------|-------\n"
        )
        for column_type, held in counted.items():
            stream.write(f"{column_type_name(column_type):>15} |{held['count']:>8} |"
                         f"{held['elements']:>12} |{held['on_disk']:>17} |"
                         f"{held['in_memory']:>19} |{_factor(held):>18.3f} |"
                         f"{held['pages']:>6} \n")  # fmt: skip

    def _by_type(self) -> dict[int, dict[str, int]]:
        """Each encoding's columns, elements, bytes and pages, added up as ROOT adds them."""
        counted: dict[int, dict[str, int]] = {}
        for held in self._columns.values():
            row = counted.setdefault(
                held.GetType(),
                {"count": 0, "elements": 0, "on_disk": 0, "in_memory": 0, "pages": 0},
            )
            row["count"] += 1
            row["elements"] += held.GetNElements()
            row["on_disk"] += held.GetCompressedSize()
            row["in_memory"] += held.GetUncompressedSize()
            row["pages"] += held.GetNPages()
        return counted

    def GetColumnTypeInfoAsHist(self, kind: Any, name: str = "", title: str = "") -> Any:
        """``GetColumnTypeInfoAsHist(kind[, name[, title]])``: a bin a column type.

        ROOT books the histogram with one bin and adds a labelled bin through
        ``AddBinContent(GetXaxis()->FindBin(name), value)``, whose ``FindBin`` makes the axis
        one of categories and doubles it once its labels fill it - so a file of three
        encodings ends with four bins, as the case that reads this asserts.
        """
        from ..core.hists import TH1D

        name = name or _HIST_NAMES[int(kind)][0]
        title = title or _HIST_NAMES[int(kind)][1]
        hist = TH1D(name, title, 1, 0, 1)
        for held in self._columns.values():
            hist.Fill(column_type_name(held.GetType()), float(_counted(kind, held)))
        return hist

    def GetPageSizeDistribution(self, which: Any = None, name: str = "", title: str = "",
                                bins: int = 64) -> Any:  # fmt: skip
        """``GetPageSizeDistribution(...)``: the pages' sizes, a column at a time.

        ROOT picks one of four overloads by the C++ type it is given, and Python has one
        number where C++ has two: a column's id and a column type's enumerator are both
        ``int``. The id is tried first, since that is the one an out-of-range number must
        be refused as; a number the file has no column of is read as an encoding, and one
        that names no encoding of this file either is refused as an id.

        A list of numbers is a list of ids, unless it is several numbers that each name an
        encoding the file has - which is what C++'s ``initializer_list`` of column types
        spells. One number in a list is always an id, as the case that asks for the size
        distribution of an empty column by its id reads it.
        """
        wanted, as_types = self._wanted(which)
        kinds = [int(each) for each in wanted]
        if as_types is None:
            return self._stacked([], name, title, bins)
        if as_types:
            if len(kinds) > 1:
                return self._stacked(kinds, name, title, bins)
            return self._of_type(kinds[0], name, title, bins)
        return self._of_columns(kinds, name, self._id_title(which, title), bins)

    @staticmethod
    def _id_title(which: Any, title: str) -> str:
        """The title ROOT gives a one-column histogram: nothing of the caller's, or its own."""
        if title:
            return title
        if isinstance(which, (list, tuple)):
            return "Page size distribution"
        return f"Page size distribution for column with ID {int(which)}"

    def _wanted(self, which: Any) -> tuple[list[int], bool | None]:
        """The columns an overload means, and whether they were named as encodings.

        C++ resolves these overloads by the argument's type, and Python has one integer
        where C++ has two: a column's id and a column encoding's enumerator are both
        ``int`` here. A number that is one of this file's columns is read as that column,
        which is the reading an out-of-range number has to be refused under; a number that
        names an encoding - a column of that encoding, or any encoding ROOT has, since a
        case asks for the distribution of one this file does not have - is read as that
        encoding; and any other number is read as a column id, which the id overload
        refuses. The one call this cannot tell apart is an id that happens to name an
        encoding ROOT has no column of, which C++'s type of the argument decides.
        """
        if which is None:
            return [], None
        if isinstance(which, (list, tuple)):
            values = [int(each) for each in which]
            if len(values) == 1:
                return values, False
            if all(self._is_column(each) for each in values):
                return values, False
            return values, True
        return self._one(int(which), which)

    def _one(self, value: int, which: Any) -> tuple[list[int], bool]:
        """The one number an overload was given, read as a column or as an encoding."""
        if _column_type() is not None:
            # The enumeration gives its members a type of their own, so a number that is
            # not one of them is a column's id - which is how C++ decides, by the
            # argument's static type, and this is the reading to prefer once it can.
            return [value], _named_as_encoding(which)
        return [value], self._names_an_encoding(value)

    def _names_an_encoding(self, value: int) -> bool:
        """Whether a bare number is only an encoding's: no column of this file has its id."""
        if self._is_column(value):
            return False
        return value in COLUMN_TYPE_NAMES

    def _is_column(self, value: int) -> bool:
        return 0 <= int(value) < int(self._descriptor.GetNPhysicalColumns())

    def _of_type(self, column_type: int, name: str, title: str, bins: int) -> Any:
        """One encoding's pages as a histogram, ROOT's single-type overload's answer."""
        from ..core.hists import TH1D

        name = name or "pageSizeHistCol" + column_type_name(column_type)
        title = title or ("Page size distribution for columns with type "
                          + column_type_name(column_type))  # fmt: skip
        sizes = self._pages_of(self.GetColumnsByType(column_type))
        if not sizes:
            return TH1D(name, title, 64, 0, 0)
        hist = _histogram(name, title, *sizes, bins)
        hist.SetXTitle("Page size (B)")
        hist.SetYTitle("N_{pages}")
        return hist

    def _of_columns(self, columns: list[int], name: str, title: str, bins: int) -> Any:
        """Several columns' pages as one histogram, filled one page at a time."""
        from ..core.hists import TH1D

        hist_name = name or "pageSizeHist"
        sizes = self._pages_of(columns)
        if not sizes:
            hist = TH1D()
            hist.SetName(hist_name)
            hist.SetTitle(title)
            hist.SetXTitle("Page size (B)")
            hist.SetYTitle("N_{pages}")
            return hist
        hist = _histogram(hist_name, title, *sizes, bins)
        hist.SetXTitle("Page size (B)")
        hist.SetYTitle("N_{pages}")
        return hist

    def _spanned_pages(self, kinds: list[int]) -> list[tuple[int, list[int]]]:
        """Gather non-empty page-size lists for each requested column encoding."""
        spanned: list[tuple[int, list[int]]] = []
        for column_type in kinds or self.GetColumnTypes():
            sizes = self._pages_of(self.GetColumnsByType(column_type))
            if sizes:
                spanned.append((int(column_type), sizes))
        return spanned

    def _stacked(self, kinds: list[int], name: str, title: str, bins: int) -> Any:
        """A histogram an encoding, over one range that spans every page asked for."""
        from ..core.stacks import THStack

        hist_name = name or "pageSizeHist"
        stack = THStack(hist_name, title or PER_TYPE_TITLE)
        spanned = self._spanned_pages(kinds)
        if not spanned:
            return stack
        low = min(min(sizes) for _kind, sizes in spanned)
        high = max(max(sizes) for _kind, sizes in spanned)
        for column_type, sizes in spanned:
            stack.Add(_filled_page_hist(hist_name, column_type, sizes, bins, low, high))
        return stack

    def _pages_of(self, columns: list[int]) -> list[int]:
        """Every page size of every column given, in the order the columns come."""
        sizes: list[int] = []
        for column in columns:
            sizes.extend(self._column_info(column).GetCompressedPageSizes())
        return sizes

    def GetFieldTreeInspector(self, which: Any) -> RFieldTreeInspector:
        """``GetFieldTreeInspector(id)`` or ``(name)``: ROOT refuses one the file has not."""
        if isinstance(which, str):
            field = self._descriptor.FindFieldId(which)
            if int(field) not in self._fields:
                raise RException(f"Could not find field `{which}`")
            return self._fields[int(field)]
        found = self._fields.get(int(which))
        if found is None:
            raise RException(f"No field with ID {int(which)} present")
        return found

    def GetFieldCountByType(self, pattern: Any, subfields: bool = True) -> int:
        """``GetFieldCountByType(pattern[, searchInSubfields])``: fields whose type matches.

        The pattern is C++'s ``std::regex`` matched whole, as ROOT matches it; without
        ``searchInSubfields`` only the fields directly under the field zero are counted.
        """
        return len(self._fields_matching(pattern, subfields, by_type=True))

    def GetFieldsByName(self, pattern: Any, subfields: bool = True) -> list[int]:
        """``GetFieldsByName(pattern[, searchInSubfields])``: ids of fields so named."""
        return self._fields_matching(pattern, subfields, by_type=False)

    def _fields_matching(self, pattern: Any, subfields: bool, *, by_type: bool) -> list[int]:
        """Fields of the tree whose type or name the pattern matches whole."""
        import re

        wanted = re.compile(str(pattern))
        found: list[int] = []
        for field, held in self._fields.items():
            descriptor = held.GetDescriptor()
            if not subfields and not self._is_top(descriptor):
                continue
            text = descriptor.GetTypeName() if by_type else descriptor.GetFieldName()
            if wanted.fullmatch(str(text)):
                found.append(field)
        return found

    @staticmethod
    def _is_top(descriptor: Any) -> bool:
        """Whether a field lies directly under the field zero.

        ROOT says so by the field's parent being the zero's id, which this library's
        descriptor leaves invalid where the file records no field zero; a file's schema
        marks its top-level fields as their own parent instead.
        """
        return int(descriptor.GetParentId()) in (kInvalidDescriptorId, descriptor.GetId())

    def PrintFieldTreeAsDot(self, *args: Any) -> None:
        """``PrintFieldTreeAsDot([field[, os]])``: the field tree as a graph ROOT draws."""
        from ...cppstd.streams import cout

        stream, root = cout, self._descriptor.GetFieldZero()
        for argument in args:
            if hasattr(argument, "GetId"):
                root = argument
            else:
                stream = argument
        stream.write(self._dot_of(root))

    def _dot_of(self, root: Any) -> str:
        """The graph of one field and its children, as ROOT spells it node by node."""
        lines = ["digraph D {\n", "node[shape=box]\n"]
        self._dot_node(root, root.GetParentId() == kInvalidDescriptorId, lines)
        if root.GetParentId() == kInvalidDescriptorId:
            lines.append("}")
        return "".join(lines)

    def _dot_node(self, field: Any, zero: bool, lines: list[str]) -> None:
        """One node of the graph, then each child's link and the child itself."""
        node = "0" if zero else str(field.GetId() + 1)
        lines.append(f"{node}[label=<")
        lines.append(_dot_label(field) if zero else _dot_summary(field))
        lines.append(">]\n")
        for child in field.GetLinkIds():
            below = self._descriptor.GetFieldDescriptor(int(child))
            lines.append(f"{node}->{below.GetId() + 1}\n")
            self._dot_node(below, False, lines)


def _filled_page_hist(
    prefix: str, column_type: int, sizes: list[int], bins: int, low: int, high: int
) -> Any:
    """Build and fill one per-encoding page-size histogram over a shared axis range."""
    from ..core.hists import TH1D

    named = column_type_name(column_type)
    hist = TH1D(prefix + named, named, bins, low, high + (high - low) / bins)
    for size in sizes:
        hist.Fill(size)
    return hist


class ENTupleMergingMode:
    """``ROOT::Experimental::Internal::ENTupleMergingMode``: how two models are reconciled.

    ``kFilter`` keeps the first source's model and drops every column the sources after it
    carry in addition, ``kStrict`` refuses a source whose schema is not exactly the
    first's, and ``kUnion`` widens the output to every column of every source, giving the
    entries of a source that has none of them that type's default value.
    """

    kFilter = 0
    kStrict = 1
    kUnion = 2

    @staticmethod
    def ToString(mode: Any) -> str:
        """``ToString(mode)``: the mode's name, as ROOT's own header spells it."""
        return ("Filter", "Strict", "Union")[int(mode)]


def ToString(mode: Any) -> str:
    """``ToString(mode)``: the name of an RNTuple merging mode, as ROOT's header spells it.

    ``ROOT::Experimental::Internal``'s own free function - a translation unit says
    ``using namespace ROOT::Experimental;`` and calls it unqualified, and the translation
    reaches it as a name of the ROOT namespace - so it is a function and not a member of
    the enumeration, as :meth:`ENTupleMergingMode.ToString` is.
    """
    return ENTupleMergingMode.ToString(mode)


class RNTupleMergeOptions:
    """``ROOT::Internal::RNTupleMergeOptions``: configuration for :class:`RNTupleMerger`."""

    def __init__(self) -> None:
        #: The compression the merged file keeps, or nothing at all - ROOT's own default -
        #: in which case the destination sink's is what the pages are written at.
        self.fCompressionSettings: int | None = None
        #: How a source whose model is not the first's is treated.
        self.fMergingMode: int = ENTupleMergingMode.kFilter
        self.fExtraVerbose: bool = False


class RNTupleMerger:
    """``ROOT::Internal::RNTupleMerger``: merge multiple RNTuple files into one output."""

    def __init__(self, destination: Any = None) -> None:
        self._destination = destination

    def Merge(
        self,
        sources: Any,
        options: RNTupleMergeOptions | None = None,
        destination: Any = None,
        ntuple_name: str = "",
    ) -> Any:
        """Merge RNTuples into ``destination``, from page sources or from ``(name, path)``.

        A merger made over a page sink is given page sources, and copies their pages
        sealed: each cluster's pages of each column, in the order the file keeps them, as
        they lie on disk. A page whose checksum is not the checksum of its bytes stops the
        merge where it is read, as ROOT's page source stops it. What comes back is ROOT's
        ``RResult<void>``, which is false where the merge was refused before it began - a
        compression the destination does not write being the one such refusal here.
        """
        given = list(sources)
        if not given:
            raise RException("RNTupleMerger::Merge requires at least one source")
        if destination is None and _is_page_sink(self._destination):
            return self._merge_sealed(given, options)
        self._merge_between_files(given, destination, ntuple_name)
        return RResult(None)

    def _merge_between_files(self, specs: list[Any], destination: Any,
                             ntuple_name: str) -> None:  # fmt: skip
        """Merge the ``(name, path)`` pairs by values: a reader of each, and a writer of the
        schema the first one holds."""
        from .reading import RNTupleReader

        target = str(destination or self._destination)
        first_name, first_path = specs[0]
        out_name = ntuple_name or str(first_name)
        first = RNTupleReader.Open(str(first_name), str(first_path))
        fields = {f.GetFieldName(): f.GetTypeName()
                  for f in first.GetDescriptor().GetTopLevelFields()}
        with _destination(target, RNTupleWriteOptions()) as out:
            ntuple = out.rntuple(out_name, fields)
            for s_name, s_path in specs:
                reader = RNTupleReader.Open(str(s_name), str(s_path))
                if int(reader.GetNEntries()) > 0 and fields:
                    batch = {fname: reader.column(fname) for fname in fields}
                    ntuple.extend(batch)

    def _merge_sealed(self, sources: list[Any], options: Any = None) -> Any:
        """Copy every source's clusters into the destination sink, page by page, sealed.

        A page whose column range lies at the compression the destination writes is copied
        as it lies - ROOT's fastest merging level - and one at another compression is
        unzipped and zipped again at the destination's, which is ROOT's second: the
        encoding is the same either way, so nothing of the elements is re-packed. The
        destination's compression is the one its write options asked for, as ROOT's merger
        takes the sink's own.
        """
        sink = self._destination
        sealer, keeps = _resealer(sink)
        refused = _compression_mismatch(options, keeps)
        if refused is not None:
            return RResult(error=refused)
        mode = int(getattr(options, "fMergingMode", ENTupleMergingMode.kFilter))
        sources[0].Attach()
        prototype = sources[0].GetSharedDescriptorGuard()
        deferred, refused = _compared_sources(sources, prototype, mode)
        if refused is not None:
            return RResult(error=refused)
        # The destination's schema is the first source's, projections and all: a projected
        # field is a name for another field's pages, and a merge into a model that lost it
        # would write those values twice under the two names.
        wanted = RNTupleDescriptor.RCreateModelOptions()
        wanted.SetReconstructProjections(True)
        sink.Init(prototype.CreateModel(wanted))
        if not _merged_sources(sources, prototype, mode, sink, sealer, keeps, deferred):
            # ROOT says so of a merge that wrote no entry, and a test reads the words.
            message("Warning", "ROOT.NTuple.Merge",
                    f"Output RNTuple '{prototype.GetName()}' has no entries.")  # fmt: skip
        sink.CommitDataset()
        return RResult(None)


def _compared_sources(sources: list[Any], prototype: Any,
                      mode: int) -> tuple[list[tuple[Any, BaseException]], str | None]:  # fmt: skip
    """Later sources attached and compared with the prototype, or ``None`` where one refuses.

    ROOT compares a source's schema before it copies a page of it, and before the
    destination model is built from the first one: a source whose fields cannot be merged is
    refused for what it is, rather than for whatever the writer makes of the prototype's
    model first - a ``std::string`` field of the prototype is one this writer cannot
    declare. A source that will not open is not that refusal: ROOT meets an unopenable
    later source only at its own turn, with the earlier sources' pages already copied, so
    its error is kept here and raised where that turn comes.
    """
    deferred: list[tuple[Any, BaseException]] = []
    for source in sources[1:]:
        try:
            source.Attach()
        except Exception as why:
            deferred.append((source, why))
            continue
        refused = _schema_refusal(source.GetSharedDescriptorGuard(), prototype, mode)
        if refused is not None:
            return deferred, refused
    return deferred, None


def _merged_sources(sources: list[Any], prototype: Any, mode: int, sink: Any,
                    sealer: Any, keeps: int | None,
                    deferred: list[tuple[Any, BaseException]]) -> int:  # fmt: skip
    """Every source's clusters into the destination, and how many entries were written.

    The destination is the prototype model's, so a source whose fields are kept in another
    order - or numbered differently - has its pages written where its fields are, not where
    its columns were: ROOT's merger sorts them out by name too. A union merge grows the
    model with each source's own fields before that source's clusters are copied, so where
    a column is written is asked again for each source.
    """
    names = _top_level_names(prototype)
    copied = 0
    for source in sources:
        if deferred and deferred[0][0] is source:
            _source, why = deferred.pop(0)
            raise why
        guarded = source.GetSharedDescriptorGuard()
        if mode == ENTupleMergingMode.kUnion and source is not sources[0]:
            names = _widened(sink, guarded, names)
        copied += _copied_clusters(source, guarded, sink, sealer, keeps, _written(sink, prototype))
    return copied


def _top_level_names(descriptor: Any) -> set[str]:
    """The names of a schema's top-level fields."""
    return {str(field.GetFieldName()) for field in descriptor.GetTopLevelFields()}


def _widened(sink: Any, descriptor: Any, names: set[str]) -> set[str]:
    """The destination model grown by the fields only this source has, and every name it now
    holds.

    ROOT's union merge takes a source's own fields into the destination before it copies
    that source's clusters, so the columns they bring hold that source's values from the
    entry it begins at and read as their type's default for the entries before it - a late
    model extension, which the sink's writer is the one to make. A projected field is one
    the source computed from another field's values, and joining one is ROOT's own separate
    step, which this merge does not make: the field is kept out of the destination.
    """
    extra = [
        (str(field.GetFieldName()), str(field.GetTypeName()))
        for field in descriptor.GetTopLevelFields()
        if str(field.GetFieldName()) not in names and not field.IsProjectedField()
    ]
    for name, kind in extra:
        _added_field(sink, name, kind)
    return names | {name for name, _kind in extra}


def _added_field(sink: Any, name: str, kind: str) -> None:
    """One field joined to the destination after its schema was written: the writer's own
    late model extension, which is what ROOT's merger calls its sink's ``UpdateSchema`` for."""
    from .model import RFieldBase
    from .modelext import RNTupleModelUpdater

    writer = getattr(sink, "_writer", None)
    if writer is None:
        raise UnsupportedFeatureError(
            "a union merge adds the fields only a later source has to the destination's "
            "schema, which needs the writer behind the destination's page sink: merge "
            "into an RPageSinkFile rather than into a sink that writes no file of its own"
        )
    field = RFieldBase.Create(name, kind).Unwrap()
    updater = RNTupleModelUpdater(writer)
    updater.BeginUpdate()
    updater.AddField(field)
    updater.CommitUpdate()


#: The largest page a run of a column's default value is written in, in bytes as the
#: elements are stored: ROOT's merger writes those pages no larger than its own
#: ``kPageSizeLimit``.
ZERO_PAGE_LIMIT = 256 * 1024


class _DefaultPage:
    """A page holding one run of a column's default value, as a sink seals one.

    ROOT's merger asks its page allocator for a zeroed page so that a field a source has no
    column of reads as its type's default value - zero - for that source's entries, and
    zero is what every column's default is. This is that page: the elements' own width of
    zeros, and how many elements they are.
    """

    def __init__(self, n_bytes: int, n_elements: int) -> None:
        self._zeros = np.zeros(n_bytes, np.uint8)
        self._n_elements = int(n_elements)

    def GetBuffer(self) -> Any:
        return self._zeros

    def GetNBytes(self) -> int:
        return int(self._zeros.size)

    def GetNElements(self) -> int:
        return self._n_elements


def _default_pages(sealer: Any, column_type: Any, n_elements: int) -> list[Any]:
    """``n_elements`` of a column's default value, sealed into pages at the destination's own
    compression and checksum: ROOT's ``GenerateZeroPagesForColumns``, page by page."""
    from .pages import RColumnElementBase

    element = RColumnElementBase.Generate(column_type)
    width = max(int(element.GetSize()), 1)
    per_page = max(ZERO_PAGE_LIMIT // width, 1)
    return [
        sealer.SealPage(_DefaultPage(min(per_page, int(n_elements) - start) * width,
                                     min(per_page, int(n_elements) - start)), element)
        for start in range(0, int(n_elements), per_page)
    ]  # fmt: skip


class _Written:
    """One of the destination's columns, and how many elements an entry adds to it."""

    __slots__ = ("column", "per_entry", "type")

    def __init__(self, column: int, per_entry: int | None, kind: Any) -> None:
        #: The column's number in the file being written.
        self.column = int(column)
        #: The elements one entry adds to it, or ``None`` where ROOT writes no default value
        #: in it - a field's auxiliary column, which holds one element per item of a
        #: collection rather than per entry.
        self.per_entry = per_entry
        #: The column type its elements are stored as, as ``ENTupleColumnType`` numbers it.
        self.type = kind


def _written(sink: Any, prototype: Any = None) -> dict[tuple[str, int, int], _Written]:
    """Where each of the destination's columns lies, by the field it belongs to.

    C++ numbers a column by its place in the model, and two files that hold the same fields
    in another order number them differently; ROOT's merger follows the field - the
    representation of it, since a field may be stored more than one way, and the column's
    own place in that representation, since one representation may be several columns - and
    so does this, reading the schema the destination is writing rather than a source's.
    A sink that writes no file of its own - a page sink a program defines, which only takes
    the pages - was initialised from the prototype's model, so its columns are the
    prototype's: the file it never writes cannot be asked.
    """
    try:
        schema = _destination_schema(sink)
    except UnsupportedFeatureError:
        if prototype is None:
            raise
        schema = _schema_of(prototype)
    return {
        key: _Written(column, _per_entry(schema, field.id, column),
                      _root_column_type(schema, column))
        for field in schema.fields
        for key, column in _field_column_keys(schema, field)
    }  # fmt: skip


def _schema_of(descriptor: Any) -> Any:
    """The schema a source's descriptor describes, as the reader keeps it.

    A descriptor is the reader's own view of one file, and a merge reads the fields and
    columns under it - the qualified names, the representations and the role of each field -
    which is where the reader's schema keeps them.
    """
    return descriptor._ntuple._store.schema


def _destination_schema(sink: Any) -> Any:
    """The schema of the file the destination is writing, as its writer holds it.

    A merge asks the destination which columns it has now, because a union merge grows them
    as it goes; the sink's writer is the only place that answer lives, and both of the page
    sinks that take part in a merge keep theirs there.
    """
    writer = getattr(sink, "_writer", None)
    layer = getattr(writer if writer is not None else sink, "_sink", None)
    if layer is None or not hasattr(layer, "ntuple"):
        raise UnsupportedFeatureError(
            "a merge reads the schema of the file it writes, which this page sink holds no "
            "writer for: merge into an RPageSinkFile or an RPagePersistentSink"
        )
    return layer.ntuple._schema


def _root_column_type(schema: Any, column: Any) -> int:
    """ROOT's number for one of the writer's columns, as ``ENTupleColumnType`` gives it.

    The number a file keeps for an encoding is not the number the C++ enumeration gives it,
    and the writer numbers its own encodings from zero, so a column's number is looked up by
    name - as the reader's column descriptor answers ``GetType`` too.
    """
    found = ENCODINGS.get(int(schema.columns[int(column)].type))
    if found is None:
        return ENTupleColumnType.kUnknown
    return int(getattr(ENTupleColumnType, "k" + found.name, ENTupleColumnType.kUnknown))


def _field_column_keys(schema: Any, field: Any) -> list[tuple[tuple[str, int, int], Any]]:
    """A field's own columns, each with the name ROOT's merger matches it by: the field's
    qualified name, the representation it belongs to, and its place in it.

    A projected field has no column of its own - it names another field's pages - so it
    names none here: the values it reads are copied once, into the field that holds them.
    """
    if int(field.id) in {int(owner) for _column, owner in schema.aliases}:
        return []
    name = _qualified_name(schema, field.id)
    return [
        ((name, rep, index), int(column))
        for rep, group in enumerate(field.columns)
        for index, column in enumerate(group)
    ]


def _qualified_name(schema: Any, field_id: Any) -> str:
    """A field's name with its ancestors' before it, as ROOT's qualified name spells it.

    A top-level field is its own parent in this library's schema, which is where the walk
    up the tree ends.
    """
    names: list[str] = []
    seen = int(field_id)
    while True:
        field = schema.fields[seen]
        names.append(str(field.name))
        parent = int(field.parent)
        if parent == seen:
            return ".".join(reversed(names))
        seen = parent


#: The structural roles whose columns hold one element per *item* rather than per entry: a
#: collection's and a variant's, which a run of entries that hold no item has none of. The
#: file numbers the roles from plain as zero, so these are its numbers.
_ITEM_ROLES = (1, 3)


def _per_entry(schema: Any, field_id: Any, column: Any) -> int | None:
    """How many elements one entry of a cluster adds to a column, or ``None`` for a column
    ROOT writes no default value in.

    Only a field's first column holds one element per entry: the columns after it are read
    through that one - a string's characters through its lengths, a collection's items
    through its offsets - so a run of entries with no value has none of theirs either. A
    field *inside* a collection or a variant holds one element per item, and a cluster of no
    items holds none of them. A later representation of a field is no column of this kind
    either, which ROOT refuses to merge at all.
    """
    field = schema.fields[int(field_id)]
    if not field.columns or int(field.columns[0][0]) != int(column):
        return None
    count = max(int(field.array_size), 1)
    parent = int(field.parent)
    while parent != int(field.id):
        above = schema.fields[parent]
        if above.role in _ITEM_ROLES:
            return None
        count *= max(int(above.array_size), 1)
        if int(above.parent) == parent:
            # The top of the chain, a field that is its own parent: the walk is over, and
            # the count it has is the elements one entry adds - the product of the fixed
            # sizes of the arrays the field is nested in, each counted once.
            break
        parent = int(above.parent)
    return count


def _held_by_cluster(entries: Any, descriptor: Any, column: int) -> bool | None:
    """Whether a cluster holds a column's own pages, ``False`` where another representation
    of the field holds the cluster's values instead, and ``None`` where the column has no
    page list in the cluster at all - it was added to the schema after the cluster was
    written, which is where a deferred column's values begin."""
    columns = entries._cluster.columns
    if not 0 <= int(column) < len(columns):
        return None
    if not columns[int(column)].suppressed:
        return True
    field_id = int(descriptor.GetColumnDescriptor(int(column)).GetFieldId())
    sibling_active = any(
        int(descriptor.GetColumnDescriptor(other).GetFieldId()) == field_id
        and not columns[other].suppressed
        for other in range(len(columns))
    )
    return False if sibling_active else None


def _committed_defaults(sink: Any, sealer: Any, written: _Written, n_elements: int) -> None:
    """A destination column's default value, ``n_elements`` of it, sealed into the sink."""
    if n_elements <= 0:
        return
    for page in _default_pages(sealer, written.type, n_elements):
        sink.CommitSealedPage(written.column, page)


def _column_field_name(descriptor: Any, column: int) -> str:
    """The qualified name of the field a column belongs to."""
    described = descriptor.GetColumnDescriptor(column)
    return str(descriptor.GetQualifiedFieldName(described.GetFieldId()))


def _column_field_type(descriptor: Any, column: int) -> str:
    """The C++ type name of the field a column belongs to."""
    described = descriptor.GetColumnDescriptor(column)
    return str(descriptor.GetFieldDescriptor(described.GetFieldId()).GetTypeName())


def _field_types(descriptor: Any) -> dict[str, str]:
    """The C++ type name of each of a schema's top-level fields, by the field's name.

    ROOT's comparison of two schemas is a walk of their *fields*, one level of the tree at a
    time, so the fields it reports a source missing are the top-level ones - a projected
    field among them, which holds no column of its own and is no column's name here.
    """
    return {str(field.GetFieldName()): str(field.GetTypeName())
            for field in descriptor.GetTopLevelFields()}  # fmt: skip


def _field_refusal(descriptor: Any, prototype: Any) -> str | None:
    """Why a field the two schemas share is not the model's, in ROOT's words, or ``None``.

    ROOT compares the fields of two schemas one level of the tree at a time: a shared top
    level field is the same field when its type name is the model's and each of its
    children is, in the order the two files link them. An *untyped* record - a record field
    whose type name is empty, holding children a program chose - is compared by those
    children, which is the only thing that tells two of them apart.
    """
    source = {str(field.GetFieldName()): field for field in descriptor.GetTopLevelFields()}
    for mine in prototype.GetTopLevelFields():
        other = source.get(str(mine.GetFieldName()))
        if other is None:
            continue
        why = _compared_field(mine, other, prototype, descriptor)
        if why is not None:
            return why
    return None


def _compared_field(mine: Any, other: Any, prototype: Any, descriptor: Any) -> str | None:
    """Why one field of the model and the field of the same place in a source differ."""
    if str(mine.GetTypeName()) != str(other.GetTypeName()):
        return (f"Field `{other.GetFieldName()}` has a type incompatible with a "
                f"previously-seen field with the same name: (old: {mine.GetTypeName()}, "
                f"new: {other.GetTypeName()})")
    under = other.GetLinkIds()
    if len(mine.GetLinkIds()) != len(under):
        return (f"Field `{other.GetFieldName()}` has a different number of children than "
                f"previously-seen field with the same name (old: {len(mine.GetLinkIds())}, "
                f"new: {len(under)})")
    for ours, their_id in zip(mine.GetLinkIds(), under, strict=True):
        why = _compared_field(prototype.GetFieldDescriptor(ours),
                              descriptor.GetFieldDescriptor(their_id), prototype, descriptor)
        if why is not None:
            return why
    return None


def _schema_refusal(descriptor: Any, prototype: Any, mode: int) -> str | None:
    """Why a merge of this source into the prototype model is refused, as ROOT refuses it.

    A field of the prototype model this source does not have is refused in both ``kFilter``
    and ``kStrict``; a source field the model does not have is refused in ``kStrict``
    alone, since ``kUnion`` widens the model instead. A shared field of another C++ type is
    refused whatever the mode, its pages not being the model's to read, and so is a column
    of another type - but the split and unsplit versions of one number are the same values
    packed differently, and ROOT merges those. The words and the order the checks fall in
    are ROOT's own, because a test reads them.
    """
    for why in (_field_refusal(descriptor, prototype),
                _column_refusal(prototype, descriptor)):  # fmt: skip
        if why is not None:
            return why
    return _mode_refusal(descriptor, prototype, mode)


def _mode_refusal(descriptor: Any, prototype: Any, mode: int) -> str | None:
    """Why the merge *mode* will not take this source, in ROOT's words, or ``None``.

    A mode of ``kUnion`` passes over both differences: it widens the model to the source's
    fields and fills the model's own with their default values. Otherwise a field of the
    model the source does not have is refused, and ``kStrict`` refuses one the model does
    not have as well. ``kFilter`` drops those, so it has nothing to say about them.
    """
    if mode == ENTupleMergingMode.kUnion:
        return None
    missing = _fields_only_in(prototype, descriptor)
    if missing:
        return _listed("Source RNTuple is missing the following fields:", missing)
    extra = _fields_only_in(descriptor, prototype)
    if mode != ENTupleMergingMode.kStrict or not extra:
        return None
    return _listed("Source RNTuple has extra fields that the destination RNTuple doesn't "
                   "have:", extra)  # fmt: skip


def _fields_only_in(one: Any, other: Any) -> dict[str, str]:
    """The fields of one schema the other has not, by name and C++ type."""
    theirs = _field_types(other)
    return {name: kind for name, kind in _field_types(one).items() if name not in theirs}


#: A number's column type spelled with and without a split: the same values, packed.
UNSPLIT = {"SplitInt16": "Int16", "SplitInt32": "Int32", "SplitInt64": "Int64",
           "SplitUInt16": "UInt16", "SplitUInt32": "UInt32", "SplitUInt64": "UInt64",
           "SplitIndex32": "Index32", "SplitIndex64": "Index64",
           "SplitReal32": "Real32", "SplitReal64": "Real64"}  # fmt: skip


def _split_or_unsplit(one: Any, other: Any) -> bool:
    """Whether two column types are the same number's, split and unsplit.

    A column type is told by its ROOT name rather than by the number the enumeration
    gives it, because the numbers of a split type and of the type it splits are two
    names of one number's packing: ``Real32`` and ``SplitReal32`` are the same values,
    which ROOT merges, while ``Real32`` and ``Real64`` are not.
    """
    mine, theirs = column_type_name(one), column_type_name(other)
    return UNSPLIT.get(mine) == theirs or UNSPLIT.get(theirs) == mine


def _column_refusal(prototype: Any, descriptor: Any) -> str | None:
    """The first shared field whose columns are of another type, in ROOT's words.

    ROOT refuses one: a column's type says how its elements are packed, and a page of one
    cannot be read as the other unless they are the split and unsplit versions of the same
    number, which carry the same values.
    """
    for name, mine in _field_columns(prototype).items():
        theirs = _field_columns(descriptor).get(name)
        if theirs is None:
            continue
        for number, (one, other) in enumerate(zip(mine, theirs, strict=False)):
            if str(one) == str(other) or _split_or_unsplit(one, other):
                continue
            return (f"{number}-th column of field `{name.split('.')[-1]}` has a different "
                    f"column type of the same column on the previously-seen field with the "
                    f"same name (old: {column_type_name(one)}, new: "
                    f"{column_type_name(other)})")
    return None


def _field_columns(descriptor: Any) -> dict[str, list[str]]:
    """Each field's column types, by the qualified name of the field."""
    held: dict[str, list[str]] = {}
    for column in _physical_columns(descriptor):
        described = descriptor.GetColumnDescriptor(column)
        held.setdefault(_column_field_name(descriptor, column), []).append(described.GetType())
    return held


def _listed(heading: str, fields: dict[str, str]) -> str:
    """A heading and then each field as ROOT lists it: its name, then its type."""
    return heading + "".join(f"\n  {name} : {kind}" for name, kind in fields.items())


def _copied_clusters(source: Any, descriptor: Any, sink: Any, sealer: Any,
                     keeps: int | None,
                     placed: dict[tuple[str, int, int], _Written]) -> int:  # fmt: skip
    """Every cluster of one source, its columns' pages one at a time into the sink, and how
    many entries were written.

    A source column the destination model does not have is dropped, which is what the
    filtering merge means: the destination holds the model's fields and nothing else. A
    schema of no fields at all contributes no entry: ROOT's own walk of a source's clusters
    begins at the first cluster the *first column* holds an element of, and a file of no
    columns holds none.
    """
    if not _schema_of(descriptor).columns:
        return 0
    here = _source_columns(descriptor)
    entries_copied = 0
    for cluster in range(int(descriptor.GetNClusters())):
        entries = descriptor.GetClusterDescriptor(cluster)
        _copied_cluster(source, descriptor, entries, cluster, sink, sealer, keeps, placed, here)
        sink.CommitCluster(entries.GetNEntries())
        entries_copied += int(entries.GetNEntries())
    return entries_copied


def _source_columns(descriptor: Any) -> dict[tuple[str, int, int], int]:
    """A source's columns, each by the name the destination's columns are matched by."""
    schema = _schema_of(descriptor)
    return {
        key: column for field in schema.fields for key, column in _field_column_keys(schema, field)
    }  # fmt: skip


def _copied_cluster(source: Any, descriptor: Any, entries: Any, cluster: int, sink: Any,
                    sealer: Any, keeps: int | None,
                    placed: dict[tuple[str, int, int], _Written],
                    here: dict[tuple[str, int, int], int]) -> None:  # fmt: skip
    """One cluster of a source: each destination column's pages, or the default value where
    the source holds none of it.

    A destination column this source has no column of at all is one a field of another
    source brought, and every entry of the cluster is that type's default. A column whose
    page list this cluster has not is a field added after the cluster was written, whose
    values begin at the first entry after it. A column the cluster holds values of from a
    later element on is a deferred one, and the entries before its first element are the
    default too - ROOT relies on the file's own deferred-column rule for the first source
    and writes the run of zeros for every later one, while this library's writer records
    the elements it is given rather than the entries a column covers, so the run is written
    either way. A column another representation of its field took the cluster's values for
    is left as it is, with no page of its own.
    """
    for key, written in placed.items():
        mine = here.get(key)
        holds = None if mine is None else _held_by_cluster(entries, descriptor, mine)
        if holds is None:
            _committed_defaults(sink, sealer, written,
                                int(entries.GetNEntries()) * (written.per_entry or 0))  # fmt: skip
            continue
        if mine is None or not holds:
            continue
        # The entries before the column's own first element are the default value: a
        # cluster's column may begin partway through it, a field having been added then.
        hole = int(entries.GetColumnRange(mine).GetFirstElementIndex()) - int(
            entries.GetFirstEntryIndex()
        )
        _committed_defaults(sink, sealer, written, max(hole, 0) * (written.per_entry or 0))
        _copied_column(source, descriptor, entries, cluster, mine, written, sink, sealer, keeps)


def _copied_column(source: Any, descriptor: Any, entries: Any, cluster: int, column: int,
                   written: _Written, sink: Any, sealer: Any,
                   keeps: int | None) -> None:  # fmt: skip
    """One column's pages in one cluster, into the destination's column, resealed where its
    compression or its encoding is not the destination's.

    Two files may hold one number packed differently - the plain column a merge into an
    uncompressed file keeps, and the split one a compressed file writes - and a page of one
    is no page of the other: it is unsealed into the memory of the type the field holds and
    sealed again as the destination stores it, which is ROOT's slowest merging level.
    """
    from .pages import RColumnElementBase
    from .views import RNTupleLocalIndex

    mine = descriptor.GetColumnDescriptor(column).GetType()
    stored_as = entries.GetColumnRange(column).GetCompressionSettings()
    reseal = sealer is not None and (
        _resealing(stored_as, keeps) or column_type_name(mine) != column_type_name(written.type)
    )
    elements = (RColumnElementBase.Generate(mine), RColumnElementBase.Generate(written.type))
    held = entries.GetColumnRange(column).GetNElements()
    at = 0
    while at < held:
        sealed = _page_sealed(source, column, RNTupleLocalIndex(cluster, at))
        if reseal:
            sealed = _resealed(source, sealer, elements, sealed)
        sink.CommitSealedPage(written.column, sealed)
        at += max(int(sealed.GetNElements()), 1)


def _page_sealed(source: Any, column: int, index: Any) -> Any:
    """The sealed page an element lies in, read into a buffer of the size it first asks for:
    ROOT's merger's own two calls."""
    sealed = _sealed_page()
    source.LoadSealedPage(column, index, sealed)
    sealed.SetBuffer(np.zeros(sealed.GetBufferSize(), np.uint8))
    source.LoadSealedPage(column, index, sealed)
    return sealed


def _resealer(sink: Any) -> tuple[Any, int | None]:
    """A sink that seals pages at the destination's write options, and the compression it
    keeps: a destination whose options say nothing is left to copy pages as they lie."""
    from .pages import RPageSink

    options = sink.GetWriteOptions() if hasattr(sink, "GetWriteOptions") else None
    if options is None:
        return None, None
    return RPageSink("", options), int(options.GetCompression())


def _compression_mismatch(options: Any, keeps: int | None) -> str | None:
    """Why a merge asked for a compression its destination does not write, or ``None``.

    ROOT refuses one: the pages a merger copies are written at the destination's setting,
    so a merge told to make another would have to lie about the file's footer - which is
    the "different compression than the sink" its ``Merge`` reports rather than does.
    """
    given = getattr(options, "fCompressionSettings", None)
    if given is None or keeps is None or int(given) == int(keeps):
        return None
    return (
        f"The compression given to RNTupleMergeOptions is different from that of the "
        f"sink! (opts: {int(given)}, sink: {int(keeps)}) This is currently unsupported."
    )


def _resealing(stored_as: Any, keeps: int | None) -> bool:
    """Whether a page's column range lies at another compression than the destination's.

    A suppressed range has no compression at all, and a destination with no options keeps
    whatever it is given, so neither is a page to recompress.
    """
    return stored_as is not None and keeps is not None and int(stored_as) != keeps


def _resealed(source: Any, sealer: Any, elements: tuple[Any, Any], sealed: Any) -> Any:
    """One page unsealed into the memory of the type its field holds and sealed again as the
    destination stores it: ROOT's own re-sealing, where the zip - and, of a column another
    file packs differently, the encoding - is remade and the elements are not touched."""
    from .pages import RPageSource

    mine, theirs = elements
    page = RPageSource("").UnsealPage(sealed, mine).Unwrap()
    return sealer.SealPage(page, theirs)


class _ExportFilterType:
    """``RNTupleExporter::EFilterType``: whether a filter's set keeps the types it names.

    ``kBlacklist`` exports every column type the set does not name, ``kWhitelist`` only
    the ones it does - ROOT's own reading of the flag, in the order its enumerators have.
    """

    kBlacklist = 0
    kWhitelist = 1


class _ExportFilter:
    """``RNTupleExporter::RFilter<ENTupleColumnType>``: the encodings a dump keeps or drops."""

    def __init__(self) -> None:
        from ..stl import std

        #: The column types the filter speaks of, as ``std::unordered_set`` holds them.
        self.fSet: Any = std.unordered_set["ROOT::ENTupleColumnType"]()
        self.fType: int = _ExportFilterType.kBlacklist


class _ExportPagesOptions:
    """``RNTupleExporter::RPagesOptions``: where the pages go and what of them is kept."""

    kNone = 0x0
    #: Keep the eight bytes XXH3-64 a page may end with.
    kIncludeChecksums = 0x1
    #: Report the progress of the dump, which ROOT writes to stderr.
    kShowProgressBar = 0x2
    #: Uncompress each page but do not unpack it, which no checksum can survive.
    kDecompress = 0x04
    kDefaults = kShowProgressBar

    def __init__(self) -> None:
        #: The directory the pages are written to, "." as ROOT's own default.
        self.fOutputPath: str = "."
        self.fFlags: int = self.kDefaults
        #: Which column types are kept: every one of them until a set says otherwise.
        self.fColumnTypeFilter: _ExportFilter = _ExportFilter()


class _ExportPagesResult:
    """``RNTupleExporter::RPagesResult``: the files a dump wrote, in the order it wrote them."""

    def __init__(self, names: list[str] | None = None) -> None:
        from ..stl import std

        self.fExportedFileNames: Any = std.vector["std::string"](list(names or []))


class RNTupleExporter:
    """``ROOT::Experimental::Internal::RNTupleExporter``: an RNTuple's pages, a file each.

    A page is written as the file keeps it: its bytes as they lie on disk, with the
    checksum that ends it when the caller asks for it and without it otherwise. The name
    of a page's file says everything a reader of the dump needs without the descriptor -
    its cluster, the field it belongs to, the column, the page's place in the column, how
    many elements it holds and the compression it was stored with:
    ``cluster_0_flt-0_page_0_elems_10_comp_0.page``, as ROOT spells it.
    """

    EFilterType = _ExportFilterType
    RFilter = _ExportFilter
    RPagesOptions = _ExportPagesOptions
    RPagesResult = _ExportPagesResult

    @staticmethod
    def ExportPages(source: Any, options: Any = None) -> Any:
        """``ExportPages(source, options)``: every page of a source, a file apiece.

        Decompressing a page and keeping its checksum cannot both be asked: the checksum
        is the checksum of the bytes on disk, so a page whose bytes are rewritten loses
        it, and ROOT refuses the pair rather than write a checksum that is not one.
        """
        chosen = _ExportPagesOptions() if options is None else options
        flags = int(chosen.fFlags)
        include = bool(flags & _ExportPagesOptions.kIncludeChecksums)
        decompress = bool(flags & _ExportPagesOptions.kDecompress)
        if include and decompress:
            raise RException(
                "RNTupleExporter::ExportPages: a page whose checksum is kept cannot be "
                "decompressed - the eight bytes after it are the checksum of the bytes "
                "on disk, and decompressing rewrites those - so ask for one or the other"
            )
        source.Attach()
        descriptor = source.GetSharedDescriptorGuard()
        columns = _physical_columns(descriptor)
        names: list[str] = []
        for cluster in descriptor.GetClusterIterable():
            for column in columns:
                if not cluster.ContainsColumn(column):
                    continue  # a column suppressed here, or one this cluster predates
                names.extend(_exported_pages(source, descriptor, cluster, column, chosen))
        if flags & _ExportPagesOptions.kShowProgressBar:
            sys.stderr.write("Export progress: 100%\n")
        return _ExportPagesResult(names)


def _exported_pages(source: Any, descriptor: Any, cluster: Any, column: int,
                    options: Any) -> list[str]:  # fmt: skip
    """One column of one cluster as files, one a page, each named as ROOT names it."""
    held = cluster.GetColumnRange(column)
    if held.IsSuppressed():  # a representation another one took this cluster's values for
        return []
    described = descriptor.GetColumnDescriptor(column)
    if not _exported(described.GetType(), options.fColumnTypeFilter):
        return []
    field = descriptor.GetQualifiedFieldName(described.GetFieldId())
    compression = held.GetCompressionSettings()
    written: list[str] = []
    pages = cluster.GetPageRange(column).GetPageInfos()
    for number, page in enumerate(pages):
        stored_as = 0 if compression is None else compression
        name = (f"cluster_{cluster.GetId()}_{field}-{described.GetIndex()}_page_{number}"
                f"_elems_{page.GetNElements()}_comp_{stored_as}.page")
        path = os.path.join(str(options.fOutputPath), name)
        with open(path, "wb") as out:
            out.write(_exported_page(source, cluster.GetId(), column, page, held,
                                    described.GetBitsOnStorage(), options))  # fmt: skip
        written.append(path)
    return written


def _exported(kind: Any, filter_: Any) -> bool:
    """Whether a column type is one the filter keeps: the set's members, or not its members."""
    if int(filter_.fType) == _ExportFilterType.kWhitelist:
        return int(kind) in filter_.fSet
    return int(kind) not in filter_.fSet


def _exported_page(source: Any, cluster: Any, column: int, page: Any, held: Any,
                   bits: Any, options: Any) -> bytes:  # fmt: skip
    """One page's bytes as a dump writes them: as stored, or unzipped but not unpacked.

    The page is read sealed - the bytes the file holds, compressed and with the checksum
    that ends them - and then either handed over as it stands or unzipped into the size
    the column's bits on storage give it, which for a truncated float is not four bytes an
    element but as many as the truncation left of it.
    """
    from .views import RNTupleLocalIndex

    # A page source is read at an element's place *in its cluster*, which is where the
    # merger reads it too; the page's own index counts from the column's first element.
    at = int(page.GetElementIndex()) - int(held.GetFirstElementIndex())
    index = RNTupleLocalIndex(int(cluster), at)
    sealed = _sealed_page()
    # The page's size first, as ROOT's own reader asks for it, and then the page itself
    # into a buffer of that size.
    source.LoadSealedPage(column, index, sealed)
    sealed.SetBuffer(np.zeros(int(sealed.GetBufferSize()), np.uint8))
    source.LoadSealedPage(column, index, sealed)
    stored = np.asarray(sealed.GetBuffer()).view(np.uint8)[: int(sealed.GetBufferSize())]
    flags = int(options.fFlags)
    if flags & _ExportPagesOptions.kDecompress:
        return _unzipped_page(stored[: int(sealed.GetDataSize())], page, bits)
    if flags & _ExportPagesOptions.kIncludeChecksums:
        return bytes(stored)
    return bytes(stored[: int(sealed.GetDataSize())])


def _unzipped_page(stored: Any, page: Any, bits: Any) -> bytes:
    """A page unzipped into the bytes its elements take packed, and unpacked no further."""
    from .zip import RNTupleDecompressor

    packed = (int(page.GetNElements()) * int(bits) + 7) // 8
    target = np.zeros(packed, np.uint8)
    RNTupleDecompressor.Unzip(stored, len(stored), packed, target)
    return bytes(target)


#: The title a page-size distribution over several column types is given, ROOT's own.
PER_TYPE_TITLE = "Per-column type page size distribution"

_HIST_NAMES: dict[int, tuple[str, str]] = {
    ENTupleInspectorHist.kCount: ("colTypeCountHist", "Column count by type"),
    ENTupleInspectorHist.kNElems: ("colTypeElemCountHist", "Number of elements by column type"),
    ENTupleInspectorHist.kCompressedSize: ("colTypeCompSizeHist", "Compressed size by column type"),
    ENTupleInspectorHist.kUncompressedSize: ("colTypeUncompSizeHist",
                                             "Uncompressed size by column type"),
}  # fmt: skip


def _counted(kind: Any, held: Any) -> int:
    """One column's number for a histogram of column types, as ROOT picks it."""
    return int({
        ENTupleInspectorHist.kCount: 1,
        ENTupleInspectorHist.kNElems: held.GetNElements(),
        ENTupleInspectorHist.kCompressedSize: held.GetCompressedSize(),
        ENTupleInspectorHist.kUncompressedSize: held.GetUncompressedSize(),
    }[int(kind)])


def _factor(held: dict[str, int]) -> float:
    """A column type's bytes in memory over its bytes on disk, one for no bytes at all."""
    if not held["on_disk"]:
        return 1.0
    return held["in_memory"] / held["on_disk"]


def _histogram(name: str, title: str, *args: Any) -> Any:
    """``TH1D(name, title, nBins, low, high)`` of pages, then filled with each of them.

    The last two arguments are the bin count and the sizes; the range spans the least page
    to the greatest, widened by a bin so that the greatest falls inside it, as ROOT makes
    its ``SetBins`` range and then fills each page into the histogram.
    """
    from ..core.hists import TH1D

    bins = int(args[-1])
    sizes = [int(each) for each in args[:-1]]
    low, high = min(sizes), max(sizes)
    hist = TH1D(name, title, bins, low, high + (high - low) / bins)
    for size in sizes:
        hist.Fill(size)
    return hist


def _dot_label(field: Any) -> str:
    """The field zero's own label, which names nothing."""
    del field
    return "<b>RFieldZero</b>"


#: What HTML makes of the characters a field's name or type could carry into a graph.
_ESCAPES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '\"': "&quot;", "'": "&#39;"}


def _dot_summary(field: Any) -> str:
    """A field's label: its name, its type, the number ROOT gave it, and any notes."""
    text = (f"<b>Name: </b>{_escaped(field.GetFieldName())}<br></br>"
            f"<b>Type: </b>{_escaped(field.GetTypeName())}<br></br>"
            f"<b>ID: </b>{field.GetId()}<br></br>")  # fmt: skip
    if field.GetFieldDescription():
        text += f"<b>Description: </b>{_escaped(field.GetFieldDescription())}<br></br>"
    if field.GetFieldVersion():
        text += f"<b>Version: </b>{field.GetFieldVersion()}<br></br>"
    return text


def _escaped(text: Any) -> str:
    return "".join(_ESCAPES.get(letter, letter) for letter in str(text))


def _is_page_sink(place: Any) -> bool:
    """Whether a merger's destination is a page sink, which takes pages rather than values."""
    return callable(getattr(place, "CommitSealedPage", None))


def _sealed_page() -> Any:
    """A sealed page to read one into, as a page source fills it."""
    from .pages import RSealedPage

    return RSealedPage()


def _physical_columns(descriptor: Any) -> list[int]:
    """The columns a cluster holds a page list for: every column no alias speaks for."""
    aliased = {column for column, _field in descriptor._ntuple._store.schema.aliases}
    return [
        int(column.id)
        for column in descriptor._ntuple._store.schema.columns
        if int(column.id) not in aliased
    ]
