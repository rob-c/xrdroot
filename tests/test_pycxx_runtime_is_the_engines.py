"""``xrdroot.pycxx.runtime`` is the engine's runtime, module for module, and not a copy of it.

A module the package does not import as it is imported is found later through the engine's own
directory, and loaded a second time under this name: a table it keeps, such as the functions a
session has declared, is then two tables.
"""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

import pytest

import xrdroot

WRAPPERS = sorted(
    path.stem
    for path in (Path(xrdroot.__file__).parent / "pycxx" / "runtime").glob("*.py")
    if path.stem != "__init__"
)


@pytest.mark.parametrize("name", WRAPPERS)
def test_each_module_of_the_runtime_is_the_engines_own(name: str) -> None:
    ours = import_module(f"xrdroot.pycxx.runtime.{name}")
    assert ours is import_module(f"pycxx.runtime.{name}")
