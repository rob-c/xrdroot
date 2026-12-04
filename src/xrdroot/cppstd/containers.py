"""``ROOT.std``: the C++ standard library's containers, as PyROOT scripts use them.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import containers as _engine
from pycppstd.containers import (
    _ARRAY_TYPE as _ARRAY_TYPE,
)
from pycppstd.containers import (
    _CHAR_TYPES as _CHAR_TYPES,
)
from pycppstd.containers import (
    _COMPARISONS as _COMPARISONS,
)
from pycppstd.containers import (
    _DTYPE_CLASSES as _DTYPE_CLASSES,
)
from pycppstd.containers import (
    _DTYPE_META as _DTYPE_META,
)
from pycppstd.containers import (
    _DTYPE_NAMES as _DTYPE_NAMES,
)
from pycppstd.containers import (
    _NUMERIC_ASSIGN_READERS as _NUMERIC_ASSIGN_READERS,
)
from pycppstd.containers import (
    _NUMERIC_READERS as _NUMERIC_READERS,
)
from pycppstd.containers import (
    _ONE_BYTE as _ONE_BYTE,
)
from pycppstd.containers import (
    _OPAQUE as _OPAQUE,
)
from pycppstd.containers import (
    CPP_NAMES as CPP_NAMES,
)
from pycppstd.containers import (
    NPOS as NPOS,
)
from pycppstd.containers import (
    NUMBERS as NUMBERS,
)
from pycppstd.containers import (
    PYTHON_TYPES as PYTHON_TYPES,
)
from pycppstd.containers import (
    SMART_POINTERS as SMART_POINTERS,
)
from pycppstd.containers import (
    STREAM_NAMES as STREAM_NAMES,
)
from pycppstd.containers import (
    STRINGS as STRINGS,
)
from pycppstd.containers import (
    TEMPLATES as TEMPLATES,
)
from pycppstd.containers import (
    TYPE_ALIASES as TYPE_ALIASES,
)
from pycppstd.containers import (
    TYPE_RESOLVER as TYPE_RESOLVER,
)
from pycppstd.containers import (
    _Adapter as _Adapter,
)
from pycppstd.containers import (
    _array_type as _array_type,
)
from pycppstd.containers import (
    _arrayed as _arrayed,
)
from pycppstd.containers import (
    _ArrayTemplate as _ArrayTemplate,
)
from pycppstd.containers import (
    _canonical as _canonical,
)
from pycppstd.containers import (
    _class_type as _class_type,
)
from pycppstd.containers import (
    _Comparator as _Comparator,
)
from pycppstd.containers import (
    _constructed as _constructed,
)
from pycppstd.containers import (
    _Container as _Container,
)
from pycppstd.containers import (
    _converted as _converted,
)
from pycppstd.containers import (
    _DeclaredIterator as _DeclaredIterator,
)
from pycppstd.containers import (
    _deduced_type as _deduced_type,
)
from pycppstd.containers import (
    _default as _default,
)
from pycppstd.containers import (
    _distance as _distance,
)
from pycppstd.containers import (
    _element as _element,
)
from pycppstd.containers import (
    _emplaced as _emplaced,
)
from pycppstd.containers import (
    _forward_list_class as _forward_list_class,
)
from pycppstd.containers import (
    _generate as _generate,
)
from pycppstd.containers import (
    _GetTemplate as _GetTemplate,
)
from pycppstd.containers import (
    _hashed_elements as _hashed_elements,
)
from pycppstd.containers import (
    _hashed_tally as _hashed_tally,
)
from pycppstd.containers import (
    _held as _held,
)
from pycppstd.containers import (
    _insertion as _insertion,
)
from pycppstd.containers import (
    _is_type as _is_type,
)
from pycppstd.containers import (
    _list_class as _list_class,
)
from pycppstd.containers import (
    _list_removed as _list_removed,
)
from pycppstd.containers import (
    _list_reversed as _list_reversed,
)
from pycppstd.containers import (
    _list_sorted as _list_sorted,
)
from pycppstd.containers import (
    _list_unique as _list_unique,
)
from pycppstd.containers import (
    _make_pair as _make_pair,
)
from pycppstd.containers import (
    _make_tuple as _make_tuple,
)
from pycppstd.containers import (
    _Map as _Map,
)
from pycppstd.containers import (
    _map_class as _map_class,
)
from pycppstd.containers import (
    _MapIterator as _MapIterator,
)
from pycppstd.containers import (
    _MultiMap as _MultiMap,
)
from pycppstd.containers import (
    _multimap_class as _multimap_class,
)
from pycppstd.containers import (
    _Multiset as _Multiset,
)
from pycppstd.containers import (
    _multiset_class as _multiset_class,
)
from pycppstd.containers import (
    _Namespace as _Namespace,
)
from pycppstd.containers import (
    _next_permutation as _next_permutation,
)
from pycppstd.containers import (
    _numeric_dtype as _numeric_dtype,
)
from pycppstd.containers import (
    _ObjectVector as _ObjectVector,
)
from pycppstd.containers import (
    _opaque as _opaque,
)
from pycppstd.containers import (
    _ordered_by_less as _ordered_by_less,
)
from pycppstd.containers import (
    _Pair as _Pair,
)
from pycppstd.containers import (
    _pair_class as _pair_class,
)
from pycppstd.containers import (
    _pop_back as _pop_back,
)
from pycppstd.containers import (
    _pop_front as _pop_front,
)
from pycppstd.containers import (
    _printed as _printed,
)
from pycppstd.containers import (
    _push_front as _push_front,
)
from pycppstd.containers import (
    _range_span as _range_span,
)
from pycppstd.containers import (
    _ranged as _ranged,
)
from pycppstd.containers import (
    _ranged_vector as _ranged_vector,
)
from pycppstd.containers import (
    _rebuilt as _rebuilt,
)
from pycppstd.containers import (
    _renamed as _renamed,
)
from pycppstd.containers import (
    _resolved_class as _resolved_class,
)
from pycppstd.containers import (
    _sequence_class as _sequence_class,
)
from pycppstd.containers import (
    _Set as _Set,
)
from pycppstd.containers import (
    _set_class as _set_class,
)
from pycppstd.containers import (
    _SetIterator as _SetIterator,
)
from pycppstd.containers import (
    _shuffle as _shuffle,
)
from pycppstd.containers import (
    _spelled as _spelled,
)
from pycppstd.containers import (
    _split_arguments as _split_arguments,
)
from pycppstd.containers import (
    _Stream as _Stream,
)
from pycppstd.containers import (
    _Template as _Template,
)
from pycppstd.containers import (
    _template_key as _template_key,
)
from pycppstd.containers import (
    _templated as _templated,
)
from pycppstd.containers import (
    _Typedef as _Typedef,
)
from pycppstd.containers import (
    _unbraced as _unbraced,
)
from pycppstd.containers import (
    _undeclared as _undeclared,
)
from pycppstd.containers import (
    _Unset as _Unset,
)
from pycppstd.containers import (
    _Vector as _Vector,
)
from pycppstd.containers import (
    _vector_class as _vector_class,
)
from pycppstd.containers import (
    _VectorIterator as _VectorIterator,
)
from pycppstd.containers import (
    _wrapped as _wrapped,
)
from pycppstd.containers import (
    advance as advance,
)
from pycppstd.containers import (
    class_for as class_for,
)
from pycppstd.containers import (
    cpp_name as cpp_name,
)
from pycppstd.containers import (
    deduced as deduced,
)
from pycppstd.containers import (
    element_spelling as element_spelling,
)
from pycppstd.containers import (
    element_type as element_type,
)
from pycppstd.containers import (
    equal_to as equal_to,
)
from pycppstd.containers import (
    greater as greater,
)
from pycppstd.containers import (
    greater_equal as greater_equal,
)
from pycppstd.containers import (
    is_container_class as is_container_class,
)
from pycppstd.containers import (
    is_map as is_map,
)
from pycppstd.containers import (
    is_set as is_set,
)
from pycppstd.containers import (
    is_vector as is_vector,
)
from pycppstd.containers import (
    less as less,
)
from pycppstd.containers import (
    less_equal as less_equal,
)
from pycppstd.containers import (
    not_equal_to as not_equal_to,
)
from pycppstd.containers import (
    priority_queue as priority_queue,
)
from pycppstd.containers import (
    queue as queue,
)
from pycppstd.containers import (
    set_type_resolver as set_type_resolver,
)
from pycppstd.containers import (
    stack as stack,
)
from pycppstd.containers import (
    std as std,
)
from pycppstd.containers import (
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
