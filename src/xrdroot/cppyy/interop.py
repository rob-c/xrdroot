"""Namespace imports, multiple inheritance, and backend helpers for ``xrdroot.cppyy``.

Provides the ``sys.meta_path`` hook that lets ``from cppyy.gbl.std import vector`` and
nested C++ namespaces be imported as Python packages, ``cppyy.multi`` for subclassing
multiple C++ bases in Python, and the ``CPyCppyy`` / ``_backend`` introspection helpers.
"""

from __future__ import annotations

import importlib.abc
import importlib.machinery
import sys
import types
from collections.abc import Callable
from typing import Any, cast

from .pointers import addressof, bind_object

__all__ = [
    "CPyCppyy",
    "NamespaceFinder",
    "Backend",
    "install_namespace_finder",
    "multi",
    "enable_cross_inheritance",
    "is_python_subclass",
    "dispatch_overload",
    "apply_api_hooks",
    "from_memory_hook",
]

#: Prefixes that resolve as C++ namespaces under ``cppyy.gbl``.
_GBL_PREFIXES = ("cppyy.gbl.", "xrdroot.cppyy.gbl.")

#: Standard containers that are not random-access Python sequences under ``Sequence_Check``.
_NON_SEQUENCE_STL = frozenset({
    "list", "forward_list", "set", "multiset", "unordered_set", "unordered_multiset",
    "map", "multimap", "unordered_map", "unordered_multimap",
})

#: Registered custom converters and executors by C++ type spelling.
_CONVERTERS: dict[str, Callable[[Any], Any]] = {}
_EXECUTORS: dict[str, Callable[[Any], Any]] = {}


class _VoidPtr(int):
    """Integer address stand-in carrying the live Python object for C++ ``void*`` casts."""

    _target: Any

    def __new__(cls, obj: Any) -> _VoidPtr:
        addr = 0 if obj is None else int(addressof(obj))
        inst = super().__new__(cls, addr)
        inst._target = obj
        return inst

    def __getattr__(self, name: str) -> Any:
        return getattr(self._target, name)


class _ParamValue:
    """``CPyCppyy::Parameter::Value`` union stand-in holding converted argument slots."""

    def __init__(self) -> None:
        self.fVoidp: Any = None


class Parameter:
    """``CPyCppyy::Parameter`` stand-in passed to custom ``Converter::SetArg`` hooks."""

    def __init__(self) -> None:
        self.fValue = _ParamValue()
        self.fTypeCode: int | str = 0


class CallContext:
    """``CPyCppyy::CallContext`` stand-in carrying arguments for custom executors."""

    def __init__(self, args: tuple[Any, ...] = ()) -> None:
        self.args = args


class Converter:
    """Base class for C++ ``CPyCppyy::Converter`` subclasses."""

    def SetArg(self, pyobject: Any, para: Any, ctxt: Any = None) -> bool:
        del pyobject, para, ctxt
        return False

    def FromMemory(self, address: Any) -> Any:
        return address

    def ToMemory(self, value: Any, address: Any) -> bool:
        del value, address
        return False


class Executor:
    """Base class for C++ ``CPyCppyy::Executor`` subclasses."""

    def Execute(self, meth: Any, obj: Any, ctxt: Any) -> Any:
        return CallVoidP(meth, obj, ctxt)


def CallVoidP(meth: Any, obj: Any, ctxt: Any) -> _VoidPtr:
    """Invoke ``meth`` with ``ctxt.args`` and return a ``void*`` handle to its result."""
    args = ctxt.args if ctxt is not None else ()
    result = meth(*args) if obj is None else meth(obj, *args)
    return _VoidPtr(result)


def _norm_type(name: Any) -> str:
    """Compact C++ type spelling for converter/executor lookup."""
    return " ".join(str(name).strip().split()).replace(" *", "*").replace(" &", "&")


def _cpp_type_name(obj: Any) -> str:
    """C++ class name of ``obj`` if bound from C++, else empty string."""
    cls = type(obj)
    if "__cpp_name__" in cls.__dict__:
        return str(cls.__cpp_name__)
    layout = cls.__dict__.get("_cxx_layout_")
    return str(layout[0]) if layout else ""


def from_memory_hook(value: Any) -> Any:
    """Run any registered ``Converter::FromMemory`` hook for a C++ global object."""
    if not _CONVERTERS or isinstance(value, type) or callable(value):
        return value
    cpp_name = _cpp_type_name(value)
    factory = _CONVERTERS.get(_norm_type(cpp_name)) if cpp_name else None
    if factory is None:
        return value
    return factory(None).FromMemory(value)


def _param_types(func: Any) -> list[str]:
    """C++ parameter type spellings recorded on ``func.__cpp_signature__``."""
    sig = getattr(func, "__cpp_signature__", None)
    proto = getattr(sig, "prototype", "") if sig is not None else ""
    if not proto:
        return []
    return [_norm_type(part) for part in proto.split(",") if part.strip()]


def _convert_arg(arg: Any, ptype: str, ctxt: CallContext) -> Any:
    """Pass ``arg`` through a registered ``Converter::SetArg`` hook if one matches ``ptype``."""
    factory = _CONVERTERS.get(ptype) or _CONVERTERS.get(ptype.removeprefix("const "))
    if factory is None:
        return arg
    para = Parameter()
    factory(None).SetArg(arg, para, ctxt)
    val = para.fValue.fVoidp
    return val._target if isinstance(val, _VoidPtr) else (arg if val is None else val)


def apply_api_hooks(func: Any) -> Any:
    """Wrap a C++ callable to dispatch registered custom converters and executors."""
    if not (_CONVERTERS or _EXECUTORS) or isinstance(func, type) or not callable(func):
        return func
    ptypes = _param_types(func)
    rtype = _norm_type(getattr(func, "__cpp_return__", ""))
    if not (any(p in _CONVERTERS for p in ptypes) or (rtype and rtype in _EXECUTORS)):
        return func

    def wrapped(*args: Any, **kwargs: Any) -> Any:
        ctxt = CallContext(args)
        converted = tuple(
            _convert_arg(arg, ptypes[i], ctxt) if i < len(ptypes) else arg
            for i, arg in enumerate(args)
        )
        ctxt.args = converted
        exec_factory = _EXECUTORS.get(rtype) if rtype else None
        if exec_factory is not None:
            return exec_factory(None).Execute(func, None, ctxt)
        return func(*converted, **kwargs)

    return wrapped


class _NamespaceModule(types.ModuleType):
    """A C++ namespace exposed as a Python package for ``from cppyy.gbl.<ns> import ...``."""

    def __init__(
        self,
        fullname: str,
        target: Any,
        space: str,
        pythonize: Callable[[Any, str, str], Any],
    ) -> None:
        super().__init__(fullname)
        self.__path__: list[str] = []
        self._target = target
        self._space = space
        self._pythonize = pythonize

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        found = getattr(self._target, name)
        return self._pythonize(found, name, self._space)


class _NamespaceLoader(importlib.abc.Loader):
    """Loader that wraps a resolved C++ namespace object in a :class:`_NamespaceModule`."""

    def __init__(
        self,
        target: Any,
        space: str,
        pythonize: Callable[[Any, str, str], Any],
    ) -> None:
        self._target = target
        self._space = space
        self._pythonize = pythonize

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> types.ModuleType:
        return _NamespaceModule(spec.name, self._target, self._space, self._pythonize)

    def exec_module(self, module: types.ModuleType) -> None:
        return None


def _gbl_subpath(fullname: str) -> list[str] | None:
    """Return the C++ namespace path segments under ``cppyy.gbl.``, or ``None``."""
    for prefix in _GBL_PREFIXES:
        if fullname.startswith(prefix):
            return fullname[len(prefix) :].split(".")
    return None


class NamespaceFinder(importlib.abc.MetaPathFinder):
    """``sys.meta_path`` finder resolving ``cppyy.gbl.<ns>`` imports on demand."""

    def __init__(
        self,
        root_getter: Callable[[], Any],
        pythonize: Callable[[Any, str, str], Any],
    ) -> None:
        self._root_getter = root_getter
        self._pythonize = pythonize

    def find_spec(
        self,
        fullname: str,
        path: Any = None,
        target: Any = None,
    ) -> importlib.machinery.ModuleSpec | None:
        del path, target
        parts = _gbl_subpath(fullname)
        if parts is None:
            return None
        current = self._root_getter()
        for part in parts:
            try:
                current = getattr(current, part)
            except AttributeError:
                return None
        if isinstance(current, type):
            return None
        loader = _NamespaceLoader(current, "::".join(parts), self._pythonize)
        return importlib.machinery.ModuleSpec(fullname, loader, is_package=True)


def install_namespace_finder(
    root_getter: Callable[[], Any],
    pythonize: Callable[[Any, str, str], Any],
) -> NamespaceFinder:
    """Install a single :class:`NamespaceFinder` on ``sys.meta_path`` if absent."""
    for existing in sys.meta_path:
        if isinstance(existing, NamespaceFinder):
            return existing
    finder = NamespaceFinder(root_getter, pythonize)
    sys.meta_path.append(finder)
    return finder


def _combined_metaclass(bases: tuple[type, ...]) -> type:
    """Build a metaclass compatible with every metaclass in ``bases``."""
    metas: list[type] = []
    for base in bases:
        meta = type(base)
        if meta not in metas:
            metas.append(meta)
    if len(metas) == 1:
        return metas[0]
    return type("_MultiMeta", tuple(metas), {})


def multi(*bases: type) -> type:
    """``cppyy.multi(Base1, Base2, ...)``: combined base for Python multiple inheritance."""
    if not bases:
        raise TypeError("cppyy.multi requires at least one base class")
    meta = _combined_metaclass(bases)
    names = "_".join(base.__name__ for base in bases)
    return cast(type, meta(f"_Multi_{names}", bases, {"__cpp_bases__": bases}))


class CPyCppyy:
    """Python-level stand-in for cppyy's ``CPyCppyy`` C-API inspection namespace."""

    Converter = Converter
    Executor = Executor
    Parameter = Parameter
    CallContext = CallContext
    cdims_t = object
    ConverterFactory_t = object
    ExecutorFactory_t = object
    CallVoidP = staticmethod(CallVoidP)

    @staticmethod
    def RegisterConverter(name: Any, factory: Callable[[Any], Any]) -> bool:
        """``CPyCppyy::RegisterConverter(name, factory)``: install a custom type converter."""
        _CONVERTERS[_norm_type(name)] = factory
        return True

    @staticmethod
    def UnregisterConverter(name: Any) -> bool:
        """``CPyCppyy::UnregisterConverter(name)``: remove a registered custom converter."""
        return _CONVERTERS.pop(_norm_type(name), None) is not None

    @staticmethod
    def RegisterExecutor(name: Any, factory: Callable[[Any], Any]) -> bool:
        """``CPyCppyy::RegisterExecutor(name, factory)``: install a custom return executor."""
        _EXECUTORS[_norm_type(name)] = factory
        return True

    @staticmethod
    def UnregisterExecutor(name: Any) -> bool:
        """``CPyCppyy::UnregisterExecutor(name)``: remove a registered custom executor."""
        return _EXECUTORS.pop(_norm_type(name), None) is not None

    @staticmethod
    def Instance_Check(obj: Any) -> bool:
        """Whether ``obj`` is an instance of a C++-bound class (not a bare builtin)."""
        cls = type(obj)
        return not isinstance(obj, type) and (
            hasattr(cls, "__cpp_name__") or hasattr(cls, "_cxx_layout_")
        )

    @staticmethod
    def Instance_CheckExact(obj: Any) -> bool:
        """Whether ``obj`` is a bare ``CPPInstance`` rather than a concrete C++ class."""
        del obj
        return False

    @staticmethod
    def Scope_Check(obj: Any) -> bool:
        """Whether ``obj`` is a C++ class or namespace scope."""
        return isinstance(obj, (type, types.ModuleType)) or hasattr(obj, "__cpp_name__")

    @staticmethod
    def Scope_CheckExact(obj: Any) -> bool:
        """Whether ``obj`` is directly a C++ namespace scope (not a concrete C++ class)."""
        if isinstance(obj, type):
            return False
        return isinstance(obj, _NamespaceModule) or (
            hasattr(obj, "__cpp_name__") and not isinstance(obj, types.ModuleType)
        )

    @staticmethod
    def Overload_Check(obj: Any) -> bool:
        """Whether ``obj`` is a C++ method or overload proxy."""
        return (
            isinstance(obj, (types.MethodType, types.FunctionType))
            or hasattr(obj, "__overload__")
        )

    @staticmethod
    def Overload_CheckExact(obj: Any) -> bool:
        """Whether ``obj`` is directly a C++ overload proxy."""
        return CPyCppyy.Overload_Check(obj)

    @staticmethod
    def Sequence_Check(obj: Any) -> bool:
        """Whether ``obj`` is a Python sequence (excluding mappings, sets and ``std::list``)."""
        if obj is None or isinstance(obj, (dict, set, frozenset)):
            return False
        cpp = str(getattr(type(obj), "__cpp_name__", "")).split("<", 1)[0].removeprefix("std::")
        if cpp in _NON_SEQUENCE_STL:
            return False
        return hasattr(obj, "__getitem__")

    @staticmethod
    def Callable_Check(obj: Any) -> bool:
        """Whether ``obj`` is callable from C++."""
        return callable(obj)

    @staticmethod
    def Object_IsInstance(obj: Any, cls: Any) -> bool:
        """``CPyCppyy::Object_IsInstance``: Python ``isinstance`` check."""
        return isinstance(obj, cls)

    @staticmethod
    def Exec(
        code: Any,
        globals_dict: dict[str, Any] | None = None,
        locals_dict: dict[str, Any] | None = None,
    ) -> bool:
        """``CPyCppyy::Exec``: execute Python statements in the given namespaces."""
        ns = {} if globals_dict is None else globals_dict
        exec(str(code), ns, ns if locals_dict is None else locals_dict)
        return True

    @staticmethod
    def Eval(
        expr: Any,
        globals_dict: dict[str, Any] | None = None,
        locals_dict: dict[str, Any] | None = None,
    ) -> Any:
        """``CPyCppyy::Eval``: evaluate a Python expression and return the result."""
        ns = {} if globals_dict is None else globals_dict
        return eval(str(expr), ns, ns if locals_dict is None else locals_dict)

    @staticmethod
    def Import(name: Any) -> Any:
        """``CPyCppyy::Import``: import a Python module by dotted name."""
        dotted = str(name)
        if not all(part.isidentifier() for part in dotted.split(".")):
            raise ImportError(f"invalid module name: {dotted!r}")
        ns: dict[str, Any] = {}
        exec(f"import {dotted}", ns)
        return sys.modules[dotted]

    @staticmethod
    def Instance_AsVoidPtr(obj: Any) -> int:
        """Integer address standing for ``obj`` while carrying its live reference."""
        return _VoidPtr(obj)

    @staticmethod
    def Instance_FromVoidPtr(
        address: Any, classname: Any, python_owns: bool = False
    ) -> Any:
        """Recover or bind the object at ``address`` as ``classname``."""
        if isinstance(address, _VoidPtr):
            found = address._target
        elif not isinstance(address, int):
            found = address
        else:
            found = bind_object(address, classname)
        if python_owns and found is not None:
            from ..pyroot.core.objects import SetOwnership

            SetOwnership(found, True)
        return found

    @staticmethod
    def GetCppName(obj: Any) -> str:
        """The C++ spelling of ``obj`` or its class."""
        target = obj if isinstance(obj, type) else type(obj)
        return str(getattr(target, "__cpp_name__", target.__name__))

    @staticmethod
    def MakeNullPointer(cls: Any = None) -> Any:
        """Return a typed null pointer stand-in (``nullptr``)."""
        del cls
        from .pointers import nullptr

        return nullptr


def is_python_subclass(obj: Any) -> bool:
    """Whether ``obj`` (or its type) is a Python subclass overriding a C++-bound base."""
    cls = obj if isinstance(obj, type) else type(obj)
    if "__cpp_name__" in cls.__dict__:
        return False
    return any("__cpp_name__" in base.__dict__ for base in cls.__mro__[1:])


def enable_cross_inheritance(cls: type) -> type:
    """Mark a Python subclass of a C++ class so virtual dispatch honours Python overrides."""
    cls._cppyy_director = True  # type: ignore[attr-defined]
    return cls


#: A Python signature and the callable installed for it.
_Overload = tuple[tuple[type, ...], Callable[..., Any]]


def _arg_rank(arg: Any, expected: type) -> int:
    """Exact matches precede promotions, conversions and the generic object fallback."""
    if type(arg) is expected:
        return 0
    if expected is object:
        return 3
    if expected is float and isinstance(arg, int):
        return 2
    return 1 if isinstance(arg, expected) else -1


def _better(
    first: tuple[int, ...], second: tuple[int, ...],
    left: tuple[type, ...], right: tuple[type, ...],
) -> bool:
    """The better conversion must be no worse on *every* argument.

    For two derived-to-base conversions it is the more derived parameter that wins.
    Unrelated bases are incomparable even when Python lists one first in the MRO.
    """
    if left == right:
        return False
    return all(
        one < two or (one == two and issubclass(a, b))
        for one, two, a, b in zip(first, second, left, right, strict=True)
    )


#: Per-argument conversion ranks and the signature they describe.
_Viable = tuple[tuple[int, ...], tuple[type, ...], Callable[..., Any]]


def _viable(overloads: list[_Overload], args: tuple[Any, ...]) -> list[_Viable]:
    viable: list[_Viable] = []
    for sig, fn in overloads:
        if len(sig) == len(args):
            ranks = tuple(_arg_rank(arg, exp) for arg, exp in zip(args, sig, strict=True))
            if -1 not in ranks:
                viable.append((ranks, sig, fn))
    return viable


def dispatch_overload(overloads: list[_Overload], *args: Any) -> Any:
    """Resolve the whole set before invoking any candidate, so ambiguity has no side effects."""
    viable = _viable(overloads, args)
    names = [type(a).__name__ for a in args]
    if not viable:
        raise TypeError(f"no C++ overload matches argument types {names}")
    for one in viable:
        if all(one is two or _better(one[0], two[0], one[1], two[1]) for two in viable):
            return one[2](*args)
    raise TypeError(f"ambiguous C++ overload for argument types {names}")


class Backend:
    """Compatibility ``cppyy._backend`` namespace exposing ownership and reflection helpers."""

    def __init__(self, root_getter: Callable[[], Any]) -> None:
        self._root_getter = root_getter

    def SetOwnership(self, obj: Any, python_owns: bool) -> None:
        """Record whether Python owns ``obj``'s lifetime."""
        from ..pyroot.core.objects import SetOwnership

        SetOwnership(obj, python_owns)

    def GetOwnership(self, obj: Any) -> bool:
        """Return the recorded Python ownership flag for ``obj`` (default ``True``)."""
        from ..pyroot.core.objects import get_ownership

        return get_ownership(obj)

    @property
    def gInterpreter(self) -> Any:
        """The active ROOT interpreter behind ``cppyy``."""
        return self._root_getter().gInterpreter

    def BindObject(self, address: int, classname: Any) -> Any:
        """Alias of :func:`xrdroot.cppyy.bind_object`."""
        return bind_object(address, classname)

    def AddressOf(self, obj: Any) -> int:
        """Alias of :func:`xrdroot.cppyy.addressof`."""
        return int(addressof(obj))
