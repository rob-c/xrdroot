"""``TString``: ROOT's string, which changes in place where Python's cannot.

``s.ReplaceAll("a", "b")`` changes ``s`` in ROOT, and a script counts on it,
so a ``TString`` here is a string that can change: it compares, hashes,
adds, formats and opens as a path (``os.fspath``) as the text it holds,
``str(s)`` is that text, and every method ROOT's has is here by ROOT's name,
the changing ones handing back the string itself as ROOT's do.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from .cformat import c_format

__all__ = ["TString", "TSubString", "MemberString", "kNPOS", "Printf"]

#: ``TString::kNPOS``: what ``Index`` finds when it finds nothing.
kNPOS = -1


def Printf(fmt: Any, *args: Any) -> None:
    """``Printf``: ``printf`` with a newline after, as ROOT's is."""
    print(c_format(str(fmt), *args))


def _counted(text: Any, count: int | None) -> str:
    """What is added to a string: one character ``count`` times, or that many of several."""
    piece = chr(text) if isinstance(text, int) else _text(text)
    if count is None:
        return piece
    return piece * int(count) if len(piece) == 1 else piece[: int(count)]


def _text(value: Any) -> str:
    """Text, whatever holds it: the bytes a connection brought are the characters they spell."""
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", "surrogateescape")
    return str(value)


def _a_capacity(text: Any, length: Any) -> bool:
    """``TString(80)``: an empty string with room for eighty characters, as is ``TString(0)``,
    the null pointer PyROOT scripts write for no text. A macro's ``char`` arrives as text."""
    return length is None and isinstance(text, (int, np.integer)) and not isinstance(text, bool)


def _compared(other: object) -> str:
    """What a string is compared with: a text, or the one character a C++ ``char`` is here."""
    if isinstance(other, int) and not isinstance(other, bool) and 0 <= other < 256:
        return chr(other)
    return _text(other)


def _cased(text: str, case: int) -> str:
    return text.lower() if case == TString.kIgnoreCase else text


class TString:
    """``TString``: a string of characters that can be changed where it is."""

    #: ``ECaseCompare``.
    kExact = 0
    kIgnoreCase = 1
    #: ``EStripType``.
    kLeading = 1
    kTrailing = 2
    kBoth = 3
    kNPOS = kNPOS

    def __init__(self, text: Any = "", length: Any = None) -> None:
        held = "" if text is None or _a_capacity(text, length) else _text(text)
        self._s = held[: int(length)] if length is not None else held

    # -- the ROOT object it is ----------------------------------------------------

    def ClassName(self) -> str:
        """``TString``, which ROOT asks of anything it writes."""
        return "TString"

    @classmethod
    def Class(cls) -> Any:
        """``TString::Class()``: the ``TClass`` describing ``TString``."""
        from .reflection import TClass

        return TClass.GetClass("TString")

    def IsA(self) -> Any:
        """``IsA()``: the ``TClass`` describing ``TString``."""
        return type(self).Class()

    def GetName(self) -> str:
        """A ``TString`` holds no name of its own: ROOT answers nothing."""
        return ""

    def assign(self, text: Any) -> None:
        """``TString::Assign(s)`` - and ``operator=(const char*)`` - the characters replaced.

        A ``TString`` is the one string here that can be changed where it is, which is why
        ROOT's own ``GetNormalizedName(std::string &, name)`` and ``GetInterpreterTypeName``
        write their answer through one.
        """
        self._s = _text(text)

    GetTitle = GetName

    # -- as Python's string ------------------------------------------------------

    def __str__(self) -> str:
        return self._s

    def __repr__(self) -> str:
        return repr(self._s)

    def __fspath__(self) -> str:
        return self._s

    def __format__(self, spec: str) -> str:
        return format(self._s, spec)

    def __len__(self) -> int:
        return len(self._s)

    def __eq__(self, other: object) -> bool:
        return self._s == _compared(other)

    def __ne__(self, other: object) -> bool:
        return self._s != _compared(other)

    def __lt__(self, other: object) -> bool:
        return self._s < _text(other)

    def __le__(self, other: object) -> bool:
        return self._s <= _text(other)

    def __gt__(self, other: object) -> bool:
        return self._s > _text(other)

    def __ge__(self, other: object) -> bool:
        return self._s >= _text(other)

    def __hash__(self) -> int:
        return hash(self._s)

    def __bool__(self) -> bool:
        return True

    def __add__(self, other: Any) -> TString:
        return TString(self._s + _text(other))

    def __radd__(self, other: Any) -> TString:
        return TString(_text(other) + self._s)

    def __iadd__(self, other: Any) -> TString:
        self._s += _text(other)
        return self

    def __contains__(self, other: object) -> bool:
        return _text(other) in self._s

    def __getitem__(self, index: Any) -> str:
        return self._s[index]

    def __iter__(self) -> Any:
        return iter(self._s)

    def __call__(self, start: Any, length: int | None = None) -> Any:
        """``s(i)`` is a character, ``s(start, length)`` the part of the string there, and
        ``s(re)`` the part of it a ``TPRegexp`` matches."""
        if length is None and not isinstance(start, int):
            # anything that is no index is a pattern: ``operator()(const TPRegexp&)``
            return TString(start.First(self._s))
        if length is None:
            return self._s[start]
        return TString(self._s[start : start + length])

    def __getattr__(self, name: str) -> Any:
        """Python's string methods, for what ROOT has no name for."""
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._s, name)

    # -- what it holds -----------------------------------------------------------------

    def Data(self) -> str:
        """``Data``: the characters, as a Python string."""
        return self._s

    def View(self) -> str:
        """``View``: a ``std::string_view`` of the characters, which here is the string itself -
        a Python ``str`` is read-only and shares nothing, so it is what a view stands for."""
        return self._s

    def Length(self) -> int:
        return len(self._s)

    def Capacity(self) -> int:
        return len(self._s)

    def Sizeof(self) -> int:
        return len(self._s) + 1

    def IsNull(self) -> bool:
        return not self._s

    def Hash(self, case: int = 0) -> int:
        """``Hash``: the number ROOT's hash tables know the characters by: they are taken four
        at a time, as the processor holds them, with those left over the other way round; or,
        where a capital is to be as good as a small letter, one at a time as a capital."""
        text = self._s.encode("utf-8", "surrogateescape")
        each, text = (1, text.upper()) if case == TString.kIgnoreCase else (4, text)
        mixed = len(text)
        for at in range(0, len(text), each):
            turned = (mixed << 5 | mixed >> 27) & 0xFFFFFFFF
            word = text[at : at + each]
            mixed = turned ^ int.from_bytes(word, "little" if len(word) == 4 else "big")
        return mixed

    def Contains(self, pattern: Any, case: int = 0) -> bool:
        return _cased(_text(pattern), case) in _cased(self._s, case)

    def BeginsWith(self, pattern: Any, case: int = 0) -> bool:
        return _cased(self._s, case).startswith(_cased(_text(pattern), case))

    def EndsWith(self, pattern: Any, case: int = 0) -> bool:
        return _cased(self._s, case).endswith(_cased(_text(pattern), case))

    def Index(self, pattern: Any, start: int = 0, case: int = 0) -> int:
        """``Index``: where ``pattern`` first is, from ``start``, or ``kNPOS``."""
        return _cased(self._s, case).find(_cased(_text(pattern), case), int(start))

    def First(self, c: Any) -> int:
        return self._s.find(_text(c)[:1] if not isinstance(c, int) else chr(c))

    def Last(self, c: Any) -> int:
        return self._s.rfind(_text(c)[:1] if not isinstance(c, int) else chr(c))

    def CountChar(self, c: Any) -> int:
        return self._s.count(chr(c) if isinstance(c, int) else _text(c))

    def CompareTo(self, other: Any, case: int = 0) -> int:
        mine, theirs = _cased(self._s, case), _cased(_text(other), case)
        return (mine > theirs) - (mine < theirs)

    def EqualTo(self, other: Any, case: int = 0) -> bool:
        return self.CompareTo(other, case) == 0

    def IsDigit(self) -> bool:
        stripped = self._s.replace(" ", "")
        return bool(stripped) and stripped.isdigit()

    def IsAlpha(self) -> bool:
        return bool(self._s) and self._s.isalpha()

    def IsAlnum(self) -> bool:
        return bool(self._s) and self._s.isalnum()

    def IsAscii(self) -> bool:
        return all(ord(c) < 128 for c in self._s)

    def IsWhitespace(self) -> bool:
        return not self._s.strip()

    def IsFloat(self) -> bool:
        try:
            float(self._s)
        except ValueError:
            return False
        return True

    def IsDec(self) -> bool:
        return self.IsDigit()

    def Atoi(self) -> int:
        return int(float(self._s)) if self.IsFloat() else 0

    def Atoll(self) -> int:
        return self.Atoi()

    def Atof(self) -> float:
        return float(self._s) if self.IsFloat() else 0.0

    # -- changing it, in place ---------------------------------------------------------

    def Append(self, text: Any, count: int | None = None) -> TString:
        """``Append``: text, or the first ``count`` characters of it, or one character so
        many times over."""
        self._s += _counted(text, count)
        return self

    def Prepend(self, text: Any, count: int | None = None) -> TString:
        """``Prepend``: as ``Append`` does, in front."""
        self._s = _counted(text, count) + self._s
        return self

    def Insert(self, position: int, text: Any, count: int | None = None) -> TString:
        """``Insert``: text, or the first ``count`` characters of it, put in at ``position``."""
        piece = _text(text) if count is None else _text(text)[: int(count)]
        self._s = self._s[:position] + piece + self._s[position:]
        return self

    def Remove(self, position: int, length: int | None = None) -> TString:
        """``Remove(pos)``: everything from ``pos``; ``Remove(pos, n)``: ``n`` characters there."""
        end = len(self._s) if length is None else position + int(length)
        self._s = self._s[:position] + self._s[end:]
        return self

    def Replace(self, position: int, length: int, text: Any, count: int | None = None) -> TString:
        piece = _text(text) if count is None else _text(text)[: int(count)]
        self._s = self._s[:position] + piece + self._s[position + int(length) :]
        return self

    def ReplaceAll(self, old: Any, new: Any, *counts: Any) -> TString:
        self._s = self._s.replace(_text(old), _text(new))
        return self

    def ToLower(self) -> TString:
        self._s = self._s.lower()
        return self

    def ToUpper(self) -> TString:
        self._s = self._s.upper()
        return self

    def Chop(self) -> TString:
        self._s = self._s[:-1]
        return self

    def Clear(self) -> None:
        self._s = ""

    def Resize(self, length: int) -> None:
        self._s = self._s[:length].ljust(length)

    def Form(self, fmt: Any, *args: Any) -> None:
        """``Form``: make this string ``printf``'s text for ``fmt`` and ``args``."""
        self._s = c_format(_text(fmt), *args)

    def Strip(self, kind: int = 2, c: Any = " ") -> TSubString:
        """``Strip``: the string without ``c`` at its start, end or both - a copy."""
        char = chr(c) if isinstance(c, int) else _text(c)
        strip = {1: str.lstrip, 2: str.rstrip, 3: str.strip}[int(kind)]
        return TSubString(strip(self._s, char))

    def Tokenize(self, delimiters: Any) -> Any:
        """``Tokenize``: a ``TObjArray`` of ``TObjString``, one per run between delimiters."""
        import re

        from .collections import TObjArray, TObjString

        pieces = [part for part in re.split(f"[{re.escape(_text(delimiters))}]", self._s) if part]
        made = TObjArray()
        for piece in pieces:
            made.Add(TObjString(piece))
        return made

    def Copy(self) -> TString:
        return TString(self._s)

    # -- ROOT's static makers -----------------------------------------------------------

    @staticmethod
    def Format(fmt: Any, *args: Any) -> TString:
        """``TString::Format``: a new string, ``printf``'s text for ``fmt`` and ``args``."""
        return TString(c_format(_text(fmt), *args))

    @staticmethod
    def Itoa(value: int, base: int) -> TString:
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        number, sign, out = abs(int(value)), "-" if value < 0 else "", ""
        while True:
            number, digit = divmod(number, int(base))
            out = digits[digit] + out
            if not number:
                return TString(sign + out)

    @staticmethod
    def UItoa(value: int, base: int) -> TString:
        return TString.Itoa(abs(int(value)), base)


class MemberString(TString):
    """A ``TString`` that is a data member of an object rather than a string of its own.

    C++ gives the member itself, so ``fName.Form("%s_%d", n, i)``, ``fName += "x"`` and
    ``fName = "other"`` all change the object where it stands, and ROOT's own macros do
    exactly that. Here every change goes through the object's getter and setter, so a
    class that keeps its name somewhere other than a ``TNamed`` wrapper's - a ``TAxis``
    keeps it in the ``TNamed`` row of its xrdroot object, a ``TEfficiency`` splits it over
    its axes' - answers as the same member does in C++.
    """

    def __init__(self, read: Callable[[], str], write: Callable[[Any], None]) -> None:
        self._read, self._write = read, write

    @property
    def _s(self) -> str:
        """The object's text as it is now, which is why this is read on every use."""
        return self._read()

    @_s.setter
    def _s(self, text: Any) -> None:
        self._write(text)


class TSubString(TString):
    """``TSubString``: part of a ``TString``, which is a string of its own here."""
