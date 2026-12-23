"""``Vary`` and ``VariationsFor`` as a ROOT program calls them.

The frame beneath varies a column from an expression or a function of whole batches, and
books a result again in each universe (:mod:`xrdroot.rdf.variations`). ROOT's faces of that
are put on it here:

- ``Vary``'s overloads - one column or several, a C++ function with the columns it reads or
  a string, the tags by name or by number, the variation's name last - read into the one
  call the frame takes;
- a function a macro wrote, which ROOT calls once an entry and which answers with an
  ``RVec`` of the tags' values - an ``RVec`` of those, of several columns - called so;
- a string of C++ the batch evaluator has no words for, translated as ROOT compiles it,
  the braces of ``"{x * 0.9, x * 1.1}"`` given the ``RVec`` ROOT gives them;
- ROOT's refusals, in its words, which its own tests read;
- :class:`RResultMap`, the results by key, a varied histogram named after the nominal one
  and its key as ROOT names it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np

from ...cppstd.streams import cerr, endl
from ...errors import UnsupportedFeatureError
from ...rdf.actions import Unvariable
from ...rdf.variations import NOMINAL, variations_for
from ..stl import _Container, _Vector
from . import naming
from .entrywise import ENTRY, _entries, _inferred_return_type, is_macros
from .jitted import jitted, translatable

__all__ = ["RResultMap", "RVariationsDescription", "described", "unvaried", "vary", "varied"]

#: ROOT's ``std::runtime_error`` for a column that is not there to vary.
NOT_FOUND = naming.NOT_THERE.format("Vary", "{}")
#: ROOT's ``std::runtime_error`` for a name that is an alias of the column to vary.
ALIASED = naming.ALIASED.format("Vary", "{}", "{}")
#: ROOT's ``std::runtime_error`` for a string that makes one value and not a collection.
NOT_RVEC = (
    "Jitted Vary expressions must return an RVec object. The following expression return "
    "type is '{}' instead:\n{}"
)
#: ROOT's ``std::logic_error`` for a result whose helper cannot be made again.
NO_MAKE_NEW = (
    "The MakeNew method is not implemented for this action helper ({}). Cannot Vary its result."
)
#: ROOT's ``std::runtime_error`` for an object given to ``Fill`` that cannot be emptied.
NO_RESET = (
    "A systematic variation was requested for a custom Fill action, but the type of the "
    "object to be filled does not implement a Reset method, so we cannot safely "
    "re-initialize variations of the result. Aborting."
)
#: ROOT's ``std::logic_error`` for one column named twice in a ``Vary``.
TWICE = "A column name was passed to the same Vary invocation multiple times."
#: ROOT's ``std::runtime_error`` for redefining a column that a variation reaches.
REDEFINED = (
    'RDataFrame::Redefine: cannot redefine column "{}". The column depends on one or more '
    "systematic variations and re-defining varied columns is not supported."
)
#: ... and for replacing one with ``RedefineSlot`` or ``RedefineSlotEntry``, which ROOT says
#: of the method and not of the column.
NOT_OF_VARIED = (
    "RDataFrame::{}: this operation cannot work with columns that depend on systematic "
    "variations."
)
#: ROOT's ``std::runtime_error`` for a key a result map has no result under.
NO_KEY = 'RResultMap: no result with key "{}".'
#: ROOT's ``std::runtime_error`` for columns whose types cannot share one varied value.
MIXED_TYPES = "Cannot simultaneously vary multiple columns of different types."
#: ROOT's ``std::runtime_error`` for a function whose values are not of the column's type.
VARIED_TYPE = (
    'Varied values for column "{}" have a different type ({}) than the nominal value ({}).'
)

#: The type a column's C++ spelling holds at its bottom, as the type the numbers are. ROOT
#: compares the types themselves; this table is coarser on purpose - an alias of a width is
#: the same answer - so that a pair ROOT would refuse and this does not is a refusal not made,
#: never one made of columns ROOT varies.
FUNDAMENTAL = {
    "Float_t": "float", "Double_t": "double", "Int_t": "int", "UInt_t": "unsigned int",
    "Long64_t": "long long", "ULong64_t": "unsigned long long", "Short_t": "short",
    "UShort_t": "unsigned short", "Char_t": "char", "UChar_t": "unsigned char",
    "Bool_t": "bool", "signed char": "char", "std::int8_t": "char",
    "std::uint8_t": "unsigned char", "uint8_t": "unsigned char",
    "std::int16_t": "short", "uint16_t": "unsigned short",
    "std::int32_t": "int", "uint32_t": "unsigned int",
    "std::int64_t": "long long", "uint64_t": "unsigned long long",
    "std::size_t": "unsigned long", "size_t": "unsigned long",
}  # fmt: skip

#: A collection's name and what it holds, as a C++ type spells one.
HOLDS = re.compile(r"^(?:[A-Za-z_]\w*::)*(?:vector|RVec|deque|list)\s*<(.*)>$")

#: ROOT's ``RVec`` typedefs, which hold their numbers and spell no template argument.
RVEC_ALIASES = {"RVecB": "bool", "RVecC": "char", "RVecD": "double", "RVecF": "float",
                "RVecI": "int", "RVecL": "long", "RVecLL": "long long",
                "RVecU": "unsigned int", "RVecUL": "unsigned long",
                "RVecULL": "unsigned long long"}  # fmt: skip


def _peeled(kind: str) -> str | None:
    """What one collection of a C++ type holds - ``int`` of ``ROOT::RVecI`` - or ``None`` for
    a type that is a value and not a run of them."""
    text = kind.strip()
    found = HOLDS.match(text)
    if found is not None:
        return found.group(1).strip()
    return RVEC_ALIASES.get(text.rsplit("::", 1)[-1])


def _bottom(type_name: str) -> str:
    """The type at the bottom of a column's C++ type: ``float`` of
    ``ROOT::VecOps::RVec<Float_t>``, which is the type one varied value is."""
    text = type_name.strip()
    while (held := _peeled(text)) is not None:
        text = held
    return FUNDAMENTAL.get(text, FUNDAMENTAL.get(text.rsplit("::", 1)[-1], text))


def _unwrapped(kind: str, levels: int) -> str:
    """What a function's declared return type holds once ``levels`` collections are taken
    off: the type of the one value it answers with for each of them - one for the column and,
    with several columns varied at once, one for the column the value is for."""
    text = kind.strip()
    for _ in range(levels):
        text = _peeled(text) or text
    return _bottom(text)


def _declared(inner: Any, name: str) -> str | None:
    """The C++ type of a column something *declared* - a source's own, or a translation's of
    what a function it wrote answers with - and ``None`` where only a value says what the
    column is. A ``Vary`` check compares declared types, as ROOT compares compiled ones."""
    ask = getattr(inner, "DeclaredColumnType", None)
    if ask is not None:
        return ask(name) or None
    from ...rdf.graph import Defined, SourceColumn

    defn = getattr(inner, "_columns", {}).get(name)
    if isinstance(defn, SourceColumn):
        return inner._graph.source.cxx_type(defn.name) or None
    if isinstance(defn, Defined) and callable(defn.compute):
        fn = getattr(defn.compute, "__wrapped__", defn.compute)
        return getattr(fn, "__cxx_returns__", None) or _inferred_return_type(fn) or None
    return None


def _varied_type(inner: Any, read: dict[str, Any]) -> None:
    """Refuse, as ROOT does before the event loop, a function whose values are not of the
    column's type: ROOT compiles one answer of the function per tag into the column's own
    type, so an ``RVecI`` cannot vary a ``float`` column.

    The translation says what a function answers with beside it (``__cxx_returns__``), which
    is ROOT's compilation's answer; a function that says nothing - a Python one, which this
    kit calls as it is - is given no type and is not asked.
    """
    declared = getattr(read["expression"], "__cxx_returns__", None)
    if not declared:
        # A translation of this kit's own says nothing beside the function yet; the type its
        # body builds is the one the C++ compiler would have written there.
        declared = _inferred_return_type(read["expression"])
    if not declared:
        return
    names = read["names"]
    varied = _unwrapped(str(declared), 1 if len(names) == 1 else 2)
    for name in names:
        declared = _declared(inner, name)
        if declared is None or _bottom(declared) == varied:
            continue  # a column nothing declared a type for is one to leave alone
        raise RuntimeError(VARIED_TYPE.format(name, varied, _bottom(declared)))


def _one_type(inner: Any, names: list[str]) -> None:
    """Refuse, as ROOT does, varying columns of more than one type at once: one answer of the
    function is one value for each column, so the columns must be the same type."""
    if len(names) < 2:
        return
    bottoms = {_bottom(str(inner.GetColumnType(name))) for name in names}
    if len(bottoms) > 1:
        raise RuntimeError(MIXED_TYPES)


def _taken(given: list[Any], keywords: dict[str, Any], *names: str) -> Any:
    """The next argument: by one of the names C++ gives it, else the next in order, else
    ``None``."""
    for name in names:
        if name in keywords:
            return keywords.pop(name)
    return given.pop(0) if given else None


def _listed(names: Any) -> list[str]:
    """One name or several, as several."""
    return [names] if isinstance(names, str) else [str(each) for each in names]


def _tagged(tags: Any) -> tuple[list[str] | None, int]:
    """The tags as they were given: by name, or - a number - how many there are of them."""
    if isinstance(tags, (int, np.integer)):
        return None, int(tags)
    return (None if tags is None else [str(each) for each in tags]), 0


def _read(arguments: tuple[Any, ...], keywords: dict[str, Any]) -> dict[str, Any]:
    """``Vary``'s arguments by what they are: a function's are followed by the columns it
    reads, a string's are not, and the tags are names or how many of them there are."""
    given, named = list(arguments), dict(keywords)
    names = _taken(given, named, "colNames", "colName")
    expression = _taken(given, named, "expression")
    columns = None if isinstance(expression, str) else _taken(given, named, "inputColumns")
    tags, count = _tagged(_taken(given, named, "variationTags", "nVariations"))
    called = _taken(given, named, "variationName")
    return {
        "names": _listed(names),
        "expression": expression,
        "columns": _listed(columns or []),
        "tags": tags,
        "count": count,
        "called": str(called or ""),
    }


def _checked(inner: Any, names: list[str]) -> None:
    """Refuse, as ROOT does and in its order, a column that is not there, a name that is
    an alias, and a column named twice."""
    for name in names:
        if not inner.HasColumn(name):
            raise RuntimeError(NOT_FOUND.format(name))
        if inner.alias_of(name):
            raise RuntimeError(ALIASED.format(name, inner.alias_of(name)))
    if len(set(names)) != len(names):
        raise RuntimeError(TWICE)


def unvaried(inner: Any, name: Any, where: str = "Redefine") -> None:
    """Refuse, as ROOT's ``Redefine`` and its like do, a column that depends on a variation."""
    if isinstance(name, str) and inner.HasColumn(name) and inner.varying(name):
        words = REDEFINED.format(name) if where == "Redefine" else NOT_OF_VARIED.format(where)
        raise RuntimeError(words)


def _plain(value: Any) -> Any:
    """What a macro's function answered for an entry, as the frame reads it: an ``RVec`` of
    numbers an array, one of ``RVec`` - a vector for each column - a list of them, and one of
    a class of the program's - ``RVec<Jet>`` - the objects themselves, since a column of
    objects is read one object per entry and an array of one is not that object."""
    if isinstance(value, _Vector):
        return np.asarray(value.data())
    if not isinstance(value, _Container):
        raise TypeError(
            "the function given to Vary must return an RVec holding a value for each tag, "
            f"which is all ROOT compiles; it returned {type(value).__name__}"
        )
    rows: Any = value  # a vector of vectors: one for each column
    return [_answer_of_one_tag(each) for each in rows]


def _answer_of_one_tag(each: Any) -> Any:
    """One tag's answer as the column of that tag: a vector's numbers as an array, a
    container of its own as an array of them, and an object as the object."""
    if isinstance(each, _Vector):
        return np.asarray(each.data())
    if isinstance(each, _Container):
        return np.asarray(each)
    return each


def _each_entry(function: Callable[..., Any], counted: bool) -> Callable[..., Any]:
    """``function`` called once an entry of a batch - with nothing, when it reads no column
    and is ``counted`` by the entries - its answers the batch's, entry by entry."""

    def batch(*given: Any) -> list[Any]:
        rows = zip(*(_entries(column) for column in given), strict=False)
        return [_plain(function(*([] if counted else values))) for values in rows]

    return batch


def _of_function(inner: Any, read: dict[str, Any]) -> Any:
    """A function's variations: a macro's called an entry at a time, counted by the entry
    number when it reads no column; any other given whole batches, as the frame's are."""
    _varied_type(inner, read)
    function, columns = read["expression"], read["columns"]
    if is_macros(function):
        function = _each_entry(function, counted=not columns)
        columns = columns or [ENTRY]
    return _booked(inner, read, function, columns or None)


def _braced(inner: Any, names: list[str], text: str) -> str:
    """A string that is only the braces of its values, given the type ROOT gives it: an
    ``RVec`` of the column's type - an ``RVec`` of those, of several columns."""
    if not text.lstrip().startswith("{"):
        return text
    kind = f"ROOT::RVec<{inner.GetColumnType(names[0])}>"
    return f"{kind if len(names) == 1 else f'ROOT::RVec<{kind}>'}{text.strip()}"


#: A column no program names, which a string's type is asked of.
PROBE = "varied_values_"


def _returned(inner: Any, text: str) -> str:
    """The C++ type of what a string makes - ``void`` of nothing at all - when the frame's
    own language can say; ``RVec`` itself when only compiling it would tell."""
    from ...formula.errors import FormulaError

    if not text.strip():
        return "void"
    try:
        return str(inner.Define(PROBE, text).GetColumnType(PROBE))
    except (FormulaError, UnsupportedFeatureError):
        return "ROOT::VecOps::RVec"


def _of_text(inner: Any, read: dict[str, Any]) -> Any:
    """A string's variations: evaluated a batch at a time if the frame's own language has
    the words for it, else translated as the C++ function of its columns ROOT compiles."""
    text = _braced(inner, read["names"], read["expression"])
    kind = _returned(inner, text)
    if not kind.startswith("ROOT::VecOps::RVec"):
        raise RuntimeError(NOT_RVEC.format(kind, read["expression"]))
    _one_type(inner, read["names"])
    try:
        return _booked(inner, read, text, None)
    except Exception as why:
        if not translatable(why):
            raise
    function, used = jitted(inner, text)
    made = getattr(function, "batched", None) or _each_entry(function, counted=not used)
    return _booked(inner, read, made, used or [ENTRY])


def _booked(inner: Any, read: dict[str, Any], expression: Any, columns: Any) -> Any:
    names = read["names"]
    return inner.Vary(
        names if len(names) > 1 else names[0],
        expression,
        read["tags"],
        read["called"],
        read["count"],
        columns=columns,
    )


def vary(inner: Any, arguments: tuple[Any, ...], keywords: dict[str, Any]) -> Any:
    """``RDataFrame::Vary`` of the frame ``inner``: the frame with the columns varied."""
    read = _read(arguments, keywords)
    _checked(inner, read["names"])
    if isinstance(read["expression"], str):
        return _of_text(inner, read)  # which refuses what makes no RVec before it asks this
    _one_type(inner, read["names"])
    return _of_function(inner, read)


class RVariationsDescription:
    """``RVariationsDescription``: what ``GetVariations`` says of a frame's variations, a
    line for each ``Vary``."""

    def __init__(self, text: str) -> None:
        self._text = text

    def AsString(self) -> str:
        return self._text

    def Print(self) -> None:
        print(self._text, end="")

    def __str__(self) -> str:
        return self._text


def described(inner: Any) -> RVariationsDescription:
    """``GetVariations``: ``Variations {x:0, x:1} affect column x``, one line a ``Vary``."""
    lines = []
    for variation in inner.variations():
        columns = variation.columns
        several = f"columns {{{', '.join(columns)}}}"
        affected = f"column {columns[0]}" if len(columns) == 1 else several
        lines.append(f"Variations {{{', '.join(variation.keys())}}} affect {affected}\n")
    return RVariationsDescription("".join(lines))


class _Pair:
    """A key and the pointer to its result, as iterating ROOT's map gives them."""

    def __init__(self, first: str, second: Any) -> None:
        self.first = first
        self.second = second

    def __iter__(self) -> Iterator[Any]:
        return iter((self.first, self.second))


class RResultMap:
    """``ROOT::RDF::Experimental::RResultMap``: a result under ``nominal`` and under each
    variation it depends on - ``map["pt:up"]`` the value, which the loop is run for once.

    ROOT copies the nominal result for each variation and, when it is a named object, calls
    the copy ``<name>_<variation>`` with the colon an underscore; so are these.
    """

    def __init__(self, inner: Any, nominal: Any) -> None:
        from .frame import RResultPtr

        self._inner = inner
        self._pointers: dict[str, Any] = {NOMINAL: nominal}
        self._renamed: set[str] = {NOMINAL}
        for key, result in inner.results.items():
            if key != NOMINAL:
                self._pointers[key] = RResultPtr(result, nominal._taken, nominal._kinds)

    def __repr__(self) -> str:
        return f"<RResultMap of {', '.join(self._pointers)}>"

    def GetKeys(self) -> Any:
        from ..stl import std

        return std.vector["std::string"](list(self._pointers))

    def _value(self, key: str) -> Any:
        try:
            found = self._pointers[key].GetValue()
        except Exception:
            # ROOT's ``RLoopManager::Run`` says so of any loop an exception interrupted, in
            # the words its own tests read, and the loop is where a variation's expression
            # is evaluated.
            cerr << "RDataFrame::Run: event loop was interrupted" << endl
            raise
        if key not in self._renamed:
            self._renamed.add(key)
            if hasattr(found, "SetName") and hasattr(found, "GetName"):
                found.SetName(f"{found.GetName()}_{key.replace(':', '_')}")
        return found

    def __getitem__(self, key: Any) -> Any:
        key = str(key)
        if key not in self._pointers:
            raise RuntimeError(NO_KEY.format(key))
        return self._value(key)

    def __len__(self) -> int:
        return len(self._pointers)

    def __contains__(self, key: object) -> bool:
        return key in self._pointers

    def __iter__(self) -> Iterator[_Pair]:
        for key, pointer in self._pointers.items():
            self._value(key)  # the loop run, and a varied result named, before it is read
            yield _Pair(key, pointer)


def varied(pointer: Any) -> RResultMap:
    """``ROOT::RDF::Experimental::VariationsFor(result)``: the result map of a booked result.
    Nothing is run until one of its values is asked for."""
    try:
        return RResultMap(variations_for(pointer._inner), pointer)
    except Unvariable as why:
        refusal = NO_RESET if why.lacking == "Reset" else NO_MAKE_NEW.format(why.helper)
        raise RuntimeError(refusal) from None
