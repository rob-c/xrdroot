"""``TInterpreter::ToString``: ROOT's value printer of an object a program hands over.

cling prints a value rather than running anything: ``(TTreeReaderArray<int> &) @0x… =
{ 1, 2, 3 }``. ROOT's unit tests ask the interpreter for that text
(``gInterpreter->ToString("TTreeReaderArray<int>", &rv)``) and ROOT-11006 records what
went wrong when cling was handed a reader that was at no entry: it read the array and
crashed. Printing a value here reads nothing the program has not read - an object that
cannot be read yet prints as itself - so asking for the printing of one is safe.
"""

from __future__ import annotations

from typing import Any

from pycxx.std.cells import pointer_at

__all__ = ["to_string", "print_value"]


def to_string(type_name: Any, value: Any) -> str:
    """``TInterpreter::ToString(typeName, obj)``: cling's printing of the value given.

    ``obj`` is the object itself, as a translated ``&rv`` hands it over, or the address a
    program made a pointer of; ``type_name`` is the C++ spelling the caller wrote, which the
    printer quotes back as cling's does.
    """
    held = _object_of(value)
    if held is None:
        return f"({type_name} *) nullptr"
    return f"({type_name} &) @0x{id(held):x} = {_shown(held)}"


def print_value(type_name: Any, value: Any) -> str:
    """``gInterpreter->ToString(typeName, obj)``, the name a translation calls it by."""
    return to_string(type_name, value)


def _object_of(value: Any) -> Any:
    """The object an address names, or the value itself when it is already the object."""
    if isinstance(value, bool) or not isinstance(value, int):
        return value
    return pointer_at(value)


def _shown(value: Any) -> str:
    """The value as cling writes it: a sequence's elements in braces, else the object's text.

    A reader array refuses to be read until the reader is at an entry, and printing must not
    be what fails a program, so what the object will not give is written as the object is.
    """
    try:
        elements = _elements(value)
    except (TypeError, ValueError):
        elements = None
    if elements is None:
        return str(value)
    return "{ " + ", ".join(elements) + " }"


def _elements(value: Any) -> list[str] | None:
    """``value``'s elements as text, or ``None`` for a value that has none of its own."""
    if isinstance(value, (str, bytes)):
        return None
    if not hasattr(value, "__iter__"):
        return None
    return [str(element) for element in value]
