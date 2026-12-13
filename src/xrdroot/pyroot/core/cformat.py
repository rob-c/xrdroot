"""``printf``'s formats, as ``Form`` and ``TString::Format`` read them.

Python's ``%`` operator is C's ``printf`` for every conversion ROOT's
tutorials use, less the length modifiers C needs and Python does not: ``%ld``,
``%lld``, ``%lu``, ``%lf`` and ``%zu`` are ``%d``, ``%u`` and ``%f`` once the
``l``, ``ll`` or ``z`` is dropped. A ``TString`` argument is its text, and a
``bool`` is the ``int`` C would have promoted it to.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

__all__ = ["Form", "printf", "c_format"]

#: One conversion: flags, width, precision, then the length modifiers dropped.
CONVERSION = re.compile(
    r"%([-+ #0]*(?:\*|\d+)?(?:\.(?:\*|\d+))?)(?:hh|h|ll|l|L|q|j|z|t)?([a-zA-Z%])"
)


def _converted(found: re.Match[str]) -> str:
    """One conversion with its length modifier dropped, and ``%p`` as its address's text."""
    spec, letter = found.group(1), found.group(2)
    return f"%{spec}{'s' if letter == 'p' else letter}"


def _taken(fmt: str) -> Iterator[str]:
    """What each argument is taken for: a conversion's letter, or ``*`` for a width."""
    for found in CONVERSION.finditer(fmt):
        if found.group(2) != "%":
            yield from "*" * found.group(1).count("*") + found.group(2)


def _address(value: Any) -> str:
    """A pointer as ``%p`` writes it: where an object is, which is what it is passed by."""
    if value is None or isinstance(value, int):
        return hex(value or 0)
    return hex(id(value))


def _argument(value: Any, letter: str) -> Any:
    """What C would pass for a Python value: a boolean as an int, a string as its text, and
    for a ``%s`` given no string what C's library writes of one."""
    if letter == "p":
        return _address(value)
    if value is None and letter == "s":
        return "(null)"
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, str):
        return str(value)
    return value


def c_format(fmt: str, *args: Any) -> str:
    """``fmt`` filled from ``args`` as ``printf`` fills it, which reads none past the last
    conversion: an argument the format does not ask for is left out."""
    text = CONVERSION.sub(_converted, str(fmt))
    taken = zip(args, list(_taken(str(fmt))), strict=False)
    return text % tuple(_argument(value, letter) for value, letter in taken)


def Form(fmt: str, *args: Any) -> str:
    """``Form``: the text ``printf`` would print, handed back rather than printed."""
    return c_format(fmt, *args)


def printf(fmt: str, *args: Any) -> None:
    """``printf``: print it, without a newline unless the format has one."""
    print(c_format(fmt, *args), end="")
