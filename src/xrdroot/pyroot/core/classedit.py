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

from pycxx.std.cells import is_holding

from ...cppstd import typenames
from ...errors import UnsupportedFeatureError

__all__ = ["TClassEdit"]


class _NoName:
    """``GetNormalizedName(name)``'s one-argument form: the name, and nowhere to put it."""


#: The default of :meth:`TClassEdit.GetNormalizedName`'s second argument.
NO_NAME = _NoName()


def _spelling(value: Any) -> str:
    """The text of a name, whether it arrived as a string, a ``TString`` or the cell a macro's own
    ``std::string`` local became - a cell is what an argument a call writes through is."""
    return str(value.value if is_holding(value) else value)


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

#: ``ESTLType``: the kind of standard container a spelling names, against the container's own
#: name without what it holds. ``array`` and ``pair`` are not kinds: ROOT reaches them through
#: ``GetStdArrayProperties`` and ``IsStdPair``, so a spelling of either is no STL container.
_STL_KINDS = {
    "vector": 1,
    "list": 2,
    "deque": 3,
    "map": 4,
    "multimap": 5,
    "set": 6,
    "multiset": 7,
    "bitset": 8,
    "forward_list": 9,
    "unordered_set": 10,
    "unordered_multiset": 11,
    "unordered_map": 12,
    "unordered_multimap": 13,
}

#: What ``STLArgs`` answers for a kind: ROOT's own table, measured on the 6.40 oracle. It is
#: not a count of anything - ``STLArgs(9)`` is 1 and ``STLArgs(300)`` is 101 - so it is copied
#: and not derived; a kind the table does not name has the one argument a sequence takes.
_STL_ARGS = {
    4: 3,
    5: 3,
    6: 2,
    7: 2,
    10: 3,
    11: 3,
    12: 4,
    13: 4,
    15: 32,
    300: 101,
    365: 80,
}

#: What ``IsSTLCont`` answers without and with the allocator check - ROOT's own numbers, which
#: answer the kind positive only for ``vector`` and ``list``: the sign is ROOT's way of saying
#: the allocator is the default one, and every other container answers it negative either way.
_STL_CONT = {1: (1, -1), 2: (2, -2)}

#: The names ``IsStdClass`` calls standard: every container kind, and the two classes ROOT
#: treats as one without being a container - ``pair`` and ``string``.
_STD_CLASSES = frozenset(_STL_KINDS) | {"pair", "string"}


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


#: The arguments each container's spelling may carry past the ones it must, as the position
#: and the ``IsDef…`` question that decides whether it is the default one - asked from the
#: last in, so that dropping one never moves the index of the next.
_DEFAULTS: dict[str, tuple[tuple[int, str], ...]] = {
    "map": ((3, "alloc"), (2, "comp")),
    "multimap": ((3, "alloc"), (2, "comp")),
    "set": ((2, "alloc"), (1, "comp")),
    "multiset": ((2, "alloc"), (1, "comp")),
    "unordered_map": ((4, "alloc"), (3, "pred"), (2, "hash")),
    "unordered_multimap": ((4, "alloc"), (3, "pred"), (2, "hash")),
    "unordered_set": ((3, "alloc"), (2, "pred"), (1, "hash")),
    "unordered_multiset": ((3, "alloc"), (2, "pred"), (1, "hash")),
}

#: What a name has to mention for the defaults to be worth looking for: the word is looked for
#: rather than the name parsed, because almost every name ROOT normalises carries none of them.
_DEFAULTS_ASKED = re.compile(r"less<|allocator<|unordered_")


def _ordered_defaults(node: typenames.TypeName) -> None:
    """Drop every argument a container carries that is the one the standard library defaults to
    for its key, and do the same inside each argument that is itself a container.

    ROOT normalises ``set<int,less<int> >`` to ``set<int>`` and a full ``unordered_map``
    spelling to the two arguments that matter, which is its own issue 18654, and it keeps a
    ``less`` over a key it is not the default for.
    """
    questions = _DEFAULTS.get(node.name)
    keys = [str(node.arguments[0]) if node.arguments else ""]
    if node.name.endswith("map") and len(node.arguments) > 1:
        keys.append(str(node.arguments[1]))
    _drop_defaults(node, questions or (), keys)
    for argument in node.arguments:
        _ordered_defaults(argument)


def _drop_defaults(
    node: typenames.TypeName, questions: tuple[tuple[int, str], ...], keys: list[str]
) -> None:
    """Remove the arguments *questions* reads as the standard library's own, last one first.

    The last index is asked about first so that no index moves under the ones still to come, and
    the dropping stops at the first argument that is real: ``map<int,int,less<int>,MyAlloc>``
    keeps its ``less`` because the allocator behind it is not the default.
    """
    for index, kind in questions:
        if len(node.arguments) <= index:
            continue  # the spelling stops before this one, so there is nothing to drop
        if not _is_default(str(node.arguments[index]), kind, keys):
            break  # one argument is real, so nothing written in front of it may go
        node.arguments.pop(index)


def _is_default(argument: str, kind: str, keys: list[str]) -> bool:
    """Whether an argument is what the standard library defaults to at its position: the
    allocator for those keys, the comparator, the hasher, or the key's predicate."""
    if kind == "alloc":
        return TClassEdit.IsDefAlloc(argument, *keys)
    if kind == "comp":
        return TClassEdit.IsDefComp(argument, keys[0])
    if kind == "pred":
        return TClassEdit.IsDefPred(argument, keys[0])
    return TClassEdit.IsDefHash(argument, keys[0])


def normal_name(name: str) -> str:
    """ROOT shortens standard names and preserves its own 64-bit typedefs in templates.

    A ``class`` or ``struct`` keyword inside a template's argument is no part of the type's
    name and goes, which is what makes a default allocator recognisable as one - ROOT answers
    ``vector<float>`` for ``vector<float, class std::allocator<float>>`` (issue 6607).
    """
    text = re.sub(r"\b(?:class|struct)\s+", "", name.strip()).replace("std::", "")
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
    if _DEFAULTS_ASKED.search(normal):
        node = typenames.parse(normal)
        _ordered_defaults(node)
        return str(node)
    return normal


def _bare_name(text: str) -> str:
    """The name a spelling ends in, without what it holds or the indirections around it:
    ``std::vector<const int>*`` is ``vector``."""
    head = text.split("<", 1)[0].replace("const ", "")
    return head.strip().rstrip("*&[]0123456789 ").rpartition("::")[2].strip()


def _stl_kind(text: str) -> int:
    """The ``ESTLType`` a BARE container name stands for, or ``kNotSTL`` for anything else.

    ``STLKind`` takes ``vector`` and not ``vector<int>`` - the oracle answers 0 for the
    spelling and 1 for the name - which is how ROOT's own code asks it, on a name it has
    already split off a type.
    """
    if "<" in text or "*" in text or "&" in text or " " in text.strip():
        return 0
    return _STL_KINDS.get(_bare_name(text), 0)


def _tidy(text: str) -> str:
    """One space between the words of a spelling and none around a ``*``, a ``&`` or a ``,``.

    ROOT answers ``a&b`` for ``a & b`` and ``Foo<int>`` for ``\n Foo<\n  int\n>``, and it
    keeps two closing brackets apart (``vector<vector<int> >``), which is what the last step
    puts back after the space in front of each ``>`` was taken off.
    """
    tidy = " ".join(text.split())
    tidy = re.sub(r"\s*::\s*", "::", tidy)
    tidy = re.sub(r"\s*([*&,<])\s*", r"\1", tidy)
    tidy = re.sub(r"\s+>", ">", tidy)
    return re.sub(r">>", "> >", re.sub(r"\*\s*const\b", "*const", tidy))


def _outer_close(text: str) -> int | None:
    """Where the bracket the spelling's first ``<`` opened closes - the first ``>`` that is
    not itself inside another pair, so ``X<A<B>[2]>`` closes at its very end."""
    at = text.find("<")
    if at < 0:
        return None
    depth = paren = 0
    for place in range(at, len(text)):
        if text[place] == "(":
            paren += 1
        elif text[place] == ")":
            paren -= 1
        elif not paren and text[place] == "<":
            depth += 1
        elif not paren and text[place] == ">":
            depth -= 1
        if depth == 0:
            return place
    return None


def _without_after(text: str) -> str:
    """The spelling without what follows its outermost brackets' close, unless that is the
    type's own ``const``, its counts or its ``::member``.

    A dictionary's own spelling of a type can carry the rest of the declaration after it -
    ``map<int,float>, std::less<int> >`` - and ROOT's ``ShortType`` answers the type alone
    from it; a ``vector<int>::iterator`` keeps the member it names.
    """
    at = _outer_close(text)
    if at is None:
        return text
    tail = text[at + 1 :].strip()
    if "," in tail or "<" in tail or ">" in tail:
        return text[: at + 1]
    return text


def _unconstant(text: str) -> str:
    """The `const`s at a spelling's outermost level taken off - the one in front of the type's
    name and the one after its star - and every `const` inside its brackets left alone."""
    at = text.find("<")
    if at < 0:
        return _tidy(re.sub(r"\bconst\b", "", text))
    head = re.sub(r"\bconst\b", "", text[:at])
    return _tidy(head + re.sub(r"\bconst\b\s*$", "", text[at:]))


def _short_name(text: str, mode: int) -> str:
    """``ShortType``'s work: the spelling tidied, the parts *mode* asks to leave out dropped,
    and the outermost `const`s taken off unless the mode keeps them.

    The oracle measures both directions: *mode* 0 answers ``int*`` for ``const int* const``
    and ``vector<int>`` for ``vector<int> const``, and ``kKeepOuterConst`` answers
    ``int*const`` and ``const vector<int>`` - the ``const`` moved in front of the type.
    """
    mode = int(mode or 0)
    short = typenames.short_type(
        _without_after(text), typenames.DROP_STD if mode & TClassEdit.kDropStd else 0
    )
    if mode & TClassEdit.kDropStlDefault and "<" in short:
        node = typenames.parse(short)
        _ordered_defaults(node)
        short = str(node)
    short = _tidy(short)
    short = _outer_const(short, mode)
    if mode & TClassEdit.kDropTrailStar:
        short = short.removesuffix("*").strip()
    return _spaced_brackets(short)


def _outer_const(short: str, mode: int) -> str:
    """The name's outermost ``const`` where the mode keeps it, and none of it where it does not:
    ``vector<int> const`` is ``const vector<int>`` under ``kKeepOuterConst`` and ``vector<int>``
    without it, and ``const int* const`` is ``const int*`` either way."""
    if not mode & TClassEdit.kKeepOuterConst:
        return _unconstant(short)
    if re.search(r">\s*const$", short):
        return re.sub(r"^(.*)>\s*const$", r"const \1>", short)
    return short


def _spaced_brackets(short: str) -> str:
    """ROOT never writes two closing brackets together: a name nested three deep ends ``> > >``."""
    while ">>" in short:
        short = short.replace(">>", "> >")
    return short


def _split_arguments(text: str) -> list[str]:
    """The parts of a declaration or a template's arguments, split at the commas that separate
    them and not at the ones inside a nested ``<``, ``(`` or ``[``."""
    if not text.strip():
        return []
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for character in text:
        if character in "<([":
            depth += 1
        elif character in ">)]":
            depth -= 1
        if character == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(character)
    parts.append("".join(current).strip())
    return parts


def _bracket_step(character: str, angle: int, paren: int, square: int) -> tuple[int, int, int]:
    """The bracket depths after reading *character* of a spelling.

    A parenthesis is counted before a bracket, and neither kind of bracket counts inside one: a
    ``>`` written in ``(i > 2 ? 3 : 4)`` closes nothing, and the comma after the group separates
    real arguments - which is how ROOT reads ``std::conditional<(1 < 32), int, float>``. An
    array's own brackets are brackets like any other, so the space in ``int a[3]`` separates
    nothing.
    """
    if character == "(":
        return angle, paren + 1, square
    if character == ")":
        return angle, paren - 1, square
    if paren:
        return angle, paren, square
    if character == "<":
        return angle + 1, paren, square
    if character == ">":
        return angle - 1, paren, square
    if character == "[":
        return angle, paren, square + 1
    if character == "]":
        return angle, paren, square - 1
    return angle, paren, square


def _outermost(text: str, wanted: str) -> int | None:
    """Where *wanted* last stands at a spelling's outermost level.

    Each pair of brackets is counted on its own, so a ``>`` inside a template argument's
    ``(i > 2 ? 3 : 4)`` closes no ``<`` and the space in it separates nothing: ROOT's own
    test reads that argument whole, and its ``SplitFunction`` finds the scope of a
    declaration at the last ``::`` outside every bracket.
    """
    angle = paren = square = 0
    found: int | None = None
    at = 0
    while at < len(text):
        matched = not angle and not paren and not square and text.startswith(wanted, at)
        if matched:
            found = at
        angle, paren, square = _bracket_step(text[at], angle, paren, square)
        at += len(wanted) if matched else 1
    return found


def _last_space(text: str) -> int | None:
    """Where the last space at a declaration's outermost level sits."""
    return _outermost(text, " ")


def _matching_close(decl: str, opened: int) -> int | None:
    """Where the bracket *opened* closes, or nothing when the declaration never closes it.

    Only brackets pair here: a ``)`` written inside a ``<…>`` argument is still that
    argument's own and closes the parameter list nothing.
    """
    depth = 0
    for place in range(opened, len(decl)):
        if decl[place] == "(":
            depth += 1
        elif decl[place] == ")":
            depth -= 1
        if depth == 0:
            return place
    return None


def _paren_cut(decl: str) -> tuple[str, list[str]]:
    """A declaration without its parameter list, and the parameters themselves.

    The last bracket whose partner ends the declaration is the parameter list, a ``const``
    after it is no part of the name, and a bracket nothing closes still ends the name - which
    is why ROOT's own test reads ``foo(`` as the name ``foo`` and ``(foo`` as no name at all.
    Anything after the closing bracket is neither - the oracle reads ``foo(int)x`` as the name
    ``foo`` with one parameter - so it goes with the parameters.
    """
    opened = _outermost(decl, "(")
    if opened is None:
        return decl, []
    closed = _matching_close(decl, opened)
    if closed is None:
        return decl[:opened].strip(), []
    return decl[:opened].strip(), _split_arguments(decl[opened + 1 : closed])


def _template_cut(decl: str) -> tuple[str, list[str]]:
    """A declaration without a function template's own arguments, and those arguments.

    Only the last ``::``-segment of the last word is the function's own name, so the
    ``<int>`` of ``Template1<int>::func`` is a template argument of the class and not one of
    the function's, and the ``<int>`` of ``std::vector<int> f`` is the return type's; a bracket
    nothing closes ends the name (``a<`` is ``a``) and what follows a closed one is dropped,
    as the oracle reads ``f<int>x`` as the name ``f``.
    """
    at = _last_space(decl)
    name = decl if at is None else decl[at + 1 :]
    opened = name.rfind("::")
    segment = name if opened < 0 else name[opened + 2 :]
    bracket = segment.find("<")
    if bracket < 0:
        return decl, []
    head = decl[: len(decl) - len(segment) + bracket].strip()
    closed = _outer_close(segment[bracket:])
    if closed is None:
        return head, []
    return head, _split_arguments(segment[bracket + 1 : bracket + closed]) or [""]


def _function_split(decl: str) -> tuple[str, str, str, list[str], list[str]]:
    """A declaration's five parts: its return type, its scope, its name, a function template's
    arguments, and its parameters."""
    head, parameters = _paren_cut(decl.strip())
    head, templates = _template_cut(head)
    at = _last_space(head)
    returned, name = ("", head.strip()) if at is None else (head[:at].strip(), head[at + 1 :])
    scope = _last_top_level(name, "::")
    if scope is None:
        return returned, "", name, templates, parameters
    return returned, name[:scope], name[scope + 2 :], templates, parameters


def _canonical(text: str) -> str:
    """A spelling reduced to what makes two of them the same type: no white space, no
    ``class``, no ``const``, and no namespace in front of a standard name."""
    bare = re.sub(r"\b(class|struct|const)\b", "", text)
    return re.sub(r"\b(std|__cxx11|__1)::", "", "".join(bare.split()))


def _tail_elements(tail: str) -> list[str]:
    """What follows a type's closing bracket: the ``::member`` or the counts as an element of
    their own, and the empty string ROOT's split always ends with. A ``const`` there is part
    of the type and not an element - the oracle counts ``vector<int> const`` as three."""
    kept = tail.strip()
    return [""] if kept in ("", "const") else [kept, ""]


def _arguments(rest: str) -> list[str]:
    """A template's arguments from the text after its opening bracket, and whatever follows the
    outermost closing one - the ``::member`` or the counts as an element of their own."""
    elements: list[str] = []
    current: list[str] = []
    angle, paren, _square = 1, 0, 0
    for at, character in enumerate(rest):
        angle, paren, _square = _bracket_step(character, angle, paren, _square)
        if angle == 0:
            elements.append(_tidy("".join(current)))
            return [*elements, *_tail_elements(rest[at + 1 :])]
        if character == "," and angle == 1 and not paren:
            elements.append(_tidy("".join(current)))
            current = []
            continue
        current.append(character)
    return [*elements, "".join(current).strip(), ""]


def _split_elements(type_name: str) -> list[str]:
    """A type name split as ``GetSplit`` gives it: the name, each of its outermost arguments,
    whatever follows the closing bracket, and an empty string last.

    ``vector<int>`` is ``[vector, int, \"\"]`` and a spelling with no brackets puts an empty
    name in front with the whole spelling where the arguments go, so ``int`` is
    ``[\"\", int, \"\"]``. A nested template is not split any further.
    """
    body, bracket, rest = type_name.partition("<")
    if not bracket:
        return ["", type_name.strip(), ""]
    return [_tidy(body), *_arguments(rest)]


def _nested_location(elements: list[str]) -> int:
    """Where the ``::member`` a split left behind sits - ``2`` for the ``::iterator`` of
    ``std::vector<int>::iterator``, ``3`` for the ``::first_type`` of a pair's - and ``0``
    for a spelling that names no member at all."""
    for at in range(2, len(elements)):
        if elements[at].startswith("::"):
            return at
    return 0


class FunctionSplitInfo:
    """``TClassEdit::FunctionSplitInfo``: what ``SplitFunction`` found in a declaration.

    The last two parts are the vectors of a template specialisation's arguments and of the
    parameters, empty when the declaration had none - ``f()`` holds no parameter and
    ``function<>()`` holds one empty template argument - which is how ROOT's own test holds
    the two apart.
    """

    __slots__ = (
        "fFunctionName",
        "fFunctionParameters",
        "fFunctionTemplateArguments",
        "fReturnType",
        "fScopeName",
    )

    def __init__(self) -> None:
        self.fReturnType = ""
        self.fScopeName = ""
        self.fFunctionName = ""
        self.fFunctionTemplateArguments: list[str] = []
        self.fFunctionParameters: list[str] = []


class TSplitType:
    """``TClassEdit::TSplitType``: ROOT's own split of a type spelling, kept as an object
    because a macro asks the same spelling about several of its parts.

    ``fName`` is the spelling as it was given and not a shortened one, and ``fElements`` is
    what ``GetSplit`` answers for it - the name, the outermost arguments, what follows the
    closing bracket, and an empty string last.
    """

    __slots__ = ("fElements", "fName", "fNestedLocation")

    def __init__(self, type2split: Any, mode: Any = 0) -> None:
        self.fName = _spelling(type2split)
        self.fElements = _split_elements(self.fName)
        self.fNestedLocation = _nested_location(self.fElements)

    def IsSTLCont(self, testAlloc: Any = 0) -> int:
        """``IsSTLCont(testAlloc)``: the ``ESTLType`` of the type, as the text form answers
        it - the oracle holds the two to the same number for every spelling it tried."""
        return TClassEdit.IsSTLCont(self.fName, testAlloc)

    def IsInSTL(self) -> int:
        """``IsInSTL()``: what the type is a part of - ``vector<int>::iterator`` is inside a
        ``vector``, and its kind is answerd positive even though the iterator is no container."""
        return _STL_KINDS.get(_bare_name(self.fElements[0]), 0)

    def IsTemplate(self) -> bool:
        """``IsTemplate()``: whether the spelling names a template at all."""
        return "<" in self.fName

    def ShortType(self, answer: Any, mode: Any) -> None:
        """``ShortType(answer, mode)``: the shortened spelling into ``answer``, which ROOT
        writes through - it is a ``std::string &`` and not a return value."""
        _written_into(answer, TClassEdit.ShortType(self.fName, mode))


class TClassEdit:
    """``TClassEdit``: the class whose functions answer how a name is spelled.

    ``ShortType(name, mode)`` takes a mode of the ``EModType`` bits below, which
    a macro writes as ``TClassEdit::kDropAllDefault`` and reaches here as an
    attribute of the class.
    """

    #: ``EModType``: the bit set's own type, which a declaration casts its mode to - so a
    #: translated macro spells it ``TClassEdit.EModType(...)`` - and the bits themselves
    #: below, in ROOT's own values.
    EModType = int

    #: ``EModType``: the bits a macro passes ``ShortType`` and its siblings. These are ROOT's
    #: own values, which are the ones a macro writes: ``kDropStd|kDropAllDefault|
    #: kDropStlDefault|kDropDefaultAlloc`` is 1186, and a spelling of our own choosing there
    #: would shorten a name a macro asked to leave alone.
    kNone = 0
    kDropTrailStar = 1 << 0
    kDropDefaultAlloc = 1 << 1
    kDropAlloc = 1 << 2
    kInnerClass = 1 << 3
    kInnedMostClass = 1 << 4  # ROOT spells it so
    kDropStlDefault = 1 << 5
    kDropComparator = 1 << 6
    kDropAllDefault = 1 << 7
    kLong64 = 1 << 8
    kDropStd = 1 << 9
    kKeepOuterConst = 1 << 10
    kResolveTypedef = 1 << 11
    kDropPredicate = 1 << 12
    kDropHash = 1 << 13

    #: ``ESTLType``: the kind of standard container, as ``ESTLType.h`` spells it - the lower
    #: case ``l`` in ``kForwardlist`` is ROOT's own - which a macro compares a name against.
    kNotSTL = 0
    kVector = 1
    kList = 2
    kDeque = 3
    kMap = 4
    kMultiMap = 5
    kSet = 6
    kMultiSet = 7
    kBitSet = 8
    kForwardlist = 9
    kUnorderedSet = 10
    kUnorderedMultiSet = 11
    kUnorderedMap = 12
    kUnorderedMultiMap = 13
    kROOTRVec = 14
    kEnd = 15
    kAny = 300
    kString = 365

    #: ``EComplexType``: which ``complex`` a spelling holds, in ROOT's own order - the oracle
    #: answers 2 for ``complex<float>``, which is ``kFloat``.
    kComplexNone, kComplexDouble, kComplexFloat, kComplexInt, kComplexLong = range(5)

    #: ``TClassEdit::FunctionSplitInfo`` and ``TClassEdit::TSplitType`` are ROOT's nested
    #: types, and a macro names them by that scope; they are defined above, outside it.
    FunctionSplitInfo = FunctionSplitInfo
    TSplitType = TSplitType

    @staticmethod
    def ShortType(name: Any, mode: Any = 0) -> str:
        """``ShortType(name, mode)``: the name with the standard library's long spellings
        shortened, its default arguments dropped, and the ``const`` and the trailing star the
        *mode* does not ask to keep taken off.

        What survives is one space between the words of a type and none around a ``*``, a
        ``&`` or a ``,``: the oracle answers ``vector<int>*`` for ``vector<int> *`` and
        ``int*const`` for ``int* const``. A trailing ``const`` moves in front of the type
        when the mode keeps it - ``vector<int> const`` is ``const vector<int>``.
        """
        return _short_name(_spelling(name), int(mode or 0))

    @staticmethod
    def GetNameForIO(name: Any, mode: Any = 0, hasChanged: Any = None) -> str:
        """``GetNameForIO(name, mode, hasChanged)``: the name a member of this type is read and
        written by - a ``unique_ptr<T>`` reads as a ``T*``.

        The rewrite is the one the oracle measures: a bare ``unique_ptr`` becomes its held
        type with every indirection collapsed to one star, whether that held ``const`` is
        kept depends on the spelling being nested in another type - ``unique_ptr<const T>``
        at the top is ``T*`` and ``vector<unique_ptr<const T> >`` is ``vector<const T*>`` -
        and a spelling that is itself qualified or pointed at is left exactly as written.
        ``hasChanged``, when a caller gives one, is told whether the name was rewritten.
        """
        text = str(name)
        io = _io_written(text, True)
        if hasChanged is not None:
            _count_into(hasChanged, int(io != text))
        return io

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

        A typedef the session declared stands for what it is: ROOT answers
        ``map<int,int,less<int>,MyAlloc>`` for a ``using MyMap = …`` and ``int`` for an
        ``Int_t``, because the resolution comes before the normalising.
        """
        alone = isinstance(written, _NoName)
        normal = _atomic_normalised(resolve_typedef(str(target if alone else written)))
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
        """``CleanType(name)``: the spelling with its white space collapsed and none around a
        ``*``, a ``&`` or a ``,`` - ROOT's own tidying of a name a title or a dictionary
        carries, which the oracle answers ``a&b`` for and ``Foo<int>`` for a name written
        over three lines. The ``tail`` ROOT also writes through comes back empty.
        """
        if len(rest) > 1 and rest[1] is not None:
            _written_into(rest[1], "")
        return _tidy(str(name))

    @staticmethod
    def GetLong64_Name(name: Any) -> str:
        """``GetLong64_Name(name)``: ``long long`` written as ``Long64_t``, which is the one
        spelling ROOT's own names use for it - every other type name comes back verbatim."""
        text = str(name)
        for spelled, root_name in _RESPELLED:
            text = text.replace(spelled, root_name)
        return text

    @staticmethod
    def IsArtificial(name: Any) -> bool:
        """``IsArtificial(name)``: whether a dictionary invented the name, which ROOT's
        header decides by the ``@`` its own artificial names carry."""
        return "@" in str(name)

    @staticmethod
    def IsStdClass(name: Any) -> bool:
        """``IsStdClass(name)``: whether a spelling names one of the standard library's own
        classes - a container, ``pair`` or ``string`` - and not a class of ROOT's."""
        return _bare_name(str(name)) in _STD_CLASSES

    @staticmethod
    def IsStdPair(name: Any) -> bool:
        """``IsStdPair(name)``: whether a spelling names a ``pair``."""
        return _bare_name(str(name)) == "pair"

    @staticmethod
    def IsUniquePtr(name: Any) -> bool:
        """``IsUniquePtr(name)``: whether a spelling names a ``unique_ptr``."""
        return _bare_name(str(name)) == "unique_ptr"

    @staticmethod
    def GetUniquePtrType(name: Any) -> str:
        """``GetUniquePtrType(name)``: what a ``unique_ptr`` holds - the header's own body is
        ``GetSplit(name, v, i); return v[1];``, so it is the first argument of the spelling."""
        return _split_elements(str(name))[1]

    @staticmethod
    def IsTemplate(name: Any) -> bool:
        """``IsTemplate(name)``: whether the spelling names a template at all."""
        return "<" in str(name)

    @staticmethod
    def IsVectorBool(name: Any) -> bool:
        """``IsVectorBool(name)``: whether the spelling is a ``vector<bool>``, whose element
        access ROOT has to read differently from every other vector's."""
        text = str(name)
        return _bare_name(text) == "vector" and _split_elements(text)[1] == "bool"

    @staticmethod
    def UnderlyingIsSTLCont(name: Any) -> int:
        """``UnderlyingIsSTLCont(name)``: the kind of container a spelling is, named positive
        for every kind there is - which is what ``IsInSTL`` and ROOT's own code ask."""
        return _STL_KINDS.get(_bare_name(str(name)), TClassEdit.kNotSTL)

    @staticmethod
    def IsSTLCont(name: Any, testAlloc: Any = 0) -> int:
        """``IsSTLCont(name, testAlloc)``: the kind of container a spelling is.

        The sign is ROOT's own: a spelling whose allocator is the default one answers the
        kind negative when *testAlloc* asks about the allocator - ``vector<int>`` is 1 without
        the question and -1 with it - and ``vector<int>*`` is a pointer to a container and not
        a container to test, so it answers 1 either way.
        """
        kind = TClassEdit.UnderlyingIsSTLCont(name)
        if not kind:
            return TClassEdit.kNotSTL
        without, with_allocator = _STL_CONT.get(kind, (-kind, -kind))
        if not testAlloc or str(name).rstrip().endswith("*"):
            return without
        return with_allocator

    @staticmethod
    def IsSTLBitset(name: Any) -> bool:
        """``IsSTLBitset(name)``: whether the spelling is a ``bitset``."""
        return TClassEdit.UnderlyingIsSTLCont(name) == TClassEdit.kBitSet

    @staticmethod
    def IsInterpreterDetail(name: Any) -> bool:
        """``IsInterpreterDetail(name)``: whether a spelling is a name only the interpreter's
        own implementation has. The oracle answers ``False`` for every one of libstdc++'s and
        libc++'s internal names, so nothing here is one either."""
        del name
        return False

    @staticmethod
    def STLKind(name: Any) -> int:
        """``STLKind(name)``: the kind of container a BARE name is - ROOT asks it of the name
        it has already split off a type, so ``vector`` is 1 and ``vector<int>`` is nothing."""
        return _stl_kind(str(name))

    @staticmethod
    def STLArgs(kind: Any) -> int:
        """``STLArgs(kind)``: how many arguments a container kind's spelling has without its
        allocator, as ROOT's own table answers it."""
        return _STL_ARGS.get(int(kind), 1)

    @staticmethod
    def GetSplit(name: Any, output: Any = None, nestedLoc: Any = None, mode: Any = 0) -> list[str]:
        """``GetSplit(name, output, nestedLoc, mode)``: a spelling split into the name, each of
        its outermost arguments and whatever follows its closing bracket, with an empty string
        last - the count ROOT's ``output`` has is one more than the arguments it holds.

        *nestedLoc* is where the ``::member`` a spelling names sits - 2 for the ``::iterator``
        of ``std::vector<int>::iterator`` and 3 for a pair's ``::first_type`` - and 0 when the
        spelling names none. A nested template is not split any further, and only
        ``kDropStd`` respells anything: ``Long_t`` stays as written even asking for
        ``kLong64``, and ``kDropStd`` takes the ``std::`` off the name alone.
        """
        elements = _split_elements(str(name))
        if int(mode or 0) & TClassEdit.kDropStd:
            elements[0] = elements[0].removeprefix("std::")
        if output is not None:
            output.clear()
            for element in elements:
                output.push_back(element)
        if nestedLoc is not None:
            _count_into(nestedLoc, _nested_location(elements))
        return elements

    @staticmethod
    def GetUnqualifiedName(name: Any) -> str:
        """``GetUnqualifiedName(name)``: the spelling without the scope in front of it, with
        the arguments it carries kept - ``std::vector<int>::iterator`` is ``iterator``."""
        text = str(name)
        at = _last_top_level(text, "::")
        return text if at is None else text[at + 2 :]

    @staticmethod
    def InsertStd(name: Any) -> str:
        """``InsertStd(name)``: the spelling with ``std::`` in front of it when its own name is
        one of the standard library's, and exactly as written otherwise."""
        text = str(name)
        if text.startswith("std::"):
            return text
        head = text.split("<", 1)[0].strip()
        if "::" in head or _bare_name(text) not in _STD_CLASSES:
            return text
        return "std::" + text

    @staticmethod
    def GetComplexType(name: Any) -> int:
        """``GetComplexType(name)``: which ``complex`` a spelling is, as ROOT's ``EComplexType``
        numbers them - and ``kComplexNone`` unless the spelling is exactly ``complex<T>``: the
        oracle answers nothing for a pointer to one, for a ``const`` one, or for one written
        with spaces in its brackets."""
        found = _COMPLEX.match(str(name))
        if found is None:
            return TClassEdit.kComplexNone
        return _COMPLEX_KINDS.get(found[1], TClassEdit.kComplexNone)

    @staticmethod
    def IsDefAlloc(allocator: Any, *keys: Any) -> bool:
        """``IsDefAlloc(allocator, key…)``: whether an allocator a dictionary spelled out is
        the one the standard library defaults to for those keys.

        A sequence's default allocator holds its element; an unordered container's holds the
        ``pair`` of a key and a value, which is why the two-key form is the one that decides
        an ``unordered_map``'s. The oracle answers ``True`` for
        ``class std::allocator<float>`` with ``float`` and for
        ``std::allocator<std::pair<K,V>>`` with ``K`` and ``V``.
        """
        held = _canonical(str(allocator))
        keys_seen = [_canonical(str(key)) for key in keys]
        if len(keys_seen) == 1:
            return held == f"allocator<{keys_seen[0]}>"
        if len(keys_seen) == 2:
            return held == f"allocator<pair<{keys_seen[0]},{keys_seen[1]}>>"
        return False

    @staticmethod
    def IsDefComp(comparator: Any, key: Any) -> bool:
        """``IsDefComp(comparator, key)``: whether a comparator is the ``less`` the standard
        library defaults to for that key. The oracle answers ``False`` for ``std::less<>``,
        which names no key at all, whatever key the question is about."""
        return _is_default_template(str(comparator), "less", str(key))

    @staticmethod
    def IsDefHash(hasher: Any, key: Any) -> bool:
        """``IsDefHash(hasher, key)``: whether a hasher is the ``hash`` its key defaults to."""
        return _is_default_template(str(hasher), "hash", str(key))

    @staticmethod
    def IsDefPred(predicate: Any, key: Any) -> bool:
        """``IsDefPred(predicate, key)``: whether a predicate is the one its key defaults to.

        The predicate of an unordered container's key comparison is ``equal_to``, and the
        oracle recognises that one alone: ``std::less<int>`` and ``std::greater<int>`` answer
        nothing, and so does the ``equal_to<>`` that names no key.
        """
        return _is_default_template(str(predicate), "equal_to", str(key))

    @staticmethod
    def SplitFunction(decl: Any, result: Any) -> bool:
        """``SplitFunction(decl, result)``: a function declaration's return type, its scope,
        its name, a function template's arguments and its parameters, into ``result``.

        The declaration need not be one C++ would accept - ROOT's own test hands it ``:::``,
        ``(foo`` and ``a:b:c:d`` - and the answer is always ``True``. The last two parts of
        ``result`` are lists: ``f()`` has no parameter and ``function<>()`` has one empty
        template argument.
        """
        returned, scope, function, templates, parameters = _function_split(str(decl))
        result.fReturnType = returned
        result.fScopeName = scope
        result.fFunctionName = function
        result.fFunctionTemplateArguments = templates
        result.fFunctionParameters = parameters
        return True

    @staticmethod
    def DemangleTypeIdName(typeInfo: Any, errorCode: Any = None) -> str:
        """``DemangleTypeIdName(typeInfo, errorCode)``: the type name behind a ``typeid``.

        ROOT demangles the ABI name the interpreter kept; a translated ``typeid(x)`` carries
        the spelling the translator wrote beside it, which is the name ROOT's own demangling
        arrives at and is answered here as it stands.
        """
        spelled = getattr(typeInfo, "_spelled", None)
        if not isinstance(spelled, str):
            raise UnsupportedFeatureError(
                f"TClassEdit::DemangleTypeIdName was handed {typeInfo!r}, which is no type a "
                "translated typeid() made: only the spelling recorded beside a type's mangled "
                "name can be read back, so write typeid(x) of a declared x instead."
            )
        if errorCode is not None:
            _count_into(errorCode, 0)
        return spelled

    @staticmethod
    def DemangleName(mangled: Any, errorCode: Any = None) -> str:
        """``DemangleName(mangled)``: what an ABI-mangled name stands for."""
        raise UnsupportedFeatureError(
            f"TClassEdit::DemangleName cannot read {mangled!r}: this port does not demangle an "
            "Itanium name, and the types a macro asks about are the ones the translator wrote "
            "out, so write the type's name instead of a mangled one."
        )

    @staticmethod
    def GetStdArrayProperties(typeName: Any, typeNameBuf: Any, maxIndices: Any, ndim: Any) -> bool:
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


#: The prefix a C11 atomic spelling carries, which ROOT's handler takes off and puts back.
_ATOMIC_PREFIX = "_Atomic("


def _atomic_normalised(text: str) -> str:
    """The name ROOT registers a class under, with the ``_Atomic(`` a C11 spelling carries taken
    off and put back around the name it holds - and a ``_Atomic(`` that never closes refused,
    which is ROOT's own ``std::runtime_error`` (issue 18643).
    """
    if not text.startswith(_ATOMIC_PREFIX):
        return normal_name(text)
    if not text.endswith(")"):
        raise RuntimeError(
            f"the name {text!r} opens an _Atomic( and never closes it, which is no name ROOT can "
            "register a class under"
        )
    return f"{_ATOMIC_PREFIX}{normal_name(text[len(_ATOMIC_PREFIX) : -1])})"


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


#: ``complex<T>`` with nothing around it: the oracle recognises no other spelling, not a
#: pointer to one and not one whose brackets carry spaces.
_COMPLEX = re.compile(r"\A(?:std::)?complex<(double|float|int|long)>\Z")

#: The ``EComplexType`` each of those types names, in ROOT's own order.
_COMPLEX_KINDS = {"double": 1, "float": 2, "int": 3, "long": 4}

#: The types a ``GetNameForIO`` rewrite reaches through: the standard library's containers,
#: and nothing of anyone else's - a ``unique_ptr`` inside ``edm::Wrapper`` keeps its name.
_IO_REACHES = _STD_CLASSES | {"unique_ptr", "array", "tuple"}

#: The spellings of that smart pointer a name normalised before it is laid out has dropped the
#: ``std::`` from. ROOT answers ``TH1*`` for the layout of a member declared
#: ``std::unique_ptr<TH1>``, while ``GetNameForIO`` - which is handed the name as written -
#: leaves the qualified spelling alone.
_QUALIFIED_UNIQUE_PTRS = frozenset({"std::unique_ptr", "::std::unique_ptr"})


def _last_top_level(text: str, needle: str) -> int | None:
    """Where *needle* last stands at a spelling's outermost level - the scope in front of a
    name, and not the ``::`` of a template argument inside its brackets."""
    return _outermost(text, needle)


def _is_default_template(spelled: str, name: str, key: str) -> bool:
    """Whether a spelling is the standard library's *name* over exactly *key*, which is the
    question ``IsDefComp``, ``IsDefHash`` and ``IsDefPred`` each ask about their own name."""
    head, bracket, rest = spelled.partition("<")
    if not bracket or not rest.endswith(">") or _canonical(head) != name:
        return False
    return _canonical(rest[:-1]) == _canonical(key)


def _without_indirection(text: str) -> str:
    """The type a spelling names without the ``*``, the ``&`` or the ``const`` after it."""
    depth = 0
    for at, character in enumerate(text):
        if character in "<([":
            depth += 1
        elif character in ">)]":
            depth -= 1
        elif depth == 0 and (character in "*&" or text.startswith(" const", at)):
            return text[:at].strip()
    return text.strip()


def _held_as_pointer(held: str, outermost: bool) -> str:
    """The type a ``unique_ptr`` member is read by: what it holds with every indirection
    collapsed to one star, its ``const`` kept only where the spelling is nested in another."""
    text = held.strip()
    kept = ""
    if text.startswith("const "):
        kept = "" if outermost else "const "
        text = text.removeprefix("const ").strip()
    return f"{kept}{_without_indirection(text)}*"


def _is_unique_ptr(head: str, qualified: bool) -> bool:
    """Whether this template's name is a ``unique_ptr`` the rewrite reaches.

    ``GetNameForIO`` is handed a name as it was written, and leaves one written
    ``std::unique_ptr`` alone; a member's layout name comes from the normalised spelling, its
    ``std::`` already dropped, so the caller that wants that one asks with *qualified*.
    """
    name = head.strip().removeprefix("const ").strip()
    return name == "unique_ptr" or (qualified and name in _QUALIFIED_UNIQUE_PTRS)


def _io_written(text: str, outermost: bool, reachable: bool = True,
                qualified: bool = False) -> str:
    """The name a member of this type is read and written by, as ``GetNameForIO`` gives it.

    Only a bare ``unique_ptr`` is rewritten - not one written with its ``std::``, unless
    *qualified* says the spelling has been normalised - and the rewrite reaches through the
    standard library's own containers and nothing else, so a ``unique_ptr`` inside
    ``edm::Wrapper`` keeps its name, as ROOT's own does. One inside the type another
    ``unique_ptr`` holds is kept too - ``unique_ptr<list<unique_ptr<T> > >`` is
    ``list<unique_ptr<T> >*`` - and every answer, rewritten or not, writes two closing
    brackets apart: the oracle answers ``vector<list<int> >`` for ``vector<list<int>>``.
    """
    head, bracket, _ = text.partition("<")
    close = _outer_close(text) if bracket else None
    if close is None:
        return text
    tail = text[close + 1 :]
    arguments = _split_arguments(text[len(head) + 1 : close])
    if _is_unique_ptr(head, qualified) and not tail.strip():
        if not reachable:
            return _spaced_brackets(text)
        return _held_as_pointer(arguments[0], outermost)
    passes = reachable and _bare_name(head) in _IO_REACHES
    rewritten = ",".join(_io_written(argument, False, passes, qualified)
                         for argument in arguments)  # fmt: skip
    if rewritten == ",".join(arguments):
        return _spaced_brackets(text)
    return _spaced_brackets(f"{head}<{rewritten}>{tail.strip()}")
