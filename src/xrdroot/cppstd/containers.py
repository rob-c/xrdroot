"""``ROOT.std``: the C++ standard library's containers, as PyROOT scripts use them.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import containers as _engine
from pycxx.std.containers import (
    _ARRAY_TYPE as _ARRAY_TYPE,
)
from pycxx.std.containers import (
    _CHAR_TYPES as _CHAR_TYPES,
)
from pycxx.std.containers import (
    _COMPARISONS as _COMPARISONS,
)
from pycxx.std.containers import (
    _DTYPE_CLASSES as _DTYPE_CLASSES,
)
from pycxx.std.containers import (
    _DTYPE_META as _DTYPE_META,
)
from pycxx.std.containers import (
    _DTYPE_NAMES as _DTYPE_NAMES,
)
from pycxx.std.containers import (
    _NUMERIC_ASSIGN_READERS as _NUMERIC_ASSIGN_READERS,
)
from pycxx.std.containers import (
    _NUMERIC_READERS as _NUMERIC_READERS,
)
from pycxx.std.containers import (
    _ONE_BYTE as _ONE_BYTE,
)
from pycxx.std.containers import (
    _OPAQUE as _OPAQUE,
)
from pycxx.std.containers import (
    CPP_NAMES as CPP_NAMES,
)
from pycxx.std.containers import (
    NPOS as NPOS,
)
from pycxx.std.containers import (
    NUMBERS as NUMBERS,
)
from pycxx.std.containers import (
    PYTHON_TYPES as PYTHON_TYPES,
)
from pycxx.std.containers import (
    SMART_POINTERS as SMART_POINTERS,
)
from pycxx.std.containers import (
    STREAM_NAMES as STREAM_NAMES,
)
from pycxx.std.containers import (
    STRINGS as STRINGS,
)
from pycxx.std.containers import (
    TEMPLATES as TEMPLATES,
)
from pycxx.std.containers import (
    TYPE_ALIASES as TYPE_ALIASES,
)
from pycxx.std.containers import (
    TYPE_RESOLVER as TYPE_RESOLVER,
)
from pycxx.std.containers import (
    _Adapter as _Adapter,
)
from pycxx.std.containers import (
    _array_type as _array_type,
)
from pycxx.std.containers import (
    _arrayed as _arrayed,
)
from pycxx.std.containers import (
    _ArrayTemplate as _ArrayTemplate,
)
from pycxx.std.containers import (
    _canonical as _canonical,
)
from pycxx.std.containers import (
    _class_type as _class_type,
)
from pycxx.std.containers import (
    _Comparator as _Comparator,
)
from pycxx.std.containers import (
    _constructed as _constructed,
)
from pycxx.std.containers import (
    _Container as _Container,
)
from pycxx.std.containers import (
    _converted as _converted,
)
from pycxx.std.containers import (
    _DeclaredIterator as _DeclaredIterator,
)
from pycxx.std.containers import (
    _deduced_type as _deduced_type,
)
from pycxx.std.containers import (
    _default as _default,
)
from pycxx.std.containers import (
    _distance as _distance,
)
from pycxx.std.containers import (
    _element as _element,
)
from pycxx.std.containers import (
    _emplaced as _emplaced,
)
from pycxx.std.containers import (
    _forward_list_class as _forward_list_class,
)
from pycxx.std.containers import (
    _generate as _generate,
)
from pycxx.std.containers import (
    _GetTemplate as _GetTemplate,
)
from pycxx.std.containers import (
    _hashed_elements as _hashed_elements,
)
from pycxx.std.containers import (
    _hashed_tally as _hashed_tally,
)
from pycxx.std.containers import (
    _held as _held,
)
from pycxx.std.containers import (
    _insertion as _insertion,
)
from pycxx.std.containers import (
    _is_type as _is_type,
)
from pycxx.std.containers import (
    _list_class as _list_class,
)
from pycxx.std.containers import (
    _list_removed as _list_removed,
)
from pycxx.std.containers import (
    _list_reversed as _list_reversed,
)
from pycxx.std.containers import (
    _list_sorted as _list_sorted,
)
from pycxx.std.containers import (
    _list_unique as _list_unique,
)
from pycxx.std.containers import (
    _make_pair as _make_pair,
)
from pycxx.std.containers import (
    _make_tuple as _make_tuple,
)
from pycxx.std.containers import (
    _Map as _Map,
)
from pycxx.std.containers import (
    _map_class as _map_class,
)
from pycxx.std.containers import (
    _MapIterator as _MapIterator,
)
from pycxx.std.containers import (
    _MultiMap as _MultiMap,
)
from pycxx.std.containers import (
    _multimap_class as _multimap_class,
)
from pycxx.std.containers import (
    _Multiset as _Multiset,
)
from pycxx.std.containers import (
    _multiset_class as _multiset_class,
)
from pycxx.std.containers import (
    _Namespace as _Namespace,
)
from pycxx.std.containers import (
    _next_permutation as _next_permutation,
)
from pycxx.std.containers import (
    _numeric_dtype as _numeric_dtype,
)
from pycxx.std.containers import (
    _ObjectVector as _ObjectVector,
)
from pycxx.std.containers import (
    _opaque as _opaque,
)
from pycxx.std.containers import (
    _ordered_by_less as _ordered_by_less,
)
from pycxx.std.containers import (
    _Pair as _Pair,
)
from pycxx.std.containers import (
    _pair_class as _pair_class,
)
from pycxx.std.containers import (
    _pop_back as _pop_back,
)
from pycxx.std.containers import (
    _pop_front as _pop_front,
)
from pycxx.std.containers import (
    _printed as _printed,
)
from pycxx.std.containers import (
    _push_front as _push_front,
)
from pycxx.std.containers import (
    _range_span as _range_span,
)
from pycxx.std.containers import (
    _ranged as _ranged,
)
from pycxx.std.containers import (
    _ranged_vector as _ranged_vector,
)
from pycxx.std.containers import (
    _rebuilt as _rebuilt,
)
from pycxx.std.containers import (
    _renamed as _renamed,
)
from pycxx.std.containers import (
    _resolved_class as _resolved_class,
)
from pycxx.std.containers import (
    _sequence_class as _sequence_class,
)
from pycxx.std.containers import (
    _Set as _Set,
)
from pycxx.std.containers import (
    _set_class as _set_class,
)
from pycxx.std.containers import (
    _SetIterator as _SetIterator,
)
from pycxx.std.containers import (
    _shuffle as _shuffle,
)
from pycxx.std.containers import (
    _spelled as _spelled,
)
from pycxx.std.containers import (
    _split_arguments as _split_arguments,
)
from pycxx.std.containers import (
    _Stream as _Stream,
)
from pycxx.std.containers import (
    _Template as _Template,
)
from pycxx.std.containers import (
    _template_key as _template_key,
)
from pycxx.std.containers import (
    _templated as _templated,
)
from pycxx.std.containers import (
    _Typedef as _Typedef,
)
from pycxx.std.containers import (
    _unbraced as _unbraced,
)
from pycxx.std.containers import (
    _undeclared as _undeclared,
)
from pycxx.std.containers import (
    _Unset as _Unset,
)
from pycxx.std.containers import (
    _Vector as _Vector,
)
from pycxx.std.containers import (
    _vector_class as _vector_class,
)
from pycxx.std.containers import (
    _VectorIterator as _VectorIterator,
)
from pycxx.std.containers import (
    _wrapped as _wrapped,
)
from pycxx.std.containers import (
    advance as advance,
)
from pycxx.std.containers import (
    class_for as class_for,
)
from pycxx.std.containers import (
    cpp_name as cpp_name,
)
from pycxx.std.containers import (
    deduced as deduced,
)
from pycxx.std.containers import (
    element_spelling as element_spelling,
)
from pycxx.std.containers import (
    element_type as element_type,
)
from pycxx.std.containers import (
    equal_to as equal_to,
)
from pycxx.std.containers import (
    greater as greater,
)
from pycxx.std.containers import (
    greater_equal as greater_equal,
)
from pycxx.std.containers import (
    is_container_class as is_container_class,
)
from pycxx.std.containers import (
    is_map as is_map,
)
from pycxx.std.containers import (
    is_set as is_set,
)
from pycxx.std.containers import (
    is_vector as is_vector,
)
from pycxx.std.containers import (
    less as less,
)
from pycxx.std.containers import (
    less_equal as less_equal,
)
from pycxx.std.containers import (
    not_equal_to as not_equal_to,
)
from pycxx.std.containers import (
    priority_queue as priority_queue,
)
from pycxx.std.containers import (
    queue as queue,
)
from pycxx.std.containers import (
    set_type_resolver as set_type_resolver,
)
from pycxx.std.containers import (
    stack as stack,
)
from pycxx.std.containers import (
    std as std,
)
from pycxx.std.containers import (
    string as string,
)

__all__ = [
    "CPP_NAMES",
    "NPOS",
    "NUMBERS",
    "PYTHON_TYPES",
    "SMART_POINTERS",
    "STREAM_NAMES",
    "STRINGS",
    "TEMPLATES",
    "TYPE_ALIASES",
    "TYPE_RESOLVER",
    "advance",
    "class_for",
    "cpp_name",
    "deduced",
    "element_spelling",
    "element_type",
    "equal_to",
    "greater",
    "greater_equal",
    "is_set",
    "is_vector",
    "less",
    "less_equal",
    "not_equal_to",
    "priority_queue",
    "queue",
    "set_type_resolver",
    "stack",
    "std",
    "string",
    "is_container_class",
    "is_map",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
