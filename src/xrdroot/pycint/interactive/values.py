"""The line cling prints for the value of an expression typed without its ``;``.

``(int) 4``, ``(double) 3.1400000``, ``(const char *) "abc"``, ``(bool)
true``, ``(std::string) "x"``, ``(TH1F *) 0x7f8e...`` for a pointer, and for
an object its type as a reference and what cling's ``printValue`` says of
it: ``(TH1F &) Name: h Title: h NbinsX: 10``, ``(TNamed &) Name: a Title:
b``, ``(TString &) "123ABC"[6]``, ``(std::vector<int> &) { 1, 2, 3 }`` and,
for a class it has nothing to say of, ``(Foo &) @0x7ffd...``. These are
ROOT 6's, as roottest's ``cling/other/execValuePrint`` records them.

The type is the translator's where it knows it - an ``int`` and a ``long
long`` are one Python ``int`` - and otherwise read off the Python value: a
number with a point is a ``double``, a ROOT object a pointer to its class,
which is what a call into ROOT returning one hands back.
"""

from __future__ import annotations

import numbers
from collections.abc import Callable
from typing import Any

import numpy as np

__all__ = ["shown", "spelled_for"]

#: The integral types cling prints as plain numbers.
INTEGERS = frozenset(
    {"short", "int", "long", "unsigned", "signed", "wchar_t", "char16_t", "char32_t",
     "unsigned short", "unsigned int", "unsigned long", "long long", "unsigned long long"}
)  # fmt: skip

#: How a control character - or a quote, or a backslash - is spelled inside quotes.
CHARACTER_ESCAPES = {
    0x00: "\\0", 0x07: "\\a", 0x08: "\\b", 0x09: "\\t", 0x0A: "\\n", 0x0B: "\\v",
    0x0C: "\\f", 0x0D: "\\r", 0x27: "\\'", 0x5C: "\\\\",
}  # fmt: skip

#: The character types, whose values cling prints quoted.
CHARACTERS = frozenset({"char", "signed char", "unsigned char"})

#: What cling prints for the stream typedefs: the class each stands for, in full. A stream
#: an expression hands back is an *lvalue*, so cling prints it as a reference to its address.
STREAMS = {
    "ostream": "std::basic_ostream<char, std::char_traits<char> >",
    "istream": "std::basic_istream<char, std::char_traits<char> >",
}

#: The types whose value is the value itself: a named one is printed as it is, not as a
#: reference, since a reference to an ``int`` prints what the ``int`` prints.
SCALARS = INTEGERS | CHARACTERS | frozenset({"bool", "float", "double", "long double"})

#: How cling spells a ``std::string`` in a line's head: a *value* of that type - a ``substr``, a
#: sum - is the class it is an alias of, written out, where a named variable is ``std::string``.
BASIC_STRING = "std::basic_string<char, std::char_traits<char>, std::allocator<char> >"

#: The string classes, printed quoted as cling prints each.
STRINGS = frozenset({"std::string", "string", "TString", BASIC_STRING})


def _integer(value: Any) -> str:
    """A number, or the address ``long`` C++ casts an object to - ``ProcessLine``'s answer
    for a line that made an object is its pointer, printed as one number. An array element is
    a NumPy scalar, which is a number too - not the object whose address is printed."""
    if isinstance(value, numbers.Integral):
        return str(int(value))
    return str(id(value))


def _character(value: Any) -> str:
    """A ``char`` as object-like text: quoted when it is a character, its number when it is not.

    A byte outside printable ASCII - ``-128``, say - has no character to quote, and a line that
    is written back has to read as the value it was: ``char a = -128;`` is what a compiler takes,
    where ``'\\x80'`` reads as +128 in a signed char. The printable range keeps its quotes, so
    what cling echoes for an ordinary character is what this writes."""
    if isinstance(value, str):
        return "'" + value + "'"
    code = int(value)
    if code in CHARACTER_ESCAPES:  # a control character has its own spelling
        return "'" + CHARACTER_ESCAPES[code] + "'"
    printable = 0x20 <= code <= 0x7E and code not in (0x27, 0x5C)
    return "'" + chr(code) + "'" if printable else str(code)


def _bool(value: Any) -> str:
    return "true" if value else "false"


def _float(value: Any) -> str:
    return f"{float(value):#.6g}f"


def _double(value: Any) -> str:
    return f"{float(value):#.8g}"


def _long_double(value: Any) -> str:
    """A ``long double``: the digits of a ``double``, with the ``L`` cling prints after them."""
    return f"{float(value):#.8g}L"


def _string(value: Any) -> str:
    return f'"{value}"'


def _tstring(value: Any) -> str:
    text = str(value)
    return f'"{text}"[{len(text)}]'


#: How cling writes a value of each type it prints as a plain value.
FORMATS: dict[str, Callable[[Any], str]] = {
    **dict.fromkeys(INTEGERS, _integer),
    **dict.fromkeys(CHARACTERS, _character),
    "bool": _bool,
    "float": _float,
    "double": _double,
    "long double": _long_double,
    "std::string": _string,
    BASIC_STRING: _string,
    "string": _string,
    "TString": _tstring,
}


def _address(value: Any) -> str:
    return f"0x{id(value):x}"


def _pointer(value: Any, spelled: str) -> str:
    """A pointer's answer: the text for a ``char *``, ``nullptr`` for a null one, else the
    address. A live proxy that says it is null - ``gPad`` with no canvas made - is null."""
    if _null(value):
        return "nullptr"
    text = spelled.replace("const ", "")
    if _text(value) and text.startswith(("char", "std::basic_string", "string")):
        return _string(str(value))
    return _address(value)


def _unwrapped(value: Any) -> Any:
    """The value a cell holds: an object a reference or an address made a cell of the kit's is
    still the object cling prints, not the cell."""
    return value.value if type(value).__name__ == "Cell" else value


def _unqualified(spelled: str) -> str:
    """The spelling without the ``const`` and ``volatile`` in front of it: a ``const int`` is
    printed as an ``int`` is, at the head ``(const int)`` cling gives it."""
    bare = spelled
    for qualifier in ("const volatile ", "volatile const ", "const ", "volatile "):
        if bare.startswith(qualifier):
            return bare[len(qualifier) :]
    return bare


def _text(value: Any) -> bool:
    """Is this text: a ``str``, or a string class of the kit's - ``std::string``, ``TString``?"""
    return isinstance(value, str) or type(value).__name__ in ("string", "TString")


def _null(value: Any) -> bool:
    """Is this pointer value null: ``None``, or a proxy of the kit's that says so - ``gPad``
    is false while no canvas exists? A container is not, however empty it is."""
    if value is None:
        return True
    return not _text(value) and not hasattr(value, "__len__") and not bool(value)


def _element(value: Any) -> str:
    """One element of a container, as cling prints it inside ``{ ... }``: text quoted, a
    number as it is - and a string class quotes the text it holds, not its address."""
    if _text(value):
        return _string(str(value))
    write = FORMATS.get(spelled_for(value) or "")
    if write is not None:
        return write(value)
    if _is_pair(value):
        return _pair(value, tight=True)  # cling's own ``{"a" , 1}`` for a pair in a container
    if _is_mapping(value):
        return _mapping(value)  # a map inside a container, as ``{ "a" => 1 }``
    if _is_sequence(value):
        return _sequence(value)  # a nested container, as ``{ { 1, 2 } }``
    return "nullptr" if _null(value) else _address(value)


def _is_pair(value: Any) -> bool:
    """A ``std::pair``, whose ``first`` and ``second`` cling prints in a brace."""
    return hasattr(value, "first") and hasattr(value, "second")


def _pair(value: Any, tight: bool = False) -> str:
    """A pair as cling prints it: ``{ 1, 2 }`` on its own, and ``{"a" , 1}`` as an element
    of a container - where the space before the comma is cling's own, not a typo."""
    first, second = _element(value.first), _element(value.second)
    return f"{{{first} , {second}}}" if tight else f"{{ {first}, {second} }}"


def _is_mapping(value: Any) -> bool:
    """A map, as ``std::map`` is: ``items`` and a length, and printed with ``=>``."""
    return hasattr(value, "items") and hasattr(value, "__len__")


def _is_sequence(value: Any) -> bool:
    """A container that holds its elements in order, printed with commas."""
    return hasattr(value, "__len__") and hasattr(value, "__iter__")


def _histogram(value: Any) -> str:
    return f"Name: {value.GetName()} Title: {value.GetTitle()} NbinsX: {value.GetNbinsX()}"


def _named(value: Any) -> str:
    return f"Name: {value.GetName()} Title: {value.GetTitle()}"


def _braced(items: list[str]) -> str:
    return "{ " + ", ".join(items) + " }" if items else "{}"


def _mapping(value: Any) -> str:
    return _braced([f"{_element(key)} => {_element(item)}" for key, item in value.items()])


def _sequence(value: Any) -> str:
    return _braced([_element(item) for item in value])


def _printers() -> list[tuple[Callable[[Any], bool], Callable[[Any], str]]]:
    """Each kind of object cling's ``printValue`` knows, in the order it asks, with what
    it says of one: strings, ROOT's histograms and named objects, then containers."""
    from ... import pyroot

    return [
        (lambda value: isinstance(value, str), _string),
        (lambda value: isinstance(value, pyroot.TString), _tstring),
        # The kit's ``std::string`` is its own class, not a ``str``: it is text all the same.
        (lambda value: _text(value), lambda value: _string(str(value))),
        (lambda value: isinstance(value, pyroot.TH1), _histogram),
        (lambda value: isinstance(value, pyroot.TObject), _named),
        (lambda value: _is_pair(value), _pair),
        (lambda value: _is_mapping(value), _mapping),
        (lambda value: _is_sequence(value), _sequence),
    ]


def _text_array(spelled: str) -> bool:
    """Is this the type of a ``char`` array - ``char[4]``, ``const char[5]`` - printed as text?"""
    return spelled.replace("const ", "").startswith("char[") and spelled.endswith("]")


def _stream_of(spelled: str) -> str | None:
    """The stream class a spelling names - ``ostream``, ``std::ostream``, the basic one - or
    ``None``: cling prints the class the typedef stands for, as a reference."""
    bare = spelled.replace("const ", "").rstrip("*& ").strip()
    short = bare.removeprefix("std::").split("<")[0].strip()
    if short == "ostream":
        return STREAMS["ostream"]
    if short == "istream":
        return STREAMS["istream"]
    if short in ("basic_ostream", "basic_istream"):
        return bare
    return None


def _object(value: Any) -> str:
    """What cling's ``printValue`` says of an object: ROOT's, a container's, or its address."""
    for applies, write in _printers():
        if applies(value):
            return write(value)
    return "@" + _address(value)


def spelled_for(value: Any) -> str | None:
    """The type cling would name for a value whose type the translator does not know."""
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return "bool"
    if isinstance(value, numbers.Integral):
        return "int"
    if isinstance(value, numbers.Real):
        return "double"
    if isinstance(value, str):
        return "const char *"
    if type(value).__name__ == "TString":
        return "TString"
    if type(value).__name__ in STREAMS:
        return STREAMS[type(value).__name__]
    return f"{type(value).__name__} *"


def shown(value: Any, spelled: str | None, lvalue: bool = False) -> str | None:
    """The line cling prints for ``value`` of the type ``spelled`` (``None``: unknown).

    An object held by value is printed as a reference to it when the
    expression named one - ``h``, ``*p`` - as cling does; nothing is printed
    for a ``void`` call, which is a value of no known type that is ``None``.
    """
    spelled = spelled or spelled_for(value)
    if spelled is not None and "iterator" in spelled and not hasattr(value, "__deref__"):
        # ``*it``: the translator dereferences the iterator it keeps as the element itself, so
        # what there is to print is the element - whose own type heads the line, as cling's does.
        spelled = spelled_for(value) or spelled
    if spelled is None or spelled == "void":
        return None
    return f"({_reference(spelled, value, lvalue)}) {_written(spelled, value, lvalue)}"


def _reference(spelled: str, value: Any, lvalue: bool) -> str:
    """The type cling heads the line with: a stream is always a reference to its class - an
    insertion hands one back - and an object named by an expression is one too."""
    if _stream_of(spelled) is not None:
        return f"{_stream_of(spelled)} &"
    if spelled.endswith("*") or spelled.endswith("]") or spelled.endswith("&"):
        return spelled  # a pointer to, an array of or a reference to ``T``: as it is
    # A number is a number when named - ``const`` and all - and an object is a *reference* to
    # it, as cling prints one.
    reference = " &" if lvalue and _unqualified(spelled) not in SCALARS else ""
    return f"{spelled}{reference}"


def _written(spelled: str, value: Any, lvalue: bool) -> str:
    """What cling says after the type: a pointer's address, text, the value, or an object."""
    value = _unwrapped(value)
    if _stream_of(spelled) is not None:
        return _object(value)
    if spelled.endswith("*"):
        return _pointer(value, spelled)
    if _text_array(spelled):
        return _string(value)
    write = FORMATS.get(_unqualified(spelled))
    if write is not None and not (lvalue and spelled in STRINGS):
        return write(value)
    return _object(value)
