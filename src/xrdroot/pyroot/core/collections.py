"""``TList``, ``TObjArray``, ``TIter`` and the strings kept in them.

ROOT's containers are lists of objects with ROOT's names for what a Python
list already does, and they are Python lists too: iterable, indexable and
sized, so ``for h in f.GetListOfKeys()`` and ``len(lst)`` work as PyROOT's do.
``Print`` and ``ls`` print ROOT's header and each thing held, one level in.

PyROOT gives every collection a Python list's methods - ``append``, ``remove``,
``extend``, ``count``, ``+`` and ``*`` - and an ordered one the rest:
``insert``, ``pop``, ``reverse``, ``sort``, ``index``, and ``[i]``, ``[i:j:k]``
to read, assign and delete, each raising what a list raises; a slice read is
a collection of the same class.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from functools import cmp_to_key
from typing import Any

from pycxx.std.cells import Dangling

from ...cppstd.containers import TEMPLATES as _TEMPLATES
from ...cppstd.containers import string as StdString
from ...errors import UnsupportedFeatureError
from ...stdio import printf
from . import objects
from .objects import Indent, TNamed, TObject, _remove_if_needed
from .rangecast import TypedElement
from .strings import TString

#: The ``std::`` templates cppyy gives by a bare C++ name too - a macro's ``list<Track>`` is
#: ``ROOT.list['Track']`` - and this kit's table of them is that list of names.
BARE_TEMPLATES = tuple(_TEMPLATES)

__all__ = [
    *BARE_TEMPLATES,
    "gCoreMutex",
    "gROOTMutex",
    "gGlobalMutex",
    "R__LOCKGUARD",
    "R__READ_LOCKGUARD",
    "R__WRITE_LOCKGUARD",
    "TCollection",
    "TSeqCollection",
    "TList",
    "TSortedList",
    "THashList",
    "TObjArray",
    "TClonesArray",
    "TOrdCollection",
    "TIter",
    "TIterCategory",
    "TIterator",
    "TCollectionIter",
    "TListIter",
    "TObjArrayIter",
    "TMapIter",
    "THashTableIter",
    "TObjString",
    "TObjLink",
    "TObjOptLink",
    "THashTable",
    "TPair",
    "TMap",
]

#: Not ROOT's name, so not in the namespace; what ``GetListOfFunctions`` hands back.
_PRIVATE = ["FunctionList"]


#: What ``gROOTMutex`` and ``gCoreMutex`` are to ROOT: held while a collection, or a directory
#: keeping its objects in one, is changed in more than one step. One lock for both, which a
#: thread may take again, so that there is no order of taking two of them to get wrong.
MUTEX = threading.RLock()


class _CoreMutex:
    """Serialise dictionary and collection access with the same recursive lock."""

    def Lock(self) -> int:
        MUTEX.acquire()
        return 0

    def UnLock(self, hint: Any = None) -> int:
        MUTEX.release()
        return 0

    ReadLock = WriteLock = Lock
    ReadUnLock = WriteUnLock = UnLock


#: ROOT's global lock handles share the lock used by its collections.
gCoreMutex = gROOTMutex = _CoreMutex()
#: The pointer ROOT's lock macros fall back to, non-null after thread safety is on.
gGlobalMutex = gCoreMutex


class _LockGuard:
    """``R__LOCKGUARD(mutex)``: locks the mutex on construction and unlocks when dropped."""

    def __init__(self, mutex: Any, method: str) -> None:
        self._mutex = mutex
        getattr(mutex, method)()

    def __del__(self) -> None:
        self._mutex.UnLock()


def R__LOCKGUARD(mutex: Any) -> _LockGuard:
    """``R__LOCKGUARD(mutex)``: ROOT's scoped exclusive lock macro."""
    return _LockGuard(mutex, "Lock")


def R__READ_LOCKGUARD(mutex: Any) -> _LockGuard:
    """``R__READ_LOCKGUARD(mutex)``: ROOT's scoped read lock macro."""
    return _LockGuard(mutex, "ReadLock")


def R__WRITE_LOCKGUARD(mutex: Any) -> _LockGuard:
    """``R__WRITE_LOCKGUARD(mutex)``: ROOT's scoped write lock macro."""
    return _LockGuard(mutex, "WriteLock")

#: ``TObject::kSingleKey``: a collection written under one key, rather than a key an object.
SINGLE_KEY = 1 << 0


def _name_of(item: Any) -> str | None:
    """The name a collection indexes ``item`` under, or ``None`` for one that says none yet.

    A histogram is appended to its directory while it is still being made, before it has a
    name to give; it is indexed as soon as it has one. A pointer a program made from a number
    names no object at all, so it is asked in the same breath and indexed under none.
    """
    try:
        found = getattr(item, "GetName", None)
        return None if found is None else str(found())
    except Exception:  # an object being torn down cannot say its name, nor a dangling pointer
        return None


def _named(item: Any, name: str) -> bool:
    """Is ``item`` called ``name``, as ``FindObject`` compares them?"""
    return hasattr(item, "GetName") and item.GetName() == name


def _in_order(first: Any, second: Any) -> int:
    """Two objects as a sorted collection puts them: ``Compare``'s answer.

    ROOT's ``TObjArray::Sort`` asks each object how it compares with another, so a class that
    overrides ``Compare`` - ``TGeoOverlap``, whose worst find comes first - orders a list its own
    way, while a named object agrees with the name it is called.
    """
    return int(first.Compare(second))


def _looked_up(name: Any) -> str | None:
    """The name a lookup is by, or ``None`` when the object itself is looked for.

    A ``TString`` is the ``const char *`` C++ converts it to. A ``std::string`` is taken as the
    name it holds, which a C++ program writes as ``s.c_str()``: the translator emits that call
    as the string itself, since a ``std::string`` is Python's ``str``
    here - and roottest's ``execEnumsTest`` looks a constant up with one.
    """
    if isinstance(name, str):
        return name
    return str(name) if isinstance(name, (StdString, TString)) else None


def _held_object(obj: Any) -> Any:
    """The object a typed range element stands for, or ``obj`` itself.

    A cleanup list's finaliser runs after the object a weak proxy points at is already
    gone; the proxy itself is still the identity the list holds, so leave it as it is
    instead of asking a dead proxy what class it has.
    """
    try:
        return obj._object if isinstance(obj, TypedElement) else obj
    except ReferenceError:
        return obj


def _recurses(obj: Any) -> bool:
    """Does ``obj`` act on a recursive removal itself, rather than inherit the no-op?"""
    method = getattr(type(obj), "RecursiveRemove", None)
    return method is not None and method is not TObject.RecursiveRemove


def _kept_as_given(obj: Any) -> Any:
    """``Add``'s argument as the object ROOT would keep.

    ``l.Add(&(*g))`` - a pointer to the element a ``std::vector`` iterator stands at - is the
    element: an iterator is a position, and it moves, while ROOT keeps the address of the
    object, so the object is what is kept here. A pointer C++ made from a number names no
    object at all, and asking one to be an object would refuse in a sentence - ROOT holds
    ``(TObject *)1`` in a list all the same - so such a pointer is kept as the pointer it is.
    """
    if isinstance(obj, Dangling):
        return obj
    return obj.__deref__() if hasattr(obj, "__deref__") else obj


def __getattr__(name: str) -> Any:
    """``ROOT.list`` and its kin: the ``std::`` template of that name, of the element type
    asked for.

    They are answered here and not assigned above because ``list``, ``map``, ``set`` and
    ``pair`` are Python's own names, and every ``list(...)`` and ``set(...)`` in this module
    means the builtin's; a module's ``__getattr__`` is asked only for what its globals do not
    hold, so the two keep to themselves. Anything else is an ``AttributeError``, which is how
    the namespace reads "not here".
    """
    made = _TEMPLATES.get(name)
    if made is not None:
        return made
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _absent_by_name(collection: TCollection, target: Any) -> bool:
    """Is ``target`` certainly not held, judged by the collection's name index?"""
    name = _name_of(target)
    if name is None:
        return False
    bucket = collection._indexed().get(name)
    return bucket is None or not any(item is target for item in bucket)


class TCollection(TObject):
    """``TCollection``: a named collection of objects, held in order."""

    CLASS_TITLE = "Collection abstract base class"

    def __str__(self) -> str:
        """What PyROOT's ``print`` shows of a collection: where each of its objects is."""
        held = ", ".join(f"@{hex(id(one))}" for one in self)
        return f"{{ {held} }}" if held else "{}"

    def IsFolder(self) -> bool:
        """``IsFolder``: a collection is opened in a browser, not drawn."""
        return True

    def Browse(self, b: Any = None) -> None:
        """``Browse``: every object the collection holds, handed to the browser."""
        if b is not None:
            for obj in list(self):
                b.Add(obj)

    def __init__(self, *args: Any) -> None:
        super().__init__()
        self._items: list[Any] = []
        self._name = ""
        self._owner = False
        #: The objects by name, and the marks the index was built at: how many times this
        #: collection has changed, and how many names have been set in the process. A
        #: directory asks its list for an object by name once per object appended - its
        #: name-clash check - and scanning a thousand objects with a Python call each was
        #: most of what booking a histogram cost.
        self._by_name: dict[str, list[Any]] = {}
        self._stale = True
        self._stamp = 0
        self._marks = -1
        #: Objects added before they could say their name - a histogram is appended to its
        #: directory while it is still being made - which are indexed as soon as they can.
        self._unnamed: list[Any] = []
        self._nested = 0
        self._nested_known = True

    def _changed(self) -> None:
        """Note that this collection has changed in a way its index by name cannot follow one
        object at a time - an object moved, or the order changed: the index is built again."""
        self._stale = True
        self._nested_known = False

    def _included(self, obj: Any) -> None:
        """One object added at the end: into the index, unless it is stale already."""
        name = _name_of(obj)
        if name is None:
            self._unnamed.append(obj)  # still being made: indexed as soon as it can be
        elif not self._stale:
            self._by_name.setdefault(name, []).append(obj)
        if self._nested_known and _recurses(obj):
            self._nested += 1
        self._stamp += 1

    def _excluded(self, obj: Any) -> None:
        """One object taken out: out of the index, unless it is stale already."""
        if not self._stale:
            name = _name_of(obj)
            if name is None:
                self._stale = True  # one that cannot say its name may still be in the index
            bucket = self._by_name.get(name) if name is not None else None
            if bucket and obj in bucket:
                bucket.remove(obj)
                if not bucket:
                    self._by_name.pop(str(name), None)
        if self._nested_known and _recurses(obj):
            self._nested -= 1
        self._stamp += 1

    def _settle(self) -> None:
        """Index the objects that could not say their name when they were added."""
        waiting, self._unnamed = self._unnamed, []
        for obj in waiting:
            name = _name_of(obj)
            if name is None:
                self._unnamed.append(obj)
            elif not self._stale:
                self._by_name.setdefault(name, []).append(obj)

    def _indexed(self) -> dict[str, list[Any]]:
        """The objects by name, in the order they are held, built when the index is stale.

        A directory asks its list for an object by name once per object appended - ROOT's
        name-clash check - so a scan over a thousand objects, with a Python call each, was
        most of what booking a histogram cost.
        """
        self._settle()
        marks = objects.RENAMED
        if self._stale or self._marks != marks:
            found: dict[str, list[Any]] = {}
            for item in self._items:
                name = _name_of(item)
                if name is not None:
                    found.setdefault(name, []).append(item)
            self._by_name = found
            self._stale = False
            self._marks = marks
        return self._by_name

    # -- Python's view ------------------------------------------------------------

    def __iter__(self) -> Iterator[Any]:
        return iter(list(self._items))

    def __len__(self) -> int:
        return len(self._items)

    def __getitem__(self, index: Any) -> Any:
        return self._items[index]

    def __contains__(self, item: object) -> bool:
        return self.Contains(item)

    def __bool__(self) -> bool:
        return True

    def append(self, obj: Any) -> None:
        self.Add(obj)

    def extend(self, other: Any) -> None:
        for obj in list(other):
            self.Add(obj)

    def remove(self, obj: Any) -> None:
        """``remove``: the first time ``obj`` is held taken out - a ``ValueError`` if never."""
        if self.Remove(obj) is None:
            raise ValueError("list.remove(x): x not in list")

    def count(self, obj: Any) -> int:
        return sum(1 for item in self._items if item == obj)

    def __add__(self, other: Any) -> Any:
        made = type(self)()
        made.extend(self)
        made.extend(other)
        return made

    def __mul__(self, times: int) -> Any:
        made = type(self)()
        for _ in range(int(times)):
            made.extend(self)
        return made

    __rmul__ = __mul__

    def __imul__(self, times: int) -> Any:
        held = list(self._items)
        for _ in range(int(times) - 1):
            self.extend(held)
        return self

    # -- ROOT's --------------------------------------------------------------------

    def GetName(self) -> str:
        """The collection's name - its class's, as ROOT's, when it was given none."""
        return self._name or self.ClassName()

    def SetName(self, name: Any) -> None:
        self._name = str(name)

    def Write(self, name: Any = None, option: int = 0, bufsize: int = 0) -> int:
        """``Write``: the collection under one key with ``TObject::kSingleKey``, else each
        object it holds under a key of its own - named ``name``, if given, as ROOT does."""
        if int(option) & SINGLE_KEY:
            return super().Write(name, option, bufsize)
        return sum(
            int(obj.Write(name, int(option) & ~SINGLE_KEY, bufsize))
            for obj in self._items
            if obj is not None
        )

    def Add(self, obj: Any, opt: str = "") -> None:
        """``Add(obj[, opt])``: at the end; the option word names no object in ROOT here."""
        if obj is None and type(self) is TList:
            from .messages import message

            message("Error", "TList::AddLast", "argument is a null pointer")
        obj = _kept_as_given(obj)
        with MUTEX:
            self._items.append(obj)
            self._included(obj)

    def Notify(self) -> bool:
        """``TCollection::Notify()``: invoke ``Notify()`` on every non-null element."""
        for item in self._items:
            if item is not None and hasattr(item, "Notify"):
                item.Notify()
        return True

    def AddLast(self, obj: Any) -> None:
        with MUTEX:
            self._items.append(obj)
            self._included(obj)

    def AddFirst(self, obj: Any) -> None:
        self._items.insert(0, obj)
        self._changed()

    def AddAll(self, other: Any) -> None:
        self._items.extend(other)
        self._changed()

    def GetSize(self) -> int:
        return len(self._items)

    def GetEntries(self) -> int:
        return len(self._items)

    def IsEmpty(self) -> bool:
        return not self._items

    def Contains(self, item: Any) -> bool:
        """By name for a string, by being the very object otherwise."""
        return self.FindObject(item) is not None

    def FindObject(self, name: Any) -> Any:
        """The first object called ``name``, or the object itself if held; ``None`` if neither."""
        text = _looked_up(name)
        with MUTEX:
            if text is not None:
                found = self._indexed().get(text)
                return found[0] if found else None
            return next((item for item in self._items if item is name), None)

    def IndexOf(self, obj: Any) -> int:
        bare = _held_object(obj)
        items = self._items
        if not items:
            return -1
        if items[0] is bare:
            return 0
        if items[-1] is bare:
            return len(items) - 1
        if _absent_by_name(self, bare):
            return -1
        return next((at for at, item in enumerate(items) if item is bare), -1)

    def Remove(self, obj: Any) -> Any:
        """``Remove``: take ``obj`` out and hand it back, or ``None`` if it is not held."""
        with MUTEX:
            bare = _held_object(obj)
            at = self.IndexOf(bare)
            if at < 0:
                return None
            self._excluded(self._items[at])
            return self._items.pop(at)

    def RecursiveRemove(self, obj: Any) -> None:
        """``RecursiveRemove``: take a deleted object out, and recurse into what holds it."""
        target = _held_object(obj)
        if target is None:
            return
        while self.Remove(target) is not None:
            pass
        if not self._nested_count():
            return
        for item in list(self._items):
            if _recurses(item):
                item.RecursiveRemove(target)

    def _nested_count(self) -> int:
        """How many held objects recurse on a deletion, counted once after a bulk change."""
        if not self._nested_known:
            self._nested = sum(1 for item in self._items if _recurses(item))
            self._nested_known = True
        return self._nested

    def Clear(self, option: str = "") -> None:
        with MUTEX:
            self._items.clear()
            self._by_name.clear()
            self._unnamed.clear()
            self._nested = 0
            self._nested_known = True
            self._stamp += 1

    def Delete(self, option: str = "") -> None:
        from ...pycxx.runtime.objects import delete

        for item in list(self._items):
            if self._owner and item is not None:
                delete(item)
        self._items.clear()
        self._by_name.clear()
        self._unnamed.clear()
        self._nested = 0
        self._nested_known = True
        self._stamp += 1

    def _destruct(self) -> None:
        """``delete list``, and the end of a local one's scope: the objects go with a collection
        that owns them, as ``~TList`` deletes them, and are left by one that does not."""
        if self._owner:
            self.Delete()
        if self.TestBit(TObject.kMustCleanup):
            _remove_if_needed(self, TObject.Hash(self))

    def SetOwner(self, enable: bool = True) -> None:
        self._owner = bool(enable)

    def IsOwner(self) -> bool:
        return self._owner

    def MakeIterator(self, dir: bool = True) -> TIterator:
        """``MakeIterator(dir)``: a walk over the objects this holds, forward or back."""
        return TCollectionIter(self, dir)

    def begin(self) -> TIter:
        """``begin()``: ROOT's ``TCollection::begin``, an owning ``TIter`` over what is held.

        ROOT added ``begin`` and ``end`` so that a C++ range-for walks a collection, and the
        iterator it hands out is one over the objects held when it is asked for - no more,
        as every collection's own walk is. ``roottest``'s ``RangeExpression`` makes one of
        every collection it walks; a program that keeps it walks the same objects.
        """
        return TIter(self)

    def Print(self, option: str = "", *rest: Any) -> None:
        """``Print``: ROOT's ``Collection name=...`` header, then each entry one level in."""
        printf(
            f"{Indent.text()}Collection name='{self.GetName()}', class='{self.ClassName()}', "
            f"size={self.GetSize()}\n"
        )
        Indent.deeper()
        try:
            for item in self._items:
                printf(Indent.text())
                item.Print(option)
        finally:
            Indent.deeper(-1)

    def ls(self, option: str = "") -> None:
        """``ls``: the collection's ``OBJ:`` line, then each entry's ``ls`` one level in."""
        print(f"{Indent.text()}OBJ: {self.ClassName()}\t{self.GetName()}\t{self.GetTitle()} : 0")
        Indent.deeper()
        try:
            for item in self._items:
                if item is not None:  # an array's empty slots list nothing
                    item.ls(option)
        finally:
            Indent.deeper(-1)


def _position(index: Any, size: int) -> int:
    """An index of a list ``size`` long - negative from the end - or what a list raises."""
    if isinstance(index, bool) or not isinstance(index, int):
        raise TypeError(f"list indices must be integers or slices, not {type(index).__name__}")
    at = index + size if index < 0 else index
    if not 0 <= at < size:
        raise IndexError("list index out of range")
    return at


class TSeqCollection(TCollection):
    """``TSeqCollection``: a collection in an order that can be indexed."""

    CLASS_TITLE = "Sequenceable collection ABC"

    def __getitem__(self, index: Any) -> Any:
        """``c[i]`` the object there; ``c[i:j:k]`` a collection of the same class of them."""
        if isinstance(index, slice):
            made = type(self)()
            made.extend(self._items[index])
            return made
        return self._items[_position(index, len(self._items))]

    def __setitem__(self, index: Any, value: Any) -> None:
        if isinstance(index, slice):
            self._items[index] = list(value)
        else:
            self._items[_position(index, len(self._items))] = value
        self._changed()

    def __delitem__(self, index: Any) -> None:
        if isinstance(index, slice):
            del self._items[index]
        else:
            del self._items[_position(index, len(self._items))]
        self._changed()

    def insert(self, index: int, obj: Any) -> None:
        self._items.insert(int(index), obj)
        self._changed()

    def pop(self, index: Any = -1) -> Any:
        found = self._items.pop(_position(index, len(self._items)))
        self._excluded(found)
        return found

    def reverse(self) -> None:
        self._items.reverse()
        self._changed()

    def sort(self, key: Any = None, reverse: bool = False) -> None:
        """``sort()``: ROOT's ``Sort``; with a ``key`` or ``reverse``, Python's sort of them."""
        if key is None and not reverse:
            self.Sort()
            return
        self._items.sort(key=key, reverse=reverse)
        self._changed()

    def index(self, obj: Any) -> int:
        at = self.IndexOf(obj)
        if at < 0:
            raise ValueError(f"{obj!r} is not in list")
        return at

    def At(self, index: int) -> Any:
        """``At(i)``: the ``i``th object, or ``None`` past the end."""
        return self._items[index] if 0 <= index < len(self._items) else None

    def UncheckedAt(self, index: int) -> Any:
        return self._items[index]

    def First(self) -> Any:
        return self.At(0)

    def Last(self) -> Any:
        return self.At(len(self._items) - 1)

    def AddAt(self, obj: Any, index: int) -> None:
        self._items.insert(int(index), obj)
        self._changed()

    def AddBefore(self, before: Any, obj: Any) -> None:
        self._items.insert(max(self.IndexOf(before), 0), obj)
        self._changed()

    def AddAfter(self, after: Any, obj: Any) -> None:
        at = self.IndexOf(after)
        self._items.insert(len(self._items) if at < 0 else at + 1, obj)
        self._changed()

    def After(self, obj: Any) -> Any:
        at = self.IndexOf(obj)
        return None if at < 0 else self.At(at + 1)

    def Before(self, obj: Any) -> Any:
        at = self.IndexOf(obj)
        return None if at <= 0 else self.At(at - 1)

    def RemoveAt(self, index: int) -> Any:
        if not 0 <= index < len(self._items):
            return None
        found = self._items.pop(index)
        self._changed()
        return found

    def RemoveFirst(self) -> Any:
        return self.RemoveAt(0)

    def RemoveLast(self) -> Any:
        return self.RemoveAt(len(self._items) - 1)

    def GetLast(self) -> int:
        """The index of the last object, ``-1`` for an empty collection."""
        return len(self._items) - 1

    def Sort(self, order: bool = True) -> None:
        """``Sort``: by ``Compare`` - which an object with a name answers by its name, and a
        ``TGeoOverlap`` by how far the two volumes reach into one another - up, or down with
        ``order`` false."""
        self._items.sort(key=cmp_to_key(_in_order), reverse=not order)
        self._changed()

    def IsSorted(self) -> bool:
        names = [item.GetName() for item in self._items]
        return names == sorted(names)

    def Merge(self, li: Any) -> int:
        """``TSeqCollection::Merge``: each object here merged, by its own ``Merge``, with the
        object at its place in each collection of ``li``, as ROOT pairs them - one that has no
        ``Merge`` joined, at the end, by copies of them; how many objects were merged in."""
        if not self._mergeable(li):
            return 0
        merged, unmerged = 0, []
        for at, obj in enumerate(list(self._items)):
            others = [one.At(at) for one in li if one.At(at) is not None]
            if hasattr(obj, "Merge"):
                gathered = TList()
                gathered._items = others
                obj.Merge(gathered)
                merged += len(others)
            else:
                unmerged += others
        for one in unmerged:
            self.Add(one.Clone())
        return merged

    def _mergeable(self, li: Any) -> bool:
        """Whether there is anything to merge, and with collections - or ROOT's refusal."""
        from .messages import message

        where = f"{self.ClassName()}::Merge"
        if not self._items or li is None:
            message("Warning", where, "list is empty - nothing to merge")
        elif not len(li):
            message("Warning", where, "input list is empty - nothing to merge with")
        elif not all(isinstance(one, TSeqCollection) for one in li):
            message("Error", where, "some objects in the input list are not collections - "
                    "merging aborted")  # fmt: skip
        else:
            return True
        return False


#: Marks an ``Add`` called without an option, which ROOT links as a plain ``TObjLink``.
_NO_ADD_OPTION = object()


class TList(TSeqCollection):
    """``TList``: a doubly linked list, which is a Python list here."""

    CLASS_TITLE = "Doubly linked list"

    def MakeIterator(self, dir: bool = True) -> TIterator:
        """``MakeIterator``: ROOT's ``TList`` makes a ``TListIter``, where a plain collection
        makes the one that walks its objects in order."""
        return TListIter(self, dir)

    def Capacity(self) -> int:
        """``Capacity``: hash-table slot count (for ``THashList``-compatible callers)."""
        return max(17, len(self._items), int(getattr(self, "_capacity", 0)))

    def Rehash(self, newCapacity: int, checkObjValidity: bool = True) -> None:
        """``Rehash``: record the requested bucket capacity."""
        del checkObjValidity
        self._capacity = max(int(newCapacity), len(self._items))

    def Add(self, obj: Any, opt: Any = _NO_ADD_OPTION) -> None:
        """Add ``obj`` at the end, its link keeping ``opt`` when one was given.

        ROOT links an object added without an option as a plain ``TObjLink`` and one added
        with an option - even the empty string - as a ``TObjOptLink``; the option is not a
        name, so the object keeps its own.
        """
        super().Add(obj)
        self._option_table()[id(obj)] = None if opt is _NO_ADD_OPTION or opt is None else str(opt)

    def _option_table(self) -> dict[int, str | None]:
        """The link option each object was added with, by object identity."""
        options: dict[int, str | None] = self.__dict__.setdefault("_options", {})
        return options

    def link(self, obj: Any, option: str) -> None:
        """``obj`` at the end, its link keeping ``option`` - what ROOT's ``TObjOptLink`` keeps
        for whatever draws the list, as a pad's primitives are each drawn with one."""
        self.AddLast(obj)
        self._option_table()[id(obj)] = str(option)

    def add_option_of(self, obj: Any) -> str | None:
        """The option this object's link keeps, or ``None`` for a plain ``TObjLink``."""
        return self._option_table().get(id(obj))

    def option_of(self, obj: Any) -> str:
        """The option ``obj`` was linked with, or none."""
        return self.add_option_of(obj) or ""

    def _link(self, at: int) -> TObjLink:
        """The link at one place: a ``TObjOptLink`` when it carries an option."""
        if self.add_option_of(self._items[at]) is None:
            return TObjLink(self, at)
        return TObjOptLink(self, at)

    def FirstLink(self) -> TObjLink | None:
        return self._link(0) if self._items else None

    def LastLink(self) -> TObjLink | None:
        return self._link(len(self._items) - 1) if self._items else None


class TSortedList(TList):
    """``TSortedList``: a list that puts each object where its ``Compare`` says it belongs.

    Objects that compare equal are kept in the order they were added.
    """

    CLASS_TITLE = "A sorted list"

    def __init__(self, order: bool = True) -> None:
        super().__init__()
        self._ascending = bool(order)

    def IsAscending(self) -> bool:
        """``IsAscending``: whether the least object is first."""
        return self._ascending

    def Add(self, obj: Any, opt: str = "") -> None:
        """``Add(obj[, opt])``: into its place, if the object knows how to be compared."""
        if not obj.IsSortable():
            self.Error("Add", "object must be sortable")
            return
        sign = 1 if self._ascending else -1
        place = (at for at, held in enumerate(self._items) if sign * obj.Compare(held) < 0)
        self._items.insert(next(place, len(self._items)), obj)
        self._included(obj)


class FunctionList(TList):
    """``GetListOfFunctions``: an object's own list, read and changed where it is kept.

    A fitted function or one a script adds is kept in the xrdroot object's
    ``functions``, so it is written with it; anything else - a stats box the
    drawing puts there, a line a macro hangs on a histogram - in a list of
    its own beside them, which is drawn but not written.
    """

    def __init__(self, functions: list[Any], extras: list[Any]) -> None:
        super().__init__()
        self._functions, self._extras = functions, extras

    def ClassName(self) -> str:
        """The ``TList`` it is in ROOT."""
        return "TList"

    @property
    def _items(self) -> list[Any]:
        from .wrapping import wrap

        return [wrap(item) for item in self._functions] + list(self._extras)

    @_items.setter
    def _items(self, value: list[Any]) -> None:
        """What ``TCollection.__init__`` sets, which the two lists stand in for."""

    def _home(self, obj: Any) -> list[Any]:
        from ...function import Function

        return self._functions if isinstance(getattr(obj, "_xrd", None), Function) else self._extras

    def Add(self, obj: Any, opt: str = "") -> None:
        home = self._home(obj)
        home.append(obj._xrd if home is self._functions else obj)

    AddLast = Add

    def AddFirst(self, obj: Any) -> None:
        home = self._home(obj)
        home.insert(0, obj._xrd if home is self._functions else obj)

    def Remove(self, obj: Any) -> Any:
        """``Remove``: take ``obj`` off its list and hand it back - ``None`` if on none."""
        for held in (self._extras, self._functions):
            for at, item in enumerate(held):
                if item is obj or item is getattr(obj, "_xrd", None):
                    del held[at]
                    return obj
        return None

    def Clear(self, option: str = "") -> None:
        del self._functions[:], self._extras[:]

    Delete = Clear


class THashList(TList):
    """``THashList``: a list also found by name quickly, which a list is here."""

    CLASS_TITLE = "Doubly linked list with hashtable for lookup"

    def GetListForObject(self, obj: Any) -> TList:
        """``GetListForObject``: what shares the name of ``obj`` - or the name itself - in the
        order the list holds them, as its hash table's slot for that name does."""
        name = obj if isinstance(obj, str) else obj.GetName()
        made = TList()
        for item in self._items:
            if _named(item, str(name)):
                made.Add(item)
        return made


class TOrdCollection(TSeqCollection):
    """``TOrdCollection``: an ordered collection."""

    CLASS_TITLE = "An ordered collection"


class TObjArray(TSeqCollection):
    """``TObjArray``: an array of objects, with room made as it is asked for."""

    CLASS_TITLE = "An array of objects"

    def __init__(self, size: int = 16, lower: int = 0) -> None:
        super().__init__()
        self._lower = int(lower)
        #: The slots there is room for, which is what ROOT's ``GetSize`` counts of an array.
        self._room = int(size) if size > 0 else 16

    def GetSize(self) -> int:
        """``GetSize``: the slots there is room for, filled or not."""
        return max(self._room, len(self._items))

    def _changed(self) -> None:
        super()._changed()
        self._make_room()

    def _included(self, obj: Any) -> None:
        super()._included(obj)
        self._make_room()

    def _make_room(self) -> None:
        """Room is doubled when it runs out, or made for what is there when that is more."""
        if len(self._items) > self._room:
            self._room = max(len(self._items), self._room + max(self._room, 2))

    def MakeIterator(self, dir: bool = True) -> TIterator:
        """``MakeIterator``: an array's walk leaves its empty slots out, as ROOT's does."""
        return TObjArrayIter(self, dir)

    def __iter__(self) -> Iterator[Any]:
        """``TObjArray``'s walk leaves its empty slots out, as ROOT's iterator does - an array
        indexed by version, with holes where a class has no layout of that version, is walked as
        the layouts it holds."""
        return iter([item for item in self._items if item is not None])

    def AddAt(self, obj: Any, index: int) -> None:
        """``AddAt``: into slot ``index``, growing the array with empty slots to reach it."""
        while len(self._items) <= index:
            self._items.append(None)
        self._items[index] = obj
        self._changed()

    def AddAtAndExpand(self, obj: Any, index: int) -> None:
        self.AddAt(obj, index)

    def Expand(self, size: int) -> None:
        del self._items[size:]
        self._items.extend([None] * (size - len(self._items)))
        self._room = int(size)
        self._changed()

    def GetEntries(self) -> int:
        """The slots holding something, which ``GetEntriesFast`` does not count."""
        return sum(item is not None for item in self._items)

    def GetEntriesFast(self) -> int:
        return len(self._items)

    def GetLast(self) -> int:
        """The index of the last slot holding something."""
        filled = [at for at, item in enumerate(self._items) if item is not None]
        return filled[-1] if filled else -1

    def Compress(self) -> None:
        self._items = [item for item in self._items if item is not None]
        self._changed()

    def LowerBound(self) -> int:
        return self._lower

    def RemoveAt(self, index: int) -> Any:
        """``RemoveAt``: empty slot ``index`` and hand back what was there."""
        if not 0 <= index < len(self._items):
            return None
        found, self._items[index] = self._items[index], None
        self._changed()
        return found

    def Remove(self, obj: Any) -> Any:
        at = self.IndexOf(obj)
        return None if at < 0 else self.RemoveAt(at)


class TClonesArray(TObjArray):
    """``TClonesArray``: an array of objects of one class, as a tree's branch of them holds.

    ``new (clones[i]) TLine(...)`` puts an object in slot ``i``; ``Clear``
    empties every slot for the next entry. The objects are written member by member, unless
    ``BypassStreamer(false)`` asks for each by its class's ``Streamer``.
    """

    CLASS_TITLE = "An array of clone objects"

    def __init__(self, classname: Any = "TObject", size: int = 1000, call_dtor: bool = False):
        super().__init__(size)
        self._class = getattr(classname, "GetName", lambda: str(classname))()
        self._bypass = True
        #: How many slots have ever held an object: ROOT keeps the memory of each when the
        #: array is cleared, and builds the next object there.
        self._made = 0
        #: ``fKeep``: the object last built in each slot, which clearing the array leaves there.
        self._kept: dict[int, Any] = {}

    def GetClass(self) -> Any:
        from .objects import TNamed

        return TNamed(self._class, "")

    def SetClass(self, classname: Any, *rest: Any) -> None:
        """``SetClass(classname)``: the class every slot holds from now on. ROOT 5 read a
        second word as how many slots to make for it, which an array that grows to the
        slot asked of it has no use for."""
        self._class = getattr(classname, "GetName", lambda: str(classname))()

    def BypassStreamer(self, bypass: bool = True) -> None:
        self._bypass = bool(bypass)

    def CanBypassStreamer(self) -> bool:
        return self._bypass

    def Clear(self, option: str = "") -> None:
        """``Clear("C")``: the array emptied, and each object it held cleared first - with what
        follows a ``+`` in the option - and no longer one a ``TRef`` names. The objects stay
        in their slots for :meth:`ConstructedAt` to hand out again."""
        if str(option).startswith("C"):
            for obj in self._items:
                if obj is not None:
                    _cleared(obj, str(option).partition("+")[2])
        self._emptied()

    def Delete(self, option: str = "") -> None:
        """``Delete``: the array emptied, and the objects it held destroyed."""
        for index, obj in enumerate(self._items):
            if obj is not None:
                self._kept.pop(index, None)
        self._emptied()

    def _emptied(self) -> None:
        self._items = []
        self._by_name.clear()
        self._stamp += 1

    def AddAt(self, obj: Any, index: int) -> None:
        """``new (clones[i]) T(...)``: the object built in slot ``index`` - in the memory an
        object there had before, when the slot ever held one, which ROOT does not count as the
        heap's: such an object's ``fBits`` lack ``kIsOnHeap``, and ``TTree::Show`` says so."""
        if index < self._made and isinstance(obj, TObject):
            obj.__dict__["_placed"] = True
        self._made = max(self._made, int(index) + 1)
        self._kept[int(index)] = obj
        super().AddAt(obj, index)

    def ConstructedAt(self, index: int) -> Any:
        """The object in slot ``index``: the one there, the one there before the array was
        cleared - as ``Clear`` left it - or one its class's default constructor makes."""
        found = self.At(index) if 0 <= index < len(self._items) else None
        if found is None and index in self._kept:
            found = self._kept[index]
            super().AddAt(found, index)
        if found is None:
            import importlib

            found = getattr(importlib.import_module("xrdroot.pyroot"), self._class)()
            self.AddAt(found, index)
        return found

    def New(self, index: int) -> Any:
        """``New(index)``: ROOT's name for the slot made if it is empty - ``ConstructedAt``.

        ``TClonesArray::New`` is ``ConstructedAt`` unless ``fgAlwaysReorder`` was asked for, which
        no ROOT test does.
        """
        return self.ConstructedAt(index)

    def ExpandCreate(self, n: int) -> None:
        """``ExpandCreate(n)``: the array left holding exactly ``n`` objects, all constructed.

        The objects it already holds stay the ones it holds - ROOT only makes the slots that
        were not filled yet - and the ones past ``n`` are destroyed, which is what a branch
        growing or shrinking its array between two fills needs: ``roottest``'s ``writeclass``
        expands one from 1 to 2 and writes what it had in slot 0 both times.
        """
        from ...pycxx.runtime.objects import delete

        count = int(n)
        if count < 0:
            from .messages import message

            message("Error", "TClonesArray::ExpandCreate", "n must be positive (%d)", count)
            return
        for gone in self._items[count:]:
            if gone is not None:
                delete(gone)
        del self._items[count:]
        self._kept = {at: held for at, held in self._kept.items() if at < count}
        self._changed()
        for index in range(len(self._items), count):
            self.ConstructedAt(index)

    def AbsorbObjects(self, other: Any, idx1: int | None = None,
                      idx2: int | None = None) -> None:  # fmt: skip
        """``AbsorbObjects(other[, idx1, idx2])``: another array's objects taken over here.

        The objects taken are the pointers, not copies, and they are put after the ones this
        array holds, so that a branch's array grows as more of a collection is read back. The
        other array keeps what was not taken, closed up over the slots the taken ones leave,
        which is how ``roottest``'s ``execTClonesArrayAbsorb`` comes to find 40 entries in the
        target and none in the source.

        ROOT declares this twice - once for everything the other array holds, once for the
        inclusive range of two indices - and has no third spelling, so one index alone is
        refused rather than quietly read as the range up to the end.
        """
        if other is None or other is self:
            return
        if (idx1 is None) != (idx2 is None):
            raise UnsupportedFeatureError(
                "AbsorbObjects takes every object another array holds, or an inclusive range of "
                "two indices, and one index alone is neither"
            )
        taken = _absorbed_range(other, idx1, idx2)
        if taken is None:
            return
        for obj in taken:
            self.AddAt(obj, len(self._items))


def _absorbed_range(other: Any, idx1: int | None, idx2: int | None) -> list[Any] | None:
    """The objects ``AbsorbObjects`` takes from ``other``, cut out of it - or none, with ROOT's
    error said, when what was asked for is not a range of its slots.

    ROOT's last index is the last object taken and not a count, which is why ``roottest``'s
    ``execTClonesArrayAbsorb`` spells the whole of an array as ``0`` to ``GetEntriesFast()-1``,
    and a last index before the first is refused rather than read as "to the end". An array
    holding nothing has no range to be wrong about, so ROOT says nothing about one.
    """
    count = other.GetEntriesFast()
    if count == 0:
        return None
    first = 0 if idx1 is None else int(idx1)
    last = count - 1 if idx2 is None else int(idx2)
    if first > last:
        _absorb_error("range is not valid: idx1>idx2")
        return None
    if last >= count:
        _absorb_error("range is not valid: idx2 out of bounds")
        return None
    if first < 0:
        _refused_index(first, count)
        return None
    taken: list[Any] = other._items[first : last + 1]
    del other._items[first : last + 1]
    for obj in taken:
        other._excluded(obj)
    other._kept = _renumbered(other._kept, first, last)
    other._changed()
    return taken


def _absorb_error(text: str) -> None:
    """ROOT's error for a range ``AbsorbObjects`` cannot take."""
    from .messages import message

    message("Error", "TClonesArray::AbsorbObjects", text)


def _refused_index(at: int, count: int) -> None:
    """ROOT's word on an index before the array, which it then reads anyway; nothing is taken."""
    from .messages import message

    message("Error", "TObjArray::operator[]", "index %d out of bounds (size: %d)", at, count)


def _renumbered(kept: dict[int, Any], idx1: int, idx2: int) -> dict[int, Any]:
    """The objects an array keeps for its slots once ``idx1`` to ``idx2`` have gone from it: the
    ones past them move down by as many slots as went, as the objects held there do."""
    moved = idx2 - idx1 + 1
    renumbered: dict[int, Any] = {}
    for at, obj in kept.items():
        if not idx1 <= at <= idx2:
            renumbered[at - moved if at > idx2 else at] = obj
    return renumbered


def _cleared(obj: Any, option: str) -> None:
    """One object of a clones array as ``Clear("C")`` leaves it for the next to use its slot."""
    obj.Clear(option)
    obj.ResetBit(TObject.kHasUUID)
    obj.ResetBit(TObject.kIsReferenced)
    obj.SetUniqueID(0)


class TObjLink:
    """``TObjLink``: one place in a :class:`TList`, and the ones either side of it."""

    def __init__(self, held: TSeqCollection, at: int) -> None:
        self._held, self._at = held, at

    def GetObject(self) -> Any:
        return self._held.At(self._at)

    def Next(self) -> TObjLink | None:
        at = self._at + 1
        if at >= len(self._held):
            return None
        return self._held._link(at) if isinstance(self._held, TList) else TObjLink(self._held, at)

    def Prev(self) -> TObjLink | None:
        at = self._at - 1
        if at < 0:
            return None
        return self._held._link(at) if isinstance(self._held, TList) else TObjLink(self._held, at)

    def GetOption(self) -> str:
        """The option the object was added to its list with, or none."""
        held = self._held
        return held.option_of(self.GetObject()) if isinstance(held, TList) else ""

    GetAddOption = GetOption


class TObjOptLink(TObjLink):
    """``TObjOptLink``: a link made with an option, even an empty one."""


class TIterator(TObject):
    """``TIterator``: ROOT's iterator protocol - ``Next()`` hands out the objects one at a
    time and ``None`` past the last, ``operator*`` reads the one just handed out, and
    ``Reset`` walks them again.

    ROOT's iterators keep the collection and a cursor into it; one here keeps the objects
    themselves, taken when the iterator was made, which walks the same and cannot trip over
    the collection changing under it. A collection says which iterator it makes: a
    ``TList`` a :class:`TListIter`, an array a :class:`TObjArrayIter`, a map the pairs of a
    :class:`TMapIter`.
    """

    CLASS_TITLE = "Iterator abstract base class"

    def __init__(self, collection: Any = None, items: Any = (), forward: bool = True) -> None:
        super().__init__()
        self._collection = collection
        self._forward = bool(forward)
        self._items = list(items)[:: 1 if self._forward else -1]
        self._at = -1

    def Next(self) -> Any:
        """The next object, or ``None`` once there are no more - where the walk stays, so
        that ``operator*`` asks for one past the end and gets nothing."""
        self._at += 1
        return self._items[self._at] if self._at < len(self._items) else None

    def __call__(self) -> Any:
        """``operator*``: the object the walk is at, which is the one ``Next`` gave last."""
        return self._items[self._at] if 0 <= self._at < len(self._items) else None

    def Reset(self) -> None:
        """``Reset``: back to before the first object, so that the walk hands them all out
        again."""
        self._at = -1

    def Skip(self, count: int = 1) -> None:
        """``Skip(n)``: ``Next`` n times without keeping what it gives."""
        for _ in range(max(int(count), 0)):
            self.Next()

    def GetCollection(self) -> Any:
        return self._collection

    def GetOption(self) -> str:
        return ""

    def __iter__(self) -> Iterator[Any]:
        return self

    def __next__(self) -> Any:
        found = self.Next()
        if found is None:
            raise StopIteration
        return found

    def __eq__(self, other: object) -> bool:
        """``operator==``: two walks are the same when they are at the same place."""
        if not isinstance(other, TIterator):
            return NotImplemented
        return self._items == other._items and self._at == other._at

    def __ne__(self, other: object) -> bool:
        same = self.__eq__(other)
        return same if same is NotImplemented else not same

    __hash__ = TObject.__hash__

    def _destruct(self) -> None:
        """``~TIterator``: a walk holds nothing of its own to release."""


class TCollectionIter(TIterator):
    """``TCollectionIter``: a walk over any collection, the one it makes when it has no
    iterator of its own."""

    CLASS_TITLE = "Collection iterator"

    def __init__(self, collection: Any = None, dir: bool = True) -> None:
        held = [] if collection is None else list(collection)
        super().__init__(collection, held, dir)


class TListIter(TCollectionIter):
    """``TListIter``: a walk over a linked list, forward or back."""

    CLASS_TITLE = "Linked list iterator"


class TObjArrayIter(TCollectionIter):
    """``TObjArrayIter``: a walk over an array's objects, which leaves its empty slots out
    as ROOT's does."""

    CLASS_TITLE = "Object array iterator"

    def __init__(self, collection: Any = None, dir: bool = True) -> None:
        held = [] if collection is None else [item for item in collection if item is not None]
        super(TCollectionIter, self).__init__(collection, held, dir)


class THashTableIter(TCollectionIter):
    """``THashTableIter``: a walk over a hash table's objects."""

    CLASS_TITLE = "Iterator of hash table"


class TMapIter(TIterator):
    """``TMapIter``: a walk over a map, which hands out its ``TPair``s."""

    CLASS_TITLE = "Iterator of map"

    def __init__(self, collection: Any = None, dir: bool = True) -> None:
        held = [] if collection is None else list(collection)
        super().__init__(collection, held, dir)

    def GetValue(self) -> Any:
        """``GetValue``: the value of the pair the walk is at, which is the last it gave."""
        pair = self.__call__()
        return None if pair is None else pair.Value()


class TIter:
    """``TIter``: ``Next()`` through a collection, ``None`` at the end, as ROOT's is.

    ROOT's ``TIter`` is a wrapper that owns the ``TIterator`` its collection made, deletes
    it when the wrapper is destroyed, and replaces it - deleting the one it held - when
    another iterator is assigned to it. So does this one: ``_destruct`` deletes what it
    holds, which is what ``delete p`` on one of ROOT's iterators does, and the wrapper is
    what a macro's ``TIter iter(&lst)`` holds.

    A Python list, dict or ``None`` is wrapped in a walk over the objects it has, which is
    how a walk of things that are not a collection is spelled here.
    """

    def __init__(self, collection: Any, dir: bool = True) -> None:
        self._iterator = _held_iterator(collection, dir)

    def Reset(self) -> None:
        if self._iterator is not None:
            self._iterator.Reset()

    def Next(self) -> Any:
        """The next object, or ``None`` once there are no more."""
        return None if self._iterator is None else self._iterator.Next()

    def __call__(self) -> Any:
        return self.Next()

    def __iter__(self) -> Iterator[Any]:
        return self

    def __next__(self) -> Any:
        found = self.Next()
        if found is None:
            raise StopIteration
        return found

    def GetCollection(self) -> Any:
        return None if self._iterator is None else self._iterator.GetCollection()

    def _destruct(self) -> None:
        """``~TIter``: the iterator this wrapper holds is deleted with it."""
        from ...pycxx.runtime.objects import delete

        held, self._iterator = self._iterator, None
        if held is not None:
            delete(held)

    def __del__(self) -> None:
        if not getattr(self, "_cxx_released", False) and not getattr(self, "_torn", False):
            self._torn = True
            self._destruct()


class TIterCategory(TIter):
    """``TIterCategory<TList>``: a ``TIter`` the standard algorithms can be handed.

    ROOT's adds the ``iterator_traits`` an algorithm asks for, and the two ends: ``Begin``
    puts the walk *at* the first object, where a plain ``TIter`` stands before it, and
    ``End`` is the walk over nothing that every walk past its last object compares equal to.
    An algorithm therefore starts with the object the walk is at.
    """

    def Begin(self) -> TIterCategory:
        """``Begin``: the walk, moved to its first object."""
        self.Reset()
        self.Next()
        return self

    @staticmethod
    def End() -> TIterCategory:
        return TIterCategory(None)

    def __iter__(self) -> Iterator[Any]:
        held = None if self._iterator is None else self._iterator()
        while held is not None:
            yield held
            held = self.Next()

    def __class_getitem__(cls, collection: Any) -> type[TIterCategory]:
        """``TIterCategory<TList>``: one walk serves every collection's iterator."""
        return cls


def _held_iterator(collection: Any, dir: bool = True) -> TIterator | None:
    """The iterator a ``TIter`` holds for what it was given: a collection's own, an
    iterator's as it is, and anything else wrapped in a walk over its objects."""
    if isinstance(collection, TIterator):
        return collection
    if isinstance(collection, TCollection):
        return collection.MakeIterator(dir)
    if collection is None:
        return None
    return TIterator(None, list(collection), dir)


class THashTable(TCollection):
    """``THashTable``: a collection found by hash - held in order here, which finds the same."""

    CLASS_TITLE = "A hash table"

    def Empty(self) -> bool:
        """``Empty``: does the table hold nothing? - ROOT's name for it, beside ``IsEmpty``."""
        return self.IsEmpty()

    def MakeIterator(self, dir: bool = True) -> TIterator:
        """``MakeIterator``: ROOT's hash table makes a ``THashTableIter``."""
        return THashTableIter(self, dir)


def _text(other: Any) -> str | None:
    """What a ``TObjString`` is compared with as a string - a string, a ``TString`` or
    another ``TObjString`` - or ``None`` for anything else, which it is never equal to."""
    return str(other) if isinstance(other, (str, TObjString, TString)) else None


class TObjString(TNamed):
    """``TObjString``: a string that can be kept in a collection, compared and measured as
    its string is, and shown as Python shows a string."""

    CLASS_TITLE = "Collectable string class"

    def __init__(self, text: Any = "") -> None:
        super().__init__(str(text), "")

    def GetTitle(self) -> str:
        """``TObject::GetTitle``: what the class is, a ``TObjString`` having no title itself."""
        return self.CLASS_TITLE

    def GetString(self) -> TString:
        """``GetString``: the string, a ``const TString &`` in ROOT, which answers ``Data``."""
        return TString(self.GetName())

    def Print(self, *rest: Any) -> None:
        """``Print``: ``TObjString = two``, as ROOT's ``TObjString::Print`` writes it.

        Its parent's listing - ``OBJ: TObjString\ttwo\t`` - is the one every ``TNamed`` answers,
        and ROOT's own override for this class is this one line, so a macro that prints a
        ``TObjString`` reads its string and nothing else.
        """
        print(f"TObjString = {self.GetName()}")

    def String(self) -> TString:
        """``String``: the string, as ROOT's ``const TString &`` - a ``TString`` rather than a
        Python string, so that ``String() + "*"`` is a ``TString`` too and answers ``Data``."""
        return TString(self.GetName())

    def SetString(self, text: Any) -> None:
        self.SetName(text)

    def __str__(self) -> str:
        return self.GetName()

    def __repr__(self) -> str:
        return repr(self.GetName())

    def __len__(self) -> int:
        return len(self.GetName())

    def __eq__(self, other: object) -> bool:
        return str(self) == _text(other)

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __lt__(self, other: Any) -> bool:
        return str(self) < str(other)

    def __le__(self, other: Any) -> bool:
        return str(self) <= str(other)

    def __gt__(self, other: Any) -> bool:
        return str(self) > str(other)

    def __ge__(self, other: Any) -> bool:
        return str(self) >= str(other)

    def __hash__(self) -> int:
        return hash(self.GetName())


class TPair(TObject):
    """``TPair``: one entry of a ``TMap``, the key object and the value it holds.

    ROOT calls a pair after its key, which is how a ``TMap`` finds the pair of a key at
    all: the table of pairs hashes and compares what each pair is called.
    """

    CLASS_TITLE = "Pair of objects"

    def __init__(self, key: Any = None, value: Any = None) -> None:
        super().__init__()
        self._key = key
        self._value = value

    def GetName(self) -> str:
        """The key's name: a pair with no key has none, as ROOT's has."""
        return self._key.GetName() if self._key is not None else ""

    def GetTitle(self) -> str:
        return self.GetName()

    def Key(self) -> Any:
        return self._key

    def Value(self) -> Any:
        return self._value

    def SetKey(self, key: Any) -> None:
        self._key = key

    def SetValue(self, value: Any) -> None:
        self._value = value

    def IsSortable(self) -> bool:
        return True

    def Compare(self, obj: Any) -> int:
        """By key name, as ROOT compares the pairs of a map."""
        return int(self.GetName() > obj.GetName()) - int(self.GetName() < obj.GetName())


class TMap(THashTable):
    """``TMap``: a collection of ``TPair``s, looked up by key.

    ROOT keeps the pairs of a map in a ``THashTable``, so it hands them back in bucket
    order; here they are held in the order they were added, as the hash tables above are,
    which answers the same lookups and walks the same pairs.
    """

    CLASS_TITLE = "Map with keys and values"

    def __init__(self, name: Any = None, *rest: Any) -> None:
        """``TMap()``, or ``TMap(name)``: ROOT names a map after the object it is given,
        and a table held in order has no use for the capacity and load factor a hash of
        buckets takes."""
        super().__init__()
        if isinstance(name, TObject):
            self.SetName(name.GetName())
        elif name is not None:
            self.SetName(name)
        #: ROOT's ``fOwnKeys`` and ``fOwnValues``, which a map is told by
        #: :meth:`SetOwnerKeyValue`: a map is often keyed by an object it made and valued by
        #: one somebody else owns, so neither goes with it until it is told.
        self._own_keys = False
        self._own_values = False

    def SetOwnerKeyValue(self, ownKeys: bool = True, ownValues: bool = True) -> None:
        """``SetOwnerKeyValue(ownKeys, ownValues)``: which of the two a map deletes with it.

        ``roottest``'s ``TMap`` deletes a map each of the four ways it can be told and asks
        whether the key and the value are still there, which is why the two words are kept
        apart rather than folded into the collection's own ``SetOwner``.
        """
        self._own_keys, self._own_values = bool(ownKeys), bool(ownValues)

    def Add(self, obj: Any, opt: Any = None) -> None:
        """``Add(key, value)``: a new pair at the end - or, when a pair with that key is
        already there, that pair's value replaced, as ROOT's own ``Add`` does. The second
        word is the value, since the option a collection's ``Add`` takes says nothing about
        a map."""
        found = self.FindObject(obj)
        if found is None:
            pair = TPair(obj, opt)
            self._items.append(pair)
            self._included(pair)
        else:
            found.SetValue(opt)

    def MakeIterator(self, dir: bool = True) -> TIterator:
        """``MakeIterator``: a map's walk hands out its ``TPair``s, as ROOT's does."""
        return TMapIter(self, dir)

    def Put(self, key: Any, value: Any) -> None:
        """``Put``: ROOT's old name for ``Add``, which it keeps as the same call."""
        self.Add(key, value)

    def FindObject(self, key: Any) -> Any:
        """The pair of ``key`` - by name for a string, else the key object itself - or
        ``None`` when the map holds no such key."""
        called = _text(key)
        if called is not None:
            return next((pair for pair in self._items if pair.GetName() == called), None)
        return next((pair for pair in self._items if pair.Key() is key), None)

    def GetValue(self, key: Any) -> Any:
        """``GetValue(key)``: the value that key holds, or ``None`` for a key not held."""
        found = self.FindObject(key)
        return None if found is None else found.Value()

    def GetKey(self, value: Any) -> Any:
        """``GetKey(value)``: the key of the entry that holds ``value`` - by name for a
        string, else the value object itself - or ``None``."""
        found = self._holding(value)
        return None if found is None else found.Key()

    def _holding(self, value: Any) -> TPair | None:
        """The pair whose value is ``value``, compared as ``GetValue``'s keys are: by the
        name a string gives it, else by being that object."""
        called = _text(value)
        if called is not None:
            return next((pair for pair in self._items if _named(pair.Value(), called)), None)
        return next((pair for pair in self._items if pair.Value() is value), None)

    def Remove(self, key: Any) -> Any:
        """``Remove(key)``: the pair taken out of the map, handing back the key it held as
        ROOT does, or ``None`` when no entry has that key."""
        found = self.FindObject(key)
        if found is None:
            return None
        self._items.remove(found)
        self._excluded(found)
        return found.Key()

    def Delete(self, option: str = "") -> None:
        """``Delete``: the map emptied, and the keys and the values it was told it owns
        deleted with them - either of the two on its own when only one was asked for."""
        from ...pycxx.runtime.objects import delete

        for pair in self._items:
            if self._own_keys and pair.Key() is not None:
                delete(pair.Key())
            if self._own_values and pair.Value() is not None:
                delete(pair.Value())
        self.Clear()

    def _destruct(self) -> None:
        """``delete map``: what the map owns goes with it, whether or not the collection
        itself was made an owner - ROOT's two flags are its own, not ``fOwner``'s."""
        self.Delete()
        if self.TestBit(TObject.kMustCleanup):
            _remove_if_needed(self, TObject.Hash(self))

    def __getitem__(self, key: Any) -> Any:
        return self.GetValue(key)

    def __call__(self, key: Any) -> Any:
        return self.GetValue(key)
