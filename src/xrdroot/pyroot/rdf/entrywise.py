"""A macro's C++ function given to a frame: called once per entry, as ROOT calls it.

xrdroot's frame gives a callable whole batches of entries, which NumPy code
wants; a C++ lambda a macro passes - ``Filter([](double m) { return m < 3; },
{"m"})`` - is written for one entry, so it is called for each: with the
entry's numbers, strings and - for a collection - an ``RVec``, and what it
gives back for each makes the batch's column. A function is a macro's when
the translation defined it, in the module ``__cint__``.
"""

from __future__ import annotations

import dis
import functools
import inspect
from collections.abc import Callable
from typing import Any

import numpy as np

from ...cppstd import typenames
from ...cppstd.containers import NUMBERS
from ...cppstd.containers import string as StdString
from ...cppstd.objects import Pair
from ...pycxx.ctype import CType, canonical
from ...rdf.graph import ByEntry
from ...tree import Jagged
from ...wclasses import TYPES
from ..stl import _Vector
from .rvec import _made

__all__ = ["ENTRYWISE", "entrywise", "made_class", "overloaded", "per_entry"]

#: The frame's methods ROOT calls a function of once per entry: where the function is among
#: their arguments, and whether it is given the slot first.
ENTRYWISE = {"Filter": (0, False), "Define": (1, False), "Redefine": (1, False),
             "Foreach": (0, False), "DefineSlot": (1, True), "DefineSlotEntry": (1, True),
             "RedefineSlot": (1, True), "RedefineSlotEntry": (1, True),
             "ForeachSlot": (0, True)}  # fmt: skip

#: The column a function of no columns is given, so that it is called once for each entry.
ENTRY = "rdfentry_"


def _entries(column: Any) -> list[Any]:
    """A batch's values, one for each entry, as a C++ function takes them.

    A collection column is an ``RVec`` for each entry - the type ROOT's own reader gives a
    C array's or a ``std::vector``'s column, so ``row.size()`` is a call - and a number or a
    string is the scalar it is. A fixed-size C array's batch is a plain two-dimensional
    array, so its rows are made into ``RVec``s here, as a variable-size column's already are.
    """
    if isinstance(column, Jagged):
        from .vectorrows import rows

        prepared = rows(column, _made)
        return prepared if prepared is not None else [_made(np.asarray(row)) for row in column]
    if isinstance(column, np.ndarray) and column.dtype != object:
        if column.ndim == 2:
            return [_made(np.asarray(row)) for row in column]
        return list(column.tolist())
    if isinstance(column, np.ndarray):
        return list(column)
    return list(column)


def _ntuple_entries(column: Any) -> list[Any]:
    """RNTuple callbacks in the same loop see changes to an entry's RVec elements."""
    from .rvec import RVec

    if isinstance(column, Jagged):
        vector = RVec[column.content.dtype]
        return [vector(row, len(row)) for row in column]
    return _entries(column)


def is_macros(function: Any) -> bool:
    """Is ``function`` one a macro's translation defined - or a set of overloads of one?"""
    candidates = getattr(function, "candidates", None)
    if isinstance(candidates, tuple) and candidates:
        return all(is_macros(each[0]) for each in candidates)
    return callable(function) and getattr(function, "__module__", None) == "__cint__"


def entrywise(function: Callable[..., Any], slot: bool = False,
              counted: bool = False) -> Callable[..., Any]:  # fmt: skip
    """``function`` called once per entry of a batch, its answers the batch's column: after the
    slot, when it takes one; with nothing, when it reads no column but is ``counted`` by one.

    One already made entrywise is left as it is: it is handed to the frame at the booking and
    again when the arguments are made ready, and ``functools.wraps`` keeps a translated
    function's ``__cint__`` module, so the second making would read each entry's values as a
    column again - which for an object - a ``TVector3``, say, whose three members are what it
    hands out - is not the object any more."""

    if getattr(function, "_rdf_by_entry", None) is not None:
        return function

    entries = _ntuple_entries if getattr(function, "_rdf_ntuple_rows", False) else _entries

    @functools.wraps(function)
    def batch(*given: Any) -> Any:
        first, columns = (list(given[:1]), given[1:]) if slot else ([], given)
        rows = list(zip(*(entries(c) for c in columns), strict=False))
        if not rows:
            empty = _empty_answer(function)
            if empty is not None:
                return empty  # a probe of no entries reads a column of the declared type
        return _column([function(*first, *([] if counted else values)) for values in rows])

    if not slot:  # a frame then calls it in turn with those defined beside it
        batch._rdf_by_entry = ByEntry(  # type: ignore[attr-defined]
            (lambda _: function()) if counted else function, entries, _answering(function)
        )
    return batch


def _answering(function: Callable[..., Any]) -> Callable[[list[Any]], Any]:
    """What a batch's answers make, with a probe of no answers kept to the type the function
    declared - which the plain making of a column cannot know from no values at all."""

    def answered(results: list[Any]) -> Any:
        if not results:
            empty = _empty_answer(function)
            if empty is not None:
                return empty
        return _column(results)

    return answered


def _empty_answer(function: Callable[..., Any]) -> Any | None:
    """An empty column of the C++ type the function says it answers with, or ``None`` where it
    says nothing.

    A probe of no entries reads a batch of every defined column, and an answer with no
    type would be a column of ``double`` - ``np.asarray`` of an empty list - where the
    real one is an ``int``, which an expression then refuses to index a collection by,
    as the tutorial whose helper picks a lepton does.
    """
    declared = getattr(function, "_rdf_return_type", None)
    of = NUMBERS.get(str(declared)) if declared is not None else None
    return np.zeros(0, np.dtype(of)) if of else None


def _pack_jagged(results: list[Any]) -> Jagged | None:
    """Pack a batch of vector/array rows into a ``Jagged`` unless they are ``std::array``."""
    if not results or getattr(results[0], "_is_std_array", False):
        return None
    if not all(isinstance(each, (_Vector, np.ndarray)) for each in results):
        return None
    rows = [np.asarray(each.data() if isinstance(each, _Vector) else each) for each in results]
    offsets = np.concatenate([[0], np.cumsum([len(row) for row in rows])])
    return Jagged(np.concatenate(rows), offsets)


def _column(results: list[Any]) -> Any:
    """What a batch's answers make: numbers an array, collections a ``Jagged``, else a list -
    which the frame then reads as a collection of objects, when that is what it is."""
    jagged = _pack_jagged(results)
    if jagged is not None:
        return jagged
    found = _numbers(results)
    return found if found is not None else results


def _in_columns(batched: Callable[..., Any]) -> Callable[..., Any]:
    """A function of whole batches, a vector an entry that it answers made the column's."""

    @functools.wraps(batched)
    def batch(*given: Any) -> Any:
        found = batched(*given)
        return _column(found) if isinstance(found, list) else found

    return batch


def _numbers(results: list[Any]) -> Any:
    """The answers as an array of numbers, or ``None`` - collections of collections, ragged,
    or strings, which stay a column of objects."""
    try:
        found = np.asarray(results)
    except ValueError:
        return None
    return found if found.ndim == 1 and found.dtype.kind in "biuf" else None


def _arity(function: Callable[..., Any]) -> int:
    """How many arguments a macro's function takes: its parameters without a default, which
    the translation gives what a lambda captured."""
    found = inspect.signature(function).parameters.values()
    return sum(each.default is inspect.Parameter.empty for each in found)


def _matching_overload(signatures: Any, types: list[str]) -> tuple[str | None, list[str]]:
    """Find the first overload signature accepting ``types``, returning it and all spellings."""
    spellings = [spelling for spelling, _const in signatures]
    fit = next((spelling for spelling in spellings if _takes(spelling, types)), None)
    return fit, spellings


def _all_numeric(types: list[str]) -> bool:
    """Whether every column type is a non-boolean arithmetic C++ type."""
    return all(each != "bool" and CType(canonical(each)).arithmetic for each in types)


def overloaded(name: str, frame: Any, arguments: list[Any]) -> list[Any]:
    """The arguments of frame method ``name``, a C++ function of several overloads among them
    the one for the columns it is given, as PyROOT picks it: by their C++ types.

    ``myfun(ULong64_t)`` and ``myfun(int)`` are one to the numbers of an entry, which are
    Python's ``int`` either way. A column's type need only be in the parameter's, as ROOT asks
    - ``int`` is in ``const int &``. Where no overload has them all ROOT refuses, and so does
    this of columns of numbers; other types are spelled in more ways than one, and theirs is
    chosen by the values. So is a ``double``'s: it is also what a frame calls a column whose
    type only an entry would tell, an ``RVec`` a ``Define`` makes among them."""
    at, slot = ENTRYWISE.get(name, (-1, False))
    types = [] if slot else _types_read(frame, arguments, at)
    if not types:
        return arguments
    fit, spellings = _matching_overload(arguments[at].signatures, types)
    if fit is not None:
        return [*arguments[:at], arguments[at].__overload__(fit), *arguments[at + 1 :]]
    if _all_numeric(types):
        raise ValueError(
            f"No matching overload found for types: {types} in signatures: {spellings}. "
            f"Please check the function overloads."
        )
    return arguments


def _types_read(frame: Any, arguments: list[Any], at: int) -> list[str]:
    """The types of the columns that the function at ``at`` reads, if it has several overloads
    to choose one of by them and no type may be a guess, and else none."""
    reads = arguments[at + 1] if 0 <= at < len(arguments) - 1 else None
    if not isinstance(reads, (list, tuple)) or len(getattr(arguments[at], "signatures", ())) < 2:
        return []
    types = [str(frame.GetColumnType(column)) for column in reads]
    return [] if "double" in types else types


def _takes(spelling: str, types: list[str]) -> bool:
    """Is each of ``types`` in the parameter it is given to, of those ``spelling`` lists?"""
    takes = [each for each in spelling.split(",") if each.strip()]
    return len(takes) == len(types) and all(
        each in taken or canonical(each) in taken for each, taken in zip(types, takes, strict=True)
    )


def _scalar(spelling: str) -> str:
    """Preserve width and signedness before scalar columns become Python integers."""
    name = spelling.strip().removeprefix("const ").rstrip("& ").removesuffix(" const")
    return TYPES[name][1] if name in TYPES else name


def _select(frame: Any, function: Any, columns: list[Any], slot: bool) -> Any:
    """Prefer the unique exact prototype, leaving conversions to ordinary C++ dispatch."""
    signatures = getattr(function, "signatures", ())
    if not columns or len(signatures) < 2:
        return function
    types = ["unsigned int"] if slot else []
    types.extend(_scalar(str(frame.GetColumnType(c))) for c in columns)
    matches = [sig for sig, _ in signatures if list(map(_scalar, sig.split(","))) == types]
    return function.__overload__(matches[0]) if len(matches) == 1 else function


def per_entry(name: str, arguments: list[Any], frame: Any = None) -> list[Any]:
    """The arguments of frame method ``name``, a macro's function among them made entrywise -
    given the entry number to be counted by, when it reads no column."""
    if name == "Aggregate" and len(arguments) >= 2:
        return _aggregating(list(arguments))
    if name == "DefinePerSample":
        return _per_sample(list(arguments))
    if name == "Book" and len(arguments) == BOOKED:
        # the helper's sample callback is a C++ function, and reads C++'s ``RSampleInfo``
        return [*arguments, _Told]
    return _each_entry(name, arguments, frame)


def _bind_callback(frame: Any, given: list[Any], at: int, slot: bool) -> None:
    from .readers import ntuple_callback

    columns = given[at + 1] if len(given) > at + 1 else None
    if frame is not None and isinstance(columns, (list, tuple)):
        function = _select(frame, given[at], list(columns), slot)
        given[at] = ntuple_callback(frame, function, columns, slot)


def _each_entry(name: str, arguments: list[Any], frame: Any) -> list[Any]:
    """The arguments of a method ROOT calls a function of once an entry - ``Filter``,
    ``Define``, ``Foreach`` - with that function made to take whole batches."""
    at, slot = ENTRYWISE.get(name, (-1, False))
    if at < 0 or at >= len(arguments):
        return arguments
    given = list(arguments)
    batched = getattr(given[at], "batched", None)  # a VecOps function: the batches' own
    if batched is not None:
        given[at] = _in_columns(batched)
        return given
    if is_macros(given[at]):
        _bind_callback(frame, given, at, slot)
        return _made_entrywise(name, given, at, slot)
    if is_scripts(given[at]):
        named = _named_columns(given, at, slot)
        _bind_callback(frame, named, at, slot)
        named[at] = _arrays_given(named[at])
        return _made_entrywise(name, named, at, slot)
    return arguments


#: How many arguments ``Book`` is given: the helper, and the columns its ``Exec`` reads.
BOOKED = 2


class _Told:
    """``const ROOT::RDF::RSampleInfo &`` as a C++ function reads it: the frame's own
    information, with the range of entries as the ``std::pair`` C++ compares with another -
    ``EXPECT_EQ(id.EntryRange(), std::make_pair(0ull, 1ull))``."""

    __slots__ = ("_sample",)

    def __init__(self, sample: Any) -> None:
        self._sample = sample

    def EntryRange(self) -> Pair:
        return Pair(*self._sample.EntryRange())

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            # asked of a copy being made, which has no sample yet to ask in its turn
            raise AttributeError(name)
        return getattr(self._sample, name)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Told) and other._sample == self._sample

    def __hash__(self) -> int:
        return hash(self._sample)


#: The C++ type of a value a translation *stored* rather than wrote as a literal: a C++
#: ``1.f`` is `f32(1.0)` here, and the constant alone would say ``double``.
NARROWED = {"f32": "float", "i8": "char", "i16": "short", "i32": "int",
            "i64": "long long", "u8": "unsigned char", "u16": "unsigned short",
            "u32": "unsigned int", "u64": "unsigned long long"}  # fmt: skip

#: What each of ``ROOT::VecOps``' ``RVec`` typedefs holds, as a translation constructs one:
#: ``ROOT.RVecI`` is ``ROOT::VecOps::RVec<int>``, which is the type ROOT names it by.
RVEC_HELD = {"RVecB": "bool", "RVecC": "char", "RVecD": "double", "RVecF": "float",
             "RVecI": "int", "RVecL": "long", "RVecLL": "long long",
             "RVecU": "unsigned int", "RVecUL": "unsigned long",
             "RVecULL": "unsigned long long"}  # fmt: skip

#: The type each name that says it declares on its own, as a translation calls it: the width
#: conversions, and the ``RVec`` typedefs whose argument their own name spells.
DECLARED = {**NARROWED, **{name: f"ROOT::VecOps::RVec<{holds}>"
                           for name, holds in RVEC_HELD.items()}}  # fmt: skip

#: The standard collections a translation constructs by subscripting the template, as in
#: ``ROOT.std.vector['int']``.
TEMPLATES = frozenset({"vector", "array", "deque", "list", "set", "pair"})

#: The opcodes that push a name a translation builds a value with, and the two that reach a
#: member of one - ``LOAD_METHOD`` is what 3.11 compiles ``ROOT.RVecI(…)`` into.
LOADED = ("LOAD_GLOBAL", "LOAD_NAME", "LOAD_FAST", "LOAD_DEREF")
ATTRIBUTE = ("LOAD_ATTR", "LOAD_METHOD")
#: The call opcodes across Python 3.10 (``CALL_FUNCTION`` / ``CALL_METHOD``) and 3.11+ (``CALL``).
CALLED = ("CALL", "CALL_FUNCTION", "CALL_METHOD")


def _callee(ops: list[Any]) -> str | None:
    """The name a statement calls, as the bytecode spells it: ``ROOT.RVecI`` of
    ``return ROOT.RVecI([-1, 2])``, and ``None`` for a statement that calls nothing.

    A translated lambda's body is nearly always one statement, so the first name it loads is
    what the value it returns is made by - a width conversion ``f32``, a class the program
    declared, or a template instance whose argument is a constant it loaded beside it.
    """
    spelled: list[str] = []
    for ins in ops:
        if ins.opname in LOADED:
            spelled.append(str(ins.argval))
        elif ins.opname in ATTRIBUTE and spelled:
            spelled[-1] = f"{spelled[-1]}.{ins.argval}"
        elif ins.opname in CALLED:
            return spelled[0] if spelled else None
    return None


def _strings(ops: list[Any]) -> list[str]:
    """The string constants a statement loads, in order: a template's arguments."""
    return [ins.argval for ins in ops
            if ins.opname == "LOAD_CONST" and isinstance(ins.argval, str)]  # fmt: skip


def _held_type(name: str) -> str:
    """What a template argument names, as C++ spells it: an ``RVec``'s typedef is the
    collection it stands for, and anything else is its own name."""
    bare = name.rsplit("::", 1)[-1]
    return f"ROOT::VecOps::RVec<{RVEC_HELD[bare]}>" if bare in RVEC_HELD else name


def _instantiated(template: str, arguments: list[str]) -> str | None:
    """The type of a template instance a translation makes, from its name and the argument
    it was subscripted by - ``vector<int>`` of ``ROOT.std.vector['int']``."""
    if not arguments:
        return None
    if template == "RVec":  # ``ROOT.RVec['ROOT::RVecF']``: the template written out
        return f"ROOT::VecOps::RVec<{_held_type(arguments[0])}>"
    if template in TEMPLATES:
        return f"{template}<{_held_type(arguments[0])}>"
    return None


def _made_type(ops: list[Any]) -> str | None:
    """The C++ type of what a statement makes, when the name it calls says it - which a
    translated lambda's value declares as surely as a literal does.

    ``dataframe_vary`` compares the type a ``Vary`` function declares with the column's own,
    so ``[]{ return 1.f; }`` - translated ``return f32(1.0)`` - is a ``float`` and not the
    ``double`` its constant would say; ``[]{ return ROOT::RVecI{-1, 2}; }`` is an
    ``RVec<int>``. A name this says nothing about - a variable, a call of a function - is
    no declaration, and ``None`` is the answer then.
    """
    called = _callee(ops)
    if called is None:
        return None
    tail = called.rsplit(".", 1)[-1]
    if tail in DECLARED:
        return DECLARED[tail]
    return _instantiated(tail, _strings(ops))


def made_class(function: Any) -> type | None:
    """The class a translated lambda's body makes, when the name it calls is one it can see.

    ``[] { return SimpleType{0, 0}; }`` is ``return SimpleType(0, 0)`` here, and the name is
    either a global of the translation or a cell the function closes over - a struct declared
    inside a body, as ROOT's own ``TypeUnknownToInterpreter`` test declares one, is that body's
    local, which is why the lambda written there carries it as a free variable. A body that
    calls anything else - a width conversion, a template, a function - makes no class of its
    own, and ``None`` is the answer then. A wrapper the frame put around the function to count
    it is followed to the body itself, which is the one that says what is made.
    """
    while (wrapped := getattr(function, "__wrapped__", None)) is not None:
        function = wrapped
    code = getattr(function, "__code__", None)
    called = None if code is None else _callee(
        [ins for ins in dis.get_instructions(code) if ins.opname != "CACHE"])
    if called is None:
        return None
    found = getattr(function, "__globals__", {}).get(called)
    if found is None:
        found = _closed_over(function, called)
    return found if isinstance(found, type) else None


def _closed_over(function: Any, name: str) -> Any:
    """The value of the free variable ``name``: what a function nested in another closes over."""
    cells = getattr(function, "__closure__", None) or ()
    names = getattr(getattr(function, "__code__", None), "co_freevars", ())
    for free, cell in zip(names, cells, strict=False):
        if free == name:
            try:
                return cell.cell_contents
            except ValueError:  # a cell nothing has filled yet holds no class
                return None
    return None


def _literal_cxx_type(value: Any) -> str | None:
    """C++ scalar type name for a Python literal returned by a translated macro lambda."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "double"
    if isinstance(value, str):
        return "std::string"
    return None


def _is_ord_load(ins: dis.Instruction) -> bool:
    """Whether ``ins`` loads Python's ``ord`` built-in (translated C++ char literal)."""
    return ins.opname == "LOAD_GLOBAL" and ins.argval == "ord"


def _inferred_return_type(function: Callable[..., Any]) -> str | None:
    """Infer the C++ return type of a simple translated macro lambda from its bytecode."""
    if result := getattr(function, "__cpp_return_type__", None):
        return str(result)
    # Callable C++ objects carry their bytecode on operator(), when available.
    call = function if inspect.isroutine(function) else function.__call__  # type: ignore[operator]
    code = getattr(call, "__code__", None)
    if not inspect.iscode(code):
        return None
    ops = [ins for ins in dis.get_instructions(code) if ins.opname != "CACHE"]
    return _made_type(ops) or _literal_return(ops)


def _literal_return(instructions: Any) -> str | None:
    """The last constant may be a translated character, which Python spells with ord."""
    ops = [ins for ins in instructions if ins.opname != "CACHE"]
    if any(map(_is_ord_load, ops)):
        return "char"
    tail = [ins for ins in ops[-2:] if ins.opname.endswith("CONST")]
    return _literal_cxx_type(tail[-1].argval) if tail else None


def _per_sample(given: list[Any]) -> list[Any]:
    """``DefinePerSample``'s function as a macro writes it - of the slot and the sample's
    information - given the sample alone, which is what the frame hands one. A string is
    the body of such a function, as ROOT compiles it."""
    if len(given) >= 2 and isinstance(given[1], (str, StdString)):
        from .jitted import sampled

        given[1] = sampled(str(given[1]))
    if len(given) < 2 or not is_macros(given[1]):
        return given
    function = given[1]

    @functools.wraps(function)
    def of_sample(sample: Any) -> Any:
        found = function(0, _Told(sample))
        return str(found) if isinstance(found, StdString) else found

    inferred = _inferred_return_type(function)
    if inferred is not None:
        of_sample._rdf_return_type = inferred  # type: ignore[attr-defined]
    return [given[0], of_sample, *given[2:]]


def _arrays_given(function: Callable[..., Any]) -> Callable[..., Any]:
    """``function`` given an entry's collections as NumPy arrays, as numba hands them over."""

    @functools.wraps(function)
    def given(*values: Any) -> Any:
        return function(*(each.data() if isinstance(each, _Vector) else each for each in values))

    return given


def is_scripts(function: Any) -> bool:
    """Is ``function`` a PyROOT script's own Python function or lambda?

    ROOT compiles one with numba and calls it once per entry, so a script
    writes it for one entry - ``lambda v: v.sum()`` of an ``RVec`` - and it
    is called so here too. Elsewhere a Python function is given whole batches.
    """
    from ..core.messages import from_script

    plain = inspect.isfunction(function) and function.__module__ != "__cint__"
    return plain and from_script()


def _named_columns(given: list[Any], at: int, slot: bool) -> list[Any]:
    """The columns a Python function reads: those given, else its parameters' names - after
    the slot - as ROOT reads them off it."""
    if len(given) > at + 1 and given[at + 1]:
        return given
    names = list(inspect.signature(given[at]).parameters)[int(slot):]
    return [*given[: at + 1], names, *given[at + 2 :]]


def _made_entrywise(name: str, given: list[Any], at: int, slot: bool) -> list[Any]:
    """The macro's function at ``at`` made entrywise, counted by the entry number when it
    reads no column - but a ``Define`` of one reading no column goes as it is: the frame
    calls it once an entry itself, each in turn with those defined beside it, as ROOT calls
    a lambda capturing a counter, say."""
    _carry_declared(given[at])
    columns = list(given[at + 1]) if len(given) > at + 1 else []
    counted = not columns and _arity(given[at]) == int(slot)
    if counted and name in ("Define", "Redefine"):
        given[at] = _counted_function(given[at])
        if len(given) == at + 1:
            # A translated lambda's captures are parameters with a default, and a captured
            # value is no column: left to the frame, it would read one called after it.
            given.append([])
        return given
    given[at] = entrywise(given[at], slot, counted)
    if counted:
        given[at + 1:at + 2] = [[ENTRY]]
    elif not columns and len(given) > at + 1:
        given[at + 1] = None  # ``{}``: to ROOT no list at all, so the frame's default columns
    return given


def _carry_declared(function: Any) -> None:
    """The C++ type the translation says this function answers with, for the frame to keep.

    ROOT writes a column of the type its own compilation deduced from the function's returns,
    and xrdroot's frame types a column by what it computes - a Python ``int`` of no width and
    no signedness - unless the translation's answer is carried: ``ULong64_t`` for a lambda of
    a ``ULong64_t e`` that returns ``e + 100``, where the value alone says ``Long64_t``.

    The name is spelt as ROOT spells a jitted column's - ``TClassEdit::ShortType``, which is
    what ``GetColumnType`` answers with: the source's ``std::vector<int>`` is ``vector<int>``
    and ``std::string`` is ``string``, while ``ROOT::VecOps::RVec<float>`` is its own name.
    """
    declared = getattr(function, "__cxx_returns__", None)
    if declared is not None and not hasattr(function, "_rdf_return_type"):
        function._rdf_return_type = typenames.short_type(str(declared), typenames.DROP_STD)


def _counted_function(function: Any) -> Any:
    """Keep translated C++ int counters at their native width when Snapshot writes them."""
    inferred = _inferred_return_type(function)
    if inferred is not None and not hasattr(function, "_rdf_return_type"):
        function._rdf_return_type = inferred
    if not is_macros(function):
        return function

    dtype = NUMBERS.get(getattr(function, "__cpp_return_type__", ""))

    @functools.wraps(function)
    def counted() -> Any:
        value = function()
        if dtype is not None:
            return np.dtype(dtype).type(value)
        if type(value) is int and -(1 << 31) <= value < (1 << 31):
            return np.int32(value)
        # A translated lambda returning a captured graph by value makes a copy.
        return value.Clone() if getattr(type(value), "__rdf_object__", False) else value

    counted._rdf_compiled = True  # type: ignore[attr-defined]
    return counted


def _aggregating(given: list[Any]) -> list[Any]:
    """``Aggregate(aggregator, merger, column, init)`` with a macro's functions: the
    aggregator ``U(U, T)`` folded over a batch an entry at a time, and a merger of the
    accumulators' ``std::vector`` - ``void(std::vector<U>&)``, its first left the answer -
    given them two at a time, in order, which for ROOT's merging in turn is the same."""
    if is_macros(given[0]):
        given[0] = _aggregate_handler(given)
    if is_macros(given[1]) and _arity(given[1]) == 1:
        given[1] = _vector_merger(given[1])
    return given


def _aggregate_handler(given: list[Any]) -> Any:
    signature: tuple[tuple[str, bool], ...] = getattr(given[0], "__cpp_parameters__", ())
    if len(signature) != 2 or not signature[0][1]:
        return _folding(given[0])
    if len(given) == 3:
        given.append(np.dtype(NUMBERS[signature[0][0]]).type(0).item())
    return _mutating(given[0], signature[1][0])


def _mutating(function: Callable[..., Any], cxx: str) -> Callable[..., Any]:
    """A void aggregator writes its scalar result through the first argument."""
    from ...cppstd.cells import Cell
    from ..ntuple.fields import field_type

    def batch(accumulated: Any, column: Any) -> Any:
        total = Cell(accumulated)
        for value in _entries(column):
            if isinstance(value, (dict, list)):
                value = field_type(cxx).value(value)
            function(total, value)
        return total.value

    return batch


def _folding(function: Callable[[Any, Any], Any]) -> Callable[[Any, Any], Any]:
    def batch(accumulated: Any, column: Any) -> Any:
        for value in _entries(column):
            accumulated = function(accumulated, value)
        return accumulated

    return batch


def _element_of(accumulator: Any) -> Any:
    """What a ``std::vector`` of these accumulators holds: a class the translation declared as
    that class, and a ROOT class of this kit's by the C++ name the object carries, which is
    what a container of one is made of.
    """
    kind = type(accumulator)
    if hasattr(kind, "_cxx_layout_"):
        return kind
    named = getattr(accumulator, "ClassName", None)
    return str(named()) if named is not None else kind


def _vector_merger(function: Callable[[Any], Any]) -> Callable[[Any, Any], Any]:
    def merge(first: Any, second: Any) -> Any:
        from ..stl import std

        kind = "double" if isinstance(first, float) else _element_of(first)
        accumulators = std.vector[kind]([first, second])
        function(accumulators)
        return accumulators[0]

    return merge
