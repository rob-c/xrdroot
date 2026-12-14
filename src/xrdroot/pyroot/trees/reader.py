"""``TTreeReader``, ``TTreeReaderValue`` and ``TTreeReaderArray``: a tree walked entry by entry.

    >>> reader = TTreeReader("ntuple", f)                          # doctest: +SKIP
    >>> px = TTreeReaderValue['float'](reader, "px")               # doctest: +SKIP
    >>> while reader.Next():                                       # doctest: +SKIP
    ...     h.Fill(px.__deref__())          # *px in C++; px.Get()[0] as PyROOT has it

A numeric value's ``Get()`` is a bound pointer into its branch buffer, so
``px.Get()[0]`` reads or writes that value. A branch of a class C++ declared
reads as an object of that class made from the entry - ROOT's reader hands a
macro the object the branch holds - so ``r->ToString()``, which the translation
writes as ``r.ToString()``, is the class's own method; ``__deref__()`` - C++'s
``*px`` - is the number or that object. An array reads as a sequence:
``len``, ``[i]``, iteration, ``GetSize()``. Each is read from the tree's own
block of entries, so a loop over a reader costs what a loop of ``GetEntry`` does.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator, Mapping
from typing import Any

import numpy as np

from ..core.declared import made_from
from ..core.files import items_dressed
from ..core.genvector import four_vector
from ._base import _TObjectLike
from .core import python_value
from .layout import element_class
from .readerbuffer import ReaderBuffer, buffer_for

__all__ = ["TTreeReader", "TTreeReaderValue", "TTreeReaderArray"]

#: ``TTreeReader::EEntryStatus``: what ``SetEntry`` says.
ENTRY_VALID, ENTRY_NO_TREE, ENTRY_BEYOND_END = 0, 2, 7


def _unqualified(leaf: Any) -> str:
    """A leaf's name without the branch it is under: ``fPx`` for ``C1.fPx``."""
    return str(leaf.column).rsplit(".", 1)[-1]


def _container_of(spelled: Any, value: Any) -> Any:
    """The standard container ``spelled`` names - a class this kit makes, or a C++ name -
    made to hold the value a branch read, or ``None`` when the name is no container.

    A branch of a container reads back as the plainest thing that holds its items: a
    ``dict`` for a map written whole, a ``list`` of its rows for a container of pairs,
    a ``dict`` of each member's rows for one written split. What a ``TTreeReaderValue``
    was declared to hold is the container itself, so the rows are zipped back into the
    items they were - the very container a macro's is, which is what a comparison
    against the one in memory compares.
    """
    from ...cppstd.containers import class_for, is_container_class

    name = spelled if isinstance(spelled, str) else str(getattr(spelled, "__cpp_name__", ""))
    found = class_for(name) if name else None
    if found is None or not is_container_class(name):
        return None  # a class a reader names, or a name no one declared: no container's
    if isinstance(value, list):
        return items_dressed(name, found(value))
    if hasattr(type(value), "__cpp_name__"):
        # A container the branch dressed the value as - a vector the leaf said it was -
        # which the declared type may name another: rebuilt from its items either way.
        return items_dressed(name, found(value))
    made = _mapped_of(found, value)
    return None if made is None else items_dressed(name, made)


def _mapped_of(found: Any, value: Mapping[str, Any]) -> Any:
    """A container made to hold a mapping's rows: a split branch's members zipped into the
    items they were, or a map written whole, its pairs as they read.

    A split container's rows are told from any other mapping of arrays by their keys being
    the two members the container's items are rows of - a class's own members read as a
    row are another dict of arrays, and a map of containers a third, and neither is a
    container's items waiting to be zipped.
    """
    rows_of = list(value.values())
    if not rows_of or not all(isinstance(one, np.ndarray) for one in rows_of):
        return found(value.items())
    names = _row_names(found)
    if names is None or list(value) != list(names):
        return None
    return _zipped_rows(found, names, rows_of)


def _zipped_rows(found: Any, names: tuple[str, str], rows_of: list[Any]) -> Any:
    """The items of a split container, zipped back from its members' rows - which the rows
    only are when every member's is as long as the others'."""
    if len({len(one) for one in rows_of}) != 1:
        return None
    element = getattr(found, "element", None)
    if str(names[0]).startswith("_"):
        assert element is not None, found  # the complex its rows are the parts of
        return found([element(*one) for one in zip(*rows_of, strict=True)])
    return found(list(zip(*rows_of, strict=True)))


def _row_names(found: Any) -> tuple[str, str] | None:
    """The two members the items of ``found`` are rows of, if its items are rows of two.

    A map's items are pairs of its key and value; a sequence of complexes holds the two
    numbers its streamer writes one as; a sequence of pairs, the pair's own two.
    """
    if getattr(found, "kinds", None) is not None:
        return ("first", "second")
    element = getattr(found, "element", None)
    spelled = str(getattr(element, "__cpp_name__", ""))
    if spelled.startswith("complex<"):
        return ("_real", "_imag")
    if spelled.startswith("pair<"):
        return ("first", "second")
    return None


def _ambiguous(name: str) -> None:
    """ROOT's ``AddReader`` warning: one name, several branches, and the first one read."""
    print(f"Warning in <AddReader>: Ignored branch {name} because a branch with the same name "
          f"already exists. TTreeReader requires an unique name for the branches. You may "
          f"need to put a dot at the end of the name of top-level branches.", file=sys.stderr)


def _tree_of(tree: Any, where: Any) -> Any:
    """The tree a reader walks: a tree, or a tree's name and the file or directory it is in."""
    from . import wrap

    if not isinstance(tree, str):
        return tree if hasattr(tree, "_batch") else wrap(tree)
    if where is None:
        raise ValueError(
            f"a TTreeReader of {tree!r} needs the file it is in, as in TTreeReader({tree!r}, f)"
        )
    if isinstance(where, str):
        from ...file import open_root

        where = open_root(where)
    found = where.Get(tree) if hasattr(where, "Get") else where[tree]
    return found if hasattr(found, "_batch") else wrap(found)


class _ReaderIterator:
    """Random-access iterator returned by ``TTreeReader::begin`` / ``end``."""

    def __init__(self, reader: TTreeReader, entry: int) -> None:
        self._reader = reader
        self._entry = int(entry)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _ReaderIterator) and self._entry == other._entry

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    def __sub__(self, other: _ReaderIterator) -> int:
        return self._entry - other._entry

    def __add__(self, delta: int) -> _ReaderIterator:
        return _ReaderIterator(self._reader, self._entry + int(delta))

    def __iadd__(self, delta: int) -> _ReaderIterator:
        self._entry += int(delta)
        return self

    def _deref(self) -> int:
        return self._entry


class TTreeReader(_TObjectLike):
    """``TTreeReader``: see the module's docstring."""

    _classname = "TTreeReader"

    def __init__(self, tree: Any = None, where: Any = None, entrylist: Any = None) -> None:
        super().__init__()
        self._tree = None if tree is None else _tree_of(tree, where)
        self._entry = -1
        self._begin, self._end = 0, -1
        self._list = entrylist

    def __iter__(self) -> Iterator[int]:
        while self.Next():
            yield self._entry

    def begin(self) -> _ReaderIterator:
        """``TTreeReader::begin``: iterator at the first entry of the reader's range."""
        return _ReaderIterator(self, self._begin)

    def end(self) -> _ReaderIterator:
        """``TTreeReader::end``: past-the-end iterator for the reader's entry range."""
        return _ReaderIterator(self, self._stop())

    def _stop(self) -> int:
        total = self.GetEntries()
        return total if self._end < 0 else min(self._end, total)

    def Next(self) -> bool:
        """Move to the next entry; whether there was one."""
        return self.SetEntry(max(self._entry + 1, self._begin)) == ENTRY_VALID

    def SetEntry(self, entry: int) -> int:
        """Make ``entry`` the current one; ``0``, ``kEntryValid``, if it is there."""
        self._entry = int(entry)
        if self._tree is None:
            return ENTRY_NO_TREE
        if not 0 <= self._entry < self._stop():
            return ENTRY_BEYOND_END
        number = self._entry if self._list is None else self._list.GetEntry(self._entry)
        self._tree._read_entry = int(number)
        return ENTRY_VALID

    def SetLocalEntry(self, entry: int) -> int:
        """``SetLocalEntry``: make entry ``entry`` of the file being read the current one - the
        number a selector's ``Process`` is told."""
        return self.SetEntry(int(entry) if self._tree is None else self._tree._in_chain(int(entry)))

    def SetEntriesRange(self, begin: int, end: int = -1) -> int:
        """Walk only entries ``begin`` up to ``end``, ``-1`` meaning to the last."""
        self._begin, self._end = int(begin), int(end)
        self._entry = int(begin) - 1
        return ENTRY_VALID

    def Restart(self) -> None:
        self._entry = self._begin - 1

    def GetCurrentEntry(self) -> int:
        return self._entry

    def GetEntries(self, force: bool = False) -> int:
        if self._tree is None:
            return 0
        return int(self._tree.GetEntries() if self._list is None else self._list.GetN())

    def GetTree(self) -> Any:
        return self._tree

    def SetTree(self, tree: Any, where: Any = None) -> None:
        self._tree = None if tree is None else _tree_of(tree, where)  # a worker's, at first
        self._entry = self._begin - 1

    def IsChain(self) -> bool:
        return self._tree is not None and self._tree.ClassName() == "TChain"


def _unflattened(row: Mapping[str, Any], branch: str = "") -> dict[str, Any]:
    """The members of an object a file split, as the class nests them: by their own names.

    A split branch names each member's after itself - ``b1.time`` under ``b1.`` - those of a
    member of a class after that member, ``in.a``, with no level of their own for it, and an
    array's with its dimensions, ``m_a[3]``.
    """
    own = branch.rstrip(".") + "."
    made: dict[str, Any] = {}
    for key, value in row.items():
        *path, name = key.removeprefix(own).partition("[")[0].split(".")
        holder = made
        for step in path:
            holder = holder.setdefault(step, {})
        holder[name] = _unflattened(value) if isinstance(value, Mapping) else value
    return made


class _Read:
    """What a value and an array share: the reader, the branch, and its value now."""

    #: The C++ type asked for, when the class was made for one.
    _type: Any = None

    def __class_getitem__(cls, kind: Any) -> type:
        return type(f"{cls.__name__}<{kind}>", (cls,), {"_type": kind})

    def __init__(self, reader: TTreeReader, name: str) -> None:
        self._reader = reader
        self._name = str(name)
        self._leaf: Any = None
        #: The branch the name is, if it is one: what says which class its objects are.
        self._branch: Any = None
        self._resolved = False
        self._attach()

    def _attach(self) -> None:
        """Find the branch this name reads, now that the reader has a tree.

        ROOT's skeleton builds its readers in the class's constructor, before ``Init``
        gives the reader the tree - the member initializers name only the reader and a
        branch - so a reader of a tree it does not have yet resolves at the first read.
        The name may also be one several branches share, which ROOT's reader resolves to
        the first of them and warns about, as its ``AddReader`` does.
        """
        tree = self._reader._tree
        if self._resolved or tree is None:
            return
        leaf = self._found(tree)
        self._branch = None if leaf is None else tree._branch_info(self._name)
        self._leaf = leaf
        self._resolved = True

    def _direct_matches(self, tree: Any) -> list[Any]:
        """Leaves matching ``self._name`` by column, leaf name, or ``branch.leaf`` spelling."""
        return [
            one for one in tree._leaves()
            if self._name in (one.column, one.name, f"{one.branch.rstrip('.')}.{one.name}")
        ]

    def _found(self, tree: Any) -> Any:
        """The leaf this name reads, warning when several branches hold one of that name."""
        leaf = tree._leaf_info(self._name)
        matches = self._direct_matches(tree)
        if leaf is None and matches:
            leaf = matches[0]
        if leaf is None:
            # A name of the leaf alone, which a split branch of objects names twice: ROOT
            # reads the first branch that holds one of that name.
            matches = [one for one in tree._leaves() if _unqualified(one) == self._name]
            leaf = matches[0] if matches else None
        if leaf is None:
            raise KeyError(
                f"the tree {tree.GetName()!r} has no branch called {self._name!r} to read"
            )
        if len(matches) > 1:
            _ambiguous(self._name)
        return leaf

    def _value(self) -> Any:
        self._attach()
        tree = self._reader._tree
        if tree is None or tree._read_entry < 0:
            raise ValueError(
                f"{self._name!r} has no value until the reader is at an entry; call Next first"
            )
        held = self._buffer()
        return held.read(tree._read_entry) if held is not None else tree._current(self._leaf.column)

    def _object_value(self) -> Any:
        """What the branch holds at the reader's entry, as PyROOT hands it over: an object of
        the class the branch holds when C++ declared that class - ROOT's reader hands a macro
        the ``ArrayHolder`` itself, so that ``r->ToString()`` runs the class's own method -
        and otherwise, or when the class was never declared here, what it gave before."""
        value = python_value(self._value(), self._leaf)
        if self._branch is None:
            return value
        if isinstance(value, (Mapping, list)) or hasattr(type(value), "__cpp_name__"):
            # A container of any kind - the rows a whole branch gave, the members a split
            # one did, or the very container the leaf dressed the value as - is asked what
            # the reader was declared for before it is handed over.
            if isinstance(value, Mapping) and self._branch.children:
                value = _unflattened(value, self._branch.name)
            made = self._made(value)
            return value if made is None else made
        return value

    def _made(self, value: Any) -> Any:
        """The object a branch's value is handed over as, or ``None`` for the value itself.

        The class is the one the reader was declared for, which is what ROOT types its
        reader from: a branch split out of a class carries the class it was split from -
        ``ClassB`` for the branch of its member ``fC``, whose own type is ``ClassC`` -
        so a reader declared ``TTreeReaderValue<ClassC>`` must hand out a ``ClassC``.
        The branch's own ``fClassName`` is the answer only when the declared type names
        no class of this session, which a numeric reader's ``T`` never does.

        A container is the container the reader was declared for, before the branch's
        own class is asked: ROOT types its reader's ``Get`` by the template argument, so a
        ``TTreeReaderValue<std::list<double>>`` hands out a ``list<double>`` even when
        the branch's own class is another container that holds the same values.
        """
        spelled = self._type if isinstance(self._type, str) else ""
        made = made_from(spelled, value) if spelled else None
        if made is None:
            made = _container_of(self._type, value)
        if made is None:
            made = made_from(self._branch.classname, value)
        if made is None:
            made = _container_of(self._branch.classname, value)
        return made

    def _buffer(self) -> ReaderBuffer | None:
        tree = self._reader._tree
        return buffer_for(tree, self._leaf) if tree is not None and self._leaf is not None else None

    def IsValid(self) -> bool:
        self._attach()
        return self._leaf is not None

    def GetBranchName(self) -> str:
        return self._name


class TTreeReaderValue(_Read):
    """``TTreeReaderValue<T>``: one branch's value at the reader's entry."""

    def Get(self) -> Any:
        """A numeric branch's writable pointer, or the existing object/collection value."""
        # The read runs before the buffer check: it is what moves the current entry into
        # the borrowed storage the pointer then exposes.
        value = self._object_value()
        held = self._buffer()
        if held is not None:
            return held.reference()
        return value

    def __deref__(self) -> Any:
        """C++'s ``*value``: the number itself, or the object."""
        return self._object_value()

    def __getattr__(self, name: str) -> Any:
        """``r->ToString()``: C++'s ``operator->`` of a value reader is the object the branch
        holds, and the translation writes a member or method of it on the reader, so a name
        the reader does not have is the object's. A name of the reader's own - ``Get``,
        ``value``, ``IsValid`` - is found before this runs; a private one is never the
        object's and is refused here, without reading an entry."""
        if name.startswith("_"):
            raise AttributeError(f"{type(self).__name__} has no attribute {name!r}")
        return getattr(self.__deref__(), name)

    _cint_cell = True

    @property
    def value(self) -> Any:
        return self.__deref__()

    @value.setter
    def value(self, value: Any) -> None:
        self._value()
        held = self._buffer()
        if held is None:
            raise TypeError("a mutable reader value needs a fixed numeric leaf")
        held.write(0, value)

    def __float__(self) -> float:
        return float(self.__deref__())

    def __int__(self) -> int:
        return int(self.__deref__())


class TTreeReaderArray(_Read):
    """``TTreeReaderArray<T>``: one branch's collection at the reader's entry, as a sequence."""

    def _items(self) -> Any:
        self._attach()
        value = self._value()
        if isinstance(value, Mapping):
            return self._whole(value) if set(value) == {"This"} else self._members(value)
        return np.asarray(value).reshape(-1)

    def _whole(self, value: Mapping[str, Any]) -> list[Any]:
        """``arr[i]`` of a collection the file streamed as one value, rather than split.

        A branch of a ``std::vector`` its writer did not split holds its elements in the
        block the file's streamer information names ``This``, each an element's own
        members; ROOT's reader hands a macro the objects, so each record is made into one.
        """
        held = element_class(self._branch, self._leaf)
        elements = []
        for row in value["This"]:
            made = made_from(held, row)
            elements.append(row if made is None else made)
        return elements

    def _members(self, value: Mapping[str, Any]) -> list[Any]:
        """``arr[i]`` of a branch of objects: element ``i``, made from its members' values.

        A collection of a class this session declared reads as its members' columns; ROOT's
        reader hands a macro the objects, so ``arr[i].fPosX`` is the member's value at that
        index. GenVector's four-vectors are made as this session's ``PxPyPzEVector`` and its
        kin, and a class that was never declared here keeps the mapping it came as.
        """
        columns = [item for item in value.values() if hasattr(item, "__len__")]
        length = max((len(item) for item in columns), default=0)
        held = element_class(self._branch, self._leaf)
        elements = []
        for index in range(length):
            members = {name: (item[index] if hasattr(item, "__len__") else item)
                       for name, item in value.items()}
            made = made_from(held, members)
            if made is None:
                made = four_vector(held, members)
            elements.append(members if made is None else made)
        return elements

    def __len__(self) -> int:
        return len(self._items())

    def __getitem__(self, index: Any) -> Any:
        found = self._items()[index]
        return found.item() if isinstance(found, np.generic) else found

    def __setitem__(self, index: Any, value: Any) -> None:
        self._cint_ref(index).value = value

    def _cint_ref(self, index: Any) -> Any:
        self._value()
        held = self._buffer()
        if held is None:
            raise TypeError("a mutable reader array needs a fixed numeric leaf")
        return held.reference(index)

    def __iter__(self) -> Iterator[Any]:
        items = self._items()
        return iter(items if isinstance(items, list) else items.tolist())

    def GetSize(self) -> int:
        return len(self)

    size = GetSize

    def IsEmpty(self) -> bool:
        return len(self) == 0

    def At(self, index: int) -> Any:
        return self[index]
