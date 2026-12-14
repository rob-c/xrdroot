"""What a browser types for a ``THttpServer``'s command, and the C++ call it is put into.

A command registered as ``/hpx/->Rebin(%arg1%)`` has the browser ask for ``%arg1%`` before it
is run: JSROOT reads how many to ask for from the item's ``_numargs`` and sends what was typed
as ``?arg1=2``. What was typed is a stranger's text going into a statement the program runs, so
it goes in as ROOT puts it in: a number as that number, and anything else as a string literal,
which can be wrong for the method it is given to but can never be a statement of its own.
"""

from __future__ import annotations

import re
from typing import Any

__all__ = ["METHOD_COMMAND", "asked_for", "filled", "written_arguments"]

#: A C++ string literal, whose quotes and commas and brackets are only text.
LITERAL = r'"(?:\\.|[^"\\])*"'

#: The one command shape a server runs by itself: ``/path/->Method(args)``, which names an
#: object of the hierarchy and one of its methods. Everything else is C++ and goes to the
#: interpreter, as ROOT hands it to CINT.
METHOD_COMMAND = re.compile(
    rf'^/(?P<path>[^\s]*?)/->(?P<name>\w+)\((?P<args>(?:{LITERAL}|[^)"])*)\)\s*;?$'
)

#: A literal, or the place of an argument outside one.
_PIECE = re.compile(rf"{LITERAL}|%arg\d+%")
_PLACE = re.compile(r"%arg(\d+)%")

#: One argument as it is written in a call, up to the comma or the end.
_WRITTEN = re.compile(rf"\s*(?:({LITERAL})|([^,]+?))\s*(?:,|$)")

#: What the browser may type and have taken for a number.
_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")

#: A character written as C++ escapes it, in octal, and those that need to be.
_ESCAPED = re.compile(r"\\([0-7]{3}|.)")
_SPECIAL = re.compile(r'[\x00-\x1f"\\]')


def asked_for(method: str) -> int:
    """How many arguments a command asks the browser for: ``%arg1%`` and on, with no gap."""
    number = 0
    while f"%arg{number + 1}%" in method:
        number += 1
    return number


def filled(method: str, options: dict[str, str]) -> str | None:
    """The command with what the browser sent in the places for it, or ``None`` where it did
    not send something for each."""
    given = {str(n): options.get(f"arg{n}", "") for n in range(1, asked_for(method) + 1)}
    if not all(given.values()):
        return None

    def inside(place: re.Match[str]) -> str:
        return _text(given.get(place[1], place[0]))

    def put(piece: re.Match[str]) -> str:
        if piece[0].startswith('"'):
            return _PLACE.sub(inside, piece[0])
        value = given.get(piece[0][len("%arg") : -1])
        if value is None:
            return piece[0]
        return value if _NUMBER.fullmatch(value) else f'"{_text(value)}"'

    return _PIECE.sub(put, method)


def _text(value: str) -> str:
    """What was typed, as the inside of a literal; quotes typed around it are dropped."""
    if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return _SPECIAL.sub(lambda found: f"\\{ord(found[0]):03o}", value)


def argument(value: str) -> Any:
    """One method argument, as the type it looks like: a whole number, a real one, or
    the text it is - which is what ROOT's own sniffer does with a query's values."""
    if re.fullmatch(r"[+-]?\d+", value):
        return int(value)
    try:
        return float(value)
    except ValueError:
        return value


def written_arguments(args: str) -> list[Any]:
    """The arguments of a call, as they are written between its brackets."""
    return [_unescaped(literal[1:-1]) if literal else argument(plain)
            for literal, plain in _WRITTEN.findall(args) if literal or plain.strip()]  # fmt: skip


def _unescaped(text: str) -> str:
    return _ESCAPED.sub(
        lambda found: chr(int(found[1], 8)) if len(found[1]) == 3 else found[1], text
    )
