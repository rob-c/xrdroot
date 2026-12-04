"""GoogleTest for translated unit tests: the ``testing`` namespace.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Every module of this package is imported here first, so each wrapper registers its
alias before anything can ask for a submodule by name.
"""

from __future__ import annotations

from importlib import import_module as _import_module

from pycxx.runtime import gtest as _engine

from . import (
    checks,
    exceptions,
    fixtures,
    matchers,
    runner,
    state,
    values,
)

CAPTURED = _engine.CAPTURED
Namespace = _engine.Namespace
REGISTRY = _engine.REGISTRY
_capture = _engine._capture
_captured = _engine._captured
_members = _engine._members
internal = _engine.internal
provide = _engine.provide
refusal = _engine.refusal
registered = _engine.registered
reset = _engine.reset
run_all = _engine.run_all
testing = _engine.testing
checks = _import_module("pycxx.runtime.gtest.checks")  # the engine's own object  # noqa: F811 - the engine's own binding
exceptions = _import_module("pycxx.runtime.gtest.exceptions")  # the engine's own object  # noqa: F811 - the engine's own binding
fixtures = _import_module("pycxx.runtime.gtest.fixtures")  # the engine's own object  # noqa: F811 - the engine's own binding
matchers = _import_module("pycxx.runtime.gtest.matchers")  # the engine's own object  # noqa: F811 - the engine's own binding
runner = _import_module("pycxx.runtime.gtest.runner")  # the engine's own object  # noqa: F811 - the engine's own binding
state = _import_module("pycxx.runtime.gtest.state")  # the engine's own object  # noqa: F811 - the engine's own binding
values = _import_module("pycxx.runtime.gtest.values")  # the engine's own object  # noqa: F811 - the engine's own binding

__all__ = [
    "CAPTURED",
    "Namespace",
    "REGISTRY",
    "checks",
    "exceptions",
    "fixtures",
    "internal",
    "matchers",
    "provide",
    "refusal",
    "registered",
    "reset",
    "run_all",
    "runner",
    "state",
    "testing",
    "values",
]
