"""ROOT adapters register aliases and opaque types with the generic STL implementation."""

from __future__ import annotations

import re as re
import sys as _sys
from collections.abc import Iterable as Iterable
from collections.abc import Iterator as Iterator
from types import MethodType
from typing import Any as Any

import numpy

from ..cppstd import bitset, random, stdlib, vectorassign, vectorvalue
from ..cppstd import containers as _generic
from ..cppstd.containers import _ARRAY_TYPE as _ARRAY_TYPE
from ..cppstd.containers import _CHAR_TYPES as _CHAR_TYPES
from ..cppstd.containers import _DTYPE_CLASSES as _DTYPE_CLASSES
from ..cppstd.containers import _DTYPE_META as _DTYPE_META
from ..cppstd.containers import _DTYPE_NAMES as _DTYPE_NAMES
from ..cppstd.containers import _NUMERIC_ASSIGN_READERS as _NUMERIC_ASSIGN_READERS
from ..cppstd.containers import _NUMERIC_READERS as _NUMERIC_READERS
from ..cppstd.containers import _OPAQUE as _OPAQUE
from ..cppstd.containers import CPP_NAMES as CPP_NAMES
from ..cppstd.containers import NPOS as NPOS
from ..cppstd.containers import NUMBERS as NUMBERS
from ..cppstd.containers import PYTHON_TYPES as PYTHON_TYPES
from ..cppstd.containers import SMART_POINTERS as SMART_POINTERS
from ..cppstd.containers import TEMPLATES as TEMPLATES
from ..cppstd.containers import __all__ as __all__
from ..cppstd.containers import _ArrayTemplate as _ArrayTemplate
from ..cppstd.containers import _class_type as _class_type
from ..cppstd.containers import _Container as _Container
from ..cppstd.containers import _converted as _converted
from ..cppstd.containers import _default as _default
from ..cppstd.containers import _element as _element
from ..cppstd.containers import _emplaced as _emplaced
from ..cppstd.containers import _Map as _Map
from ..cppstd.containers import _map_class as _map_class
from ..cppstd.containers import _MapIterator as _MapIterator
from ..cppstd.containers import _Namespace as _Namespace
from ..cppstd.containers import _numeric_dtype as _numeric_dtype
from ..cppstd.containers import _ObjectVector as _ObjectVector
from ..cppstd.containers import _opaque as _opaque
from ..cppstd.containers import _Pair as _Pair
from ..cppstd.containers import _pair_class as _pair_class
from ..cppstd.containers import _resolved_class as _root_class
from ..cppstd.containers import _spelled as _spelled
from ..cppstd.containers import _split_arguments as _split_arguments
from ..cppstd.containers import _Template as _Template
from ..cppstd.containers import _templated as _templated
from ..cppstd.containers import _Vector as _Vector
from ..cppstd.containers import _vector_class as _vector_class
from ..cppstd.containers import _VectorIterator as _VectorIterator
from ..cppstd.containers import cpp_name as cpp_name
from ..cppstd.containers import element_type as element_type
from ..cppstd.containers import is_map as is_map
from ..cppstd.containers import is_set as is_set
from ..cppstd.containers import is_vector as is_vector
from ..cppstd.containers import std as std
from ..cppstd.containers import string as string
from . import stdlib as _root_limits  # noqa: F401
from . import vectorassign as _root_assignment  # noqa: F401

# Preserve the historical module alias without retaining the temporary name.
np = numpy
del numpy

# Retain the legacy aliases without keeping temporary module bindings.
_bitset = bitset
_random = random
_stdlib = stdlib
_register_vector_assignment = vectorassign.register
_assign_vector_value = vectorvalue.assigned
_vector_value = vectorvalue.converted
_native_vector_value = vectorvalue.native
_numeric_vector_input = vectorvalue.numeric_input
_register_vector_value = vectorvalue.register
del bitset, random, stdlib, vectorassign, vectorvalue

NUMBERS.update({
    "Float_t": "float32",
    "Float16_t": "float32",
    "Double_t": "float64",
    "Double32_t": "float64",
    "Char_t": "int8",
    "UChar_t": "uint8",
    "Short_t": "int16",
    "UShort_t": "uint16",
    "Int_t": "int32",
    "UInt_t": "uint32",
    "Long_t": "int64",
    "Long64_t": "int64",
    "ULong_t": "uint64",
    "ULong64_t": "uint64",
    "Bool_t": "bool",
})
STRINGS = (*_generic.STRINGS, "TString")
_generic.TYPE_ALIASES["TString"] = "string"

#: ROOT's RVec typedefs, which a C++ program may hold in a container. The alias table is
#: consulted before an unknown name becomes an opaque stand-in, so these five are what let
#: ``std::array<ROOT::RVecI, 3>`` be the array of ints ROOT's own is.
_generic.TYPE_ALIASES.update({
    f"ROOT::{name}": f"RVec<{inner}>"
    for name, inner in {"RVecI": "int", "RVecF": "float", "RVecD": "double",
                        "RVecL": "long long", "RVecB": "bool"}.items()
})


def _split_outside(text: str, separator: str) -> list[str]:
    """Split where the separator is outside every template argument."""
    parts, start, depth = [], 0, 0
    for index, char in enumerate(text):
        depth += (char == "<") - (char == ">")
        if depth == 0 and text.startswith(separator, index):
            parts.append(text[start:index])
            start = index + len(separator)
    parts.append(text[start:])
    return parts


def _root_name(owner: Any, name: str) -> Any:
    """What a scope of ROOT's calls by that name, less what the namespace only passes on from
    ``std``: the containers have looked there before they ask this, and said what they make
    of it."""
    found = getattr(owner, name, None) if name.isidentifier() else None
    if found is None or found is not getattr(std, name, None):
        return found
    return found if name in vars(owner) else None


def _root_type_part(owner: Any, part: str) -> Any:
    """One ``::`` step of a type name: a name, or a template instantiated with its arguments."""
    base, bracket, rest = part.partition("<")
    found = _root_name(owner, base)
    if not bracket or found is None:
        return found
    if not rest.endswith(">"):
        return None
    arguments = _split_outside(rest[:-1], ",")
    try:
        return found[arguments[0] if len(arguments) == 1 else tuple(arguments)]
    except (TypeError, ValueError, KeyError):
        return None


def _resolve_root_type(name: str) -> type | None:
    """The class a C++ type name is, among ROOT's names - or among the classes the interpreter
    declared, which is how ``ArrayHolderT<int>`` of a macro is found.

    The declared classes are asked first: the name of one reaches the ROOT namespace's walk
    too - the host resolves it - and a template's name there answers the stand-in's own
    instance, a class with no layout of the members it declared, where the program's own
    instance is the class the translation made.
    """
    from .core.declared import find_class

    declared = find_class(name)
    if declared is not None:
        return declared
    import xrdroot.pyroot as ROOT

    found: Any = ROOT
    for part in _split_outside(name.removeprefix("ROOT::"), "::"):
        found = _root_type_part(found, part)
        if found is None:
            break
    if isinstance(found, type):
        return found
    return None


def _rvec_of(kind: Any) -> type:
    from .rdf.rvec import RVec

    return RVec[kind]  # type: ignore[no-any-return]


_STD_ARRAY_CLASSES: dict[tuple[str, int], type] = {}


def _array_init(self: Any, values: Iterable[Any] = ()) -> None:
    """Initialise a fixed-length ``std::array<T, N>`` with C++ brace-elision semantics."""
    super(type(self), self).__init__(self._array_size)
    for index, value in enumerate(_generic._unbraced(values)):
        self[index] = value


def _array_assign(self: Any, values: Iterable[Any]) -> None:
    """An assignment through a field pointer must replace the array's elements in place."""
    replacement = list(values)
    if len(replacement) != self._array_size:
        raise ValueError(f"This array requires {self._array_size} elements.")
    for index, value in enumerate(replacement):
        self[index] = value


def _array_tolist(self: Any) -> list[Any]:
    """Convert ``std::array<T, N>`` elements to plain Python values recursively."""
    return [item.tolist() if hasattr(item, "tolist") else item for item in self]


def _std_array_of(kind: Any, size: Any) -> type:
    """``std::array<T, N>`` subclassing ``vector<T>`` with ROOT's exact ``array<T,N>`` name."""
    inner = _spelled(kind)
    count = int(str(size).rstrip("uUlL"))
    key = (inner, count)
    made = _STD_ARRAY_CLASSES.get(key)
    if made is None:
        base = _generic._arrayed(kind)
        name = f"array<{inner},{count}>"
        made = type(name, (base,), {
            "__cpp_name__": f"std::{name}",
            "__init__": _array_init,
            "_assign": _array_assign,
            "tolist": _array_tolist,
            "_is_std_array": True,
            "_array_size": count,
        })
        _STD_ARRAY_CLASSES[key] = made
    return made


class _StdArrayTemplate(_ArrayTemplate):
    """``std::array<T, N>`` template accepting a type and an integer length."""

    def __getitem__(self, arguments: Any) -> type:
        if isinstance(arguments, str):
            parts = _split_arguments(arguments)
            return _std_array_of(parts[0], parts[1])
        kind, size = arguments
        return _std_array_of(kind, size)

    def __call__(self, values: list[Any]) -> Any:
        return super().__getitem__((_generic.deduced(values), len(values)))(values)


class _RVecTemplate(_Template):
    """The ``RVec`` template, left to :mod:`xrdroot.pyroot.rdf.rvec` to build each class.

    ``RVec<char>`` and an ``RVec`` of ``int8`` are different classes - the first shows its
    data as text - so a name resolved from a spelling such as ``ROOT::VecOps::RVec<char>``
    has to keep whether a character or a number was asked for.
    """

    def __getitem__(self, arguments: Any) -> Any:
        given = arguments[0] if isinstance(arguments, tuple) and len(arguments) == 1 else arguments
        if isinstance(given, str) and given in _CHAR_TYPES:
            return _rvec_of(given)
        return _Template.__getitem__(self, arguments)


_generic.set_type_resolver(_resolve_root_type)
TEMPLATES.update({
    name: _RVecTemplate("RVec", 1, _rvec_of)
    for name in ("RVec", "ROOT::RVec", "ROOT::VecOps::RVec", "VecOps::RVec")
})


def _move(value: Any) -> Any:
    """``std::move``: transfer ownership for movable wrappers, else return ``value``."""
    mover = getattr(value, "_cint_move", None)
    return mover() if callable(mover) else value


def _ifstream_rdbuf(self: Any) -> str:
    """``std::ifstream::rdbuf()``: remaining text so ``ss << stream.rdbuf()`` copies a file."""
    text = str(getattr(self, "_text", ""))
    pos = int(getattr(self, "_at", 0))
    self._at = len(text)
    return text[pos:]


from typing import NamedTuple  # noqa: E402

from ..cppstd.containers import _Set as _StdSet  # noqa: E402
from ..cppstd.istreams import ifstream as _ifstream  # noqa: E402

_orig_set_insert = _StdSet.insert


class _InsertResult(NamedTuple):
    """``std::pair<iterator, bool>`` returned by ``std::set::insert``."""

    first: Any
    second: bool


def _set_insert(self: Any, value: Any) -> _InsertResult:
    """``std::set::insert(value)``: return ``(iterator, inserted)`` as in C++."""
    before = len(self._items)
    _orig_set_insert(self, value)
    return _InsertResult(self.begin(), len(self._items) > before)


_StdSet.insert = _set_insert  # type: ignore[method-assign,assignment]
_ifstream.rdbuf = _ifstream_rdbuf  # type: ignore[attr-defined]
std.array = _StdArrayTemplate()
std.move = _move  # type: ignore[method-assign]

#: STL containers that accept trailing allocator/comparator/hash template parameters.
_ALLOC_CONTAINERS = frozenset(
    "vector list deque forward_list set multiset map multimap "
    "unordered_set unordered_multiset unordered_map unordered_multimap".split()
)
#: Substrings identifying trailing C++ allocator/comparator/hash policy template arguments.
_POLICY_TOKENS = ("alloc", "less", "greater", "hash", "equal_to")


def _is_policy_arg(arg: Any) -> bool:
    """Whether ``arg`` spells a C++ allocator, comparator, or hash policy template argument."""
    lower = str(arg).lower()
    return any(tok in lower for tok in _POLICY_TOKENS)


def _template_general(self: Any, arguments: Any) -> Any:
    """Accept optional trailing STL allocator/comparator/hash template arguments."""
    if (
        type(arguments) is tuple
        and len(arguments) > self._arity
        and all(_is_policy_arg(extra) for extra in arguments[self._arity :])
    ):
        trimmed = arguments[: self._arity]
        return self[trimmed[0] if self._arity == 1 else trimmed]
    return _Template._general(self, arguments)


# RVec and other templates share _Template. Only the standard containers accept
# these policy arguments, so leave the common lookup method intact.
for _container_name in _ALLOC_CONTAINERS:
    _container = TEMPLATES[_container_name]
    vars(_container)["_general"] = MethodType(_template_general, _container)

# Compatibility imports share the implementation's globals, including rebinding.
# A second alias dictionary would bypass user callbacks in numeric lookup tables.
vars(_generic).update({
    "_root_class": _root_class,
    "_resolve_root_type": _resolve_root_type,
    "_rvec_of": _rvec_of,
})
_generic.STRINGS = STRINGS


class _UnderlyingTag:
    """Type tag returned by ``std::underlying_type<E>::type`` for ``typeid(...)`` lookup."""

    def __init__(self, cpp_type: str) -> None:
        self._cpp_type = cpp_type

    def ClassName(self) -> str:
        return self._cpp_type


def _underlying_tag(kind: Any) -> _UnderlyingTag:
    """Resolve the underlying integer type name for ``std::underlying_type<E>::type``."""
    from .core.reflection import DATA_TYPES
    from .core.troot import find_enum

    name = str(kind).strip()
    found = find_enum(name)
    if found is not None:
        entry = DATA_TYPES.get(found.GetUnderlyingType())
        if entry is not None:
            return _UnderlyingTag(entry[0])
    return _UnderlyingTag("unsigned int" if name == "int" else name)


class _UnderlyingTypeAttr:
    """``std::underlying_type::type[T]`` as emitted when ``::type`` is indexed directly."""

    def __getitem__(self, kind: Any) -> _UnderlyingTag:
        return _underlying_tag(kind)


class _UnderlyingTypeTrait:
    """``std::underlying_type<E>::type`` supporting both ``[E].type`` and ``.type[E]`` forms."""

    type = _UnderlyingTypeAttr()

    def __getitem__(self, kind: Any) -> Any:
        tag = _underlying_tag(kind)
        return type("_UnderlyingResult", (), {"type": tag})


std.underlying_type = _UnderlyingTypeTrait()  # type: ignore[attr-defined]
# ``ROOT.vector``: cppyy resolves a bare ``vector`` in the ROOT namespace to ``std::vector``,
# so a script writes ``ROOT.vector[float]()`` as readily as ``ROOT.std.vector('float')``.
_generic.__dict__["vector"] = TEMPLATES["vector"]
_generic.__all__ = [*_generic.__all__, "vector"]
_sys.modules[__name__] = _generic
