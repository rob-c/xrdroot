"""``SetBranchAddress`` and ``GetEntry``: a tree read an entry at a time, into addresses.

The loop every ROOT tutorial writes - bind an address to each branch, then
``GetEntry(i)`` for each entry and look in the addresses - is served from
blocks of entries read a branch at a time (:mod:`.batch`), each value put
into the address it was bound to (:mod:`.addresses`). A PyROOT script may
instead read ``tree.px`` after ``GetEntry``, or walk ``for event in tree``,
and gets the same values.
"""

from __future__ import annotations

import array
import fnmatch
import sys
from collections.abc import Iterator
from typing import Any

import numpy as np

from ...buffer import Listed, Written
from ...errors import FormatError
from ...file import RECORD_FRONT, _check_block_header
from ..core.references import read_from
from ._base import ListOf
from .addresses import address_of, members_of
from .bind import bind_object, is_object
from .branches import TBranch, TLeaf
from .core import _cluster_boundaries, _TreeCore, python_value
from .objects import row_object

__all__ = ["_Reading"]

#: What ``SetBranchAddress`` gives back: ``kMatch``, ``kMissingBranch`` and ``kMismatch``.
MATCH, MISMATCH, MISSING_BRANCH = 0, -2, -5

#: ROOT's ``EDataType`` number for each name ``TLeaf::GetTypeName`` gives, which
#: its type-mismatch message carries beside the name.
DATA_TYPES = {"Char_t": 1, "UChar_t": 11, "Short_t": 2, "UShort_t": 12, "Int_t": 3,
              "UInt_t": 13, "Float_t": 5, "Double_t": 8, "Long64_t": 16, "ULong64_t": 17,
              "Bool_t": 18}  # fmt: skip

#: What a NumPy array or an ``array.array`` says it holds, as ROOT names and numbers it.
GIVEN_TYPES = {"int8": (1, "Char_t"), "uint8": (11, "UChar_t"),
               "int16": (2, "Short_t"), "uint16": (12, "UShort_t"),
               "int32": (3, "Int_t"), "uint32": (13, "UInt_t"),
               "int64": (16, "Long64_t"), "uint64": (17, "ULong64_t"),
               "float32": (5, "Float_t"), "float64": (8, "Double_t"),
               "bool": (18, "Bool_t")}  # fmt: skip


def _given_type(address: Any) -> tuple[int, str] | None:
    """The ROOT type a buffer of numbers says it holds, or ``None`` for anything else."""
    if isinstance(address, array.array):
        return GIVEN_TYPES.get(np.dtype(address.typecode).name)
    if isinstance(address, np.ndarray):
        return GIVEN_TYPES.get(address.dtype.name)
    return None


def _mismatch(leaves: list[Any], address: Any, name: str) -> str | None:
    """ROOT's error when the address is a buffer of another type than the leaf's, or ``None``.

    Only a buffer that names its type - a NumPy array or an ``array.array`` - is
    checked, as PyROOT's pythonization of ``SetBranchAddress`` checks it by
    asking the C++ template for that type: a ``char*`` is taken as a cast, which
    is what ROOT's own check allows.
    """
    given = _given_type(address)
    if given is None or len(leaves) != 1:
        return None
    expected = DATA_TYPES.get(leaves[0].typename)
    number, given_name = given
    if expected is None or number == expected or number == 1:
        return None
    return (f'Error in <TTree::SetBranchAddress>: The pointer type given "{given_name}" '
            f'({number}) does not correspond to the type needed "{leaves[0].typename}" '
            f"({expected}) by the branch: {name}")


def _bound(address: Any, leaves: list[Any], what: str) -> list[Any]:
    """The address each leaf reads into: the one given, or each member of it, in order."""
    if len(leaves) == 1 and not (
        hasattr(type(address), "_cxx_layout_") and hasattr(address, leaves[0].name)
    ):
        return [address_of(address, what, leaves[0].classname == "TLeafC")]
    sizes = [each.size for each in leaves]
    return members_of(address, [each.name for each in leaves], sizes, what)


def _vector_for(address: Any, leaves: list[Any]) -> Any:
    """A container pointer bound null to a container's branch: the container, made for it.

    ROOT makes the container a null pointer is pointed at, and reads each entry into the
    one the pointer was *declared* as: a ``vector<Values>`` branch read into a
    ``vector<Track> *`` gives a vector of ``Track``s. Here it is made - the container the
    declared type names, where it names one this kit makes, and the one the leaf names
    otherwise, a list for a ``list<double>`` branch - put in the pointer's cell, and that
    container is what each entry is read into.
    """
    held = getattr(address, "value", address)
    empty = held is None or (isinstance(held, int) and not isinstance(held, bool) and held == 0)
    if len(leaves) != 1 or not leaves[0].vector or not empty or held is address:
        return address
    made = _made_container(address, leaves[0])
    assert made is not None  # the leaf's own flag said a single-kind container names it
    address.value = made()
    return address.value


def _made_container(address: Any, leaf: Any) -> Any:
    """The class of the container a null pointer is made for its branch: the one the
    pointer's declared type names, where it names a container this kit makes, and the one
    the leaf names otherwise."""
    from ...cppstd.containers import class_for, is_container_class

    spelled = str(getattr(address, "ctype", "") or "").replace("*", "").strip()
    named = class_for(spelled) if is_container_class(spelled) else None
    return named or class_for(leaf.typename)


def _record_split_field(
    rows: dict[int, tuple[Any, dict[str, Any]]] | None, address: Any, value: Any
) -> None:
    """Record a raw on-file split-branch field when its target class has schema rules."""
    if rows is None:
        return
    from ..core.schemarules import RULES

    obj = getattr(address, "obj", None)
    field = getattr(address, "name", "")
    if obj is not None and field and type(obj).__name__ in RULES:
        _, row = rows.setdefault(id(obj), (obj, {}))
        row[field] = value


def _apply_split_rules(rows: dict[int, tuple[Any, dict[str, Any]]]) -> None:
    """Apply registered schema-evolution code rules to split objects read in one entry."""
    if not rows:
        return
    from ..core.schemarules import apply_code_rules

    for obj, row in rows.values():
        apply_code_rules(type(obj).__name__, row, obj)


def _being_read(tree: Any) -> None:
    """``tree`` is reading an entry now: a reference that finds no object asks it for one."""
    from .branches import TRefTable

    TRefTable._tree = tree


def _cluster_at(clusters: list[int], entry: int) -> int:
    """Which of a tree's clusters ``entry`` is in, as ``TTree::TClusterIterator`` numbers them."""
    return int(np.searchsorted(np.asarray(clusters, dtype=np.int64), entry, side="right")) - 1


def _basket_at(record: Any, entry: int) -> int | None:
    """Which of a branch's baskets holds ``entry``, or ``None`` for one it does not hold."""
    starts = record.basket_entry
    if len(starts) < 2 or not starts[0] <= entry < starts[-1]:
        return None
    return int(np.searchsorted(np.asarray(starts, dtype=np.int64), entry, side="right")) - 1


def _in_cluster(record: Any, clusters: list[int], which: int, total: int) -> list[int]:
    """Every basket of a branch that holds an entry of cluster ``which``."""
    if not 0 <= which < len(clusters):
        return []
    stop = clusters[which + 1] if which + 1 < len(clusters) else total
    starts = record.basket_entry[:-1]
    return [index for index, start in enumerate(starts) if clusters[which] <= start < stop]


def _evict_baskets(
    held: dict[int, Any],
    record: Any,
    clusters: list[int],
    keep: int | None,
    low: int,
    high: int,
) -> None:
    """Drop in-memory baskets outside clusters ``[low, high]``, keeping ``keep``."""
    for index in [number for number in held if number != keep]:
        there = _cluster_at(clusters, record.basket_entry[index])
        if not low <= there <= high:
            del held[index]


def _columns_bound(name: str, branch: Any, leaf: Any, address: Any) -> dict[str, Any]:
    """What each column of a branch - or the one leaf asked for - is read into."""
    if branch is not None and is_object(branch):
        return bind_object(branch, address)
    leaves: list[Any] = branch.leaves if branch is not None else [leaf]
    address = _vector_for(address, leaves)
    found = _bound(address, leaves, f"the branch {name!r}")
    return {each.column: one for each, one in zip(leaves, found, strict=False)}


def _bytes_of(value: Any) -> int:
    """How many bytes of an entry a value is: what ``GetEntry`` counts for its branch."""
    if isinstance(value, np.generic):
        return int(value.dtype.itemsize)  # one number: the bytes of its own width
    if isinstance(value, str):
        return len(value)
    if isinstance(value, list):  # an array of its own length for every object of a collection
        return sum(int(np.asarray(one).nbytes) for one in value)
    return int(np.asarray(value).nbytes)


def _value_nbytes(value: Any) -> int:
    """Byte size reported by ``TTree::GetEntry`` for one read column value."""
    return max(_bytes_of(value), 1)


class _Reading(_TreeCore):
    """Addresses bound to branches, and entries read into them."""

    #: Status codes returned by ROOT's SetBranchAddress overloads.
    kMissingBranch, kInternalError, kMissingCompiledCollectionProxy = MISSING_BRANCH, -4, -3
    kMismatch, kClassMismatch, kMatch = MISMATCH, -1, MATCH
    kMatchConversion, kMatchConversionCollection, kMakeClass, kVoidPtr, kNoCheck = range(1, 6)

    def _branch_info(self, name: str) -> Any:
        """``TTree::GetBranch``: the branch *named* ``name``, one at the top of the tree first and
        then a member by the short name it shares with the branch the class holds. A member's
        whole path (``i.x``) is not its name, and answers nothing here - ROOT's own
        ``GetBranch`` finds no ``TestPair.first`` either; the path is what :meth:`_branch_at`
        reads, as ``SearchBranchWithCompositeName`` does."""
        found = next((branch for branch in self._layout() if branch.name == name), None)
        if found is not None:
            return found
        return next((branch for branch in self._every_branch() if branch.name == name), None)

    def _branch_at(self, path: str) -> Any:
        """The branch reached by ``path``: a top branch by its short name, else any branch by the
        whole path it is reached by (``i.x``), else a member by the short name alone - which a
        member shares with the branch the class holds."""
        found = self._branch_info(path)
        if found is not None:
            return found
        every = self._every_branch()
        return next((branch for branch in every if branch.full_name == path), None)

    def _branch_of_leaf(self, leaf: Any) -> Any:
        """The branch a leaf belongs to, for one listed by the tree rather than by its branch:
        a member's leaf belongs to the member, not to the top-level branch of that name."""
        found = next(
            (
                branch
                for branch in self._every_branch()
                if any(one is leaf or one.column == leaf.column for one in branch.leaves)
            ),
            None,
        )
        return None if found is None else TBranch(self, found)

    def _leaf_info(self, name: str) -> Any:
        leaves = self._leaves()
        found = next((leaf for leaf in leaves if leaf.column == name), None)
        return found or next((leaf for leaf in leaves if leaf.name == name), None)

    def _friend_has_branch(self, name: str) -> Any:
        """Return the first friend tree owning branch or leaf ``name``, else ``None``."""
        all_friends = getattr(self, "_all_friends", lambda: list(getattr(self, "_friends", ())))
        for _, friend in all_friends():
            if hasattr(friend, "_files") and not friend._files:
                continue
            if friend._branch_info(name) is not None or friend._leaf_info(name) is not None:
                return friend
        return None

    def SetBranchAddress(self, name: str, address: Any, ptr: Any = None) -> int:
        """Read branch ``name`` into ``address`` from now on; ``-5`` if there is no such
        branch, ``-2`` if the address is a buffer of another type than the branch's."""
        branch = self._branch_info(name)
        leaf = self._leaf_info(name) if branch is None else None
        if branch is None and leaf is None:
            return self._missing_branch_address(name, address, ptr)
        wrong = _mismatch(branch.leaves if branch is not None else [leaf], address, name)
        if wrong is not None:
            print(wrong, file=sys.stderr)  # the address bound before stays bound, as ROOT's does
            return MISMATCH
        for column, one in _columns_bound(name, branch, leaf, address).items():
            self._addresses[column] = one
            self._rebind(column, one)
        if hasattr(ptr, "value"):  # SetBranchAddress(name, &x, &branch): the branch handed back
            ptr.value = self.GetBranch(name)
        return MATCH

    def _missing_branch_address(self, name: str, address: Any, ptr: Any) -> int:
        """Delegate ``SetBranchAddress`` to a friend owning ``name``, else report missing."""
        owner = self._friend_has_branch(name)
        if owner is not None:
            return int(owner.SetBranchAddress(name, address, ptr))
        if self._defer_to_empty_friends(name, address, ptr):
            return 5  # TTree::kNoCheck: friend chain has no files yet
        cls = getattr(self, "_classname", "TTree")
        print(f"Error in <{cls}::SetBranchAddress>: unknown branch -> {name}", file=sys.stderr)
        return MISSING_BRANCH

    def _defer_to_empty_friends(self, name: str, address: Any, ptr: Any) -> bool:
        """Queue ``(name, address, ptr)`` on any friend ``TChain`` with no files yet."""
        all_friends = getattr(self, "_all_friends", lambda: list(getattr(self, "_friends", ())))
        empty = [f for _, f in all_friends() if hasattr(f, "_files") and not f._files]
        if not empty:
            return False
        from ..core.messages import message

        for friend in empty:
            message(
                "Warning",
                "TChain::SetBranchAddress",
                'Could not load the first tree in chain "%s", no dataset schema available. '
                'Thus, it is not possible to know whether the branch name "%s" corresponds '
                "to an available branch or not. This could happen if the chain has no files "
                "connected yet, make sure to add files to the chain before calling "
                "'TChain::SetBranchAddress'.",
                friend.GetName(),
                name,
            )
            friend._pending_addresses.append((name, address, ptr))
        return True

    def _own(self, column: str, address: Any) -> None:
        """Keep ``address`` for this tree's own reads: the object a branch was declared with.

        A tree filled in memory is read back into the same address it was filled from, as ROOT's
        is. It is kept apart from :attr:`_addresses`, which is what ``SetBranchAddress`` binds and
        what a clone reads through - a clone must not see its source's fill buffer, or the entry
        it has not read yet would look like one.
        """
        self._own_addresses[column] = address

    def _rebind(self, column: str, address: Any) -> None:
        """A tree being filled reads the same address it is read into, as ROOT's does.

        The fill's fast path keeps each slot's address bound once, so a new binding
        rearms it: without that, a branch made a second time with a new address would
        go on filling from the first one's, dead at its macro's scope end.
        """
        if self._store is not None and column in self._store.slots:
            self._store.slots[column].address = address
            self._store._plain = None
            self._store._rearm()

    def ResetBranchAddresses(self) -> None:
        self._addresses.clear()

    def ResetBranchAddress(self, branch: Any) -> None:
        name = branch.GetName() if hasattr(branch, "GetName") else str(branch)
        for leaf in self._leaves():
            if name in (leaf.branch, leaf.column):
                self._addresses.pop(leaf.column, None)

    def SetBranchStatus(self, pattern: str, status: Any = 1, found: Any = None) -> None:
        """Turn the branches ``pattern`` matches - a name, or a wildcard - on or off."""
        self._apply_status(self._leaves(), pattern, status)
        self._propagate_branch_status(pattern, status)

    def _apply_status(self, leaves: list[Any], pattern: str, status: Any) -> None:
        for leaf in leaves:
            names = (leaf.branch, leaf.column, leaf.name)
            if any(fnmatch.fnmatchcase(each, pattern) for each in names):
                (self._disabled.discard if status else self._disabled.add)(leaf.column)

    def _propagate_branch_status(self, pattern: str, status: Any) -> None:
        """Forward ``SetBranchStatus`` to attached friends (handling ``alias.branch``)."""
        if getattr(self, "_setting_status", False):
            return
        self._setting_status = True
        try:
            prefix, dot, rest = pattern.partition(".")
            for alias, friend in self._friends:
                target = rest if dot and alias == prefix else pattern
                friend.SetBranchStatus(target, status)
        finally:
            self._setting_status = False

    def GetBranchStatus(self, name: str) -> bool:
        leaves = self._leaves()
        if any(name in (leaf.branch, leaf.column) for leaf in leaves):
            return any(
                name in (leaf.branch, leaf.column) and leaf.column not in self._disabled
                for leaf in leaves
            )
        return any(friend.GetBranchStatus(name) for _, friend in self._friends)

    def _active(self, column: str) -> bool:
        return column not in self._disabled

    def GetEntry(self, entry: int = 0, getall: int = 0) -> int:
        """Read entry ``entry`` into every bound address; the bytes it took, or 0 if none."""
        return self._load(int(entry), None)

    def GetEvent(self, entry: int = 0, getall: int = 0) -> int:
        """ROOT's ``TTree::GetEvent``, which ``TTree.h`` defines as ``GetEntry`` itself."""
        return self.GetEntry(entry, getall)

    def _load(self, entry: int, columns: list[str] | None) -> int:
        if not 0 <= entry < self.GetEntries():
            return 0
        self._read_entry = entry
        cache = getattr(self, "_cache", None)
        if cache is not None:
            cache._entry_read(entry)
        _being_read(self)
        wanted = self._columns() if columns is None else columns
        active = [column for column in wanted if self._active(column)]
        nbytes = self._read_active_columns(active, entry)
        self._settle_baskets(active, entry)
        if columns is None:
            self._load_friends(entry)
        return nbytes

    def _read_active_columns(self, active: list[str], entry: int) -> int:
        """Read ``active`` columns for ``entry`` in the current file context and apply rules."""
        directory = self.GetCurrentFile()
        split_rows: dict[int, tuple[Any, dict[str, Any]]] = {}
        with read_from(None if directory is None else directory.GetFile()):
            nbytes = 0
            for column in active:
                try:
                    read = self._put(column, entry, split_rows)
                except FormatError:
                    self._basket_broken(column, entry)
                    return -1
                nbytes += read
        _apply_split_rules(split_rows)
        return nbytes

    def _settle_baskets(self, columns: list[str], entry: int) -> None:
        """Keep the baskets the read of ``entry`` brought in, and let go of the rest.

        ROOT reads a basket into the branch's ``fBaskets`` and drops it again as the tree's
        ``SetMaxVirtualSize`` says: nothing but what the read needs at 0 or more - every
        basket of the entry's cluster when ``SetClusterPrefetch`` is on, and the one holding
        the entry when it is off - and a negative size keeps that many clusters before the
        one being read as well. ``TBranch::GetListOfBaskets`` is what says which are held.
        """
        if self._store is not None or not columns:
            return
        clusters = _cluster_boundaries(self, self.GetEntries())
        now = _cluster_at(clusters, int(entry))
        before = max(0, -int(self._max_virtual_size))
        for column in columns:
            branch = self._reader_branch(column)
            if branch is None:
                continue
            self._settle_branch_baskets(branch.record, int(entry), clusters, now, before)

    def _settle_branch_baskets(
        self, record: Any, entry: int, clusters: list[int], now: int, before: int
    ) -> None:
        """Update the in-memory basket set for one branch after reading ``entry``."""
        held = self._baskets_in_memory.setdefault(record.name, {})
        here = _basket_at(record, entry)
        if here is not None:
            held.setdefault(here, None)
        if self._cluster_prefetch:
            for index in _in_cluster(record, clusters, now, self.GetEntries()):
                held.setdefault(index, None)
        _evict_baskets(held, record, clusters, here, now - before, now)

    def _put(
        self,
        column: str,
        entry: int,
        split_rows: dict[int, tuple[Any, dict[str, Any]]] | None = None,
    ) -> int:
        held = self._reader_buffers.get(column)
        if held is not None:
            held.reload(entry)
        address = self._addresses.get(column) or self._own_addresses.get(column)
        if address is None:
            self._check_basket(column, entry)
            return 4
        value = self._batch.value(column, entry)
        plain = value.item() if isinstance(value, np.generic) else value
        if held is None or held.address is not address:
            address.put(plain)
        _record_split_field(split_rows, address, plain)
        return _value_nbytes(value)

    def _check_basket(self, column: str, entry: int) -> None:
        """Refuse a compressed basket whose first block header lies, without reading its data."""
        record = self._reader_record(column)
        if record is None:
            return
        index = _basket_at(record, entry)
        if index is None:
            return
        if index < len(record.baskets) and record.baskets[index] is not None:
            return  # an inline basket is already here
        seek = int(record.basket_seek[index])
        checked: set[tuple[int, int]] = self.__dict__.setdefault("_checked_baskets", set())
        hold = (id(record), seek)
        if hold in checked:
            return
        source: Any = getattr(self._backing(), "_source", None)
        if not hasattr(source, "read"):
            checked.add(hold)
            return  # a chain reads through its current file's tree
        nbytes, _version, objlen, _datime, keylen = RECORD_FRONT.unpack(source.read(seek, 16))
        if objlen <= nbytes - keylen:
            checked.add(hold)
            return
        _check_block_header(source.read(seek + keylen, 9), nbytes - keylen, objlen)
        checked.add(hold)

    def _basket_broken(self, column: str, entry: int) -> None:
        """The two ``Error``s ROOT makes when a basket's compressed header will not unwind."""
        from ..core.messages import Error

        record = self._reader_record(column)
        index = _basket_at(record, entry)
        assert index is not None
        Error(
            "TBasket::ReadBasketBuffers",
            "fNbytes = %d, fKeylen = %d, fObjlen = %d, noutot = %d, nout=%d, nin=%d, nbuf=%d",
            int(record.basket_bytes[index]),
            0,
            0,
            0,
            0,
            0,
            0,
        )
        branch = self.GetBranch(column)
        assert branch is not None
        Error(
            "TBranch::GetBasket",
            "File: %s at byte:%d, branch:%s, entry:%d, badread=1, nerrors=1, basketnumber=%d",
            branch._reading_file_name(),
            int(record.basket_seek[index]),
            branch.GetName(),
            entry,
            index,
        )

    def _load_friends(self, entry: int) -> None:
        """Read the same entry of every friend, or the entry its index matches."""

    def LoadTree(self, entry: int) -> int:
        """Make ``entry`` the one being read; which it is in its own tree comes back."""
        if getattr(self, "_notify", None) is not None:
            self._notify.Notify()
        in_range = 0 <= entry < self.GetEntries()
        if in_range:
            self._read_entry = int(entry)
        friend_hit = self._load_tree_friends(int(entry))
        return int(entry) if in_range or friend_hit else -2

    def _load_tree_friends(self, entry: int) -> bool:
        """Propagate ``LoadTree`` to friends (cycle-safe); True if any friend holds ``entry``."""
        if getattr(self, "_loading_tree", False):
            return False
        self._loading_tree = True
        hit = False
        try:
            for _, friend in self._friends:
                if friend.LoadTree(entry) >= 0:
                    hit = True
        finally:
            self._loading_tree = False
        return hit

    def GetTree(self) -> Any:
        return self

    def GetTreeNumber(self) -> int:
        return 0

    def GetEntryNumber(self, entry: int) -> int:
        """The tree's entry number of the ``entry``-th entry read, through any entry list."""
        if self._entry_list is not None:
            listed = self._listed()
            return int(listed[entry]) if 0 <= entry < len(listed) else -1
        return int(entry) if 0 <= entry < self.GetEntries() else -1

    def _entry_numbers(self) -> Any:
        if self._entry_list is not None:
            return self._listed()
        return range(self.GetEntries())

    def __iter__(self) -> Iterator[Any]:
        """Every entry, read in turn, as PyROOT's ``for event in tree`` gives them."""
        for entry in self._entry_numbers():
            self.GetEntry(int(entry))
            yield self

    def __getattr__(self, name: str) -> Any:
        """A branch or a leaf as an attribute, in the order PyROOT's pythonization reads them.

        ROOT's ``GetBranchAttr`` (``bindings/pyroot/pythonizations/src/TTreePyz.cxx:187``) takes
        the name as an **alias** first - ``TTree::GetAlias`` - then as a **branch**,
        ``GetBranch(name)`` or ``GetBranch(name + '.')`` because a sub-branch is named with a
        trailing dot, and only then as a **leaf**: ``GetLeaf(name)``, the branch's own leaf of
        that name, or the one leaf of a branch that holds exactly one. A branch holding an
        object answers the object it points at, which is why ``entry.structb`` has the struct's
        members rather than a row of them. ``GetBranch`` asks the friends, in turn, for what
        the tree has not got.
        """
        if name.startswith("_"):
            raise AttributeError(name)
        asked = self.GetAlias(name) or name
        branch = self._asked_branch(asked)
        held = None if branch is None else self._branch_value(branch)
        if held is not None:
            return held
        leaf = self._asked_leaf(asked, branch)
        if leaf is None:
            friend = self._friend_has_branch(asked)
            return super().__getattr__(name) if friend is None else getattr(friend, asked)
        return python_value(self._current(leaf.column), leaf)

    def _asked_branch(self, name: str) -> Any:
        """``GetBranch(name)``, or ``GetBranch(name + '.')`` - a sub-branch is named with a
        trailing dot, which is the second name ROOT's ``SearchForBranch`` tries."""
        return self._branch_info(name) or self._branch_info(name + ".")

    def _asked_leaf(self, name: str, branch: Any) -> Any:
        """The leaf a name asks for: its own, its branch's, or that branch's only one.

        ROOT's ``SearchForLeaf`` takes ``GetLeaf(name)`` first, then ``branch->GetLeaf(name)``,
        and then - *"if unambiguously only this one"* - the single leaf the branch holds, which
        is how a leaflist branch is reached by the branch's own name.
        """
        leaf = self._leaf_info(name)
        if leaf is not None:
            return leaf
        if branch is not None and len(branch.leaves) == 1:
            return branch.leaves[0]
        return None

    def _branch_value(self, branch: Any) -> Any:
        """The object a branch of objects points at, or ``None`` when it holds something else.

        ROOT answers ``*(void **)branch->GetAddress()`` as an instance of the branch's class;
        this kit reads a class-typed branch into a *row* of its members, so the row is what an
        instance of that class is made from.
        """
        if len(branch.leaves) != 1:
            return None
        row = self._current(branch.leaves[0].column)
        if isinstance(row, (Listed, Written)):  # a ``TList`` or a ``TObjArray``, held whole
            return row_object(row, branch.classname)
        if not isinstance(row, dict):
            return None
        own = f"{branch.name.rstrip('.')}."  # in front of each member of a branch named ``p.``
        members = {name.removeprefix(own): value for name, value in row.items()}
        return row_object(members, branch.classname)

    def GetBranch(self, name: str) -> TBranch | None:
        """The branch ``name``, at the top of the tree, under a branch of objects, or in a
        friend - which ROOT's own ``GetBranch`` looks in too."""
        found = self._branch_info(name)
        if found is not None:
            return TBranch(self, found)
        return self._friend_branch(name)

    def _friend_branch(self, name: str) -> TBranch | None:
        """Look up ``name`` (or ``alias.branch``) in attached friends, guarding cycles."""
        if getattr(self, "_finding_branch", False):
            return None
        self._finding_branch = True
        try:
            prefix, dot, rest = name.partition(".")
            for alias, friend in self._friends:
                wanted = rest if dot and alias == prefix else name
                theirs: TBranch | None = friend.GetBranch(wanted)
                if theirs is not None:
                    return theirs
            return None
        finally:
            self._finding_branch = False

    def FindBranch(self, name: str) -> TBranch | None:
        """``TTree::FindBranch``: alias for :meth:`GetBranch` across this tree and its friends."""
        return self.GetBranch(name)

    def FindLeaf(self, name: str) -> TLeaf | None:
        """``TTree::FindLeaf``: a leaf by its own name, or by ``branch.leaf``.

        ROOT finds a leaf of a branch of several leaves by the name the branch gives it,
        which is what a program reading ``arr[n]``'s count by asks for.
        """
        return self.GetLeaf(str(name))

    def GetListOfBranches(self) -> ListOf:
        return ListOf(TBranch(self, branch) for branch in self._layout())

    def GetListOfLeaves(self) -> ListOf:
        return ListOf(self._leaf_of(leaf) for leaf in self._leaves())

    def GetLeaf(self, name: str, leafname: str | None = None) -> TLeaf | None:
        """The leaf ``name`` - or ``leafname`` of the branch ``name`` - or ``None``.

        ROOT's ``TTree::GetLeaf`` reads ``name`` as ``branch/leaf`` when it carries a slash, and
        otherwise asks ``GetLeafImpl(nullptr, name)``: a leaf whose own name is ``name``, or one
        whose full name - the path of the branches above it and the leaf's own name - is. So
        ``t.GetLeaf("a")`` and ``t.GetLeaf("c.a")`` answer the same leaf, which is what
        ``ColumnWithSimpleStruct`` asks (ROOT-10942), and ``t.GetLeaf("arr")`` answers nothing
        for a branch ``arr`` whose leaves are ``arr_`` and ``arr.fUniqueID``.
        """
        if leafname is not None:
            branch = self.GetBranch(name)
            return None if branch is None else branch.GetLeaf(leafname)
        where, sep, below = str(name).rpartition("/")
        if sep:
            branch = self.GetBranch(where)
            return None if branch is None else branch.GetLeaf(below)
        leaf = self._leaf_named(str(name))
        return self._leaf_of(leaf) if leaf is not None else self._friend_leaf(name)

    def _leaf_of(self, leaf: Any) -> TLeaf:
        """The one ``TLeaf`` of a leaf of the tree, made the first time it is asked for."""
        made = self._leaf_wrappers.get(leaf.column)
        if made is None:
            made = self._leaf_wrappers[leaf.column] = TLeaf(self, leaf)
        return made

    def _friend_leaf(self, name: str) -> TLeaf | None:
        """Look up ``name`` (or ``alias.leaf``) in attached friends, guarding cycles."""
        if getattr(self, "_finding_leaf", False):
            return None
        self._finding_leaf = True
        try:
            prefix, dot, rest = name.partition(".")
            for alias, friend in self._friends:
                wanted = rest if dot and alias == prefix else name
                theirs: TLeaf | None = friend.GetLeaf(wanted)
                if theirs is not None:
                    return theirs
            return None
        finally:
            self._finding_leaf = False
