"""Opt-in C++ interoperability. A regular library search only considers translations."""

from __future__ import annotations

from pathlib import Path

from pycxx.native import Dictionary, Session

from ... import pyroot
from ...errors import UnsupportedFeatureError
from ...pycxx.runtime.namespace import DECLARED

#: Only types, functions and namespaces can be published without evaluating native code.
_SYMBOLS = {"namespace", "function_decl", "function_template", "struct_decl", "class_decl",
            "class_template", "union_decl", "enum_decl"}


def index(header: str | Path, library: str) -> Dictionary:
    """Only generation needs Clang's Python bindings."""
    try:
        return Dictionary.generate(header, library)
    except ImportError as why:
        raise UnsupportedFeatureError(
            "Native dictionary generation requires libclang. Install it with "
            "pip install 'xrdroot[native]' or load a previously generated dictionary."
        ) from why


def publish(source: Dictionary | str | Path) -> Session:
    """Check all names before publishing the first, so a conflict leaves the session intact."""
    session = Session()
    item = session.register(source)
    names = {d.name for d in item.declarations if d.kind in _SYMBOLS and "::" not in d.name}
    for name in sorted(names):
        if hasattr(pyroot, name):
            raise ValueError(f"Cannot hide the existing declaration of {name}.")
    DECLARED.update({name: getattr(session.gbl, name) for name in names})
    return session
