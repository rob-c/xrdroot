"""C strings and ``std::string`` as Python ``str``, with C's functions over them.

A ``char name[20]``, a ``const char*`` and a ``std::string`` all become a
Python ``str`` here; ``sprintf(name, ...)`` and ``strcpy(name, ...)`` become
assignments to ``name``. What is left is the functions that read strings:
``strlen``, ``strcmp``, ``atoi``, ``std::to_string`` (which formats a double
with ``%f``, as C++ says), and the ``std::string`` members the translator
rewrites to Python when the type says a value is a string.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from typing import Any

from .buffers import CharBuffer, pointer_diff, put_char, text_into

__all__ = [
    "strerror",
    "written_text",
    "with_char",
    "put_char",
    "text_into",
    "std_member",
    "pointer_diff",
    "strlen",
    "strcmp",
    "strncmp",
    "strcasecmp",
    "strstr",
    "strchr",
    "strrchr",
    "atoi",
    "atol",
    "atof",
    "stoi",
    "stol",
    "stod",
    "to_string",
    "char_at",
    "at_char",
    "char_code",
    "char_text",
    "text_from_codes",
    "compare",
    "npos",
    "find",
    "rfind",
    "substr",
    "cstr",
    "find_first_of",
    "find_last_of",
    "find_first_not_of",
    "find_last_not_of",
    "resize",
    "tolower",
    "toupper",
    "isdigit",
    "isxdigit",
    "isalpha",
    "isalnum",
    "isspace",
    "isupper",
    "islower",
    "ispunct",
    "iscntrl",
    "isprint",
    "isgraph",
    "transformed",
    "char_pointer",
]

#: ``std::string::npos``: what ``find`` gives back when there is nothing to find.
npos = 2**64 - 1


def cstr(value: Any) -> str:
    """Anything a macro treats as text - a TString, a char, None - as a Python ``str``."""
    if value is None:
        return ""
    if isinstance(value, int):
        return chr(value)
    return str(value)


def char_pointer(value: Any) -> Any:
    """``(char *)value``: text from what is a character, and the object itself from an object.

    C++'s ``char *`` is an address, so casting an object to one names the object's first byte
    and casting back to the object's class gives the object again - ROOT's own
    ``TDirectory::CloneObject`` makes an object as ``(char *)f.IsA()->New()``, moves it by the
    base class's offset and casts it back. A ``str`` here is text and stays text.
    """
    if value is None or isinstance(value, int):
        return cstr(value)
    if hasattr(value, "__len__") and hasattr(value, "__getitem__"):
        return value  # text, or a buffer of characters: indexing it reads them
    from .cells import ObjectAddress

    return ObjectAddress(value)


def strlen(text: Any) -> int:
    return len(cstr(text))


def _compare(a: str, b: str) -> int:
    return (a > b) - (a < b)


def strcmp(a: Any, b: Any) -> int:
    """C's ``strcmp``: negative, zero or positive, as ``a`` sorts before, with or after ``b``."""
    return _compare(cstr(a), cstr(b))


def strncmp(a: Any, b: Any, count: int) -> int:
    return _compare(cstr(a)[: int(count)], cstr(b)[: int(count)])


def strcasecmp(a: Any, b: Any) -> int:
    return _compare(cstr(a).lower(), cstr(b).lower())


def strstr(haystack: Any, needle: Any) -> str | None:
    """C's ``strstr``: the rest of ``haystack`` from where ``needle`` is, or ``None``."""
    text = cstr(haystack)
    at = text.find(cstr(needle))
    return None if at < 0 else text[at:]


def strchr(haystack: Any, char: Any) -> str | None:
    return strstr(haystack, cstr(char))


def strrchr(haystack: Any, char: Any) -> str | None:
    """C's ``strrchr``: the rest of ``haystack`` from the last ``char`` in it, or ``None``."""
    text = cstr(haystack)
    at = text.rfind(cstr(char))
    return None if at < 0 else text[at:]


def _leading(text: Any, pattern: str) -> str:
    found = re.match(pattern, cstr(text).lstrip())
    return found.group() if found else ""


def atoi(text: Any) -> int:
    """C's ``atoi``: the integer the text starts with, ``0`` if none."""
    digits = _leading(text, r"[+-]?\d+")
    return int(digits) if digits else 0


atol = atoi


def atof(text: Any) -> float:
    """C's ``atof``: the number the text starts with, ``0.0`` if none."""
    number = _leading(text, r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|[+-]?(?:inf|nan)")
    return float(number) if number else 0.0


#: ``std::string::at``'s refusal: C++ throws ``std::out_of_range``, which the runtime maps to
#: Python's ``LookupError``, so the class is ``IndexError`` - what a Python sequence raises.
out_of_range = IndexError


def at_char(text: Any, index: Any) -> int:
    """``s.at(i)``: the ``char`` at ``i``, which C++ bounds-checks where ``s[i]`` does not.

    The character is its number, as ``s[i]`` here is, so that a program may add to it;
    the translator prints it as a character where C++ would.
    """
    string = cstr(text)
    at = int(index)
    if not 0 <= at < len(string):
        raise out_of_range(f"std::string::at({at}) of a string {len(string)} long")
    return ord(string[at])


def char_code(value: Any) -> int:
    """A ``char`` as its number: what a cast to an integer, or C's arithmetic, reads.

    A ``str`` is a character PyROOT handed out - ``ROOT.std.vector['char'][0]`` - and a
    number is what ``s[i]`` and a ``char`` literal give; both are the same character.
    """
    return ord(value) if isinstance(value, str) else int(value)


def text_from_codes(codes: Any) -> str:
    """The text a range of ``char`` numbers spells: what a loop over a ``std::string`` leaves."""
    return "".join(chr(int(code) & 0xFF) for code in codes)


def char_text(value: Any) -> str:
    """A ``char`` as the character a stream writes: its one-character text, from either form."""
    return value if isinstance(value, str) else chr(int(value) & 0xFF)


def _range(string: str, pos: Any, count: Any, node: str) -> str:
    """``[pos, pos + count)`` of ``string``, refusing a start past its end as C++ throws."""
    start = int(pos)
    if start > len(string):
        raise out_of_range(f"{node} starts at {start}, past the end of a string {len(string)} long")
    stop = start + min(int(count), len(string))
    return string[start:stop]


def compare(text: Any, *rest: Any) -> int:
    """``std::string::compare``: the one-, three- and five-argument forms C++ declares.

    ``s.compare(t)``, ``s.compare(pos, count, t)`` and ``s.compare(pos, count, t, subpos,
    subcount)`` compare the substring each names, negative where the left sorts first.
    """
    string = cstr(text)
    if len(rest) == 1:
        return _compare(string, cstr(rest[0]))
    if len(rest) == 3:
        return _compare(_range(string, rest[0], rest[1], "compare"), cstr(rest[2]))
    if len(rest) == 5:
        mine = _range(string, rest[0], rest[1], "compare")
        theirs = _range(cstr(rest[2]), rest[3], rest[4], "compare")
        return _compare(mine, theirs)
    raise TypeError(
        f"std::string::compare takes 1, 3 or 5 arguments after the text, not {len(rest)}"
    )


def _in_range(value: int, low: int, high: int) -> bool:
    return low <= value <= high


def stoi(text: Any, *rest: Any) -> int:
    """``std::stoi``, which throws where ``atoi`` gives ``0``.

    ``rest`` may be ``pos`` and a base, which the sign of the text applies after; a value
    outside an ``int`` throws ``std::out_of_range``, as C++'s does.
    """
    digits = _leading(text, r"[+-]?\d+")
    if not digits:
        raise ValueError(f"std::stoi: {cstr(text)!r} does not start with a number")
    value = int(digits)
    if not _in_range(value, -(2**31), 2**31 - 1):
        raise out_of_range(f"std::stoi: {cstr(text)!r} does not fit an int")
    return value


def stol(text: Any, *rest: Any) -> int:
    """``std::stol``: a ``long``, which throws where the text is none or too big for one."""
    digits = _leading(text, r"[+-]?\d+")
    if not digits:
        raise ValueError(f"std::stol: {cstr(text)!r} does not start with a number")
    value = int(digits)
    if not _in_range(value, -(2**63), 2**63 - 1):
        raise out_of_range(f"std::stol: {cstr(text)!r} does not fit a long")
    return value


def stod(text: Any, *rest: Any) -> float:
    """``std::stod``: the number the text starts with, refusing text that starts with none."""
    if not _leading(text, r"[+-]?(?:\d|\.\d|inf|nan)"):
        raise ValueError(f"std::stod: {cstr(text)!r} does not start with a number")
    return atof(text)


def to_string(value: Any) -> str:
    """``std::to_string``: an integer as digits, a floating value with ``%f``."""
    if isinstance(value, bool) or hasattr(value, "__index__"):
        return str(int(value))
    return f"{float(value):f}"


def char_at(text: Any, index: Any) -> int:
    """``s[i]`` of a string, as the ``char`` - a number - C++ gives; of a buffer, the byte
    there, a NUL or past one included."""
    if isinstance(text, CharBuffer):
        return int(text[int(index)])
    string = cstr(text)
    at = int(index)
    return ord(string[at]) if at < len(string) else 0


def with_char(text: Any, index: Any, char: Any, terminated: bool) -> str:
    """``s[i] = c``: the string with its character ``i`` made ``c``, which the variable is
    given in place of the string Python cannot change.

    A C string - ``terminated`` - is its characters up to the first NUL, the
    rest of its buffer taken to be zeros: a NUL written inside it ends it
    there, one written past its end changes nothing, and a character written at
    its end, where its NUL was, makes it one longer. A ``std::string`` keeps a
    NUL written inside it. Any other character written past the end of either
    is refused: what C++ would find between is not kept.
    """
    if isinstance(text, CharBuffer):  # memory: written in place, the same buffer kept
        put_char(text, index, char)
        return text
    string = cstr(text)
    at, code = int(index), int(char) % 256
    if terminated and not code:
        return string[:at]
    if at < len(string):
        return string[:at] + chr(code) + string[at + 1 :]
    if at == len(string) and terminated:
        return string + chr(code)
    raise IndexError(
        f"writing character {at} of a string {len(string)} long, past its end, whose bytes a "
        "Python string does not keep"
    )


def find(text: Any, what: Any, start: int = 0) -> int:
    """``std::string::find``: where ``what`` first is, or :data:`npos`."""
    at = cstr(text).find(cstr(what), int(start))
    return npos if at < 0 else at


def rfind(text: Any, what: Any, start: int = npos) -> int:
    string = cstr(text)
    at = string.rfind(cstr(what), 0, min(int(start), len(string)) + len(cstr(what)))
    return npos if at < 0 else at


def substr(text: Any, start: int = 0, count: int = npos) -> str:
    """``std::string::substr(start, count)``."""
    string = cstr(text)
    begin = int(start)
    if begin > len(string):
        raise IndexError(f"substr starts at {begin}, past the end of a string {len(string)} long")
    return string[begin : begin + min(int(count), len(string))]


def _first(text: Any, chars: Any, start: Any, inside: bool) -> int:
    string, wanted = cstr(text), cstr(chars)
    for at in range(int(start), len(string)):
        if (string[at] in wanted) == inside:
            return at
    return npos


def _last(text: Any, chars: Any, start: Any, inside: bool) -> int:
    string, wanted = cstr(text), cstr(chars)
    for at in range(min(int(start), len(string) - 1), -1, -1):
        if (string[at] in wanted) == inside:
            return at
    return npos


def find_first_of(text: Any, chars: Any, start: Any = 0) -> int:
    """``s.find_first_of(chars)``: where the first of any of ``chars`` is, or :data:`npos`."""
    return _first(text, chars, start, True)


def find_first_not_of(text: Any, chars: Any, start: Any = 0) -> int:
    return _first(text, chars, start, False)


def find_last_of(text: Any, chars: Any, start: Any = npos) -> int:
    """``s.find_last_of(chars)``: where the last of any of ``chars`` is, or :data:`npos`."""
    return _last(text, chars, start, True)


def find_last_not_of(text: Any, chars: Any, start: Any = npos) -> int:
    return _last(text, chars, start, False)


def resize(text: Any, count: Any, fill: Any = 0) -> str:
    """``s.resize(n[, c])``: cut to ``n`` characters, or padded to them with ``c`` (a NUL)."""
    string, size = cstr(text), int(count)
    return string[:size] + cstr(fill) * max(size - len(string), 0)


def tolower(char: Any) -> int:
    """C's ``tolower`` of a character, which is a number - ASCII's letters only, as C's is."""
    code = char_code(char)
    return code + 32 if 65 <= code <= 90 else code


def toupper(char: Any) -> int:
    """C's ``toupper``, which is ``tolower`` the other way about."""
    code = char_code(char)
    return code - 32 if 97 <= code <= 122 else code


#: What each ``<cctype>`` predicate of C's locale asks of a character: C's ``C`` locale is
#: ASCII's printable characters, which are the sets below rather than Python's Unicode ones.
_CTYPE = {
    "isdigit": frozenset("0123456789"),
    "isxdigit": frozenset("0123456789abcdefABCDEF"),
    "isalpha": frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"),
    "isspace": frozenset(" \t\n\v\f\r"),
    "isupper": frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
    "islower": frozenset("abcdefghijklmnopqrstuvwxyz"),
    "ispunct": frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"),
    "iscntrl": frozenset(chr(code) for code in [*range(0x20), 0x7F]),
}

_CTYPE["isalnum"] = _CTYPE["isalpha"] | _CTYPE["isdigit"]
_CTYPE["isprint"] = _CTYPE["isalpha"] | _CTYPE["isdigit"] | _CTYPE["ispunct"] | frozenset(" ")
_CTYPE["isgraph"] = _CTYPE["isprint"] - frozenset(" ")


def _ctype(name: str) -> Callable[[Any], int]:
    """One of C's character classes as the function C declares: nonzero where it holds."""
    members = _CTYPE[name]

    def test(char: Any) -> int:
        return int(chr(char_code(char) & 0xFF) in members)

    test.__name__ = name
    test.__doc__ = f"C's ``{name}``: nonzero where the character is one of ASCII's {name[2:]}."
    return test


isdigit = _ctype("isdigit")
isxdigit = _ctype("isxdigit")
isalpha = _ctype("isalpha")
isalnum = _ctype("isalnum")
isspace = _ctype("isspace")
isupper = _ctype("isupper")
islower = _ctype("islower")
ispunct = _ctype("ispunct")
iscntrl, isprint, isgraph = _ctype("iscntrl"), _ctype("isprint"), _ctype("isgraph")


def _same(item: Any) -> Any:
    return item


def transformed(source: Any, start: Any, stop: Any, target: Any, at: Any, op: Any) -> Any:
    """``std::transform(first, last, out, op)``: ``target`` with ``op`` of each source item.

    A string is rebuilt, one ``char`` (a number) at a time, and handed back
    for the translation to store; a container is written in place. With no
    ``op`` it is ``std::copy``.
    """
    if op is None:
        op = _same
    if isinstance(source, str) or isinstance(target, str):
        codes = [ord(c) for c in cstr(source)][int(start) : stop]
        made = "".join(chr(int(op(code)) % 256) for code in codes)
        text, begin = cstr(target), int(at)
        return text[:begin] + made + text[begin + len(made) :]
    items = list(source[int(start) : stop])
    for offset, item in enumerate(items):
        target[int(at) + offset] = op(item)
    return target


def written_text(old: str, text: Any, count: Any) -> str:
    """``text`` written over the first ``count`` characters of ``old``: what a byte write leaves.

    ``memcpy(buf, "pq", 2)`` into ``"aaa"`` leaves ``"pqa"``: C writes two bytes and the rest of
    the array is what it was. A ``memset`` of three bytes over ``"hi!"`` leaves ``"aaa"`` for the
    same reason - the array is longer than the write, and only the written part changes.
    """
    limit = int(count)
    return str(text)[:limit] + old[limit:]


def strerror(code: Any) -> str:
    """``std::strerror(errno)``: the text C gives an error number, as the platform's says it."""
    try:
        return os.strerror(int(code))
    except (ValueError, OverflowError):
        return f"Unknown error {int(code)}"


def std_member(obj: Any, name: str) -> Any:
    """``x.empty()``, ``x.size()``, ``x.length()`` of what the translator could not type: of
    a string or a container - a ``str``, a list, an array here - what the standard's gives;
    of anything else, its own method of that name."""
    if isinstance(obj, (str, list, tuple, dict)) or type(obj).__name__ == "ndarray":
        return len(obj) == 0 if name == "empty" else len(obj)
    return getattr(obj, name)()
