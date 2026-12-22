"""``cppyy.py``: pythonizations - Python run on a C++ class the first time it is looked up.

``add_pythonization(callback, namespace)`` registers ``callback(klass, name)``,
called once for each class ``cppyy.gbl`` (or a namespace under it) hands out,
so a program can give C++ classes Python's protocols - ``__len__``,
``__iter__`` - where it knows what they mean.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from ..pyroot import pythonizing as _pythonizing

__all__ = ["add_pythonization", "remove_pythonization", "pythonized", "pin_type", "compose_method"]

#: The callbacks registered, each with the namespace whose classes it is called for.
CALLBACKS: list[tuple[Callable[..., Any], str]] = []
#: The classes each callback was run on already, so it runs once for each.
_DONE: set[tuple[int, int]] = set()


def _target_namespace(callback: Callable[..., Any], namespace: str) -> str:
    """Resolve the namespace a pythonization callback targets."""
    cleaned = str(namespace).strip(":")
    return cleaned or str(getattr(callback, "_cppyy_namespace", ""))


def add_pythonization(callback: Callable[..., Any], namespace: str = "") -> None:
    """Call ``callback(klass, name)`` on each class of ``namespace`` looked up from now on."""
    if not callable(callback):
        raise TypeError("pythonization callback must be callable")
    CALLBACKS.append((callback, _target_namespace(callback, namespace)))


def remove_pythonization(callback: Callable[..., Any], namespace: str = "") -> bool:
    """Forget ``callback``; was it registered?"""
    entry = (callback, _target_namespace(callback, namespace))
    if entry in CALLBACKS:
        CALLBACKS.remove(entry)
        return True
    return False


def _apply_callbacks(klass: type, name: str, namespace: str) -> None:
    """Run every matching pythonization callback on ``klass`` at most once."""
    for callback, wanted in CALLBACKS:
        key = (id(callback), id(klass))
        if wanted in ("", namespace) and key not in _DONE:
            _DONE.add(key)
            callback(klass, getattr(klass, "__cpp_name__", name))


def pythonized(found: Any, name: str, namespace: str = "") -> Any:
    """``found``, a class, after callbacks for its bases and itself have run once."""
    if not isinstance(found, type):
        return found
    if not hasattr(found, "__python_owns__"):
        target: Any = found
        target.__python_owns__ = True
    for base in reversed(found.__mro__):
        if base is object:
            continue
        if base is found:
            _apply_callbacks(base, name, namespace)
        elif hasattr(base, "__cpp_name__"):
            cpp_name = str(base.__cpp_name__)
            base_ns, _, short = cpp_name.rpartition("::")
            _apply_callbacks(base, short or cpp_name, base_ns)
    return found


def _on_lookup(klass: type, name: str, space: str) -> None:
    """Bridge ``pyroot.pythonizing.looked_up`` into ``cppyy.py`` callbacks."""
    pythonized(klass, name, space)


_pythonizing.HOOKS.append(_on_lookup)


def pin_type(klass: Any) -> None:
    """``pin_type``: objects of ``klass`` handed back as it, not a class derived from it -
    which they are here already, each knowing its own class."""


def _wrap_return(original: Callable[..., Any], post: Callable[..., Any]) -> Callable[..., Any]:
    """Compose ``post(self, original(self, *args, **kwargs))`` for regex ``compose_method``."""

    def composed(self: Any, *args: Any, **kwargs: Any) -> Any:
        return post(self, original(self, *args, **kwargs))

    return composed


def _regex_composer(
    class_pattern: str, method_pattern: str, post: Callable[..., Any]
) -> Callable[[type, str], None]:
    """Build a pythonization callback matching ``class_pattern`` and ``method_pattern``."""
    cls_re = re.compile(class_pattern)
    meth_re = re.compile(method_pattern)

    def composer(klass: type, cpp_name: str) -> None:
        if not cls_re.search(cpp_name):
            return
        for attr, value in list(vars(klass).items()):
            if callable(value) and meth_re.search(attr):
                setattr(klass, attr, _wrap_return(value, post))

    space, sep, _ = class_pattern.rpartition("::")
    composer._cppyy_namespace = space.lstrip("^") if sep else ""  # type: ignore[attr-defined]
    return composer


def compose_method(klass: Any, name: str, combined: Callable[..., Any]) -> Any:
    """``compose_method``: replace ``klass.name``, or return a regex pythonizer callback.

    When ``klass`` is a class object, replaces ``klass.<name>`` with
    ``combined(self, original, *args, **kwargs)``. When ``klass`` is a regex string (cppyy's
    pythonization helper form), returns a callback for :func:`add_pythonization` that wraps
    matching methods' return values via ``combined(self, result)``.
    """
    if isinstance(klass, str):
        return _regex_composer(klass, name, combined)
    original = getattr(klass, name)

    def composed(self: Any, *args: Any, **kwargs: Any) -> Any:
        return combined(self, original, *args, **kwargs)

    setattr(klass, name, composed)
    return None
