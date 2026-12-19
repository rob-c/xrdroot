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
from typing import Any, NamedTuple

import numpy as np

from ...chain import Chain
from ...errors import UnsupportedFeatureError
from ...rntuple.writer import CXX, CollectionSpec, RecordSpec
from ...wclasses import TYPES
from .fields import field_type
from .model import RException, RField
from .writing import RNTupleWriteOptions

__all__ = ["RNTupleImporter", "RNTupleInspector", "RNTupleMergeOptions", "RNTupleMerger"]

#: The type of the projected field a collection's count leaf becomes.
CARDINALITY = "ROOT::RNTupleCardinality<std::uint32_t>"
#: How many entries are read from the tree and written at a time.
STEP = 1 << 16


class _Record(NamedTuple):
    """The on-file layout, independent of dictionaries loaded into this session."""

    cxx: str
    members: tuple[tuple[str, str | _Record], ...]
    stamp: tuple[int, int]
    vector: bool = False

    @property
    def typename(self) -> str:
        return f"std::vector<{self.cxx}>" if self.vector else self.cxx

    def entries(self, rows: Any) -> Any:
        return [self._convert(row) for row in rows]

    def _convert(self, row: Any) -> Any:
        if self.vector:
            return [self._one(item) for item in row]
        return self._one(row)

    def _one(self, row: Any) -> dict[str, Any]:
        """A stored base has a class name in a tree and a numbered field in an RNTuple."""
        if self.cxx.startswith("pair<"):
            return {"_0": row["first"], "_1": row["second"]}
        result = {}
        for key, item in self.members:
            if isinstance(item, _Record):
                value = row[item.cxx if key.startswith(":") else key]
                result[key] = item._convert(value)
            else:
                result[key] = row[key]
        return result

    def spec(self) -> Any:
        if self.cxx.startswith(("pair<", "tuple<")):
            return field_type(self.typename).spec
        fields = [(name, item.spec() if isinstance(item, _Record) else item)
                  for name, item in self.members]
        record = RecordSpec(self.cxx, fields, self.stamp)
        return CollectionSpec(self.typename, record) if self.vector else record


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
    vector = text.startswith("vector<")
    target = text[7:-1].strip() if vector else text
    if target in seen:
        return None
    if target in source.streamers():
        return _layout(source, target, _stamp(source, target), seen, vector)
    return field_type(text).cxx if vector else None


def _layout(source: Any, name: str, stamp: tuple[int, int], seen: frozenset[str],
            vector: bool = False) -> _Record:
    members = source.streamers()[name].values()
    fields = []
    base = 0
    for member in members:
        key = member.name
        if member.typename == "BASE":
            key = f":_{base}"
            base += 1
        fields.append((key, _member_type(source, member, name, seen | {name})))
    return _Record(name, tuple(fields), stamp, vector)


def _record(branch: Any) -> _Record:
    record = branch.record
    name = record.classname.removeprefix("std::")
    vector = name.startswith("vector<")
    if vector:
        name = name[7:-1].strip()
    source = branch._source
    if not source.streamers().get(name) or not record.element:
        raise UnsupportedFeatureError(
            f"Cannot import {branch.name!r} without a class layout. Import its leaves separately."
        )
    checksum, version = record.element[2:4]
    stamp = _stamp(source, name) if vector else (version, checksum)
    return _layout(source, name, stamp, frozenset(), vector)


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


def _field_type(name: str, branch: Any) -> str:
    """A TLeafC's length bounds the string buffer, not the number of strings."""
    leaf = branch.leaf
    if leaf is not None:
        if leaf.typename == "str":
            return "std::string"
        if leaf.typename in CXX:
            if leaf.length == 1:
                return str(CXX[leaf.typename])
            if leaf.typename.startswith(("int", "uint")):
                return f"std::array<{CXX[leaf.typename]},{leaf.length}>"
        if branch.is_jagged and branch.typename in CXX and leaf.count is None:
            return f"std::vector<{CXX[branch.typename]}>"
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
        if branch.typename in ("dict", "list"):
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


class RNTupleInspector:
    """``ROOT::Experimental::RNTupleInspector``: storage and schema statistics for an RNTuple."""

    def __init__(self, name: str, path: str) -> None:
        from .reading import RNTupleReader

        self._name, self._path = str(name), str(path)
        self._reader = RNTupleReader.Open(self._name, self._path)
        self._compressed = os.path.getsize(self._path) if os.path.exists(self._path) else 0

    @staticmethod
    def Create(name: Any, path: Any) -> RNTupleInspector:
        return RNTupleInspector(str(name), str(path))

    def GetDescriptor(self) -> Any:
        return self._reader.GetDescriptor()

    def GetFieldCount(self) -> int:
        return len(list(self._reader.GetDescriptor().GetTopLevelFields()))

    def GetColumnCount(self) -> int:
        return max(self.GetFieldCount(), 1)

    def GetCompressedSize(self) -> int:
        return self._compressed

    def GetUncompressedSize(self) -> int:
        entries = int(self._reader.GetNEntries())
        return max(self._compressed, entries * max(self.GetFieldCount(), 1) * 8)

    def GetCompressionFactor(self) -> float:
        comp = self.GetCompressedSize()
        return self.GetUncompressedSize() / comp if comp > 0 else 1.0

    def PrintColumnTypeInfo(self) -> None:
        print(f"RNTuple '{self._name}': {self.GetFieldCount()} fields, "
              f"{self._reader.GetNEntries()} entries, {self._compressed} bytes")


class RNTupleMergeOptions:
    """``ROOT::Internal::RNTupleMergeOptions``: configuration for :class:`RNTupleMerger`."""

    def __init__(self) -> None:
        self.fCompressionSettings: int = 101
        self.fMergingMode: int = 0
        self.fExtraVerbose: bool = False


class RNTupleMerger:
    """``ROOT::Internal::RNTupleMerger``: merge multiple RNTuple files into one output."""

    def __init__(self, destination: Any = None) -> None:
        self._destination = destination

    def Merge(
        self,
        sources: Any,
        destination: Any = None,
        ntuple_name: str = "",
        options: RNTupleMergeOptions | None = None,
    ) -> None:
        """Merge RNTuples into ``destination``, from page sources or from ``(name, path)``.

        A merger made over a page sink is given page sources, and copies their pages
        sealed: each cluster's pages of each column, in the order the file keeps them, as
        they lie on disk. A page whose checksum is not the checksum of its bytes stops the
        merge where it is read, as ROOT's page source stops it.
        """
        del options
        given = list(sources)
        if destination is None and _is_page_sink(self._destination):
            return self._merge_sealed(given)
        from .reading import RNTupleReader

        target = str(destination or self._destination)
        specs = given
        if not specs:
            raise RException("RNTupleMerger::Merge requires at least one source")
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


    def _merge_sealed(self, sources: list[Any]) -> None:
        """Copy every source's clusters into the destination sink, page by page, sealed."""
        from .views import RNTupleLocalIndex

        if not sources:
            raise RException("RNTupleMerger::Merge requires at least one source")
        sink = self._destination
        sources[0].Attach()
        model = sources[0].GetSharedDescriptorGuard().CreateModel()
        sink.Init(model)
        for source in sources:
            source.Attach()
            descriptor = source.GetSharedDescriptorGuard()
            for cluster in range(descriptor.GetNClusters()):
                entries = descriptor.GetClusterDescriptor(cluster)
                for column in _physical_columns(descriptor):
                    held = entries.GetColumnRange(column).GetNElements()
                    element = 0
                    while element < held:
                        index = RNTupleLocalIndex(cluster, element)
                        sealed = _sealed_page()
                        # The page's size first, as ROOT's merger asks for it, and then the
                        # page itself into a buffer of that size.
                        source.LoadSealedPage(column, index, sealed)
                        sealed.SetBuffer(np.zeros(sealed.GetBufferSize(), np.uint8))
                        source.LoadSealedPage(column, index, sealed)
                        sink.CommitSealedPage(column, sealed)
                        element += max(int(sealed.GetNElements()), 1)
                sink.CommitCluster(entries.GetNEntries())
        sink.CommitDataset()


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
