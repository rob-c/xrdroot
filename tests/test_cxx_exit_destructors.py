"""What a translated program's objects do as the program exits: C++ destroys its globals and
nothing it made with ``new`` and never deleted, so an object a ROOT tree still points at when
Python shuts down - ``tree131_clones_event``'s events - prints no destructor's line."""

from __future__ import annotations

from typing import Any

from xrdroot.pycxx.runtime import objects as runtime


def test_objects_alive_as_a_program_exits_keep_their_destructors_but_a_globals(
    monkeypatch: Any,
) -> None:
    class Kept:
        _cxx_released = False

    leaked, held = Kept(), Kept()
    monkeypatch.setattr("xrdroot.pycxx.runtime.namespace.DECLARED", {"Kept": Kept, "f": len})
    monkeypatch.setattr(runtime, "STATIC", [])
    runtime.static_storage({"g": held, "n": 1})
    runtime.static_storage(runtime.STATIC[0])  # one namespace is said once
    runtime.exiting()
    assert len(runtime.STATIC) == 1
    assert leaked._cxx_released and not held._cxx_released
