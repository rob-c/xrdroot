"""``std::cout << x`` in Python, printing what C++'s iostreams print.

``cout`` here is an object whose ``<<`` writes and hands itself back, so the
translated chain reads exactly as the C++ did. What it writes follows the
stream's format state as C++'s does: a floating value has six significant
digits by default (``%g``), ``std::fixed`` and ``std::scientific`` switch
to ``%f`` and ``%e``, ``std::setprecision`` sets the digits, ``std::setw``
pads only the next value, ``std::setfill``, ``std::left``/``right``,
``std::boolalpha`` and ``std::hex`` do what they say, and a ``bool`` is
``1`` or ``0`` until ``boolalpha``.
"""

from __future__ import annotations

import sys
from typing import Any, TextIO

from .istreams import istream

__all__ = [
    "ostream",
    "ostringstream",
    "stringstream",
    "ofstream",
    "ios",
    "cout",
    "cerr",
    "clog",
    "endl",
    "flush",
    "fixed",
    "scientific",
    "defaultfloat",
    "left",
    "right",
    "boolalpha",
    "noboolalpha",
    "hex",
    "dec",
    "oct",
    "showpos",
    "noshowpos",
    "showbase",
    "noshowbase",
    "uppercase",
    "nouppercase",
    "showpoint",
    "noshowpoint",
    "internal",
    "setw",
    "setprecision",
    "setfill",
    "Manipulator",
    "stream_formatter",
]

#: The macro's own ``operator<<(ostream&, const T&)``, by the class ``T`` it writes.
FORMATTERS: dict[type, Any] = {}


def stream_formatter(kind: type, writer: Any) -> None:
    """Remember that ``os << t`` of a ``kind`` is ``writer(os, t)``, as the macro defines it."""
    FORMATTERS[kind] = writer


def _formatter(value: Any) -> Any:
    for kind in type(value).__mro__:
        found = FORMATTERS.get(kind)
        if found is not None:
            return found
    return None


class Manipulator:
    """``std::endl``, ``std::setw(8)`` and the rest: a change to a stream's format state."""

    def __init__(self, name: str, **changes: Any) -> None:
        self.name = name
        self.changes = changes

    def __repr__(self) -> str:
        return f"std::{self.name}"

    def apply(self, stream: ostream) -> None:
        for key, value in self.changes.items():
            setattr(stream, key, value)


endl = Manipulator("endl", _pending="\n")
flush = Manipulator("flush")
fixed = Manipulator("fixed", floatfield="fixed")
scientific = Manipulator("scientific", floatfield="scientific")
defaultfloat = Manipulator("defaultfloat", floatfield=None)
left = Manipulator("left", adjust="left")
right = Manipulator("right", adjust="right")
boolalpha = Manipulator("boolalpha", alpha=True)
noboolalpha = Manipulator("noboolalpha", alpha=False)
hex = Manipulator("hex", base=16)
dec = Manipulator("dec", base=10)
oct = Manipulator("oct", base=8)
showpos = Manipulator("showpos", plus=True)
noshowpos = Manipulator("noshowpos", plus=False)

#: The flags C++ sets with ``std::showbase`` and kin, which change how a value is written.
showbase = Manipulator("showbase", showbase=True)
noshowbase = Manipulator("noshowbase", showbase=False)
uppercase = Manipulator("uppercase", upper=True)
nouppercase = Manipulator("nouppercase", upper=False)
showpoint = Manipulator("showpoint", point=True)
noshowpoint = Manipulator("noshowpoint", point=False)
internal = Manipulator("internal", adjust="internal")


def setw(width: int) -> Manipulator:
    return Manipulator("setw", _width=int(width))


def setprecision(digits: int) -> Manipulator:
    return Manipulator("setprecision", digits=int(digits))


def setfill(char: Any) -> Manipulator:
    return Manipulator("setfill", fill=chr(char) if isinstance(char, int) else str(char))


def _dereferenced(value: Any) -> Any:
    """``*it`` of an STL iterator handed to a stream: what it points at."""
    deref = getattr(type(value), "__deref__", None)
    return value if deref is None else deref(value)


class ostream:
    """A C++ output stream over a Python text file: ``<<`` writes, as C++ would format it."""

    def __init__(self, target: TextIO | None = None, name: str = "stdout") -> None:
        self._target = target
        self._name = name
        self.floatfield: str | None = None
        self.adjust = "right"
        self.alpha = False
        self.base = 10
        self.plus = False
        #: ``width()``'s state, kept under another name because ``width`` is the method
        #: C++ declares - ``cout.width(12)`` sets the next field's width.
        self._width = 0
        self.digits = 6
        self.fill = " "
        self._pending = ""
        #: ``showbase``, ``uppercase`` and ``showpoint``: what C++'s stream flags of those
        #: names change, which a test or a macro sets through their manipulators.
        self.showbase = False
        self.upper = False
        self.point = False

    @property
    def target(self) -> Any:
        """Where it writes: for ``cout`` and ``cerr``, whatever ``sys.stdout``/``stderr`` is now."""
        if self._target is not None:
            return self._target
        return getattr(sys, self._name)

    def __lshift__(self, value: Any) -> ostream:
        if isinstance(value, Manipulator):
            value.apply(self)
            if self._pending:
                self.target.write(self._pending)
                self._pending = ""
            return self
        writer = _formatter(value)
        if writer is not None:
            writer(self, value)
            return self
        text = self.format(value)
        self.write(self.pad(text))
        return self

    def write(self, text: str) -> None:
        self.target.write(text)

    def pad(self, text: str) -> str:
        width, self._width = self._width, 0
        if len(text) >= width:
            return text
        filler = self.fill * (width - len(text))
        return text + filler if self.adjust == "left" else filler + text

    def format(self, value: Any) -> str:
        """``value`` as this stream, in its present state, would write it."""
        value = _dereferenced(value)
        if isinstance(value, bool):
            return ("true" if value else "false") if self.alpha else str(int(value))
        if isinstance(value, str):
            return value
        if _is_integer(value):
            return self._integer(int(value))
        if _is_floating(value):
            return self._floating(float(value))
        if value is None:
            return "0"
        inline = getattr(value, "cxx_ostream", None)  # a class with an operator<< of its own
        return str(inline() if callable(inline) else value)

    def _integer(self, value: int) -> str:
        """The value in the base in force, with ``showbase``'s prefix, as C++ writes it."""
        if self.base == 10:
            return f"+{value}" if self.plus and value >= 0 else str(value)
        text = self._based(value)
        return text.upper() if self.upper else text

    def _based(self, value: int) -> str:
        """A hexadecimal or octal value: its digits, and the ``0x``/``0`` ``showbase`` adds."""
        shifted = value & 0xFFFFFFFF if value < 0 else value
        if self.base == 16:
            return ("0x" if self.showbase else "") + f"{shifted:x}"
        return ("0" if self.showbase and value else "") + f"{shifted:o}"

    def _floating(self, value: float) -> str:
        sign = "+" if self.plus else ""
        if self.floatfield == "fixed":
            text = f"%{sign}.{self.digits}f" % value
        elif self.floatfield == "scientific":
            text = f"%{sign}.{self.digits}e" % value
        else:
            text = f"%{sign}.{max(self.digits, 1)}g" % value
        return text.upper() if self.upper else text

    # -- the member functions macros call ----------------------------------

    def precision(self, digits: int | None = None) -> int:
        old = self.digits
        if digits is not None:
            self.digits = int(digits)
        return old

    def width(self, columns: int | None = None) -> int:
        """``width(n)``: the next field is ``n`` wide, and the call answers the width that
        was in force - which the one field then uses up, as ``ios_base::width`` does."""
        old = self._width
        if columns is not None:
            self._width = int(columns)
        return old

    def setf(self, *flags: Any) -> None:
        for flag in flags:
            if isinstance(flag, Manipulator):
                flag.apply(self)

    def unsetf(self, *flags: Any) -> None:
        self.floatfield = None

    def flush(self) -> ostream:
        return self

    def put(self, char: Any) -> ostream:
        self.write(chr(char) if isinstance(char, int) else str(char))
        return self

    def good(self) -> bool:
        return True


def _is_integer(value: Any) -> bool:
    return hasattr(value, "__index__") and not isinstance(value, float)


def _is_floating(value: Any) -> bool:
    return isinstance(value, float) or type(value).__name__ in ("float32", "float16")


class ostringstream(ostream):
    """``std::ostringstream``: a stream into a string, handed back by ``.str()``."""

    def __init__(self, initial: str = "") -> None:
        super().__init__(None, "")
        self._parts = [str(initial)] if initial else []

    @property
    def target(self) -> Any:
        return self

    def write(self, text: str) -> None:
        self._parts.append(text)

    def str(self, text: Any = None) -> str:
        if text is not None:
            self._parts = [f"{text}"]
            return ""
        return "".join(self._parts)


class stringstream(ostringstream, istream):
    """``std::stringstream``: text written into it with ``<<``, then read back with ``>>`` or
    ``std::getline`` - what was written is what there is to read."""

    def __init__(self, initial: Any = "") -> None:
        ostringstream.__init__(self, str(initial) if initial else "")
        istream.__init__(self, "")
        #: The text a read sees, fixed when the first read happens: what was written by then.
        self._source: str | None = None

    def _reading(self) -> str:
        """What there is to read, from the write side as it stands at the first read."""
        if self._source is None:
            self._source = ostringstream.str(self)
        return self._source

    def extract(self, ctype: str) -> Any:
        self._text = self._reading()
        return istream.extract(self, ctype)

    def getline(self, delimiter: Any = "\n") -> str:
        self._text = self._reading()
        return istream.getline(self, delimiter)

    def rest(self) -> str:
        self._text = self._reading()
        return istream.rest(self)

    def str(self, text: Any = None) -> str:
        made = ostringstream.str(self, text)
        if text is not None:  # a new text: reading starts at its front
            self._source, self._at, self._failed = None, 0, False
        return made

    @property
    def failed(self) -> bool:
        return self._failed

    def fail(self) -> bool:
        return self._failed

    def good(self) -> bool:
        return not self._failed

    def eof(self) -> bool:
        self._text = self._reading()
        return istream.eof(self)

    def __bool__(self) -> bool:
        return not self._failed


#: The words ``std::ios``'s open modes are, which is how a stream here is told what to do with
#: its file: an ``ofstream`` appends when its mode says ``"app"`` and makes the file afresh
#: otherwise. C++ spells them as bits of one word; a translated program only hands the mode
#: over, so the name it wrote is what it gets.
IOS_MODES = ("in", "out", "app", "ate", "binary", "trunc")


class _OpenMode:
    """``std::ios``: the open modes a ``std::ifstream`` or ``std::ofstream`` is given, and the
    directions a seek moves in - ``std::ios::in`` is ``"in"``.

    ``in`` cannot be a Python attribute, so the names are answered as they are asked for; a
    name C++ does not have is refused by name rather than answered with nothing.
    """

    def __repr__(self) -> str:
        return "<class std::ios>"

    def __getattr__(self, name: str) -> str:
        if name in IOS_MODES or name in ("beg", "cur", "end"):
            return name
        raise AttributeError(f"std::ios has no member {name!r}")


#: ``std::ios`` itself: a value, because ``std::ios::in`` is read off it by name.
ios = _OpenMode()


class ofstream(ostream):
    """``std::ofstream``: a stream into a file, made afresh - or added to, ``std::ios::app``."""

    def __init__(self, filename: Any = None, mode: Any = None) -> None:
        super().__init__(None, str(filename or ""))
        self._file: TextIO | None = None
        if filename is not None:
            self.open(filename, mode)

    def open(self, filename: Any, mode: Any = None) -> None:
        append = "app" in str(mode or "")
        self._name = str(filename)
        self._file = open(self._name, "a" if append else "w", encoding="utf-8")

    @property
    def target(self) -> Any:
        if self._file is None:
            raise ValueError("std::ofstream written to before a file was opened for it")
        return self._file

    def is_open(self) -> bool:
        return self._file is not None and not self._file.closed

    def close(self) -> None:
        if self._file is not None:
            self._file.close()

    def flush(self) -> ostream:
        if self.is_open():
            self.target.flush()
        return self

    def _destruct(self) -> None:
        """``~ofstream``: the file closed, which writes out what the stream still holds.

        C++'s stream writes through a buffer of its own, so a program that writes a file in one
        scope and reads it in the same run reads what this closed - ROOT's own tests write a
        header and then load it (``dictgen_base``'s ``myextra.h``).
        """
        self.close()


cout = ostream(None, "stdout")
cerr = ostream(None, "stderr")
clog = ostream(None, "stderr")
