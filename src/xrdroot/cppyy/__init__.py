"""``import cppyy``: the binding PyROOT is built on, over xrdroot's C++ translator.

cppyy hands Python the C++ a program declares: ``cppyy.cppdef`` compiles
code, ``cppyy.gbl`` is C++'s global namespace - every class, function and
namespace declared, with ROOT's - and ``cppyy.include`` and
``cppyy.load_library`` bring in headers and libraries. Here the C++ is
translated into Python by :mod:`xrdroot.pycint`, in ROOT's dialect, as
``gInterpreter.Declare`` translates it, so ``cppyy.gbl.X`` and ``ROOT.X``
are the same object. By default, libraries are translated ``.xrdlib`` files.
``bind_object`` resolves a translated handle while its object lives. A typed
null pointer is falsy. An explicit header or native dictionary opts into
``pycxx.native`` and the linked library's pointer lifetime rules.

``xrdroot run`` and the suite's shim make ``import cppyy`` this module when
no real cppyy is installed (see :mod:`xrdroot.cli.shims`).
"""

from __future__ import annotations

import importlib.machinery
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any

from . import ll, py
from .interop import (
    Backend,
    CPyCppyy,
    _NamespaceModule,
    apply_api_hooks,
    dispatch_overload,
    enable_cross_inheritance,
    from_memory_hook,
    install_namespace_finder,
    is_python_subclass,
    multi,
)
from .pointers import addressof, bind_object, nullptr
from .py import add_pythonization, remove_pythonization

if TYPE_CHECKING:
    from ..pycint.library.native import Session as _NativeSession


def binding() -> Any:
    """This module, for the namespace that must hand ``import cppyy`` what ROOT's interpreter
    brings in - declared as a provider, since a lower component may not import this one."""
    import sys

    return sys.modules[__name__]


__all__ = [
    "gbl",
    "cppdef",
    "cppexec",
    "include",
    "c_include",
    "load_library",
    "load_native_dictionary",
    "load_compiled_dictionary",
    "load_rootcling_dictionary",
    "load_clang_module",
    "load_reflection_info",
    "add_include_path",
    "add_library_path",
    "addressof",
    "bind_object",
    "nullptr",
    "sizeof",
    "set_debug",
    "multi",
    "add_pythonization",
    "remove_pythonization",
    "enable_cross_inheritance",
    "is_python_subclass",
    "dispatch_overload",
    "ll",
    "py",
    "_backend",
]

#: The cppyy release whose interface this follows.
__version__ = "3.5.0"


def _root() -> Any:
    """The ROOT namespace, which holds every name C++ has declared so far."""
    from .. import pyroot

    return pyroot


class _Global(ModuleType):
    """``cppyy.gbl``: C++'s global namespace - ``gbl.std.vector``, ``gbl.TH1F``, ``gbl.MyClass``.

    It is a module, so that ``from cppyy.gbl import std`` imports from it.
    """

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "CPyCppyy":
            return CPyCppyy
        try:
            found = getattr(_root(), name)
        except AttributeError:
            raise AttributeError(f"<namespace cppyy.gbl> has no attribute '{name}'") from None
        from ..pyroot.pythonizing import looked_up

        result = py.pythonized(looked_up(found, name), name)
        return apply_api_hooks(from_memory_hook(result))

    def __setattr__(self, name: str, value: Any) -> None:
        if isinstance(value, _NamespaceModule):
            return
        super().__setattr__(name, value)

    def __repr__(self) -> str:
        return "<namespace cppyy.gbl at 0x0>"


#: ``cppyy.gbl``.
gbl = _Global(f"{__name__}.gbl")
gbl.__spec__ = importlib.machinery.ModuleSpec(gbl.__name__, None, is_package=True)
gbl.__path__ = []
sys.modules[gbl.__name__] = gbl
#: ``cppyy._backend``.
_backend = Backend(_root)
install_namespace_finder(_root, py.pythonized)


def cppdef(code: str, *, native: bool | _NativeSession = False) -> bool:
    """``cppyy.cppdef``: C++ declarations, translated and run; ``SyntaxError`` if they will not."""
    if native:
        from ..pycint.library.native import declare

        declare(str(code), None if native is True else native)
        return True
    try:
        _root().gInterpreter.Declare(str(code))
    except Exception as why:  # what the translator refuses, or the code raises as it runs
        raise SyntaxError(f"Failed to parse the given C++ code: {why}") from why
    return True


def cppexec(code: str) -> bool:
    """``cppyy.cppexec``: C++ statements, run at once."""
    try:
        _root().gInterpreter.ProcessLine(str(code))
    except Exception as why:
        raise SyntaxError(f"Failed to parse the given C++ code: {why}") from why
    return True


#: The directories ``include`` looks for a header in after the working directory.
INCLUDE_PATHS: list[Path] = []


def include(header: str) -> bool:
    """``cppyy.include``: a header, read as ``#include`` reads it - from the working directory
    or one added to the path, else as the library's own; ``ImportError`` if it will not read."""
    found = next((each / header for each in INCLUDE_PATHS if (each / header).is_file()), None)
    try:
        _root().gInterpreter.Declare(f'#include "{found or header}"')
    except Exception as why:
        raise ImportError(f"Failed to load header file \"{header}\": {why}") from why
    return True


c_include = include


def load_native_dictionary(source: Any) -> Any:
    """Expose an explicitly trusted pycxx dictionary to both C++ and Python callers."""
    from ..pycint.library.native import publish

    return publish(source)


def load_compiled_dictionary(path: str | Path) -> Any:
    """Load a trusted PyCXX shared library and publish its compiled call sites."""
    from ..pycint.library.native import compiled

    return compiled(path)


def load_rootcling_dictionary(
    path: str | Path, *, header: str | Path | None = None,
    library: str | Path | None = None, compiled: str | Path | None = None,
) -> _NativeSession:
    """Opt into executable bindings for a trusted rootcling dictionary and matching header."""
    from ..pycint.library.native import rootcling

    return rootcling(Path(path), header, library, compiled)


def load_clang_module(path: str | Path, *, library: str | Path | None = None) -> _NativeSession:
    """Import a trusted binary Clang header module built with a compatible toolchain."""
    from ..pycint.library.native import index, publish

    return publish(index(path, library))


def load_library(name: str, *, header: str | Path | None = None) -> bool:
    """Supply a trusted header to opt into native code for this particular library."""
    if str(name).endswith("_rdict.pcm"):
        from ..pycint.library.pcm import read_layouts

        if header is None:
            read_layouts(name)
        else:
            load_rootcling_dictionary(name, header=header)
        return True
    if header is not None:
        from ..pycint.library.native import index

        load_native_dictionary(index(header, name))
        return True
    if str(name).endswith(".pcm"):
        load_clang_module(name)
        return True
    if _root().gSystem.Load(str(name)) < 0:
        raise RuntimeError(
            f"Could not load library \"{name}\": not found, or not one xrdroot built"
        )
    return True


#: ``load_reflection_info``: a dictionary is a library here like any other.
load_reflection_info = load_library


def add_include_path(path: str) -> None:
    """``cppyy.add_include_path``: a directory headers are looked for in."""
    INCLUDE_PATHS.append(Path(path))
    _root().gSystem.AddIncludePath(f"-I{path}")


def add_library_path(path: str) -> None:
    """``cppyy.add_library_path``: a directory libraries are looked for in."""
    _root().gSystem.AddDynamicPath(str(path))


def sizeof(kind: Any) -> int:
    """Read the layout that the translator used for C++ ``sizeof``, including padding.

    A string may include top-level cv qualifiers and C array dimensions. A class outside
    the translator with no size metadata keeps the opaque handle size of eight bytes.
    """
    from ..cppstd.containers import element_type
    from ..pyroot.core.reflection import _declared

    if isinstance(kind, str):
        name = re.sub(r"\b(?:const|volatile)\b", "", kind).strip().rstrip("& ")
        dimension = re.fullmatch(r"(.+)\[\s*([0-9]+)\s*\]", name)
        if dimension:
            return int(dimension[2]) * sizeof(dimension[1])
        kind = _declared(name) or name
    size = getattr(kind, "_cxx_size_", None)
    if size is not None:
        return int(size)
    try:
        return int(element_type(kind).itemsize)
    except (TypeError, AttributeError):
        return 8


def set_debug(enable: bool = True) -> None:
    """``cppyy.set_debug``: cling's debug output, which a translation has none of."""

