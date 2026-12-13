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
]

#: Prefixes that resolve as C++ namespaces under ``cppyy.gbl``.
_GBL_PREFIXES = ("cppyy.gbl.", "xrdroot.cppyy.gbl.")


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

    @staticmethod
    def Instance_Check(obj: Any) -> bool:
        """Whether ``obj`` is an instance of a C++-bound class (not a bare builtin)."""
        return not isinstance(obj, type) and hasattr(type(obj), "__cpp_name__")

    @staticmethod
    def Instance_CheckExact(obj: Any) -> bool:
        """Whether ``obj``'s exact class is a C++-bound class."""
        return not isinstance(obj, type) and "__cpp_name__" in type(obj).__dict__

    @staticmethod
    def Scope_Check(obj: Any) -> bool:
        """Whether ``obj`` is a C++ class or namespace scope."""
        return isinstance(obj, (type, types.ModuleType)) or hasattr(obj, "__cpp_name__")

    @staticmethod
    def Scope_CheckExact(obj: Any) -> bool:
        """Whether ``obj`` is directly a C++-bound class or namespace scope."""
        if isinstance(obj, _NamespaceModule):
            return True
        if isinstance(obj, type):
            return "__cpp_name__" in obj.__dict__
        return hasattr(obj, "__cpp_name__") and not isinstance(obj, types.ModuleType)

    @staticmethod
    def Sequence_Check(obj: Any) -> bool:
        """Whether ``obj`` supports Python sequence indexing (excluding mappings/sets)."""
        if isinstance(obj, (dict, set, frozenset)):
            return False
        return hasattr(obj, "__getitem__") and hasattr(obj, "__len__")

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
        """Integer address standing for ``obj`` while it stays alive."""
        return int(addressof(obj))

    @staticmethod
    def Instance_FromVoidPtr(address: int, classname: Any) -> Any:
        """Recover or bind the object at ``address`` as ``classname``."""
        return bind_object(address, classname)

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
