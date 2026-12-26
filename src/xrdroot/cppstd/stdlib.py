"""``std::numeric_limits``, the smart pointers and ``std::remove``, for ``ROOT.std``.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import stdlib as _engine
from pycxx.std.stdlib import (
    _ATOMIC_CLASSES as _ATOMIC_CLASSES,
)
from pycxx.std.stdlib import (
    _COMPLEX_CLASSES as _COMPLEX_CLASSES,
)
from pycxx.std.stdlib import (
    _EMPTY as _EMPTY,
)
from pycxx.std.stdlib import (
    _KINDS as _KINDS,
)
from pycxx.std.stdlib import (
    _RAND_STATE as _RAND_STATE,
)
from pycxx.std.stdlib import (
    _TYPE_CONVERTERS as _TYPE_CONVERTERS,
)
from pycxx.std.stdlib import (
    ATOMIC_VALUES as ATOMIC_VALUES,
)
from pycxx.std.stdlib import (
    COMPLEX_MATH as COMPLEX_MATH,
)
from pycxx.std.stdlib import (
    COMPLEX_NAMES as COMPLEX_NAMES,
)
from pycxx.std.stdlib import (
    COMPLEX_NAMES_HYPERBOLIC as COMPLEX_NAMES_HYPERBOLIC,
)
from pycxx.std.stdlib import (
    COMPLEX_NAMES_SINE as COMPLEX_NAMES_SINE,
)
from pycxx.std.stdlib import (
    COMPLEX_PARTS as COMPLEX_PARTS,
)
from pycxx.std.stdlib import (
    FUNCTIONS as FUNCTIONS,
)
from pycxx.std.stdlib import (
    NUMPY_NAMES as NUMPY_NAMES,
)
from pycxx.std.stdlib import (
    RAND_MAX as RAND_MAX,
)
from pycxx.std.stdlib import (
    AnyValue as AnyValue,
)
from pycxx.std.stdlib import (
    _AnyCast as _AnyCast,
)
from pycxx.std.stdlib import (
    _argument as _argument,
)
from pycxx.std.stdlib import (
    _Atomic as _Atomic,
)
from pycxx.std.stdlib import (
    _builtin_hash as _builtin_hash,
)
from pycxx.std.stdlib import (
    _compiled as _compiled,
)
from pycxx.std.stdlib import (
    _Complex as _Complex,
)
from pycxx.std.stdlib import (
    _conjugate as _conjugate,
)
from pycxx.std.stdlib import (
    _cxx_name as _cxx_name,
)
from pycxx.std.stdlib import (
    _exponential as _exponential,
)
from pycxx.std.stdlib import (
    _floating as _floating,
)
from pycxx.std.stdlib import (
    _Forwarded as _Forwarded,
)
from pycxx.std.stdlib import (
    _FunctorBase as _FunctorBase,
)
from pycxx.std.stdlib import (
    _hyperbolic as _hyperbolic,
)
from pycxx.std.stdlib import (
    _integral as _integral,
)
from pycxx.std.stdlib import (
    _IteratorTag as _IteratorTag,
)
from pycxx.std.stdlib import (
    _Limits as _Limits,
)
from pycxx.std.stdlib import (
    _logarithm as _logarithm,
)
from pycxx.std.stdlib import (
    _logarithm_ten as _logarithm_ten,
)
from pycxx.std.stdlib import (
    _magnitude as _magnitude,
)
from pycxx.std.stdlib import (
    _MakeAny as _MakeAny,
)
from pycxx.std.stdlib import (
    _Namespace as _Namespace,
)
from pycxx.std.stdlib import (
    _norm as _norm,
)
from pycxx.std.stdlib import (
    _number as _number,
)
from pycxx.std.stdlib import (
    _NumericLimits as _NumericLimits,
)
from pycxx.std.stdlib import (
    _parts as _parts,
)
from pycxx.std.stdlib import (
    _Placeholder as _Placeholder,
)
from pycxx.std.stdlib import (
    _Placeholders as _Placeholders,
)
from pycxx.std.stdlib import (
    _power as _power,
)
from pycxx.std.stdlib import (
    _SmartPointer as _SmartPointer,
)
from pycxx.std.stdlib import (
    _square_root as _square_root,
)
from pycxx.std.stdlib import (
    _Tag as _Tag,
)
from pycxx.std.stdlib import (
    _tangent as _tangent,
)
from pycxx.std.stdlib import (
    _TemplateAlias as _TemplateAlias,
)
from pycxx.std.stdlib import (
    _trigonometry as _trigonometry,
)
from pycxx.std.stdlib import (
    align_val_t as align_val_t,
)
from pycxx.std.stdlib import (
    allocator as allocator,
)
from pycxx.std.stdlib import (
    any_cast as any_cast,
)
from pycxx.std.stdlib import (
    atomic_type as atomic_type,
)
from pycxx.std.stdlib import (
    auto_ptr as auto_ptr,
)
from pycxx.std.stdlib import (
    bad_alloc as bad_alloc,
)
from pycxx.std.stdlib import (
    basic_string as basic_string,
)
from pycxx.std.stdlib import (
    bidirectional_iterator_tag as bidirectional_iterator_tag,
)
from pycxx.std.stdlib import (
    binary_function as binary_function,
)
from pycxx.std.stdlib import (
    bind as bind,
)
from pycxx.std.stdlib import (
    char_traits as char_traits,
)
from pycxx.std.stdlib import (
    chrono_literals as chrono_literals,
)
from pycxx.std.stdlib import (
    complex_math as complex_math,
)
from pycxx.std.stdlib import (
    complex_type as complex_type,
)
from pycxx.std.stdlib import (
    cv_status as cv_status,
)
from pycxx.std.stdlib import (
    enable_shared_from_this as enable_shared_from_this,
)
from pycxx.std.stdlib import (
    experimental as experimental,
)
from pycxx.std.stdlib import (
    false_type as false_type,
)
from pycxx.std.stdlib import (
    forward_as_tuple as forward_as_tuple,
)
from pycxx.std.stdlib import (
    forward_iterator_tag as forward_iterator_tag,
)
from pycxx.std.stdlib import (
    getenv as getenv,
)
from pycxx.std.stdlib import (
    hash as hash,
)
from pycxx.std.stdlib import (
    initializer_list as initializer_list,
)
from pycxx.std.stdlib import (
    input_iterator_tag as input_iterator_tag,
)
from pycxx.std.stdlib import (
    integral_constant as integral_constant,
)
from pycxx.std.stdlib import (
    iterator as iterator,
)
from pycxx.std.stdlib import (
    kilo as kilo,
)
from pycxx.std.stdlib import (
    kind_of as kind_of,
)
from pycxx.std.stdlib import (
    limit as limit,
)
from pycxx.std.stdlib import (
    limits_of as limits_of,
)
from pycxx.std.stdlib import (
    make_any as make_any,
)
from pycxx.std.stdlib import (
    max_align_t as max_align_t,
)
from pycxx.std.stdlib import (
    micro as micro,
)
from pycxx.std.stdlib import (
    milli as milli,
)
from pycxx.std.stdlib import (
    nano as nano,
)
from pycxx.std.stdlib import (
    nullopt as nullopt,
)
from pycxx.std.stdlib import (
    numeric_limits as numeric_limits,
)
from pycxx.std.stdlib import (
    optional as optional,
)
from pycxx.std.stdlib import (
    output_iterator_tag as output_iterator_tag,
)
from pycxx.std.stdlib import (
    placeholders as placeholders,
)
from pycxx.std.stdlib import (
    rand as rand,
)
from pycxx.std.stdlib import (
    random_access_iterator as random_access_iterator,
)
from pycxx.std.stdlib import (
    random_access_iterator_tag as random_access_iterator_tag,
)
from pycxx.std.stdlib import (
    regex as regex,
)
from pycxx.std.stdlib import (
    regex_match as regex_match,
)
from pycxx.std.stdlib import (
    regex_replace as regex_replace,
)
from pycxx.std.stdlib import (
    regex_search as regex_search,
)
from pycxx.std.stdlib import (
    remove as remove,
)
from pycxx.std.stdlib import (
    rename as rename,
)
from pycxx.std.stdlib import (
    reverse_iterator as reverse_iterator,
)
from pycxx.std.stdlib import (
    smart_pointer as smart_pointer,
)
from pycxx.std.stdlib import (
    srand as srand,
)
from pycxx.std.stdlib import (
    strerror as strerror,
)
from pycxx.std.stdlib import (
    terminate as terminate,
)
from pycxx.std.stdlib import (
    true_type as true_type,
)
from pycxx.std.stdlib import (
    tuple_type as tuple_type,
)
from pycxx.std.stdlib import (
    unary_function as unary_function,
)
from pycxx.std.stdlib import (
    underlying_type_t as underlying_type_t,
)

__all__ = [
    "ATOMIC_VALUES",
    "AnyValue",
    "COMPLEX_MATH",
    "COMPLEX_NAMES",
    "COMPLEX_NAMES_HYPERBOLIC",
    "COMPLEX_NAMES_SINE",
    "COMPLEX_PARTS",
    "FUNCTIONS",
    "NUMPY_NAMES",
    "RAND_MAX",
    "align_val_t",
    "allocator",
    "any_cast",
    "atomic_type",
    "auto_ptr",
    "bad_alloc",
    "basic_string",
    "bidirectional_iterator_tag",
    "binary_function",
    "bind",
    "char_traits",
    "chrono_literals",
    "complex_math",
    "complex_type",
    "cv_status",
    "enable_shared_from_this",
    "experimental",
    "false_type",
    "forward_as_tuple",
    "forward_iterator_tag",
    "getenv",
    "hash",
    "initializer_list",
    "input_iterator_tag",
    "integral_constant",
    "iterator",
    "kilo",
    "kind_of",
    "limit",
    "limits_of",
    "make_any",
    "max_align_t",
    "micro",
    "milli",
    "nano",
    "nullopt",
    "numeric_limits",
    "optional",
    "output_iterator_tag",
    "placeholders",
    "rand",
    "random_access_iterator",
    "random_access_iterator_tag",
    "regex",
    "regex_match",
    "regex_replace",
    "regex_search",
    "remove",
    "rename",
    "reverse_iterator",
    "smart_pointer",
    "srand",
    "strerror",
    "terminate",
    "true_type",
    "tuple_type",
    "unary_function",
    "underlying_type_t",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
