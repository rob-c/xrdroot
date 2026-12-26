"""Addresses: what ``Branch("x", &x)`` and ``SetBranchAddress("x", &x)`` are given.

C++ hands a tree a pointer, and the tree reads through it when ``Fill`` is
called and writes through it when ``GetEntry`` is. Python has no pointers,
so a tree here is handed something it can read and change in place: a NumPy
array, an :mod:`array` array, a :mod:`ctypes` number or array, a
``std.vector`` or ``std.string`` from :mod:`xrdroot.pyroot.stl`, or any
object with a ``.value`` it can read and set - which is what a C++ macro's
``Float_t x;`` is translated to. What the tree keeps is an :class:`Address`,
and every kind of thing it was given is read and written the same way
through it.

A NumPy array, an :mod:`array` array and a :mod:`ctypes` object are all
turned into a NumPy view of the memory they own, so a value put there by
``GetEntry`` is in the caller's object with no copying back, as C++'s would
be. Something that is none of these is refused by name, because a tree that
quietly read a copy would fill every entry with the first one's values.
"""

from __future__ import annotations

import array
import ctypes
from collections.abc import Mapping
from typing import Any

import numpy as np

from ...cppstd.buffers import CharBuffer
from ...cppstd.objects import DTYPES as CPP_DTYPES
from ..stl import is_map as _is_map
from ..stl import is_set as _is_set
from ..stl import is_vector as _is_vector
from ..stl import string

__all__ = ["Address", "address_of", "members_of", "storage_of"]


def _refused(given: Any, what: str) -> TypeError:
    return TypeError(
        f"{what} was given a {type(given).__name__}, and a tree reads and fills only what "
        f"it can change in place: a NumPy array, an array.array, a ctypes number or array, "
        f"a std.vector or std.string, or an object with a .value to read and set"
    )


class Address:
    """Where one leaf's values are: read by ``Fill``, written by ``GetEntry``.

    ``get`` gives a number when ``count`` is ``None`` and the first
    ``count`` values as an array when it is not; ``put`` puts either back.
    ``dtype`` is the type the memory holds, when it says, which is how a
    branch declared without a leaf list learns its type; ``room`` is how many
    values it can hold, which ``None`` says is any number.
    """

    dtype: np.dtype[Any] | None = None
    room: int | None = 1
    #: Does this hold a collection whose length it keeps itself - a vector?
    sized = False
    #: Does this hold text rather than numbers?
    text = False
    #: The attribute this address keeps the object it wraps in, when it wraps one: what a
    #: branch of objects walks instead of the address. Empty for an address of a leaf.
    wraps: str = ""

    def get(self, count: int | None = None) -> Any:  # pragma: no cover - every kind has one
        raise NotImplementedError

    def put(self, value: Any) -> None:  # pragma: no cover - every kind has one
        raise NotImplementedError


class View(Address):
    """Memory NumPy can look at: an array, an ``array.array``, a ``ctypes`` object."""

    def __init__(self, view: np.ndarray[Any, Any], start: int = 0) -> None:
        self.view = view
        self.start = start
        self.dtype = view.dtype
        self.room = len(view) - start

    def get(self, count: int | None = None) -> Any:
        if count is None:
            # ``self.view.item(self.start)`` rather than ``self.view[self.start].item()``: one
            # call into NumPy instead of a scalar made and a method called on it, which is
            # 39 ns an entry against 243 measured on arm64 - and a fill of ten million
            # entries of seven columns does this seventy million times.
            return self.view.item(self.start)
        return self.view[self.start : self.start + count].copy()

    def put(self, value: Any) -> None:
        if np.ndim(value) == 0:
            self.view[self.start] = value
            return
        given = np.asarray(value)
        if len(given) > (self.room or 0):
            raise ValueError(
                f"this entry holds {len(given)} values and the array it is read into has "
                f"room for {self.room}; give the address room for the longest entry"
            )
        self.view[self.start : self.start + len(given)] = given


class Value(Address):
    """Anything with a ``.value``: a translated macro's variable, or a ``ctypes`` stand-in."""

    room = None

    def __init__(self, holder: Any) -> None:
        self.holder = holder
        current = holder.value
        self.text = isinstance(current, (str, bytes, string))
        declared = getattr(holder, "dtype", None)
        if declared is None:
            # A macro's Cell knows the C++ type it was declared with - a `float n` is
            # a Float_t branch in ROOT, not the double Python's float would make it.
            declared = CPP_DTYPES.get(str(getattr(holder, "ctype", "") or ""))
        self.dtype = _dtype_of(current) if declared is None else np.dtype(declared)

    def get(self, count: int | None = None) -> Any:
        current = self.holder.value
        if count is None:
            return str(current) if self.text else current
        return np.asarray(current)[:count].copy()

    def put(self, value: Any) -> None:
        current = self.holder.value
        if np.ndim(value) and hasattr(current, "__setitem__") and not isinstance(current, str):
            current[: len(value)] = value  # an array held in the variable, filled in place
            return
        self.holder.value = value


def _pair_members(value_type: str) -> tuple[tuple[str, str], ...]:
    """What a ``vector<pair<A,B>>`` holds: the pair's two members and the codes they are.

    ROOT writes such a container member-wise - every ``first``, then every ``second`` - so a
    branch of one is a run of fixed-layout rows rather than one array of numbers, and the
    codes have to be known before a single entry exists. A ``vector`` of anything else
    answers none, which is what makes it a plain :class:`Vector`.
    """
    if not value_type.startswith("pair<") or not value_type.endswith(">"):
        return ()
    parts = [one.strip() for one in value_type[5:-1].split(",")]
    if len(parts) != 2:
        return ()
    codes = []
    for spelled in parts:
        found = CPP_DTYPES.get(spelled)
        if found is None:
            return ()
        codes.append(np.dtype(found).char)
    return (("first", codes[0]), ("second", codes[1]))


def _complex_members(kind: Any) -> tuple[tuple[str, str], ...]:
    """The two members a ``std::complex`` of the numbers ``kind`` names holds, or none.

    A container of complexes is laid out like one of pairs - every ``_real``, then every
    ``_imag`` - because that is how ROOT's streamer for ``std::complex`` writes one, and
    the names are the ones its streamer information carries.
    """
    part = getattr(kind, "part", None)
    if part is None:
        return ()
    code = np.dtype(part).char
    return (("_real", code), ("_imag", code))


#: The name of the one member a container of one class's objects is: the item itself, which
#: no attribute of it names - so no name does, and the column writes each item whole.
ITEM = ""


def _object_members(value_type: str) -> tuple[tuple[str, str], ...]:
    """The one member a vector of one class's objects is, or none: each item the class the
    vector names, when that is a class this writer streams - a ``vector<TH1F>``, whose
    items carry sizes of their own that no row of numbers holds."""
    from ...winfo import INFOS

    return ((ITEM, value_type),) if value_type in INFOS else ()


def _nested_members(value_type: str) -> tuple[tuple[str, str], ...]:
    """The one member a vector of containers is, or none: each item the container the vector
    names - a ``vector<map<int,TH1F>>``, whose items carry sizes of their own that the record
    of an object holds. Only a container whose items are pairs or objects of a class this
    writer streams answers: a sequence of numbers is a run of values no record holds."""
    from ...wcolumns import nested_members

    return () if nested_members(value_type) is None else ((ITEM, value_type),)


def _code_of(kind: Any, what: str) -> str:
    """The :mod:`array` type one of a map's key or value is.

    Every number a map holds arrives as a NumPy dtype - ROOT's typedefs too, ``Long64_t``
    being ``int64`` by the time the map is made - so anything else is a class, which is no
    number a map's branch holds, and is refused by name.
    """
    if isinstance(kind, np.dtype):
        from .tree import PLATFORM

        return str(PLATFORM.get(kind.char, kind.char))
    spelled = str(getattr(kind, "__cpp_name__", ""))
    raise TypeError(
        f"{what} is {spelled or kind!r}, which is not one of the numbers a branch of a "
        f"map holds its keys and values as"
    )


def _held_code(kind: Any, what: str) -> str:
    """The code one member of a container's items is: a number's :mod:`array` code, or - for a
    member that is a class the writer streams, or a container of its own - its own name,
    which is what a container of objects holds that member as.

    Anything else is refused in a sentence that names it: a class this writer carries no
    layout for is not a member a branch lays out here.
    """
    from ...winfo import INFOS

    try:
        return _code_of(kind, what)
    except TypeError:
        pass
    spelled = str(getattr(kind, "__cpp_name__", ""))
    if spelled in INFOS:
        return spelled
    from ...cppstd.containers import is_container_class

    if is_container_class(spelled):
        # A container of its own: the entry its own whole branch would take is what the
        # member holds, which is the shape the reader of a nested item reads it by.
        return spelled
    raise TypeError(
        f"{what} is {spelled or kind!r}, which is neither one of the numbers a branch of a "
        f"container holds its members as nor a class this writer carries a layout for"
    )


def _dressed_read(classname: str, items: Any) -> Any:
    """A container's items as a branch reads them back, each row of a declared class made
    the object its members are.

    A branch of a container is read into the container's own address, and what the reader
    hands it its items by is the members each object of a declared class streamed - a
    dictionary - where a ``TTreeReaderValue`` of the same branch dresses them first. The
    object is made from its members here, the way a key of its own is; a row the stream
    named its own class for - a pointer's item, which may be of a class derived from the
    one the container declares - is made that class, and anything that is not a row - a
    number, a histogram the engine already made - is left as it arrives.
    """
    from ..core.declared import find_class, made_from

    spelled = classname.rstrip("* ").strip()
    if find_class(spelled) is None:
        return items
    made = []
    for one in items:
        if not isinstance(one, Mapping):
            made.append(one)
            continue
        named = str(getattr(one, "classname", "")) or spelled
        dressed = made_from(named, one)
        made.append(one if dressed is None else dressed)
    return made


class Vector(Address):
    """A ``std.vector``: read whole, and made to hold the entry's values."""

    wraps = "vector"
    room = None
    sized = True

    def __init__(self, vector: Any) -> None:
        self.vector = vector
        self.dtype = vector.dtype if vector.dtype != np.dtype(object) else None
        self.text = vector.value_type == "string"
        #: The two members of a ``vector<pair<A,B>>``, or of a ``vector<complex<T>>``; the one
        #: member of a vector of one class's objects, its code the class's own name; or none.
        self.members = (
            _pair_members(vector.value_type)
            or _complex_members(getattr(vector, "element", None))
            or _object_members(vector.value_type)
            or _nested_members(vector.value_type)
        )

    @property
    def type_name(self) -> str:
        """What ``TLeafElement::GetTypeName`` says: the container's own class - ``vector<double>``,
        ``list<double>`` - the name it was declared by, as C++ spells it."""
        return str(self.vector.__cpp_name__)

    def get(self, count: int | None = None) -> Any:
        data = self.vector.data()
        if self.members:
            # The rows stay the objects they are: a pair's members are read by name, and NumPy
            # would flatten every pair into two numbers.
            return list(data)
        if isinstance(data, str):
            # A char vector's data() is C++'s char *, which PyROOT hands back as text; the
            # branch writes bytes, one number per element, not one string.
            data = np.frombuffer(data.encode("latin-1"), dtype=self.dtype)
        return list(map(str, data)) if self.text else np.array(data)

    def put(self, value: Any) -> None:
        self.vector.assign(_dressed_read(self.vector.value_type, value))


class Collection(Address):
    """A ``std::set`` - ordered, hashed or multi: read as its elements in order, and made to
    hold the entry's.

    ROOT writes a set member-wise exactly as it writes any other container of its element -
    every element, one member at a time - so a branch of one carries the same rows of members
    a vector of that element does: a set of a class's objects holds each element's own
    record, which is what a reader of one expects, and never the container's printed form.
    """

    wraps = "given"
    room = None
    sized = True

    def __init__(self, given: Any) -> None:
        self.given = given
        self.dtype = given.kind if isinstance(given.kind, np.dtype) else None
        self.text = given.kind is string
        #: The members of the element, the same ones a vector of it carries: a pair's two, a
        #: complex's, a class's own one, a nested container's - or none, for plain numbers.
        self.members = (
            _pair_members(given.value_type)
            or _complex_members(getattr(given, "element", None))
            or _object_members(given.value_type)
            or _nested_members(given.value_type)
        )

    @property
    def type_name(self) -> str:
        """What ``TLeafElement::GetTypeName`` says: the set's own class, spelled as C++ does."""
        return str(self.given.__cpp_name__)

    def get(self, count: int | None = None) -> Any:
        return list(self.given)

    def put(self, value: Any) -> None:
        self.given.clear()
        for one in _dressed_read(self.given.value_type, value):
            self.given.insert(one)


class Map(Address):
    """A ``std::map``, hashed or multi: its pairs read as rows, and the entry's made its.

    ROOT writes a map member-wise exactly as it writes a container of pairs - every key,
    then every value - so a branch of one is the same run of rows, its leaf typed with the
    map's own class name. The pairs are read as the pair objects the container iterates,
    which is what a comparison against the map in memory compares.

    A value that is a class - a map of ``TH1F`` - is a number's block never: the value's
    block is the records the class streams, one per pair, the same whole shape whatever
    the branch's split level, which is the freedom this writer's unsplit containers keep.
    """

    wraps = "map"
    room = None
    sized = True

    def __init__(self, given: Any) -> None:
        self.map = given
        key, value = given.kinds
        self.dtype = None
        self.text = False
        #: The key and the value, as the members of the pair each item is: the value may be a
        #: class the writer streams, held as the records that class writes for itself.
        self.members = (
            ("first", _code_of(key, f"a key of {given.__cpp_name__}")),
            ("second", _held_code(value, f"a value of {given.__cpp_name__}")),
        )

    @property
    def type_name(self) -> str:
        """What ``TLeafElement::GetTypeName`` says: the map's own class, spelled as C++ does."""
        return str(self.map.__cpp_name__)

    def get(self, count: int | None = None) -> Any:
        return list(self.map)

    def put(self, value: Any) -> None:
        self.map.clear()
        pairs = value.items() if isinstance(value, Mapping) else value
        for one in pairs:
            self.map.insert(one)


class Text(Address):
    """Text in place: a ``std.string``, a ``bytearray``, or a ``new char[n]`` buffer.

    A ``char name[n]`` a macro declares is a :class:`~xrdroot.cppstd.buffers.CharBuffer`,
    which is the C string up to its first NUL - what a ``[n]/C`` branch of a tree reads
    and writes as its entry.
    """

    room = None
    text = True

    def __init__(self, holder: Any) -> None:
        self.holder = holder

    def get(self, count: int | None = None) -> str:
        if isinstance(self.holder, bytearray):
            return bytes(self.holder).split(b"\0", 1)[0].decode()
        return str(self.holder)

    def put(self, value: Any) -> None:
        holder = self.holder
        if isinstance(holder, bytearray):
            raw = str(value).encode() + b"\0"
            holder[: len(raw)] = raw
            return
        if isinstance(holder, np.ndarray):  # a char[n] from new char[n]
            raw = str(value).encode("latin-1", "replace")
            if len(raw) >= len(holder):
                raise IndexError(
                    f"writing {len(raw) + 1} bytes into a char[{len(holder)}], past its end, "
                    "which C leaves undefined"
                )
            holder[:] = 0
            holder[: len(raw)] = np.frombuffer(raw, dtype=np.uint8).astype(holder.dtype)
            return
        holder.assign(value)


class Member(Address):
    """One member of an object a multi-leaf branch was given: ``event.a``."""

    def __init__(self, holder: Any, name: str) -> None:
        self.holder = holder
        self.name = name
        self.dtype = _dtype_of(getattr(holder, name))

    def get(self, count: int | None = None) -> Any:
        current = getattr(self.holder, self.name)
        return current if count is None else np.asarray(current)[:count].copy()

    def put(self, value: Any) -> None:
        setattr(self.holder, self.name, value)


def _dtype_of(value: Any) -> np.dtype[Any] | None:
    """The type a plain Python value stands for: ``bool``, ``Int_t`` or ``Double_t``."""
    if isinstance(value, bool):
        return np.dtype("bool")
    if isinstance(value, int):
        return np.dtype("int32")
    if isinstance(value, float):
        return np.dtype("float64")
    if isinstance(value, np.ndarray):
        return value.dtype
    return None


def _numpy_view(given: np.ndarray[Any, Any], what: str) -> np.ndarray[Any, Any]:
    if not given.flags.c_contiguous or not given.flags.writeable:
        raise ValueError(
            f"{what} was given an array that is not one contiguous, writable block, so "
            f"what the tree put in it would not be where the caller looks; give it "
            f"np.ascontiguousarray of it, kept in a name"
        )
    return given.reshape(-1)


def _ctypes_view(given: Any) -> np.ndarray[Any, Any]:
    if isinstance(given, ctypes.Array):
        return np.ctypeslib.as_array(given).reshape(-1)
    return np.frombuffer(given, dtype=np.dtype(type(given))).reshape(-1)


def storage_of(given: Any, what: str) -> Address | None:
    """The memory a fixed-length container keeps its elements in, when a leaf list reads them.

    ``Branch("arr", &values, "arr[n]/I")`` hands ROOT the address of the ``std::array``
    itself, and a leaf list of numbers is read from that address as so many numbers: a
    ``std::array<int,6>``'s buffer is an ``int[6]`` and the container's class says nothing
    about the leaf. What answers ``None`` is anything whose elements are not one block of
    numbers that stays put - a ``std::vector`` reallocates its buffer when it grows, so a
    view of it now would be of memory it may leave, and a ``vector<std::string>`` has no
    block of numbers at all.
    """
    if not getattr(given, "_is_std_array", False) or given.dtype == np.dtype(object):
        return None
    data = given.data()
    if not isinstance(data, np.ndarray) or data.dtype == np.dtype(object):
        return None
    return View(_numpy_view(data, what))


def address_of(given: Any, what: str = "the branch", c_string: bool = False) -> Address:
    """What a tree keeps for the thing it was handed, or a refusal naming it."""
    if isinstance(given, Address):
        return given
    made = _memory(given, what)
    if made is not None:
        return made
    if _is_vector(given):
        # A ``std::array`` keeps no count of its own, so ROOT writes one as a fixed-size
        # leaf rather than as a counted collection: the oracle's ``Branch("arr", &arr)``
        # over a ``std::array<int,6>`` is a plain ``TBranch`` whose one leaf is ``arr[6]``
        # of ``Int_t``, ``fLen`` 6 - where a ``std::vector`` of the same six numbers is a
        # count and then the values. So its address is the memory it holds, which says how
        # long one entry is, and not a collection's. Anything whose elements are not one
        # block of numbers - a ``std::array<std::string,3>`` - keeps the collection.
        fixed = storage_of(given, what) if getattr(given, "_is_std_array", False) else None
        return Vector(given) if fixed is None else fixed
    if _is_map(given):
        return Map(given)
    if _is_set(given):
        return Collection(given)
    return _scalar_address(given, what, c_string)


def _scalar_address(given: Any, what: str, c_string: bool) -> Address:
    if c_string and isinstance(given, str):
        return Text(bytearray(given.encode() + b"\0"))
    if isinstance(given, (string, bytearray)):
        return Text(given)
    held = _held(given)
    if held is None:
        raise _refused(given, what)
    return held


def _memory(given: Any, what: str) -> Address | None:
    """The view over memory a tree can write into - an array's, a ``ctypes`` object's, or a
    macro's ``char name[n]``, which is text - or ``None`` for anything else."""
    if isinstance(given, CharBuffer):
        return Text(given)
    if isinstance(given, np.ndarray):
        return View(_numpy_view(given, what))
    if isinstance(given, array.array):
        return View(np.frombuffer(given, dtype=np.dtype(given.typecode)))
    if isinstance(given, (ctypes._SimpleCData, ctypes.Array)):
        return View(_ctypes_view(given))
    return _array_view(given)


def _array_view(given: Any) -> Address | None:
    """The numbers of a ``std::array``, which ROOT branches as the plain array it lies in memory
    as - ``arr[3]/D``, no vector - or ``None`` for anything else, one of objects included."""
    if not getattr(given, "_is_std_array", False):
        return None
    numbers = np.asarray(given)
    return View(numbers) if numbers.dtype.kind in "biuf" and numbers.ndim == 1 else None


def _held(given: Any) -> Address | None:
    """What a cell holds: a container it points at, or the value it is - if it is a cell."""
    held = getattr(given, "value", None)
    numbers = _array_view(held)
    if numbers is not None:
        return numbers  # &array: the array it points at
    if _is_vector(held):
        return Vector(held)  # &pointer to a vector: the vector it points at
    if _is_map(held):
        return Map(held)  # &map: the map it points at, read into item by item
    if _is_set(held):
        return Collection(held)  # &set: the set it points at
    return Value(given) if hasattr(given, "value") else None


def members_of(given: Any, names: list[str], sizes: list[int], what: str) -> list[Address]:
    """An address for each leaf of a leaf list, all given one object between them.

    ``Branch("p", &p, "px/F:py/F:pz/F")`` hands the tree one struct and its
    leaves are its members, one after another. Here that is a NumPy
    structured array or a :mod:`ctypes` structure, whose fields are taken by
    the leaves' names; an array of numbers, laid out one leaf after another
    as the struct's members were; or any object whose attributes are named as
    the leaves are.
    """
    if isinstance(given, np.ndarray) and given.dtype.names:
        return [View(_numpy_view(given[name], what)) for name in names]
    if isinstance(given, (np.ndarray, array.array, ctypes.Array)):
        whole = address_of(given, what)
        assert isinstance(whole, View)
        starts = np.cumsum([0, *sizes[:-1]])
        if int(starts[-1]) + sizes[-1] > (whole.room or 0):
            # A leaf list longer than the memory the macro gave it reads past the end in ROOT,
            # which is memory the macro never owned - ``"nhitshcal/I::/F"`` over one ``int``
            # does exactly that. Every leaf reads the first value here instead, so that a
            # branch of a leaf list with no names can still be filled.
            return [View(whole.view, 0)] * len(sizes)
        return [View(whole.view, int(start)) for start in starts]
    names = _laid_out(given, names)
    _require_members(given, names, what)
    return [_member(given, name, what) for name in names]


def _laid_out(given: Any, names: list[str]) -> list[str]:
    """The members a macro's struct gives its leaves: one after another, whatever the leaves
    are called - C++ reads a leaf list over the struct's memory, which has no names."""
    from ...cppstd.containers import _Pair
    from ...cppstd.objects import Pair

    if isinstance(given, (Pair, _Pair)) and len(names) == 2:
        return ["first", "second"]
    layout = getattr(type(given), "_cxx_layout_", None)
    if layout is None or all(hasattr(given, name) for name in names):
        return names
    from ...pycxx.symbols import member_name

    members = [member_name(member) for member, *_ in layout[2]]
    return members[: len(names)] if len(members) >= len(names) else names


def _require_members(given: Any, names: list[str], what: str) -> None:
    missing = [name for name in names if not hasattr(given, name)]
    if len(missing) == len(names):
        raise _refused(given, what)
    if missing:
        raise AttributeError(
            f"{what} has leaves {', '.join(names)}, and the {type(given).__name__} it was "
            f"given has no {', '.join(missing)}"
        )


def is_member(given: Any, name: str) -> bool:
    """Is ``given`` an object one of whose members the leaf ``name`` is?

    A translated ``struct V { int a; };`` is a class with a layout and an attribute per
    member, and ``Branch("v", &v, "a/I")`` reads and fills ``v.a`` through it - the same
    in-place member a NumPy structured array's field is. ``hasattr`` alone would take a
    cell's ``.value`` and a ``std.vector``'s methods for members, so a declared class is
    what is looked for.
    """
    return getattr(type(given), "_cxx_layout_", None) is not None and hasattr(given, name)


def _member(given: Any, name: str, what: str) -> Address:
    """A struct's member: a view if it is memory, or the attribute itself if it is a number."""
    value = getattr(given, name)
    if isinstance(value, (np.ndarray, array.array, ctypes.Array)) or _is_vector(value):
        return address_of(value, what)
    if isinstance(given, ctypes.Structure):
        return Member(given, name)
    return address_of(value, what) if hasattr(value, "value") else Member(given, name)
