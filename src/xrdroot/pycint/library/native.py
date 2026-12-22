"""Opt-in C++ interoperability. A regular library search only considers translations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pycxx.native import Declaration, Dictionary, Symbol
from pycxx.native import Session as Session

from ... import pyroot
from ...errors import UnsupportedFeatureError
from ...pycxx.runtime.namespace import DECLARED
from ...pyroot.core.reflection import NATIVE_CLASSES
from ...wclasses import TYPES
from . import pcm

#: Only types, functions and namespaces can be published without evaluating native code.
_SYMBOLS = {"namespace", "function_decl", "function_template", "struct_decl", "class_decl",
            "class_template", "union_decl", "enum_decl"}


def index(header: str | Path, library: str | Path | None) -> Dictionary:
    """Only generation needs Clang's Python bindings."""
    try:
        if Path(header).suffix == ".pcm":
            return Dictionary.from_module(header, library)
        return Dictionary.generate(header, library)
    except ImportError as why:
        raise UnsupportedFeatureError(
            "Native dictionary generation requires libclang. Install it with "
            "pip install 'xrdroot[native]' or load a previously generated dictionary."
        ) from why


def publish(source: Dictionary | str | Path) -> Session:
    """Check all names before publishing the first, so a conflict leaves the session intact."""
    return _publish(Session(), source)


def compiled(path: str | Path) -> Session:
    """Resolve the native entry point only on the explicit binary loading path."""
    return publish(Dictionary.from_library(path))


def rootcling(
    path: Path, header: str | Path | None, library: str | Path | None, compiled: str | Path | None
) -> Session:
    """Pair stored layouts with executable declarations before publishing either."""
    saved = pcm.layouts(path)
    if compiled is not None:
        if header is not None or library is not None:
            raise ValueError("Choose a compiled dictionary or a header and optional library.")
        item = Dictionary.from_library(compiled)
    else:
        item = index(header or pcm.companion(path), library)
    return _publish(Session(), item, saved)


def declare(code: str, session: Session | None = None) -> None:
    """A caller-owned session can reopen its own namespaces across successive declarations."""
    if session is None:
        session = Session()
        item = session.declare(code)
    else:
        item = session.declare(code, validate=lambda api: _check(session, api))
    _publish(session, item)


def _check(session: Session, item: Dictionary) -> set[str]:
    """Reject collisions before an existing session can change an already visible namespace."""
    names = {d.name for d in item.declarations if d.kind in _SYMBOLS and "::" not in d.name}
    for name in sorted(names):
        existing = DECLARED.get(name)
        if isinstance(existing, Symbol) and existing._session is session:
            continue
        if hasattr(pyroot, name):
            raise ValueError(f"Cannot hide the existing declaration of {name}.")
    return names


def _publish(
    session: Session, source: Dictionary | str | Path, saved: dict[str, type] | None = None
) -> Session:
    item = session.register(source)
    names = _check(session, item)
    records = {
        d.name: _record(session, item, d)
        for d in item.declarations if d.size is not None
    }
    if saved is not None:
        pcm.check(records, saved)
    DECLARED.update({name: getattr(session.gbl, name) for name in names})
    NATIVE_CLASSES.update(records)
    return session


def _leaf(d: Declaration) -> str:
    return d.name.rpartition("::")[2]


def _method(d: Declaration) -> tuple[Any, ...]:
    return (
        _leaf(d), d.result, d.parameters, d.constant, d.static, False, d.virtual,
        d.kind == "function_template", d.kind,
    )


def _layout(name: str, parts: list[Declaration]) -> tuple[Any, ...]:
    bases = tuple(d.spelling for d in parts if d.kind == "cxx_base_specifier")
    fields = tuple((_leaf(d), d.spelling, "", ()) for d in parts if d.kind == "field_decl")
    return name, bases, fields


def _symbol(session: Session, name: str) -> Any:
    symbol = session.gbl
    for part in name.split("::"):
        symbol = getattr(symbol, part)
    return symbol


def _streamable(entry: Declaration, parts: list[Declaration]) -> bool:
    """Only complete public scalar records can use member access for both directions."""
    if entry.kind not in {"struct_decl", "class_decl"}:
        return False
    fields = [d for d in parts if d.kind in {"field_decl", "cxx_base_specifier"}]
    return bool(fields) and all(
        d.kind == "field_decl" and d.spelling in TYPES and d.access == "public"
        and not _leaf(d).startswith("_") and _leaf(d) not in {"address", "cpp_type"}
        for d in fields
    )


def _record(session: Session, item: Dictionary, entry: Declaration) -> type:
    """Only reflection sees this descriptor. Native storage belongs to the compiler."""
    parts = [d for d in item.describe(entry.name) if d.name.rpartition("::")[0] == entry.name]
    offsets = {_leaf(d): d.offset_bits // 8 for d in parts if d.offset_bits is not None}
    methods = tuple(_method(d) for d in parts if d.result)
    symbol = _symbol(session, entry.name)
    return type(_leaf(entry), (), {
        "__cpp_name__": entry.name,
        "_stream_session": session if _streamable(entry, parts) else None,
        "__new__": lambda cls, *args: symbol(*args),
        "_cxx_decl_": (str(item.header), entry.line, entry.kind.removesuffix("_decl")),
        "_cxx_layout_": _layout(entry.name, parts),
        "_cxx_size_": entry.size,
        "_cxx_methods_": methods,
        "_cxx_offsets_": offsets,
    })
