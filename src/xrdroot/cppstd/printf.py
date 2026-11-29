"""``printf`` and its family, printing exactly what C's would.

Python's ``%`` formatting is C's, nearly: the flags, widths, precisions and
``%d %e %f %g %x %o %s %c`` agree character for character, ``%g`` included.
What differs is handled here: the length modifiers (``%ld``, ``%lld``,
``%hd``, ``%zu``) are dropped after they have said how wide the argument is,
``%u``, ``%x`` and ``%o`` show a negative number as C does - its two's
complement at that width - ``%s`` of a null pointer is ``(null)``, and the
thousands flag ``'`` is ignored as the C locale does.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from typing import Any

from .cells import address_of
from .cstdio import standard
from .strings import written_text

__all__ = [
    "snprintf_text",
    "text_stored",
    "memory_compare",
    "memory_copied",
    "memory_set",
    "cformat",
    "printf",
    "sprintf",
    "fprintf",
    "puts",
    "putchar",
]

#: One conversion specification.
SPEC = re.compile(
    r"%(?P<flags>[-+ #0']*)(?P<width>\*|\d+)?(?:\.(?P<prec>\*|\d*))?"
    r"(?P<length>hh|h|ll|l|L|q|j|z|t|I64|I32)?(?P<conv>[diouxXeEfFgGaAcspn%])"
)

#: How many bits an integer argument has, by its length modifier.
BITS = {
    "hh": 8,
    "h": 16,
    None: 32,
    "l": 64,
    "ll": 64,
    "q": 64,
    "j": 64,
    "z": 64,
    "t": 64,
    "L": 64,
    "I64": 64,
    "I32": 32,
}


def _signed(value: int, bits: int) -> int:
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


def _integer(value: Any) -> int:
    if isinstance(value, str):
        return ord(value[:1] or "\0")
    return int(value)


class _Arguments:
    def __init__(self, fmt: str, args: tuple[Any, ...]) -> None:
        self.fmt = fmt
        self.args = args
        self.at = 0

    def next(self) -> Any:
        if self.at >= len(self.args):
            raise TypeError(
                f"the format {self.fmt!r} wants more than the {len(self.args)} "
                f"argument{'s' if len(self.args) != 1 else ''} it was given"
            )
        value = self.args[self.at]
        self.at += 1
        return value


def _decimal(value: Any, length: str | None) -> int:
    number = _integer(value)
    return _signed(number, BITS[length]) if length in ("hh", "h") else number


def _unsigned(value: Any, length: str | None) -> int:
    return _integer(value) & ((1 << BITS[length]) - 1)


def _character(value: Any, length: str | None) -> str:
    return value[:1] if isinstance(value, str) else chr(_integer(value) & 0xFF)


def _pointer(value: Any, length: str | None) -> int:
    """``%p``: an object's address - remembered, so a line of C++ printed with it can name
    the object again - or a number that already is one."""
    if isinstance(value, int):
        return value
    return address_of(value)


def _text(value: Any, length: str | None) -> str:
    return "(null)" if value is None else str(value)


#: What each conversion makes of its argument before Python's ``%`` formats it.
CONVERTERS: dict[str, Callable[[Any, str | None], Any]] = {
    **dict.fromkeys("di", _decimal),
    **dict.fromkeys("ouxX", _unsigned),
    **dict.fromkeys("eEfFgGaA", lambda value, length: float(value)),
    "c": _character,
    "p": _pointer,
    "s": _text,
}


def _value(conv: str, length: str | None, value: Any) -> Any:
    return CONVERTERS[conv](value, length)


def _spec(found: re.Match[str], arguments: _Arguments) -> str:
    """The Python ``%`` specification for a C one: flags, width and precision, ``*`` read."""
    width = found["width"]
    if width == "*":
        width = str(int(arguments.next()))
    prec = found["prec"]
    if prec == "*":
        prec = str(int(arguments.next()))
    flags = found["flags"].replace("'", "")
    if width and width.startswith("-"):
        flags, width = flags + "-", width[1:]
    return "%" + flags + (width or "") + ("" if prec is None else "." + (prec or "0"))


def _conversion(found: re.Match[str], arguments: _Arguments) -> str:
    conv = found["conv"]
    if conv == "%":
        return "%"
    if conv == "n":
        raise ValueError("%n writes a count through a pointer, which printf here does not do")
    spec = _spec(found, arguments)
    value = _value(conv, found["length"], arguments.next())
    if conv == "p":
        return "0x" + (spec + "x") % value if value else "(nil)"
    if conv in "aA":
        text = float.hex(value)
        return text.upper() if conv == "A" else text
    return str((spec + {"i": "d", "u": "d"}.get(conv, conv)) % value)


def cformat(fmt: Any, *args: Any) -> str:
    """What C's ``sprintf(buffer, fmt, args...)`` would leave in the buffer."""
    arguments = _Arguments(str(fmt), args)
    return str(SPEC.sub(lambda found: _conversion(found, arguments), str(fmt)))


def printf(fmt: Any, *args: Any) -> int:
    """C's ``printf``: the formatted text on standard output, and how many characters it was."""
    text = cformat(fmt, *args)
    sys.stdout.write(text)
    return len(text)


def fprintf(stream: Any, fmt: Any, *args: Any) -> int:
    """C's ``fprintf`` to ``stdout``/``stderr`` (or any object with a ``write``)."""
    text = cformat(fmt, *args)
    standard(stream).write(text)
    return len(text)


def puts(text: Any) -> int:
    sys.stdout.write(f"{text}\n")
    return 1


def putchar(char: Any) -> int:
    sys.stdout.write(chr(char) if isinstance(char, int) else str(char)[:1])
    return 1


def sprintf(fmt: Any, *args: Any) -> str:
    """The text ``sprintf`` writes; the translation assigns it to the buffer named."""
    return cformat(fmt, *args)


def snprintf_text(text: Any, capacity: Any) -> str:
    """The characters ``snprintf(buf, n, ...)`` leaves in ``buf``: at most ``n - 1`` of them.

    C keeps one place for the terminating null, so a capacity of ``n`` writes ``n - 1``
    characters; a capacity of zero writes nothing at all, though the call still answers the
    length the whole text has.
    """
    room = int(capacity) - 1
    return "" if room <= 0 else str(text)[:room]


def text_stored(target: Any, text: Any, count: Any = None) -> Any:
    """``strcpy``, ``strncpy`` and ``strcat`` written into a character array.

    A ``char[]`` is text here when its characters are what matters and an array of numbers when
    they are read one at a time; this gives a string its whole new text, and writes the numbers
    into an array - the first ``count`` of them for ``strncpy``, all of them otherwise.
    """
    written = str(text) if count is None else str(text)[: int(count)]
    if isinstance(target, str):
        return written
    for at, letter in enumerate(written[: len(target)]):
        target[at] = ord(letter)
    return target


def memory_compare(first: Any, second: Any, count: Any) -> int:
    """``memcmp(a, b, n)``: the byte difference of the first place the two differ, or zero.

    A ``char`` array is Python text here and a container is a list, so the comparison is of the
    bytes a string holds or of the numbers a list does - which is what ``memcmp`` reads.
    """
    limit = int(count)
    left = _bytes(first)[:limit]
    right = _bytes(second)[:limit]
    for one, other in zip(left, right, strict=False):
        if one != other:
            return one - other
    return len(left) - len(right)


def _bytes(value: Any) -> list[int]:
    """The bytes a ``memcmp`` reads: a string's characters, or a container's numbers."""
    if isinstance(value, str):
        return [ord(letter) for letter in value]
    return [int(item) for item in value]


def memory_copied(target: Any, source: Any, count: Any, size: Any = 1) -> Any:
    """``memcpy``/``memmove`` into a container: the elements ``count`` bytes hold, put first.

    C copies bytes and a container here holds elements of ``size`` bytes, so ``memcpy(a, b,
    sizeof a)`` copies all of ``a``'s elements and ``memcpy(a, b, 4)`` one ``int`` of them. A
    ``char`` array is text the translator hands back to its variable, so it does not come here.
    """
    if isinstance(target, str):
        return written_text(target, str(source), int(count))
    for at, value in enumerate(_bytes(source)[: int(count) // max(int(size), 1)]):
        target[at] = value
    return target


def memory_set(target: Any, value: Any, count: Any, size: Any = 1) -> Any:
    """``memset`` into a container: the elements ``count`` bytes reach, set to the byte.

    C sets *bytes*, so ``memset(a, 0, sizeof a)`` zeroes an array of numbers entirely - the
    idiom it is nearly always written for - where ``memset(a, 0, 4)`` reaches one ``int``. The
    bytes of an element a count only half covers are left as they are.
    """
    filled = int(value) & 0xFF
    if isinstance(target, str):
        return written_text(target, chr(filled) * int(count), int(count))
    for at in range(min(int(count) // max(int(size), 1), len(target))):
        target[at] = filled
    return target
