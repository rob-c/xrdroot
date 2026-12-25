"""Branches of objects, filled from the object a branch was given as ``TTree::Bronch`` makes them.

``T->Branch("v3", &v, 32000, 1)`` hands a tree an object, and what ROOT
makes of it depends on the object's class and the split level:

- a class of a macro's, or a GenVector four-vector, split above level 0 -
  a branch per member (:class:`~xrdroot.wbranch.Split`);
- a ``std::vector`` of four-vectors, split - a collection, a branch per
  member of every object in it (:class:`~xrdroot.wbranch.Collection`);
- a ``TLorentzVector`` - which cannot be split, as ROOT warns - whole;
- a histogram, unsplit: whole, a ``TBranchElement`` for a class that
  streams itself by its description (``TH1F``) and a ``TBranchObject`` for
  one with a streamer of its own (``TH2F``, ``TProfile``);
- a ``TClonesArray``, unsplit - a ``TBranchObject``, its objects written
  member by member when ``BypassStreamer`` asked for that.

Each kind is a :class:`Kind`: the branch it makes, what one entry of it is,
and the columns many entries make. An :class:`ObjectSlot` is the
:class:`~.store.Store` slot that reads the object at every ``Fill``.
"""

from __future__ import annotations

import contextlib
import struct
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, NamedTuple

import numpy as np

from ...errors import UnsupportedFeatureError
from ...graph import GRAPHS
from ...interp import PID_OFFSET
from ...tree import Jagged
from ...wbranch import (
    BITS_TYPE,
    MEMBER,
    NOT_A_MEMBER,
    WHOLE,
    Branch,
    Collection,
    Described,
    ElementLeaf,
    Room,
    Spec,
    Split,
    SplitClones,
    Whole,
    _collection_info,
    clones_members,
    column_keys,
    element_of,
    root_spelled,
    tref_record,
)
from ...wclasses import Layout, declared, harvested
from ...wcolumns import StreamedColumn
from ...winfo import INFOS
from ...wobjects import named, stream, stream_clones
from ...writer import Stored, WBuffer
from ...wsplit import kept
from ..core.declared import NativeObject, storage_class
from .store import OBJECT
from .stored import source_process, stored

__all__ = ["ObjectSlot", "object_slot", "row_object"]

#: GenVector's Cartesian four-vector, the one class of it this writer splits.
LORENTZ = "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >"
#: ROOT's ``TArray`` family: one count and its values, which no description splits, so a branch
#: of one is the ``TBranchObject`` ROOT makes of an unsplit ``TObject``.
TARRAYS = ("TArrayC", "TArrayS", "TArrayI", "TArrayL", "TArrayL64", "TArrayF", "TArrayD")
#: ``TObjString``: a ``TObject`` and the string it wraps, the one class here a branch of holds
#: whole - a collection of them, as ``TTree::Branch(TCollection*)`` writes, is a branch each.
OBJSTRING = "TObjString"
#: A record's byte count and version: what an object streamed by its class has in front.
RECORD_HEAD = 6


def _held(address: Any) -> Any:
    """The object a branch was given: through a pointer's cell, or the object itself.

    A second ``Branch`` of a name the tree already has binds the address the reading side
    would - :class:`~.addresses.Vector`, ``Collection`` or ``Map`` - and a branch of objects
    is read by walking the container that address wraps, one item at a time, not the address
    itself. So the container is what is kept.
    """
    if isinstance(address, NativeObject) or hasattr(type(address), "_cxx_layout_"):
        return address
    inner = getattr(address, "value", address)
    if isinstance(inner, (int, float)) and inner == 0:
        return address
    wrapped = getattr(type(inner), "wraps", "")
    return getattr(inner, wrapped) if wrapped else inner


class Kind:
    """One kind of object: the branch it makes, one entry of it, many entries' columns."""

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:  # pragma: no cover
        raise NotImplementedError

    def entry(self, obj: Any) -> Any:  # pragma: no cover - every kind has one
        raise NotImplementedError

    def columns(self, keys: list[str], entries: list[Any]) -> dict[str, Any]:
        """A column per key from entries that are each a tuple of numbers, one per key."""
        table = np.asarray(entries, dtype=np.float64).reshape(len(entries), len(keys))
        return {key: table[:, at] for at, key in enumerate(keys)}

    def written(self, keys: list[str], columns: dict[str, Any]) -> dict[str, Any]:
        """Those columns as the writer takes them, which for most kinds is as the entries
        hold them; a kind whose rows are whole objects streams them first."""
        return columns


class Macro(Kind):
    """An object of a class a macro declared, split member by member."""

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return Split(declared(storage_class(obj)), own=True, split=split, basket_size=bufsize)

    def entry(self, obj: Any) -> Any:
        fields = vars(storage_class(obj))["_cxx_layout_"][2]
        return tuple(getattr(obj, _attribute(name)) for name, *_ in fields)


def _attribute(name: str) -> str:
    """A C++ member's name as the translation made it a Python attribute."""
    from ...pycxx.symbols import member_name

    return member_name(name)


class Lorentz(Kind):
    """A GenVector ``XYZTVector``, split into its coordinates."""

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        layout = harvested(LORENTZ)
        assert layout is not None  # harvested from the 6.40 donor, see winfo
        return Split(layout, split=max(split, 1), basket_size=bufsize)

    def entry(self, obj: Any) -> Any:
        return tuple(obj._cartesian())


class Lorentzes(Kind):
    """A ``std::vector`` of ``XYZTVector``, split as a collection of their coordinates."""

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        layout = harvested(LORENTZ)
        assert layout is not None
        return Collection(layout, split=max(split, 1), basket_size=bufsize)

    def entry(self, obj: Any) -> Any:
        rows = np.asarray([vector._cartesian() for vector in obj], dtype=np.float64)
        return rows.reshape(len(rows), 4)

    def columns(self, keys: list[str], entries: list[Any]) -> dict[str, Any]:
        counts = np.asarray([len(rows) for rows in entries], dtype=np.int64)
        offsets = np.concatenate([[0], np.cumsum(counts)])
        flat = np.concatenate(entries) if entries else np.zeros((0, 4))
        columns: dict[str, Any] = {keys[0]: counts}
        for at, key in enumerate(keys[1:]):
            columns[key] = Jagged(np.ascontiguousarray(flat[:, at]), offsets)
        return columns


class Members(Kind):
    """A container of pairs, or of complexes, split as ROOT splits a collection of a class.

    ROOT gives such a branch the collection's own class name and a leaf counting its items,
    then one branch per member of the pair or complex each item is - ``first`` and
    ``second``, or ``_real`` and ``_imag`` - every leaf counted by the collection's. The
    class the items are of is described in the file, as ROOT's own dictionary describes it,
    because that is the streamer the member rows are read by.
    """

    def __init__(
        self, element: Layout, container: str, members: tuple[tuple[str, str], ...]
    ) -> None:
        self.element, self.container = element, container
        self.members = tuple(members)

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return Collection(self.element, own=True, container=self.container, split=max(split, 1),
                          basket_size=bufsize)  # fmt: skip

    def entry(self, obj: Any) -> Any:
        names = tuple(name for name, _code in self.members)
        rows = np.asarray([[getattr(one, name) for name in names] for one in obj])
        return rows.reshape(len(rows), len(names))

    def columns(self, keys: list[str], entries: list[Any]) -> dict[str, Any]:
        counts = np.asarray([len(rows) for rows in entries], dtype=np.int64)
        offsets = np.concatenate([[0], np.cumsum(counts)])
        flat = np.concatenate(entries) if entries else np.zeros((0, len(self.members)))
        columns: dict[str, Any] = {keys[0]: counts}
        for at, key in enumerate(keys[1:]):
            code = self.members[at][1]
            columns[key] = Jagged(np.ascontiguousarray(flat[:, at]).astype(code), offsets)
        return columns


class PairObject(Kind):
    """A ``std::pair`` a branch holds on its own, split into its two members as ROOT splits one.

    Measured on the 6.40 oracle, ``Branch("TestPair", &pr)`` with no leaf list is a top
    ``TBranchElement`` of ``fID`` -2 whose one leaf is typed the pair and whose own bytes are
    none, with the two members' branches under it - ``first`` and ``second``, each holding its
    own numbers. A pair a branch holds at a split level below one is another kind's, the whole
    branch :class:`PairWhole` makes.
    """

    def __init__(self, members: tuple[tuple[str, str], ...]) -> None:
        self.members = tuple(members)

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return Split(element_of(self.members), own=True, split=max(split, 1),
                     basket_size=bufsize)  # fmt: skip

    def entry(self, obj: Any) -> Any:
        return tuple(_pair_field(obj, member) for member, _code in self.members)

    def columns(self, keys: list[str], entries: list[Any]) -> dict[str, Any]:
        return {key: [entry[at] for entry in entries] for at, key in enumerate(keys)}


def _pair_field(obj: Any, member: str) -> Any:
    """Read a numbered tuple element or a named pair or complex member."""
    if isinstance(obj, tuple):
        return obj[int(member[1:])]
    if member == "_real" and hasattr(obj, "real"):
        found = obj.real
        return found() if callable(found) else found
    if member == "_imag" and hasattr(obj, "imag"):
        found = obj.imag
        return found() if callable(found) else found
    return getattr(obj, member)


def _pair_kind_for(members: tuple[tuple[str, str], ...], split: int) -> Kind | None:
    """Build a split or whole pair kind when ``members`` has both parts."""
    if len(members) != 2:
        return None
    return PairObject(members) if split >= 1 else PairWhole(members)


def _complex_kind(obj: Any, split: int) -> Kind | None:
    """The kind for a bare ``std::complex<T>`` object, or ``None``."""
    from .addresses import _complex_members

    if not str(getattr(type(obj), "__cpp_name__", "")).startswith("complex<"):
        return None
    return _pair_kind_for(_complex_members(type(obj)), split)


def _tuple_kind(spelling: str, split: int) -> Kind | None:
    """ROOT numbers tuple members from zero, including in unsplit dictionaries."""
    from ...cppstd.objects import DTYPES as CPP_DTYPES
    from ...wdeclared import parse_type

    args = parse_type(spelling).args
    names = [arg.text() for arg in args]
    if not names or any(name not in CPP_DTYPES or name == "long double" for name in names):
        return None
    members = tuple((f"_{i}", np.dtype(CPP_DTYPES[name]).char) for i, name in enumerate(names))
    return PairObject(members) if split > 0 else PairWhole(members)


def _pair_kind(address: Any, obj: Any, split: int) -> Kind | None:
    """The kind of a ``std::pair`` or ``std::complex`` the address names."""
    from ...cppstd.objects import Pair as APair

    if (complex_found := _complex_kind(obj, split)) is not None:
        return complex_found
    spelled = str(getattr(address, "ctype", "") or "").replace("std::", "")
    if isinstance(obj, tuple) and spelled.startswith("tuple<"):
        return _tuple_kind(spelled, split)
    if not isinstance(obj, APair):
        return None
    return _typed_pair(spelled, obj, split)


def _typed_pair(spelled: str, obj: Any, split: int) -> Kind | None:
    from .addresses import Member, _pair_members

    members = _pair_members(spelled.replace("*", "").strip())
    if not members:
        found = tuple((name, Member(obj, name).dtype) for name in ("first", "second"))
        members = tuple((name, dtype.char) for name, dtype in found if dtype is not None)
    return _pair_kind_for(members, split)


def _membered(obj: Any) -> Members | None:
    """The kind of a container whose items are rows of two numbers, if this is one.

    A ``std::map``'s items are pairs of its key and value; a sequence of ``std::complex``
    holds the two numbers its streamer writes one as. Both are members a split collection
    lays out a row per item for, which is what :class:`Members` builds; a map of anything
    but numbers, and a container of anything but complexes, answer ``None`` - the one a
    branch holds as the objects its values are, the other the plain column it always was.
    A ``std::vector`` of pairs is deliberately not one: its whole-object column is what
    this writer has written since it learned pairs, and nothing pins its branch structure
    to ROOT's split one.
    """
    from ...cppstd.containers import is_map

    if is_map(obj):
        key, value = obj.kinds
        names = ("first", "second")
        kinds = (key, value)
    else:
        element = getattr(type(obj), "element", None)
        if element is None or not str(getattr(element, "__cpp_name__", "")).startswith("complex<"):
            return None
        # ``complex_type`` sets ``part`` on every class it makes, so the two members are
        # the width it names.
        names = ("_real", "_imag")
        kinds = (element.part, element.part)
    try:
        members = tuple((name, _kind_code(kind)) for name, kind in zip(names, kinds, strict=True))
    except (KeyError, TypeError):
        return None  # a map of objects: the column its values stream is another arm's
    return Members(element_of(members), _spaced(str(obj.__cpp_name__)), members)


def _kind_code(kind: Any) -> str:
    """The :mod:`array` type one member's kind is: a NumPy dtype, which every number a map
    or a complex holds arrives as - ROOT's typedefs included. A class is a map of objects,
    whose column is another arm's, and the caller is told so."""
    if isinstance(kind, np.dtype):
        from .tree import PLATFORM

        return str(PLATFORM.get(kind.char, kind.char))
    raise KeyError(str(getattr(kind, "__cpp_name__", "")))  # the caller takes it to its own arm


def _spaced(cpp_name: str) -> str:
    """ROOT's spacing of a container's own name: a closing ``>`` spaced from one before it."""
    return cpp_name[:-1] + " >" if cpp_name.endswith(">>") else cpp_name


class WholeKind(Kind):
    """Objects streamed whole, one entry the bytes of one."""

    def columns(self, keys: list[str], entries: list[Any]) -> dict[str, Any]:
        return {keys[0]: list(entries)}


class PairWhole(WholeKind):
    """A ``std::pair`` a branch holds at a split level below one: the whole branch ROOT writes
    there - measured on the 6.40 oracle, ``Branch("TestPairNS", &pr, 32000, 0)`` is one
    ``TBranchElement`` of ``fID`` -1 with a single leaf typed the pair, each entry the pair
    streamed by its description, the same record a member of a map that is one writes.
    """

    def __init__(self, members: tuple[tuple[str, str], ...]) -> None:
        from ...wdeclared import Catalogue

        self.members = tuple(members)
        self.layout = element_of(self.members)
        self.catalogue = Catalogue({})
        self.catalogue.asked.setdefault(self.layout.name)
        self.catalogue.infos[self.layout.name] = (
            self.layout.checksum,
            self.layout.version,
            self.layout.elements(),
        )

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        from ...wbranch import DeclaredWhole, Described
        from ...wsplit import BRANCH_ANY

        with contextlib.suppress(Exception):
            self.entry(obj)  # warmed: what a write reaches is what the file has to describe
        described = tuple(Described(name, info[1], info[0], info[2])
                          for name, info in self.catalogue.entries().items())  # fmt: skip
        # ``kBranchAny``, never ``kBranchObject``: a pair is no ``TObject``, and ROOT's own
        # branch of one carries exactly that bit - casting the pair to a ``TObject`` for the
        # pointer map, as ``kBranchObject`` makes it, is a crash in ROOT's own reader.
        return DeclaredWhole(self.layout.name, self.layout.checksum, self.layout.version,
                             described, split=0, basket_size=bufsize, flags=BRANCH_ANY)  # fmt: skip

    def entry(self, obj: Any) -> bytes:
        from ...wdobjects import _Writer

        buf = WBuffer()
        # The members with no record round them, as one entry of an unsplit branch of a class
        # holds them: the record belongs to a value inside a container, not to a branch.
        _Writer(buf, self.catalogue).members(
            self.layout.name, {name: _pair_field(obj, name) for name, _code in self.members}
        )
        return bytes(buf.data)


class MacroWhole(WholeKind):
    """An object of a class a macro declared that this writer does not split - one given split
    level 0, or with bases, strings, containers or objects among its members - streamed whole
    each entry by its class's description, as ROOT streams an object it does not split."""

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        from ...wbranch import DeclaredWhole, Described
        from ...wdobjects import write_members
        from ...wsplit import BRANCH_ANY
        from ..core.declared import payload_of

        made = payload_of(obj)
        assert made is not None  # a macro's class is what made this kind
        catalogue = made.catalogue
        # One entry written aside, and every class reached described: what the file must say.
        # The object a branch is given is not always whole yet - a pointer it promises is
        # never null set only before the first Fill - so what it cannot write yet is left.
        with contextlib.suppress(Exception):
            write_members(WBuffer(), made.instance, catalogue)
        for name in list(catalogue.declarations):
            catalogue.info(name)
        _describe_pointed_at(catalogue)
        checksum, version, _elements = catalogue.info(made.classname)
        described = tuple(Described(name, info[1], info[0], info[2])
                          for name, info in catalogue.entries().items())  # fmt: skip
        own, _sum = catalogue.version_of(made.classname)
        # ``kBranchObject`` only for a class that derives from ``TObject`` - measured on the
        # 6.40 oracle, whose own whole branch of a plain class carries ``kBranchAny``
        # (``TBranchElement::Init`` asks ``CanSelfReference`` of the class and sets the bit by
        # ``IsTObject()``), where this kit's whole-object default is ``kBranchObject`` for every
        # class - and casting a plain class to a ``TObject*`` for the pointer map, as that bit
        # makes ROOT's own reader do, is a crash.
        flags = None if catalogue.tobject(made.classname) else BRANCH_ANY
        return DeclaredWhole(made.classname, checksum, version if own else -1, described,
                             tuple(catalogue.used), split=0, basket_size=bufsize,
                             flags=flags)  # fmt: skip

    def entry(self, obj: Any) -> bytes:
        from ...wdobjects import write_members
        from ..core.declared import payload_of

        made = payload_of(obj)
        assert made is not None
        buf = WBuffer()
        buf.backrefs = True  # an entry names each class once
        write_members(buf, made.instance, made.catalogue)
        return buf.entry()


class MacroSplit(Kind):
    """An object of a class a macro declared, split as ROOT splits one whatever it holds - bases,
    strings, objects and ``TClonesArray`` members - each entry the object as plain data, and every
    column's value taken out of that by :class:`~xrdroot.wsplit.SplitDeclared`."""

    def __init__(self, split: Any) -> None:
        self._split = split
        #: For each entry filled, which objects of each collection were built again in a slot
        #: that held one - by the branch of their ``fBits`` - which a file does not keep.
        self.placed: list[dict[str, list[bool]]] = []

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return self._split  # type: ignore[no-any-return]

    def roomed(self, rooms: dict[str, Room]) -> None:
        """Give each branch the room of the one of its name that it is a copy of."""
        self._split = replace(self._split, rooms=rooms)

    def instance(self, obj: Any, writer: Any = None) -> Any:
        """``obj`` as the plain data its columns are taken out of."""
        from ..core.declared import payload_of

        payload = payload_of(obj, writer)
        assert payload is not None  # a macro's class is what made this kind
        return payload.instance

    def untouched(self, made: Callable[[], Any]) -> dict[str, Any]:
        """What each branch filled with a base or an object whole holds of the object ``made``
        makes, one nothing was read into."""
        return self._split.whole(self.instance(made(), NOWHERE))  # type: ignore[no-any-return]

    def without(self, off: set[str]) -> None:
        """Leave out the branches named ``off``, as a clone of a tree with them off does."""
        self._split = replace(self._split, nodes=kept(self._split.nodes, off))

    def entry(self, obj: Any) -> Any:
        made = self.instance(obj)
        self.placed.append(
            {
                name: [bool(item.__dict__.get("_placed")) for item in _live(obj, path)]
                for name, path in self._split.placed_bits()
            }
        )
        return self._split.taken(made)

    def columns(self, keys: list[str], entries: list[Any]) -> dict[str, Any]:
        """A column per key: each entry's value for it, as its column packs them."""
        return {key: [entry[at] for entry in entries] for at, key in enumerate(keys)}

    def shown(self, branch: str, entry: int, value: Any) -> Any:
        """What ``TTree::Show`` of the tree being filled prints for ``branch``: the bits the
        file holds, as the objects being filled carry them - which ROOT reads the entry back
        into - so an object built again in a slot of its collection is not on the heap."""
        placed = self.placed[entry].get(branch) if 0 <= entry < len(self.placed) else None
        if not placed:
            return value
        bits = np.asarray(value).reshape(-1)
        # The bit is cleared by an exclusive or: ``~ON_HEAP`` is negative, which a uint32 refuses.
        return np.where(placed[: len(bits)], bits ^ (bits & ON_HEAP), bits)


#: ``TObject::kIsOnHeap``.
ON_HEAP = 0x01000000


def _live(obj: Any, path: tuple[str, ...]) -> list[Any]:
    """The objects ``path`` leads to through a live object: a member by its attribute, a base
    as the object itself, and :data:`~xrdroot.wsplit.EACH` into every object of a collection."""
    from ...wsplit import EACH

    found = [obj]
    for step in path:
        if step == EACH:
            found = [item for held in found for item in list(held)[: held.GetEntriesFast()]]
        else:
            found = [getattr(held, _attribute(step), held) for held in found]
    return found


class _Nowhere:
    """What an object is written into only to learn how its class streams: no file, so none of
    its references' processes is given a record."""

    def process_index(self, uuid: str, unique: int = 0) -> int:
        return 0


NOWHERE = _Nowhere()


def _split_macro(name: str, obj: Any, split: int, bufsize: int | None) -> MacroSplit | None:
    """The kind splitting an object of a macro's class as ROOT does, or ``None`` for one holding
    something this writer does not split - which is then written whole, as it always was."""
    from ...wbranch import Described
    from ...wdobjects import write_members
    from ...wsplit import SplitDeclared, unrolled
    from ..core.declared import payload_of

    made = payload_of(obj, NOWHERE)
    assert made is not None  # a macro's class is what made this kind
    catalogue = made.catalogue
    with contextlib.suppress(Exception):  # every class one entry reaches, described
        write_members(WBuffer(), made.instance, catalogue)
    try:
        nodes = unrolled(catalogue, made.instance, name, split)
    except UnsupportedFeatureError:
        return None
    _describe_pointed_at(catalogue)
    checksum, version, _elements = catalogue.info(made.classname)
    own, _sum = catalogue.version_of(made.classname)
    described = tuple(Described(name, info[1], info[0], info[2])
                      for name, info in catalogue.entries().items())  # fmt: skip
    return MacroSplit(SplitDeclared(
        made.classname, checksum, version if own else -1, nodes, catalogue, described,
        tuple(catalogue.used), process_index, split=split, basket_size=bufsize,
    ))  # fmt: skip


def process_index(unique: int) -> int:
    """The index the file being written gives the process that numbered the object ``unique``
    identifies - what ``TBufferFile::WriteProcessID`` answers - or 0 with no file to ask."""
    from ..core.directories import current_file
    from ..core.references import TProcessID

    file = current_file()
    process = TProcessID.GetProcessWithUID(unique)
    return 0 if file is None else int(file.WriteProcessID(process))


def _describe_pointed_at(catalogue: Any) -> None:
    """Describe every class the program declares that derives from one described already.

    A pointer member's class is only known when an entry holds one - ``BaseABC *fABC`` may
    point at a ``Derived`` - and ROOT's streamer record names every class it wrote, so a file
    that left the derived class out cannot be laid out by a reader.
    """
    from ...pycxx.runtime.namespace import DECLARED
    from ..core.declared import declaration_of, declared_class

    described = set(catalogue.declarations)
    growing = True
    while growing:
        growing = False
        for name, cls in list(DECLARED.items()):
            if name in described or not declared_class(cls):
                continue
            bases = {base.split("::")[-1] for base in declaration_of(cls, name).bases}
            if bases & described:
                described.add(name)
                _merged_pointed_at(catalogue, described, cls)
                catalogue.info(name)
                growing = True


def _merged_pointed_at(catalogue: Any, described: set[str], cls: Any) -> None:
    """The derived class's own dependencies, as its own catalogue gathered them.

    The class reached from below - a ``ClassC`` whose base is described - reaches members
    the walk to it never saw, and a description of it without those would refuse at the
    very member it is describing.
    """
    from ..core.declared import catalogue_of

    for other, declaration in catalogue_of(cls).declarations.items():
        described.add(other)
        catalogue.declarations.setdefault(other, declaration)


def _splittable(obj: Any, split: int) -> bool:
    """Can :class:`Macro` split an object of a macro's class: a class of numbers alone, standing
    on no base, at a split level above 0? Anything else - a ``TString``, a class a member is of,
    a container - is :class:`MacroSplit`'s, which holds what it cannot write as a branch of a
    member's own the way ROOT does, where this class's ``_basic`` would have crashed."""
    if split < 1:
        return False
    try:
        layout = declared(storage_class(obj))
    except UnsupportedFeatureError:
        return False
    if layout.bases:  # a base is a branch of its own, which :class:`MacroSplit` makes
        return False
    from ...wsplit import _number

    return all(_number(member.stype) for member in layout.members)


class Vector3(WholeKind):
    """A physics vector streams its coordinates in a single basket."""

    classname = "TVector3"

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        if split > 0:
            print(
                f"Warning in <TTree::Bronch>: {self.classname} cannot be split, resetting "
                "splitlevel to 0",
                file=sys.stderr,
            )
        return Whole(self.classname, custom=True, split=0, basket_size=bufsize)

    def _members(self, obj: Any) -> dict[str, Any]:
        return {"fX": obj.X(), "fY": obj.Y(), "fZ": obj.Z()}

    def entry(self, obj: Any) -> bytes:
        buf = WBuffer()
        stream(buf, self.classname, self._members(obj).__getitem__)
        return bytes(buf.data)


class Lorentz4(Vector3):
    """A four-vector stores its spatial part as a nested TVector3."""

    classname = "TLorentzVector"

    def _members(self, obj: Any) -> dict[str, Any]:
        return {"fP": super()._members(obj.Vect()).__getitem__, "fE": obj.E()}


class ArrayWhole(WholeKind):
    """A ``TArrayD`` and its kin, unsplit: the array whole, as the file's own layout writes it.

    ``TTree::Branch("arrD", &arrD)`` with no leaf list gives ROOT a ``TBranchElement`` whose
    element is the whole array - ``fType`` -1, one ``TLeafElement``, and no class name in front
    of an entry - which is what the 6.40 oracle writes for ``arrD``: the ``TArray`` base's
    count word and then the values, sixty bytes an entry for seven doubles. ``TArrayD::Streamer``
    writes exactly those two things and no record round them, so that is the entry, and the
    6.40 oracle reads a branch this writer makes as the array it was filled with.
    """

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return Whole(obj.ClassName(), split=0, basket_size=bufsize)

    def entry(self, obj: Any) -> bytes:
        from ...wdeclared import Catalogue
        from ...wdobjects import ARRAY_STREAMS, _Writer

        classname = obj.ClassName()
        catalogue = Catalogue({})
        buf = WBuffer()
        _Writer(buf, catalogue)._root_array(classname, ARRAY_STREAMS[classname], obj)
        return bytes(buf.data)


class Clones(WholeKind):
    """A ``TClonesArray``, unsplit: its objects whole, or member by member when bypassing."""

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return Whole("TClonesArray", object=True, holds=(obj._class,), split=0, basket_size=bufsize)

    def entry(self, obj: Any) -> bytes:
        getters = [_members_of(item) for item in obj]
        return named("TClonesArray", stream_clones(obj._class, getters, obj._bypass))


class SplitArray(Kind):
    """A ``TClonesArray`` split: how many objects each entry holds, and a row per member."""

    def __init__(self, element: str | Layout) -> None:
        self.element = element
        self.members = clones_members(element)

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return SplitClones(self.element, split=split, basket_size=bufsize)

    def entry(self, obj: Any) -> Any:
        return [tuple(_member(item, m.name) for m in self.members) for item in obj]

    def columns(self, keys: list[str], entries: list[Any]) -> dict[str, Any]:
        counts = np.asarray([len(rows) for rows in entries], dtype=np.int64)
        offsets = np.concatenate([[0], np.cumsum(counts)])
        columns: dict[str, Any] = {keys[0]: counts}
        for at, (key, member) in enumerate(zip(keys[1:], self.members, strict=True)):
            columns[key] = self._member_column(member, at, entries, offsets)
        return columns

    def _member_column(self, member: Any, at: int, entries: list[Any], offsets: Any) -> Any:
        """One member's rows as the column its branch fills - a referenced object's ``fBits``
        as the word with the process's index after it, which the identifier beside it names."""
        rows = [[values[at] for values in entry] for entry in entries]
        if member.stype != BITS_TYPE:
            return _column_of(member, rows, offsets)
        return _bits_rows(rows, _uid_rows(entries, self.members))

    def written(self, keys: list[str], columns: dict[str, Any]) -> dict[str, Any]:
        """A member that is one whole object of its own arrives as that object's record.

        ROOT writes such a row as the object's own record - its version and its members -
        which no column packs as a number: each row becomes the bytes its class's streamer
        made of one object, and the whole entry's objects are written one after the other,
        as many as the entry's count says.
        """
        for key, member in zip(keys[1:], self.members, strict=True):
            if member.stype != OBJECT_TYPE:
                continue
            columns[key] = [_objects(member, rows) for rows in columns[key]]
        return columns


def _objects(member: Any, rows: list[Any]) -> bytes:
    """One entry's whole objects of a member, each as the record its class streams.

    A reference the writer holds is ``TRef::Streamer``'s to make, and the file has to hold
    the ``ProcessID`` record its ``fPID`` names first. A row a clone copied is the source
    file's own bytes, which come back as that file described them, index included.
    """
    if member.typename == "TVector3":
        vector = Vector3()
        return b"".join(_spatial_record(vector, row) for row in rows)
    if member.typename != "TRef":
        clones = member.owner
        raise UnsupportedFeatureError(
            f"{clones} holds {member.name}, a whole {member.typename} of its own, and this "
            f"writer streams no {member.typename} into a tree entry yet; write that member "
            f"as a number instead, or leave the branch out"
        )
    if rows and isinstance(rows[0], dict):  # a clone's rows: the source file described them
        return b"".join(_described_record(ref) for ref in rows)
    _named_processes(rows)
    return b"".join(tref_record(ref) for ref in rows)


def _spatial_record(vector: Vector3, value: Any) -> bytes:
    """A clone can supply the source record directly in place of a TVector3."""
    if not isinstance(value, dict):
        return vector.entry(value)
    buf = WBuffer()
    stream(buf, vector.classname, value.__getitem__)
    return bytes(buf.data)


def _described_record(ref: dict[str, Any]) -> bytes:
    """A reference as the source file described it, written back as that same record: a clone
    copies the entry's bytes, so nothing of it may change but the index of its process."""
    from ...wbranch import _ref_record

    return _ref_record(ref)


def _named_processes(rows: list[Any]) -> None:
    """The file being written given a record for each process these references name.

    A reference's record holds the index of its process among the file's ``ProcessID``
    records, not the process's name, so the records have to be there for a reader to
    resolve one - ROOT writes them as its ``TRef::Streamer`` meets the process, through
    ``TFile::WriteProcessID``. Every other path to a ``TRef`` goes through the writer's
    own record of it, which writes the record; a collection in a tree does not. The index
    is left on the process for the references' own records, which are written next.
    """
    from ..core.directories import current_file

    file = current_file()
    for ref in rows if file is not None else ():
        process = getattr(ref, "_pid", None)
        index = int(file.WriteProcessID(process))
        if process is not None and index >= 0:
            process._file_index = index


def _carried_processes(
    keys: list[str], members: list[Any], columns: dict[str, Any], source: Any
) -> None:
    """The file being written given a record for each process a copied reference names, and
    each reference's own record naming the index that file gave it.

    A clone copies a ``TRef``'s bytes as its source file wrote them, so the ``fPID`` in one
    is the index of a ``ProcessID`` record of *that* file, which the new file need not have
    at all - and then a reader finds neither the object a reference names nor the process to
    look it up in, though the entry beside it holds the object (roottest/root/io/tree/test-rc).
    The index is rewritten because a file numbers its ``ProcessID`` records as it writes them.
    """
    from ..core.directories import current_file

    file = current_file()
    for key, member in zip(keys, members, strict=True):
        if member.stype == OBJECT_TYPE:
            columns[key] = [
                [_renumbered(ref, source, file) for ref in refs] for refs in columns[key]
            ]


def _renumbered(ref: dict[str, Any], source: Any, file: Any) -> dict[str, Any]:
    """A reference read out of its file, naming the index the file being written gives the
    process it named - the index it had when nothing here can say what that process was, or
    when nothing is being written at all."""
    process = source_process(source, ref["fPID"])
    index = -1 if process is None or file is None else int(file.WriteProcessID(process))
    return ref if index < 0 else {**ref, "fPID": index}


def _jagged(rows: list[list[Any]], offsets: Any) -> Jagged:
    """Rows of numbers, one per entry, as one column."""
    return Jagged(np.asarray([value for row in rows for value in row], dtype=np.float64), offsets)


def _column_of(member: Any, rows: list[list[Any]], offsets: Any) -> Any:
    """One member's rows as the column its branch fills.

    A fixed array of numbers - ``Int_t fMother[2]`` - contributes that many numbers to every
    object's row, so the column's offsets count values rather than objects: its leaf's
    ``fLen`` is what says how many of them one object took. A ``TString`` or a whole object
    keeps its rows as they are, for the writer that streams each of them.
    """
    if member.length > 1:
        return _jagged([[value for row in values for value in row] for values in rows],
                       offsets * member.length)  # fmt: skip
    if member.stype in KEPT_ROWS:
        return rows
    return _jagged(rows, offsets)


#: ``fStreamerType`` of a ``TString`` member, whose rows are lists of strings.
TSTRING = 65
#: ``fStreamerType`` (``kObject``) of a member that is a whole object of its own for every
#: object of the collection - ``TRef`` in ``roottest``'s ``tref_test_pid`` - whose rows are
#: that object, streamed by its class rather than packed as a number.
OBJECT_TYPE = 61
#: The member types whose rows are not numbers: they go to the writer as the objects or the
#: strings they are, one list per entry, for a column that streams each of them.
KEPT_ROWS = (TSTRING, OBJECT_TYPE)
#: ``TObject::kIsOnHeap | kNotDeleted``, which a split ``TClonesArray`` leaves out of ``fBits``.
HEAP_BITS = 0x03000000
#: ``TObject::kIsReferenced``: an object a ``TRef`` names, whose split ``fBits`` word the file
#: follows with the index of the process that numbered it.
REFERENCED = 1 << 4


def _uid_rows(entries: list[Any], members: Any) -> list[list[Any]]:
    """Each object's identifier, whose byte names the process that numbered it: ``TObject``'s
    ``fUniqueID`` stands beside its ``fBits`` in every member walk that reaches the one."""
    uid_at = next(at for at, each in enumerate(members) if each.name == "fUniqueID")
    return [[values[uid_at] for values in entry] for entry in entries]


def _bits_rows(rows: list[list[Any]], uniques: list[list[Any]]) -> list[list[bytes]]:
    """A split ``fBits`` column's rows as ``TStreamerInfo`` streams them: the word the object
    holds, and - when a reference names the object - the index of the process that numbered it
    after the word, which the ``kBits`` read takes back off the file (roottest's ``create-r``).

    The identifier names the process because that is what numbers an object: a live fill's
    objects carry the number alone, and a clone's read of them carries the process's byte on
    it, which is the word ``TProcessID::GetProcessWithUID`` answers either way.
    """
    return [
        [
            _bits_word(int(word) & ~HEAP_BITS, int(unique))
            for word, unique in zip(row, uniques_row, strict=True)
        ]
        for row, uniques_row in zip(rows, uniques, strict=True)
    ]


def _bits_word(bits: int, unique: int) -> bytes:
    """One object's ``fBits`` as the file holds it: the word, and the process's index when a
    reference names the object - ``TStreamerInfoActions``' ``BitsMarker`` write.

    The identifier says which: a clone's read of one carries the process's byte - the index
    of the record the source file gave the process, plus ``PID_OFFSET``, the same byte the
    writer folds back into the word it stores - so the byte minus the offset is the index the
    new file has to hold that record at, which :func:`_carried_records` writes before any of
    this. A live fill's objects carry no byte: the session numbered them, and the file being
    written numbers that session's process itself.
    """
    if not bits & REFERENCED:
        return struct.pack(">I", bits)
    byte = int(unique) >> 24
    if byte:
        return struct.pack(">IH", bits, byte - PID_OFFSET)
    return struct.pack(">IH", bits, process_index(unique))


def _member(obj: Any, name: str) -> Any:
    """One member of an object a ``TClonesArray`` holds, by ROOT's name for it."""
    if name == "fUniqueID":
        return int(obj.GetUniqueID())
    if name == "fBits":
        return int(obj._bitword()) & ~HEAP_BITS
    from ..core.vectors import TLorentzVector, TVector3

    getters = VECTOR_GETTERS if isinstance(obj, (TLorentzVector, TVector3)) else GETTERS
    getter = getattr(obj, getters.get(name, ""), None)
    return getter() if callable(getter) else _members_of(obj)(name)


#: The members ROOT's own classes hand back through a method rather than keep as attributes.
GETTERS = {"fName": "GetName", "fTitle": "GetTitle", "fString": "GetName"}
#: A user class can have both a field fX and an unrelated method X.
VECTOR_GETTERS = {
    "fP": "Vect",
    "fE": "E",
    "fX": "X",
    "fY": "Y",
    "fZ": "Z",
}


def _members_of(obj: Any) -> Any:
    """How a drawing object's members are read: its own table of them, by ROOT's names."""
    members = getattr(obj, "members", None)
    return members.__getitem__ if members is not None else (lambda name: getattr(obj, name))


def _kind(obj: Any, split: int = 0) -> Kind | None:
    """The kind of object this is, if it is one a branch of objects can hold."""
    from ..core.collections import TClonesArray
    from ..core.genvector import LorentzVector
    from ..core.vectors import TLorentzVector, TVector3

    if hasattr(storage_class(obj), "_cxx_layout_"):
        return Macro()
    if isinstance(obj, LorentzVector) and obj.SYSTEM == "PxPyPzE4D":
        return Lorentz()
    if isinstance(obj, TLorentzVector):
        return Lorentz4()
    if isinstance(obj, TVector3):
        return Vector3()
    if isinstance(obj, TClonesArray):
        return Clones() if split < 1 else SplitArray(_element(obj._class))
    return _container_kind(obj, split)


def _container_kind(obj: Any, split: int) -> Kind | None:
    membered = _membered(obj)
    if membered is not None:
        # A container of pairs or of complexes splits at a level above 0 and is written
        # whole below it, as ROOT writes it: the whole column is the leaf the address's
        # members make, which is what ``TTree::Branch`` falls back to here.
        return membered if split >= 1 else None
    return _held_kind(obj)


def _element(classname: str) -> str | Layout:
    """What a ``TClonesArray``'s objects are, as one of ROOT's classes or as a macro's own.

    The array names its class as a string, which describes nothing when the class is
    one a macro declared: it is written by the description its translation carries
    (``_cxx_layout_``), and so is a split array of it - ROOT splits such an array the
    same way, the class description travelling with the file rather than ROOT's own
    catalogue. ``roottest``'s ``io/references/lotsRef`` holds a ``TClonesArray`` of a
    macro's ``A`` at split level 3 for exactly that.
    """
    from ..core.declared import find_class

    if classname in ("TLorentzVector", "TVector3"):
        from ..core.messages import Warning

        Warning(
            "TTree::Bronch", "Using split mode on a class: %s with a custom Streamer", classname
        )
    own = None if classname in INFOS else find_class(classname)
    return classname if own is None else declared(own)


def _held_kind(obj: Any) -> Kind | None:
    """The kind of a container object, which says its class by what it holds rather than by
    what it is: a histogram of the file, four-vectors, a collection of collections, or a
    collection of the objects of a class a program declared."""
    if _tarray(obj):
        return ArrayWhole()
    if _of_lorentz(obj):
        return Lorentzes()
    nested = _nested(obj)
    if nested is not None:
        return _nested_writer(nested)
    return _declared_collection(obj)


def _tarray(obj: Any) -> bool:
    """Is this one of ROOT's own ``TArray`` objects, which a branch holds whole?"""
    name = obj.ClassName() if hasattr(obj, "ClassName") else ""
    return str(name) in TARRAYS


def _of_lorentz(obj: Any) -> bool:
    """Is this a ``std::vector`` of GenVector's Cartesian four-vectors?"""
    kind = str(getattr(obj, "value_type", ""))
    return hasattr(obj, "push_back") and ("XYZTVector" in kind or "PxPyPzE4D" in kind)


def _nested(obj: Any) -> str | None:
    """The ROOT spelling of the class of a collection of collections, if this is one.

    One branch here counts one level of elements, so a collection whose elements count
    their own values cannot be laid out as rows: ROOT writes such a collection whole, as
    the container its streamer describes, and that is what :class:`Nested` does - under
    the collection's own name, a ``list<vector<double>>`` as ``list<vector<double> >``.
    Only a collection of collections is one - ROOT splits a ``vector`` of a class of its
    own, such as ``std::pair``, into a branch per member, which this writer refuses for
    want of a count no writer here makes.

    A collection of containers whose items are classes - a ``vector`` of a
    ``vector<TH1F>``, of maps - is the rows the leaf branch lays out instead, so it is
    not claimed here: only a collection of containers of values, which no row holds,
    is this kind's.
    """
    from ...cppstd.containers import element_spelling
    from ...wcolumns import nested_members

    kind = str(getattr(obj, "value_type", ""))
    if not hasattr(obj, "push_back") or element_spelling(kind) is None:
        return None
    # Only the innermost vector says whether its elements have their own columns.
    while kind.startswith("vector<vector<"):
        kind = kind[7:-1].strip()
    return root_spelled(str(obj.__cpp_name__)) if nested_members(kind) is None else None


def _nested_writer(name: str) -> Kind:
    """A vector of vectors needs the dictionary of its innermost records."""
    from ..core.declared import find_class

    item = name
    while item.startswith("vector<") and item.endswith(">"):
        item = item[7:-1].strip()
    cls = find_class(item)
    if cls is not None and name.startswith("vector<vector<"):
        return DeclaredRecords(name, cls)
    return Nested(name)


class Nested(WholeKind):
    """A collection of containers, written whole each entry as its class streams it.

    ROOT gives such a branch the collection's own class name - ``vector<vector<double> >``,
    ``list<vector<double> >`` - and one leaf, its basket holding every entry's count and
    inner counts, which no split branch of this writer expresses: a branch of a collection
    splits it into a count and a row per member of each element, and an element here has
    no members.
    """

    def __init__(self, classname: str) -> None:
        self.classname = classname

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        return WholeCollection(self.classname, split=0, basket_size=bufsize)

    def entry(self, obj: Any) -> bytes:
        from ...wdeclared import Catalogue
        from ...wdobjects import write_value

        buf = WBuffer()
        write_value(buf, self.classname, [list(inner) for inner in obj], Catalogue({}))
        return bytes(buf.data)


@dataclass(frozen=True)
class WholeCollection(Spec):
    """A collection of containers, which ROOT lays out whole: one entry the collection as its
    own streamer writes it, since a nested count is no shape a split branch holds.

    The spec sits beside the kind that makes it rather than with the other specs of
    :mod:`~xrdroot.wbranch`: only a branch given an object holds a collection of
    collections, and only this module's :class:`Nested` builds one.
    """

    classname: str

    def build(self, name: str, basket_size: int) -> Branch:
        column = StreamedColumn(name, self._size(basket_size))
        # There are no split child branches for TBranchElement to initialise.
        info = _collection_info(self.classname, "", MEMBER)
        leaf = ElementLeaf(name, name, 0, WHOLE, NOT_A_MEMBER)
        return Branch(name, name, self.split, column, [leaf], info)


class DeclaredRecords(WholeKind):
    """A container of the objects of a class a program declared, each entry written whole
    as ROOT writes a collection of them.

    ROOT writes a collection of objects member by member - the class's version and checksum
    once, then every object's first member, second member and so on - or, for a collection
    of pointers, each object naming the class it is, a null pointer a zero: both are the
    shapes a reader of a container of a described class takes, and the same whole shape
    whatever the branch's split level, which is the freedom this writer's unsplit containers
    keep. The file describes the class by its declaration, and every class that derives
    from one described - a pointer in the collection may hold an object of a derived class.
    """

    def __init__(self, spelled: str, cls: type) -> None:
        from ..core.declared import catalogue_of

        self.spelled = spelled
        #: The class of the objects the container holds, and the one catalogue every item is
        #: written by, whatever each item's own class is.
        self.cls = cls
        self.catalogue = catalogue_of(cls)

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        described, used = self._described(obj)
        return DescribedCollection(self.spelled, described, used, split=0, basket_size=bufsize)

    def _described(self, obj: Any) -> tuple[tuple[Described, ...], tuple[str, ...]]:
        """Every class the file has to describe for the branch to be read, and the classes
        of ROOT's own among them. One entry written aside first reaches what only the values
        reach - a member of one of ROOT's classes - the way a whole-object branch's does."""
        with contextlib.suppress(Exception):
            self.entry(obj)
        for name in list(self.catalogue.declarations):
            self.catalogue.info(name)
        _describe_pointed_at(self.catalogue)
        described = tuple(
            Described(name, info[1], info[0], info[2])
            for name, info in self.catalogue.entries().items()
        )
        return described, tuple(self.catalogue.used)

    def entry(self, obj: Any) -> bytes:
        from ...wdobjects import write_value

        buf = WBuffer()
        write_value(buf, self.spelled, self._rows(obj), self.catalogue)
        return bytes(buf.data)

    def _rows(self, obj: Any) -> list[Any]:
        """The container's items as plain data: each the instance its own class declares -
        a derived item under its own name - and a null pointer the nothing it is."""
        from ..core.declared import declaration_of, instance_of, plain_value

        if self.spelled.startswith("vector<vector<"):
            return list(plain_value(obj, self.spelled, self.catalogue))
        rows: list[Any] = []
        for item in obj:
            if item is None:
                rows.append(None)
                continue
            rows.append(instance_of(item, declaration_of(type(item)).name, self.catalogue))
        return rows


@dataclass(frozen=True)
class DescribedCollection(Spec):
    """A container of the objects of a class a program declared, written whole: one entry
    the collection as its own streamer writes it, with the classes the file has to describe
    for a reader to lay the objects out again.

    The spec sits beside the kind that makes it rather than with the other specs of
    :mod:`~xrdroot.wbranch`, as :class:`WholeCollection` does: only a branch given a
    container of a macro's classes builds one, which is this module's
    :class:`DeclaredRecords`.
    """

    classname: str
    described: tuple[Described, ...] = ()
    used: tuple[str, ...] = ()

    def build(self, name: str, basket_size: int) -> Branch:
        column = StreamedColumn(name, self._size(basket_size))
        info = _collection_info(self.classname, "", MEMBER)
        leaf = ElementLeaf(name, name, 0, WHOLE, NOT_A_MEMBER)
        return Branch(name, name, self.split, column, [leaf], info)

    def classes(self) -> tuple[str, ...]:
        return (*super().classes(), *self.used)

    def declared(self) -> tuple[Any, ...]:
        return self.described


def _declared_collection(obj: Any) -> Kind | None:
    """The kind of a container of the objects of a class a program declared, or ``None``.

    The content's name, its stars off, has to name one of the classes C++ run so far
    declared: a container of one of ROOT's own classes is the rows the address lays out or
    another kind's, and a map's items are the pairs the address lays out, not objects of
    one class.
    """
    inside = str(getattr(obj, "value_type", "")).strip()
    if not inside or inside.startswith("pair<"):
        return None
    from ..core.declared import declared_class, find_class

    cls = find_class(inside.rstrip("* ").strip())
    if cls is None or not declared_class(cls):
        return None
    return DeclaredRecords(str(obj.__cpp_name__), cls)


def _no_layout(obj: Any, name: str) -> None:
    """Refuse, by name, a branch of an object of a class this writer has no layout for.

    The address does say its type - it holds an object of a ROOT class - so the advice a
    branch of a number gets is wrong: what is missing is a layout for that class, and the
    way round it is a leaf list of the members or a branch of the class the writer does
    describe.
    """
    classname = obj.ClassName() if hasattr(obj, "ClassName") else ""
    if not classname:
        return
    raise UnsupportedFeatureError(
        f"the branch {name!r} holds a {classname}, and this writer carries no layout for a "
        f"{classname} to split or stream whole: write the members it needs as leaves of "
        f"their own, as in Branch({name!r}, {name}, 'fUniqueID/i')"
    )


class ObjectSlot:
    """The slot of a branch of objects: the object read at every ``Fill``, one entry each.

    It answers what a :class:`~.store.Slot` answers, so a store holds it
    beside the slots of numbers; what it hands the writer is the branch's
    :class:`~xrdroot.wbranch.Spec`, and a column for each column under it.
    """

    kind = OBJECT
    counter = None
    size = 1
    code = ""

    def __init__(self, name: str, address: Any, kind: Kind, branch: Spec) -> None:
        self.name = self.branch = self.title = name
        self.address = address
        self._kind, self._spec = kind, branch
        self.keys = column_keys(name, branch.build(name, 32000))
        self.pending: list[Any] = []
        self.chunks: list[dict[str, Any]] = []

    def __repr__(self) -> str:
        return f"<ObjectSlot {self.name!r} of {type(self._kind).__name__}>"

    def read(self, counts: Any) -> Any:
        """This entry: the object the branch was given, as it is now."""
        return self._kind.entry(_held(self.address))

    def keep(self, value: Any) -> None:
        self.pending.append(value)

    def seal(self) -> None:
        if self.pending:
            columns = self._kind.columns(self.keys, self.pending)
            self.chunks.append(self._kind.written(self.keys, columns))
            self.pending = []

    def columns(self) -> dict[str, Any]:
        """Every entry filled, a column per key: asked only of a branch with entries."""
        self.seal()
        if not self.chunks:
            # A branch of objects added after the tree had entries: the store pads it with
            # the entries before it existed, and refuses, since it has no default object.
            return {key: [] for key in self.keys}
        if len(self.chunks) > 1:
            self.chunks = [{key: _joined([c[key] for c in self.chunks]) for key in self.keys}]
        return self.chunks[0]

    def spec(self) -> Spec:
        return self._spec

    def shown(self, branch: str, entry: int, value: Any) -> Any:
        """What ``TTree::Show`` prints for ``branch`` of this object in ``entry``, as the kind
        says the objects filled hold it."""
        own = getattr(self._kind, "shown", None)
        return value if own is None else own(branch, entry, value)

    def nbytes(self, value: Any) -> int:
        """What ``Fill`` says this entry took: its bytes, or eight a number - each column's,
        for an entry that is a value per column, and each object's row of them."""
        if isinstance(value, bytes):
            return len(value)
        if isinstance(value, (tuple, list)):
            return sum(self.nbytes(part) for part in value)
        return 8 * int(np.size(value))

    def takes(self, value: Any) -> int:
        """How many bytes of a basket one entry took, as a store's slot counts."""
        return self.nbytes(value)


def _joined(pieces: list[Any]) -> Any:
    from ...tree import concatenate

    if isinstance(pieces[0], list):
        return [item for piece in pieces for item in piece]
    return concatenate(pieces)


class ClonedSlot:
    """A split collection a clone copies: ROOT's one branch again, its members' rows within.

    ROOT writes a split ``TClonesArray`` as a branch counting the objects each
    entry holds and a branch per member of every object, so its members are no
    columns of a tree of their own - no column's name holds a dot. A clone
    therefore hands the writer the spec its source was written with, and the
    rows of every member for it to lay out again exactly as ROOT did.
    """

    kind = OBJECT
    counter = None
    size = 1
    code = ""

    def __init__(
        self,
        name: str,
        element: str,
        split: int,
        sources: list[str],
        follows: list[Any],
        source: Any = None,
    ) -> None:
        self.name = self.branch = self.title = name
        self._kind = SplitArray(element)
        self._spec = SplitClones(element, split=split)
        #: What the tree this copies calls each member's column, in ROOT's order.
        self.sources = sources
        self._follows = follows
        #: The directory of the file these rows were read from: what a ``TRef`` among them
        #: names only by the index of a ``ProcessID`` record, which only that file holds.
        self._source = source
        #: The names the writer keeps the count and each member's rows under.
        self.keys = column_keys(name, self._spec.build(name, 32000))
        self.pending: list[Any] = []
        self.chunks: list[Any] = []

    def __repr__(self) -> str:
        return f"<ClonedSlot {self.name!r} of {len(self.sources)} members>"

    def read(self, counts: Any = None) -> Any:
        """One entry as ``Fill`` reads it: each object of the entry, and its members' values.

        A clone shares its collection's address with the tree it was cloned from, as ROOT's
        does: once ``SetBranchAddress`` has given that tree the objects to read into, those
        objects are the entry - and they are the ones a ``TRef`` made from them numbered, so
        the clone has to write them and not the copies the entry was read as
        (roottest/root/io/tree/create-r).
        """
        live = self._live()
        if live is not None:
            return self._kind.entry(live)
        values = [follow.get() for follow in self._follows]
        return [tuple(one) for one in zip(*values, strict=True)]

    def _live(self) -> Any:
        """The objects the source tree holds for this collection, if it was given any.

        A collection holding a whole object of its own per row - a ``TRef`` - is copied from
        the values read instead, which the writer streams itself: those rows are not members
        of the objects the tree was given but the objects themselves.
        """
        if any(member.stype == OBJECT_TYPE for member in getattr(self._kind, "members", ())):
            return None
        tree = self._follows[0].tree if self._follows else None
        address = getattr(tree, "_addresses", {}).get(self.name)
        if address is None:
            return None
        held = address.get() if hasattr(address, "get") else _held(address)
        return None if held is None or isinstance(held, (int, float)) else held

    def taken(self, read: Any) -> list[Any]:
        """Every entry copied at once: each of its objects' members, from the columns read."""
        entries = zip(*[read[column] for column in self.sources], strict=True)
        return [[tuple(values) for values in zip(*entry, strict=True)] for entry in entries]

    def keep(self, value: Any) -> None:
        self.pending.append(value)

    def seal(self) -> None:
        if self.pending:
            self.chunks.append(self.pending)
            self.pending = []

    def columns(self) -> dict[str, Any]:
        """How many objects each entry holds, and each member's rows, as ROOT writes them."""
        self.seal()
        rows = [row for chunk in self.chunks for row in chunk]
        from .copying import _carried_records

        _carried_records(self._source)  # the source's records, at the indices its own words name
        columns = self._kind.columns(self.keys, rows)
        _carried_processes(self.keys[1:], self._kind.members, columns, self._source)
        return self._kind.written(self.keys, columns)

    def spec(self) -> Spec:
        return self._spec

    def nbytes(self, value: Any) -> int:
        """What ``Fill`` says this entry took: the size of what each of its objects read."""
        return 8 * sum(int(np.size(one)) for row in value for one in row)

    def takes(self, value: Any) -> int:
        """How many bytes of a basket one entry took, as a store's slot counts."""
        return self.nbytes(value)


class ClonedMember(NamedTuple):
    """One member of a cloned split object: the columns its value is read from - two for
    ``TObject::fBits``, whose word the identifier's byte names a process for - and how those
    become the value the writer's branch holds."""

    columns: tuple[str, ...]
    make: Any


def _plain_value(value: Any) -> Any:
    """A number member's value is the column's own, as the entry was read into it."""
    return value


def _bits_value(word: Any, unique: Any) -> Any:
    """The ``fBits`` member's value: the word, and the process its identifier's byte names
    beside it - :func:`_bits_word`'s law, for an identifier a clone's read already folded."""
    return _bits_word(int(word) & ~HEAP_BITS, int(unique))


#: What the entries a copy takes are numbered, among the columns it reads of them.
ROWS = "\0rows"


class ClonedObject:
    """A split object branch of a class this session declares, which a clone re-branches.

    ROOT's clone shares the source's branch addresses and re-streams the object at
    ``Fill``, so the file it writes carries the deep branch tree the source's did: a
    branch per member, and a base class's members under the base's own. The slot hands
    the writer the spec the source branch was laid out by, rebuilt through the class the
    session declares, and each entry's values: the object the source's
    ``SetBranchAddress`` bound where it bound one - the same way round the writer streams a
    live one - else each member's own column (roottest/root/io/tree/copy).
    """

    kind = OBJECT
    counter = None
    size = 1
    code = ""

    def __init__(
        self,
        name: str,
        kind: Any,
        members: tuple[ClonedMember, ...] | None,
        follows: dict[str, Any],
        tree: Any,
        columns: tuple[str, ...],
        source: Any,
        held: dict[str, Any],
        made: Callable[[], Any],
    ) -> None:
        self.name = self.branch = self.title = name
        self._kind = kind
        #: The branches copied, by name, whose baskets have every member's bytes already.
        self._held = held
        #: Makes an object of the class, as ROOT does for a tree given none to read into.
        self._made = made
        self._spec = kind.spec(None, 0, None)
        #: How one member's value is made of the columns it was read into, in the order
        #: the spec's branches hold their columns - or ``None`` when the class holds a
        #: member only the object it was bound to can answer, which only ``Fill`` of a
        #: tree that was given the object then reads.
        self.members = members
        #: What each column is read through at ``Fill``, by its own name.
        self._follows = follows
        #: The tree the clone reads from, whose addresses hold the bound object.
        self._tree = tree
        #: The branch's leaf columns, in the order a read fills them - how the object a
        #: ``SetBranchAddress`` bound is found, when one is.
        self._columns = columns
        #: The directory of the file these values were read from, whose ``ProcessID``
        #: records an identifier's byte names, which the file being written has to hold.
        self._source = source
        built = self._spec.build(name, 32000)
        self.keys = column_keys(name, built)
        self._names = [column.name for column in built.columns()]
        self.pending: list[Any] = []
        self.chunks: list[Any] = []

    def __repr__(self) -> str:
        return f"<ClonedObject {self.name!r} of {self._spec.classname}>"

    def read(self, counts: Any = None) -> Any:
        """One entry as ``Fill`` reads it: the bound object, else each member's column."""
        from .copying import _carried_records

        _carried_records(self._source)  # the source's records, at the indices its words name
        live = self._live()
        if live is not None:
            return self._kind.entry(live)
        if self.members is None:
            return self._stored([self._last_read()])[0]
        values = {column: follow.get() for column, follow in self._follows.items()}
        return tuple(
            member.make(*(values[name] for name in member.columns)) for member in self.members
        )

    def taken(self, read: Any) -> list[Any]:
        """Every entry copied at once: each member's value, from the columns read."""
        from .copying import _carried_records

        if self.members is None:
            return self._stored(read[ROWS])
        _carried_records(self._source)
        wanted = {name: read[name] for member in self.members for name in member.columns}
        count = len(next(iter(wanted.values()))) if wanted else 0
        return [
            tuple(
                member.make(*(wanted[name][at] for name in member.columns))
                for member in self.members
            )
            for at in range(count)
        ]

    def _last_read(self) -> int:
        """The entry the tree copied from read last, for a ``Fill`` to copy."""
        entry = int(getattr(self._tree, "_read_entry", -1))
        if entry < 0:
            raise ValueError(
                f"the clone reads {self.name!r} from the entry {self._tree.GetName()!r} last "
                f"read, and it has read none yet; call GetEntry on it before Fill"
            )
        return entry

    def _stored(self, rows: Any) -> list[Any]:
        """These entries as the source's baskets hold them, which is what streaming the object
        each was read into would make again: a member only an object answers needs none. A base
        or an object none of whose branches is copied is the one of an object nothing was read
        into."""
        bare = {name: [Stored(one)] for name, one in self._kind.untouched(self._made).items()}
        columns = [
            bare[name] * len(rows)
            if name in bare
            else stored(self._held[name], rows, self._source, self._marks(name))
            for name in self._names
        ]
        return list(zip(*columns, strict=True))

    def _marks(self, name: str) -> Any:
        """The branch of the bits beside a branch of identifiers; none beside any other."""
        prefix, _dot, member = name.rpartition("fUniqueID")
        return None if member or not _dot else self._held.get(f"{prefix}fBits")

    def _live(self) -> Any:
        """The object the branch's columns were last read into, if the tree was given one.

        A split branch binds one address per member, each holding the same object
        (:meth:`.bind.bind_object`'s), so the first of them that answers names it.
        """
        for column in self._columns:
            address = getattr(self._tree, "_addresses", {}).get(column)
            obj = getattr(address, "obj", None)
            if obj is not None and not isinstance(obj, (int, float)):
                return obj
        return None

    def keep(self, value: Any) -> None:
        self.pending.append(value)

    def seal(self) -> None:
        if self.pending:
            self.chunks.append(self.pending)
            self.pending = []

    def columns(self) -> dict[str, Any]:
        """Each member's column, keyed as the writer's branch keeps it."""
        self.seal()
        rows = [row for chunk in self.chunks for row in chunk]
        return {key: [row[at] for row in rows] for at, key in enumerate(self.keys)}

    def spec(self) -> Any:
        return self._spec

    def nbytes(self, value: Any) -> int:
        """What ``Fill`` says this entry took: the size of what each member's value is."""
        return sum(len(one) if isinstance(one, Stored) else 8 * int(np.size(one)) for one in value)

    def takes(self, value: Any) -> int:
        """How many bytes of a basket one entry took, as a store's slot counts."""
        return self.nbytes(value)


def _branch_object(address: Any) -> Any:
    """Branching a null pointer to a declared class gives the caller a writable instance."""
    from ..core.declared import find_class

    obj = _held(address)
    ctype = getattr(address, "ctype", None)
    inner = getattr(address, "value", None)
    if ctype and (obj is None or (isinstance(inner, int) and inner == 0)):
        cls = find_class(str(ctype).rstrip("* "))
        if cls is not None:
            address.value = cls()
            return address.value
    return obj


def object_slot(name: str, address: Any, split: int, bufsize: int | None) -> ObjectSlot | None:
    """The slot for a branch given an object, or ``None`` when ``address`` holds no object."""
    obj = _branch_object(address)
    kind = _kind(obj, split)
    if kind is None:
        kind = _pair_kind(address, obj, split)  # a std::pair: ROOT's own branch, not a leaf list
    if kind is None:
        from .rootobjects import root_kind

        kind = root_kind(name, obj, split, bufsize)
    if kind is None:
        _no_layout(obj, name)
        return None
    if isinstance(kind, Macro) and not _splittable(obj, split):
        kind = (_split_macro(name, obj, split, bufsize) if split > 0 else None) or MacroWhole()
    return ObjectSlot(name, address, kind, kind.spec(obj, split, bufsize))


def row_object(row: Any, classname: str) -> Any:
    """``row`` as an instance of the class ``classname`` names, if it can be made into one.

    ``TTree``'s attribute pythonization hands back the object a branch points at. ROOT's is a
    pointer into the branch's own buffer, so it *is* the object the entry was read into; this
    kit keeps a row of members per entry instead, so the object is made as it is asked for, with
    the current entry's values in it - which is what a program reading
    ``for entry in tree: entry.structb.myint1`` sees. A class this session has not declared, or
    one whose constructor needs arguments, answers ``None`` and the row stands for itself.
    """
    from ..core.declared import find_class

    if classname.startswith("tuple<"):
        return tuple(row[f"_{i}"] for i in range(len(row)))
    if classname in GRAPHS:
        from .rebuild import rebuilt

        return rebuilt(classname, row, None)
    kept = BY_ROW.get(classname)
    if kept is not None:
        return kept(row)
    cls = find_class(classname)
    if cls is None:
        return _of_roots(classname, row)
    try:
        made = cls()
    except TypeError:
        return None
    for member, value in row.items():
        if not member.startswith("_"):
            setattr(made, member, value)
    return made


def _of_roots(classname: str, row: Any) -> Any:
    """The object of one of ROOT's own classes a row describes, or ``None`` where the kit has
    no such class and the row stands for itself."""
    from .rebuild import rebuilt

    made = rebuilt(classname, row, None)
    return None if isinstance(made, dict) else made


def _objstring(row: Any) -> Any:
    """The ``TObjString`` a row of its members makes.

    A ``TObjString`` is its ``TString``: the class's description names ``fString`` and everything
    else about the object - ``GetName``, ``GetString``, the text itself - is that string, so a row
    read out of a file is all a constructor needs.
    """
    from ..core.collections import TObjString

    return TObjString(str(row.get("fString", "")))


#: The classes of ROOT's own a row of members makes back into an object, and how.  A class a
#: program declared is made by its declaration's own constructor instead (:func:`row_object`).
BY_ROW: dict[str, Any] = {OBJSTRING: _objstring}
