"""``ROOT::Internal::TreeUtils``: what a tree or chain is made of, as distributed RDF asks it.

Distributed ``RDataFrame`` does not send a ``TChain`` to its tasks: it sends
the names of the trees and of the files they are in, and of the friends,
and each task builds its own chain of them again. These are the questions
it asks of a tree - :func:`file_names`, :func:`tree_names`,
:func:`friend_info`, :func:`indexed_friend` - and :func:`chain_of`, which
builds the chain from the answers.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from typing import Any

__all__ = [
    "Pair",
    "RFriendInfo",
    "file_names",
    "tree_names",
    "friend_info",
    "indexed_friend",
    "chain_of",
    "ColumnNames_t",
    "ColumnName2ColumnTypeName",
    "CheckTypesAndPars",
    "SelectColumns",
    "FindUnknownColumns",
    "TypeName2TypeID",
    "TypeID2TypeName",
    "GetDatasetGlobalClusterBoundaries",
    "RColumnRegister",
    "RLoopManager",
]


class Pair:
    """``std::pair``: ``first`` and ``second``."""

    __slots__ = ("first", "second")

    def __init__(self, first: Any, second: Any) -> None:
        self.first = first
        self.second = second

    def __iter__(self) -> Any:
        return iter((self.first, self.second))

    def __repr__(self) -> str:
        return f"({self.first!r}, {self.second!r})"


class RFriendInfo:
    """``ROOT::Internal::TreeUtils::RFriendInfo``: a tree's friends, by name.

    For each friend, ``fFriendNames`` has its name and the alias it is
    known by, ``fFriendFileNames`` the files it is read from and
    ``fFriendChainSubNames`` - for a chain - the tree's name in each.
    """

    def __init__(self) -> None:
        self.fFriendNames: list[Pair] = []
        self.fFriendFileNames: list[list[str]] = []
        self.fFriendChainSubNames: list[list[str]] = []

    def add(self, name: str, alias: str, files: list[str], subnames: list[str]) -> None:
        self.fFriendNames.append(Pair(name, alias))
        self.fFriendFileNames.append(files)
        self.fFriendChainSubNames.append(subnames)

    def __bool__(self) -> bool:
        return bool(self.fFriendNames)

    def __repr__(self) -> str:
        return f"<RFriendInfo of {[pair.second for pair in self.fFriendNames]}>"


def _is_chain(tree: Any) -> bool:
    return hasattr(tree, "GetListOfFiles")


def file_names(tree: Any) -> list[str]:
    """``GetFileNamesFromTree``: each file the tree or chain is read from, in order."""
    if _is_chain(tree):
        return [str(element.GetTitle()) for element in tree.GetListOfFiles()]
    source = getattr(tree._xrd, "_source", None)
    name = str(getattr(source, "name", "<memory>"))
    if name.startswith("<"):  # a tree being filled is read back from a file in memory
        raise RuntimeError(
            f"the tree {tree.GetName()!r} is in memory and in no file, and distributed "
            f"RDataFrame reads trees from files; write it to a file and read it from there"
        )
    return [name]


def tree_names(tree: Any) -> list[str]:
    """``GetTreeFullPaths``: the tree's name in each of its files."""
    if _is_chain(tree):
        return [str(element.GetName()) for element in tree.GetListOfFiles()]
    return [str(tree.GetName())]


def friend_info(tree: Any) -> RFriendInfo:
    """``GetFriendInfo``: the friends of a tree, each by name, alias, files and tree names."""
    info = RFriendInfo()
    for alias, friend in getattr(tree, "_friends", []):
        subnames = tree_names(friend) if _is_chain(friend) else []
        info.add(str(friend.GetName()), str(alias), file_names(friend), subnames)
    return info


def indexed_friend(tree: Any) -> str | None:
    """``TreeUsesIndexedFriends``: the name of a friend read through a ``TTreeIndex``."""
    for _, friend in getattr(tree, "_friends", []):
        if getattr(friend, "_index", None) is not None:
            return str(friend.GetName())
    return None


def chain_of(
    trees: Iterable[str], files: Iterable[str], friends: RFriendInfo | None, named: bool = True
) -> Any:
    """A ``TChain`` of each tree in its file, with friends of the names in ``friends``.

    ``named`` says whether the chain is called after its first tree. A dataset specification's
    is not: ``RLoopManager`` makes the ``TChain()`` of one with no name at all, its trees named
    file by file, and ROOT's ``Describe`` says so.
    """
    from ..trees import TChain

    trees, files = list(trees), list(files)
    made = TChain(trees[0] if trees and named else "")
    for tree, file in zip(trees, files, strict=True):
        made.Add(f"{file}?#{tree}")
    for (name, alias), paths, names in zip(
        friends.fFriendNames if friends else [],
        friends.fFriendFileNames if friends else [],
        friends.fFriendChainSubNames if friends else [],
        strict=True,
    ):
        made.AddFriend(chain_of(names or [name] * len(paths), paths, None, named), alias)
    return made


# -- ROOT::Internal::RDF utilities -----------------------------------------------------------

def _vec_str(items: Iterable[str]) -> Any:
    """Wrap ``items`` in a ``std::vector<std::string>``."""
    from ..stl import std

    return std.vector["string"]([str(x) for x in items])


class ColumnNames_t(list[str]):
    """``ROOT::Internal::RDF::ColumnNames_t``: string vector accepting variadic or list init."""

    def __init__(self, *items: Any) -> None:
        if len(items) == 1 and not isinstance(items[0], str):
            super().__init__(str(x) for x in items[0])
        else:
            super().__init__(str(x) for x in items)

    def size(self) -> int:
        return len(self)

    def push_back(self, name: Any) -> None:
        self.append(str(name))


def _find_leaf(tree: Any, col_name: str) -> Any:
    """Locate the ``TLeaf`` (or layout leaf info) corresponding to ``col_name`` in ``tree``."""
    bname, dot, lname = col_name.partition(".")
    if dot:
        return _leaf_in_branch(tree.GetBranch(bname), lname)
    leaf = tree.GetLeaf(col_name)
    if leaf is not None:
        return leaf
    branch = tree.GetBranch(col_name)
    leaves = list(branch.GetListOfLeaves() or ()) if branch is not None else []
    return leaves[0] if leaves else None


def _leaf_in_branch(branch: Any, lname: str) -> Any:
    """Find leaf ``lname`` inside ``branch`` (matching bare name, title stem, or sole leaf)."""
    if branch is None:
        return None
    direct = branch.GetLeaf(lname)
    if direct is not None:
        return direct
    leaves = list(branch.GetListOfLeaves() or ())
    for candidate in leaves:
        cname = str(candidate.GetName()).split("[", 1)[0]
        ctitle = str(candidate.GetTitle()).split("[", 1)[0].split("/", 1)[0]
        if lname in (cname, ctitle):
            return candidate
    return leaves[0] if len(leaves) == 1 else None


def _is_array_leaf(leaf: Any) -> bool:
    """Whether ``leaf`` represents a fixed-size or variable-length C array."""
    if getattr(leaf, "GetLeafCount", lambda: None)() is not None:
        return True
    if int(getattr(leaf, "GetLenStatic", lambda: 1)()) > 1:
        return True
    title = str(getattr(leaf, "GetTitle", lambda: "")())
    return "[" in title and "]" in title


def ColumnName2ColumnTypeName(
    col_name: Any,
    tree: Any = None,
    ds: Any = None,
    define: Any = None,
    vector2rvec: bool = True,
) -> Any:
    """``ROOT::Internal::RDF::ColumnName2ColumnTypeName``: deduce C++ type string for column."""
    from ...cppstd.containers import string as StdString

    del define
    name = str(col_name)
    if tree is not None:
        leaf = _find_leaf(tree, name)
        if leaf is not None:
            tname = str(leaf.GetTypeName())
            if _is_array_leaf(leaf):
                tname = f"ROOT::VecOps::RVec<{tname}>" if vector2rvec else f"{tname}*"
            return StdString(tname)
    if ds is not None and hasattr(ds, "GetTypeName"):
        return StdString(str(ds.GetTypeName(name)))
    raise RuntimeError(f"Column {name!r} could not be found in tree or data source")


def CheckTypesAndPars(n_template_types: int, n_column_names: int) -> None:
    """``CheckTypesAndPars``: verify template type count matches column name count."""
    if int(n_template_types) != int(n_column_names):
        raise RuntimeError(
            f"Template type count ({n_template_types}) differs from column count ({n_column_names})"
        )


def SelectColumns(n_required: int, given: Any, defaults: Any) -> Any:
    """``SelectColumns``: validate explicit column list or take first ``n_required`` defaults."""
    req = int(n_required)
    explicit = [str(c) for c in given]
    if explicit:
        if len(explicit) != req:
            raise RuntimeError(f"Expected {req} column names, got {len(explicit)}")
        return _vec_str(explicit)
    fallback = [str(c) for c in defaults]
    if len(fallback) < req:
        raise RuntimeError(f"Default column list has {len(fallback)} entries; need {req}")
    return _vec_str(fallback[:req])


class _TreeDataSource:
    """Minimal data-source facade exposing ``GetColumnNames()`` for :class:`RLoopManager`."""

    def __init__(self, tree: Any) -> None:
        self._tree = tree

    def GetColumnNames(self) -> Any:
        names: list[str] = []
        visited: set[int] = set()
        _collect_tree_columns(self._tree, names, visited)
        return _vec_str(names)


def _collect_tree_columns(tree: Any, out: list[str], visited: set[int]) -> None:
    """Walk ``tree`` and its friend graph (cycle-safe) collecting branch and ``b.leaf`` names."""
    if tree is None or id(tree) in visited:
        return
    visited.add(id(tree))
    for branch in tree.GetListOfBranches() or ():
        bname = str(branch.GetName())
        leaves = list(branch.GetListOfLeaves() or ())
        if len(leaves) > 1:
            out.extend(f"{bname}.{leaf.GetName()}" for leaf in leaves)
        else:
            out.append(bname)
    for _, friend in getattr(tree, "_friends", ()):
        _collect_tree_columns(friend, out, visited)


class RSlotStack:
    """``ROOT::Internal::RSlotStack``: thread-safe pool of unique worker slot indices."""

    def __init__(self, nslots: Any) -> None:
        self._size = int(nslots)
        self._free = list(reversed(range(self._size)))
        self._cond = threading.Condition()

    def GetSlot(self) -> int:
        with self._cond:
            while not self._free:
                self._cond.wait()
            return self._free.pop()

    def ReturnSlot(self, slot: Any) -> None:
        with self._cond:
            if len(self._free) >= self._size:
                raise RuntimeError("Trying to return a slot to a full RSlotStack.")
            self._free.append(int(slot))
            self._cond.notify()


class RSlotStackRAII:
    """``ROOT::Internal::RSlotStackRAII``: RAII guard acquiring and releasing a slot."""

    def __init__(self, stack: RSlotStack) -> None:
        self._stack = stack
        self.fSlot = stack.GetSlot()
        self._released = False

    def _destruct(self) -> None:
        if not self._released:
            self._released = True
            self._stack.ReturnSlot(self.fSlot)

    __del__ = _destruct


class RLoopManager:
    """``ROOT::Detail::RDF::RLoopManager``: loop-manager handle for RDF internal utilities."""

    def __init__(self, tree: Any = None, default_branches: Any = ()) -> None:
        self._tree = tree
        self._default_branches = list(default_branches)
        self._ds = _TreeDataSource(tree)
        self._to_jit: list[str] = []

    def GetDataSource(self) -> _TreeDataSource:
        return self._ds

    def GetLoopManagerUnchecked(self) -> RLoopManager:
        return self

    def ToJitExec(self, code: Any) -> None:
        self._to_jit.append(str(code))

    def Run(self) -> None:
        if self._to_jit:
            from ..core.troot import _translator

            run_source = _translator("run_source")
            code = "\n".join(self._to_jit)
            self._to_jit.clear()
            if run_source is not None:
                try:
                    run_source(code, "<rdf_jit>", call=False)
                except Exception as exc:
                    raise RuntimeError(f"Failed to JIT code: {exc}") from exc
        if self._tree is None:
            raise RuntimeError("An invalid event loop was run!")


class RColumnRegister:
    """``ROOT::Internal::RDF::RColumnRegister``: tracks defined columns and aliases."""

    def __init__(self, loop_manager: Any = None) -> None:
        self._lm = loop_manager
        self._aliases: dict[str, str] = {}
        self._defines: set[str] = set()

    def AddAlias(self, alias: Any, column: Any) -> None:
        self._aliases[str(alias)] = str(column)

    def IsDefineOrAlias(self, name: str) -> bool:
        return name in self._aliases or name in self._defines


def FindUnknownColumns(required: Any, col_register: Any, ds_columns: Any) -> Any:
    """``FindUnknownColumns``: return required columns absent from register and data source."""
    known = {str(c) for c in ds_columns}
    unknown: list[str] = []
    for col in required:
        name = str(col)
        if name not in known and not col_register.IsDefineOrAlias(name):
            unknown.append(name)
    return _vec_str(unknown)


def TypeID2TypeName(info: Any) -> str:
    """Report the C++ spelling of a callback argument using RDF's scalar aliases."""
    from .handles import _spelt

    name = str(info._spelled).replace("ROOT::RVec<", "ROOT::VecOps::RVec<")
    return _spelt(name)


def TypeName2TypeID(name: Any) -> Any:
    """``TypeName2TypeID``: return the C++ ``std::type_info`` object for type spelling ``name``."""
    from pycxx.runtime.typeinfo import typeid_of

    return typeid_of(str(name))


def TypeID2TypeName(kind: Any) -> Any:
    """``TypeID2TypeName``: the name C++ spells a ``std::type_info`` with.

    A jitted ``Define`` of ``typeid(jets)`` asks this of a column's type, and the answer is
    the spelling its dictionary knows it by - ``ROOT::VecOps::RVec<float>`` - which is what
    a ``Take<std::string>`` of the new column reads back.
    """
    return str(kind)


def _tree_cluster_ranges(source: Any) -> list[tuple[int, int]]:
    """Extract ``(start, end)`` global cluster ranges from an ``xrdroot`` tree or chain."""
    if hasattr(source, "spans"):
        ranges: list[tuple[int, int]] = []
        offset = 0
        for idx in range(len(source.files)):
            sub = source.tree(idx)
            for lo, hi in _tree_cluster_ranges(sub):
                ranges.append((offset + lo, offset + hi))
            offset += len(sub)
        return ranges
    total = len(source)
    if total <= 0:
        return []
    starts = _source_basket_starts(source)
    if not starts:
        return [(0, total)]
    ends = [*starts[1:], total]
    return list(zip(starts, ends, strict=True))


def _source_basket_starts(source: Any) -> list[int]:
    """Read cluster start entries from a tree's ``clustering`` or RNTuple's ``clusters``."""
    clustering = getattr(source, "clustering", None)
    range_ends = getattr(clustering, "range_ends", None) if clustering is not None else None
    if range_ends:
        ends = [int(e) for e in range_ends]
        return [0, *(e + 1 for e in ends[:-1])]
    if hasattr(source, "clusters"):
        clusters = list(source.clusters)
        return [int(c.first_entry) for c in clusters] if clusters else []
    return []


class _ClusterRanges(list[Pair]):
    """``std::vector<std::pair<ULong64_t, ULong64_t>>`` returned for cluster boundaries."""

    def size(self) -> int:
        return len(self)

    def empty(self) -> bool:
        return len(self) == 0

    def front(self) -> Pair:
        return self[0]

    def back(self) -> Pair:
        return self[-1]


def GetDatasetGlobalClusterBoundaries(df: Any) -> _ClusterRanges:
    """``GetDatasetGlobalClusterBoundaries(df)``: global ``(start, end)`` cluster boundaries."""
    from ...rdf.distributed import source_of

    inner = getattr(df, "_inner", df)
    src = source_of(inner)
    raw = _source_cluster_ranges(src)
    return _ClusterRanges(Pair(lo, hi) for lo, hi in raw)


def _source_cluster_ranges(src: Any) -> list[tuple[int, int]]:
    """Compute ``(start, end)`` cluster boundaries across tree, chain or RNTuple sources."""
    table = getattr(src, "table", None)
    if table is not None:
        return _tree_cluster_ranges(table)
    if hasattr(src, "_ntuple"):
        return _tree_cluster_ranges(src._ntuple)
    if hasattr(src, "_sources"):
        return _chain_like_ranges(src._sources)
    total = len(src) if hasattr(src, "__len__") else 0
    return [(0, total)] if total > 0 else []


def _chain_like_ranges(items: Any) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    offset = 0
    for item in items:
        sub = _source_cluster_ranges(item)
        ranges.extend((offset + lo, offset + hi) for lo, hi in sub)
        offset += sub[-1][1] if sub else 0
    return ranges
