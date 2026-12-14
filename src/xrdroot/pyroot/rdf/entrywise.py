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

from ...cppstd.containers import string as StdString
from ...cppstd.objects import Pair
from ...pycxx.ctype import CType, canonical
from ...rdf.graph import ByEntry
from ...tree import Jagged
from ..stl import _Vector
from .rvec import _made

__all__ = ["ENTRYWISE", "entrywise", "overloaded", "per_entry"]

#: The frame's methods ROOT calls a function of once per entry: where the function is among
#: their arguments, and whether it is given the slot first.
ENTRYWISE = {"Filter": (0, False), "Define": (1, False), "Redefine": (1, False),
             "Foreach": (0, False), "DefineSlot": (1, True), "DefineSlotEntry": (1, True),
             "RedefineSlot": (1, True), "RedefineSlotEntry": (1, True),
             "ForeachSlot": (0, True)}  # fmt: skip

#: The column a function of no columns is given, so that it is called once for each entry.
ENTRY = "rdfentry_"


def _entries(column: Any) -> list[Any]:
    """A batch's values, one for each entry, as a C++ function takes them."""
    if isinstance(column, Jagged):
        from .vectorrows import rows

        prepared = rows(column, _made)
        return prepared if prepared is not None else [_made(np.asarray(row)) for row in column]
    if isinstance(column, np.ndarray):
        return list(column.tolist()) if column.dtype != object else list(column)
    return list(column)


def is_macros(function: Any) -> bool:
    """Is ``function`` one a macro's translation defined - or a set of overloads of one?"""
    candidates = getattr(function, "candidates", None)
    if isinstance(candidates, tuple) and candidates:
        return all(is_macros(each[0]) for each in candidates)
    return callable(function) and getattr(function, "__module__", None) == "__cint__"


def entrywise(function: Callable[..., Any], slot: bool = False,
              counted: bool = False) -> Callable[..., Any]:  # fmt: skip
    """``function`` called once per entry of a batch, its answers the batch's column: after the
    slot, when it takes one; with nothing, when it reads no column but is ``counted`` by one."""

    @functools.wraps(function)
    def batch(*given: Any) -> Any:
        first, columns = (list(given[:1]), given[1:]) if slot else ([], given)
        rows = zip(*(_entries(c) for c in columns), strict=False)
        return _column([function(*first, *([] if counted else values)) for values in rows])

    if not slot:  # a frame then calls it in turn with those defined beside it
        batch._rdf_by_entry = ByEntry(  # type: ignore[attr-defined]
            (lambda _: function()) if counted else function, _entries, _column
        )
    return batch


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


def overloaded(name: str, frame: Any, arguments: list[Any]) -> list[Any]:
    """The arguments of frame method ``name``, a C++ function of several overloads among them
    the one for the columns it is given, as PyROOT picks it: by their C++ types.

    ``myfun(ULong64_t)`` and ``myfun(int)`` are one to the numbers of an entry, which are
    Python's ``int`` either way. A column's type need only be in the parameter's, as ROOT asks
    - ``int`` is in ``const int &``. Where no overload has them all ROOT refuses, and so does
    this of columns of numbers; other types are spelled in more ways than one, and theirs is
    chosen by the values. So is a ``double``'s: it is also what a frame calls a column whose
    type only an entry would tell, an ``RVec`` a ``Define`` makes among them."""
    at, _slot = ENTRYWISE.get(name, (-1, False))
    types = _types_read(frame, arguments, at)
    if not types:
        return arguments
    spellings = [spelling for spelling, _const in arguments[at].signatures]
    fit = next((spelling for spelling in spellings if _takes(spelling, types)), None)
    if fit is not None:
        return [*arguments[:at], arguments[at].__overload__(fit), *arguments[at + 1 :]]
    if all(CType(canonical(each)).arithmetic for each in types):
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


def per_entry(name: str, arguments: list[Any]) -> list[Any]:
    """The arguments of frame method ``name``, a macro's function among them made entrywise -
    given the entry number to be counted by, when it reads no column."""
    if name == "Aggregate" and len(arguments) >= 2:
        return _aggregating(list(arguments))
    if name == "DefinePerSample":
        return _per_sample(list(arguments))
    if name == "Book" and len(arguments) == BOOKED:
        # the helper's sample callback is a C++ function, and reads C++'s ``RSampleInfo``
        return [*arguments, _Told]
    return _each_entry(name, arguments)


def _each_entry(name: str, arguments: list[Any]) -> list[Any]:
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
        return _made_entrywise(name, given, at, slot)
    if is_scripts(given[at]):
        named = _named_columns(given, at, slot)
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
    """Infer the C++ return type of a simple translated macro lambda from its bytecode: an
    object called as one, ``Define("c", FunctorBranch())``, has none of its own to read."""
    if not hasattr(function, "__code__"):
        return None
    ops = [ins for ins in dis.get_instructions(function) if ins.opname != "CACHE"]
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
    columns = list(given[at + 1]) if len(given) > at + 1 else []
    counted = not columns and _arity(given[at]) == int(slot)
    if counted and name in ("Define", "Redefine"):
        inferred = _inferred_return_type(given[at])
        if inferred is not None and not hasattr(given[at], "_rdf_return_type"):
            given[at]._rdf_return_type = inferred
        return given
    given[at] = entrywise(given[at], slot, counted)
    if counted:
        given[at + 1:at + 2] = [[ENTRY]]
    elif not columns and len(given) > at + 1:
        given[at + 1] = None  # ``{}``: to ROOT no list at all, so the frame's default columns
    return given


def _aggregating(given: list[Any]) -> list[Any]:
    """``Aggregate(aggregator, merger, column, init)`` with a macro's functions: the
    aggregator ``U(U, T)`` folded over a batch an entry at a time, and a merger of the
    accumulators' ``std::vector`` - ``void(std::vector<U>&)``, its first left the answer -
    given them two at a time, in order, which for ROOT's merging in turn is the same."""
    if is_macros(given[0]):
        given[0] = _folding(given[0])
    if is_macros(given[1]) and _arity(given[1]) == 1:
        given[1] = _vector_merger(given[1])
    return given


def _folding(function: Callable[[Any, Any], Any]) -> Callable[[Any, Any], Any]:
    def batch(accumulated: Any, column: Any) -> Any:
        for value in _entries(column):
            accumulated = function(accumulated, value)
        return accumulated

    return batch


def _vector_merger(function: Callable[[Any], Any]) -> Callable[[Any, Any], Any]:
    def merge(first: Any, second: Any) -> Any:
        from ..stl import std

        kind = "double" if isinstance(first, float) else type(first)
        accumulators = std.vector[kind]([first, second])
        function(accumulators)
        return accumulators[0]

    return merge
