"""Objects, arrays and overloads: the C++ a translation leans on that is not arithmetic.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import objects as _engine
from pycppstd.objects import (
    AN_OBJECT as AN_OBJECT,
)
from pycppstd.objects import (
    CHARACTERS as CHARACTERS,
)
from pycppstd.objects import (
    CONVERTED as CONVERTED,
)
from pycppstd.objects import (
    DTYPES as DTYPES,
)
from pycppstd.objects import (
    INTEGRAL as INTEGRAL,
)
from pycppstd.objects import (
    REAL as REAL,
)
from pycppstd.objects import (
    UNGIVEN as UNGIVEN,
)
from pycppstd.objects import (
    Candidate as Candidate,
)
from pycppstd.objects import (
    CharBuffer as CharBuffer,
)
from pycppstd.objects import (
    CppException as CppException,
)
from pycppstd.objects import (
    CppInvalidArgument as CppInvalidArgument,
)
from pycppstd.objects import (
    CppRuntimeError as CppRuntimeError,
)
from pycppstd.objects import (
    ItemRef as ItemRef,
)
from pycppstd.objects import (
    ObjectArray as ObjectArray,
)
from pycppstd.objects import (
    Overloaded as Overloaded,
)
from pycppstd.objects import (
    Pair as Pair,
)
from pycppstd.objects import (
    _accepts as _accepts,
)
from pycppstd.objects import (
    _agrees as _agrees,
)
from pycppstd.objects import (
    _arguments as _arguments,
)
from pycppstd.objects import (
    _as as _as,
)
from pycppstd.objects import (
    _bare as _bare,
)
from pycppstd.objects import (
    _comparison as _comparison,
)
from pycppstd.objects import (
    _converted as _converted,
)
from pycppstd.objects import (
    _counting as _counting,
)
from pycppstd.objects import (
    _drew as _drew,
)
from pycppstd.objects import (
    _fill as _fill,
)
from pycppstd.objects import (
    _filled as _filled,
)
from pycppstd.objects import (
    _first as _first,
)
from pycppstd.objects import (
    _fits as _fits,
)
from pycppstd.objects import (
    _flat as _flat,
)
from pycppstd.objects import (
    _made as _made,
)
from pycppstd.objects import (
    _matches as _matches,
)
from pycppstd.objects import (
    _number as _number,
)
from pycppstd.objects import (
    _object_array as _object_array,
)
from pycppstd.objects import (
    _ObjectKind as _ObjectKind,
)
from pycppstd.objects import (
    _operand as _operand,
)
from pycppstd.objects import (
    _operator as _operator,
)
from pycppstd.objects import (
    _own as _own,
)
from pycppstd.objects import (
    _pins as _pins,
)
from pycppstd.objects import (
    _ranked as _ranked,
)
from pycppstd.objects import (
    _same_shape as _same_shape,
)
from pycppstd.objects import (
    _shaped as _shaped,
)
from pycppstd.objects import (
    _spaceless as _spaceless,
)
from pycppstd.objects import (
    _Ungiven as _Ungiven,
)
from pycppstd.objects import (
    _walked as _walked,
)
from pycppstd.objects import (
    accumulate_op as accumulate_op,
)
from pycppstd.objects import (
    advance as advance,
)
from pycppstd.objects import (
    array as array,
)
from pycppstd.objects import (
    convertible as convertible,
)
from pycppstd.objects import (
    count_if_range as count_if_range,
)
from pycppstd.objects import (
    cpp_name_of as cpp_name_of,
)
from pycppstd.objects import (
    dynamic_cast as dynamic_cast,
)
from pycppstd.objects import (
    equal_ranges as equal_ranges,
)
from pycppstd.objects import (
    fill_n_at as fill_n_at,
)
from pycppstd.objects import (
    find_range as find_range,
)
from pycppstd.objects import (
    for_each_range as for_each_range,
)
from pycppstd.objects import (
    function_template as function_template,
)
from pycppstd.objects import (
    generate_range as generate_range,
)
from pycppstd.objects import (
    iota_range as iota_range,
)
from pycppstd.objects import (
    iterate as iterate,
)
from pycppstd.objects import (
    next_permutation_range as next_permutation_range,
)
from pycppstd.objects import (
    pointee as pointee,
)
from pycppstd.objects import (
    postinc as postinc,
)
from pycppstd.objects import (
    preinc as preinc,
)
from pycppstd.objects import (
    replace_range as replace_range,
)
from pycppstd.objects import (
    reverse_range as reverse_range,
)
from pycppstd.objects import (
    set_attr as set_attr,
)
from pycppstd.objects import (
    set_item as set_item,
)
from pycppstd.objects import (
    shuffle_range as shuffle_range,
)
from pycppstd.objects import (
    size_of as size_of,
)
from pycppstd.objects import (
    sort_range as sort_range,
)
from pycppstd.objects import (
    sorted_range as sorted_range,
)
from pycppstd.objects import (
    throw as throw,
)
from pycppstd.objects import (
    value_copy as value_copy,
)

__all__ = [
    "AN_OBJECT",
    "CHARACTERS",
    "CONVERTED",
    "Candidate",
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
