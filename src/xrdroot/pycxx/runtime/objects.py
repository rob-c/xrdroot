"""What a translation calls for objects, pointers and arrays: the standard's, over :mod:`cppstd`.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import objects as _engine
from pycxx.runtime.objects import (
    AN_OBJECT as AN_OBJECT,
)
from pycxx.runtime.objects import (
    DTYPES as DTYPES,
)
from pycxx.runtime.objects import (
    HEURISTIC as HEURISTIC,
)
from pycxx.runtime.objects import (
    INTEGRAL as INTEGRAL,
)
from pycxx.runtime.objects import (
    REAL as REAL,
)
from pycxx.runtime.objects import (
    STATIC as STATIC,
)
from pycxx.runtime.objects import (
    UNGIVEN as UNGIVEN,
)
from pycxx.runtime.objects import (
    Candidate as Candidate,
)
from pycxx.runtime.objects import (
    CharBuffer as CharBuffer,
)
from pycxx.runtime.objects import (
    CppException as CppException,
)
from pycxx.runtime.objects import (
    NullPointer as NullPointer,
)
from pycxx.runtime.objects import (
    Overloaded as Overloaded,
)
from pycxx.runtime.objects import (
    Pair as Pair,
)
from pycxx.runtime.objects import (
    Refusal as Refusal,
)
from pycxx.runtime.objects import (
    Unconstructed as Unconstructed,
)
from pycxx.runtime.objects import (
    _comparison as _comparison,
)
from pycxx.runtime.objects import (
    _fill as _fill,
)
from pycxx.runtime.objects import (
    _filled as _filled,
)
from pycxx.runtime.objects import (
    _fits as _fits,
)
from pycxx.runtime.objects import (
    _flat as _flat,
)
from pycxx.runtime.objects import (
    _object_array as _object_array,
)
from pycxx.runtime.objects import (
    _walked as _walked,
)
from pycxx.runtime.objects import (
    accumulate_op as accumulate_op,
)
from pycxx.runtime.objects import (
    advance as advance,
)
from pycxx.runtime.objects import (
    array as array,
)
from pycxx.runtime.objects import (
    base_member as base_member,
)
from pycxx.runtime.objects import (
    char_array as char_array,
)
from pycxx.runtime.objects import (
    char_joined as char_joined,
)
from pycxx.runtime.objects import (
    construct_at as construct_at,
)
from pycxx.runtime.objects import (
    convertible as convertible,
)
from pycxx.runtime.objects import (
    count_if_range as count_if_range,
)
from pycxx.runtime.objects import (
    default_filled as default_filled,
)
from pycxx.runtime.objects import (
    delete as delete,
)
from pycxx.runtime.objects import (
    deref as deref,
)
from pycxx.runtime.objects import (
    dynamic_cast as dynamic_cast,
)
from pycxx.runtime.objects import (
    equal_ranges as equal_ranges,
)
from pycxx.runtime.objects import (
    exiting as exiting,
)
from pycxx.runtime.objects import (
    fill_n_at as fill_n_at,
)
from pycxx.runtime.objects import (
    fill_range as fill_range,
)
from pycxx.runtime.objects import (
    find_range as find_range,
)
from pycxx.runtime.objects import (
    for_each_range as for_each_range,
)
from pycxx.runtime.objects import (
    function_template as function_template,
)
from pycxx.runtime.objects import (
    generate_range as generate_range,
)
from pycxx.runtime.objects import (
    held as held,
)
from pycxx.runtime.objects import (
    inherited as inherited,
)
from pycxx.runtime.objects import (
    iota_range as iota_range,
)
from pycxx.runtime.objects import (
    iterate as iterate,
)
from pycxx.runtime.objects import (
    moved_at_once as moved_at_once,
)
from pycxx.runtime.objects import (
    moved_in as moved_in,
)
from pycxx.runtime.objects import (
    null_of as null_of,
)
from pycxx.runtime.objects import (
    pointee as pointee,
)
from pycxx.runtime.objects import (
    postinc as postinc,
)
from pycxx.runtime.objects import (
    preinc as preinc,
)
from pycxx.runtime.objects import (
    release as release,
)
from pycxx.runtime.objects import (
    replace_range as replace_range,
)
from pycxx.runtime.objects import (
    require_concrete as require_concrete,
)
from pycxx.runtime.objects import (
    reverse_range as reverse_range,
)
from pycxx.runtime.objects import (
    set_attr as set_attr,
)
from pycxx.runtime.objects import (
    set_heuristic as set_heuristic,
)
from pycxx.runtime.objects import (
    set_item as set_item,
)
from pycxx.runtime.objects import (
    size_of as size_of,
)
from pycxx.runtime.objects import (
    sizeof_value as sizeof_value,
)
from pycxx.runtime.objects import (
    sort_range as sort_range,
)
from pycxx.runtime.objects import (
    sorted_range as sorted_range,
)
from pycxx.runtime.objects import (
    static_storage as static_storage,
)
from pycxx.runtime.objects import (
    text_into as text_into,
)
from pycxx.runtime.objects import (
    throw as throw,
)
from pycxx.runtime.objects import (
    uninstantiated as uninstantiated,
)
from pycxx.runtime.objects import (
    value_copy as value_copy,
)
from pycxx.runtime.objects import (
    what_of as what_of,
)

__all__ = [
    "AN_OBJECT",
    "Candidate",
    "CharBuffer",
    "CppException",
    "DTYPES",
    "HEURISTIC",
    "INTEGRAL",
    "Overloaded",
    "Pair",
    "REAL",
    "Refusal",
    "UNGIVEN",
    "Unconstructed",
    "accumulate_op",
    "advance",
    "array",
    "base_member",
    "char_array",
    "char_joined",
    "construct_at",
    "convertible",
    "count_if_range",
    "default_filled",
    "moved_in",
    "delete",
    "deref",
    "dynamic_cast",
    "equal_ranges",
    "fill_n_at",
    "fill_range",
    "moved_at_once",
    "find_range",
    "for_each_range",
    "function_template",
    "generate_range",
    "held",
    "inherited",
    "iota_range",
    "iterate",
    "null_of",
    "pointee",
    "postinc",
    "preinc",
    "release",
    "replace_range",
    "require_concrete",
    "reverse_range",
    "set_attr",
    "set_heuristic",
    "set_item",
    "size_of",
    "sort_range",
    "sorted_range",
    "text_into",
    "throw",
    "uninstantiated",
    "value_copy",
    "what_of",
    "NullPointer",
    "STATIC",
    "exiting",
    "sizeof_value",
    "static_storage",
]

import sys as _sys

_sys.modules[__name__] = _engine
