"""C++ translated into Python that reads like it, and run: a translator that stands alone.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Every module of this package is imported here first, so each wrapper registers its
alias before anything can ask for a submodule by name.
"""

from __future__ import annotations

from importlib import import_module as _import_module

from pycxx.translation import translation as _translation_value

import pycxx as _engine

from . import (
    base,
    cache,
    ctype,
    cursor,
    describe,
    dialect,
    emit_calls,
    emit_classes,
    emit_expr,
    emit_funcs,
    emit_module,
    emit_names,
    emit_stmt,
    emit_templates,
    emit_vars,
    errors,
    execute,
    freeops,
    gtest_macros,
    infer,
    instantiate,
    labels,
    limits,
    literals,
    loops,
    movement,
    nodes,
    nrvo,
    operators,
    parse_decl,
    parse_expr,
    parse_stmt,
    parse_types,
    ppexpr,
    preprocessor,
    program,
    runtime,
    sizes,
    substitute,
    symbols,
    tokens,
    traits,
    typeids,
    writer,
)
from . import translation as _translation_module  # noqa: F401 - registers the alias
from .translation import translation as translation

# The translation leaf's import claims `translation` on the engine package;
# the call keeps the name, as the package has always had it.
_engine.translation = _translation_value

CXX = _engine.CXX
CxxError = _engine.CxxError
Dialect = _engine.Dialect
MacroError = _engine.MacroError
Path = _engine.Path
Prelude = _engine.Prelude
Refusal = _engine.Refusal
Translation = _engine.Translation
Unsupported = _engine.Unsupported
Where = _engine.Where
active = _engine.active
run_line = _engine.run_line
run_program = _engine.run_program
run_source = _engine.run_source
translate = _engine.translate
translate_file = _engine.translate_file

using = _engine.using
base = _import_module("pycxx.base")  # the engine's own object  # noqa: F811 - the engine's own binding
cache = _import_module("pycxx.cache")  # the engine's own object  # noqa: F811 - the engine's own binding
ctype = _import_module("pycxx.ctype")  # the engine's own object  # noqa: F811 - the engine's own binding
cursor = _import_module("pycxx.cursor")  # the engine's own object  # noqa: F811 - the engine's own binding
describe = _import_module("pycxx.describe")  # the engine's own object  # noqa: F811 - the engine's own binding
dialect = _import_module("pycxx.dialect")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_calls = _import_module("pycxx.emit_calls")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_classes = _import_module("pycxx.emit_classes")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_expr = _import_module("pycxx.emit_expr")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_funcs = _import_module("pycxx.emit_funcs")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_module = _import_module("pycxx.emit_module")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_names = _import_module("pycxx.emit_names")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_stmt = _import_module("pycxx.emit_stmt")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_templates = _import_module("pycxx.emit_templates")  # the engine's own object  # noqa: F811 - the engine's own binding
emit_vars = _import_module("pycxx.emit_vars")  # the engine's own object  # noqa: F811 - the engine's own binding
errors = _import_module("pycxx.errors")  # the engine's own object  # noqa: F811 - the engine's own binding
execute = _import_module("pycxx.execute")  # the engine's own object  # noqa: F811 - the engine's own binding
freeops = _import_module("pycxx.freeops")  # the engine's own object  # noqa: F811 - the engine's own binding
gtest_macros = _import_module("pycxx.gtest_macros")  # the engine's own object  # noqa: F811 - the engine's own binding
infer = _import_module("pycxx.infer")  # the engine's own object  # noqa: F811 - the engine's own binding
instantiate = _import_module("pycxx.instantiate")  # the engine's own object  # noqa: F811 - the engine's own binding
labels = _import_module("pycxx.labels")  # the engine's own object  # noqa: F811 - the engine's own binding
limits = _import_module("pycxx.limits")  # the engine's own object  # noqa: F811 - the engine's own binding
literals = _import_module("pycxx.literals")  # the engine's own object  # noqa: F811 - the engine's own binding
loops = _import_module("pycxx.loops")  # the engine's own object  # noqa: F811 - the engine's own binding
movement = _import_module("pycxx.movement")  # the engine's own object  # noqa: F811 - the engine's own binding
nodes = _import_module("pycxx.nodes")  # the engine's own object  # noqa: F811 - the engine's own binding
nrvo = _import_module("pycxx.nrvo")  # the engine's own object  # noqa: F811 - the engine's own binding
operators = _import_module("pycxx.operators")  # the engine's own object  # noqa: F811 - the engine's own binding
parse_decl = _import_module("pycxx.parse_decl")  # the engine's own object  # noqa: F811 - the engine's own binding
parse_expr = _import_module("pycxx.parse_expr")  # the engine's own object  # noqa: F811 - the engine's own binding
parse_stmt = _import_module("pycxx.parse_stmt")  # the engine's own object  # noqa: F811 - the engine's own binding
parse_types = _import_module("pycxx.parse_types")  # the engine's own object  # noqa: F811 - the engine's own binding
ppexpr = _import_module("pycxx.ppexpr")  # the engine's own object  # noqa: F811 - the engine's own binding
preprocessor = _import_module("pycxx.preprocessor")  # the engine's own object  # noqa: F811 - the engine's own binding
program = _import_module("pycxx.program")  # the engine's own object  # noqa: F811 - the engine's own binding
sizes = _import_module("pycxx.sizes")  # the engine's own object  # noqa: F811 - the engine's own binding
substitute = _import_module("pycxx.substitute")  # the engine's own object  # noqa: F811 - the engine's own binding
symbols = _import_module("pycxx.symbols")  # the engine's own object  # noqa: F811 - the engine's own binding
tokens = _import_module("pycxx.tokens")  # the engine's own object  # noqa: F811 - the engine's own binding
traits = _import_module("pycxx.traits")  # the engine's own object  # noqa: F811 - the engine's own binding
typeids = _import_module("pycxx.typeids")  # the engine's own object  # noqa: F811 - the engine's own binding
writer = _import_module("pycxx.writer")  # the engine's own object  # noqa: F811 - the engine's own binding
runtime = _import_module("pycxx.runtime")  # the engine's own object  # noqa: F811 - the engine's own binding

__all__ = [
    "CXX",
    "CxxError",
    "Dialect",
    "MacroError",
    "Path",
    "Prelude",
    "Refusal",
    "Translation",
    "Unsupported",
    "Where",
    "active",
    "base",
    "cache",
    "ctype",
    "cursor",
    "describe",
    "dialect",
    "emit_calls",
    "emit_classes",
    "emit_expr",
    "emit_funcs",
    "emit_module",
    "emit_names",
    "emit_stmt",
    "emit_templates",
    "emit_vars",
    "errors",
    "execute",
    "freeops",
    "gtest_macros",
    "infer",
    "instantiate",
    "labels",
    "limits",
    "literals",
    "loops",
    "movement",
    "nodes",
    "nrvo",
    "operators",
    "parse_decl",
    "parse_expr",
    "parse_stmt",
    "parse_types",
    "ppexpr",
    "preprocessor",
    "program",
    "run_line",
    "run_program",
    "run_source",
    "runtime",
    "sizes",
    "substitute",
    "symbols",
    "tokens",
    "traits",
    "translate",
    "translate_file",
    "translation",
    "typeids",
    "using",
    "writer",
]
