"""The old module paths, kept as doors: each imports its British-named module and re-exports it.

Renaming a module is a breaking change unless the old name still works, and this project's rule
is that a shim re-exports rather than copies. Every pair below is checked name by name: whatever
the old path exports, the new one exports the *same* object.
"""

from __future__ import annotations

import importlib

import pytest

#: The American-named module, and the British one it now stands in front of.
PAIRS = [
    ("xrdroot.mathmore", "xrdroot.mathsmore"),
    ("xrdroot.graphmath", "xrdroot.graphmaths"),
    ("xrdroot.function.mathformula", "xrdroot.function.mathsformula"),
    ("xrdroot.roofit.mathfuncs", "xrdroot.roofit.mathsfuncs"),
    ("xrdroot.pyroot.core.mathtools", "xrdroot.pyroot.core.mathstools"),
    ("xrdroot.pyroot.core.mathformula", "xrdroot.pyroot.core.mathsformula"),
    ("xrdroot.pyroot.core.mathmore", "xrdroot.pyroot.core.mathsmore"),
    ("xrdroot.pyroot.mathfit", "xrdroot.pyroot.mathsfit"),
    ("xrdroot.pyroot.core.rmath", "xrdroot.pyroot.core.maths"),
    ("xrdroot.pyroot.core.tmath", "xrdroot.pyroot.core.tmaths"),
]


@pytest.mark.parametrize(("old", "new"), PAIRS)
def test_the_old_path_exports_the_same_objects_as_the_new_one(old, new):
    shim = importlib.import_module(old)
    target = importlib.import_module(new)
    exported = getattr(shim, "__all__", [])
    assert exported == list(getattr(target, "__all__", []))
    for name in exported:
        assert getattr(shim, name) is getattr(target, name), f"{old}.{name} is not {new}.{name}"


@pytest.mark.parametrize(("old", "new"), PAIRS)
def test_the_shim_states_that_it_is_a_shim(old, new):
    shim = importlib.import_module(old)
    assert shim.__doc__ is not None
    assert "re-export" in shim.__doc__ or "same objects" in shim.__doc__
