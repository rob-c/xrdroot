"""Objects, arrays and overloads: the C++ a translation leans on that is not arithmetic.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import objects as _engine
from pycxx.std.objects import (
    AN_OBJECT as AN_OBJECT,
)
from pycxx.std.objects import (
    CHARACTERS as CHARACTERS,
)
from pycxx.std.objects import (
    CONVERTED as CONVERTED,
)
from pycxx.std.objects import (
    DTYPES as DTYPES,
)
from pycxx.std.objects import (
    INTEGRAL as INTEGRAL,
)
from pycxx.std.objects import (
    REAL as REAL,
)
from pycxx.std.objects import (
    UNGIVEN as UNGIVEN,
)
from pycxx.std.objects import (
    Candidate as Candidate,
)
from pycxx.std.objects import (
    CArray as CArray,
)
from pycxx.std.objects import (
    CharBuffer as CharBuffer,
)
from pycxx.std.objects import (
    CppException as CppException,
)
from pycxx.std.objects import (
    CppInvalidArgument as CppInvalidArgument,
)
from pycxx.std.objects import (
    CppRuntimeError as CppRuntimeError,
)
from pycxx.std.objects import (
    ItemRef as ItemRef,
)
from pycxx.std.objects import (
    ObjectArray as ObjectArray,
)
from pycxx.std.objects import (
    Overloaded as Overloaded,
)
from pycxx.std.objects import (
    Pair as Pair,
)
from pycxx.std.objects import (
    _accepts as _accepts,
)
from pycxx.std.objects import (
    _agrees as _agrees,
)
from pycxx.std.objects import (
    _arguments as _arguments,
)
from pycxx.std.objects import (
    _as as _as,
)
from pycxx.std.objects import (
    _bare as _bare,
)
from pycxx.std.objects import (
    _comparison as _comparison,
)
from pycxx.std.objects import (
    _converted as _converted,
)
from pycxx.std.objects import (
    _counting as _counting,
)
from pycxx.std.objects import (
    _drew as _drew,
)
from pycxx.std.objects import (
    _fill as _fill,
)
from pycxx.std.objects import (
    _filled as _filled,
)
from pycxx.std.objects import (
    _first as _first,
)
from pycxx.std.objects import (
    _fits as _fits,
)
from pycxx.std.objects import (
    _flat as _flat,
)
from pycxx.std.objects import (
    _made as _made,
)
from pycxx.std.objects import (
    _matches as _matches,
)
from pycxx.std.objects import (
    _number as _number,
)
from pycxx.std.objects import (
    _object_array as _object_array,
)
from pycxx.std.objects import (
    _ObjectKind as _ObjectKind,
)
from pycxx.std.objects import (
    _operand as _operand,
)
from pycxx.std.objects import (
    _operator as _operator,
)
from pycxx.std.objects import (
    _own as _own,
)
from pycxx.std.objects import (
    _pins as _pins,
)
from pycxx.std.objects import (
    _ranked as _ranked,
)
from pycxx.std.objects import (
    _same_shape as _same_shape,
)
from pycxx.std.objects import (
    _shaped as _shaped,
)
from pycxx.std.objects import (
    _spaceless as _spaceless,
)
from pycxx.std.objects import (
    _Ungiven as _Ungiven,
)
from pycxx.std.objects import (
    _walked as _walked,
)
from pycxx.std.objects import (
    accumulate_op as accumulate_op,
)
from pycxx.std.objects import (
    advance as advance,
)
from pycxx.std.objects import (
    array as array,
)
from pycxx.std.objects import (
    convertible as convertible,
)
from pycxx.std.objects import (
    count_if_range as count_if_range,
)
from pycxx.std.objects import (
    cpp_name_of as cpp_name_of,
)
from pycxx.std.objects import (
    dynamic_cast as dynamic_cast,
)
from pycxx.std.objects import (
    equal_ranges as equal_ranges,
)
from pycxx.std.objects import (
    fill_n_at as fill_n_at,
)
from pycxx.std.objects import (
    fill_range as fill_range,
)
from pycxx.std.objects import (
    find_range as find_range,
)
from pycxx.std.objects import (
    for_each_range as for_each_range,
)
from pycxx.std.objects import (
    function_template as function_template,
)
from pycxx.std.objects import (
    generate_range as generate_range,
)
from pycxx.std.objects import (
    iota_range as iota_range,
)
from pycxx.std.objects import (
    iterate as iterate,
)
from pycxx.std.objects import (
    moved_at_once as moved_at_once,
)
from pycxx.std.objects import (
    next_permutation_range as next_permutation_range,
)
from pycxx.std.objects import (
    pointee as pointee,
)
from pycxx.std.objects import (
    postinc as postinc,
)
from pycxx.std.objects import (
    preinc as preinc,
)
from pycxx.std.objects import (
    replace_range as replace_range,
)
from pycxx.std.objects import (
    reverse_range as reverse_range,
)
from pycxx.std.objects import (
    set_attr as set_attr,
)
from pycxx.std.objects import (
    set_item as set_item,
)
from pycxx.std.objects import (
    shuffle_range as shuffle_range,
)
from pycxx.std.objects import (
    size_of as size_of,
)
from pycxx.std.objects import (
    sort_range as sort_range,
)
from pycxx.std.objects import (
    sorted_range as sorted_range,
)
from pycxx.std.objects import (
    throw as throw,
)
from pycxx.std.objects import (
    value_copy as value_copy,
)

__all__ = [
    "AN_OBJECT",
    "CHARACTERS",
    "CONVERTED",
    "Candidate",
    "CArray",
    "CharBuffer",
    "CppException",
    "CppInvalidArgument",
    "CppRuntimeError",
    "DTYPES",
    "INTEGRAL",
    "ItemRef",
    "ObjectArray",
    "Overloaded",
    "Pair",
    "REAL",
    "UNGIVEN",
    "accumulate_op",
    "advance",
    "array",
    "convertible",
    "count_if_range",
    "cpp_name_of",
    "dynamic_cast",
    "equal_ranges",
    "fill_n_at",
    "fill_range",
    "moved_at_once",
    "find_range",
    "for_each_range",
    "function_template",
    "generate_range",
    "iota_range",
    "iterate",
    "next_permutation_range",
    "pointee",
    "postinc",
    "preinc",
    "replace_range",
    "reverse_range",
    "set_attr",
    "set_item",
    "shuffle_range",
    "size_of",
    "sort_range",
    "sorted_range",
    "throw",
    "value_copy",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
