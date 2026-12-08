"""A whole macro as a Python module: the top layer of the emitter.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_module import (
    HEADER as HEADER,
)
from pycxx.emit_module import (
    ClassDecl as ClassDecl,
)
from pycxx.emit_module import (
    CType as CType,
)
from pycxx.emit_module import (
    DeclStmt as DeclStmt,
)
from pycxx.emit_module import (
    EnumDecl as EnumDecl,
)
from pycxx.emit_module import (
    ExprStmt as ExprStmt,
)
from pycxx.emit_module import (
    Function as Function,
)
from pycxx.emit_module import (
    Namespace as Namespace,
)
from pycxx.emit_module import (
    Program as Program,
)
from pycxx.emit_module import (
    Stmt as Stmt,
)
from pycxx.emit_module import (
    Symbol as Symbol,
)
from pycxx.emit_module import (
    TemplateEmitter as TemplateEmitter,
)
from pycxx.emit_module import (
    Translator as Translator,
)
from pycxx.emit_module import (
    VarDecl as VarDecl,
)
from pycxx.emit_module import (
    Writer as Writer,
)
from pycxx.emit_module import (
    _namespaces as _namespaces,
)
from pycxx.emit_module import (
    active as active,
)
from pycxx.emit_module import (
    addressable as addressable,
)
from pycxx.emit_module import (
    entry_name as entry_name,
)
from pycxx.emit_module import (
    python_name as python_name,
)
from pycxx.emit_module import (
    sized as sized,
)
from pycxx.emit_module import (
    written_type as written_type,
)

from pycxx import emit_module as _engine

__all__ = [
    "CType",
    "ClassDecl",
    "DeclStmt",
    "EnumDecl",
    "ExprStmt",
    "Function",
    "HEADER",
    "Namespace",
    "Program",
    "Stmt",
    "Symbol",
    "TemplateEmitter",
    "Translator",
    "VarDecl",
    "Writer",
    "active",
    "addressable",
    "entry_name",
    "python_name",
    "sized",
    "written_type",
]

import sys as _sys

_sys.modules[__name__] = _engine
