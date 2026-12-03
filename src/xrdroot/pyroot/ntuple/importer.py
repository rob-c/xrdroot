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
from typing import Any

from ...errors import UnsupportedFeatureError
from ...rntuple.writer import CXX, CollectionSpec, RecordSpec
from .writing import RNTupleWriteOptions

__all__ = ["RNTupleImporter"]

#: The type of the projected field a collection's count leaf becomes.
CARDINALITY = "ROOT::RNTupleCardinality<std::uint32_t>"
#: How many entries are read from the tree and written at a time.
STEP = 1 << 16


class _Plan:
    """What a tree becomes: its plain fields, and its collections by count leaf."""

    def __init__(self, tree: Any, convert_dots: bool) -> None:
        self.plain: dict[str, tuple[str, str]] = {}
        self.collections: dict[str, dict[str, tuple[str, str]]] = {}
        counters = {leaf.count.name for leaf in _leaves(tree) if leaf.count is not None}
        for branch, leaf in _named_leaves(tree):
            field = branch.replace(".", "_") if convert_dots else branch
            if leaf.count is not None:
                self.collections.setdefault(leaf.count.name, {})[field] = (branch, _cxx(leaf))
            elif branch not in counters:
                self.plain[field] = (branch, _cxx(leaf))
        self.collections = dict(sorted(self.collections.items()))

    def fields(self) -> dict[str, Any]:
        """Every field the RNTuple is declared with, projections apart."""
        declared: dict[str, Any] = {name: cxx for name, (_branch, cxx) in self.plain.items()}
        for at, members in enumerate(self.collections.values()):
            record = RecordSpec("", [(name, cxx) for name, (_branch, cxx) in members.items()])
            declared[f"_collection{at}"] = CollectionSpec("", record)
        return declared

    def batch(self, arrays: dict[str, Any]) -> dict[str, Any]:
        """One batch of the tree's branches as the fields' values."""
        values = {name: arrays[branch] for name, (branch, _cxx) in self.plain.items()}
        for at, members in enumerate(self.collections.values()):
            values[f"_collection{at}"] = {name: arrays[branch]
                                         for name, (branch, _cxx) in members.items()}  # fmt: skip
        return values

    def branches(self) -> list[str]:
        named = [branch for branch, _cxx in self.plain.values()]
        for members in self.collections.values():
            named += [branch for branch, _cxx in members.values()]
        return named


def _leaves(tree: Any) -> list[Any]:
    return [branch.leaf for branch in tree.branches.values()]


def _named_leaves(tree: Any) -> list[tuple[str, Any]]:
    """Each branch and its one leaf, refusing what the importer here does not lay out."""
    found = []
    for name, branch in tree.branches.items():
        leaf = branch.leaf
        if leaf is None or leaf.length != 1 or leaf.typename not in CXX:
            raise UnsupportedFeatureError(
                f"the branch {name!r} is not imported into an RNTuple: xrdroot's importer "
                f"takes branches of one number and the arrays a leaf counts; a fixed-size "
                f"array, a string or an object would need fields this importer does not make."
            )
        found.append((name, leaf))
    return found


def _destination(path: str, options: RNTupleWriteOptions) -> Any:
    """The file the RNTuple is appended to - added to if it is there, made if it is not."""
    from ...writer import create
    from ...wupdate import update

    return update(path) if os.path.exists(path) else create(path, **options.file_options())


def _cxx(leaf: Any) -> str:
    return str(CXX[leaf.typename])


class RNTupleImporter:
    """``ROOT::Experimental::RNTupleImporter``: a tree's entries written as an RNTuple."""

    def __init__(self, source: str, tree: str, destination: str) -> None:
        self._source, self._tree, self._destination = source, tree, destination
        self._ntuple_name = tree
        self._options = RNTupleWriteOptions()
        self._quiet = False
        self._convert_dots = False
        self._max_entries: int | None = None

    @staticmethod
    def Create(*args: Any) -> RNTupleImporter:
        """``Create(sourceFile, treeName, destFile)``: an importer of the tree in a file - a
        path or a URL - into an RNTuple of the same name appended to ``destFile``."""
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

    def SetIsQuiet(self, quiet: Any) -> None:
        self._quiet = bool(quiet)

    def SetConvertDotsInBranchNames(self, convert: Any) -> None:
        self._convert_dots = bool(convert)

    def SetMaxEntries(self, entries: Any) -> None:
        self._max_entries = int(entries)

    def _say(self, text: str) -> None:
        if not self._quiet:
            print(text)

    def Import(self) -> None:
        """``Import()``: the tree's entries written as the RNTuple, announced as ROOT does."""
        from ...file import open_root
        from ..core.files import _fetched

        with open_root(_fetched(self._source)) as opened:
            tree = opened[self._tree]
            plan = _Plan(tree, self._convert_dots)
            total = tree.num_entries if self._max_entries is None else min(
                tree.num_entries, self._max_entries)  # fmt: skip
            self._write(tree, plan, total)
        self._say(f"Done, wrote {total // 1000 // 1000}MB, {total} entries")

    def _write(self, tree: Any, plan: _Plan, total: int) -> None:
        """The RNTuple declared, announced, filled a batch at a time, and its file closed."""
        with _destination(self._destination, self._options) as out:
            ntuple = out.rntuple(self._ntuple_name, plan.fields(), **self._sizes())
            for name, (_branch, cxx) in plan.plain.items():
                self._say(f"Importing '{name}' [{cxx}]")
            for at, (counter, members) in enumerate(plan.collections.items()):
                for name, (_branch, cxx) in members.items():
                    rvec = f"ROOT::VecOps::RVec<{cxx}>"
                    ntuple.project(name, rvec, f"_collection{at}._0.{name}")
                    self._say(f"Importing (projected) '{name}' [{rvec}]")
                ntuple.project(counter, CARDINALITY, f"_collection{at}")
                self._say(f"Importing (projected) '{counter}' [{CARDINALITY}]")
            for start in range(0, total, STEP):
                stop = min(start + STEP, total)
                arrays = tree.arrays(plan.branches(), entry_start=start, entry_stop=stop)
                ntuple.extend(plan.batch(arrays))

    def _sizes(self) -> dict[str, int]:
        return {"cluster_size": max(self._options.GetApproxZippedClusterSize(), 1),
                "page_size": max(self._options.GetMaxUnzippedPageSize(), 1)}  # fmt: skip
