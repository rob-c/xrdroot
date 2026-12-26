"""Native collection rows can copy their storage without repeating template dispatch."""
from __future__ import annotations

import inspect
import sys
import types
from collections.abc import Sequence
from itertools import pairwise
from typing import Any

import numpy as np

from ...tree import Jagged
from .. import stl
from . import rvec

#: The guard a native implementation function passes: the file it was defined in is
#: the file of the module it names - xrdroot's own or an extracted engine's, wherever
#: that package is installed. A monkeypatch, even one wrapped to carry the original's
#: names, keeps its own file and fails; a test's file is its own, and fails too.
#: The normal sequence iterator calls Jagged's checked integer indexing.
_ITERATOR = inspect.getattr_static(Sequence, '__iter__')
#: Generated numeric vectors contain metadata and inherit their behavior.
_VECTOR_FIELDS = {'__slots__', 'dtype', 'value_type', '__cpp_name__', '__module__', '__doc__'}
#: deepcopy caches inherited slot names on an otherwise unchanged concrete specialization.
_VECTOR_COPY_FIELDS = _VECTOR_FIELDS | {'__slotnames__'}


def _function(value: Any, module: str, name: str) -> bool:
    if type(value) is not types.FunctionType:
        return False
    loaded = sys.modules.get(module)
    return (type(value.__module__) is str and type(value.__qualname__) is str
            and (value.__module__, value.__qualname__) == (module, name)
            and loaded is not None and value.__code__.co_filename == loaded.__file__)


def _method(kind: type[Any], name: str, module: str, owner: str) -> bool:
    return _function(inspect.getattr_static(kind, name, None), module, owner + '.' + name)


def _access(kind: type[Any]) -> bool:
    expected = (('__getattribute__', object.__getattribute__),
                ('__setattr__', object.__setattr__), ('__getattr__', None), ('__del__', None))
    return all(inspect.getattr_static(kind, name, None) is value for name, value in expected)


def _slot(kind: type[Any], name: str) -> bool:
    value = inspect.getattr_static(kind, name, None)
    return (type(value) is types.MemberDescriptorType
            and value.__objclass__ is kind and value.__name__ == name)


def _jagged(column: Any) -> bool:
    if type(column) is not Jagged or not _access(Jagged):
        return False
    methods = all(_method(Jagged, name, 'pyrootfile.jagged', 'Jagged')
                  for name in ('__getitem__', '__len__'))
    return (methods and _slot(Jagged, 'content') and _slot(Jagged, 'offsets')
            and inspect.getattr_static(Jagged, '__iter__') is _ITERATOR)


def _arrays(column: Any) -> bool:
    content, offsets = column.content, column.offsets
    if type(content) is not np.ndarray or type(offsets) is not np.ndarray:
        return False
    return (content.ndim == offsets.ndim == 1 and content.dtype.kind in 'biuf'
            and offsets.dtype.kind == 'i' and offsets.dtype.itemsize == 8 and len(offsets) > 1)


def _mapping(value: Any, key_type: type[Any]) -> bool:
    return type(value) is dict and all(type(k) is key_type and type(v) is str
                                      for k, v in value.items())


def _keys(cache: Any) -> bool:
    if type(cache) is not dict:
        return False
    return all(type(key) is tuple and all(type(part) is str for part in key) for key in cache)


def _namespace() -> bool:
    functions = ((vars(stl).get('cpp_name'), 'pycxx.std.containers', 'cpp_name'),
                 (vars(stl).get('element_type'), 'pycxx.std.containers', 'element_type'),
                 (vars(stl).get('_numeric_dtype'), 'pycxx.std.containers', '_numeric_dtype'))
    return (all(_function(value, module, name) for value, module, name in functions)
            and _mapping(vars(stl).get('CPP_NAMES'), str)
            and _mapping(vars(stl).get('_DTYPE_NAMES'), int))


def _numpy() -> bool:
    functions = ((vars(np).get('asarray'), 'asarray'), (vars(np).get('zeros'), 'zeros'))
    return all(type(value) is types.BuiltinFunctionType and value.__name__ == name
               and type(value.__module__) is str and value.__module__ == 'numpy'
               for value, name in functions)


def _template() -> Any:
    template = vars(rvec).get('RVec')
    if type(template) is not stl._Template or not _dictionary(stl._Template):
        return None
    if not _access(stl._Template):
        return None
    state = vars(template)
    if not _template_state(state) or not _template_methods(state):
        return None
    return template


def _dictionary(kind: Any) -> bool:
    if type(kind) is not type:
        return False
    descriptor = inspect.getattr_static(kind, '__dict__', None)
    return (type(descriptor) is types.GetSetDescriptorType
            and descriptor.__objclass__ is kind)


def _template_state(state: dict[str, Any]) -> bool:
    if type(state.get('_arity')) is not int or state['_arity'] != 1:
        return False
    return _keys(state.get('_made')) and _namespace() and _numpy()


def _template_methods(state: dict[str, Any]) -> bool:
    methods = all(_method(stl._Template, name, 'pycxx.std.containers', '_Template')
                  for name in ('__getitem__', '_general'))
    return (methods and _template_base()
            and _function(state.get('_build'), 'xrdroot.pyroot.rdf.rvec', '_rvec_class'))


def _template_base() -> bool:
    return (type(rvec._RVec) is type
            and inspect.getattr_static(rvec._RVec, '__init_subclass__')
            is inspect.getattr_static(object, '__init_subclass__'))


def _vector_fields(kind: type[Any]) -> bool:
    fields = vars(kind)
    names = set(fields)
    if names == _VECTOR_FIELDS:
        return True
    if names != _VECTOR_COPY_FIELDS:
        return False
    cached = fields['__slotnames__']
    if type(cached) is not list or len(cached) != 5:
        return False
    return (all(type(name) is str for name in cached)
            and cached == ['_lent', '_small', '_bounds', '_data', '_size'])


def _construction(kind: type[Any]) -> bool:
    """A vector is made as the kit makes one: ``RVec``'s own ``_construct`` takes the memory
    it is pointed at, and hands everything else on to ``_Vector``'s, so both must be theirs."""
    methods = ((kind, '__init__', 'xrdroot.pyroot.rdf.rvec', '_RVec'),
               (stl._Vector, '__init__', 'pycxx.std.containers', '_Vector'),
               (kind, 'assign', 'xrdroot.pyroot.rdf.rvec', '_RVec'),
               (stl._Vector, 'assign', 'pycxx.std.containers', '_Vector'),
               (kind, '_construct', 'xrdroot.pyroot.rdf.rvec', '_RVec'),
               (stl._Vector, '_construct', 'pycxx.std.containers', '_Vector'))
    return all(_method(*method) for method in methods)


def _vector(kind: Any) -> bool:
    if type(kind) is not type:
        return False
    bases = (rvec._RVec, np.lib.mixins.NDArrayOperatorsMixin, stl._Vector, stl._Container, object)
    if kind.__mro__[1:] != bases or not _vector_fields(kind):
        return False
    return (_construction(kind) and _access(kind) and _slot(rvec._RVec, '_lent')
            and _slot(stl._Vector, '_bounds') and _slot(stl._Vector, '_data')
            and _slot(stl._Vector, '_size')
            and inspect.getattr_static(kind, '__new__') is object.__new__)


def _storage(kind: Any, dtype: Any) -> Any:
    if not _vector(kind):
        return None
    held = inspect.getattr_static(kind, 'dtype')
    if not stl._numeric_dtype(held):
        return None
    # Equal precision and kind permit byte swapping without numerical conversion warnings.
    return held if (held.kind, held.itemsize) == (dtype.kind, dtype.itemsize) else None


def _prepared(column: Any, maker: Any) -> Any:
    if not _jagged(column) or not _function(maker, 'xrdroot.pyroot.rdf.rvec', '_made'):
        return None
    if not _arrays(column):
        return None
    template = _template()
    if template is None or not stl._numeric_dtype(column.content.dtype):
        return None
    kind = template[column.content.dtype]
    dtype = _storage(kind, column.content.dtype)
    return None if dtype is None else (kind, dtype)


def rows(column: Any, maker: Any) -> list[Any] | None:
    """Refuse before copying when ordinary construction could enter a user callback."""
    prepared = _prepared(column, maker)
    if prepared is None:
        return None
    kind, dtype = prepared
    from pycxx.std.containers import _bounds

    bounds = _bounds(dtype)
    made = []
    offsets, content = column.offsets, column.content
    for start, stop in pairwise(offsets):
        vector = object.__new__(kind)
        vector._lent = False
        vector._bounds = bounds
        vector._data = content[start:stop].astype(dtype, copy=True).reshape(-1)
        vector._size = len(vector._data)
        vector._small = vector._size <= rvec.inline_capacity(dtype)
        made.append(vector)
    return made
