"""``TTree``: made, given branches and filled as ROOT's is - or read, as one from a file.

    >>> x = np.zeros(1, dtype=np.float64)
    >>> t = TTree("t", "a tree")
    >>> t.Branch("x", x, "x/D")
    >>> for i in range(10):
    ...     x[0] = i * 0.5
    ...     t.Fill()
    >>> t.Draw("x", "x > 2", "goff")
    5

``Fill`` reads the value every branch's address holds at that moment -
ROOT's pointer semantics, kept - and ``Write`` writes every entry so far
into the directory the tree is in. See :mod:`.addresses` for what an
address can be, and :mod:`.leaflist` for the leaf lists ``Branch`` takes.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, NoReturn

from ...objects import DEFAULT_CACHE
from ...wtree import Friendship
from ..core.messages import message
from ..core.records import recorded
from ._base import _BackRef
from .addresses import (
    Address,
    Collection,
    Map,
    Vector,
    address_of,
    is_member,
    members_of,
    storage_of,
)
from .branches import TBranch, TBranchRef
from .cache import TTreeCache
from .copying import clone
from .leaflist import Leaf, parse
from .objects import object_slot
from .player import MAX_ENTRIES, _count, _Player
from .store import AUTO_FLUSH, AUTO_SAVE, INTEGERS, Slot

__all__ = ["TTree"]

#: Type codes whose width is the platform's, and the ones that are not.
PLATFORM = {"l": "q", "L": "Q"}
#: The type codes a leaf can be.
CODES = "bBhHiIqQfd?"


def _opened(friend: Any) -> bool:
    """Whether a friend was given by the name of its file, which ROOT then opens for it."""
    return bool(getattr(friend, "_friend_file", ""))


def _root_file(directory: Any) -> Any:
    """The ``TFile`` a directory is in; ``None`` for one in memory, or for no directory."""
    return directory.GetFile() if hasattr(directory, "GetFile") else None


def _undeclared(address: Any, name: str) -> NoReturn:
    """What a branch given no leaf list is told of an address that cannot say its type.

    A collection says its type when its elements are numbers or text and not when they
    are objects: one level of counting is all a branch here lays out, so a collection of
    collections is refused by name rather than handed a leaf list that cannot express it.

    The advice is the one route ROOT's own layout leaves open - a class that holds the
    collection as a member, which a branch of objects streams whole, both counts and all -
    because a leaf list counts one level whatever it is told, and no branch of this writer
    counts the inner collections of another.
    """
    from ...errors import UnsupportedFeatureError

    if address.sized:
        raise UnsupportedFeatureError(
            f"the branch {name!r} holds a std::vector of {address.vector.value_type}, whose "
            f"elements carry sizes of their own, and a branch here lays out one count per "
            f"entry: written this way the inner sizes would be lost. Branch an object of a "
            f"class that holds this collection as a member - Branch('top.', &top) streams "
            f"it whole, both counts in its record - or write the values into a counted "
            f"leaf list"
        )
    raise TypeError(
        f"the branch {name!r} was given no leaf list, and what its address holds does "
        f"not say its type; give one, as in Branch({name!r}, x, '{name}/D')"
    )


#: The code a leaf of a container of pairs carries. No number names the container, so the leaf
#: says so with a code of its own and :mod:`store` reads its kind off the address's members.
PAIR_VECTOR = "pair*"
#: The same for a container of strings, which :mod:`store` tells from the address alone.
TEXT_VECTOR = "text*"


def _leaf_code(address: Any) -> str:
    """The code a leaf carries for the values its address holds, or nothing for an address
    whose values are objects - a container of them, or one of a class."""
    if address.dtype is None:
        return ""
    return str(PLATFORM.get(address.dtype.char, address.dtype.char))


def _sized_leaf(name: str, address: Any, code: str) -> Leaf:
    """The one leaf of a branch of numbers, as long as one entry of the address is.

    A collection holds one count per entry, so its leaf's length is one and the count
    is the address's; a fixed array holds the room it was declared with, and its title
    says so - ``x[4]`` - which is how ROOT's own leaf lists spell it.
    """
    size = 1 if address.sized or address.room is None else address.room
    return Leaf(name, code, size, None, name if size == 1 else f"{name}[{size}]")


def _declared(address: Any, name: str) -> list[Leaf]:
    """The leaf a branch declared without a leaf list is: what its address holds."""
    if address.text:
        if address.sized:
            # A container of strings is the collection the oracle writes - a ``TLeafElement``
            # typed ``vector<string>`` - not one text value an entry.
            return [Leaf(name, TEXT_VECTOR, 1, None, name)]
        return [Leaf(name, "C", 1, None, name)]
    if getattr(address, "members", ()):
        # ``Branch("TestVectorP", &vP)``: ROOT writes the container whole in one leaf, its rows
        # one member at a time, which is what ``store``'s ROWS kind lays out.
        return [Leaf(name, PAIR_VECTOR, 1, None, name)]
    code = _leaf_code(address)
    if not code or code not in CODES:
        _undeclared(address, name)
    return [_sized_leaf(name, address, code)]


def _single_leaf(address: Any, what: str, leaf: Leaf) -> Any:
    """A signed or unsigned byte leaf may use the entire character buffer, including NULs.

    A leaf list over a translated ``struct`` names its members - ``Branch("v", &v, "a/I")``
    reads and fills ``v.a`` - and one over an array or a collection names the whole of it.
    """
    from ...cppstd.buffers import CharBuffer

    if isinstance(address, CharBuffer) and leaf.code in ("b", "B"):
        import numpy as np

        address = np.asarray(address)
    if is_member(address, leaf.name):
        return members_of(address, [leaf.name], [leaf.size], what)[0]
    if leaf.counter is not None or leaf.size > 1:
        # A counted or fixed leaf list reads its numbers from the address itself, whatever
        # class of container the address is: ROOT is handed a pointer to the container's own
        # buffer, not to the container.
        memory = storage_of(address, what)
        if memory is not None:
            return memory
    return address_of(address, what, leaf.code == "C")


def _named_members(address: Any, leaves: list[Leaf]) -> bool:
    """A named struct can disambiguate duplicate leaf names through its branch."""
    typed = hasattr(type(address), "_cxx_layout_") or len({leaf.code for leaf in leaves}) == 1
    return typed and all(hasattr(address, leaf.name) for leaf in leaves)


def _slot(branch: str, leaf: Leaf, address: Any, title: str | None) -> Slot:
    """The slot for one leaf: the branch's own name and title if it is the only leaf."""
    name = branch if title is not None else leaf.name
    return Slot(
        name,
        branch,
        leaf.code,
        address,
        size=leaf.size,
        counter=leaf.counter,
        title=leaf.title if title is None else title,
        own=(leaf.name, leaf.title) if title is not None else None,
        packed=(leaf.letter, leaf.recipe),
    )


def _classified(given: Any) -> Any | None:
    """The address a branch's argument makes, or ``None`` where it makes none - an object
    the tree branches whole, which keeps the name it was given."""
    try:
        return address_of(given)
    except TypeError:
        return None


def _root_branch_name(name: str, given: Any, splitlevel: int) -> str:
    """The name ROOT gives a branch of a standard container: without its trailing dot.

    ``TBranchElement::Init``'s collection arm removes it - the 6.40 oracle's own
    ``cms-00/test1.cxx`` names ``Branch("TestVectorDbl.", &vd)`` as ``TestVectorDbl``, and
    ``GetBranch("TestVectorDbl.")`` answers nothing on either side of such a file - and
    only ``TBranchSTL`` keeps it: a collection *of pointers* at a split level above
    ``kSplitCollectionOfPointers``, which is how ``Branch("TestVectorASS.", &vAS, 32000,
    200)`` is named. A collection of values strips the dot at any split level, and an
    object's, a pair's, a ``TClonesArray``'s, a string's or a leaf list's branch keeps the
    name the macro gave it.
    """
    one = _classified(given)
    if not name.endswith(".") or not isinstance(one, (Vector, Map, Collection)):
        return name
    from ...cppstd.containers import element_spelling

    element = element_spelling(one.type_name) or ""
    if splitlevel > TTree.kSplitCollectionOfPointers and element.endswith("*"):
        return name  # a TBranchSTL, named as it was asked for
    return name[:-1]


#: The least ``TBranch``'s constructor makes a basket, whatever it is asked for.
SMALLEST_BASKET = 100


def _arranged(address: Any, leaflist: Any, bufsize: int, splitlevel: int) -> tuple[Any, ...]:
    """``Branch``'s arguments in their places, whichever of ROOT's forms they came in.

    ``Branch(name, "std::vector<float>", &object)`` names the class before
    the object; ``Branch(name, &object, bufsize, splitlevel)`` gives an
    object, not a leaf list, and the sizes one place early.
    """
    if isinstance(address, str) and leaflist is not None and not isinstance(leaflist, str):
        return leaflist, None, bufsize, splitlevel
    if isinstance(leaflist, int) and not isinstance(leaflist, bool):
        return address, None, leaflist, bufsize
    return address, leaflist, bufsize, splitlevel


def _an_address(value: Any) -> bool:
    """Is this an address ROOT was given as a number rather than as a pointer?

    ``TTree::Branch`` has an ``int address`` overload, which hands the number to the tree
    as the pointer it spells - ``Branch("i", i)`` slips through it and passes the *value*
    of ``i``, not its address. Nothing can be read through a number, so the branch ROOT
    builds from one is a zombie, and ``Branch`` answers with no branch at all and adds
    none: the tree keeps the entries it fills and has no leaves.
    ``roottest/root/tree/entrylist/runchain.C`` writes exactly that line.
    """
    return isinstance(value, int) and not isinstance(value, bool)


def _text(value: Any) -> Any:
    """ROOT's implicit ``const char*``: a string of C++'s is the characters it holds.

    ``tree->Branch(lname, &var, lname)`` with a ``TString`` is ROOT's own idiom - the C++ layer
    converts it - and a macro that writes one must not be refused for it. So is a name read out
    of a ``std::vector<std::string>``, which is ``for (const auto &b : names) t.Branch(b, &var)``
    and the shape ``tree/readspeed``'s own test fills with. Anything else is left as it is, for
    the layer that refuses it to name.
    """
    from ..core.strings import TString

    if isinstance(value, TString) or (hasattr(value, "c_str") and not isinstance(value, bytes)):
        return str(value)
    return value


def _is_collection(obj: Any) -> bool:
    """Is this one of ROOT's collections, which ``Branch`` branches member by member?"""
    from ..core.collections import TCollection

    return isinstance(obj, TCollection)


def _splits_into_branches(obj: Any) -> bool:
    """Is this a collection ROOT walks into branches rather than branching whole?

    Every collection but a ``TClonesArray``, which ROOT branches as the array it is -
    ``TTree::Branch`` says so in as many words: *"Cannot call this constructor for a
    TClonesArray"*.
    """
    from ..core.collections import TClonesArray

    return _is_collection(obj) and not isinstance(obj, TClonesArray)


def _collection_branch_name(obj: Any, name: str, splitlevel: int) -> str:
    """What ROOT calls the branch of one object of a collection: the name so far, then the
    object's - with a dot when the split level is above 99, as ``Branch`` counts it down."""
    if not name:
        branch = str(obj.GetName())
    elif name.endswith("_"):
        branch = f"{name}{obj.GetName()}"
    else:
        branch = f"{name}_{obj.GetName()}"
    return f"{branch}." if splitlevel > 99 else branch


#: ``TTreePlayer::Query``'s eight: the columns an empty expression asks for.
QUERY_COLUMNS = 8
#: ``TTreeFormula::PrintValue``'s ``decform`` "9.9": nine characters, nine digits of them.
QUERY_FIELD = 9


def _query_field(value: Any) -> str:
    """One field of a query's row, printed as ``TTreeFormula::PrintValue`` prints a number.

    Nine characters holding nine digits of it, and a number too long for that keeps its
    exponent and loses digits off the end of its mantissa - which is what turns ROOT's
    ``"1.23456789e+12"`` into ``"1.234e+12"`` and leaves ``0.000123456789`` as it is.
    """
    text = format(float(value), "9.9g")
    exponent = text.find("e")
    if exponent < 0 or len(text) <= QUERY_FIELD:
        return text
    return text[: exponent - (len(text) - QUERY_FIELD)] + text[exponent:]


def _query_rows(values: list[Any]) -> list[list[str]]:
    """A query's rows: each column's values printed, one row for each entry or element.

    ROOT makes a row for every element of a branch that holds several - ``Query("arr")`` over
    ``arr[2]`` is two rows - and prints a column of one value per entry on all of them, which
    is the multiplicity ``TTreeFormulaManager`` gives a draw over the same branch.
    """
    shapes: list[tuple[int, ...]] = [getattr(column, "shape", ()) for column in values]
    widest = max((shape[1] for shape in shapes if len(shape) == 2), default=1)
    columns = [_query_column(column, widest) for column in values]
    rows = len(columns[0]) if columns else 0
    return [[_query_field(column[row]) for column in columns] for row in range(rows)]


def _query_column(column: Any, widest: int) -> Any:
    """One column of a query, one value per row: the elements of an entry that holds several
    are rows of their own, and a column of one value per entry is repeated to them."""
    import numpy as np

    values = np.asarray(column)
    return np.repeat(values, widest, axis=0) if values.ndim == 1 else values.reshape(-1)


class TTree(_Player):
    """``TTree``: see the module's docstring."""

    #: ``TTree::EStatusBits``: the bits a tree's status word carries, which a macro sets with
    #: ``SetBit`` and asks about with ``TestBit``.
    kForceRead = 1 << 11
    kCircular = 1 << 12
    kOnlyFlushAtCluster = 1 << 14
    kEntriesReshuffled = 1 << 19
    #: ``kSplitCollectionOfPointers``: the split level that splits a collection of pointers.
    kSplitCollectionOfPointers = 100
    #: ``TTree::kMaxEntries``: sentinel maximum entry count used by ROOT APIs.
    kMaxEntries = MAX_ENTRIES
    #: ``TTree::kMaxTreeSize``: the largest file one tree may be, a gigabyte.
    kMaxTreeSize = 1000000000
    #: ``TTree::fgMaxTreeSize``: the file size ``TTree::ChangeFile`` would begin a second file
    #: at. This kit never changes file - a ``Snapshot`` makes the one file ROOT's RDataFrame
    #: makes whatever the setting - but a macro reads the pair and sets it back, which
    #: ``RDataFrame``'s own ``SetMaxTreeSizeMT`` does around a snapshot of 20 000 entries.
    _max_tree_size: int = 1000000000
    #: The directory :meth:`_laid_out` last told the fill about, so that a fill of millions
    #: asks the directory once: another directory is looked at again.
    _laidout_of: Any = None

    #: ``fCache``: the ``TTreeCache`` reads go through, made by ``SetCacheSize``.
    _cache: Any = None
    #: ``fCacheSize``: the bytes of baskets the cache keeps, as ``SetCacheSize`` was told.
    _cache_size: int = 0
    #: Whether ``SetCacheSize(0)`` turned the cache off, so that nothing makes one again.
    _cache_off: bool = False

    #: ``GetParentTree``: the tree this one was added to as a friend, and ``None`` if it was
    #: added to none - ROOT keeps that back-pointer in the ``TFriendElement`` that holds it.
    #: Weakly, as a tree's friend list points back here and a strong one would form a cycle
    #: keeping both trees and the file the friend reads open until cyclic collection.
    _parent_tree: _BackRef[Any] = _BackRef("parent_tree")

    @staticmethod
    def GetMaxTreeSize() -> int:
        """``TTree::GetMaxTreeSize``: how large one file of a tree may be."""
        return TTree._max_tree_size

    @staticmethod
    def SetMaxTreeSize(maxsize: int = 1000000000) -> None:
        """``TTree::SetMaxTreeSize``: the size past which ROOT would begin another file."""
        size = int(maxsize)
        if size > TTree.kMaxTreeSize:
            message("Warning", "TTree::SetMaxTreeSize",
                    "Tree size has to be <= %d. It has been reset to that value",
                    TTree.kMaxTreeSize)  # fmt: skip
            size = TTree.kMaxTreeSize
        TTree._max_tree_size = size

    def IsFolder(self) -> bool:
        """``IsFolder``: a tree is opened in a browser, to its branches."""
        return True

    def Browse(self, b: Any = None) -> None:
        """``TTree::Browse``: each branch handed to the browser."""
        self.GetListOfBranches().Browse(b)

    def _writable(self, what: str) -> Any:
        if self._store is None:
            raise TypeError(
                f"{self._name!r} was read from a file, and {what} adds to a tree being "
                f"filled; CloneTree(0) makes one with its branches to fill"
            )
        return self._store

    def Branch(
        self,
        name: str,
        address: Any = None,
        leaflist: Any = None,
        bufsize: int = 32000,
        splitlevel: int = 99,
    ) -> TBranch | int | None:
        """A new branch, read from ``address`` at every ``Fill``: see the module's docstring.

        ``Branch(collection)`` is ROOT's other form: one branch for each object the collection
        holds, named after the collection and the object (:meth:`_collection_branches`).
        """
        name, leaflist = _text(name), _text(leaflist)
        counted = self._collection_form(name, address, leaflist, bufsize)
        if counted is not None:
            return counted
        self._require_new()
        if self._branch_taken(name):
            # ROOT makes a second branch beside one of the same name, and a read of the tree
            # finds the first by name - so this store, which keeps one branch per name, hands
            # back the branch already there rather than writing one address twice. The address
            # is bound to it as ROOT's own fills end up bound: a branch's fill address outlives
            # its macro's scope there, and the storage a called function's locals take is what
            # the next call's takes, so the branch a second call makes reads the new address
            # however it was passed - without the binding, a second fill of the same name would
            # keep reading the first call's dead address and fill one value over and over.
            if address is not None:
                self.SetBranchAddress(name, address, None)
            return self._added(name)
        address, leaflist, bufsize, splitlevel = _arranged(address, leaflist, bufsize, splitlevel)
        if _an_address(address) and not leaflist:
            return None
        return self._branch_from(name, address, leaflist, int(splitlevel), bufsize)

    def _branch_from(
        self, name: str, address: Any, leaflist: Any, splitlevel: int, bufsize: int
    ) -> TBranch:
        """The branch a name and an address make: an object's own, or a leaf list's columns.

        A branch whose layout the tree cannot make is refused whole: the slots it began to
        add go with it, or the tree would carry a column every later read re-refuses, and
        no good branch could be added after it.
        """
        store = self._writable("Branch")
        before = set(store.slots)
        try:
            if leaflist is None:
                # The branch a container makes is named as ROOT names it - its dot gone -
                # while an object's keeps the name the macro gave it.
                name = _root_branch_name(name, address, splitlevel)
            made = object_slot(name, address, splitlevel, bufsize) if leaflist is None else None
            if made is not None:
                store.add(made)
                return self._added(name)
            return self._leaf_branch(store, name, address, leaflist, splitlevel, bufsize)
        except BaseException:
            for added in set(store.slots) - before:
                del store.slots[added]
            raise

    def _leaf_branch(
        self, store: Any, name: str, address: Any, leaflist: Any, splitlevel: int, bufsize: int
    ) -> TBranch:
        """One branch for the leaves ``leaflist`` names, or for the type the address holds."""
        what = f"the branch {name!r}"
        if isinstance(leaflist, str):
            title = leaflist
            leaves = parse(title)
            addresses = self._addressed(address, leaves, what)
        else:
            title = name
            addresses = [address_of(address, what)]
            leaves = _declared(addresses[0], name)
        # A leaf list that repeats a name the tree has already is a branch whose leaves are
        # named after it - ROOT-10397's ``n/I:z[n]/F`` beside a branch ``n`` - and then every
        # leaf of the list is, ``z.n`` and ``z.z``, which is what a reader asks for.
        listed = len(leaves) > 1 and any(leaf.name in store.slots for leaf in leaves)
        for number, (leaf, one) in enumerate(zip(leaves, addresses, strict=False)):
            self._check_counter(leaf, name, listed)
            slot = _slot(name, leaf, one, title if len(leaves) == 1 else None)
            if listed:
                slot.name = f"{name}.{leaf.name}"
                slot.counter = None if leaf.counter is None else f"{name}.{leaf.counter}"
            elif not leaf.name:
                message("Warning", "TBranch::TBranch",
                        f"No name was given to the leaf number '{number}' in the leaflist of "
                        f"the branch '{name}'.")  # fmt: skip
                slot.name = f"{name}._{number}"
            slot.typed_member = is_member(address, leaf.name)
            slot.split, slot.basket_size = splitlevel, bufsize
            store.add(slot)
            # A tree filled in memory is read back into the same address it was filled from, as
            # ROOT's is: the object a macro handed ``Branch`` is what ``GetEntry`` fills.
            self._own(slot.name, one)
        if len(leaves) > 1:
            store.titles[name] = title
        size = max(int(bufsize), SMALLEST_BASKET)
        store.basket_sizes[name] = store.initial_sizes[name] = size
        return self._added(name)

    def Bronch(
        self, name: str, classname: Any = None, address: Any = None,
        bufsize: int = 32000, splitlevel: int = 99,
    ) -> TBranch:  # fmt: skip
        """``Bronch(name, classname, address)``: ROOT's older spelling of ``Branch`` for a branch
        of objects, the class's name given before the object it is read from.

        ROOT keeps the name for the code that still calls it - roottest's ``io/bigevent``
        does - and it makes the same branch ``Branch`` does from the same arguments.
        """
        made = self.Branch(name, classname, address, bufsize, splitlevel)
        assert isinstance(made, TBranch)  # by a name, a branch and never a count of them
        return made

    def _added(self, name: str) -> TBranch:
        """The branch just added, now that the tree knows of it.

        A branch added before the first entry - the only time one can be added - is laid
        out from its own slots: nothing has been filled, so no basket has a size, and
        laying the whole tree out again per branch makes declaring ``n`` of them cost the
        tree ``n`` times over. A tree with entries, or a branch whose leaves are named
        after other branches', is read as it was.
        """
        self._changed()
        found = self._added_layout(name)
        branch = TBranch(self, found) if found is not None else self.GetBranch(name)
        assert branch is not None
        return branch

    def _added_layout(self, name: str) -> Any:
        """The layout of the branch just added, when its own slots say it exactly."""
        from .layout import branch_layout

        if self._store is None or self._store.entries or self._written:
            return None
        return branch_layout(self._store, name)

    def _require_new(self) -> None:
        """A branch of a tree being filled is made here, whether or not it has entries.

        ROOT lets a branch be added after the tree has been filled - a program that fills,
        writes and fills again makes one - and writes the new branch over every entry, the
        ones before it existed as a default-constructed value. What is refused is a branch
        of a tree that was read from a file, which :meth:`_writable` says.
        """
        self._writable("Branch")

    def _branch_taken(self, name: str) -> bool:
        """Is a branch of this name already there?

        ROOT makes a second branch beside one of the same name - measured on the 6.40
        oracle, ``Branch`` twice over one address leaves a tree of two - and every read
        of the tree finds the first by name, so this store, which keeps one branch per
        name, answers the branch already there rather than a second writing beside it.
        """
        store = self._writable("Branch")
        return any(slot.branch == name for slot in store.slots.values())

    def _addressed(self, address: Any, leaves: list[Leaf], what: str) -> list[Any]:
        if len(leaves) == 1:
            return [_single_leaf(address, what, leaves[0])]
        if hasattr(address, "value") and not isinstance(address, Address):
            # ROOT is handed one number's address and reads the leaves of the list on past
            # it, which is memory the macro never gave it. Every leaf here reads that one
            # number instead, so that no value is read out of bounds.
            return [address_of(address, what)] * len(leaves)
        return members_of(address, [leaf.name for leaf in leaves], [l.size for l in leaves], what)

    def _check_counter(self, leaf: Leaf, name: str, listed: bool = False) -> None:
        """The counter a counted leaf is read by, which is an integer leaf of this tree.

        A leaf list counts its own leaf by a leaf of the same list - ``n/I:z[n]/F`` counts
        ``z`` by the branch's own ``n``, whose column is ``z.n`` when the list is named after
        its branch - and anything else by a leaf another branch declared.
        """
        if leaf.counter is None:
            return
        slots = self._writable("Branch").slots
        counter = (slots.get(f"{name}.{leaf.counter}") if listed else None) or slots.get(
            leaf.counter
        )
        if counter is None or counter.kind != "scalar" or counter.code not in INTEGERS:
            raise ValueError(
                f"{leaf.title!r} of the branch {name!r} is counted by {leaf.counter!r}, which "
                f"has to be an integer leaf of this tree declared before it"
            )
        if leaf.size > 1:
            raise ValueError(
                f"{leaf.title!r} of the branch {name!r} has a fixed size inside its count, "
                f"which this writer does not lay out; give it a leaf of its own per column"
            )

    def Fill(self) -> int:
        """Read every branch's address as one more entry; the bytes it took come back.

        A fill of millions comes here once an entry, so what it asks before the branches are
        read is the one question whose answer can have changed - whether the tree has been
        given another directory to be laid out in - and what it asks after is the store's
        own: whether this entry is one there is anything else to do at. The work each of
        those asks for is in the store, called from here, because a call of a method that
        only asks another one is half a fill's cost when there are ten million entries.
        """
        store = self._store
        if store is None:
            store = self._writable("Fill")
        if self._laidout_of is not self._directory:
            self._laid_out(store)
        ref = self._ref_branch
        if ref is None:  # no TBranchRef: the branches and nothing else, as most fills are
            nbytes = int(store.fill())
        else:
            ref.Clear()  # ROOT clears the table before the branches are filled
            nbytes = int(store.fill())
            ref._account(store)  # every referenced object's branch, this entry
        if store.entries >= store.stop:
            store.look()
        # :meth:`_changed` without the call of it: a fill of millions asks this at every entry.
        self._snapshot = None
        self._layout_cache = None
        if self._batch.stop:
            self._batch.reset()
        return nbytes

    def _fill_bulk(self, columns: Mapping[str, Any]) -> int | None:
        """Fill the entries a translated loop works out all at once; the bytes they took.

        The loop has already done, in one array per branch, what its own turns would have
        done one at a time, so this is the rest of :meth:`Fill` without the read of an
        address: the store keeps the columns and asks the file what a fill asks at the
        entries it would have been asked at. ``None``, before anything is kept, when the
        tree cannot be filled this way - a branch of an object, whose values a table of
        references fills at every entry, is one; :meth:`~.store.Store.fill_bulk` names the
        rest.
        """
        store = self._store
        if store is None:
            store = self._writable("Fill")
        if self._laidout_of is not self._directory:
            self._laid_out(store)
        if self._ref_branch is not None:  # a referenced object's branch, every entry
            return None
        nbytes = store.fill_bulk(columns)
        if nbytes is None:
            return None
        self._snapshot = None
        self._layout_cache = None
        if self._batch.stop:
            self._batch.reset()
        return nbytes

    def _laid_out(self, store: Any) -> None:
        """Tell the fill where the tree is laid out, when the tree is given another directory.

        ROOT's ``Fill`` leaves baskets in the file as they fill and saves the tree at its
        first autoflush, so that the file counts them before any ``Write``; what that needs
        of the directory is asked here, once, rather than at every entry - asking a file for
        the place it writes trees takes a wrapper round its directory.
        """
        self._laidout_of = self._directory
        made = getattr(self._directory, "_xrd", None)
        directory = made if made is not None and hasattr(made, "tree") else None
        store.laying_out(directory, (self._name, self._title, self._classname))

    def Write(self, name: str | None = None, option: int = 0, bufsize: int = 0) -> int:
        """Write every entry so far into the tree's directory, as a new cycle of it.

        A tree given no branches is written too: its name, its title, how many times it was
        filled and the friends it has are there for a reader.
        """
        return self._write_to(self._directory, name or self._name)

    def _write_to(self, directory: Any, name: str) -> int:
        """The tree written into ``directory`` under ``name``, as ``Write`` writes it."""
        store = self._writable("Write")
        directory = getattr(directory, "_xrd", directory)
        if directory is None or not hasattr(directory, "tree"):
            if not store.slots:
                return self._write_where_it_stands(name)
            raise ValueError(
                f"{self._name!r} is in memory, in no file; open one for writing before "
                f"making the tree, or give it one with SetDirectory, then Write"
            )
        self._check_ref(directory)
        self._wrote = store.write(
            directory, name, self._title, self._classname, empty=not store.slots
        )
        self._attach_write_meta(directory)
        self._wrote._finish()  # its record, as ROOT writes one here rather than at the close
        self._opened_apart(store)
        self._written = True
        self._layout_cache = None
        return max(sum(branch.tot_bytes for branch in self._layout()), 1)

    def _opened_apart(self, store: Any) -> None:
        """Keep a file a branch put its baskets in open, as ROOT's is once a basket filled it.

        ``TBranch::GetFile`` opens a branch's own file when its first basket fills, so after a
        ``Write`` the file is in ``gROOT``'s list of files and a macro can find it by name and
        close it - roottest's ``runseparate.C`` does exactly that. The file itself is on disk,
        written by the tree's ``Write``; opening it again for update is what keeps it listed.
        """
        from ..core.files import TFile
        from ..core.troot import gROOT

        listing = gROOT.GetListOfFiles()
        for path in dict.fromkeys(store.files.values()):
            if path and listing.FindObject(path) is None:
                TFile(path, "UPDATE")

    def _attach_write_meta(self, directory: Any) -> None:
        """Attach index, friend records, and ``TBranchRef`` metadata to ``self._wrote``."""
        if self._index is not None:
            self._wrote.set_index(self._index.record())
        if self._friends:
            self._wrote.set_friends(self._friend_records())
        self._wrote.set_aliases(self._aliases)
        self._wrote.user_info = [recorded(held, directory) for held in self._user_info or ()]
        if self._ref_branch is not None:
            self._wrote._ref_table = self._ref_branch._described()

    def _write_where_it_stands(self, name: str) -> int:
        """A tree in no file, written where the program is, as ``TObject::Write`` writes: ROOT
        says so, and writes nothing, when that is no file either."""
        from ..core.directories import current_directory

        return int(current_directory().WriteTObject(self, name))

    def _friend_records(self) -> list[Friendship]:
        """What ``fFriends`` says of each friend: what it is called here and in its own file,
        and which file that is - nothing said for one in the file this tree is in."""
        return [
            Friendship(alias, str(friend.GetName()), self._file_of(friend), _opened(friend))
            for alias, friend in self._friends
        ]

    def _file_of(self, friend: Any) -> str:
        """The name of a friend's file, as ``TFriendElement`` titles itself with it."""
        if _opened(friend):
            return str(friend._friend_file)
        theirs, ours = (_root_file(tree.GetDirectory()) for tree in (friend, self))
        return "" if theirs is None or theirs is ours else str(theirs.GetName())

    def _check_ref(self, directory: Any) -> None:
        """A tree whose references were recorded can be written only where the writer puts
        the table in the tree record: one that would lose it is refused, not written wrong."""
        refs = self._ref_branch
        if refs is None or not refs._has_rows() or getattr(directory, "writes_ref_table", False):
            return
        from ...errors import UnsupportedFeatureError

        raise UnsupportedFeatureError(
            f"TTree::Write cannot write {self._name!r}'s TBranchRef: this writer puts no "
            f"fBranchRef in the tree record, so the table saying which entry holds each "
            f"referenced object would be lost and a TRef read from the file would find "
            f"nothing; write the tree without BranchRef until the writer carries it"
        )

    def _write_into(self, directory: Any, name: str) -> int:
        """``WriteObject``/``WriteTObject``: the tree written into ``directory`` under ``name`` -
        with no branches at all, when it has none, as ROOT writes it asked to."""
        self._writable("WriteObject")
        held, self._directory = self._directory, directory
        try:
            return self.Write(name)
        finally:
            self._directory = held

    def FlushBaskets(self, create_cluster: bool = True) -> int:
        """``FlushBaskets``: the entries filled since the last end a cluster of their own.

        ROOT's own argument: the baskets part filled go out either way, and only
        ``create_cluster`` says whether a cluster ends where they do.
        """
        self._writable("FlushBaskets").flush(bool(create_cluster))
        return 0

    def DropBaskets(self) -> None:
        """``TTree::DropBaskets``: let go of the baskets the branches hold, so that the next read
        brings them home from the file again.

        ROOT drops every basket of every branch but the one a fill is writing, which is what a
        read here keeps: a ``TBasket`` for each basket in memory - what ``GetListOfBaskets``
        shows - and the block of :data:`~.batch.STEP` entries read last. A tree being filled
        has read nothing, and has nothing to drop.
        """
        self._baskets_in_memory.clear()
        self._batch.reset()

    def AutoSave(self, option: str = "") -> int:
        """Write the tree as it is so far, as ROOT's ``AutoSave`` does."""
        return self.Write()

    def SetDirectory(self, directory: Any) -> None:
        """``SetDirectory``: kept in - and written into - ``directory`` from now on, out of
        the one it was in; given ``nullptr``, in none, so closing that file leaves it be."""
        held = self._directory
        if held is not None and hasattr(held, "Remove"):
            held.Remove(self)
        self._directory = None
        if directory is None or directory == 0:
            return
        real = directory.__real__() if hasattr(directory, "__real__") else directory
        if hasattr(real, "Append"):
            real.Append(self)  # ROOT appends without replacing: a second tree keeps its name
        self._directory = real
        self._took_the_file()

    def _took_the_file(self) -> None:
        """``TTree::SetDirectory``'s last part: every branch's file is the tree's new one.

        A branch's baskets go to the file the tree is in unless ``SetFile`` gave it one of its
        own, and a branch moved with its tree loses that one here: ROOT hands each branch - the
        ``TBranchRef`` among them - ``SetFile`` of the tree's new file, which empties the name of
        a branch whose own file *was* the tree's.
        """
        held = _root_file(self._directory)
        if held is None and hasattr(self._directory, "GetName"):
            held = self._directory
        if self._ref_branch is not None:
            self._ref_branch.SetFile(held)
        for branch in self.GetListOfBranches():
            branch.SetFile(held)

    def Reset(self, option: str = "") -> None:
        """Forget every entry, keeping the branches and their addresses."""
        self._writable("Reset").reset()
        self._index = None
        self._changed()

    def SetEntries(self, n: int = -1) -> int:
        """Give a branchless tree an entry count, or infer it from filled branches."""
        from ...errors import UnsupportedFeatureError

        store = self._writable("SetEntries")
        count = int(n)
        if count < 0:
            count = store.entries if store.slots else 0
        if store.slots and count != store.entries:
            raise UnsupportedFeatureError(
                "Changing the entry count of filled branches is unsupported. "
                "Use Fill to append entries or CopyTree to select a range."
            )
        store.entries = count
        self._changed()
        return count

    def GetNbranches(self) -> int:
        """``GetNbranches()``: how many top-level branches this tree holds."""
        return len(self.GetListOfBranches())

    def SetMakeClass(self, make: Any = 1) -> None:
        """``SetMakeClass(make)``: toggle decomposed (MakeClass) branch reading mode."""
        self._make_class = int(make)

    def GetMakeClass(self) -> int:
        """``GetMakeClass()``: whether decomposed (MakeClass) branch reading mode is on."""
        return int(getattr(self, "_make_class", 0))

    def _destruct(self) -> None:
        """Reset transient ``MakeClass`` state when ``delete tree`` runs in translated C++."""
        self._make_class = 0

    def Merge(self, target: Any, option: str = "", /) -> int:
        """Append the collection in order, returning the total number of entries."""
        for tree in target:
            if isinstance(tree, TTree) and tree is not self:
                self.CopyEntries(tree, -1, option)
        return int(self.GetEntries())

    def CopyEntries(self, tree: Any, nentries: int = -1, option: str = "") -> int:
        """``CopyEntries(tree[, nentries, option])``: copy entries from ``tree`` into this tree."""
        from .copying import copy_entries

        return copy_entries(self, tree, int(nentries), str(option))

    def AddFriend(self, friend: Any, alias: Any = "", warn: bool = False) -> Any:
        """``TTree::AddFriend``: ``friend`` read beside this tree - and told of this tree.

        ROOT's list of friends is of ``TFriendElement``s, each of which keeps the tree it was
        added to, which ``GetParentTree`` answers with; this kit's list is of the friends
        themselves, so the tree that takes one tells it here. A friend of two trees answers
        with the second, the last to take it.
        """
        added = super().AddFriend(friend, alias, warn)
        if hasattr(added, "_parent_tree"):
            added._parent_tree = self
        return added

    def GetParentTree(self) -> Any:
        """``GetParentTree``: the tree this one is a friend of, and ``None`` if it is no friend.

        ROOT asks this of a ``TFriendElement``, ``fTree->GetListOfFriends()->At(0)``; a macro
        that does it reads the parent tree's name and binds its branches, so the tree the
        friend was added to has to be the one that answers.
        """
        return self._parent_tree

    def Clone(self, newname: str = "") -> TTree:
        """``Clone([newname])``: a copy of this tree in the current directory, renamed if asked."""
        made = self.CloneTree()
        if newname:
            made.SetName(str(newname))
        return made

    def CloneTree(self, nentries: int = -1, option: str = "") -> TTree:
        """A tree of the same branches, reading this one's, with its first ``nentries`` entries."""
        total = self.GetEntries()
        stop = total if nentries < 0 else min(int(nentries), total)
        made: TTree = clone(self, self._copy_to_fill(), 0, stop, None)
        if self._index is not None and stop:
            from .friends import TTreeIndex

            index = self._index
            made.SetTreeIndex(TTreeIndex(index.major, index.minor, index.keys[:stop], tree=made))
        return made

    def _copy_to_fill(self) -> TTree:
        """The empty tree a copy is filled into: of this one's class, as ROOT's ``Clone`` is,
        so that a ``TNtuple`` copied is written as a ``TNtuple``."""
        kind = self._cloned_class()
        if kind in ("TNtuple", "TNtupleD"):
            from .ntuple import TNtuple, TNtupleD

            cls = TNtupleD if kind == "TNtupleD" else TNtuple
            return cls(self._name, self._title)
        made = TTree(self._name, self._title)
        made._classname = kind
        return made

    def _cloned_class(self) -> str:
        """The class a copy of this tree is: its own."""
        return self._classname

    def CopyTree(
        self,
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> TTree:
        """A tree of the same branches, holding the entries ``selection`` keeps."""
        stop = min(self.GetEntries(), firstentry + nentries)
        made = self._copy_to_fill()
        return clone(  # type: ignore[no-any-return]
            self, made, int(firstentry), stop, selection, self._selection_aliases()
        )

    def Query(
        self,
        varexp: str = "",
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> Any:
        """``TTree::Query``: the entries selected, as a result read a row at a time.

        ROOT's makes a ``TTreeResult`` holding a row per entry for ``Next`` to hand out, or a
        row per element of a branch that holds several, each field printed the way
        ``TTreeFormula::PrintValue`` prints one: nine characters of nine digits, and a text
        leaf whole, which this kit's fields cannot hold - ask for such a column with
        ``arrays``, or print it with ``Scan``, which shows the text. ``option`` is ROOT's own,
        unused there as it is here.
        """
        del option
        from ...errors import UnsupportedFeatureError
        from ..sql import TSQLResult

        names = self._query_names(str(varexp))
        for name in names:
            _, leaf = self._leaf(name)
            if leaf is not None and leaf.text:
                raise UnsupportedFeatureError(
                    f"TTree::Query prints a number as a field of nine characters, and {name!r} "
                    f"holds text: read that column with arrays(), or print it with Scan, which "
                    f"shows the text"
                )
        values = self._evaluated(":".join(names), selection, _count(nentries), firstentry)
        return TSQLResult(names, _query_rows(values))

    def _query_names(self, varexp: str) -> list[str]:
        """The columns a query asks for, as ``TTreePlayer::Query`` splits them: every leaf for
        ``"*"``, the first eight for nothing at all, and the expression's own names otherwise.
        """
        leaves = [leaf.name for leaf in self._leaves()]
        text = varexp.strip()
        if text == "*":
            return leaves
        if not text:
            return leaves[:QUERY_COLUMNS]
        from ...drawspec import split_names

        return [str(name) for name in split_names(text)]

    def ReadFile(self, filename: str, descriptor: str = "", delimiter: Any = " ") -> int:
        """Read a text file of columns into new branches; how many lines were read."""
        from .text import read_file

        # a macro's ' ' is a char, which is a number
        apart = chr(delimiter) if isinstance(delimiter, int) else str(delimiter)
        return read_file(self, str(filename), str(descriptor), apart)

    def ReadStream(self, stream: Any, descriptor: str = "", delimiter: Any = " ") -> int:
        """The same of the lines a C++ stream has left - ``ROOT.istringstream(text)``."""
        from .text import read_stream

        apart = chr(delimiter) if isinstance(delimiter, int) else str(delimiter)
        return read_stream(self, stream, str(descriptor), apart)

    def SetAutoSave(self, autos: int = -300_000_000) -> None:
        """``SetAutoSave``: how often ROOT saves the tree's header while it is being filled.

        A positive count is the entries between one save and the next, and the first of them
        is a flush too - ``TTree::Fill`` settles the tree's clusters there - so a tree told to
        save every ten entries closes its baskets every ten even when nothing told it when to
        flush. Zero or less leaves it to the compressed bytes whose passing asks for a save -
        ROOT's own three hundred million unless told otherwise.
        """
        store = self._store_if_writable("SetAutoSave")
        if store is not None:
            store.auto_save = int(autos)

    def GetTotBytes(self) -> int:
        """``GetTotBytes``: what the baskets of every branch on file take unpacked, keys and all."""
        return sum(int(branch.tot_bytes) for branch in self._layout())

    def GetZipBytes(self) -> int:
        """``GetZipBytes``: what the baskets of every branch on file take as they are there."""
        return sum(int(branch.zip_bytes) for branch in self._layout())

    def SetAutoFlush(self, autof: int = -30_000_000) -> None:
        """``SetAutoFlush``: how many entries make a cluster, so the tree flushes where one ends.

        A positive number is that many entries per cluster; zero or less is ROOT's own choice,
        which here means the baskets' size alone decides when one goes out.
        """
        given = int(autof)
        store = self._store_if_writable("SetAutoFlush")
        if store is not None:
            store.auto_flush = given

    def GetAutoFlush(self) -> int:
        """``GetAutoFlush``: the entries a cluster holds when positive, else the compressed bytes
        after which ROOT will choose - its default, -30000000, unless ``SetAutoFlush`` said."""
        store = self._store_if_writable("GetAutoFlush")
        if self._wrote is not None:  # written: what it flushed at, its first autoflush's own
            return int(self._wrote.auto_flush)
        if store is not None:
            return int(store.auto_flush)
        clustering = getattr(self._backing(), "clustering", None)  # a chain's trees each have one
        return AUTO_FLUSH if clustering is None else int(clustering.auto_flush)

    def GetAutoSave(self) -> int:
        """``GetAutoSave``: the entries between the tree's own saves when positive, else the
        compressed bytes whose passing asks for one - ROOT's default, -300000000.

        ``TTree::Fill`` sets it at the tree's first autoflush to the entries it flushed at, so
        a written tree answers that count where a tree only declared answers ROOT's default.
        """
        store = self._store_if_writable("GetAutoSave")
        if self._wrote is not None:
            return int(self._wrote.auto_save)
        if store is not None:
            return int(store.auto_save)
        clustering = getattr(self._backing(), "clustering", None)
        return -AUTO_SAVE if clustering is None else int(clustering.auto_save)

    def SetBit(self, bit: int, value: bool = True) -> None:
        """``SetBit``: ``kOnlyFlushAtCluster`` also tells the writer how to lay its baskets."""
        super().SetBit(bit, value)
        if int(bit) == TTree.kOnlyFlushAtCluster:
            store = self._store_if_writable("SetBit")
            if store is not None:
                store.only_at_cluster = bool(value)

    def SetIOFeatures(self, features: Any) -> None:
        """``SetIOFeatures``: the bits every basket this tree writes from now on carries.

        ROOT keeps a copy, so a set changed afterwards does not reach the tree - and only the
        branches made after this are told of it, which here is the baskets written after it:
        a basket already on file says how it was written and cannot be rewritten.
        """
        store = self._store_if_writable("SetIOFeatures")
        if store is not None:
            store.io_features = int(getattr(features, "GetFeatures", lambda: features)()) & 0xFF

    def GetIOFeatures(self) -> Any:
        """``GetIOFeatures``: a copy of the set ``SetIOFeatures`` gave, or ROOT's empty one."""
        from ..core.tiofeatures import TIOFeatures

        store = self._store_if_writable("GetIOFeatures")
        bits = int(getattr(store, "io_features", 0)) if store is not None else 0
        if store is None and self._wrote is not None:
            bits = int(getattr(self._wrote, "io_features", 0))
        return TIOFeatures(bits)

    def _store_if_writable(self, what: str) -> Any:
        """The writer this tree fills, or ``None`` for a tree read from a file."""
        store = getattr(self, "_store", None)
        return store if store is not None and not getattr(store, "closed", False) else None

    #: ``TTree::SetBranchStyle``: 1 splits objects into ``TBranchElement``s, 0 into the
    #: ``TBranchObject``s of ROOT 3.
    _branch_style = 1

    @staticmethod
    def SetBranchStyle(style: int = 1) -> None:
        TTree._branch_style = int(style)

    @staticmethod
    def GetBranchStyle() -> int:
        return TTree._branch_style

    #: ``fBranchRef``: the branch holding the table of referenced objects, made by BranchRef.
    _ref_branch: TBranchRef | None = None

    def _collection_form(self, items: Any, bufsize: Any, splitlevel: Any, name: Any) -> int | None:
        """The branches ``Branch`` makes when its first argument is a collection, or ``None``.

        ROOT's form is ``Branch(TCollection*, Int_t bufsize, Int_t splitlevel, const char *name)``,
        so this signature's own second, third and fourth arguments stand where ROOT's sizes and name
        do; the fourth is a name only when a string was given there.
        """
        if not _is_collection(items):
            return None
        top = name if isinstance(name, str) else ""
        return self._collection_branches(items, bufsize, splitlevel, top)

    def _collection_branches(
        self, items: Any, bufsize: Any, splitlevel: Any, name: str = ""
    ) -> int:
        """``TTree::Branch(TCollection*)``: one branch for each object ``items`` holds, and how
        many that was, as ROOT answers.

        The names are ROOT's own: a collection inside the collection is walked with its own name
        and an underscore, and each object it reaches is branched under what came before it - so a
        ``TList`` holding a ``TObjArray`` named ``myobjarray`` of ``one`` and ``two`` gives the
        branches ``myobjarray_one`` and ``myobjarray_two`` (``TTree.cxx``'s ``Branch``; roottest's
        ``pyz_ttree_branch``).
        """
        from ...errors import UnsupportedFeatureError
        from ..core.collections import TClonesArray

        if isinstance(items, TClonesArray):
            raise UnsupportedFeatureError(
                "TTree::Branch(TCollection*) cannot be called for a TClonesArray - ROOT refuses it "
                "in as many words - because an array of clones is branched as the array it is: "
                "give Branch a name and the array, as in Branch('tracks', &clones)"
            )
        budget = 32000 if bufsize is None else int(bufsize)
        level = 99 if splitlevel is None else int(splitlevel)
        made = 0
        for obj in items:
            made += self._collection_element(obj, budget, level, name)
        return made

    def _collection_element(self, obj: Any, bufsize: int, splitlevel: int, name: str) -> int:
        """One object of a collection a branch is being made for: a branch, or the branches of
        the collection it is."""
        if splitlevel > 1 and _splits_into_branches(obj):
            inner = f"{name}_{obj.GetName()}_" if name else f"{obj.GetName()}_"
            return self._collection_branches(obj, bufsize, splitlevel - 1, inner)
        branch = _collection_branch_name(obj, name, splitlevel)
        self.Branch(branch, obj, None, bufsize, splitlevel - 1)
        return 1

    def BranchRef(self) -> TBranchRef:
        """``BranchRef``: give the tree the branch that says which entry holds each object
        a ``TRef`` points at, and hand it back - the same one every time it is called."""
        if self._ref_branch is None:
            self._writable("BranchRef")
            self._ref_branch = TBranchRef(self)
        return self._ref_branch

    def GetBranchRef(self) -> TBranchRef | None:
        """``GetBranchRef``: the branch ``BranchRef`` made, or ``None`` if it never was."""
        return self._ref_branch

    def SetBasketSize(self, name: str, size: int = 16000) -> None:
        """A branch's basket size in ROOT; this writer sizes its own baskets."""

    def SetCacheSize(self, size: int = -1) -> int:
        """``SetCacheSize``: read this tree through a cache of ``size`` bytes; none at 0.

        ``-1`` asks for ROOT's own default, thirty megabytes. A tree being filled reads
        nothing from a file, so only the size is remembered there; on a tree that was read
        the cache is made, and told to the file - ``TFile::GetCacheRead(tree)`` answers it -
        with every branch cached until one is dropped.
        """
        given = int(size)
        if given == 0:
            self._drop_cache()
            return 0
        self._cache_size, self._cache_off = (DEFAULT_CACHE if given < 0 else given), False
        cache = self._read_cache()
        if cache is not None:
            cache.SetBufferSize(self._cache_size)
        return 0

    def GetCacheSize(self) -> int:
        """``GetCacheSize``: the size of the cache this tree reads through, 0 for none."""
        return int(self._cache_size)

    def GetReadCache(self, file: Any = None, create: Any = False) -> Any:
        """``GetReadCache``: the ``TTreeCache`` this tree's reads go through, if it has one.

        ROOT keeps a cache in the file the tree reads from, one for each tree of it, so asked
        with a file this asks that file - and ``create`` makes a cache of ROOT's default size
        when the file holds none for this tree. Asked without a file it is this tree's own
        cache, the one ``SetCacheSize`` made.
        """
        if file is None:
            return self._read_cache(create=bool(create))
        held = file.GetCacheRead(self)
        if held is None and create:
            self.SetCacheSize()
            held = file.GetCacheRead(self)
        return held if held is not None and held.GetTree() is self else None

    def PrintCacheStats(self, option: str = "") -> None:
        """``PrintCacheStats``: print statistics for the attached ``TTreeCache``, if any."""
        cache = self._read_cache(create=False)
        if cache is not None:
            cache.Print(option)

    def _cacheable(self) -> bool:
        """Whether this tree can attach a ``TTreeCache`` (backed by a file or chain)."""
        current_file = self.GetCurrentFile()
        if current_file is not None:
            return True
        return self._store is None and hasattr(self._backing(), "spans")

    def _read_cache(self, create: bool = True) -> Any:
        """The cache this tree reads through - made, if asked for, for a tree with a file.

        A chain has no one file until an entry of it is read, and its cache covers every
        tree it will read, so it is made without a file to register it with.
        """
        if self._cache is not None:
            return self._cache
        if not create or self._cache_off or not self._cacheable():
            return None
        self._cache_size = self._cache_size or DEFAULT_CACHE
        self._cache = TTreeCache(self, self._cache_size)
        return self._cache

    def _drop_cache(self) -> None:
        """Let the cache go: its wrappers off the branches, and its name out of the file."""
        cache, self._cache = self._cache, None
        self._cache_size, self._cache_off = 0, True
        if cache is None:
            return
        cache._uninstall()
        file = self.GetCurrentFile()
        if file is not None:
            file.SetCacheRead(None, self)

    def AddBranchToCache(self, name: str, subbranches: bool = False) -> int:
        """``AddBranchToCache``: cache a branch's baskets - by name, wildcard or ``"*"``.

        0 when they are cached - also for a tree with no file to cache - and -1 for a name
        it has no branch of, as ROOT answers; ``subbranches`` takes the branches under it too.
        """
        cache = self._read_cache()
        return 0 if cache is None else cache.AddBranch(str(name), bool(subbranches))

    def DropBranchFromCache(self, name: str, subbranches: bool = False) -> int:
        """``DropBranchFromCache``: read those baskets straight from the file again.

        0 when they were dropped, -1 for a tree with no cache and for a name it has no
        branch of, as ROOT answers.
        """
        cache = self._read_cache(create=False)
        return -1 if cache is None else cache.DropBranch(str(name), bool(subbranches))

    def SetCacheEntryRange(self, first: int, last: int) -> int:
        """``SetCacheEntryRange``: cache the baskets of the entries ``first`` to ``last``."""
        cache = self._read_cache()
        if cache is None:
            return -1
        cache.SetEntryRange(int(first), int(last))
        return 0

    def SetCacheLearnEntries(self, n: int) -> None:
        """``SetCacheLearnEntries``: the entries a cache watches before settling, one at least."""
        TTreeCache.SetLearnEntries(n)

    def StopCacheLearningPhase(self) -> int:
        """``StopCacheLearningPhase``: prefetch for the branches read so far, and no others."""
        cache = self._read_cache(create=False)
        if cache is None:
            return -1
        cache.StopLearningPhase()
        return 0

    def SetCircular(self, maxentries: int) -> None:
        """Keep at most ``maxentries`` entries, the newest, in memory; 0 or less keeps all."""
        self._writable("SetCircular").circular = max(int(maxentries), 0)
        self._changed()

    def OptimizeBaskets(self, maxmemory: int = 10_000_000, minComp: float = 1.1) -> None:
        """What ROOT does to basket sizes; nothing to do here."""

    def StartViewer(self, *arguments: Any) -> Any:
        """ROOT's tree viewer on this tree: the spreadsheet, and the window in a session.

        ROOT's returns void and shows a window; here the viewer is the useful thing
        to hand back — the columns, the pages, the plots and the cuts of
        :class:`~xrdroot.pyroot.TTreeViewer` — and it is shown as ROOT shows its own: a
        session that is not in batch opens the workbench window on the tree's file, and
        this returns when that window is closed, or at once when a window already open
        is being served and this one opens beside it. A batch session — a macro run by
        ``xrdroot run``, the tutorial and suite harnesses, a test — opens nothing, as
        there is no window to show one in.
        """
        from .viewer import TTreeViewer

        viewer = TTreeViewer(self, announced=False)
        viewer.Show()
        return viewer

    def Refresh(self) -> None:
        """Read the header again, for a tree another process writes; nothing to do here."""
