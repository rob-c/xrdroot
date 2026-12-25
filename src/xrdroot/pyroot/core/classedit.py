"""``TClassEdit``: ROOT's opinions about how a C++ type name is spelled.

A dictionary, a rootmap and a branch title all name types, and ROOT's own code
arguments with itself about how: the standard library's long names shortened
(``basic_string<char,char_traits<char>,allocator<char> >`` is ``string``), the
default template arguments left out, two closing brackets written apart, and the
type a ``unique_ptr`` member is read and written by. The parsing is
:mod:`xrdroot.cppstd.typenames`; what is here is ROOT's class and the flags a
macro passes it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from ...cppstd import typenames

__all__ = ["TClassEdit"]


class _NoName:
    """``GetNormalizedName(name)``'s one-argument form: the name, and nowhere to put it."""


#: The default of :meth:`TClassEdit.GetNormalizedName`'s second argument.
NO_NAME = _NoName()


def _written_into(target: Any, text: str) -> None:
    """``text`` into the ``std::string &`` ROOT writes a name through - a ``TString``'s
    ``assign``, or a translated local's cell, whose ``value`` is the string it holds."""
    if hasattr(target, "assign"):
        target.assign(text)
    elif hasattr(target, "value"):
        target.value = text


#: The part of a type name that may be a typedef: an identifier, and the namespaces in front
#: of it - ``std::Something_t``.
_IDENTIFIER = re.compile(r"[A-Za-z_]\w*(?:::[A-Za-z_]\w*)*")

#: How a resolved name spells the 64-bit integers, whichever C++ keyword stood for them: ROOT's
#: own name for the type, which is what its typedefs point back at.
_RESPELLED = (("unsigned long long", "ULong64_t"), ("long long", "Long64_t"))

#: The fundamental type keywords. One of these is half of a type - ``unsigned`` of ``unsigned
#: long int`` - and so never a typedef, whatever the type table spells the whole of it with.
_KEYWORDS = frozenset({
    "bool", "char", "char16_t", "char32_t", "char8_t", "double", "float", "int", "long",
    "short", "signed", "unsigned", "void", "wchar_t",
})


def _typedef_of(name: str, table: Mapping[str, str]) -> str | None:
    """What ``name`` is a typedef of, or nothing when no typedef the session has covers it.

    A name written without its namespace is looked for by its last part, which is how the
    typedefs a namespace declared - ``namespace std { typedef Something Something_t; }`` -
    answer to the bare name, as ROOT answers them.
    """
    if name in _KEYWORDS:
        return None
    if name in table:
        return table[name]
    bare = name.rpartition("::")[2]
    return next(
        (target for key, target in table.items() if key.rpartition("::")[2] == bare), None
    )


def _typedefs_resolved(text: str, table: Mapping[str, str], template_args: bool) -> str:
    """``text`` with each typedef in it written as the type it stands for.

    Nothing else about the spelling changes: the pointers, the references and the spaces
    between them stay as they were written, because names are all ROOT promises to resolve -
    roottest's ``execResolveTypedef`` holds it to ``const int* const &`` for a name spelt that
    way. An argument of a template is left alone unless the caller asks for it.
    """
    out: list[str] = []
    copied = depth = 0
    for match in _IDENTIFIER.finditer(text):
        depth += text.count("<", copied, match.start()) - text.count(">", copied, match.start())
        target = None if depth and not template_args else _typedef_of(match[0], table)
        out.append(text[copied : match.start()])
        out.append(match[0] if target is None else target)
        copied = match.end()
    out.append(text[copied:])
    return "".join(out)


def resolve_typedef(name: str, resolve_template_args: bool = True) -> str:
    """The name a session's typedefs resolve ``name`` to - ``TClassEdit::ResolveTypedef``'s
    work, in the one place that knows the type names a declaration has added."""
    from .reflection import TYPEDEFS

    spelled = _typedefs_resolved(name.strip(), TYPEDEFS, resolve_template_args)
    for keyword, rooteq in _RESPELLED:
        spelled = re.sub(rf"\b{keyword}\b", rooteq, spelled)
    return spelled


#: Direct bases of the standard streams, before substituting their character type.
_STREAMS = {
    "ios": ("ios_base",), "istream": ("ios",), "ostream": ("ios",),
    "iostream": ("istream", "ostream"), "stringstream": ("iostream",),
    "istringstream": ("istream",), "ostringstream": ("ostream",),
    "fstream": ("iostream",), "ifstream": ("istream",), "ofstream": ("ostream",),
}


def _stream_name(name: str, args: list[typenames.TypeName]) -> str:
    """Stream aliases and the long spellings have one dictionary with explicit traits."""
    full = args.copy()
    if len(full) == 1:
        full.append(typenames.TypeName("char_traits", [args[0]]))
    if name.endswith("stringstream") and len(full) == 2:
        full.append(typenames.TypeName("allocator", [args[0]]))
    return str(typenames.TypeName("basic_" + name, full))


def stream_bases(name: str) -> list[str] | None:
    """The allocator belongs to a string stream alone. Its bases share its traits."""
    if not name.startswith("basic_"):
        return None
    parsed = typenames.parse(name)
    base = parsed.name[6:]
    if base not in _STREAMS or not parsed.arguments:
        return None
    return [
        parent if parent == "ios_base" else _stream_name(parent, parsed.arguments[:2])
        for parent in _STREAMS[base]
    ]


def _ordered_defaults(node: typenames.TypeName) -> None:
    """Drop the comparator only when it is the default for this key."""
    if node.name in ("map", "multimap", "set", "multiset"):
        index = 2 if node.name.endswith("map") else 1
        if len(node.arguments) == index + 1:
            less = typenames.TypeName("less", [node.arguments[0]])
            if node.arguments[index] == less:
                node.arguments.pop()
    for argument in node.arguments:
        _ordered_defaults(argument)


def normal_name(name: str) -> str:
    """ROOT shortens standard names and preserves its own 64-bit typedefs in templates."""
    text = name.strip().replace("std::", "")
    if text.removeprefix("w") in _STREAMS:
        char = "wchar_t" if text.startswith("w") else "char"
        return _stream_name(text.removeprefix("w"), [typenames.TypeName(char)])
    if "<" in text:
        text += ">" * (text.count("<") - text.count(">"))
        text = re.sub(
            r"\b(unsigned )?long long\b", lambda m: "ULong64_t" if m[1] else "Long64_t", text
        )
    normal = typenames.normalize_name(text)
    if normal.startswith("basic_") and "<" in normal:
        node = typenames.parse(normal)
        if node.name[6:] in _STREAMS and not node.modifiers:
            return _stream_name(node.name[6:], node.arguments)
    if "less<" in normal:
        node = typenames.parse(normal)
        _ordered_defaults(node)
        return str(node)
    return normal


class TClassEdit:
    """``TClassEdit``: the class whose functions answer how a name is spelled.

    ``ShortType(name, mode)`` takes a mode of the ``EModType`` bits below, which
    a macro writes as ``TClassEdit::kDropAllDefault`` and reaches here as an
    attribute of the class.
    """

    #: ``EModType``: what ``ShortType`` leaves out. Only the ones a macro passes are here
    #: by name; the others' bits are honoured where they matter.
    kDropStlDefault = 0x1
    kDropDefaultTemplate = 0x4
    kKeepOuterConst = 0x8
    kDropStd = typenames.DROP_STD
    kDropTrailSpace = 0x20
    kDropRootTypedef = 0x40
    kInternalNamespace = 0x80
    kDropAllDefault = 0x100

    #: ``TClassEdit::EModType``'s names for the kinds of STL container, which a macro
    #: compares ``IsSTLcontainers``' answer with.
    kNotSTL, kVector, kList, kDeque, kMap, kMultiMap, kSet, kMultiSet = range(1, 9)
    kEnd = kMultiSet + 1

    @staticmethod
    def ShortType(name: Any, mode: Any = 0) -> str:
        """``ShortType(name, mode)``: the name with the standard library's long spellings
        shortened and its default arguments dropped."""
        return typenames.short_type(str(name), int(mode or 0))

    @staticmethod
    def GetNameForIO(name: Any) -> str:
        """``GetNameForIO(name)``: the name a member of this type is read and written by -
        a ``unique_ptr<T>`` inside standard containers reads as a ``T*``."""
        return typenames.name_for_io(str(name))

    @staticmethod
    def GetNormalizedName(target: Any = None, written: Any = NO_NAME) -> str:
        """``GetNormalizedName(target, name)``: the name ROOT registers a class under, into
        ``target`` - and handed back, so a caller with one name and no local can use it.
        ``GetNormalizedName(name)`` asks for the name alone.

        This is the function behind ``TClass::GetClass``: a name in any spelling comes back
        normalised, and a type's own ``const`` in front of it - ``int const`` is ``const int``,
        ``vector<int> const`` is ``const vector<int>`` - while a constant *pointer*
        (``int* const``) keeps its ``const`` against the star, written ``int*const``.
        ``ShortType`` leaves the order alone; the whole rule is in
        :func:`~xrdroot.cppstd.typenames.normalize_name`, measured on the 6.40 oracle.
        """
        alone = isinstance(written, _NoName)
        normal = normal_name(str(target if alone else written))
        if not alone:
            _written_into(target, normal)
        return normal

    @staticmethod
    def ResolveTypedef(name: Any, written: Any = NO_NAME, resolveTemplateArgs: bool = True) -> str:
        """``ResolveTypedef(name)``: the name with every typedef in it written as the type it
        stands for - into ``written``, when one is given, as ROOT's other form does - and
        handed back, so a caller with a name and no local can use it.

        ROOT promises to change nothing else about the spelling, which is why a name it is
        given must already be nearly normal - but its 64-bit integers come back as ROOT's own
        names for them, ``long long`` resolving to ``Long64_t``, which is the one place a
        typedef does not simply put its target in place. ``resolveTemplateArgs`` (ROOT's
        second form, written alone) keeps the arguments of a template as written.
        """
        if isinstance(written, bool):
            written, resolveTemplateArgs = NO_NAME, written
        alone = isinstance(written, _NoName)
        resolved = resolve_typedef(str(name), bool(resolveTemplateArgs))
        if not alone:
            _written_into(written, resolved)
        return resolved

    @staticmethod
    def CleanType(name: Any, *rest: Any) -> str:
        """``CleanType(name)``: the name without ROOT's own typedefs or a trailing space -
        which, for the names a macro writes, is the name as written."""
        return str(name).strip()

    @staticmethod
    def GetStdArrayProperties(
        typeName: Any, typeNameBuf: Any, maxIndices: Any, ndim: Any
    ) -> bool:
        """``GetStdArrayProperties(name, buf, maxIndices, ndim)``: what an ``std::array``
        spelling holds - the type of its values into ``buf``, how many dimensions into
        ``ndim``, and each one's size into ``maxIndices``, outermost first - or ``False``
        for a name that is not an ``array<...>``.

        An array nested in another holds an array of its own, so the walk takes each
        front argument's spelling in turn until it is no array's - and the last
        front's own ``GetName``, not its full spelling, is what sits in the buffer
        while the walk goes on. Five nestings is where ROOT's own ``for`` stops: the
        sixth front's name is left in the buffer and the count one past the cap, a
        spelling the oracle answers ``array``/``6`` for - and the type named is
        the innermost one's with its own arguments kept - ``array<array<A<array<int,6>>,4>,3>``
        is two dimensions of three and four holding ``A<array<int,6> >``.
        """
        whole = str(typeName)
        if not whole.startswith("array<"):
            return False
        node = typenames.parse(whole)
        for dims in range(1, 6):
            _index_into(maxIndices, dims - 1, _count_of(node.arguments[-1].name))
            front = typenames.render(node.arguments[0])
            if not front.startswith("array<"):
                _written_into(typeNameBuf, front)
                _count_into(ndim, dims)
                return True
            _written_into(typeNameBuf, front.partition("<")[0])
            node = typenames.parse(front)
        _count_into(ndim, 6)  # the loop's own increment, one past the cap
        return True


def _count_of(text: str) -> int:
    """What C's ``atoi`` reads of a name: the whole number it starts with, else nothing."""
    spelled = text.strip()
    at = 1 if spelled[:1] in ("-", "+") and len(spelled) > 1 and spelled[1].isdigit() else 0
    while at < len(spelled) and spelled[at].isdigit():
        at += 1
    return int(spelled[:at] or 0)


def _index_into(maxIndices: Any, at: int, size: int) -> None:
    """One maximum index into the array ROOT writes them through - the local a macro
    passes by reference, or the cell a translated local is."""
    held = getattr(maxIndices, "value", maxIndices)
    held[at] = size


def _count_into(ndim: Any, dims: int) -> None:
    """The count into the ``int &`` ROOT writes it through: a translated local's cell."""
    if hasattr(ndim, "value"):
        ndim.value = dims
