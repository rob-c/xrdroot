"""``TBufferJSON``: an object as the JSON ROOT's own exporter writes it.

ROOT exports an object as the JSON its streamers describe it in - one member
per line, in streamer order, arrays of numbers as JSON arrays - and hands the
text to a program through ``TBufferJSON::ConvertToJSON``. A browser reads the
same text back through JSROOT, which is why it is compressed the way it is: a
hundred numbers that are mostly zero and run in tens become
``{"$arr":"Int32","len":100,"p":17,"v":7,"n":10}``, and a ``std::map`` asked
for with ``kMapAsObject`` becomes a JSON object.

This is that export, member for member and space for space, at each of ROOT's
four compact levels: the indented text ``kNoCompress`` writes, the unindented
and the single-line forms after it, and ``kNoSpaces``. A class's members come
from :data:`MEMBERS`, a table rather than a walk of the object, because ROOT
writes what the class's *streamer* writes - for a class with a hand-written
streamer, not every data member: ``TPolyMarker3D`` writes ``fN``, ``fP``,
``fOption`` and ``fName`` and never ``fLastPoint``. A class a macro declared
needs no table: the translator read its declaration, and
:func:`_declared` writes the members - its bases' first - in the order that
declaration gives them. A class of the table that the namespace has is read
back too, into that class's object, which is what ``ConvertFromJSONAny``
means by naming its ``_typename``. A histogram, a graph, a stack or a canvas with what is
drawn on it is told by :mod:`.told` from what the writer of ROOT files would be handed. A
canvas is told without the two lists of colours ROOT puts after what it draws when the session
has made many, as it is written to a file without them.

The numbers are :func:`_float_text`'s: whole values below ``1e15`` (a float)
or ``1e25`` (a double) written out digit by digit, and everything else from
``%.7g`` or ``%.15g`` with ROOT's own exponent - no ``+``, no zero padding -
and, below ``0.001``, as an exponent rather than the string of zeros it would
otherwise be. Each rule there was checked against ``TBufferText``'s
``ConvertDouble`` and ``ConvertFloat`` in the 6.40.04 oracle.

What it writes is what it can write *exactly*. Anything else is refused by
name, in a full sentence: a plausible-looking JSON that ROOT reads back as
something else is worse than an error.
"""

from __future__ import annotations

import base64
import json
import math
import re
from collections.abc import Callable, Container
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from ...cppstd.containers import (
    _Container,
    _Map,
    _MultiMap,
    _Pair,
    _Set,
    _split_arguments,
    cpp_name,
    element_type,
    std,
    string,
)
from ...cppstd.objects import CArray
from ...errors import UnsupportedFeatureError
from ..vectors import TArrayC, TArrayD, TArrayF, TArrayI, TArrayL, TArrayS
from .collections import TList, TMap, TSeqCollection
from .records import recorded
from .strings import TString
from .told import Packed, Told, told

__all__ = ["TBufferJSON"]

#: The shortest array ROOT compresses at all: below this the ``$arr`` object that says what
#: the numbers are would be larger than they are.
ARRAY_MIN = 6

#: How many times one value must repeat, in a row, for ROOT to write the value and a count.
RUN_MIN = 6

#: How many bytes of a base64 array's leading zeros ROOT drops before it is worth the ``o``
#: that says where they end, which costs more than the bytes it saves below this.
BYTES_MIN = 4

#: How many zeros in a row ROOT treats as a gap rather than as data: it writes the values on
#: either side as two stretches, the zeros between them nothing. Fewer are kept where they
#: are - inside a stretch, as the numbers it holds.
ZERO_MIN = 10

#: Below this a whole value is written out digit by digit, and above it the exponent form
#: is, since a ``Float_t`` (7 digits) or a ``Double_t`` (15) shows nothing more of it.
WHOLE = {7: 1e15, 15: 1e25}

#: The significant digits each ``$arr`` type keeps.
PRECISION = {name: (7 if np.dtype(kind).itemsize == 4 and np.dtype(kind).kind == "f" else 15)
             for name, kind in {"Int8": np.int8, "Uint8": np.uint8, "Int16": np.int16,
                                "Uint16": np.uint16, "Int32": np.int32, "Uint32": np.uint32,
                                "Int64": np.int64, "Uint64": np.uint64, "Float32": np.float32,
                                "Float64": np.float64, "Bool": np.bool_}.items()}  # fmt: skip

#: What JSON has no number for: infinity as a number too large to read back - JSROOT's own
#: trick, and its negative - and NaN as ``null``. With ``kStoreInfNaN`` ROOT names them
#: as strings instead, and a ``Float_t``'s with the ``f`` a C++ float literal carries.
SPECIAL = {
    "Float32": {"inf": "inff", "-inf": "-inff", "nan": "nanf"},
    "Float64": {"inf": "inf", "-inf": "-inf", "nan": "nan"},
}

#: The NumPy type each ``$arr`` type name stands for, and back.
DTYPES = {"Int8": np.dtype(np.int8), "Uint8": np.dtype(np.uint8),
          "Int16": np.dtype(np.int16), "Uint16": np.dtype(np.uint16),
          "Int32": np.dtype(np.int32), "Uint32": np.dtype(np.uint32),
          "Int64": np.dtype(np.int64), "Uint64": np.dtype(np.uint64),
          "Float32": np.dtype(np.float32), "Float64": np.dtype(np.float64),
          "Bool": np.dtype(np.bool_)}  # fmt: skip

#: The ``$arr`` type name of each array class ROOT writes as numbers. ``TArrayC`` is
#: missing because ROOT writes a ``char`` array as one JSON string.
ARRAY_NAMES = {TArrayS: "Int16", TArrayI: "Int32", TArrayL: "Int64",
               TArrayF: "Float32", TArrayD: "Float64"}  # fmt: skip

#: The class each ``$arr`` type name stands for, for reading one back.
ARRAY_TYPES = {name: kind for kind, name in ARRAY_NAMES.items()}

#: The same names for the NumPy arrays a drawn object keeps its numbers in.
NUMPY_NAMES = {kind: name for name, kind in DTYPES.items()}

#: The classes a macro names the way ROOT does, for reading JSON asked for by class.
ARRAY_CLASSES = {kind.__name__: kind for kind in (TArrayC, *ARRAY_NAMES)}


@dataclass(frozen=True)
class _Layout:
    """How one of ROOT's four compact levels lays the JSON out.

    ``member_comma`` is what stands between two members of an object - the newline the
    indented levels break the line with, the indent going after it - and ``item_comma``
    what stands between two numbers of an array, a space at every level but ``kNoSpaces``.
    """

    newline: bool
    indent: int
    colon: str
    member_comma: str
    item_comma: str


#: The four levels, the three flag levels above them ROOT counts in fives.
LAYOUTS = {
    0: _Layout(True, 2, " : ", ",\n", ", "),
    1: _Layout(True, 0, " : ", ",\n", ", "),
    2: _Layout(False, 0, " : ", ",", ", "),
    3: _Layout(False, 0, ":", ",", ","),
}


@dataclass(frozen=True)
class _Member:
    """One data member of a class this writes: its name, the C++ type it goes out as, and
    whether it is an array of them - with the lengths declared for it, which is what makes
    ``int fTest2[2][2]`` the nested arrays ROOT writes rather than one flat one."""

    name: str
    kind: Any
    array: bool = False
    dims: tuple[int | None, ...] = ()
    #: The C++ type the declaration spells, which is what a pointer to a container the
    #: constructor left empty is made of when JSON turns out to hold values for it.
    decl: str = ""
    #: Is it a ``std::array``, which is written as the array its template arguments declare?
    boxed: bool = False


#: Each class this writes, its members in the order ROOT's streamer writes them, with the
#: type each goes out as. ``TPolyMarker3D``'s ``fName`` comes after its own members because
#: ``TNamed`` is not its only base, and ``fLastPoint`` is absent because its hand-written
#: streamer never writes it.
MEMBERS: dict[str, tuple[_Member, ...]] = {
    "TObject": (_Member("fUniqueID", np.uint32), _Member("fBits", np.uint32)),
    "TNamed": (_Member("fUniqueID", np.uint32), _Member("fBits", np.uint32),
               _Member("fName", "string"), _Member("fTitle", "string")),
    "TObjString": (_Member("fUniqueID", np.uint32), _Member("fBits", np.uint32),
                   _Member("fString", "string")),
    "TPolyMarker3D": (_Member("fUniqueID", np.uint32), _Member("fBits", np.uint32),
                      _Member("fMarkerColor", np.int16), _Member("fMarkerStyle", np.int16),
                      _Member("fMarkerSize", np.float32), _Member("fN", np.int32),
                      _Member("fP", np.float32, True), _Member("fOption", "string"),
                      _Member("fName", "string")),
    "TPolyLine3D": (_Member("fUniqueID", np.uint32), _Member("fBits", np.uint32),
                    _Member("fLineColor", np.int16), _Member("fLineStyle", np.int16),
                    _Member("fLineWidth", np.int16), _Member("fN", np.int32),
                    _Member("fP", np.float32, True), _Member("fOption", "string")),
    "TBox": (_Member("fUniqueID", np.uint32), _Member("fBits", np.uint32),
             _Member("fLineColor", np.int16), _Member("fLineStyle", np.int16),
             _Member("fLineWidth", np.int16), _Member("fFillColor", np.int16),
             _Member("fFillStyle", np.int16), _Member("fX1", np.float64),
             _Member("fY1", np.float64), _Member("fX2", np.float64),
             _Member("fY2", np.float64)),
}

#: Where a core class keeps a member ROOT names otherwise: ``TObject``'s ``fUniqueID`` is
#: the object's ``_unique_id``, and a ``TObjString``'s one string is its ``fName``.
ATTRIBUTES = {"fUniqueID": "_unique_id", "fBits": "_bits", "fName": "_name",
              "fTitle": "_title", "fString": "_name"}  # fmt: skip

#: The bits a class's *own* constructor sets and the object here does not carry, so that the
#: JSON would describe one ROOT never makes: ``TPolyMarker3D`` calls ``SetBit(kCanDelete)``,
#: and ``PolyMarker.ref`` shows the marker's ``fBits`` as 1 for that bit.
CLASS_BITS = {"TPolyMarker3D": 1}

#: The value a class's constructor gives a member the object here leaves unset.
#: ``TPolyMarker3D``'s ``fName`` is its own ``TString`` member, not the ``TNamed`` name it
#: does not inherit, and its constructor names the marker after its class.
DEFAULTS = {("TPolyMarker3D", "fName"): "TPolyMarker3D"}

#: The ``$arr`` type name each scalar a C++ member can be declared as goes out as: a
#: ``char`` is an integer, since ROOT writes one character of a member as its code point,
#: which is why ``TJsonEx4``'s ``fChar`` is 67 and not ``"C"``.
SCALARS = {"bool": np.bool_, "char": np.int8, "signed char": np.int8,
           "unsigned char": np.uint8, "short": np.int16, "unsigned short": np.uint16,
           "int": np.int32, "unsigned int": np.uint32, "long": np.int64,
           "unsigned long": np.uint64, "long long": np.int64,
           "float": np.float32, "double": np.float64}  # fmt: skip

#: The members that hold text rather than a number, by the C++ type they are declared as and
#: whether they are an array of it: a ``std::string``, a ``char[N]`` ROOT writes as one JSON
#: string up to its first NUL, and the pointers to one, which ROOT writes as ``null`` where
#: there is nothing there.
TEXTS = {("std::string", False): "string", ("TString", False): "string",
         ("std::string", True): "strings", ("std::string*", True): "strptrs",
         ("TString", True): "tstrings", ("TString*", True): "tstrings",
         ("char", True): "chars", ("char*", False): "cstring",
         ("std::string*", False): "strptr"}  # fmt: skip

#: The C++ containers ROOT writes as the values they hold: a sequence as one JSON array of
#: them, a map as a ``$pair`` per entry, and a ``bitset`` as a boolean per bit. A member
#: declared as one of these is no scalar, so the table of scalar types says nothing of it.
CONTAINERS = ("std::vector", "std::list", "std::deque", "std::set", "std::multiset",
              "std::map", "std::multimap", "std::bitset")  # fmt: skip

#: The ``_Member.kind`` a container is written as, which is also what the reader looks at:
#: a sequence or map of values, one that names itself an object of its keys, or its bits.
CONTAINER_KINDS = ("container", "map_object", "bitset")

#: The ``_Member.kind`` a member of one of ROOT's own classes is written as - the object's
#: own JSON, member for member, since ROOT's streamer writes a member of a class type by
#: streaming it - and the kind its declaration makes an array of: ``TNamed fName[10]`` is
#: ten objects in one JSON array. A pointer to one that holds nothing is ``null``.
OBJECT_KINDS = ("object", "objects")


def _remainder(value: int, mod: int) -> int:
    """``value % mod`` with the sign of ``value``, as C's ``%`` has it."""
    return int(math.fmod(value, mod))


def _digit(compact: int, place: int) -> int:
    """The digit of the compact level at ``place`` - the units, the tens, the hundreds, the
    thousands - as ROOT's ``SetCompact`` reads it: C's division truncates towards zero, so
    a negative level has the digits round it rather than borrowing from them."""
    whole = abs(compact) // place
    return _remainder(whole if compact >= 0 else -whole, 10)


def _trimmed(text: str) -> str:
    """``text`` without the zeros a float's last places keep, and without a bare ``.``."""
    if "." not in text:
        return text
    return text.rstrip("0").rstrip(".")


def _special(value: float, name: str, stored: bool) -> str | None:
    """What a value JSON has no number for is written as, or ``None`` for one it has:
    ``2e308`` or ``"inf"``, ``null`` or ``"nan"``, as ``kStoreInfNaN`` asks."""
    if value != value:
        return '"' + SPECIAL[name]["nan"] + '"' if stored else "null"
    if value in (math.inf, -math.inf):
        sign = "-" if value < 0 else ""
        return '"' + SPECIAL[name][sign + "inf"] + '"' if stored else sign + "2e308"
    return None


def _exponent(value: float, digits: int) -> str:
    """``value`` as a mantissa and an exponent, with ROOT's exponent: no ``+``, no zeros."""
    mantissa, exponent = format(value, f".{digits - 1}e").split("e")
    return _trimmed(mantissa) + "e" + str(int(exponent))


def _float_text(value: float, name: str, stored: bool) -> str:
    """A ``Float32`` or a ``Float64`` as ROOT writes it, which is what JSROOT has always
    been handed: a whole value below :data:`WHOLE` digit by digit, and anything else from
    ``%.7g``/``%.15g`` - as an exponent when it is under ``0.001``, where the digits would
    be a string of zeros, and with the ``+`` and padding taken out of one ROOT does keep."""
    special = _special(value, name, stored)
    if special is not None:
        return special
    digits = PRECISION[name]
    if abs(value) < WHOLE[digits] and value == math.floor(value):
        return format(value, ".0f")
    if abs(value) < 1e-3:
        return _exponent(value, digits)
    text = format(value, f".{digits}g")
    return _exponent(value, digits) if "e" in text else _trimmed(text)


def _quoted(text: str) -> str:
    """A JSON string: what JavaScript's ``JSON.parse`` needs escaped, and the solidus with
    it, which ROOT escapes too."""
    return json.dumps(str(text)).replace("/", "\\/")


def _scalar(value: Any, name: str, stored: bool) -> str:
    """One value of ``$arr`` type ``name``, as ROOT writes that type."""
    kind = DTYPES[name]
    if kind.kind == "b":
        return "true" if value else "false"
    if kind.kind in "iu":
        return str(int(value))
    return _float_text(float(value), name, stored)


def _nothing_at(member: _Member, value: Any, depth: int) -> bool:
    """Is there no string at the pointer ``member`` is: ``None`` for a pointer here, or - a
    ``char*`` written on its own, which ``depth`` below zero is - the empty text.

    ROOT writes a null ``char*`` as ``""`` inside an object, since the empty string is what
    it streams one as, and only a member written on its own from the pointer itself is
    ``null``: a class holding ``const char* fNull{nullptr}`` and ``const char* fEmpty{""}``
    writes ``""`` for both whole and ``null`` and ``""`` for the two members. The
    translation keeps a null ``char*`` as that same empty text - ``cstr(None)`` - so at that
    depth a ``char*`` with nothing in it is the pointer with nothing at it, and a ``char*``
    that really points at ``""`` is the one case this cannot tell apart from a null one.
    """
    return not value if depth < 0 and member.kind == "cstring" else value is None


def _pointer_bits(bits: Any) -> int:
    """The bits of a ``TObject`` ROOT writes: its status word without the heap's two, which
    say where the object is rather than what it is."""
    return int(bits) & 0x00FFFFFF


def _classname(obj: Any) -> str:
    """The ROOT class an object is, by the name its JSON gives it: the object's own where it
    has one, and otherwise what the translation declared it as."""
    named = getattr(obj, "ClassName", None)
    given = str(named()) if callable(named) else str(getattr(obj, "classname", ""))
    return given or (_declared(obj) or ("",))[0]


def _declared(obj: Any) -> tuple[str, tuple[_Member, ...]] | None:
    """The members the translation declared for the class of ``obj``, with that class's name,
    or ``None`` for an object whose class the translation did not declare.

    A class a macro defined is written the way its own declaration says, so its members do
    not have to be listed here: ``_cxx_layout_`` is what the translator read off its base and
    member declarations. A member this cannot write refuses the whole object by name, since a
    member left out is a JSON that says the object holds less than it does.
    """
    return _layout(type(obj))


#: What :func:`_layout` found for a class, by the class: its name and members, or ``None``
#: for a class the translation did not declare.
_DECLARED: dict[type[Any], tuple[str, tuple[_Member, ...]] | None] = {}


def _layout(cls: type[Any]) -> tuple[str, tuple[_Member, ...]] | None:
    """``cls``'s members in the order its streamer writes them - its bases' first, then its
    own - looked at once and kept."""
    if cls not in _DECLARED:
        _DECLARED[cls] = _read_layout(cls)
    return _DECLARED[cls]


def _read_layout(cls: type[Any]) -> tuple[str, tuple[_Member, ...]] | None:
    """The members ``_cxx_layout_`` declares for ``cls``, or ``None`` for a class the
    translation did not declare."""
    layout = getattr(cls, "_cxx_layout_", None)
    if not (isinstance(layout, tuple) and len(layout) == 3):
        return None
    name, bases, writable = layout
    made = tuple(member for base in bases for member in _base_members(cls, str(base)))
    made += tuple(_unboxed_member(str(name), entry) for entry in writable)
    return str(name), made


def _base_members(cls: type[Any], name: str) -> tuple[_Member, ...]:
    """The members of ``cls``'s base class ``name``, whose streamer writes them before the
    object's own: a member of a base ROOT's streamer never writes - ``TObject``'s - is left
    out of the layout, and out of the JSON.

    A class derived from a container inherits no members of its own: ROOT writes the values
    it was made holding under ``fVector``, named after the kind of container it is."""
    for kind in cls.__mro__:
        layout = getattr(kind, "_cxx_layout_", None)
        if isinstance(layout, tuple) and layout[0] == name:
            found = _layout(kind)
            return found[1] if found else ()
    if name.startswith("std::vector"):
        return (_Member("fVector", "container", False, ()),)
    return ()


def _writable(obj: Any) -> tuple[_Member, ...]:
    """The members ``obj`` is written as: the ones its table gives it, or the ones its own
    declaration does."""
    found = MEMBERS.get(_classname(obj))
    if found is not None:
        return found
    return (_declared(obj) or ("", ()))[1]


#: What a member's declaration comment says about how many values it holds: ROOT's
#: ``// [fSize]``, which its streamer reads as "as many as ``fSize`` says" for a pointer.
#: The comment is kept as the declaration spells it, so one leading ``/`` of ``///`` is gone.
LENGTH = re.compile(r"\[\s*\w+\s*\]")


def _unboxed_member(classname: str, entry: tuple[str, str, str, tuple[int, ...]]) -> _Member:
    """One member of a declared class, a ``std::array`` as the plain array it is written as."""
    name, kind, comment, dims = entry
    if dims or not kind.startswith("std::array<"):
        return _declared_member(classname, entry)
    kind, dims = _unboxed_type(kind)
    return replace(_declared_member(classname, (name, kind, comment, dims)), boxed=True)


def _declared_member(classname: str, entry: tuple[str, str, str, tuple[int, ...]]) -> _Member:
    """One member of a declared class, as the type it goes out as: a scalar, a piece of text,
    or the refusal that names the member and what it is declared as.

    A pointer whose comment declares its length - ``bool *fBool; // [fSize]`` - is the
    array that length says, which is how ROOT's streamer reads it: a dynamic array written
    as the numbers it holds, not as an address.
    """
    name, kind, comment = entry[0], entry[1], entry[2]
    dims: tuple[int | None, ...] = entry[3]
    style = _length_style(kind, comment)
    if style is not None:  # the length is the comment's: written from what it points at
        return _Member(name, style, bool(dims), dims, kind.rstrip("* ").strip())
    if not dims and kind.endswith("*") and LENGTH.search(comment or ""):
        kind, dims = kind.rstrip("*").strip(), (None,)
    of = f"an array of {kind}" if dims else f"a {kind}"
    style = _member_style(kind, comment, dims)
    if style is not None:
        return _Member(name, style, bool(dims), dims, kind)
    raise UnsupportedFeatureError(
        f"TBufferJSON::ConvertToJSON does not yet write {classname}::{name}, which is "
        f"declared as {of}. It writes the members a class declares of a number type "
        f"({', '.join(SCALARS)}), of text (std::string, TString, char[N], char*), of a "
        f"container, and of the classes in its table ({', '.join(sorted(MEMBERS))}); any "
        "other member type needs a writer of its own first"
    )


def _unboxed_type(kind: str) -> tuple[str, tuple[int, ...]]:
    """What a ``std::array`` holds and its lengths, the outermost first: ROOT's streamer takes
    ``std::array<std::array<int,3>,2>`` for the ``int[2][3]`` it lies in memory as."""
    dims: tuple[int, ...] = ()
    while kind.startswith("std::array<") and kind.endswith(">"):
        kind, length = _split_arguments(kind[len("std::array<") : -1])
        kind, dims = kind.strip(), (*dims, int(length))
    return kind, dims


def _unboxed(value: Any, depth: int) -> Any:
    """A ``std::array`` nested ``depth`` deep as the lists a plain array is held in."""
    return [_unboxed(each, depth - 1) for each in value] if depth else value


def _boxed(held: Any, value: Any, depth: int) -> None:
    """The elements of a ``std::array`` nested ``depth`` deep given the ones read for it."""
    for at, each in enumerate(value):
        if depth > 1:
            _boxed(held[at], each, depth - 1)
        else:
            held[at] = each


def _length_style(kind: str, comment: str) -> Any:
    """How a pointer whose declaration comment gives its length is written, when its type is
    no number and no container: the text it points at, or ``nested`` for anything else.

    ROOT's streamer reads ``//[fCnt]`` as "as many as fCnt says", so such a pointer is the
    array the comment declares rather than an address. A text goes out flat, but an object or
    a ``TArray`` - and a pointer to a pointer, which is an array of arrays - is written at the
    depth the object holds it at, which is the one thing the declaration cannot say."""
    if not (kind.endswith("*") and LENGTH.search(comment or "")):
        return None
    bare = kind.rstrip("*").strip()
    if bare in SCALARS or bare.startswith(CONTAINERS):
        return None
    return TEXTS.get((bare, True)) or "nested"


def _member_style(kind: str, comment: str, dims: tuple[int | None, ...]) -> Any:
    """What a declared member of type ``kind`` is written as: the container it holds, one of
    ROOT's own classes, the text it is, or the ``$arr`` type of the number - and ``None`` for
    a type this writer has nothing for."""
    return (
        _container_style(kind, comment)
        or _object_style(kind, dims)
        or TEXTS.get((kind, bool(dims)))
        or SCALARS.get(kind)
    )


def _container_style(kind: str, comment: str) -> str | None:
    """How ROOT writes a member declared as ``kind``: a sequence or map of the values it
    holds, one JSON object of its keys where its declaration's comment says
    ``/ JSON_object``, or a boolean per bit; ``None`` for anything but a container."""
    bare = kind.rstrip("*").strip()
    if not bare.startswith(CONTAINERS):
        return None
    if bare.startswith("std::bitset"):
        return "bitset"
    return "map_object" if "JSON_object" in (comment or "") else "container"


def _object_style(kind: str, dims: tuple[int | None, ...]) -> str | None:
    """How ROOT writes a member declared as a class type - ``TNamed fName``, ``TJsonEx1
    fObj1``, or a pointer to one - or as an array of that class: the object's own JSON, and
    one object per element where the declaration makes it an array. ``None`` for any other
    type.

    A class is only written this way when it is one this can write whole - in :data:`MEMBERS`,
    or declared by the translation, which knows its members from the declaration. A class
    whose members this cannot write is refused by name rather than written short, since ROOT
    writes a member of a class type by streaming it.
    """
    if not _writes_object(kind.rstrip("* ").strip()):
        return None
    return "objects" if dims else "object"


def _writes_object(name: str) -> bool:
    """Can the whole of a ``name`` be written: is it one of the classes in :data:`MEMBERS`, one
    the translation declared, or a collection ROOT writes as the objects it holds? A member
    of such a class is written as the object it is, which is how ``TJsonEx5``'s
    ``TJsonEx1 fObj1`` gets the JSON of its own members and ``TJsonEx14``'s ``TObjArray
    fObjArray`` the name and the objects a ``TObjArray`` is written as."""
    if name in MEMBERS:
        return True
    from .declared import find_class

    return find_class(name) is not None or _namespace_class(name) is not None


def _held(obj: Any, member: _Member) -> Any:
    """The value of ``member`` in ``obj``: one of the members a drawn object keeps by name,
    where ``fBits`` carries the heap's bits too, or the attribute a core class keeps it in.

    A member the object leaves empty takes the value its class's constructor gives it, and
    the bits its class's constructor sets are added to the object's own, since what ROOT
    writes is the object its constructor made rather than the one here."""
    classname = _classname(obj)
    value = _recorded(obj, member)
    if value is None and member.name == "fVector" and _inherits_container(obj, member):
        value = obj
    default = DEFAULTS.get((classname, member.name))
    if default is not None and not (isinstance(value, str) and value):
        value = default
    if member.name == "fBits":
        return _pointer_bits(value or 0) | CLASS_BITS.get(classname, 0)
    return value


def _recorded(obj: Any, member: _Member) -> Any:
    """The value ``obj`` keeps for ``member``: by name where it holds its members in a dict,
    as a drawn object does, else the attribute its declaration names, and last the one a core
    class keeps it in."""
    found = getattr(obj, "members", None)
    declared = getattr(type(obj), "_cxx_layout_", None)
    if isinstance(found, dict):
        value: Any = found.get(member.name)
    elif isinstance(declared, tuple):
        value = getattr(obj, member.name, None)
    else:
        value = None
    if value is None:
        value = getattr(obj, ATTRIBUTES.get(member.name, "_" + member.name), None)
    return value


def _inherits_container(obj: Any, member: _Member) -> bool:
    """Is ``member`` the synthetic one ROOT writes for a container the class inherits?
    ``TJsonEx8 : std::vector<int>`` has no member of its own holding the base's values - the
    object is the vector - and ROOT writes them as ``fVector``, named after the base's kind."""
    if member.name != "fVector" or member.kind not in CONTAINER_KINDS:
        return False
    layout = getattr(type(obj), "_cxx_layout_", None)
    bases = layout[1] if isinstance(layout, tuple) and len(layout) == 3 else ()
    return any(str(base).startswith("std::vector") for base in bases)


def _content(values: list[Any]) -> tuple[int, int]:
    """Where the first and the last value there is are: the array without its zero ends."""
    first, last = 0, len(values) - 1
    while first <= last and not values[first]:
        first += 1
    while last >= first and not values[last]:
        last -= 1
    return first, last


def _run(values: list[Any], at: int, last: int) -> int:
    """How many times the value at ``at`` repeats, up to ``last``."""
    count = 1
    while at + count <= last and values[at + count] == values[at]:
        count += 1
    return count


def _breaker(values: list[Any], at: int, last: int) -> int:
    """How many values the run at ``at`` covers when ROOT writes it as one value and a count,
    and 0 otherwise: ``RUN_MIN`` of one value, and ``ZERO_MIN`` zeros - which are written as
    nothing at all rather than counted, an array's zeros being what it does not hold."""
    count = _run(values, at, last)
    return count if count >= (ZERO_MIN if not values[at] else RUN_MIN) else 0


def _stretch(values: list[Any], at: int, last: int) -> int:
    """Where the values from ``at`` stop being worth writing one by one: at the run ROOT
    would write as a count, or at the last value there is."""
    while at <= last and not _breaker(values, at, last):
        at += 1
    return at


def _pieces(values: list[Any], same: bool) -> list[tuple[int | None, list[Any], int | None]]:
    """The stretches ROOT keeps of an array: each one's position - ``None`` for one that
    follows the stretch before it - the value or values it holds, and how many times a
    single value repeats.

    Zeros at either end are dropped, so the first position is where the first value there
    is; the zeros that start a stretch are dropped the same way, which is why a zero inside
    a stretch is kept while a gap of ten moves the next stretch along.
    """
    _, last = _content(values)
    pieces: list[tuple[int | None, list[Any], int | None]] = []
    at = follows = 0
    while True:
        at = _skipped(values, at, last)
        if at > last:
            return pieces
        stop, count = _at(values, at, last, same)
        held = values[at:at + 1] if count else values[at:stop]
        pieces.append((at if at != follows else None, held, count or None))
        at = follows = stop


def _skipped(values: list[Any], at: int, last: int) -> int:
    """Where the next value there is: a stretch never starts with the zeros that mean an
    array holds nothing there."""
    while at <= last and not values[at]:
        at += 1
    return at


def _at(values: list[Any], at: int, last: int, same: bool) -> tuple[int, int]:
    """Where the stretch starting at ``at`` ends, and how many times one value repeats in it
    - its own length, where it is the run ROOT writes as one value and a count."""
    count = _breaker(values, at, last) if same else 0
    if count:
        return at + count, count
    return (_stretch(values, at, last) if same else last + 1), 0


def _chunk(suffix: str, position: int | None, held: list[str], count: int | None,
           comma: str) -> list[str]:  # fmt: skip
    """One stretch of a compressed array: where it starts, the value or values it holds, and
    how many times the one value repeats."""
    pairs = [] if position is None else [f'"p{suffix}":{position}']
    pairs.append(f'"v{suffix}":' + (held[0] if len(held) == 1 else "[" + comma.join(held) + "]"))
    if count is not None:
        pairs.append(f'"n{suffix}":{count}')
    return pairs


def _nested_dimensions(dims: tuple[int | None, ...]) -> bool:
    """Do ``dims`` describe an array of arrays: more than one length, each a number the
    declaration fixed, and so nested JSON arrays rather than one flat one."""
    return len(dims) > 1 and all(isinstance(dim, int) for dim in dims)


def _flatten(value: Any) -> list[Any]:
    """A member's value as one flat list, however deeply the object nests it: a declared
    ``TJsonEx6::fSafePtr33[3][3]`` arrives as lists of lists, and :func:`_nest` cuts the flat
    run into the rows the declaration gives it."""
    if isinstance(value, (list, tuple)):
        return [item for each in value for item in _flatten(each)]
    return [value]


def _nest(values: list[Any], dims: tuple[int | None, ...],
          leaf: Callable[[list[Any]], Any]) -> Any:  # fmt: skip
    """``values``, a flat array, as the nested lists ``dims`` describe, each group of the
    innermost length written by ``leaf`` - a ``char[N]`` row as one JSON string."""
    if len(dims) == 1:
        return leaf(values)
    step = int(np.prod(dims[1:]))
    return [_nest(values[at : at + step], dims[1:], leaf) for at in range(0, len(values), step)]


def _text_tree(value: Any, comma: str) -> str:
    """The strings of a ``TString`` array as the JSON ROOT writes them, at whatever depth the
    object holds them: ``null`` for a pointer with nothing there, and one array per level."""
    if isinstance(value, (list, tuple)):
        return "[" + comma.join(_text_tree(each, comma) for each in value) + "]"
    return "null" if value is None else _quoted(str(value))


def _list_text(nested: Any, comma: str) -> str:
    """Nested JSON arrays of text, which ``leaf`` has already written as JSON."""
    if isinstance(nested, str):
        return nested
    return "[" + comma.join(_list_text(each, comma) for each in nested) + "]"


def _char_codes(value: Any) -> list[int]:
    """The code points of a ``char`` member's characters, however the class holds them: a
    Python ``str``, the buffer of an array, or the strings of a ``char[N][M]``'s rows."""
    if isinstance(value, str):
        return [ord(char) for char in value]
    if isinstance(value, list):
        return [code for each in value for code in _char_codes(each)]
    return [int(code) for code in np.asarray(value, dtype=np.int8).ravel()]


def _char_rows(value: Any, dims: tuple[int | None, ...]) -> Any:
    """The codes a ``char`` member holds, cut into the rows the declaration gives it: one
    list of codes per innermost length, nested as deeply as the declaration is.

    ROOT writes a ``char[N][M]`` as one JSON string per row - ``TJsonEx2``'s ``fChar`` is
    ``[["0123", "1234", "2345"], ...]`` - so the rows are cut here from the object's own
    nesting rather than from one flattened run of codes: a row that ends in a NUL is shorter
    than the one beside it, and flattening the two first would shift every row after it.
    """
    if len(dims) > 1 and not isinstance(value, str):
        return [_char_rows(each, dims[1:]) for each in value]
    return _nest(_char_codes(value), dims, lambda row: row)


def _char_strings(rows: Any, depth: int) -> Any:
    """One JSON string per row of a ``char[N][M]``, at the depth the declaration nests them:
    the characters up to the row's first NUL."""
    if depth:
        return [_char_strings(each, depth - 1) for each in rows]
    return [_quoted("".join(chr(code) for code in row).split("\0")[0]) for row in rows]


def _flat_numbers(value: Any) -> list[Any]:
    """The numbers a JSON array holds, nested as deeply as ROOT wrote it."""
    if isinstance(value, list):
        return [number for each in value for number in _flat_numbers(each)]
    return [value]


class _Writer:
    """One export: the JSON for an object, its members and their arrays, laid out as the
    compact level asks and compressed the way JSROOT reads."""

    def __init__(self, compact: int, bare: Container[str] = ()) -> None:
        #: The units digit: the four layouts, and the three flag levels counted above them,
        #: which leave it their remainder - ``kMapAsObject`` is 5, so it is 0 again, and 8
        #: and 9 are ``kNoSpaces``.
        level = _digit(compact, 1)
        self._layout = LAYOUTS[max(0, min(_remainder(level, 5), 3))]
        #: ``kZeroSuppression`` (1), ``kSameSuppression`` (2) or ``kBase64`` (3), as tens.
        self._compress = _digit(compact, 10)
        self._map_as_object = level >= 5
        self._skip_typename = _digit(compact, 100) == 1
        self._store_inf = _digit(compact, 1000) == 1
        #: The classes whose names are left out at every level.
        self._bare = bare
        #: What tells the members of an object the writer of files describes.
        self._teller = told()
        #: How many objects have been written whole, which is what a ``$ref`` counts: ROOT
        #: writes an object that another member or element already holds as ``{"$ref":N}``,
        #: the N-th object of the export, so a graph of pointers is one tree in the JSON.
        self._written: dict[int, int] = {}

    # -- what to write ----------------------------------------------------------------

    def text(self, obj: Any) -> str:
        return self._value(obj, 0)

    def member(self, obj: Any, name: str) -> str:
        """The JSON of one member of ``obj``, which is what ``ToJSON(obj, level, member)``
        writes in place of the whole object - at the depth the object itself is at, which is
        why the member is written as though it were a member of an object one level out.

        A member that is an array or a map is ``<not supported>``: ROOT writes a member on
        its own only as the one value it is, and ``Objects.ref`` has that text for
        ``ToJSON(&ex6, 0, "fObj1")``, whose member is an array of objects."""
        members = _writable(obj)
        for member in members:
            if member.name == name:
                if member.kind in ("objects", "container", "map_object"):
                    return "<not supported>"  # ROOT writes no array or map as one member
                return self._member(member, obj, -1)
        raise UnsupportedFeatureError(
            f"{_classname(obj) or type(obj).__name__} has no member {name!r} for "
            "TBufferJSON to write on its own; it writes a whole object of a class whose "
            "members it knows, and one of them where the name is one of "
            + (
                ", ".join(member.name for member in members)
                or "the members of a class in its table"
            )
        )

    def _value(self, obj: Any, depth: int, by_value: bool = False) -> str:
        """``obj`` as JSON: a number, a string, an array, a map, or an object - ``by_value``
        for one a container or a member holds by value rather than through a pointer."""
        for kind, write in WRITERS:
            if isinstance(obj, kind):
                return write(self, obj, depth)
        if isinstance(obj, TSeqCollection):
            return self._collection(obj, depth)
        if isinstance(obj, TMap):
            return self._map_collection(obj, depth)
        if _writable(obj) or _declared(obj):
            # A class of its own: one that derives from a container, or has no members at all.
            return self._object(obj, depth, by_value)
        if isinstance(obj, _Container):
            return self._nested_container(obj, depth)
        return self._described(obj, depth)

    def _described(self, obj: Any, depth: int) -> str:
        """What no table here has, by the description the writer of files has of its class."""
        kept = recorded(obj)
        if kept is not obj:
            return self._value(self._teller(kept), depth)
        raise UnsupportedFeatureError(
            "TBufferJSON::ConvertToJSON does not yet write the JSON of a "
            f"{_classname(obj) or type(obj).__name__}: it writes numbers and strings, the "
            f"TArrays ({', '.join(sorted(ARRAY_CLASSES))}), a std::map with the pairs it "
            "holds, a collection's objects, and the classes whose members are in its table "
            f"({', '.join(sorted(MEMBERS))}). Writing another one means adding its "
            "members there, in the order its streamer writes them"
        )

    # -- the leaves -------------------------------------------------------------------

    def _null(self, obj: Any, depth: int) -> str:
        return "null"

    def _boolean(self, obj: Any, depth: int) -> str:
        return "true" if obj else "false"

    def _integer(self, obj: Any, depth: int) -> str:
        return str(int(obj))

    def _float(self, obj: Any, depth: int) -> str:
        return _float_text(float(obj), "Float64", self._store_inf)

    def _string(self, obj: Any, depth: int) -> str:
        return _quoted(obj)

    def _text_array(self, obj: TArrayC, depth: int) -> str:
        """``TArrayC``: ROOT writes the characters themselves, as one JSON string."""
        return _quoted("".join(chr(int(value) & 0xFF) for value in obj))

    # -- objects ----------------------------------------------------------------------

    def _object(self, obj: Any, depth: int, by_value: bool = False) -> str:
        """``obj`` as a JSON object, numbered in the table a ``{"$ref":N}`` counts off.

        ``by_value`` is a member or an element ROOT streams in place rather than through a
        pointer: a pointer is one object and goes out as a reference to the one written
        before, but a value is a copy of the object wherever it is written, so it is written
        whole every time - and numbered, since the numbers count every object in the export."""
        repeated = None if by_value else self._written.get(id(obj))
        if repeated is not None:
            return '{"$ref":' + str(repeated) + "}"
        if depth:  # the object the export is of is no entry of the table ROOT numbers
            self._written[id(obj)] = len(self._written) + 1
        members = [self._pair(member, obj, depth) for member in _writable(obj)]
        return self._braced(self._typed(members, _classname(obj), self._layout.colon), depth)

    def _told(self, obj: Told, depth: int) -> str:
        """An object whose members came with it, numbered as any other object is."""
        if id(obj) in self._written:
            return '{"$ref":' + str(self._written[id(obj)]) + "}"
        if depth:
            self._written[id(obj)] = len(self._written) + 1
        members = [_quoted(name) + self._layout.colon + self._told_member(value, depth + 1)
                   for name, value in obj.members.items()]  # fmt: skip
        return self._braced(self._typed(members, obj.classname, self._layout.colon), depth)

    def _told_member(self, value: Any, depth: int) -> str:
        """What one of those members holds: a number of its own type, a list, or any value."""
        if isinstance(value, np.generic):
            return _scalar(value, NUMPY_NAMES[value.dtype], self._store_inf)
        if isinstance(value, list):
            held = [self._told_member(one, depth) for one in value]
            return "[" + self._layout.item_comma.join(held) + "]"
        return self._value(value, depth)

    def _packed(self, obj: Packed, depth: int) -> str:
        """Bytes a page is sent as base64 at every level."""
        return self._base64(obj.values, "Uint8")

    def _collection(self, obj: TSeqCollection, depth: int) -> str:
        """A collection - a ``TList``, a ``TClonesArray`` - as ROOT writes one: the objects
        it holds as one JSON array, after the name it holds them under, which is what its
        reader makes the collection for.

        A ``TList`` keeps its objects in links, and ROOT writes one ``opt`` entry per link
        beside the objects - ``null`` for a link added without an option. The objects here
        are the ones added, and a collection of this kit keeps no option to write, so every
        entry is ``null``: a list whose links carry an option is what the object cannot hold
        and :func:`_rebuilt_collection` refuses to read one of."""
        held = [self._value(each, depth + 1) for each in obj]
        colon = self._layout.colon
        comma = self._layout.item_comma
        members = [_quoted("name") + colon + _quoted(str(obj.GetName())),
                   _quoted("arr") + colon + "[" + comma.join(held) + "]"]
        if isinstance(obj, TList):
            options = ["null"] * len(held)
            members.append(_quoted("opt") + colon + "[" + comma.join(options) + "]")
        return self._braced(self._typed(members, _classname(obj), colon), depth)

    def _map_collection(self, obj: TMap, depth: int) -> str:
        """A ``TMap``: the name it holds its pairs under and the pairs themselves, which is
        what :func:`_rebuilt_map_pairs` reads back into a map of the pairs the JSON holds.

        ROOT writes the pairs of a map as a collection, not as the pairs of a ``std::map``:
        ``TMap`` shares its ``arr`` with ``TList``, and each entry of it is a ``$pair`` in a
        layout of its own - see :meth:`_held_pair`."""
        held = [self._held_pair(pair.Key(), pair.Value(), depth) for pair in obj]
        colon = self._layout.colon
        members = [_quoted("name") + colon + _quoted(str(obj.GetName())),
                   _quoted("arr") + colon + "[" + self._layout.item_comma.join(held) + "]"]
        return self._braced(self._typed(members, _classname(obj), colon), depth)

    def _held_pair(self, key: Any, value: Any, depth: int) -> str:
        """One pair of a ``TMap``, as ROOT writes it inside the ``arr`` of one: over three
        lines whose indentation is the depth of the array that holds them - one step out
        from what :meth:`_braced` gives an object at that depth, since ROOT's writer opens
        the pair on the line the array does - and with a space after each comma, which a
        ``std::map``'s ``$pair`` does not have. A pair keeps its ``TPair`` name at every
        level, even the one that skips the type of everything else."""
        colon = self._layout.colon
        members = ['"$pair"' + colon + _quoted("TPair"),
                   '"first"' + colon + self._value(key, depth + 1),
                   '"second"' + colon + self._value(value, depth + 1)]
        if not self._layout.newline:
            return "{" + (self._layout.item_comma).join(members) + "}"
        pad = " " * (self._layout.indent * (depth + 1))
        sep = self._layout.item_comma + "\n" + pad
        return "{\n" + pad + sep.join(members) + "\n" + pad + "}"

    def _typed(self, written: list[str], classname: str, colon: str) -> list[str]:
        """``written`` with the ``_typename`` ROOT puts in front of it, unless the level
        says to skip the type information."""
        if self._skip_typename or classname in self._bare:
            return written
        return [_quoted("_typename") + colon + _quoted(classname), *written]

    def _pair(self, member: _Member, obj: Any, depth: int) -> str:
        return _quoted(member.name) + self._layout.colon + self._member(member, obj, depth)

    def _member(self, member: _Member, obj: Any, depth: int) -> str:
        value = _held(obj, member)
        if member.boxed:
            value = _unboxed(value, len(member.dims))
        if isinstance(member.kind, str):
            return self._text_member(member, value, depth)
        return self._number_member(member, value, depth)

    def _text_member(self, member: _Member, value: Any, depth: int) -> str:
        """A member that is not a number: text, an array of text, or a container."""
        if member.kind == "chars":
            return self._char_text(value, member)
        if member.kind == "nested":
            return self._trees(value, depth)
        if member.kind in ("strings", "strptrs", "tstrings"):
            return self._texts(member, value, depth)
        if member.kind in OBJECT_KINDS:
            return self._objects(member, value, depth)
        if member.kind in CONTAINER_KINDS:
            return self._containers(member, value, depth)
        if member.kind in ("cstring", "strptr"):
            return "null" if _nothing_at(member, value, depth) else _quoted(value)
        return _quoted("" if value is None else value)

    def _number_member(self, member: _Member, value: Any, depth: int) -> str:
        """A member of a number type: one number, or the array its declaration shapes."""
        name = NUMPY_NAMES[np.dtype(member.kind)]
        if not member.array:
            return _scalar(0 if value is None else value, name, self._store_inf)
        held = np.asarray([] if value is None else value, dtype=member.kind)
        if _nested_dimensions(member.dims):
            rows = _nest(held.ravel().tolist(), member.dims,
                         lambda group: self._items(group, name))  # fmt: skip
            return _list_text(rows, self._layout.item_comma)
        return self._array(held, name, depth)

    def _char_text(self, value: Any, member: _Member) -> str:
        """A ``char`` array of a declared class: one JSON string up to its first NUL, or - a
        ``char[N][M]``, which ROOT writes as a string per row - the arrays of them."""
        if not _nested_dimensions(member.dims):
            return _quoted("".join(chr(code) for code in _char_codes(value)).split("\0")[0])
        rows = _char_strings(_char_rows(value, member.dims), len(member.dims) - 2)
        return _list_text(rows, self._layout.item_comma)

    def _texts(self, member: _Member, value: Any, depth: int) -> str:
        """A ``std::string[N]``: one JSON array of its strings, a pointer with nothing there
        written as ``null``, or - a ``std::string[N][M]`` - an array of those.

        A ``TString`` array is the one ROOT's ``kStreamerLoop`` writes: it goes out at the
        depth the object holds it at rather than the depth its declaration gives it, since
        what a ``TString *fStr; // [fCnt]`` holds is as many strings as another member's
        counter says, and ``fStr2[3]`` is three of those."""
        if member.kind == "tstrings":
            return _text_tree(value, self._layout.item_comma)
        nested = _nest(_flatten(value or []), member.dims,
                       lambda group: self._text_row(member, group))  # fmt: skip
        return _list_text(nested, self._layout.item_comma)

    def _trees(self, value: Any, depth: int) -> str:
        """A member the comment gives the length of and whose type is no number or text -
        ``TNamed **fNm6[3]; //[fCnt]``: one JSON array per row, and a row an array of what
        the object holds there, ``null`` where a pointer has nothing.

        The depth is the object's, not the declaration's: the lengths in the declaration and
        in the comment say how many rows and how many in a row, and whether a row's entries
        are objects, arrays or text is what the values are."""
        if value is None:
            return "null"
        if isinstance(value, list):
            items = [self._trees(each, depth) for each in value]
            return "[" + self._layout.item_comma.join(items) + "]"
        return self._value(value, depth + 1)

    def _text_row(self, member: _Member, group: list[Any]) -> str:
        """One row of a text array: its strings, or ``null`` for a ``std::string *`` with
        nothing there."""
        items = ["null" if each is None and member.kind == "strptrs"
                 else _quoted("" if each is None else str(each)) for each in group]
        return "[" + self._layout.item_comma.join(items) + "]"

    def _objects(self, member: _Member, value: Any, depth: int) -> str:
        """A member declared as one of ROOT's classes: the object written as one - ROOT
        streams a member of a class type, so it is a JSON object of its own - or, where its
        declaration makes it an array, the nested arrays of them. A pointer with nothing
        there is ``null`` at every depth."""
        by_value = _held_by_value(member.decl)
        if member.kind == "object":
            return self._value(value, depth + 1, by_value)
        if value is None:
            return "null"
        nested = _nest(_flatten(value), member.dims,
                       lambda group: self._object_row(group, depth, by_value))  # fmt: skip
        return _list_text(nested, self._layout.item_comma)

    def _object_row(self, group: list[Any], depth: int, by_value: bool) -> str:
        """One row of an array of objects: each written as the object it is."""
        items = [self._value(each, depth + 1, by_value) for each in group]
        return "[" + self._layout.item_comma.join(items) + "]"

    def _containers(self, member: _Member, value: Any, depth: int) -> str:
        """A member holding a container - or, declared ``vector<T>[N]``, an array of them,
        which ROOT writes as an array of the containers."""
        if not member.array:
            return self._container_text(member, value, depth)
        nested = _nest(_flatten(value or []), member.dims,
                       lambda group: self._container_row(member, group, depth))  # fmt: skip
        return _list_text(nested, self._layout.item_comma)

    def _container_row(self, member: _Member, group: list[Any], depth: int) -> str:
        """One row of an array of containers: each container written as it goes out."""
        items = [self._container_text(member, each, depth) for each in group]
        return "[" + self._layout.item_comma.join(items) + "]"

    def _container_text(self, member: _Member, value: Any, depth: int) -> str:
        """One container as JSON: ``null`` for a pointer with nothing there, a boolean per
        bit of a ``bitset``, a map's keys as one object, or the values a sequence holds."""
        if value is None:
            return "null"
        if member.kind == "map_object":
            return self._map_object(value, list(value.items()), depth)
        if isinstance(value, _Map):
            return self._map(value, depth, _pair_name(member.decl))
        if member.kind == "bitset":
            bits = ["true" if value[at] else "false" for at in range(value.size())]
            return "[" + self._layout.item_comma.join(bits) + "]"
        held = [self._value(each, depth + 1, _element_by_value(value)) for each in value]
        return "[" + self._layout.item_comma.join(held) + "]"

    def _nested_container(self, obj: Any, depth: int) -> str:
        """A container that is a value of its own - the ``set`` a ``map`` holds - written as
        the array of the values it holds, and a ``std::multimap``'s as the ``$pair`` per entry
        a map's is: ROOT streams the container where the value is, not behind a name."""
        held = [self._value(each, depth, _element_by_value(obj)) for each in obj]
        return "[" + self._layout.item_comma.join(held) + "]"

    def _braced(self, pairs: list[str], depth: int) -> str:
        """``{`` and ``}`` round members written as ``"name" : value``, on one line or with
        each member on a line of its own."""
        if not self._layout.newline:
            return "{" + self._layout.member_comma.join(pairs) + "}"
        pad = " " * (self._layout.indent * (depth + 1))
        closing = " " * (self._layout.indent * depth)
        inside = self._layout.member_comma.join(pad + pair for pair in pairs)
        return "{\n" + inside + "\n" + closing + "}"

    def _keys(self, pairs: list[str]) -> str:
        """``{`` and ``}`` round members written as keys of the object, which ROOT keeps on
        one line at every level: an ``$arr`` object's, a ``$pair``'s, a map's."""
        return "{" + self._layout.item_comma.join(pairs) + "}"

    # -- arrays -----------------------------------------------------------------------

    def _array(self, values: Any, name: str, depth: int) -> str:
        """An array of numbers of type ``name``: the numbers themselves, or the ``$arr``
        object that holds them compressed at a level that asks for it."""
        if self._compress == 3:
            return self._base64(values, name)
        if self._compress in (1, 2) and len(values) >= ARRAY_MIN:
            return self._suppressed(values, name)
        return "[" + self._layout.item_comma.join(self._items(values, name)) + "]"

    def _items(self, values: Any, name: str) -> list[str]:
        """Each value of an array written as its own type writes it."""
        return [_scalar(value, name, self._store_inf) for value in values]

    def _suppressed(self, values: Any, name: str) -> str:
        """The ``$arr`` object for an array with its zero ends and its long runs of one
        value taken out: where each stretch is, what it holds, and how many times."""
        listed = list(values.tolist() if isinstance(values, np.ndarray) else values)
        pairs = ['"$arr":' + _quoted(name), '"len":' + str(len(listed))]
        for index, (position, held, count) in enumerate(_pieces(listed, self._compress == 2)):
            suffix = "" if index == 0 else str(index)
            pairs.extend(_chunk(suffix, position, self._items(held, name), count,
                                self._layout.item_comma))  # fmt: skip
        return self._keys(pairs)

    def _base64(self, values: Any, name: str) -> str:
        """The ``$arr`` object ROOT writes for ``kBase64``: the numbers' own bytes, little
        endian as every ROOT file holds them, in base64, from the first value there is to
        the last. The zeros at the front are where the ``o`` says they end - in bytes, and
        only when there are enough of them to be worth the key."""
        listed = list(values.tolist() if isinstance(values, np.ndarray) else values)
        if not listed:
            return "[]"
        first, last = _content(listed)
        kind = DTYPES[name]
        #: The bytes of leading zeros ROOT leaves out of ``b``, and says where in ``o``.
        skipped = first * kind.itemsize
        dropped = skipped if first <= last and skipped > BYTES_MIN else 0
        held = listed[dropped // kind.itemsize : last + 1] if first <= last else []
        raw = np.asarray(held, dtype=kind.newbyteorder("<"))
        pairs = ['"$arr":' + _quoted(name), '"len":' + str(len(listed))]
        if dropped:
            pairs.append('"o":' + str(dropped))
        pairs.append('"b":"' + base64.b64encode(raw.tobytes()).decode("ascii") + '"')
        return self._keys(pairs)

    # -- collections ------------------------------------------------------------------

    def _map(self, obj: Any, depth: int, named: str | None = None) -> str:
        """A ``std::map``: a ``$pair`` object per entry, or - with ``kMapAsObject`` - one
        JSON object whose keys are the map's.

        ``named`` is what the member's declaration calls the types it holds, which is what
        ROOT writes and what the values may no longer say: a ``TString`` key is a ``string``
        by the time it reaches the writer."""
        entries = list(obj.items())
        if self._map_as_object:
            return self._map_object(obj, entries, depth)
        name = named or f"pair<{cpp_name(obj.kinds[0])},{cpp_name(obj.kinds[1])}>"
        kinds = (_held_by_value(str(obj.kinds[0])), _held_by_value(str(obj.kinds[1])))
        pairs = [self._pair_entry(name, entry, depth, kinds) for entry in entries]
        return "[" + self._layout.item_comma.join(pairs) + "]"

    def _pair_entry(self, name: str, entry: tuple[Any, Any] | _Pair, depth: int,
                    by_value: tuple[bool, bool] = (True, True)) -> str:
        """One ``std::pair``, as ROOT writes it: the types it holds - or, at a level that
        skips them, their number - and its two values. A map's entry arrives as the two
        things a pair unpacks to, and a ``std::multimap``'s value as the pair itself."""
        colon = self._layout.colon
        pairs = ['"$pair"' + colon + ("1" if self._skip_typename else _quoted(name)),
                 '"first"' + colon + self._value(entry[0], depth + 1, by_value[0]),
                 '"second"' + colon + self._value(entry[1], depth + 1, by_value[1])]  # fmt: skip
        return self._keys(pairs)

    def _map_object(self, obj: _Map, entries: list[tuple[Any, Any]], depth: int) -> str:
        """A map written as a JSON object: its keys, each with the value it holds."""
        colon = ":" if self._layout.colon == ":" else ": "
        by_value = _held_by_value(str(obj.kinds[1]))
        pairs = [_quoted(key) + colon + self._value(value, depth + 1, by_value)
                 for key, value in entries]
        return self._keys(self._typed(pairs, str(obj.__cpp_name__), colon))


def _number_array(self: _Writer, obj: Any, depth: int) -> str:
    """A ``TArray`` of numbers, as the array of the type it holds."""
    return self._array(obj, ARRAY_NAMES[type(obj)], depth)


def _numpy_array(self: _Writer, obj: np.ndarray[Any, Any], depth: int) -> str:
    """The numbers a drawn object keeps, as the array of the type NumPy holds them in."""
    return self._array(obj, NUMPY_NAMES[obj.dtype], depth)


def _std_pair(self: _Writer, obj: _Pair, depth: int) -> str:
    """A ``std::pair`` written on its own: a ``std::multimap``'s values are pairs rather than
    a map's entries, and ROOT writes each one the way it writes a map's - a ``$pair`` object
    naming the types it holds."""
    return self._pair_entry(str(obj.__cpp_name__), obj, depth)


#: Which writer takes which Python type, in the order they are tried: ``bool`` before the
#: ``int`` it is a kind of, the strings ROOT and C++ both have, and the arrays before the
#: maps. A class is written by :data:`MEMBERS` once none of these takes it.
WRITERS: tuple[tuple[Any, Callable[[_Writer, Any, int], str]], ...] = (
    (type(None), _Writer._null),
    (bool, _Writer._boolean),
    (int, _Writer._integer),
    (float, _Writer._float),
    (str, _Writer._string),
    (string, _Writer._string),
    (np.integer, _Writer._integer),
    (np.floating, _Writer._float),
    (Told, _Writer._told),
    (Packed, _Writer._packed),
    (TArrayC, _Writer._text_array),
    ((TArrayD, TArrayF, TArrayI, TArrayL, TArrayS), _number_array),
    (np.ndarray, _numpy_array),
    (_Map, _Writer._map),
    (_Pair, _std_pair),
)


def _untext(text: Any) -> str:
    """The JSON a ``TString`` or a ``str`` holds."""
    return text.Data() if isinstance(text, TString) else str(text)


def _named(kind: Any) -> str:
    """The class a C++ type name names, without the namespaces and pointers round it."""
    return str(kind or "").replace("std::", "").strip("* ")


def _built(kind: type[Any], values: list[Any]) -> Any:
    """An array of class ``kind`` holding ``values``."""
    made = kind(len(values))
    for index, value in enumerate(values):
        made[index] = value
    return made


def _expanded(data: dict[str, Any], name: str) -> list[Any]:
    """The numbers a compressed ``$arr`` holds, back in their places: ``len`` of them, each
    stretch where its position says, and one repeated value as many times as its count. A
    stretch that runs past the length ROOT wrote gives it up, as ROOT reads only ``len``."""
    values: list[Any] = [0] * int(data.get("len", 0))
    if "b" in data:
        kind = DTYPES[name]
        held = np.frombuffer(base64.b64decode(str(data["b"])), dtype=kind.newbyteorder("<"))
        at = int(data.get("o", 0)) // kind.itemsize
        carried: list[Any] = held.tolist()
        return values[:at] + carried[: max(0, len(values) - at)] + values[at + len(held) :]
    at = index = 0
    while True:
        suffix = "" if index == 0 else str(index)
        at = int(data.get(f"p{suffix}", at))
        held = data.get(f"v{suffix}")
        if held is None:
            return values
        placed = held if isinstance(held, list) else [held] * int(data.get(f"n{suffix}", 1))
        placed = placed[: max(0, len(values) - at)]
        values[at : at + len(placed)] = placed
        at += len(placed)
        index += 1


def _held_by_value(kind: Any) -> bool:
    """Does a container of ``kind``, or a member declared as ``kind``, hold its object by
    value rather than through a pointer?

    A pointer is one object, so ROOT writes the second link to it as a ``{"$ref":N}`` to the
    first; a value is a copy wherever it is streamed, so ROOT writes it whole every time.
    """
    spelled = kind if isinstance(kind, str) else str(getattr(kind, "__cpp_name__", ""))
    return not spelled.strip().endswith("*")


def _element_by_value(container: Any) -> bool:
    """Whether a sequence or a set keeps the elements it holds by value, by the type it was
    made of - ``std.vector["TJsonEx1"]`` holds copies and ``std.vector["TJsonEx1*"]`` links."""
    for name in ("element", "kind", "dtype"):
        found = getattr(container, name, None)
        if found is not None:
            return _held_by_value(found)
    return True


def _pair_name(decl: str) -> str | None:
    """ROOT's spelling of the types a map holds, as its declaration gives them:
    ``std::map<TString,int>`` is ``pair<TString,int>``, and a nested template keeps the space
    ROOT writes between two ``>``. ``None`` for a member no declaration of a map describes,
    which is then named by the types the values happen to have."""
    bare = decl.rstrip("* ").strip()
    if not bare.replace("std::", "").startswith(("map<", "multimap<", "unordered_map<")):
        return None
    held = _split_arguments(bare[bare.index("<") + 1 : bare.rindex(">")])
    kinds = [each.replace("std::", "").replace(" ", "") for each in held]
    return ("pair<" + ",".join(kinds) + ">").replace(">>", "> >")


def _entries(data: Any) -> list[tuple[Any, Any]]:
    """The key and value of each entry of a map written either way ROOT writes one: a list
    of ``$pair`` objects, or - with ``kMapAsObject`` - an object whose keys are the map's."""
    if isinstance(data, dict):
        return [(key, value) for key, value in data.items() if key != "_typename"]
    return [(entry["first"], entry["second"]) for entry in data]


def _rebuilt_map(data: Any, name: str) -> Any:
    """The ``std::map`` a JSON object or ``$pair`` list describes, of the types ``name``
    gives it: ``map<string,int>`` is a map of string to int."""
    made = std.map[tuple(name[name.index("<") + 1 : name.rindex(">")].split(","))]()
    for key, value in _entries(data):
        made[key] = value
    return made


def _decoded(text: str) -> Any:
    """The JSON a text holds, or the refusal that says it does not hold any."""
    try:
        return json.loads(text)
    except ValueError:  # json.JSONDecodeError, which is a ValueError
        raise UnsupportedFeatureError(
            "TBufferJSON::FromJSON reads the JSON text TBufferJSON::ConvertToJSON wrote, "
            f"and {text[:40]!r} is not JSON at all"
        ) from None


def _rebuilt(text: str, kind: str | None) -> Any:
    """What the JSON in ``text`` stands for, built as the class ``kind`` names it."""
    _READ.clear()
    data = _decoded(text)
    name = _named(kind)
    if name.startswith("map<"):
        return _rebuilt_map(data, name)
    return _rebuilt_named(data, name)


def _rebuilt_named(data: Any, name: str) -> Any:
    """An array or an object from the JSON that names its class - an ``$arr`` object's own,
    or the one asked for - and the refusals for what does not name one."""
    if isinstance(data, dict) and "$arr" in data:
        return _rebuilt_array(data)
    if isinstance(data, dict):
        return _rebuilt_object(data)
    if name in ARRAY_CLASSES and isinstance(data, (list, str)):
        return _rebuilt_bare(data, ARRAY_CLASSES[name])
    raise UnsupportedFeatureError(
        "TBufferJSON::FromJSON cannot read this JSON as "
        f"{name or 'any class'}: a bare JSON array does not say what class it holds, so ask "
        "for one - FromJSON<TArrayI>(json) - or write it at a level that names its type"
    )


def _rebuilt_bare(data: Any, kind: type[Any]) -> Any:
    """An array of ``kind`` from the bare JSON ROOT writes for one where the level does not
    name its type: the numbers, or the characters of a ``char`` array's string."""
    return _built(kind, [ord(char) for char in data] if isinstance(data, str) else data)


def _class_for(name: str) -> type[Any]:
    """The class a JSON's ``_typename`` names: one the translation declared, or one of the
    ``TArray`` classes this writes, and otherwise the refusal that says what is read here.

    A class has to be named because a JSON object says what its members are and not what
    order the streamer writes them in; the class is what knows that.
    """
    from .declared import find_class

    found = find_class(name) if name else None
    if found is None:
        found = ARRAY_CLASSES.get(name)
    if found is None:
        found = _namespace_class(name)
    if found is None:
        raise UnsupportedFeatureError(
            "TBufferJSON::ConvertFromJSONAny does not know the class "
            f"{name or 'this JSON gives no name of'}: it reads back an object of a class a "
            f"macro declared, the TArrays ({', '.join(sorted(ARRAY_CLASSES))}), a collection "
            "of the namespace's, and the classes whose members are in its table "
            f"({', '.join(sorted(MEMBERS))}). Read anything else with a class this kit has, "
            "or ask FromJSON<T>(json) for the class it names"
        )
    return found


def _namespace_class(name: str) -> type[Any] | None:
    """The namespace's class of ROOT's called ``name``, for a class :data:`MEMBERS` describes
    or for a collection ROOT writes as the objects it holds - a ``TList``, a
    ``TClonesArray``, whose JSON is those objects and the name they are held under.

    What this writes it reads back, which is what ``ConvertFromJSONAny`` promises of a JSON
    that names its ``_typename``: ``TObject``'s members are known here, so its JSON becomes
    the ``TObject`` the namespace has. A class in the table that the namespace does not have
    - ``TPolyMarker3D``, which only a file ever holds - is left to the refusal.
    """
    import xrdroot.pyroot as namespace  # asked for a name, it gathers the module holding it

    found = getattr(namespace, name, None)  # a name it does not have is left to the refusal
    if not isinstance(found, type):
        return None
    holds_objects = name in MEMBERS or issubclass(found, (TSeqCollection, TMap))
    return found if holds_objects else None


#: The objects read so far, in the order they were made: what a ``{"$ref":N}`` stands for,
#: and the mirror of the writer's own table. The object the export is of is entry 0, which
#: is the number ROOT never gives it - a reference counts the objects *inside* the export.
#: Emptied at the start of each read.
_READ: list[Any] = []


def _referenced(data: dict[str, Any]) -> Any:
    """The object a ``{"$ref":N}`` names: the N-th object read out of this JSON, which is the
    one a second member or element points at rather than a copy of it."""
    at = int(data["$ref"])
    if not 0 < at < len(_READ):
        raise UnsupportedFeatureError(
            f"TBufferJSON::FromJSON cannot read the reference to object {at} of this JSON: "
            f"it holds {len(_READ) - 1} objects, so the reference points at one that was "
            "never written. Read JSON that TBufferJSON::ConvertToJSON wrote, or one it wrote "
            "without the references"
        )
    return _READ[at]


def _nested_members(classname: str, data: dict[str, Any]) -> Any:
    """The members ROOT's own streamer layout puts in a class, nested the way a record read
    from a file keeps them: a base's members under the base, and the cells a ``TArray`` base
    holds as the numbers themselves, which is what ``xrdroot.kinds.dress`` is handed.

    The JSON this kit writes is exactly this flattening - ``xrdroot/pyroot/core/told.py`` walks
    the same layout - so reading it back is walking the layout again and putting every member
    where the layout said it came from.
    """
    from ...writer import layout_of

    layout = layout_of(classname)
    if layout is None:
        return data
    made: dict[str, Any] = {}
    for element in layout[2]:
        _nested_element(element, data, made)
    return made


def _nested_element(element: Any, data: dict[str, Any], made: dict[str, Any]) -> None:
    """Put one member of a layout where the layout says it came from."""
    kind, name = str(element[0]), str(element[1])
    if kind == "TStreamerBase":
        made[name] = _nested_base(name, data)
    elif name in data:
        made[name] = _nested_value(str(element[8]).rstrip("*"), data[name])


def _nested_base(name: str, data: dict[str, Any]) -> Any:
    """A base class's members under the base's name - or, for a ``TArray`` base, its cells."""
    held = _nested_members(name, data)
    if name.startswith("TArray") and isinstance(held, dict) and "fArray" in held:
        return np.asarray(held["fArray"])
    return held


def _nested_value(below: str, value: Any) -> Any:
    """One member's value: an object JSON describes is nested as its own layout keeps it."""
    if not isinstance(value, dict) or "_typename" not in value:
        return value
    rest = {key: item for key, item in value.items() if key != "_typename"}
    return _nested_members(below, rest) if below else rest


def _dressed_members(name: str, data: dict[str, Any]) -> Any:
    """The object a class this kit knows how to dress - a histogram, a graph, a function -
    comes back as from the JSON of its members, or ``None`` for a class it does not."""
    from ...kinds import dress
    from ...writer import layout_of
    from .wrapping import wrap

    if not name or layout_of(name) is None:
        return None
    nested = _nested_members(name, data)
    made = dress(name, nested)
    return None if made is nested else wrap(made)  # a class nothing dresses is left to the refusal

def _made_object(name: str, data: dict[str, Any]) -> Any:
    """The object a JSON object of ``name`` is made as: the class this kit knows the name of,
    or, for a class it only knows how to dress from a record's members - a histogram, a graph,
    a function - that class, which is what reading the same object from a file gives."""
    try:
        return _class_for(name)()
    except UnsupportedFeatureError:
        dressed = _dressed_members(name, data)
        if dressed is None:
            raise
        return dressed


def _rebuilt_object(data: dict[str, Any]) -> Any:
    """The object a JSON object describes: the class its ``_typename`` names, made, and given
    back the members that JSON holds - or, a ``$ref``, the object already read."""
    if "$ref" in data:
        return _referenced(data)
    name = _named(str(data.get("_typename", "")))
    made = _made_object(name, data)
    _READ.append(made)
    if isinstance(made, TSeqCollection):
        _rebuilt_collection(made, data)
        return made
    if isinstance(made, TMap):
        _rebuilt_map_pairs(made, data)
        return made
    for member in _writable(made):
        if member.name in data:
            _restore(made, member, data[member.name])
    return made


def _rebuilt_collection(made: TSeqCollection, data: dict[str, Any]) -> None:
    """Fill a collection with the objects of the ``arr`` ROOT writes for one, under the name it
    had, which is how ``RootClasses`` reads a ``TList`` back and writes it the same again.

    A link's option is refused rather than dropped: ROOT writes a list whose links carry one
    as an ``opt`` array beside the objects, and a collection here keeps no option to give
    them back to, so reading one would say the list holds less than the JSON does.
    """
    if "opt" in data and any(option is not None for option in data["opt"]):
        raise UnsupportedFeatureError(
            "TBufferJSON::FromJSON does not yet read back a collection whose links carry an "
            'option, which ROOT writes as an entry of the "opt" array beside the objects, '
            "since a collection here keeps no option to give them back to. Read a "
            f"{_classname(made)} whose links have none, or make the collection again and "
            "Add each object with the option it had"
        )
    if data.get("name"):
        made.SetName(str(data["name"]))
    for each in data.get("arr", []):
        made.Add(_rebuilt_named(each, ""))


def _rebuilt_map_pairs(made: TMap, data: dict[str, Any]) -> None:
    """Fill a ``TMap`` with the pairs of the ``arr`` ROOT writes for one, under the name the
    map had and in the order the JSON holds them, which is how it is written back whole.

    The order is the JSON's and not a hash's: a map here keeps its pairs in the order they
    were added, so a ``TMap`` written from a JSON keeps the order ROOT wrote - which for
    ROOT's own text is the order of its buckets, not of its ``Add`` calls."""
    if data.get("name"):
        made.SetName(str(data["name"]))
    for entry in data.get("arr", []):
        made.Add(_rebuilt_named(entry["first"], ""), _rebuilt_named(entry["second"], ""))


def _restore(obj: Any, member: _Member, value: Any) -> None:
    """Put ``value``, read from JSON, in the attribute a declared class declares ``member``
    as, which is where the writer reads it back from.

    A container member keeps the container its constructor made and is given the values the
    JSON holds, since what such a JSON says is what the container holds rather than another
    container; a ``bitset`` of a length its type fixes is the one container filled bit by
    bit here."""
    if member.kind == "bitset":
        held = getattr(obj, member.name, None)
        if not isinstance(value, list) or held is None:
            raise UnsupportedFeatureError(
                f"TBufferJSON::FromJSON does not know what {_classname(obj)}::{member.name} "
                "holds: a bitset is read back as one boolean per bit, in the order the "
                "bits are numbered, and this JSON holds something else. Ask for the "
                "members of a number type and of text, or read this JSON with the class it "
                "names"
            )
        for at, bit in enumerate(value):
            held[at] = bool(bit)
        return
    if member.kind in CONTAINER_KINDS:
        _refilled(obj, member, value)
        return
    found = _converted(member, value)
    if member.boxed:
        _boxed(_recorded(obj, member), found, len(member.dims))
        return
    _stored(obj, member, found)


def _refilled(obj: Any, member: _Member, value: Any) -> None:
    """Fill the container ``member`` holds in ``obj`` with the values the JSON ``value``
    carries, as ROOT gives the containers of an object it reads into the values the JSON
    holds - the object the constructor made, not another one.

    A ``null`` is what ROOT writes for a pointer with nothing there and leaves the member as
    the constructor left it; a member declared ``vector<T>[N]`` is one container per slot,
    which the declaration's lengths shape as they shape the arrays it writes."""
    if member.array:
        _refilled_rows(_recorded(obj, member), member, member.dims, value or [])
        return
    held = _recorded(obj, member)
    if held is None and _inherits_container(obj, member):
        held = obj  # the class inherits the container: the object is the container
    if value is None:
        return
    if held is None:
        _stored(obj, member, _given(None, member, value))
        return
    _given(held, member, value)


def _refilled_rows(held: Any, member: _Member, dims: tuple[int | None, ...],
                   rows: list[Any]) -> None:
    """Fill each slot of an array of containers with the container its row holds, one array
    of them per length the declaration gives - ``vector<double> f[3]`` is three containers."""
    if len(dims) > 1:
        for slot, row in zip(held or [], rows, strict=False):
            _refilled_rows(slot, member, dims[1:], row or [])
        return
    for at, row in enumerate(rows[: len(held or [])]):
        if row is not None:
            held[at] = _given(held[at], member, row)


def _given(held: Any, member: _Member, value: Any) -> Any:
    """The container the JSON ``value`` holds: ``held`` - the one the class's constructor
    made - emptied and given those values, or, where the constructor left a pointer holding
    none, a container of the type the declaration spells.

    What an element is is the container's own business: each value goes to it as the object,
    the nested container or the number the JSON describes, and it converts that to its
    element type exactly as C++ converts what a macro hands it."""
    made = held if held is not None else _container_of(member)
    made.clear()
    if isinstance(made, _MultiMap):
        for key, each in _entries(value):
            made.insert((_unpacked(key), _unpacked(each)))
    elif isinstance(made, _Map):
        for key, each in _entries(value):
            made[_unpacked(key)] = _unpacked(each)
    elif isinstance(made, _Set):
        for each in value:
            made.insert(_unpacked(each))
    else:
        for each in value:
            made.push_back(_unpacked(each))
    return made


def _container_of(member: _Member) -> Any:
    """The empty container a member's declaration spells, for the pointer whose constructor
    left nothing there: ``std::vector<double>*`` is a ``std::vector<double>``."""
    return element_type(member.decl.rstrip("* ").strip())()


def _unpacked(value: Any) -> Any:
    """The JSON value with the objects it describes made: a JSON object rebuilt as the class
    its ``_typename`` names, and a ``$ref`` as the very object read before it - so that a
    container can be handed what is left, the numbers and the nested arrays of a container
    of containers, and build its own elements from them."""
    if isinstance(value, list):
        return [_unpacked(each) for each in value]
    if isinstance(value, dict):
        return _rebuilt_object(value)
    return value



def _stored(obj: Any, member: _Member, value: Any) -> None:
    """Put ``value`` where :func:`_recorded` reads it back from: in the dict a drawn object
    keeps its members in - ``TBox``'s ``fX1`` - in the attribute a declared class declares,
    or in the one a class of ROOT's keeps it in, ``TObject``'s ``fUniqueID`` being
    ``_unique_id``."""
    kept = getattr(obj, "members", None)
    if isinstance(kept, dict):
        kept[member.name] = value
        return
    declared = getattr(type(obj), "_cxx_layout_", None)
    if isinstance(declared, tuple):
        setattr(obj, member.name, value)
        return
    setattr(obj, ATTRIBUTES.get(member.name) or "_" + member.name, value)


def _converted(member: _Member, value: Any) -> Any:
    """What a member of a declared class holds, as the JSON wrote it: a number, a string of
    characters, or the array of them its declared lengths shape."""
    if member.kind in OBJECT_KINDS:
        return _converted_objects(value)
    if isinstance(member.kind, str):
        return _converted_text(member, value)
    return _converted_number(member, value)


def _converted_text(member: _Member, value: Any) -> Any:
    """What a member of text, of an array of it, or of characters holds."""
    if member.kind == "chars":
        if not _nested_dimensions(member.dims):
            return "".join(chr(code) for code in _char_codes(value))
        rows = np.zeros(member.dims, dtype=np.int8)
        _place_chars(rows, value)
        return rows
    if member.kind == "nested":
        return _converted_nested(member.decl, len(member.dims) + 1, value)
    if member.kind == "tstrings":
        return _converted_tree(value)
    if member.kind in ("strings", "strptrs"):
        return _converted_texts(member, value)
    if member.kind in ("cstring", "strptr"):
        return None if value is None else str(value)
    return "" if value is None else str(value)


def _converted_objects(value: Any) -> Any:
    """A member of a class type read back: the object the JSON describes, and - an array of
    them, which ROOT nests as deeply as the declaration does - one object per element, with
    ``None`` where a pointer held nothing.

    A class the reader does not know is refused by :func:`_rebuilt_object`, which names it,
    rather than kept as the dict the JSON happens to be.
    """
    if isinstance(value, list):
        return [_converted_objects(each) for each in value]
    return None if value is None else _rebuilt_object(value)


def _converted_nested(decl: str, depth: int, value: Any) -> Any:
    """A member a comment gives the length of, read back at the depth the JSON nests it: the
    rows of arrays the declaration and the comment shape, and at the end of each row what
    the member points at - a ``TArray`` the JSON gives as its numbers, an object, or text.

    The depth is what the JSON says, and not what its values look like: a ``TArrayI``'s own
    numbers are one array inside the row's, and telling the two apart by their shape alone
    would read a row of numbers as the row itself.
    """
    if depth and isinstance(value, list):
        return [_converted_nested(decl, depth - 1, each) for each in value]
    if value is None:
        return None
    if isinstance(value, dict):
        return _rebuilt_named(value, decl)
    if decl in ARRAY_CLASSES:
        return _rebuilt_bare(value, ARRAY_CLASSES[decl])
    return _rebuilt_named(value, decl)  # an object, or the refusal that it is none


def _place_chars(placed: Any, rows: Any) -> None:
    """The characters of a ``char[N][M]``'s JSON - one string per row, nested as the
    declaration nests them - into ``placed``, the buffer the member is.

    A row is cut at the width its declaration gives it, and what it does not fill stays the
    NUL a C buffer holds there, which is what the writer reads back as its shorter string.
    """
    if placed.ndim == 1:
        codes = [ord(char) for char in rows]
        kept = codes[: placed.shape[0]]
        placed[: len(kept)] = kept
        return
    for row, each in zip(placed, rows, strict=False):
        _place_chars(row, each)


def _converted_tree(value: Any) -> Any:
    """A ``TString`` array the JSON wrote, at the depth it wrote it: the strings it holds
    and ``None`` where a pointer had nothing there."""
    if isinstance(value, list):
        return [_converted_tree(each) for each in value]
    return None if value is None else str(value)


def _converted_texts(member: _Member, value: Any) -> Any:
    """An array of ``std::string`` - or of pointers to one - as the strings it holds, with
    ``None`` where a pointer had nothing there, nested as deeply as a ``std::string[N][M]``
    declaration nests the rows the JSON holds."""
    if _nested_dimensions(member.dims) and isinstance(value, list):
        return _nest(_flatten(value), member.dims, list)
    items = value if isinstance(value, list) else [value]
    return [None if each is None and member.kind == "strptrs" else str(each or "")
            for each in items]


#: ROOT's ``kStoreInfNaN`` spelling of the floats JSON cannot hold, as the numbers they name.
JSON_SPECIAL_NUMBERS = {
    "inf": math.inf, "-inf": -math.inf, "nan": math.nan,
    "inff": math.inf, "-inff": -math.inf, "nanf": math.nan,
}  # fmt: skip


def _number_value(value: Any) -> Any:
    """A JSON number - or the string ROOT writes for an infinity or NaN - as that number."""
    if isinstance(value, str):
        return JSON_SPECIAL_NUMBERS.get(value.lower(), value)
    return value


def _converted_number(member: _Member, value: Any) -> Any:
    """What a member of a number type holds: one number, or the array its lengths shape."""
    if not member.array:
        return member.kind(_number_value(0 if value is None else value)).item()
    numbers = np.asarray(
        [_number_value(each) for each in _flat_numbers(value)], dtype=member.kind
    ).view(CArray)
    if _nested_dimensions(member.dims) and numbers.size == int(np.prod(member.dims)):
        return numbers.reshape(member.dims)
    return numbers


def _rebuilt_array(data: dict[str, Any]) -> Any:
    """The ``TArray`` a ``$arr`` object describes."""
    name = str(data.get("$arr", ""))
    kind = ARRAY_TYPES.get(name)
    if kind is None:
        raise UnsupportedFeatureError(
            f"TBufferJSON::FromJSON has no class for an array written as {name!r}; it reads "
            "back " + ", ".join(ARRAY_TYPES)
        )
    return _built(kind, _expanded(data, name))


def _filled(target: Any, made: Any) -> Any:
    """``target`` holding what was read: the array it already is, or the cell a macro's
    pointer lives in, which is filled where the C++ writes through the pointer."""
    if any(isinstance(target, kind) for kind in ARRAY_CLASSES.values()):
        target.Set(len(made), list(made))
        return target
    target.value = made
    return made


class _FromJSON:
    """``TBufferJSON::FromJSON``: the object a JSON string was written from.

    ROOT's C++ has two overloads - one filling the pointer it is handed, one making the
    class its template argument names - and Python has neither a pointer to fill nor a
    template. The class comes from the cell a translated out-parameter arrives in (its
    ``ctype``), or from the ``[...]`` a macro's template argument is translated to; what is
    read is returned either way, so a macro's ``FromJSON(obj, json)`` reads back whole.
    """

    def __call__(self, target: Any, text: Any) -> Any:
        """``FromJSON(obj, json)``: the object read into ``target`` - the array it is, or the
        cell a pointer to one is - and returned."""
        if target is None:
            raise UnsupportedFeatureError(
                "TBufferJSON::FromJSON writes the object it read into the pointer it is "
                "given, and this one arrived as its value rather than as a cell holding it, "
                "so there is nowhere to write; read what FromJSON returns instead - "
                "FromJSON<T>(json), or the cell a translated pointer arrives in"
            )
        return _filled(target, _rebuilt(_untext(text), getattr(target, "ctype", None)))

    def __getitem__(self, kind: Any) -> Callable[..., Any]:
        """``FromJSON<T>(json)`` and ``FromJSON<T>(obj, json)``: the reader for the class
        ``T`` names - ``TArrayI``, ``std::map<std::string,int>`` - which ROOT has as two
        overloads, one making the object and one filling the pointer it is handed."""

        def read(text: Any, *rest: Any) -> Any:
            if not rest:
                return _rebuilt(_untext(text), str(kind))
            if text is None:
                raise UnsupportedFeatureError(
                    "TBufferJSON::FromJSON<T> writes the object it read into the pointer "
                    "it is given, and this one arrived as its value rather than as a cell "
                    "holding it, so there is nowhere to write; read what FromJSON<T> "
                    "returns instead - FromJSON<T>(json), or the cell a translated "
                    "pointer arrives in"
                )
            return _filled(text, _rebuilt(_untext(rest[0]), str(kind)))

        return read


class TBufferJSON:
    """``TBufferJSON``: ROOT's object-to-JSON export, over the classes this writes exactly.

    The compact level is ROOT's: the four layouts, and above them, counted in tens, the
    compression the ``$arr`` objects carry - ``kZeroSuppression``, ``kSameSuppression``,
    ``kBase64`` - the ``kSkipTypeInfo`` in the hundreds and ``kStoreInfNaN`` in the
    thousands. A buffer is opened for writing, as ROOT's is when it is given no mode: the
    JSON is read back by :meth:`ConvertFromJSON` and :attr:`FromJSON`, not streamed in.
    """

    kRead = 0
    kWrite = 1
    kNoCompress = 0
    kNoIndent = 1
    kNoNewLine = 2
    kNoSpaces = 3
    kMapAsObject = 5
    kZeroSuppression = 10
    kSameSuppression = 20
    kBase64 = 30
    kSkipTypeInfo = 100
    kStoreInfNaN = 1000

    def __init__(self, mode: int = kWrite, *rest: Any) -> None:
        if int(mode) == self.kRead:
            raise UnsupportedFeatureError(
                "TBufferJSON is opened for reading only through TBufferJSON::FromJSON and "
                "ConvertFromJSON, which read the JSON a string holds; a buffer opened in "
                "kRead mode has no stream to read from here"
            )
        self._compact = 0

    def SetCompact(self, level: int) -> None:
        """``SetCompact(level)``: the layout and compression the next object is written at."""
        self._compact = int(level)

    def StoreObject(self, obj: Any, cl: Any = None) -> TString:
        """``StoreObject(obj)``: the object as JSON, at the compact level last set."""
        return TBufferJSON.ToJSON(obj, self._compact)

    @staticmethod
    def ToJSON(obj: Any, compact: int = 0, member: str | None = None) -> TString:
        """``ToJSON(obj[, compact[, member]])``: ``obj`` as JSON, or just the member named."""
        writer = _Writer(int(compact))
        return TString(writer.text(obj) if member is None else writer.member(obj, member))

    @staticmethod
    def told(value: Any, compact: int = 0, bare: Container[str] = ()) -> str:
        """What has been told member by member, or a list of it, as JSON; ``bare`` names the
        classes that are not to be named in it."""
        return _Writer(compact, bare)._told_member(value, 0)

    @staticmethod
    def ConvertToJSON(obj: Any, cl: Any = None, compact: int = 0,
                      member: str | None = None) -> TString:  # fmt: skip
        """``ConvertToJSON(obj[, cl[, compact[, member]]])``: what ROOT's static function is
        called, with the class it takes - which the object's own says here."""
        return TBufferJSON.ToJSON(obj, compact, member)

    @staticmethod
    def ConvertFromJSONAny(text: Any, cl: Any = None) -> Any:
        """``ConvertFromJSONAny(json, &cl)``: the object the JSON describes, and - in the
        cell ``cl`` - the class it was read as, since ROOT writes the object back through
        that class and ``roottest`` compares the two JSON strings."""
        _READ.clear()
        data = _decoded(_untext(text))
        named = str(data.get("_typename", "")) if isinstance(data, dict) else ""
        made = _rebuilt_named(data, _named(named))
        if cl is not None:
            from .reflection import TClass

            cl.value = TClass.GetClass(named or type(made).__name__)
        return made

    @staticmethod
    def ConvertFromJSON(text: Any) -> Any:
        """``ConvertFromJSON(json)``: the object a JSON string was written from, which names
        its own class - a ``$arr`` array, or a ``$pair`` map."""
        return _rebuilt(_untext(text), None)

    #: ``FromJSON``: the reader, which the class to make may follow in ``[...]``.
    FromJSON = _FromJSON()
