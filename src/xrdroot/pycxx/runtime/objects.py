"""What a translation calls for objects, pointers and arrays: the standard's, over :mod:`cppstd`.

The helpers here are what plain C++ means by ``delete``, placement ``new``
and ``*p``; a dialect's runtime may export its own of the same name for its
library's objects, which a translation in that dialect then calls instead.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...cppstd.buffers import CharBuffer
from ...cppstd.buffers import text_into as text_into
from ...cppstd.containers import std as _std
from ...cppstd.objects import AN_OBJECT as AN_OBJECT
from ...cppstd.objects import DTYPES as DTYPES
from ...cppstd.objects import INTEGRAL as INTEGRAL
from ...cppstd.objects import REAL as REAL
from ...cppstd.objects import UNGIVEN as UNGIVEN
from ...cppstd.objects import Candidate as Candidate
from ...cppstd.objects import CppException as CppException
from ...cppstd.objects import CppInvalidArgument as CppInvalidArgument
from ...cppstd.objects import CppOutOfRange as CppOutOfRange
from ...cppstd.objects import CppRuntimeError as CppRuntimeError
from ...cppstd.objects import Overloaded as Overloaded
from ...cppstd.objects import Pair as Pair
from ...cppstd.objects import _comparison as _comparison
from ...cppstd.objects import _fill as _fill
from ...cppstd.objects import _filled as _filled
from ...cppstd.objects import _fits as _fits
from ...cppstd.objects import _flat as _flat
from ...cppstd.objects import _object_array as _object_array
from ...cppstd.objects import _walked as _walked
from ...cppstd.objects import accumulate_op as accumulate_op
from ...cppstd.objects import adjacent_difference_range as adjacent_difference_range
from ...cppstd.objects import adjacent_find_range as adjacent_find_range
from ...cppstd.objects import array as array
from ...cppstd.objects import binary_search_range as binary_search_range
from ...cppstd.objects import caught_value as caught_value
from ...cppstd.objects import clamp as clamp
from ...cppstd.objects import convertible as convertible
from ...cppstd.objects import copy_if_range as copy_if_range
from ...cppstd.objects import count_if_range as count_if_range
from ...cppstd.objects import count_range as count_range
from ...cppstd.objects import dynamic_cast as dynamic_cast
from ...cppstd.objects import equal_bounds as equal_bounds
from ...cppstd.objects import equal_values as equal_values
from ...cppstd.objects import every_range as every_range
from ...cppstd.objects import exclusive_scan_range as exclusive_scan_range
from ...cppstd.objects import extreme_range as extreme_range
from ...cppstd.objects import fill_range as fill_range
from ...cppstd.objects import find_end_range as find_end_range
from ...cppstd.objects import find_first_of_range as find_first_of_range
from ...cppstd.objects import find_range as find_range
from ...cppstd.objects import for_each_range as for_each_range
from ...cppstd.objects import function_template as function_template
from ...cppstd.objects import generate_range as generate_range
from ...cppstd.objects import greatest_common_divisor as greatest_common_divisor
from ...cppstd.objects import includes_range as includes_range
from ...cppstd.objects import inclusive_scan_range as inclusive_scan_range
from ...cppstd.objects import inner_product_range as inner_product_range
from ...cppstd.objects import iota_range as iota_range
from ...cppstd.objects import is_heap_range as is_heap_range
from ...cppstd.objects import is_heap_until_range as is_heap_until_range
from ...cppstd.objects import is_partitioned_range as is_partitioned_range
from ...cppstd.objects import iterate as iterate
from ...cppstd.objects import least_common_multiple as least_common_multiple
from ...cppstd.objects import lexicographical_range as lexicographical_range
from ...cppstd.objects import lower_bound_place as lower_bound_place
from ...cppstd.objects import lower_bound_range as lower_bound_range
from ...cppstd.objects import make_heap_range as make_heap_range
from ...cppstd.objects import merged_range as merged_range
from ...cppstd.objects import midpoint as midpoint
from ...cppstd.objects import minmax_element_range as minmax_element_range
from ...cppstd.objects import minmax_range as minmax_range
from ...cppstd.objects import minmax_value as minmax_value
from ...cppstd.objects import mismatch_range as mismatch_range
from ...cppstd.objects import move_range as move_range
from ...cppstd.objects import nth_element_range as nth_element_range
from ...cppstd.objects import partial_sort_range as partial_sort_range
from ...cppstd.objects import partial_sum_range as partial_sum_range
from ...cppstd.objects import partition_point_range as partition_point_range
from ...cppstd.objects import partition_range as partition_range
from ...cppstd.objects import pointee as pointee
from ...cppstd.objects import pop_heap_range as pop_heap_range
from ...cppstd.objects import postinc as postinc
from ...cppstd.objects import preinc as preinc
from ...cppstd.objects import push_heap_range as push_heap_range
from ...cppstd.objects import reduce_range as reduce_range
from ...cppstd.objects import remove_if_range as remove_if_range
from ...cppstd.objects import remove_range as remove_range
from ...cppstd.objects import replace_if_range as replace_if_range
from ...cppstd.objects import replace_range as replace_range
from ...cppstd.objects import reverse_range as reverse_range
from ...cppstd.objects import rotate_range as rotate_range
from ...cppstd.objects import search_range as search_range
from ...cppstd.objects import set_attr as set_attr
from ...cppstd.objects import set_item as set_item
from ...cppstd.objects import set_range as set_range
from ...cppstd.objects import sort_heap_range as sort_heap_range
from ...cppstd.objects import sort_range as sort_range
from ...cppstd.objects import sorted_range as sorted_range
from ...cppstd.objects import swap_ranges_range as swap_ranges_range
from ...cppstd.objects import throw as throw
from ...cppstd.objects import transform_binary_range as transform_binary_range
from ...cppstd.objects import transform_reduce_range as transform_reduce_range
from ...cppstd.objects import unique_copy_range as unique_copy_range
from ...cppstd.objects import unique_range as unique_range
from ...cppstd.objects import upper_bound_place as upper_bound_place
from ...cppstd.objects import value_copy as value_copy
from ...cppstd.printf import memory_compare as memory_compare
from ...cppstd.printf import memory_copied as memory_copied
from ...cppstd.printf import memory_set as memory_set
from ...cppstd.printf import snprintf_text as snprintf_text
from ...cppstd.stdlib import alias as alias
from ...cppstd.stdlib import bad_alloc as CppBadAlloc
from ...cppstd.stdlib import release_shared as release_shared
from ...cppstd.stdlib import shared as shared
from ...cppstd.stdlib import use_count as use_count
from ..errors import Refusal

__all__ = [
    "array",
    "string",
    "auto_ptr",
    "char_array",
    "convertible",
    "function_template",
    "UNGIVEN",
    "Overloaded",
    "delete",
    "construct_at",
    "value_copy",
    "dynamic_cast",
    "set_item",
    "set_attr",
    "Pair",
    "iterate",
    "entries",
    "sort_range",
    "sorted_range",
    "reverse_range",
    "replace_range",
    "generate_range",
    "iota_range",
    "accumulate_op",
    "count_range",
    "for_each_range",
    "count_if_range",
    "rotate_range",
    "nth_element_range",
    "partial_sort_range",
    "inner_product_range",
    "extreme_range",
    "find_range",
    "unique_range",
    "remove_range",
    "snprintf_text",
    "memory_compare",
    "memory_copied",
    "memory_set",
    "adjacent_difference_range",
    "adjacent_find_range",
    "copy_if_range",
    "equal_bounds",
    "equal_values",
    "exclusive_scan_range",
    "find_end_range",
    "find_first_of_range",
    "greatest_common_divisor",
    "includes_range",
    "inclusive_scan_range",
    "is_heap_range",
    "is_heap_until_range",
    "is_partitioned_range",
    "least_common_multiple",
    "lexicographical_range",
    "lower_bound_place",
    "make_heap_range",
    "merged_range",
    "midpoint",
    "minmax_element_range",
    "minmax_range",
    "minmax_value",
    "mismatch_range",
    "move_range",
    "partition_point_range",
    "partition_range",
    "partial_sum_range",
    "pop_heap_range",
    "push_heap_range",
    "reduce_range",
    "remove_if_range",
    "replace_if_range",
    "search_range",
    "set_range",
    "sort_heap_range",
    "swap_ranges_range",
    "transform_binary_range",
    "transform_reduce_range",
    "unique_copy_range",
    "upper_bound_place",

    "every_range",
    "fill_range",
    "clamp",
    "lower_bound_range",
    "binary_search_range",
    "CppException",
    "CppBadAlloc",
    "CppInvalidArgument",
    "CppOutOfRange",
    "CppRuntimeError",
    "caught_value",
    "throw",
    "alias",
    "release_shared",
    "shared",
    "use_count",
    "deref",
    "pointee",
    "preinc",
    "postinc",
    "INTEGRAL",
    "REAL",
    "AN_OBJECT",
    "uninstantiated",
    "inherited",
    "base_member",
    "release",
    "set_heuristic",
]


def entries(value: Any) -> Any:
    """What an ``auto &`` loop over ``value`` walks: a ``std::map``'s own entries, which a
    write through ``p.second`` changes - and anything else as it is, element by element."""
    return value.entries() if hasattr(value, "entries") else value


def char_array(shape: Any, init: Any = None) -> Any:
    """``char name[2][8]``: the characters as one buffer of the shape declared.

    A ``char[N][M]`` is N rows of M bytes, not an array of C strings: ``name[i]``
    is a view of row ``i`` - the C string that row holds, which ``strcpy`` and
    ``&name[i][0]`` write in place - and ``name[i][j]`` its j-th byte. Each
    string of ``init`` is copied into a row of its own, NUL and all, as C
    initialises it; a braced list of characters fills the buffer in its own
    order, since that is the order C lays them down in.
    """
    out = np.zeros(tuple(int(size) for size in shape), dtype=np.int8).view(CharBuffer)
    if init is None:
        return out
    flat = out.reshape(-1)
    rows = flat.reshape(-1, out.shape[-1])
    for index, item in enumerate(_flat(init)):
        if isinstance(item, str):
            text_into(rows[index], item)
        else:
            flat[index] = int(item)
    return out


def inherited(obj: Any, name: str, host: Any) -> Any:
    """``f(...)`` in a method of a class derived from a library's class: the member ``f`` the
    object has - its class's or a base's, as C++ looks in the class first - or else the
    library's function of that name."""
    if hasattr(type(obj), name) or name in getattr(obj, "__dict__", ()):  # a data member too
        return getattr(obj, name)
    return getattr(host, name)


def base_member(base: Any, name: str, obj: Any) -> Any:
    """``Base::f(...)`` in a method: ``Base``'s own ``f`` called on this object - or, for a
    static member, the function itself."""
    import inspect

    raw = inspect.getattr_static(base, name)
    if isinstance(raw, (staticmethod, classmethod)) or not hasattr(raw, "__get__"):
        return getattr(base, name)
    return raw.__get__(obj, base)


#: cppyy's heuristic memory policy: off since ROOT 6.40 unless a program turns it on again.
HEURISTIC = False


def set_heuristic(enabled: bool) -> bool:
    """``ROOT.SetHeuristicMemoryPolicy``: turn the heuristic on or off; whether it was."""
    global HEURISTIC
    before, HEURISTIC = HEURISTIC, bool(enabled)
    return before


def release(obj: Any) -> None:
    """A call handing an instance to a non-const pointer parameter: with the heuristic on,
    the C++ side is assumed to keep it, so ``del`` leaves it alone - though an explicit
    ``TClass::Destructor`` still runs the destructor, as cppyy's proxy allows."""
    if HEURISTIC and hasattr(obj, "__dict__"):
        obj.__dict__["_cxx_released"] = True


def delete(obj: Any) -> bool:
    """``delete p``: a class's destructor runs, if it has one - and whether it had."""
    destructor = getattr(obj, "_destruct", None)
    if callable(destructor):
        destructor()
        return True
    return False


def construct_at(container: Any, index: Any, obj: Any) -> Any:
    """``new (&a[i]) T(args)``: ``obj`` put in slot ``index`` of ``container``.

    Placement new is handed the memory of slot ``i``; here the object is built
    first and the container given it, which is the same container of the
    same objects afterwards.
    """
    container[index] = obj
    return obj


def deref(pointer: Any) -> Any:
    """``*p`` when the type of ``p`` was not known: a cell's value, an array's first element, or
    the element an iterator of the kit's is at.

    A library object that holds a value as a cell does says so with a true
    ``_cint_cell``.
    """
    if isinstance(pointer, (np.ndarray, list)):
        return pointer[0]  # a C array
    dereference = getattr(pointer, "__deref__", None)
    if callable(dereference):
        return dereference()
    return held(pointer)


def held(pointer: Any) -> Any:
    """What a cell, a reference or a library's value holder holds - or ``pointer`` itself."""
    named = type(pointer).__name__ in ("Cell", "ItemRef", "AttrRef")
    holds = named or getattr(pointer, "_cint_cell", False)
    holds = holds or getattr(pointer, "_cint_shared", False)
    if holds and hasattr(pointer, "value"):
        return pointer.value
    return pointer


def uninstantiated(template: str, why: str) -> None:
    """A template used where its arguments were not worked out, whose body needs them.

    Each instance of a template is translated with its arguments in; the
    template itself, for a use whose arguments the translator could not
    tell, only where its body does not depend on them. Where it does, using
    it is refused here, when it is used, with the reason the body could not
    be written.
    """
    raise Refusal(f"{template}, used where its template arguments are not known: {why}")


#: ``std::string``: Python's ``str``, which is what a translated ``std::string`` is.
string = _std.string
#: ``std::auto_ptr<T>``: the pointer it holds, as ``std::unique_ptr``'s is.
auto_ptr = _std.auto_ptr
