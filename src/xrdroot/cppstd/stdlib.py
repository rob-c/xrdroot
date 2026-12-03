"""``std::numeric_limits``, the smart pointers and ``std::remove``, for ``ROOT.std``.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import stdlib as _engine
from pycppstd.stdlib import (
    _ATOMIC_CLASSES as _ATOMIC_CLASSES,
)
from pycppstd.stdlib import (
    _COMPLEX_CLASSES as _COMPLEX_CLASSES,
)
from pycppstd.stdlib import (
    _EMPTY as _EMPTY,
)
from pycppstd.stdlib import (
    _KINDS as _KINDS,
)
from pycppstd.stdlib import (
    _RAND_STATE as _RAND_STATE,
)
from pycppstd.stdlib import (
    _TYPE_CONVERTERS as _TYPE_CONVERTERS,
)
from pycppstd.stdlib import (
    ATOMIC_VALUES as ATOMIC_VALUES,
)
from pycppstd.stdlib import (
    COMPLEX_MATH as COMPLEX_MATH,
)
from pycppstd.stdlib import (
    COMPLEX_NAMES as COMPLEX_NAMES,
)
from pycppstd.stdlib import (
    COMPLEX_NAMES_HYPERBOLIC as COMPLEX_NAMES_HYPERBOLIC,
)
from pycppstd.stdlib import (
    COMPLEX_NAMES_SINE as COMPLEX_NAMES_SINE,
)
from pycppstd.stdlib import (
    COMPLEX_PARTS as COMPLEX_PARTS,
)
from pycppstd.stdlib import (
    FUNCTIONS as FUNCTIONS,
)
from pycppstd.stdlib import (
    LARGE_MEAN as LARGE_MEAN,
)
from pycppstd.stdlib import (
    NUMPY_NAMES as NUMPY_NAMES,
)
from pycppstd.stdlib import (
    RAND_MAX as RAND_MAX,
)
from pycppstd.stdlib import (
    AnyValue as AnyValue,
)
from pycppstd.stdlib import (
    _AnyCast as _AnyCast,
)
from pycppstd.stdlib import (
    _argument as _argument,
)
from pycppstd.stdlib import (
    _Atomic as _Atomic,
)
from pycppstd.stdlib import (
    _builtin_hash as _builtin_hash,
)
from pycppstd.stdlib import (
    _compiled as _compiled,
)
from pycppstd.stdlib import (
    _Complex as _Complex,
)
from pycppstd.stdlib import (
    _conjugate as _conjugate,
)
from pycppstd.stdlib import (
    _cxx_name as _cxx_name,
)
from pycppstd.stdlib import (
    _exponential as _exponential,
)
from pycppstd.stdlib import (
    _floating as _floating,
)
from pycppstd.stdlib import (
    _Forwarded as _Forwarded,
)
from pycppstd.stdlib import (
    _FunctorBase as _FunctorBase,
)
from pycppstd.stdlib import (
    _hyperbolic as _hyperbolic,
)
from pycppstd.stdlib import (
    _integral as _integral,
)
from pycppstd.stdlib import (
    _IteratorTag as _IteratorTag,
)
from pycppstd.stdlib import (
    _Limits as _Limits,
)
from pycppstd.stdlib import (
    _logarithm as _logarithm,
)
from pycppstd.stdlib import (
    _logarithm_ten as _logarithm_ten,
)
from pycppstd.stdlib import (
    _magnitude as _magnitude,
)
from pycppstd.stdlib import (
    _MakeAny as _MakeAny,
)
from pycppstd.stdlib import (
    _Namespace as _Namespace,
)
from pycppstd.stdlib import (
    _norm as _norm,
)
from pycppstd.stdlib import (
    _number as _number,
)
from pycppstd.stdlib import (
    _NumericLimits as _NumericLimits,
)
from pycppstd.stdlib import (
    _parts as _parts,
)
from pycppstd.stdlib import (
    _Placeholder as _Placeholder,
)
from pycppstd.stdlib import (
    _Placeholders as _Placeholders,
)
from pycppstd.stdlib import (
    _power as _power,
)
from pycppstd.stdlib import (
    _SmartPointer as _SmartPointer,
)
from pycppstd.stdlib import (
    _square_root as _square_root,
)
from pycppstd.stdlib import (
    _Tag as _Tag,
)
from pycppstd.stdlib import (
    _tangent as _tangent,
)
from pycppstd.stdlib import (
    _TemplateAlias as _TemplateAlias,
)
from pycppstd.stdlib import (
    _trigonometry as _trigonometry,
)
from pycppstd.stdlib import (
    align_val_t as align_val_t,
)
from pycppstd.stdlib import (
    allocator as allocator,
)
from pycppstd.stdlib import (
    any_cast as any_cast,
)
from pycppstd.stdlib import (
    atomic_type as atomic_type,
)
from pycppstd.stdlib import (
    auto_ptr as auto_ptr,
)
from pycppstd.stdlib import (
    bad_alloc as bad_alloc,
)
from pycppstd.stdlib import (
    basic_string as basic_string,
)
from pycppstd.stdlib import (
    bidirectional_iterator_tag as bidirectional_iterator_tag,
)
from pycppstd.stdlib import (
    binary_function as binary_function,
)
from pycppstd.stdlib import (
    bind as bind,
)
from pycppstd.stdlib import (
    char_traits as char_traits,
)
from pycppstd.stdlib import (
    chrono_literals as chrono_literals,
)
from pycppstd.stdlib import (
    complex_math as complex_math,
)
from pycppstd.stdlib import (
    complex_type as complex_type,
)
from pycppstd.stdlib import (
    cv_status as cv_status,
)
from pycppstd.stdlib import (
    enable_shared_from_this as enable_shared_from_this,
)
from pycppstd.stdlib import (
    experimental as experimental,
)
from pycppstd.stdlib import (
    false_type as false_type,
)
from pycppstd.stdlib import (
    forward_as_tuple as forward_as_tuple,
)
from pycppstd.stdlib import (
    forward_iterator_tag as forward_iterator_tag,
)
from pycppstd.stdlib import (
    hash as hash,
)
from pycppstd.stdlib import (
    initializer_list as initializer_list,
)
from pycppstd.stdlib import (
    input_iterator_tag as input_iterator_tag,
)
from pycppstd.stdlib import (
    integral_constant as integral_constant,
)
from pycppstd.stdlib import (
    iterator as iterator,
)
from pycppstd.stdlib import (
    kilo as kilo,
)
from pycppstd.stdlib import (
    kind_of as kind_of,
)
from pycppstd.stdlib import (
    limit as limit,
)
from pycppstd.stdlib import (
    limits_of as limits_of,
)
from pycppstd.stdlib import (
    make_any as make_any,
)
from pycppstd.stdlib import (
    max_align_t as max_align_t,
)
from pycppstd.stdlib import (
    micro as micro,
)
from pycppstd.stdlib import (
    milli as milli,
)
from pycppstd.stdlib import (
    nano as nano,
)
from pycppstd.stdlib import (
    numeric_limits as numeric_limits,
)
from pycppstd.stdlib import (
    output_iterator_tag as output_iterator_tag,
)
from pycppstd.stdlib import (
    placeholders as placeholders,
)
from pycppstd.stdlib import (
    poisson_distribution as poisson_distribution,
)
from pycppstd.stdlib import (
    rand as rand,
)
from pycppstd.stdlib import (
    random_access_iterator as random_access_iterator,
)
from pycppstd.stdlib import (
    random_access_iterator_tag as random_access_iterator_tag,
)
from pycppstd.stdlib import (
    regex as regex,
)
from pycppstd.stdlib import (
    regex_match as regex_match,
)
from pycppstd.stdlib import (
    regex_replace as regex_replace,
)
from pycppstd.stdlib import (
    regex_search as regex_search,
)
from pycppstd.stdlib import (
    remove as remove,
)
from pycppstd.stdlib import (
    reverse_iterator as reverse_iterator,
)
from pycppstd.stdlib import (
    smart_pointer as smart_pointer,
)
from pycppstd.stdlib import (
    srand as srand,
)
from pycppstd.stdlib import (
    strerror as strerror,
)
from pycppstd.stdlib import (
    terminate as terminate,
)
from pycppstd.stdlib import (
    true_type as true_type,
)
from pycppstd.stdlib import (
    tuple_type as tuple_type,
)
from pycppstd.stdlib import (
    unary_function as unary_function,
)
from pycppstd.stdlib import (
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
    "LARGE_MEAN",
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
    "numeric_limits",
    "output_iterator_tag",
    "placeholders",
    "poisson_distribution",
    "rand",
    "random_access_iterator",
    "random_access_iterator_tag",
    "regex",
    "regex_match",
    "regex_replace",
    "regex_search",
    "remove",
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
