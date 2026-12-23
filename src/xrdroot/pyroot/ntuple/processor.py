"""``RNTupleProcessor``: several RNTuples read as one - one after another, or side by side.

A chain, ``CreateChain(specs)``, reads RNTuples one after another, its
entries numbered on across them; a join, ``CreateJoin(primary, auxiliary,
joinFields)``, reads the primary's entries and with each the auxiliary
entry whose join fields hold the same values, its fields named
``auxiliary.field``. ``RequestField<T>(name)`` hands out the holder the
current entry's value is put in as the processor is iterated, and says -
with ``HasValue()`` - whether the entry being processed has a value for
that field at all: a chained RNTuple may not have the field, and a join
may find no entry in the auxiliary.

The RNTuples a processor reads are named by ``RNTupleOpenSpec``\\ s: a name
and either the file it is in or an open directory holding it, so a
``TMemFile`` an RNTuple was just written into is read back the same way.

A processor is itself one of those parts: ``Create(spec)`` makes one of a
single RNTuple, and a chain or a join takes processors where it takes specs,
so a chain of joins or a join of chains reads as ROOT composes them. A part
the program named - ``Create(spec, "name")`` - is the prefix a join puts on
its fields, and the box ``PrintStructure`` draws for it.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ...cppstd.streams import cout
from ...pycxx.runtime.objects import held as _held
from ..core.objects import typed
from .fields import field_type
from .model import RException
from .reading import VOID_TYPES, RNTupleReader, _load

__all__ = [
    "RNTupleOpenSpec",
    "RNTupleProcessor",
    "RNTupleProcessorOptionalPtr",
    "RNTupleProcessorProvenance",
]

#: ``ROOT::kInvalidNTupleIndex``: what a load that found no such entry answers.
kInvalidNTupleIndex = 2**64 - 1

#: The most join fields an RNTuple join may be told to match on: ROOT keeps a table of
#: at most this many keys' values, so a wider join is refused rather than scanned.
MAX_JOIN_FIELDS = 4

#: The width of one box ``PrintStructure`` draws, and the room its text has inside it.
BOX_WIDTH = 31
BOX_TEXT = BOX_WIDTH - 4


class RNTupleProcessorProvenance:
    """``RNTupleProcessorProvenance``: which processor a field of the entry came from.

    A processor's entry is filled by each of the processors it is made of, and
    this says which one a value is from - a chain's member, or a join's
    auxiliary, with the position it holds there. Nothing here reads it, the
    entries being loaded field by field; it exists because a program that drives
    a processor's loading itself hands one in.
    """

    def __init__(self, number: Any = 0, entries: Any = None) -> None:
        self.fNumber, self.fEntries = int(number), dict(entries or {})


class RNTupleOpenSpec:
    """``RNTupleOpenSpec``: an RNTuple's name, and the file or directory it is in."""

    def __init__(self, name: Any, storage: Any) -> None:
        self.fNTupleName = str(name)
        #: The file's path, or the open directory - a ``TFile``, a ``TMemFile`` - holding it.
        self.fStorage = storage if not isinstance(storage, bytes) else str(storage)

    def __repr__(self) -> str:
        return f"<RNTupleOpenSpec {self.fNTupleName!r} in {self.fStorage!r}>"


def _spec(given: Any) -> RNTupleOpenSpec:
    """An open spec, from one or from its braced ``{name, storage}``."""
    if isinstance(given, RNTupleOpenSpec):
        return given
    name, storage = given
    return RNTupleOpenSpec(name, storage)


def _reader(spec: RNTupleOpenSpec) -> RNTupleReader:
    """An RNTuple read from the file or the open directory its spec names."""
    return RNTupleReader.Open(spec.fNTupleName, spec.fStorage)


def _has(reader: RNTupleReader, name: str) -> bool:
    """Whether the RNTuple has that field - the reader's own names, dotted for a member."""
    if name in reader._ntuple:
        return True
    head, dot, rest = name.partition(".")
    return bool(dot) and head in reader._ntuple and f"{head}.{rest}" in reader._ntuple


class RNTupleProcessorOptionalPtr:
    """``RNTupleProcessorOptionalPtr<T>``: one field of the entry being processed.

    ``HasValue()`` says whether the entry has a value for it at all; ``*p`` - a
    Python ``deref`` - reads it, and ``BindRawPtr`` points the field at a value
    of the program's own instead of the one the processor holds.
    """

    #: What tells the macro runtime's ``deref`` that ``*p`` is this holder's value.
    _cint_cell = True

    def __init__(self, holder: Any, name: str) -> None:
        self._holder, self._name = holder, name
        #: Whether the holder holds a value of the entry being processed.
        self._valid = False
        #: A program's own pointer, which the field's values are put in instead.
        self._bound: Any = None

    def __repr__(self) -> str:
        state = "valid" if self._valid else "absent"
        return f"<RNTupleProcessorOptionalPtr {self._name!r}, {state}>"

    @property
    def value(self) -> Any:
        """``*p``: what the field's holder holds."""
        return _value_of(self._bound if self._bound is not None else self._holder)

    def HasValue(self) -> bool:
        return self._valid

    def GetPtr(self) -> Any:
        """``GetPtr()``: the holder of the current entry's value - the bound one, if any."""
        return None if not self._valid else self._bound or self._holder

    def GetRawPtr(self) -> Any:
        """``GetRawPtr()``: the memory the field's values are put in, whether or not this
        entry has one - the program's own pointer where it lent one."""
        return self._bound if self._bound is not None else self._holder

    def BindRawPtr(self, pointer: Any) -> None:
        """``BindRawPtr(&value)``: put the field's values in the program's own memory."""
        self._bound = pointer

    def _set(self, value: Any, kind: Any) -> None:
        """One entry's value of the field, and that the entry has one."""
        _load(self._holder_for(kind), value, kind)
        self._valid = True

    def _holder_for(self, kind: Any) -> Any:
        """What the value is put in: the memory the program lent, the holder, or one made
        from the type the file keeps the field as - which is all ``RequestField<void>
        says."""
        holder = self._bound if self._bound is not None else self._holder
        if holder is None:
            holder = self._holder = kind.holder()
        return holder

    def _absent(self) -> None:
        """This entry has no value for the field: the last one read stays where it is."""
        self._valid = False


def _value_of(holder: Any) -> Any:
    """What a field's holder holds: the value its cell or ``shared_ptr`` keeps, or - for a
    holder that is the value itself, a vector for one - the holder."""
    return _held(holder)


class _ProcessorEntry:
    """``RNTupleProcessorEntry``: the fields a processor has been asked for, by name."""

    def __init__(self, processor: RNTupleProcessor) -> None:
        self._processor = processor

    def GetFieldIndices(self) -> frozenset[str]:
        """The names of the requested fields, which is what the entry holds of them."""
        return frozenset(self._processor._pointers)

    def FindFieldName(self, index: Any) -> str:
        return str(index)


class _Layer:
    """One part of a processor: an RNTuple read, a chain of parts, or a join of two.

    A layer answers what a processor asks of its parts - how many entries there are, which
    RNTuple entry holds a requested field's value for one of them, and which boxes
    ``PrintStructure`` draws for it - and a part made of other parts answers by asking them.
    """

    #: The name the part is known by: a join names its auxiliary's fields under it.
    name: str = ""

    def initialise(self) -> None:
        """Settle what reading the first entry needs: what is read, and which with which."""

    def n_entries(self) -> int:
        raise NotImplementedError("a part of a processor says how many entries it has")

    def bind(self, name: str, entry: int) -> tuple[RNTupleReader, str, int] | None:
        """The RNTuple, field and entry holding field ``name`` for entry ``entry``.

        ``None`` is an entry that has no value for the field: a chained RNTuple may not
        have the field at all, and a join may find no entry in its auxiliary.
        """
        raise NotImplementedError("a part of a processor says where its fields are read")

    def has(self, name: str) -> bool:
        """Whether any entry of the part has a value for the field."""
        raise NotImplementedError("a part of a processor says which fields it reads")

    def names(self) -> set[str]:
        """The names the part answers for: its own fields, and its auxiliaries'."""
        raise NotImplementedError("a part of a processor says which names it answers")

    def member(self, entry: int) -> int:
        """Which part of a chain an entry is in; zero for a part that is not a chain."""
        return 0

    def rows(self) -> list[list[tuple[str, str] | None]]:
        """The boxes to draw: one list of side-by-side cells per line of boxes."""
        raise NotImplementedError("a part of a processor says which boxes it draws")


class _Leaf(_Layer):
    """One RNTuple's entries, as they are.

    A part the program named - ``Create(spec, "name")`` - answers to that name, so that a
    join over it prefixes its fields with it, as ROOT's named processor does.
    """

    def __init__(self, spec: RNTupleOpenSpec, name: str = "") -> None:
        self.spec = spec
        self.name = name or spec.fNTupleName
        self.reader = _reader(spec)

    def n_entries(self) -> int:
        return self.reader.GetNEntries()

    def bind(self, name: str, entry: int) -> tuple[RNTupleReader, str, int] | None:
        return (self.reader, name, entry) if _has(self.reader, name) else None

    def has(self, name: str) -> bool:
        return _has(self.reader, name)

    def names(self) -> set[str]:
        return set(self.reader._ntuple)

    def rows(self) -> list[list[tuple[str, str] | None]]:
        return [[(self.name, _where(self.spec))]]


class _Chain(_Layer):
    """Several parts' entries, one after another, numbered on across them."""

    def __init__(self, members: list[_Layer], name: str = "") -> None:
        self.members = members
        self.name = name or members[0].name
        #: The first global entry number of each part, filled in by :meth:`initialise`.
        self._starts: list[int] = []

    def initialise(self) -> None:
        starts: list[int] = []
        for member in self.members:
            member.initialise()
            starts.append(sum(member.n_entries() for member in self.members[: len(starts)]))
        self._starts = starts

    def n_entries(self) -> int:
        return sum(member.n_entries() for member in self.members)

    def bind(self, name: str, entry: int) -> tuple[RNTupleReader, str, int] | None:
        index, local = self._place(entry)
        return self.members[index].bind(name, local)

    def has(self, name: str) -> bool:
        return any(member.has(name) for member in self.members)

    def names(self) -> set[str]:
        found: set[str] = set()
        for member in self.members:
            found |= member.names()
        return found

    def member(self, entry: int) -> int:
        return self._place(entry)[0]

    def _place(self, entry: int) -> tuple[int, int]:
        """Which of the parts an entry is in, and which of that part's entries it is."""
        chosen = 0
        for index, start in enumerate(self._starts):
            if start <= entry:
                chosen = index
        return chosen, entry - self._starts[chosen]

    def rows(self) -> list[list[tuple[str, str] | None]]:
        return [row for member in self.members for row in member.rows()]


class _Join(_Layer):
    """Each primary entry read with the auxiliary entry its join fields name.

    The primary's fields keep their names; the auxiliary's are named under it, so that a
    program reads ``ntuple_aux.z`` - and an auxiliary that is itself a join nests one
    prefix deeper, ``ntuple_aux.ntuple_aux2.z``, as ROOT composes them.
    """

    def __init__(
        self, primary: _Layer, auxiliary: _Layer, join: list[str], name: str = ""
    ) -> None:
        self.primary, self.auxiliary = primary, auxiliary
        #: The fields the two entries are matched on, empty for the entry of the same number.
        self.join = join
        self.name = name or primary.name
        #: The auxiliary entry each primary entry is read with, ``kInvalidNTupleIndex``
        #: for a primary entry the auxiliary has none for.
        self._matched: dict[int, int] = {}
        self._settled = False
        # ROOT refuses a name it would not be able to tell apart as the join is made,
        # before a field is asked for, so the check is made here too.
        self._check_names()

    def initialise(self) -> None:
        if self._settled:
            return
        self._settled = True
        self.primary.initialise()
        self.auxiliary.initialise()
        self._check_join_fields()
        self._matched = _matches(self.primary, self.auxiliary, self.join)

    def n_entries(self) -> int:
        return self.primary.n_entries()

    def bind(self, name: str, entry: int) -> tuple[RNTupleReader, str, int] | None:
        own = self._under_auxiliary(name)
        if own is None:
            return self.primary.bind(name, entry)
        matched = self._matched.get(entry, kInvalidNTupleIndex)
        if matched == kInvalidNTupleIndex:
            return None
        return self.auxiliary.bind(own, matched)

    def has(self, name: str) -> bool:
        own = self._under_auxiliary(name)
        return self.primary.has(name) if own is None else self.auxiliary.has(own)

    def names(self) -> set[str]:
        return self.primary.names() | {self.auxiliary.name}

    def _under_auxiliary(self, name: str) -> str | None:
        """The field's name inside the auxiliary, or ``None`` for one of the primary's."""
        prefix = self.auxiliary.name + "."
        return name[len(prefix) :] if name.startswith(prefix) else None

    def _check_names(self) -> None:
        """Refuse an auxiliary whose name the primary already answers to, as ROOT does."""
        if self.auxiliary.name in self.primary.names():
            raise RException(
                f'a field or nested auxiliary processor named "{self.auxiliary.name}" is '
                f"already present as a field in the primary processor; rename the auxiliary "
                f"processor to avoid conflicts"
            )

    def _check_join_fields(self) -> None:
        """Refuse a key either side does not have, at the point ROOT refuses it."""
        for role, layer in (("primary", self.primary), ("auxiliary", self.auxiliary)):
            for field in self.join:
                if not layer.has(field):
                    raise RException(
                        f"cannot create a join RNTupleProcessor: could not find join field "
                        f'"{field}" in {role} processor "{layer.name}"'
                    )

    def rows(self) -> list[list[tuple[str, str] | None]]:
        """The primary's boxes with the auxiliary's beside them, a chain's line by line.

        The shorter side leaves its cells blank rather than ending the line, which is what
        ROOT draws when a join over two chains runs out of one of them.
        """
        mine, theirs = self.primary.rows(), self.auxiliary.rows()
        rows: list[list[tuple[str, str] | None]] = []
        for index in range(max(len(mine), len(theirs))):
            left = mine[index] if index < len(mine) else []
            right = theirs[index] if index < len(theirs) else []
            gap = [None] * (len(right) - len(left)) if right else []
            rows.append(left + gap + right)
        return rows


#: A join field an entry has no value for: a key no auxiliary entry matches.
_MISSING = object()


class RNTupleProcessor:
    """The entries of a chain or a join, and the holders of the fields asked for."""

    def __init__(self, layer: _Layer) -> None:
        #: What is read: an RNTuple, a chain of them, or a join of two of those.
        self._layer = layer
        #: The fields the program asked for, by the name it asked under.
        self._pointers: dict[str, RNTupleProcessorOptionalPtr] = {}
        self._initialised = False
        self._processed = 0
        self._number = 0
        self._entry = 0

    @property
    def fEntry(self) -> _ProcessorEntry:
        """``fEntry``: the processor's entry view, built on demand to avoid a reference cycle."""
        return _ProcessorEntry(self)

    @staticmethod
    def Create(spec: Any, name: Any = "") -> RNTupleProcessor:
        """``Create(spec[, name])``: one RNTuple's entries, its own fields' names.

        The name is what a join over this processor prefixes its fields with, and what
        ``PrintStructure`` writes in its box; ROOT names it as the RNTuple is named.
        """
        if isinstance(spec, RNTupleProcessor):
            return spec
        return RNTupleProcessor(_Leaf(_spec(spec), str(name or "")))

    @staticmethod
    def CreateChain(specs: Any, name: Any = "", model: Any = None) -> RNTupleProcessor:
        """``CreateChain(specs[, name])``: the RNTuples one after another, their entries
        numbered on across them. A name is given for the processor, else the first
        RNTuple's acknowledges it.

        A part of the chain may be a processor instead of a spec, so that a chain reads
        chains and joins as one set of entries.
        """
        parts = list(specs)
        if not parts:
            raise RException(
                "cannot create a chain RNTupleProcessor: at least one RNTuple must be provided"
            )
        return RNTupleProcessor(_Chain([_layer_of(part) for part in parts], str(name or "")))

    @staticmethod
    def CreateJoin(
        primary: Any, auxiliary: Any, fields: Any, name: Any = "", *models: Any
    ) -> RNTupleProcessor:
        """``CreateJoin(primary, auxiliary, joinFields[, name])``: each primary entry with the
        auxiliary entry whose join fields hold the same values - or, with no join fields,
        of the same number. The auxiliary's fields are named ``auxiliary.field``.

        Either side may be a processor, in which case its own name - or the name it was
        made with - is the prefix, and its own fields are the ones joined on.
        """
        join = [str(field) for field in fields]
        _check_join_fields(join)
        return RNTupleProcessor(
            _Join(_layer_of(primary), _layer_of(auxiliary), join, str(name or ""))
        )

    @typed
    def RequestField(self, kind: Any, name: Any, value: Any = None) -> Any:
        """``RequestField<T>(name[, &value])``: the holder each entry's value of the field is
        put in, and whether the entry being processed has one.

        ``T`` may be ``void``: the program lends the memory with ``&value``, or the holder
        is made from the type the file keeps the field as when the first value is read.
        """
        self._initialise()
        field_name = str(name)
        if not self._layer.has(field_name):
            raise RException(
                f'cannot register field with name "{field_name}" because it is not present '
                f"in the on-disk information of the RNTuple(s) this processor is created from"
            )
        wanted = None if kind in VOID_TYPES else field_type(kind)
        found = RNTupleProcessorOptionalPtr(
            None if wanted is None else wanted.holder(), field_name
        )
        if value is not None:
            found.BindRawPtr(value)
        self._pointers[field_name] = found
        return found

    def Connect(self, indices: Any, provenance: Any = None, update_fields: bool = False) -> None:
        """``Connect(fieldIndices, provenance[, updateFields])``: attach the entry's fields to
        the pages being read. Each field is read from the column it lives in here, so the
        connection is made once per field and there is nothing to do again."""
        self._initialise()

    # -- iteration ---------------------------------------------------------------------

    def begin(self) -> Any:
        """``begin()``: an iterator at the first entry, which that entry is loaded for."""
        return _ProcessorIterator(self, 0)

    def end(self) -> Any:
        """``end()``: the iterator one entry past the last, which loads nothing."""
        return _ProcessorIterator(self, kInvalidNTupleIndex)

    def __iter__(self) -> Iterator[int]:
        """The global number of every entry, each loaded as it is handed out.

        The count of entries processed is kept on across iterations, as ROOT keeps its
        own: a program that reads a processor twice sees it go on counting.
        """
        self._initialise()
        entry = self._load(0)
        while entry != kInvalidNTupleIndex:
            yield entry
            entry = self._load(entry + 1)

    def LoadEntry(self, entryNumber: Any) -> int:
        """``LoadEntry(n)``: entry ``n``'s values put in the requested fields, and ``n``
        returned - or ``kInvalidNTupleIndex`` when the processor has no entry ``n``."""
        self._initialise()
        return self._load(int(entryNumber))

    def GetNEntriesProcessed(self) -> int:
        return self._processed

    def GetCurrentEntryNumber(self) -> int:
        return self._entry

    def GetCurrentProcessorNumber(self) -> int:
        return self._number

    def GetProcessorName(self) -> str:
        return self._layer.name

    # -- loading -----------------------------------------------------------------------

    def _load(self, entry: int) -> int:
        """One entry, in the holders the program asked for."""
        if not 0 <= entry < self._layer.n_entries():
            return kInvalidNTupleIndex
        self._entry = entry
        self._number = self._layer.member(entry)
        for name, pointer in self._pointers.items():
            self._set(pointer, name, entry)
        self._processed += 1
        return entry

    def _set(self, pointer: RNTupleProcessorOptionalPtr, name: str, entry: int) -> None:
        """One field's value for an entry, or that this entry has none for it."""
        bound = self._layer.bind(name, entry)
        if bound is None:
            pointer._absent()
            return
        reader, field_name, local = bound
        kind = field_type(reader._ntuple[field_name].cxx_type)
        pointer._set(reader.column(field_name)[local], kind)

    def _initialise(self) -> None:
        """Settle what reading the first entry needs, and the checks a join makes first."""
        if self._initialised:
            return
        self._initialised = True
        self._layer.initialise()

    # -- printing ----------------------------------------------------------------------

    def PrintStructure(self, output: Any = None) -> None:
        """``PrintStructure([os])``: a box per RNTuple read - side by side for a join, one
        under another for a chain - with the RNTuple's name and where it is."""
        stream = cout if output is None else output
        lines = [
            " ".join(_cell(cell, level) for cell in row)
            for row in self._layer.rows()
            for level in range(len(_box("", "")))
        ]
        stream.write("".join(line + "\n" for line in lines))


def _layer_of(given: Any) -> _Layer:
    """A part of a processor: one already made, or the RNTuple its spec names."""
    if isinstance(given, RNTupleProcessor):
        return given._layer
    return _Leaf(_spec(given))


def _check_join_fields(join: list[str]) -> None:
    """Refuse the joins ROOT refuses before reading anything: more keys than a join table
    keeps, or the same key named twice."""
    if len(join) > MAX_JOIN_FIELDS:
        raise RException(
            f"cannot create a join RNTupleProcessor: a maximum of {_spelled(MAX_JOIN_FIELDS)} "
            f"join fields is allowed, and {len(join)} were given"
        )
    if len(set(join)) != len(join):
        raise RException("cannot create a join RNTupleProcessor: the join fields must be unique")


def _spelled(number: int) -> str:
    """ROOT spells a small count in words in this refusal, so it is spelled here too."""
    return {1: "one", 2: "two", 3: "three", 4: "four"}.get(number, str(number))


def _matches(primary: _Layer, auxiliary: _Layer, join: list[str]) -> dict[int, int]:
    """The auxiliary entry each primary entry is read with: the one whose join fields hold
    the same values, or - with no join fields - the entry of the same number.

    A key the auxiliary holds more than once matches its first entry, as the table ROOT
    builds keeps the first it reads.
    """
    if not join:
        paired = min(primary.n_entries(), auxiliary.n_entries())
        return {entry: entry for entry in range(paired)}
    found: dict[tuple[Any, ...], int] = {}
    for entry in range(auxiliary.n_entries()):
        found.setdefault(tuple(_key(auxiliary, field, entry) for field in join), entry)
    return {
        entry: found.get(tuple(_key(primary, field, entry) for field in join), kInvalidNTupleIndex)
        for entry in range(primary.n_entries())
    }


def _key(layer: _Layer, name: str, entry: int) -> Any:
    """One join field's value for an entry, as the key a match is found by."""
    bound = layer.bind(name, entry)
    if bound is None:
        return _MISSING
    reader, field_name, local = bound
    value = reader.column(field_name)[local]
    item = getattr(value, "item", None)
    return value if item is None else item()


def _where(spec: RNTupleOpenSpec) -> str:
    """Where an RNTuple is read from: its file's path, or the name of an open directory."""
    storage = spec.fStorage
    named = getattr(storage, "GetName", None)
    return str(storage) if named is None else str(named())


def _box(name: str, where: str) -> list[str]:
    """One RNTuple's box: its name over where it is, truncated as ROOT truncates them."""
    edge = "+" + "-" * (BOX_WIDTH - 2) + "+"
    return [edge, _row(name), _row(where), edge]


def _row(text: str) -> str:
    """One line of a box's text, cut to the room it has and padded to it."""
    cut = text if len(text) <= BOX_TEXT else text[: BOX_TEXT - 3] + "..."
    return "| " + cut.ljust(BOX_TEXT) + " |"


def _cell(cell: tuple[str, str] | None, level: int) -> str:
    """One box's line ``level``, or the blank a join leaves where a chain has run out."""
    return " " * BOX_WIDTH if cell is None else _box(*cell)[level]


class _ProcessorIterator:
    """``RNTupleProcessor::RIterator``: an entry's number, loading each as it is stepped to."""

    def __init__(self, processor: RNTupleProcessor, entry: int) -> None:
        self._processor = processor
        self._at = (kInvalidNTupleIndex if entry == kInvalidNTupleIndex
                    else processor.LoadEntry(entry))  # fmt: skip

    def __deref__(self) -> int:
        """``*it``: the entry number the iterator is at."""
        return self._at

    @property
    def _position(self) -> int:
        """What tells the runtime's ``deref`` that this iterator is read through."""
        return self._at

    def __iadd__(self, step: Any) -> _ProcessorIterator:
        if self._at != kInvalidNTupleIndex:
            self._at = self._processor.LoadEntry(self._at + int(step))
        return self

    def __index__(self) -> int:
        return self._at

    __int__ = __index__

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _ProcessorIterator) and other._at == self._at

    def __ne__(self, other: object) -> bool:
        return not (isinstance(other, _ProcessorIterator) and other._at == self._at)

    __hash__ = None  # type: ignore[assignment]
