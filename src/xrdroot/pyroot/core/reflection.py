"""ROOT's reflection: ``TClass``, its streamer information, data members and bases.

A ``TClass`` is what ROOT knows of a class: its name and version, what it
derives from, its data members, and how its objects are streamed - its
``TStreamerInfo``, one ``TStreamerElement`` a base or member. Here that
knowledge comes from three places: a class C++ declared, whose translation
describes its members (:mod:`.declared`, :mod:`xrdroot.wdeclared`); one of
ROOT's own, as the donor files describe it (:data:`xrdroot.winfo.INFOS`); and
otherwise the namespace's own Python class, which knows its name and bases.

A file read describes classes too. Each description it holds is noted
against its class (:func:`note_file_infos`), so ``GetStreamerInfos`` lists
the layouts met so far beside the one in memory, as ROOT's does.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Mapping
from typing import Any, ClassVar, NamedTuple, cast
from weakref import WeakKeyDictionary

from ...pycxx.runtime.namespace import DECLARED
from ...wdeclared import ROOT_TYPEDEFS
from ...winfo import INFOS, Element
from . import datatypes as _datatypes
from .classedit import TClassEdit, normal_name, stream_bases
from .collections import TList
from .messages import message
from .objects import TNamed, TObject

#: How ROOT shortens a type name - ``TClassEdit::ShortType`` - which is what a class is
#: named by once :func:`_known_as` has normalised it as ROOT registers one.
short_type = TClassEdit.ShortType

__all__ = [
    "ClassInfo",
    "TClass",
    "TClassTable",
    "gClassTable",
    "TStreamerInfo",
    "TVirtualStreamerInfo",
    "TStreamerElement",
    "TStreamerBase",
    "TStreamerBasicType",
    "TStreamerBasicPointer",
    "TStreamerString",
    "TStreamerSTL",
    "TStreamerSTLstring",
    "TStreamerObject",
    "TStreamerObjectAny",
    "TStreamerObjectPointer",
    "TDataType",
    "kNumDataTypes",
    "TStreamerObjectAnyPointer",
    "TStreamerLoop",
    "TDataMember",
    "TBaseClass",
    "TMethod",
    "TMethodArg",
    "TListOfFunctions",
    "TListOfDataMembers",
    "TProtoClass",
    "TFunctionTemplate",
    "kIsClass",
    "kIsStruct",
    "kIsUnion",
    "kIsEnum",
    "kIsTypedef",
    "kIsFundamental",
    "kIsAbstract",
    "kIsVirtual",
    "kIsPureVirtual",
    "kIsUnionMember",
    "kIsPublic",
    "kIsProtected",
    "kIsPrivate",
    "kIsPointer",
    "kIsArray",
    "kIsStatic",
    "kIsDefault",
    "kIsReference",
    "kIsDirectInherit",
    "kIsCCompiled",
    "kIsCPPCompiled",
    "kIsCompiled",
    "kIsNotReacheable",
    "kIsConstant",
    "kIsVirtualBase",
    "kIsConstPointer",
    "kIsScopedEnum",
    "kIsConstexpr",
    "kIsExplicit",
    "kIsNamespace",
    "kIsConstMethod",
    "kIsUsing",
    "kIsDefinedInStd",
    "kIsConstructor",
    "kIsConversion",
    "kIsDestructor",
    "kIsOperator",
    "kIsInlined",
    "kIsTemplateSpec",
    "kExactMatch",
    "kConversionMatch",
    "kClassIsValid",
    "kClassHasExplicitCtor",
    "kClassHasImplicitCtor",
    "kClassHasCtor",
    "kClassHasDefaultCtor",
    "kClassHasAssignOpr",
    "kClassHasExplicitDtor",
    "kClassHasImplicitDtor",
    "kClassHasDtor",
    "kClassHasVirtual",
    "kClassIsAbstract",
    "kClassIsAggregate",
]

#: The typedefs a type name is resolved through in this session: ROOT's own, and those the
#: dictionaries loaded into it declare. ROOT knows the typedefs of every header rootcling read
#: - ``namespace SG { typedef uint32_t sgkey_t; }`` of a test's own - because the dictionary
#: carries them; here a library's manifest does, and loading the library is what puts them
#: here.
TYPEDEFS: dict[str, str] = dict(ROOT_TYPEDEFS)


def note_typedefs(declared: Mapping[str, str]) -> None:
    """Add the typedefs a dictionary declares, so that a type name resolves through them as
    ROOT's does.

    A typedef of a template instance is left out: the dictionary names one by the mangled key
    the translator made of it - ``MyVec__double`` - which no type name spells, and the class
    itself is found under the name C++ gave it.
    """
    TYPEDEFS.update((name, target) for name, target in declared.items() if "__" not in target)


#: Each class template a dictionary loaded here declares, by its qualified name: its
#: parameter names, and the default of each as C++ wrote it - ``None`` where it has none.
#: ROOT answers a request for a template instance by having cling make it from the template's
#: declaration and the defaults it carries; here the dictionary records both, so that
#: ``DataVector<int>`` is the ``DataVector<int,double>`` its default makes it, and its members
#: are the template's with each parameter written as its argument.
TEMPLATE_PARAMETERS: dict[str, tuple[list[str], list[str | None]]] = {}


def note_template_parameters(declared: Mapping[str, Any]) -> None:
    """Add the class templates a dictionary declares, by their qualified names."""
    for name, recorded in declared.items():
        parameters, defaults = recorded
        TEMPLATE_PARAMETERS[str(name)] = (
            [str(parameter) for parameter in parameters],
            [None if default is None else str(default) for default in defaults],
        )


def template_defaults(key: str) -> tuple[list[str], list[str | None]] | None:
    """The parameters of the class template a dictionary of this session declares, by its
    qualified name, and the default of each - ``None`` where it has none."""
    return TEMPLATE_PARAMETERS.get(key)


def components(name: str) -> list[tuple[str, list[str]]]:
    """A type name's scope components, each with its template arguments as written.

    ``DataVector<int>::Nested<int,float>`` is two components, ``ns::A<int>`` one under the
    namespace ``ns``: only the last of them is the type, the rest is where it is declared -
    and they are what a dictionary records the templates of.
    """
    parts: list[str] = []
    depth, start, at = 0, 0, 0
    text = name.strip()
    while at < len(text):
        depth += (text[at] == "<") - (text[at] == ">")
        if text[at] == ":" and text[at : at + 2] == "::" and depth == 0:
            parts.append(text[start:at])
            start = at + 2
            at += 1
        at += 1
    parts.append(text[start:])
    return [_component(part) for part in parts if part.strip()]


def _component(part: str) -> tuple[str, list[str]]:
    """One component of a type name: its name, and its template arguments, split at commas."""
    at = part.find("<")
    if at < 0 or not part.rstrip().endswith(">"):
        return part.strip(), []
    return part[:at].strip(), _argument_list(part[at + 1 : part.rstrip().rfind(">")])


def _argument_list(inside: str) -> list[str]:
    """The template arguments written between a pair of angle brackets, in order."""
    found, depth, start = [], 0, 0
    for at, char in enumerate(inside):
        depth += (char == "<") - (char == ">")
        if char == "," and depth == 0:
            found.append(inside[start:at].strip())
            start = at + 1
    found.append(inside[start:].strip())
    return [argument for argument in found if argument]


def _filled(
    parameters: list[str], defaults: list[str | None], arguments: list[str]
) -> list[str] | None:
    """``arguments`` with the template's defaults for those the name did not give."""
    if len(arguments) > len(parameters):
        return None
    filled = list(arguments)
    for at in range(len(filled), len(parameters)):
        default = defaults[at] if at < len(defaults) else None
        if default is None:
            return None
        filled.append(default)
    return filled


#: The classes made of a template for one set of arguments, by the name they were asked for.
_INSTANCES: dict[str, type] = {}

#: Template instances a dictionary selected without a translated class behind them: ACLiC's
#: ``#pragma link`` can name one whose template body the translator wrote as a stand-in.
SELECTED_INSTANCES: set[str] = set()


def note_selected_instance(name: str) -> None:
    """Note a template instance a dictionary selected, whose class translation is a stand-in.

    ROOT's dictionary has the instantiation's layout from the template it compiled; where the
    translation could only write the template's stand-in, the selection still makes TClass
    describe the instance - with an empty layout rather than no streamer information at all.
    """
    SELECTED_INSTANCES.add(_known_as(name))


def instantiated_class(name: str) -> type | None:
    """The class a name with template arguments makes of the template a dictionary declares.

    ``DataVector<int>::Inner`` is the class ``DataVector::Inner`` copied with ``FirstT``
    written ``int`` and ``SecondT`` its default ``double``: what cling makes when ROOT asks
    for the class, and what a field of that type is a record of. ``None`` where no dictionary
    declares the template, or where the name gives fewer arguments than its defaults fill.
    """
    if "<" not in name:
        return None
    known = _INSTANCES.get(name)
    if known is not None:
        return known
    parts = components(name)
    name_of_class = _instance_name(parts)
    if name_of_class is None:
        return None
    generic = _generic(parts)
    if generic is None:
        return None
    made = _substituted_class(generic, name_of_class, _bindings(parts))
    _INSTANCES[name] = made
    return made


def _instance_name(components: list[tuple[str, list[str]]]) -> str | None:
    """The C++ name an instantiation has: every template argument, defaults and all."""
    spelled: list[str] = []
    for bare, arguments in components:
        if not arguments:
            spelled.append(bare)
            continue
        key = "::".join([*spelled, bare])
        declared = template_defaults(key)
        filled = None if declared is None else _filled(*declared, arguments)
        if filled is None:
            return None
        spelled.append(f"{bare}<{','.join(filled)}>")
    return "::".join(spelled)


def _generic(components: list[tuple[str, list[str]]]) -> type | None:
    """The class a dictionary declared for the template the components name.

    ``DataVector<int>::Inner`` is declared as ``DataVector::Inner``, so the components' bare
    names are what the class is asked for.
    """
    from .declared import find_class

    return find_class("::".join(bare for bare, _arguments_of in components))


def _bindings(components: list[tuple[str, list[str]]]) -> dict[str, str]:
    """Each template parameter of the components' templates, and the argument it stands for."""
    found: dict[str, str] = {}
    spelled: list[str] = []
    for bare, arguments in components:
        spelled.append(bare)
        declared = template_defaults("::".join(spelled))
        if not arguments or declared is None:
            continue
        filled = _filled(*declared, arguments)
        if filled is not None:
            found.update(dict(zip(declared[0], filled, strict=False)))
    return found


def _substituted_class(generic: type, name: str, bindings: Mapping[str, str]) -> type:
    """``generic``'s layout with each template parameter written as its argument."""
    found = generic.__dict__.get("_cxx_layout_")
    if found is None:
        return generic
    bases, fields = found[1], found[2]
    written_bases = tuple(_written(base, bindings) for base in bases)
    written_fields = tuple(
        (member, _written(spelled, bindings), comment, dims)
        for member, spelled, comment, dims in fields
    )
    members = {
        "_cxx_layout_": (name, written_bases, written_fields),
        "__module__": generic.__module__,
    }
    return type(name.rpartition("::")[2] or name, (generic,), members)


def _written(text: Any, bindings: Mapping[str, str]) -> Any:
    """A type name of the template's, with each parameter standing for its argument."""
    if not bindings or not isinstance(text, str):
        return text
    pattern = re.compile(r"\b(" + "|".join(re.escape(each) for each in bindings) + r")\b")
    return pattern.sub(lambda found: bindings[found.group(1)], text)


#: ``TDictionary::EProperty`` and ``EFunctionProperty``, and ``ROOT::EFunctionMatchMode``: the
#: bits and modes ``TMethod::ExtraProperty`` and ``TClass::GetMethodWithPrototype`` answer
#: with. C++ declares them twice - the two enums overlap on purpose - so the ones both name
#: have one value here, and each is a name of the namespace, as ``ROOT::kIsInlined`` is.
kIsClass = 0x00000001
kIsStruct = 0x00000002
kIsUnion = 0x00000004
kIsEnum = 0x00000008
kIsTypedef = 0x00000010
kIsFundamental = 0x00000020
kIsAbstract = 0x00000040
kIsVirtual = 0x00000080
kIsPureVirtual = 0x00000100
kIsUnionMember = 0x00000100
kIsPublic = 0x00000200
kIsProtected = 0x00000400
kIsPrivate = 0x00000800
kIsPointer = 0x00001000
kIsArray = 0x00002000
kIsStatic = 0x00004000
kIsDefault = 0x00008000
kIsReference = 0x00010000
kIsDirectInherit = 0x00020000
kIsCCompiled = 0x00040000
kIsCPPCompiled = 0x00040000
kIsCompiled = 0x00040000
kIsNotReacheable = 0x00080000
kIsConstant = 0x00100000
kIsVirtualBase = 0x00200000
kIsConstPointer = 0x00400000
kIsScopedEnum = 0x00800000
kIsConstexpr = 0x02000000
kIsExplicit = 0x04000000
kIsNamespace = 0x08000000
kIsConstMethod = 0x10000000
kIsUsing = 0x20000000
kIsDefinedInStd = 0x40000000
kIsConstructor = 0x00000001
kIsConversion = 0x00000002
kIsDestructor = 0x00000004
kIsOperator = 0x00000008
kIsInlined = 0x00000010
kIsTemplateSpec = 0x00000020
kExactMatch = 0
kConversionMatch = 1

#: ``TDictionary::EClassProperty``: the bits ``TInterpreter::ClassInfo_ClassProperty`` answers
#: with. ``TClingClassInfo::ClassProperty`` returns 0 for a namespace, an enumeration or a
#: union, and these bits for a class or a struct.
kClassIsValid = 0x00000001
kClassHasExplicitCtor = 0x00000010
kClassHasImplicitCtor = 0x00000020
kClassHasCtor = 0x00000030
kClassHasDefaultCtor = 0x00000040
kClassHasAssignOpr = 0x00000080
kClassHasExplicitDtor = 0x00000100
kClassHasImplicitDtor = 0x00000200
kClassHasDtor = 0x00000300
kClassHasVirtual = 0x00001000
kClassIsAbstract = 0x00002000
kClassIsAggregate = 0x00004000

#: One layout of one class: its checksum, version and elements.
Layout = tuple[int, int, tuple[Element, ...]]
#: The layouts files read so far describe each class with, in the order they were met.
FILE_INFOS: dict[str, list[Layout]] = {}
#: The class version each of those layouts recorded, by class and by the slot it is listed at -
#: ``TStreamerInfo::fOnFileClassVersion``, which is not the slot once a version was already taken
#: (``_free_version``) and is what ROOT matches a checksum against. ``_same_layout`` says so.
RECORDED: dict[str, dict[tuple[int, int], int]] = {}
#: Whether the session described a class **when the first of its layouts was read**: ROOT emulates a
#: class whose members it can lay out and registers that layout before the file's records, so the
#: answer - and not the session's state when the class is printed - decides which layout is current.
#: ``io/stdpair``'s ``2_*_1_*`` families read their files **before** ``#include "cmspair.h"`` and
#: keep the first record's layout; the ``2_*_0_*`` families read after it and get the emulation's.
#: Its values are ``"dictionary"``, ``"declaration"`` or ``None`` - :func:`_describable`.
DESCRIBED: dict[str, str | None] = {}
#: The member offsets a file's layout had **when the file was read**, by class and checksum:
#: ``TStreamerInfo::BuildOld`` lays a file's members out once, as the file is read, and a
#: dictionary or an ``#include`` arriving later does not move them - ``io/stdpair``'s ``2_*_1_*``
#: families read their files before the include and keep ``second`` at 8 where the ``2_*_0_*``
#: families, which read after it, have it at 4.
FROZEN_OFFSETS: dict[tuple[str, int], tuple[int, ...]] = {}

#: The classes a file's layout was reported as disagreeing with the class in memory about -
#: which ROOT warns of once per class, however many files its layouts are read from.
DISAGREED: set[str] = set()
#: The classes a library load re-emulated: ROOT's ``TClass::Update`` runs the emulation again
#: through the collection proxy when a class's element types at last have a dictionary, so
#: ``fStreamerInfo`` holds the class's current layout **twice** - ``roottest``'s ``pairEnumEvo``
#: prints the duplicate as its own ``#N`` block, which is what its own comment calls "it now has
#: duplicated StreamerInfo".
RELOADED: set[str] = set()

#: The classes ROOT **built** a layout for rather than taking a file's: ``TClass::GetStreamerInfo``
#: makes one with ``NewInfo`` and ``TStreamerInfo::Build`` when no record sits at the class's own
#: version, and ``Build`` warns of each member whose class it has no streamer for. Measured on the
#: 6.40 oracle: with ``#include "cmspair.h"`` first and ``aa02.root`` read before ``ab02.root``,
#: the pair's slot 1 holds ``checksum=0xb15d1241`` with ``fOnFileClassVersion`` **0** - built - and
#: ``Build`` warns; with ``ab02.root`` first that slot holds the same checksum with
#: ``fOnFileClassVersion`` 1 - a file's copy - and nothing is built. The warning is once per class.
BUILT: set[str] = set()

#: The classes a program has asked ROOT's streamer information of. Asking registers the class's own
#: layout in ``TClass::fStreamerInfo`` at the slot its version gives it, so a file's layout of that
#: version later meets the class's own there rather than a free slot it takes: ``roottest``'s
#: ``AddVersion-1-6`` asks before it opens anything and is told the layouts differ by checksum,
#: while ``checkWarn``'s second case opens the file first and is told to take the next version.
REGISTERED: set[str] = set()

#: The flat lists of persistent data members built so far, by class: ``BuildRealData`` builds
#: one and ``GetListOfRealData`` hands it back, as ROOT caches it with the class.
REAL_INFOS: dict[str, list[Any]] = {}

#: ``TStreamerElement``'s ``kMissingOffset``: the offset ROOT gives an element of a file's
#: layout it cannot set against the class in memory.
_MISSING_OFFSET = 99999

#: The numeric types a member can be declared with, whose width - and not whose spelling -
#: is what ROOT compares: they are as wide on every machine ROOT builds on.
NUMBERS = frozenset({
    "char", "short", "int", "long", "long long", "float", "double", "bool",
    "unsigned char", "unsigned short", "unsigned int", "unsigned long",
    "unsigned long long",
})  # fmt: skip

#: The dictionaries generated while the program ran, which ``gInterpreter->GenerateDictionary``
#: names: their classes have a ``TClass`` bootstrap from then on, as a loaded library's would.
GENERATED: set[str] = set()
#: Classes known by name until a file, an included header or a dictionary supplies the layout.
FORWARD: set[str] = set()
#: Qualified classes declared in a loaded dictionary header that the selection explicitly omitted.
UNSELECTED_DICT: set[str] = set()
#: Classes for which ``TClass::GetClass`` has already emitted its missing-dictionary warning.
_WARNED_UNSELECTED: set[str] = set()
#: Definitions seen by the interpreter independently of loaded class dictionaries.
INTERPRETED: set[str] = set()

#: The class templates the interpreter has seen, with their parameters and written bases.
CLASS_TEMPLATES: dict[str, tuple[list[str], list[str]]] = {}
#: Default template arguments declared on C++ class templates, by qualified template name.
CLASS_TEMPLATE_DEFAULTS: dict[str, list[str | None]] = {}
#: Template argument counts and defaults declared by ROOT::Meta::Selection.
SELECTIONS: dict[str, tuple[int, list[str | None]]] = {}
#: The original C++ names known for each class once its dictionary has been requested.
_ALTERNATIVES: dict[str, list[str]] = {}
#: Multiple libraries may supply the same dictionary.
PROVIDERS: dict[str, set[str]] = {}

#: The ``TMethod`` objects made for each class of a program's, by the class, and its member
#: function templates: made once, so the one a search answers with is still the one its list
#: holds after a ``GenerateDictionary`` replaces what the interpreter described of it.
METHODS: WeakKeyDictionary[type, list[Any]] = WeakKeyDictionary()
TEMPLATES: WeakKeyDictionary[type, list[Any]] = WeakKeyDictionary()

#: The functions looked up in a class only the interpreter describes, by class: ROOT asks the
#: interpreter for the one a program names and keeps the ``TMethod`` it made, which is what lets
#: a program hold that method across the dictionary that replaces the interpreter's description.
INTERPRETED_METHODS: dict[str, list[TNamed]] = {}

#: What a class's translation says of each of its functions, by position - which is what
#: ``TMethod`` is made of: the name, the return type as written, each parameter's type, whether
#: it is const, static, inline, virtual and a template, and its kind (``function``,
#: ``constructor``, ``destructor`` or ``operator``). A kit class that knows nothing of its C++
#: signatures keeps none, and its methods are found only where no prototype is asked for.
Signature = tuple[str, str, tuple[str, ...], bool, bool, bool, bool, bool, str]

#: The standard containers, whose classes ROOT knows without a dictionary of their own.
CONTAINERS = ("vector", "list", "deque", "map", "multimap", "set", "multiset",
              "unordered_map", "unordered_set", "pair", "array", "forward_list",
              "unordered_multimap", "unordered_multiset", "bitset")  # fmt: skip

#: The standard templates a collection proxy iterates. A ``pair``, an ``array`` and a ``bitset``
#: are containers of a kind but not *collections*: ROOT's ``TClass::GetCollectionProxy`` answers
#: null for them, and a proxy for one has a program fill it element by element as a vector.
COLLECTIONS = (
    "vector", "list", "deque", "map", "multimap", "set", "multiset", "unordered_map",
    "unordered_set", "forward_list", "unordered_multimap", "unordered_multiset",
)  # fmt: skip

#: The members every standard container declares with no argument, which are the functions a
#: lookup in a container - a class only the interpreter describes here - can be answered with:
#: nothing here knows a container's C++ signatures, so a function that takes one is ``nullptr``.
CONTAINER_METHODS = ("clear", "empty", "max_size", "size")

#: The fundamental types, which have no ``TClass``.
FUNDAMENTAL = frozenset({
    "bool", "char", "short", "int", "long", "long long", "float", "double", "unsigned char",
    "unsigned short", "unsigned int", "unsigned long", "unsigned long long", "signed char",
    "void", "Int_t", "Float_t", "Double_t", "Long64_t", "ULong64_t", "Bool_t", "Char_t",
    "Short_t",
})  # fmt: skip

#: ``EDataType::kNumDataTypes``: one past the last code ``TDataType`` describes, which ROOT
#: keeps in the namespace so that a program can ask whether a code it holds is a type at all.
kNumDataTypes = 23

#: The fundamental types ``TDataType`` describes, by their ``EDataType`` code: the name ROOT
#: gives each, how many bytes it is and how it is aligned, which on the 64-bit oracle is its
#: size for these. The codes with nothing here - ``kNoType_t`` 0, ``kOther_t`` -1 and
#: ``kNumDataTypes`` itself - describe no type, and ROOT answers with ``nullptr`` for them.
DATA_TYPES: dict[int, tuple[str, int]] = {
    1: ("char", 1), 2: ("short", 2), 3: ("int", 4), 4: ("long", 8),
    5: ("float", 4), 6: ("counter", 4), 7: ("char*", 8), 8: ("double", 8),
    9: ("Double32_t", 4), 10: ("char", 1), 11: ("unsigned char", 1),
    12: ("unsigned short", 2), 13: ("unsigned int", 4), 14: ("unsigned long", 8),
    15: ("bits", 8), 16: ("long long", 8), 17: ("unsigned long long", 8),
    18: ("bool", 1), 19: ("Float16_t", 2), 20: ("void", 0),
}  # fmt: skip

#: The typedefs that name how many bits a float is stored in - ``Double32_t`` is a ``double``
#: written as a float, ``Float16_t`` a ``float`` written in 16 bits - spelled as the type
#: they are, which is the only spelling the translation keeps of them.
PRECISION = {"Double32_t": "double", "Float16_t": "float"}

#: ``kIsTObject`` and the other bits ``TClass::Property`` and ``GetState`` answer with.
K_IS_TOBJECT = 0x00008000
#: ``TClass::EState``: ``kInterpreted``, a class the interpreter describes and no dictionary
#: does, and ``kHasTClassInit`` - ROOT's ``kLoaded`` too - one a dictionary describes.
K_INTERPRETED = 3
K_HAS_TCLASS_INIT = 4


def reload_emulated() -> None:
    """A library has been loaded: each class nothing in memory describes is emulated again.

    ROOT's ``TClass::Update`` re-reads an emulated class when the classes its members hold arrive
    with a dictionary - ``R__ForceReload`` in the collection proxy, which ``pairEnumEvo``'s own
    comment names - so the class's current layout is registered a **second time** and
    ``fStreamerInfo`` holds it at two indices. A class the session already describes in memory is
    not re-emulated, and one no file has described has nothing to re-emulate.
    """
    for name in FILE_INFOS:
        if TClass(name)._layout() is None:
            RELOADED.add(name)
            _thaw(name)


def _thaw(name: str) -> None:
    """A class re-emulated lays its members out again, so the offsets its files were read with go.

    ``TClass::Update`` runs ``BuildOld`` a second time on every layout of a class it re-emulates,
    and that second run is the one that knows the classes the load has just described - which is
    why ``io/stdpair``'s ``0_*_1_1``/``1_*_1_1`` families, which read their files **before** the
    library load, print ``second offset= 4`` and not the 8 the read alone would have given it.
    """
    for key in [key for key in FROZEN_OFFSETS if key[0] == name]:
        del FROZEN_OFFSETS[key]


def note_declarations(source: str, module: dict[str, Any]) -> None:
    """Record a successful interpreter declaration independently of dictionary loading."""
    FORWARD.update(re.findall(r"(?m)^\s*(?:class|struct)\s+(\w+)\s*;", source))
    for name, cls in module.items():
        if isinstance(cls, type) and "_cxx_layout_" in vars(cls):
            INTERPRETED.add(_known_as(str(getattr(cls, "__cpp_name__", name))))


def global_function_template(name: str) -> Any:
    """The ``TFunctionTemplate`` for the function template a declaration made at global scope
    under ``name``, or nothing when the session has no such template.

    ROOT keeps a macro's own functions in the interpreter's table, which is what
    ``TROOT::GetFunctionTemplate`` searches before it searches the classes; a declaration here
    leaves them in the namespace it translated to, which is what :data:`DECLARED` is.
    """
    from ...cppstd.objects import function_template

    made = DECLARED.get(str(name))
    return TFunctionTemplate(str(name)) if isinstance(made, function_template) else None


def remove_provider(provider: str) -> None:
    """Unloading the last provider returns an included class to interpreted state."""
    for name in list(PROVIDERS):
        owners = PROVIDERS[name]
        owners.discard(provider)
        if not owners:
            GENERATED.discard(name)
            del PROVIDERS[name]


def note_generated_dictionary(classes: Any, provider: str = "") -> None:
    """Note the classes ``gInterpreter->GenerateDictionary`` was asked for - a semicolon
    separated list of names - as having a dictionary from then on.

    Nothing is compiled here, so what a dictionary adds to a class this kit already builds is
    that ``TClass`` reports it as one a dictionary describes, which is what a program asking
    for a dictionary and then asking the state of the class checks for.

    A dictionary arriving for a class a file has already described is ROOT's
    ``TClass::PostLoadCheck``: :func:`_post_load_check` says what the two layouts disagree
    about, which the file could not have said itself - the class had no dictionary when it
    was read.
    """
    for name in str(classes).split(";"):
        if name.strip():
            known = _known_as(name)
            GENERATED.add(known)
            PROVIDERS.setdefault(known, set()).add(provider)
            _post_load_check(known)


def note_compiled_classes(classes: Any) -> None:
    """Note the classes a compiled library defines - a semicolon separated list of names -
    as ones ``TClass`` now holds a ``ClassDef`` of, without claiming a dictionary for them.

    ROOT keeps those two apart: a class a library compiled is one ``TClass`` describes with the
    library's version and checksum, and it is a *dictionary* only if rootcling was asked to
    write one for I/O. ACLiC compiles every class its translation unit declares, the headers it
    ``#include`` s included, so a class of an included header whose layout a file described at
    another checksum is the disagreement ``TClass::PostLoadCheck`` reports - ``roottest``'s
    ``meta/evolution/checkWarn0`` reads ``data1.root`` and then loads a macro over a header
    declaring the class again - whether or not the class was selected for I/O.

    Asking ``TClass`` for its state still answers ``kInterpreted`` for such a class, which is
    what ``roottest``'s ``meta/tclass/execInterpClassNew`` checks: nothing was generated here, so
    nothing is claimed.
    """
    for name in str(classes).split(";"):
        if name.strip():
            _post_load_check(_known_as(name))


def _post_load_check(name: str) -> None:
    """``TClass::PostLoadCheck``: the class's dictionary has arrived, so the layouts a file
    gave it can at last be held against the class in memory.

    A class a file described while it had no dictionary kept the file's layout as that
    version's - it was the only description there was - so a dictionary of the same version
    with another checksum is the class having been changed since, and ROOT says so once per
    class: ``roottest``'s ``checkWarn0`` reads ``data1.root`` and then ``.L data2.C+`` and is
    warned, where ``checkWarn2`` loads the class first and is warned as the file opens.

    Only a class a file has described is looked at, so loading a dictionary computes nothing
    about the classes no file has read: what a class's layout costs is its writer's knowledge
    of every type it holds, which is asked for when it is written, not when it is loaded.
    """
    mine = TClass(name)._layout() if name in FILE_INFOS else None
    if mine is None or name in DISAGREED:
        return
    on_file = _layout_of_version(name, mine)
    if on_file is None or not TClass(name)._versioned():
        return
    _post_load_warnings(name, mine, on_file)


def _layout_of_version(name: str, mine: Layout) -> Layout | None:
    """The layout a file gave ``name`` of the version the class in memory has, if its
    checksum is not the class's own - the disagreement ``PostLoadCheck`` is about."""
    return next(
        (info for info in FILE_INFOS.get(name, []) if info[1] == mine[1] and info[0] != mine[0]),
        None,
    )


def _post_load_warnings(name: str, mine: Layout, on_file: Layout) -> None:
    """The two warnings ROOT prints for a dictionary that arrives after the class's file
    layouts were read: ``TClass::PostLoadCheck``, that the file's version of the class is not
    the one in memory, and ``TStreamerInfo::CompareContent``, which lists the members the
    file's layout has and the class in memory does not declare - ``int myvar_one; //`` beside
    ``double mydouble_two; //``.

    The file's layout stays the version's current one, as ROOT keeps it, so what the class's
    streamer information lists afterwards is the file's, which is why ``checkWarn0`` prints
    ``myvar_one`` after loading the class that declares ``mydouble_two``.
    """
    DISAGREED.add(name)
    message(
        "Warning",
        "TClass::PostLoadCheck",
        "\n   The StreamerInfo version %d for the class %s which was read\n"
        "   from a file previously opened has the same version as the active class\n"
        "   but a different checksum. You should update the version to ClassDef(%s,%d).\n"
        "   Do not try to write objects with the current class definition,\n"
        "   the files will not be readable.\n",
        on_file[1],
        name,
        name,
        on_file[1] + 1,
    )
    message(
        "Warning",
        "TStreamerInfo::CompareContent",
        "The following data member of\nthe in-memory layout version %d of class '%s' "
        "is missing from \nthe on-file layout version %d:\n   %s",
        on_file[1],
        name,
        mine[1],
        "\n   ".join(_declaration(element) for element in _lost(mine, on_file)),
    )


def _lost(mine: Layout, on_file: Layout) -> list[Element]:
    """The members a file's layout records that the class in memory declares by other names,
    which is what ``CompareContent`` lists as missing."""
    declared = {element[1] for element in mine[2]}
    return [element for element in on_file[2] if element[1] not in declared]


#: Default GenVector coordinate tag omitted by ``TClassEdit`` normalisation.
_DEFAULT_COORD_TAG = ",ROOT::Math::DefaultCoordinateSystemTag>"


def _known_as(name: str) -> str:
    """The name a class is known by: the type normalised, without ``std::``, as ROOT keeps the
    one name for a class whatever spelling it was asked for with.

    ``TClassEdit::GetNormalizedName`` is the function ROOT registers a class under, and it is
    what ``TClass::GetClass`` answers with - including a type's own ``const`` in front, so a
    ``vector<Data<int const> >`` is asked for and answered as ``vector<Data<const int> >``.
    """
    text = normal_name(name)
    if _DEFAULT_COORD_TAG in text:
        text = normal_name(text.replace(_DEFAULT_COORD_TAG, ">"))
    if CLASS_TEMPLATE_DEFAULTS and "<" in text:
        text = _expand_template_defaults(text)
    return text


def _append_template_defaults(head: str, args: list[str], defaults: list[str | None]) -> None:
    """Append substituted default arguments for omitted template parameters of ``head``."""
    params = CLASS_TEMPLATES.get(head, ([], []))[0]
    for default in defaults[len(args) :]:
        if not default:
            break
        bound = _substituted(default, dict(zip(params, args, strict=False)))
        needs_brackets = bound in CLASS_TEMPLATE_DEFAULTS and "<" not in bound
        args.append(f"{bound}<>" if needs_brackets else bound)


def _expand_template_defaults(text: str, depth: int = 0) -> str:
    """Expand omitted C++ default template arguments recursively (up to depth 8)."""
    head = text.partition("<")[0]
    defaults = CLASS_TEMPLATE_DEFAULTS.get(head) if depth < 8 else None
    if defaults is None:
        return text
    from ...cppstd.typenames import parse

    args = [str(arg) for arg in parse(text).arguments if str(arg)]
    _append_template_defaults(head, args, defaults)
    expanded = [_expand_template_defaults(arg, depth + 1) for arg in args]
    return normal_name(f"{head}<{','.join(expanded)}>") if expanded else text


def forget_dictionaries() -> None:
    """A fresh session's state: the dictionaries a library gave are not there any more."""
    GENERATED.clear()
    SELECTED_INSTANCES.clear()
    FORWARD.clear()
    UNSELECTED_DICT.clear()
    _WARNED_UNSELECTED.clear()
    LOADED_CLASSES.clear()
    INTERPRETED.clear()
    CLASS_TEMPLATES.clear()
    CLASS_TEMPLATE_DEFAULTS.clear()
    SELECTIONS.clear()
    _ALTERNATIVES.clear()
    PROVIDERS.clear()
    NATIVE_CLASSES.clear()
    PCM_CLASSES.clear()
    _FOUND_CLASSES.clear()
    REGISTERED.clear()


def note_file_infos(
    infos: list[tuple[str, Layout]], source: Any = None, *, preserve_order: bool = False
) -> None:
    """Note the layouts a file describes its classes with, as opening it makes ROOT do.

    A layout already met, by its checksum, is not noted again, nor is one the class in memory
    has: a class with ``ClassDef`` by its version, one without by its checksum. A class
    nothing in memory describes is emulated from its files, and ROOT numbers its layouts as
    they come, so a second layout of a version already taken gets the next number - but a layout
    the file numbered itself keeps its own, which is how a version a class wrote twice is the
    collision ``TStreamerInfo::BuildCheck`` warns about rather than a second entry.

    ``source`` is the file they were read from - the source itself, or its name - which the
    ``BuildCheck`` warning names, so a layout of a version the class has in memory but of a
    different checksum is reported where ROOT reports it: as the file is opened. Opening a
    file notes its layouts without naming it, so the name is then the one
    :mod:`xrdroot.streamers` read them from.
    """
    origin = _origin(source)
    for name in _warning_names(infos, preserve_order):
        if name not in FILE_INFOS and _undictionaried(name):
            message("Warning", "TClass::Init", "no dictionary for class %s is available", name)
    for name, (checksum, version, elements) in infos:
        _note_layout(name, checksum, version, elements, origin)
    for name in dict.fromkeys(name for name, _layout in infos):
        # Every layout this file describes is noted, so the class's own is looked at once the file
        # has said all it knows - a record already met still moves which layout sits where.
        _note_built(name)


def _note_layout(
    name: str, checksum: int, version: int, elements: tuple[Element, ...], origin: str
) -> None:
    """Note one layout a file describes at the slot ROOT gives it, unless it is one met already
    or one ROOT keeps another layout of."""
    #: What the layout says about the class is worked out when it is first met and only then:
    #: a file of a few branches describes the same two dozen classes at every open, and a
    #: program that opens a thousand files would otherwise measure every one of them again.
    if name not in DESCRIBED:
        DESCRIBED[name] = _describable(name, elements)
    if (name, checksum) not in FROZEN_OFFSETS:
        FROZEN_OFFSETS[(name, checksum)] = _accumulated([element_of(e) for e in elements])
    on_file: Layout = (checksum, version, elements)
    if any(_same_layout(name, found, on_file) for found in FILE_INFOS.get(name, [])):
        return
    held = FILE_INFOS.setdefault(name, [])
    slot = _free_version(name, version, {found[1] for found in held})
    seated = _seated(name, slot, held)
    if seated is not None:
        # ROOT's slot already holds a layout, so the file's is dropped rather than listed
        _unseated(name, slot, seated, on_file, origin)
    elif _reserved(name, slot, on_file, origin):
        # ROOT takes the file's layout as the class's version's, its own not being built yet
        _record(name, slot, on_file)
    elif not _in_memory(name, checksum, version):
        _record(name, slot, on_file)


def _record(name: str, slot: int, on_file: Layout) -> None:
    """File a layout at the slot ROOT lists it at, remembering the version it recorded there."""
    FILE_INFOS[name].append((on_file[0], slot, on_file[2]))
    RECORDED.setdefault(name, {})[(slot, on_file[0])] = on_file[1]


def _note_built(name: str) -> None:
    """Warn of the members ``TStreamerInfo::Build`` cannot save, where ROOT builds a class's layout.

    A class only an ``#include`` declares has no layout of its own here, so ROOT's is read off the
    file's spelled copy of it (:meth:`TClass._file_layout`). When no file recorded a layout **at**
    the class's own version, that copy is ROOT's own ``Build``ed one - the state the 6.40 oracle
    shows as ``fOnFileClassVersion`` 0 - and ``Build`` warns of every member whose class answers
    with no streamer: ``pairEnumEvo``'s ``edm::Ref<...>`` member ``second``, which the ``#include``
    declares and nothing writes (``io/io/src/TStreamerInfo.cxx``). A member whose element is a
    number's code is no class at all - the pair's enumeration - and is passed over silently.
    """
    if name in BUILT or DESCRIBED.get(name) != "declaration":
        return
    own = TClass(name)._file_layout()
    if own is None or _recorded_at(name, own):
        return
    BUILT.add(name)
    for element in own[2]:
        if element[3] >= _OBJECT_TYPE and not _streams(element[8]):
            message("Warning", "TStreamerInfo::Build",
                    '%s: %s has no streamer or dictionary, data member "%s" will not be saved',
                    name, element[8], element[1])  # fmt: skip


def _recorded_at(name: str, own: Layout) -> bool:
    """Did a file record the class's own layout **at** the version the class gives it?

    The slot a layout is listed at is not the version it recorded (``_free_version`` renumbers),
    so the question is asked of the records themselves: ``pairEnumEvo``'s ``2_*_0_1`` order has
    ``aa02.root`` record ``0xb5fb752`` at version 1 and ``ab02.root`` ``0xb15d1241`` at version 2,
    so no record of the class's own ``0xb15d1241`` at version 1 exists - ROOT built it - while the
    ``2_*_0_0`` order reads ``ab02.root`` first and does have one.
    """
    return any(
        int(checksum) == int(own[0]) and int(version) == int(own[1])
        for checksum, version, _elements in FILE_INFOS.get(name, [])
    )


def _warning_names(infos: list[tuple[str, Layout]], preserve_order: bool) -> list[str]:
    """Class names in warning order: on-file order for real ROOT files, else derived-first."""
    if preserve_order:
        return list(dict.fromkeys(name for name, _layout in infos))
    return _as_root_lists_them(infos)


def _as_root_lists_them(infos: list[tuple[str, Layout]]) -> list[str]:
    """The classes a file describes, in the order ROOT warns of them: a class before the
    classes its layout is built on.

    ROOT registers a class's streamer information as it first streams an object of it, and a
    base's after the derived class's - ``roottest/root/io/tree``'s ``write.C`` streams a
    ``TEmcl``, whose base is ``TPhysObj``, so the file ROOT wrote lists ``TEmcl`` first and
    ``missingClass.ref`` names it first. The writer here lays a base down before its derived
    class, which is ROOT's order read backwards, so the order ROOT would have read is worked
    out from the layouts: a class whose base the file lists before it is warned of first, and
    the base with it.
    """
    bases = {}
    for name, (_sum, _version, elements) in infos:
        bases[name] = _bases_of(elements)
    deferred: set[str] = set()
    for found in bases.values():
        deferred.update(found)
    order: list[str] = []
    warned: set[str] = set()
    for name, _layout in infos:
        if name not in deferred:
            _warn_order(name, bases, order, warned)
    for name, _layout in infos:
        _warn_order(name, bases, order, warned)
    return order


def _bases_of(elements: tuple[Element, ...]) -> list[str]:
    """The classes a layout is built on: the names of its ``TStreamerBase`` elements."""
    found = []
    for element in elements:
        if element[0] == "TStreamerBase":
            found.append(element[1])
    return found


def _warn_order(name: str, bases: dict[str, list[str]], order: list[str],
                warned: set[str]) -> None:  # fmt: skip
    """``name``, then the classes its layout is built on, each once - which is the order a
    file ROOT wrote lists them in."""
    if name in warned:
        return
    warned.add(name)
    order.append(name)
    for base in bases.get(name, ()):
        _warn_order(base, bases, order, warned)


def _origin(source: Any) -> str:
    """Which file the layouts came from, for the warning that names it."""
    if source is not None:
        return str(getattr(source, "name", source) or "")
    from ...streamers import LAST_SOURCE

    return LAST_SOURCE


def _describable(name: str, elements: tuple[Element, ...]) -> str | None:
    """How the session described the class when this layout was read - and so how ROOT laid it out.

    ``"dictionary"`` is a **library** whose LinkDef selected the class's member types: ROOT emulates
    the class, so its own layout is the *emulated* spelling. ``"declaration"`` is an ``#include``:
    the class is laid out from the declaration, so its own layout is the *mapped* one. ``None`` is
    nothing at all, and the class is made from the file's first record.
    """
    if _dictionaried(name):
        return None
    if not any(_describing(element) for element in elements):
        return None
    if any(_dictionaried(element[8]) for element in elements):
        return "dictionary"
    return "declaration"


def _describing(element: Element) -> bool:
    """Is the type this element names one the session describes *as a class*?

    A number is no evidence either way - every emulation can lay one out - so only a member whose
    type a dictionary, a template or the interpreter answers for says the session described the
    class. ``io/stdpair``'s pair has ``edm::Ref`` there and a bare enumeration, and ``pair<int,
    string>`` has ``string``, which this kit models.
    """
    if _bare_type(element[8]) in PLAIN_TYPES:
        return False
    return _has_dictionary(element[8]) or _dictionaried(element[8])


def _dictionaried(name: str) -> bool:
    """Has a **library** the session loaded a dictionary of this type, or of the template it is?

    A library's dictionary names the classes its LinkDef selected under the plain name the class
    is declared by - ``Ref`` for ``edm::Ref<...>`` - so the last component of the type's head is
    the name to ask. A declaration the interpreter holds is *not* one of these: :func:`_answers`
    counts it, because a member's alignment is the class's own once anything describes it, but a
    header an ``#include`` read is no dictionary and ROOT does not emulate its classes.
    """
    bare = _bare_type(name)
    head = bare.split("<", 1)[0].strip()
    names = dict.fromkeys((bare, head, head.split("::")[-1]))
    return any(each in GENERATED for each in names)


def _emulated_spelling(elements: tuple[Element, ...]) -> bool:
    """Is every element of a layout one an emulation built?

    ``R__CreateEmulatedElement`` titles what it makes ``Emulation`` - the one title
    ``pairEnumEvo``'s ``printElements`` leaves alone - and a layout whose elements all carry it is
    the layout ROOT's emulation of the class writes.
    """
    return bool(elements) and all(element[2] == "Emulation" for element in elements)


def _same_layout(name: str, held: Layout, on_file: Layout) -> bool:
    """Is a layout a file describes one the class already holds, rather than one of its own?

    ``TStreamerInfo::BuildCheck`` decides which slot of ``TClass::fStreamerInfo`` a layout read
    from a file belongs to, and it looks the layout up differently by what the session knows of
    the class. Nothing in memory describing it, a layout the file left **unversioned** (or any
    layout of a ``pair``, which ROOT never trusts the version of) is looked for **by checksum**,
    and only against an entry the file recorded unversioned too - so ``io/stdpair``'s
    ``ab02.root``, which records the pair at version 1 and again at version 2, followed by
    ``aa02.root``, which records the version 2 layout as version 1, leaves the array holding
    that layout **twice**, at two slots, which ``pairEnumEvo`` prints as the ``#2`` and ``#3``
    blocks of its ``4_*_*_0`` families. A layout the file numbered itself is looked for at that
    version instead. A class the session describes is looked up by its version throughout, and a
    second checksum of that version is the ``PostLoadCheck`` warning rather than a second entry.
    """
    if held[0] != on_file[0]:
        return False
    if not _emulated(name):
        return True
    if on_file[1] >= 2 and not _synthetic_pair(name):
        return held[1] == on_file[1]
    return RECORDED.get(name, {}).get((held[1], held[0]), held[1]) <= 1


def _renamed(mine: Layout, named: set[str], index: int) -> Element | None:
    """The class's member a file's member is set against when the two spell it differently.

    ROOT pairs the members of two layouts of a version by where they come rather than by
    name, so ``roottest``'s ``checkWarn`` reads a file whose ``int myvar_one`` the class in
    memory declares as ``double mydouble_two`` and is told the two differ. A member the file
    names is only ever set against the class's member of that name, so a name both layouts
    have is never paired here.
    """
    if index >= len(mine[2]) or mine[2][index][1] in named:
        return None
    return mine[2][index]


def _differs(on_file: Element, mine: Element) -> bool:
    """Is one member, as the file records it and as the class in memory declares it, one ROOT
    would report?"""
    theirs, ours = _spelled(on_file[8]), _spelled(mine[8])
    # Old writers can give Bool_t a four-byte memory size. Both kBool streams use one byte.
    if theirs == ours == "bool" and on_file[3] == mine[3] == 18:
        return False
    if theirs in NUMBERS and ours in NUMBERS:
        return on_file[4] != mine[4]
    return theirs != ours


def _spelled(typename: str) -> str:
    """A type name with ROOT's numeric typedefs resolved, ``UChar_t*`` being
    ``unsigned char*``."""
    base = typename.rstrip("*")
    return TYPEDEFS.get(base, base) + typename[len(base) :]


def _seated(name: str, slot: int, held: list[Layout]) -> Layout | None:
    """The layout ROOT finds where a file's would go: one a file recorded at that slot already,
    or the class's own where a program has asked for its streamer information, since ROOT
    registers that layout at the slot the class's version gives it and keeps it there.

    A class in memory that versions nothing is looked up by checksum instead, and a record whose
    checksum matches none of those takes a free slot rather than a layout's place - which is why
    ``checkWarn``'s unversioned ``data``, a class of the same files, is listed without a word.
    """
    if not TClass(name)._versioned():
        return None
    for found in held:
        if found[1] == slot:
            return found
    mine = TClass(name)._layout()
    if mine is None or slot != mine[1] or name not in REGISTERED:
        return None
    return mine


def _unseated(name: str, slot: int, seated: Layout, on_file: Layout, origin: str) -> None:
    """``TStreamerInfo::BuildCheck`` where a file's layout meets one ROOT holds at its slot: the
    layout already there stays, and ROOT says once per class why the file's was not listed."""
    if name in DISAGREED:
        return
    if _same_content(seated, on_file):
        # the two layouts read alike, so ROOT keeps the one it holds and says nothing
        return
    DISAGREED.add(name)
    _unseated_warning(name, slot, seated, origin)
    _compare_content(name, slot, seated, on_file)


def _unseated_warning(name: str, slot: int, seated: Layout, origin: str) -> None:
    """The wording of that warning. A record the class never versioned, made to give way to one
    it did, is a class ROOT calls transitional: too many unversioned layouts have been loaded
    for the versioned ones to be read. Any other collision is the two layouts' checksums."""
    if _transitioned(name, slot, seated):
        message(
            "Warning",
            "TStreamerInfo::BuildCheck",
            "\n   The class %s transitioned from not having a specified class version\n"
            "   to having a specified class version (the current class version is %d).\n"
            "   However too many different non-versioned layouts of the class have been\n"
            "   loaded so far.  This prevent the proper reading of objects written with\n"
            "   the class layout version %d, in particular from the file:\n"
            "   %s.\n"
            "   To work around this issue, load fewer 'old' files in the same ROOT session.",
            name,
            TClass(name).GetClassVersion(),
            slot,
            origin,
        )
    elif origin:
        message(
            "Warning",
            "TStreamerInfo::BuildCheck",
            "\n   The StreamerInfo for version %d of class %s read from the file %s\n"
            "   has a different checksum than the previously loaded StreamerInfo.\n"
            "   Reading objects of type %s from the file %s\n"
            "   (and potentially other files) might not work correctly.\n"
            "   Most likely the version number of the class was not properly\n"
            "   updated [See ClassDef(%s,%d)].",
            slot,
            name,
            origin,
            name,
            origin,
            name,
            slot,
        )


def _transitioned(name: str, slot: int, seated: Layout) -> bool:
    """Did the layout ROOT holds record itself as version 1 at a slot that is not 1 - the state
    ROOT calls a transitional class, gone from unversioned to versioned?"""
    recorded = RECORDED.get(name, {}).get((slot, seated[0]), seated[1])
    return slot != 1 and recorded == 1


def _reserved(name: str, slot: int, on_file: Layout, origin: str) -> bool:
    """``TStreamerInfo::BuildCheck`` where a file's layout takes the slot the class's own version
    leaves free: ROOT keeps the file's as that version's - the class's own is not built yet - and
    says the class should be given the next version, unless the members compare alike after all."""
    mine = TClass(name)._layout()
    if mine is None or not _reserved_slot(name, mine, slot, on_file, origin):
        return False
    if _same_content(mine, on_file):
        return False
    DISAGREED.add(name)
    message(
        "Warning",
        "TStreamerInfo::BuildCheck",
        "\n   The StreamerInfo of class %s read from file %s\n"
        "   has the same version (=%d) as the active class but a different checksum.\n"
        "   You should update the version to ClassDef(%s,%d).\n"
        "   Do not try to write objects with the current class definition,\n"
        "   the files will not be readable.\n",
        name,
        origin,
        slot,
        name,
        slot + 1,
    )
    _compare_content_by_name(name, slot, mine, on_file)
    return True


def _reserved_slot(name: str, mine: Layout, slot: int, on_file: Layout, origin: str) -> bool:
    """Is the layout the file holds the class's own version's, the slot free for it?

    Only a class that declares a ``ClassDef`` has a layout of its own to compare a file's with:
    a class a header merely declares is foreign, and ROOT emulates its members from the file
    itself, so nothing disagrees - ``datamodelevolution``'s ``test3`` opens a file of four such
    classes and reads one of them without a word about the rest.
    """
    return (bool(origin) and name not in DISAGREED and not TClass(name).IsForeign()
            and TClass(name)._versioned()
            and slot == mine[1] and mine[0] != on_file[0])  # fmt: skip


def _same_content(mine: Layout, on_file: Layout) -> bool:
    """Would ``CompareContent`` find the two layouts alike? ROOT compares their content with its
    warning off and says nothing where the members agree, whatever the checksums answer - set
    against the class in memory by name, as it is when it is handed the class."""
    here = {element[1]: element for element in mine[2]}
    for element in on_file[2]:
        ours = here.get(element[1])
        if ours is None or _differs(element, ours):
            return False
    return not _lost(on_file, mine)


def _declaration(element: Element) -> str:
    """How ``CompareContent`` spells a member: its type and name, then the comment after it -
    ``int a; //``."""
    member = TStreamerElement(element)
    return f"{member.GetTypeName()} {member.GetFullName()}; //{member.GetTitle()}"


def _compare_content(name: str, slot: int, seated: Layout, on_file: Layout) -> None:
    """``TStreamerInfo::CompareContent`` against a layout ROOT holds at a file's slot: the two are
    set against each other by the **place** their members come in, so a place both fill with
    different members differs, and a place only the file fills is one the class is missing."""
    named = {element[1] for element in on_file[2]}
    here = {element[1]: element for element in seated[2]}
    for index, element in enumerate(on_file[2]):
        ours = here.get(element[1]) or _renamed(seated, named, index)
        if ours is None:
            _missing_message(name, slot, element)
        elif element[1] != ours[1] or _differs(element, ours):
            _differs_message(name, slot, element, ours)


def _compare_content_by_name(name: str, slot: int, mine: Layout, on_file: Layout) -> None:
    """``CompareContent`` against the class in memory, set against it by **name**: ROOT walks the
    file's members and stops at the first the class does not declare or declares otherwise."""
    here = {element[1]: element for element in mine[2]}
    for element in on_file[2]:
        ours = here.get(element[1])
        if ours is None:
            _missing_message(name, slot, element)
            return
        if _differs(element, ours):
            _differs_message(name, slot, element, ours)
            return


def _missing_message(name: str, slot: int, element: Element) -> None:
    """The warning for a member of the file's layout the class in memory does not declare - the
    one member VOID's ``CompareContent`` sets out without a counterpart, which it names by the
    class's version because that is the version the file's layout is read at."""
    message(
        "Warning",
        "TStreamerInfo::CompareContent",
        "The following data member of\nthe in-memory layout version %d of class '%s' "
        "is missing from \nthe on-file layout version %d:\n   %s",
        slot,
        name,
        slot,
        _declaration(element),
    )


def _differs_message(name: str, slot: int, theirs: Element, ours: Element) -> None:
    """The warning for a member both layouts have and record differently, the two declarations one
    above the other: the file's first, as ROOT prints them."""
    message(
        "Warning",
        "TStreamerInfo::CompareContent",
        "The following data member of\nthe on-file layout version %d of class '%s' "
        "differs from \nthe in-memory layout version %d:\n   %s\nvs\n   %s",
        slot,
        name,
        slot,
        _declaration(theirs),
        _declaration(ours),
    )


#: The room ROOT's ``TClass::fStreamerInfo`` has before it grows - measured on the 6.40 oracle,
#: whose ``GetStreamerInfos()->GetSize()`` is 13 for a class of two layouts and 15 for ``TH1F``.
STREAMER_INFO_SLOTS = 13


def _accumulated(elements: list[Any]) -> tuple[int, ...]:
    """Each element's offset in a layout ROOT accumulates for a class it emulates.

    ``TStreamerInfo::BuildOld``'s ``offset = AlignUp(offset, element->GetAlignment());
    SetOffset(offset); offset += element->GetSize()`` (``io/io/src/TStreamerInfo.cxx``), measured
    on the 6.40 oracle: the pair's enum is at 0 and the 24-byte ``edm::Ref`` at 4 where the session
    knows the class, and at 8 where it does not.
    """
    found: list[int] = []
    offset = 0
    for element in elements:
        size = element.GetSize()
        offset += -offset % _alignment_of(element, size)
        found.append(offset)
        offset += size
    return tuple(found)


def _alignment_of(element: Any, size: int) -> int:
    """An element's alignment, as ROOT lays it out.

    Eight for a container - the 6.40 oracle puts a ``pair<int,string>``'s ``string`` at 8 - and for
    a class **no dictionary has declared**, which is ROOT's own emulated guess; four for a class
    the session knows, because a compiled class's alignment is its own (the oracle's ``edm::Ref``
    sits at 4 once the library that declares it is loaded and at 8 when nothing has been); and one
    for a one-byte member. Measured in round 114 from the ``io/stdpair`` refs: the twelve families
    whose run loads no dictionary say ``offset= 8`` and the twenty-eight that load one say ``4``.
    """
    if isinstance(element, TStreamerSTL):
        return 8
    if size == 1:
        return 1
    if isinstance(element, (TStreamerBasicType, TStreamerBasicPointer, TStreamerLoop,
                            TStreamerString, TStreamerBase)):  # fmt: skip
        return 4
    return 4 if _has_dictionary(element.GetTypeName()) else 8


def _free_version(name: str, version: int, taken: set[int]) -> int:
    """The version to list ``name``'s next layout at, given the ones already taken.

    A file written by a class the library has a version of its own for says version 1 - ROOT
    records what the class was before ``RootClassVersion`` gave it a number - so the layout
    belongs above the in-memory one. A class nothing describes is emulated from its files and
    ROOT numbers its layouts as they come, so a version already taken gets the next number -
    but only for a layout the file left unnumbered, since one the file numbered itself keeps
    that number and a version taken twice is the collision ``BuildCheck`` keeps the first for.
    """
    current = TClass(name)._layout()
    if current is not None and current[1] > 1 and version <= 1:
        taken.add(current[1])
        return next(number for number in range(1, len(taken) + 2) if number not in taken)
    if version >= 2:
        return version
    return max(taken) + 1 if version in taken and _emulated(name) else version


def _in_memory(name: str, checksum: int, version: int) -> bool:
    """Is a layout of ``name`` the one the class in memory has - its version for a class with
    ``ClassDef``, its checksum for one without?"""
    known = TClass(name)
    current = known._layout()
    if current is None:
        return False
    return current[0] == checksum if known.IsForeign() else current[1] == version


def _emulated(name: str) -> bool:
    return TClass(name)._layout() is None


#: How a class's enum constant is spelled: ``kSomething`` or ``ALL_CAPS``, and a number.
_CONSTANT = re.compile(r"^(?:k[A-Z]\w*|[A-Z][A-Z0-9_]*)$")


def _is_constant(name: str, value: Any) -> bool:
    """Is this class attribute one of C++'s enum constants - a name and a number?"""
    return bool(_CONSTANT.match(name)) and isinstance(value, int) and not isinstance(value, bool)


def _undictionaried(name: str) -> bool:
    """Has nothing here a dictionary of the class ``name`` - neither the program nor ROOT -
    which ROOT warns of when a file it opens describes one?"""
    if _synthetic_pair(name) or name.removeprefix("std::").startswith("tuple<"):
        # A ``pair`` is warned of when nothing in the session answers for it: ``roottest``'s
        # ``pair<reco::Muon::MuonTrackType,edm::Ref<...> >`` is warned of in the twelve families
        # that load no dictionary and silent in the twenty-eight that load one, and a pair of a
        # number and a string - which ``winfo`` models - is never warned of. Measured in round 114.
        return not any(_has_dictionary(each) for each in _arguments(name))
    if _template(name):
        return False
    if _has_dictionary(name) or _pair_base(name) or _instantiable(name) or _modelled(name):
        return False
    return TClass(name)._class() is None


#: The C++ types whose layout is a number's: a dictionary answers for them without one.
PLAIN_TYPES = FUNDAMENTAL | NUMBERS

#: ``TVirtualStreamerInfo::kObject``, the lowest code an element that names a **class** has; every
#: code below it is a number's, so a member spelled with one is no class and no streamer is asked
#: for it - ``pairEnumEvo``'s enumeration is ``type= 3`` while its ``edm::Ref`` member is ``62``.
_OBJECT_TYPE = 61


def _streams(name: str) -> bool:
    """Has this session a **streamer** for the class ``name`` - a layout or a model of its own?

    ``TStreamerInfo::Build`` asks ``clm->GetStreamer()`` and ``clm->IsLoaded()``: a class a header
    only *declares* answers neither, so ROOT warns that the member will not be saved - which is
    what ``cmspair.h``'s ``edm::Ref<...>`` gets while its own template arguments are still known
    here. A number needs no streamer and a ``pair`` is never emulated one.
    """
    bare = _bare_type(name)
    return bare in PLAIN_TYPES or bare in INFOS or _modelled(bare) or _synthetic_pair(bare)


def _bare_type(name: str) -> str:
    """A type as a declaration writes it, with its ``const``, pointers and references off."""
    text = name.strip().removeprefix("const").strip()
    while text and text[-1] in "*&":
        text = text[:-1].strip()
    return text


def _has_dictionary(name: str) -> bool:
    """Has this session a dictionary for the type ``name``?

    A number needs none; a class ``winfo`` describes has one; one a library the session **loaded**
    declared has one - and a template instance has one through its template, which is how
    ``cmspair.h``'s ``edm::Ref<...>`` answers. A class the session has never heard of is laid out
    as ROOT's own emulated guess, which is why the twelve families of ``io/stdpair`` that load no
    dictionary say ``offset= 8`` and the twenty-eight that load one say ``4`` (measured in round
    114 off the refs themselves).
    """
    bare = _bare_type(name)
    head = bare.split("<", 1)[0].strip()
    return any(_answers(each) for each in dict.fromkeys((bare, head)))


def _answers(name: str) -> bool:
    """Is ``name`` a type one dictionary in this session answers for, by itself or as a model?"""
    from .declared import find_class

    return name in PLAIN_TYPES or name in INFOS or _modelled(name) or find_class(name) is not None


#: Classes ROOT's own libraries carry a dictionary for that this kit implements nothing of
#: and so has no layout for - it never reads one into an object of its own. They are named
#: here because ROOT names no warning for them either: a geometry file describes ``TGeoAtt``,
#: ``TGeoVoxelFinder`` and ``TGeoParallelWorld``, and ROOT opens it in silence, which
#: ``tests/test_pyroot_geom_rootfile.py`` pins line by line.
ROOT_CLASSES = frozenset(
    {
        "TGeoAtt",
        "TGeoVoxelFinder",
        "TGeoParallelWorld",
        # A tree's index: ``winfo`` models the ``TVirtualIndex*`` member a ``TTree`` holds and
        # reads nothing of the class behind it. ``secondindex`` reads a file that describes
        # one, and ROOT - which has the dictionary - opens it saying nothing, so the only line
        # that differs from the .ref is the warning this kit must not print.
        "TFriendElement",
        "TVirtualIndex",
        # A bin of a ``TH2Poly``: read as part of the histogram, and no object of its own here.
        "TH2PolyBin",
        "TProfile2PolyBin",
    }
)

#: The namespaces ROOT's own libraries fill. Knowing the class is not enough for one of
#: these: ``ROOT::TIOFeatures`` is a class ROOT ships a dictionary for and this kit
#: implements nothing of, so no table above names it, yet a file describing it opens in
#: silence - ``roottest/root/treeformula/stl``'s ``SparseSelection`` reads a tree whose
#: ``TIOFeatures`` member ROOT never warns about. The prefix is what is known here, and it is
#: safe to trust where a bare name is not: a class a program declared is in the program's own
#: namespace, never in ROOT's.
ROOT_NAMESPACES = ("ROOT::", "TMVA::", "RooFit::", "RooStats::", "HistFactory::")


def _modelled(name: str) -> bool:
    """Is ``name`` a class of ROOT's own, one of those ROOT's libraries carry a dictionary
    for, so that opening a file which describes it says nothing?

    A name's spelling is no help: a user's class is called ``TEmcl`` or ``TCedarEvent`` as
    readily as ROOT's own is called ``TBasket``, and ROOT warns of the program's four
    emulated classes in ``roottest/root/io/tree``'s ``missingClass`` while staying silent
    about the ``TTree`` beside them. What tells them apart is knowledge of the class, not of
    its name, and what the kit knows of ROOT's classes is what it implements - as a Python
    class of the namespace's, ``TCanvas`` and ``TUUID`` too, which derive from no ``TObject``
    here - and what it streams: the layouts of :data:`xrdroot.winfo.INFOS`, and the readers
    of :mod:`xrdroot.objects` and :mod:`xrdroot.known` for the classes the kit writes itself.
    A name none of those knows is emulated from the file with ROOT's warning.
    """
    from ...known import KNOWN
    from ...objects import CLASSES
    from ...sparse import SPARSE

    if name.startswith(ROOT_NAMESPACES):
        return True
    if name in INFOS or name in GENERATED or name in ROOT_CLASSES:
        return True
    if name in CLASSES or name in KNOWN or name in SPARSE:
        return True
    return _implemented(name) or _a_complex(name)


def _a_complex(name: str) -> bool:
    """Is ``name`` a ``std::complex`` of a number, which a dictionary here does answer for?

    ROOT's own libraries carry a streamer of ``complex<float>`` and ``complex<double>`` - two
    ``TStreamerBasicType`` members spelled ``_real`` and ``_imag``, version 1, checksums
    777799176 and 3676533153 - so a file describing one opens with no warning. The kit builds
    the class in :mod:`xrdroot.cppstd` and reads it by that same layout, so it is no class this
    program lacks a dictionary of, and warning of it would be a line ROOT never prints.
    """
    from ...cppstd import containers

    if not name.startswith("complex<") or not name.endswith(">"):
        return False
    return containers.class_for(name) is not None


def _implemented(name: str) -> bool:
    """Does the namespace hold a class called ``name``, whether or not it derives from
    ``TObject`` - which is how ``TEventList``, ``TUUID``, ``TStyle`` and ``TColor`` are known
    to be ROOT's own, whose files ROOT describes without a warning.

    The modules hold helpers of their own beside those, and what they import: a file's
    ``Field`` or ``Axis`` is the program's, so the namespace itself has to give the name out."""
    from ... import pyroot

    found = _namespace_classes().get(name)
    return found is not None and getattr(pyroot, name, None) is found


def _pair_base(name: str) -> bool:
    """Is ``name`` the ``__pair_base<A,B>`` a standard library's ``pair`` derives from?

    ROOT never reports that class, which is not one a program can ask for: its
    ``TClass::Init`` skips the warning for a ``pair``'s base (``TClassEdit::IsStdPairBase``),
    and a file which describes one - ``roottest/root/io/stdpair``'s ``ab02.root`` - opens with
    no warning about it, as the 6.40 oracle does.
    """
    return name.removeprefix("std::").startswith("__pair_base<")


def _instantiable(name: str) -> bool:
    """Is ``name`` an instance of a template whose class a dictionary describes?

    ROOT asks the interpreter for the class of a name a file describes, and the interpreter
    answers a template's instance from the template itself: with a dictionary for ``Ref`` in
    the session, ``Ref<vector<...>>`` is a type cling can declare, so ``TClass::Init`` warns
    about no missing dictionary for it - which is why ``pairEnumEvo``'s runs that load the
    library before the file print none of the warnings the runs that read the file first do.
    """
    head = name.split("<", 1)[0]
    return bool(head) and _last(_known_as(head)) in GENERATED


def _synthetic_pair(name: str) -> bool:
    """Is ``name`` a ``pair<A,B>``, which no ``ClassDef`` ever versions? ROOT tells the
    layouts of one apart by checksum - state ``kEmulated``, ``IsForeign`` - so a listing of
    them names no version, while a plain class only a file describes prints the one it gave.
    """
    return name.removeprefix("std::").startswith("pair<")


def _pair_layout(name: str) -> Layout | None:
    """Build a pair from its two member types when no file has supplied the layout."""
    from ...errors import UnsupportedFeatureError
    from .declared import catalogue_for

    if _pair_fields(name) is None:
        return None
    try:
        return catalogue_for(name, warn=False).info(name)
    except UnsupportedFeatureError:
        return None


def _pair_fields(name: str) -> list[tuple[str, str, str, tuple[Any, ...]]] | None:
    """The numbered members of a tuple or a pair's ``first`` and ``second``.

    A pair is no ``ClassDef`` class, but ROOT's dictionary answers its two members all the
    same, and the tests that generate and dump one walk them as any class's: the members a
    ``TClass`` of one lists are what a ``generate`` fills and a ``dump`` prints, and without
    them the pair draws nothing - leaving the random stream every later number of the file
    grew from drawn two short of ROOT's.
    """
    from ...wdeclared import parse_type

    if name.removeprefix("std::").startswith("tuple<"):
        args = parse_type(name).args
        return [(f"_{i}", item.text(), "", ()) for i, item in enumerate(args)]
    if not _synthetic_pair(name):
        return None
    found = parse_type(name.removeprefix("std::"))
    if found.name != "pair" or len(found.args) != 2:
        return None
    return [
        ("first", found.args[0].text(), "", ()),
        ("second", found.args[1].text(), "", ()),
    ]


#: The namespace's classes by name, and the number of modules loaded when the index was
#: built: a module imported since then can add a class, and so can a dictionary, so either
#: rebuilds it. Scanning for the name on every call cost 152 million ``getattr``s in
#: ``execmanydirs`` - 42 s of a 105 s macro - because each scan walked every module in
#: ``sys.modules``.
_NAMESPACE_CLASSES: tuple[tuple[int, ...], dict[str, type]] | None = None


def _scan_namespace_classes() -> dict[str, type]:
    """Walk the ``xrdroot.pyroot`` modules once, naming every class they define."""
    found: dict[str, type] = {}
    for module in list(sys.modules.values()):
        if not getattr(module, "__name__", "").startswith("xrdroot.pyroot"):
            continue
        for spelled, value in vars(module).items():
            if isinstance(value, type):
                found.setdefault(spelled, value)
    return found


def _namespace_classes() -> dict[str, type]:
    """Every class the ``xrdroot.pyroot`` modules define, by the name they define it under.

    The walk is kept until a module is imported, since that is the only thing that can add a
    class to it: a name asked for repeatedly is answered from the index.
    """
    global _NAMESPACE_CLASSES
    state = _classes_at()
    if _NAMESPACE_CLASSES is None or _NAMESPACE_CLASSES[0] != state:
        _NAMESPACE_CLASSES = (state, _scan_namespace_classes())
    return _NAMESPACE_CLASSES[1]


#: The classes ``_class_named`` has looked for, by name, and what it found - ``None`` for a
#: name none of the modules defines. Only an import can add a class to the namespace, or a
#: dictionary loaded, so what the whole index was built at is kept beside it: a name asked
#: for repeatedly - a file's streamer info names every class it describes, at every open -
#: is answered from here, and a name with no class is not walked for again. A cached miss is
#: what ``roottest``'s ``CheckMissingDictionaries`` caught when the index was of every
#: module's namespace and a dictionary then declared a class into one: so the count that
#: decides is of the classes as well as the modules, and a dictionary changes it.
_FOUND_CLASSES: dict[str, type | None] = {}

#: The modules and dictionaries loaded when ``_FOUND_CLASSES`` was last emptied.
_FOUND_AT: tuple[int, ...] = ()


def _classes_at() -> tuple[int, ...]:
    """What can have added a class since a name was last looked for, cheaply: how many
    modules there are, and how many classes each kind of dictionary has given.

    ``LOADED_CLASSES`` is not one of them: it holds the ``TClass`` of every name
    ``TClass::GetClass`` has been asked for, which is no declaration at all - counting it
    would empty the classes found on every new name asked for.
    """
    return (
        len(sys.modules), len(GENERATED), len(NATIVE_CLASSES), len(PCM_CLASSES),
        len(INTERPRETED), len(PROVIDERS),
    )  # fmt: skip


def _class_named(name: str) -> type | None:
    """The namespace's class called ``name``, wherever it was defined in the kit.

    What it found is kept by name - a fill asks for the same handful of classes ten million
    times over, and opening a file asks for every class its streamer info names - as is a name
    that found nothing, until a module or a dictionary could have brought one.
    """
    global _FOUND_AT
    state = _classes_at()
    if state != _FOUND_AT:
        _FOUND_CLASSES.clear()
        _FOUND_AT = state
    if name in _FOUND_CLASSES:
        return _FOUND_CLASSES[name]
    found = _namespace_classes().get(name)
    kept = found if isinstance(found, type) and issubclass(found, TObject) else None
    _FOUND_CLASSES[name] = kept
    return kept


#: A native dictionary may also provide a session for streaming public scalar records.
NATIVE_CLASSES: dict[str, type] = {}

#: Saved class layouts are a fallback when no executable declaration exists.
PCM_CLASSES: dict[str, type] = {}


def _declared(name: str) -> type | None:
    """The class declared as ``name``, or - for a template instance whose argument is one of
    :data:`PRECISION` - the class declared under the plain spelling of that argument.

    A macro's linkdef names the instance as ROOT's dictionary does, ``MyVector<Double32_t>``,
    but a declaration writes the typedef's type, so that is the one class here: the
    translation makes ``Double32_t`` a ``double`` and the instance it records is
    ``MyVector<double>``. roottest's ``io/double32`` asks for the class by the linkdef's
    spelling, and ROOT answers it because its dictionary is under that spelling too.

    A name nothing declares under any spelling is asked of the templates a dictionary
    declared: ``DataVector<int>::Inner`` is the class cling makes of ``DataVector::Inner``
    for those arguments.
    """
    from .declared import find_class

    native = NATIVE_CLASSES.get(name)
    pcm = PCM_CLASSES.get(name)
    declared = (len(DECLARED), id(native), id(pcm), id(DECLARED.get(name)))
    known = _DECLARED_FOUND.get(name)
    if known is not None and known[0] == declared:
        return known[1]  # settled on, and neither dictionary nor a declaration has changed
    found = native or find_class(name) or find_class(_plain_spelling(name)) or pcm
    known = _DECLARED_FOUND[name] = (declared, found)
    return known[1]


#: The answer ``_declared`` settled on for a name, with what it was worked out from: how many
#: classes the interpreter had declared, the identity of the two dictionaries' entries for the
#: name, and the identity of the class the interpreter holds under the name itself - the guard
#: :func:`~.declared.find_class` keeps, because a macro's second declaration of a name replaces
#: the first without changing how many are declared.
#:
#: Every class a file's streamer information names is asked for again at every file open, and
#: for a case that opens five files that is a thousand walks over every class declared. A class
#: declared since - a macro's, a library's - can be the answer to a name that had none, and a
#: dictionary may *replace* an entry without changing how many it holds, so what the answer was
#: worked out from is kept beside it.
_DECLARED_FOUND: dict[str, tuple[tuple[int, int, int, int], type | None]] = {}


def _plain_spelling(name: str) -> str:
    """``name`` with each :data:`PRECISION` typedef in it written as the type it is."""
    spelled = name
    for typedef, plain in PRECISION.items():
        spelled = spelled.replace(typedef, plain)
    return spelled


def _instance_types(name: str) -> tuple[dict[str, str], list[str]] | None:
    """An interpreter can describe a specialisation before a library supplies a dictionary."""
    from ...cppstd.typenames import parse

    declaration = CLASS_TEMPLATES.get(name.partition("<")[0])
    if declaration is None or "<" not in name:
        return None
    parameters, bases = declaration
    arguments = parse(name).arguments
    if len(parameters) != len(arguments):
        return None
    return dict(zip(parameters, map(str, arguments), strict=True)), bases


def _substituted(text: str, bindings: dict[str, str]) -> str:
    """Substitute entire type parameters, including those inside a container."""
    return _known_as(re.sub(r"\b\w+\b", lambda m: bindings.get(m[0], m[0]), text))


def _template(name: str) -> bool:
    head = name.removeprefix("std::").split("<", 1)[0]
    return "<" in name and head in CONTAINERS


def _nonclass_member(name: str) -> bool:
    """A member lookup after a standard container only finds its nested class types."""
    owner, separator, member = name.rpartition(">::")
    return bool(
        separator
        and _template(owner)
        and ">" not in member
        and member
        not in {
            "iterator",
            "const_iterator",
            "reverse_iterator",
            "const_reverse_iterator",
            "allocator_type",
            "value_type",
            "key_type",
            "mapped_type",
            "node_type",
            "key_compare",
            "value_compare",
            "hasher",
            "key_equal",
            "insert_return_type",
        }
    )


class ClassInfo:
    """``ClassInfo_t``: what the interpreter knows of a class, as ``GetClassInfo`` gives it.

    ROOT's is an opaque handle and its parts are read through ``TInterpreter``'s
    ``ClassInfo_*`` functions; what is kept here is the ``TClass`` it describes,
    which is what those questions are about.
    """

    def __init__(self, klass: TClass | None) -> None:
        self._klass = klass

    def __repr__(self) -> str:
        name = self._klass.GetName() if self._klass is not None else "<global>"
        return f"<ClassInfo_t of {name}>"

    def IsValid(self) -> bool:
        return True

    def GetName(self) -> str:
        """``ClassInfo_Name``: the class's name, as C++ spells it."""
        return self._klass.GetName() if self._klass is not None else ""

    def Size(self) -> int:
        """``ClassInfo_Size``: how many bytes one object of the class takes."""
        return self._klass.Size() if self._klass is not None else 0

    def FileName(self) -> str:
        return self._klass.GetDeclFileName() if self._klass is not None else ""

    def Property(self) -> int:
        if self._klass is None:
            return kIsNamespace
        kind = self._klass._declaration()[2]
        return {"struct": kIsStruct, "union": kIsUnion}.get(kind, kIsClass)

    def ClassProperty(self) -> int:
        """``ClassInfo_ClassProperty``: ROOT's ``EClassProperty`` bits for the class, and zero
        for a namespace, an enumeration or a union, which the CINT interface always answers
        zero for."""
        if self._klass is None:
            return 0
        if self._klass._declaration()[2] in ("union", "enum", "namespace"):
            return 0
        return _class_property(self._klass._class())

    def Tagnum(self) -> int:
        """``ClassInfo_Tagnum``: the interpreter's own number for the class, which is 0 here
        since nothing is tagged: a macro that memoises by it memoises once."""
        return 0


class TDataType(TNamed):
    """``TDataType``: one of ROOT's fundamental types, named and sized as ROOT has it.

    An enumeration answers ``TEnum::GetUnderlyingType`` with an ``EDataType`` code, and ROOT
    turns that code into a type with ``TDataType::GetDataType`` - which is how roottest's
    ``enumSize`` checks that ``enum E : short`` is stored as a ``short``. The question the
    other way round is ``GetType``: a C++ type's ``type_info`` answers with the ``EDataType``
    code ROOT keeps for it, which is how a branch, a leaf and a streamer name what they hold.
    """

    def __init__(self, name: str = "", code: int = 0, size: int = 0, type_name: str = "") -> None:
        super().__init__(str(name), str(name))
        self._code = int(code)
        self._size = int(size)
        self._type_name = str(type_name) or str(name)

    def GetType(self, info: Any = None) -> int:
        """``GetType``: ROOT declares this twice, and Python has the one name for both.

        On a ``TDataType`` - ``TDataType::GetDataType(kShort_t)->GetType()`` - it is the
        type's own ``EDataType`` code; called on the class with a C++ type's ``type_info``,
        as ``TDataType::GetType(typeid(T))`` is, it is the code ROOT gives that type.
        """
        if isinstance(self, TDataType):
            return self._code
        return _code_of_type(self)  # ROOT's static overload, asked with a ``type_info``

    def Size(self) -> int:
        """``Size``: how many bytes a value of the type takes, as ROOT's ``sizeof`` does."""
        return self._size

    def GetAlignOf(self) -> int:
        """``GetAlignOf``: the alignment ROOT reports for the type, which for these is its
        size - ``short`` 2, ``double`` 8 - and 0 for a type it knows nothing of."""
        return self._size

    def GetTypeName(self) -> str:
        """``GetTypeName``: the type's name, as ROOT's ``TString`` gives it."""
        return self._type_name

    def GetFullTypeName(self) -> str:
        """``GetFullTypeName``: the type's name, which for a fundamental type is its name."""
        return self._type_name

    def Property(self) -> int:
        """``Property()``: ``EProperty`` bits for a fundamental data type."""
        return kIsFundamental

    def AsString(self, buf: Any) -> str:
        """``AsString(buf)``: format a scalar value or reference cell as text."""
        value = buf.value if hasattr(buf, "value") else buf
        return str(value)

    @staticmethod
    def GetDataType(code: Any) -> TDataType | None:
        """``GetDataType(code)``: the type that code names, or ``nullptr`` for no type.

        ROOT types the argument ``EDataType``, which is an integer; a program that passes
        something else - as a macro passing a string does when it means one of the names -
        gets no type back rather than a guess.
        """
        try:
            number = int(code)
        except (TypeError, ValueError):
            return None
        found = DATA_TYPES.get(number)
        return None if found is None else TDataType(found[0], number, found[1])


def selected_names(text: str) -> tuple[str, str]:
    """The public dictionary name and the fully expanded C++ spelling, respectively."""
    from ...cppstd.typenames import parse

    head = text.partition("<")[0]
    if head not in SELECTIONS or "<" not in text:
        return text, text
    count, defaults = SELECTIONS[head]
    args = [str(arg) for arg in parse(text).arguments if str(arg)]
    params = CLASS_TEMPLATES.get(head, ([], []))[0]
    for default in defaults[len(args) :]:
        if not default:
            break
        args.append(_substituted(default, dict(zip(params, args, strict=False))))
    return f"{head}<{','.join(args[:count])}>", f"{head}<{','.join(args)}>"


def dictionary_name(text: str, load: bool = True) -> str:
    """Record a template's alternative spelling when reflection requests its dictionary."""
    short, full = selected_names(text)
    if load and full != short:
        names = _ALTERNATIVES.setdefault(short, [])
        alternative = full.replace(",", ", ")
        if alternative not in names:
            names.append(alternative)
    return short


def demangled_name(text: str) -> str:
    """Only a loaded dictionary applies selection rules to the demangled C++ name."""
    short, full = selected_names(_known_as(text))
    return short if short in _ALTERNATIVES else full


def _strip_allocator(name: str) -> str:
    """Drop a trailing allocator parameter on sequence containers for dictionary lookup."""
    head, sep, rest = name.partition("<")
    if sep and head in ("vector", "list", "deque", "forward_list") and "," in rest:
        first, _, tail = rest.partition(",")
        if "alloc" in tail.lower():
            return f"{head}<{first.strip()}>"
    return name


class TClassTable(TObject):
    """``TClassTable``: the classes that have a dictionary, as ROOT's table of them.

    A program asks ``GetDict`` to decide whether it has to load a library first
    (``if (!TClassTable::GetDict("Event")) gSystem->Load("libEvent")``), so what answers is
    a class a dictionary describes - one of ROOT's own, or one a compiled library declared -
    and never a class a macro's own ``#include`` described, which no dictionary is behind.
    """

    @staticmethod
    def GetDict(name: Any, load: bool = True, silent: bool = False) -> TClass | None:
        """``GetDict(name)``: the class's ``TClass`` where a dictionary describes it.

        A name may be given qualified - ``geo::Shape`` - as ROOT's own table takes one: the
        class is the last part of it, which is the name the dictionary is under.
        """
        normal = _known_as(str(name))
        known = _with_dictionary()
        text = normal if normal in known or "<" in normal else _last(normal)
        if text not in known:
            text = _strip_allocator(text)
        return TClass.GetClass(text, False, silent) if text in known else None

    @staticmethod
    def GetClassAlternativeNames(name: Any) -> list[str]:
        """The C++ spellings associated with this dictionary by its selection rules."""
        text = str(name)
        return _ALTERNATIVES.get(text, _ALTERNATIVES.get(_known_as(text), [])).copy()

    @staticmethod
    def GetDictAny(name: Any) -> TClass | None:
        """``GetDictAny(name)``: ``GetDict``, which has nothing to autoload here."""
        return TClassTable.GetDict(name, False)

    @staticmethod
    def GetProto(name: Any) -> TClass | None:
        """``GetProto(name)``: the class's proto-class descriptor when in the dictionary table."""
        return TClassTable.GetDict(name, False)

    @staticmethod
    def GetProtoNorm(name: Any) -> TClass | None:
        """``GetProtoNorm(name)``: ``GetProto`` for an already-normalised name."""
        return TClassTable.GetProto(name)

    @staticmethod
    def Add(name: Any, version: Any = 0, factory: Any = None) -> None:
        """``Add``: a dictionary's class, noted as one from now on."""
        GENERATED.add(_last(_known_as(str(name))))

    @staticmethod
    def Classes() -> int:
        """``Classes()``: how many classes the table holds."""
        return len(_with_dictionary())

    @staticmethod
    def At(index: Any) -> str:
        """``At(index)``: the name of the class the table lists at ``index``."""
        return _with_dictionary()[int(index)]

    def Init(self) -> None:
        """Take a snapshot so loading a dictionary mid-iteration cannot move the cursor."""
        self._names = iter(self.GetTable())

    def Next(self) -> str | None:
        if not hasattr(self, "_names"):
            self.Init()
        return next(self._names, None)

    @staticmethod
    def GetTable() -> list[str]:
        """``GetTable()``: every name the table holds, which ROOT gives as ``const char**``."""
        return _with_dictionary()

    @staticmethod
    def Print(option: Any = "") -> None:
        """``Print()``: the names, one a line, as ROOT's own ``Print`` lists them."""
        for name in _with_dictionary():
            print(name)


def _last(name: str) -> str:
    """A class's name without the namespace it is in, which is how a table holds it."""
    return name.split("::")[-1].strip()


def _with_dictionary() -> list[str]:
    """The classes a dictionary here describes: ROOT's own, a library's, and a macro's ClassDef."""
    declared = (
        name
        for name, value in DECLARED.items()
        if isinstance(value, type)
        and "Class_Version" in value.__dict__
        and "_cxx_layout_" in value.__dict__
    )
    return sorted({*INFOS, *GENERATED, *NATIVE_CLASSES, *PCM_CLASSES, *declared})


#: ROOT's global table of the classes that have a dictionary - ``gClassTable``.
gClassTable = TClassTable("TClassTable", "")


#: ROOT classes that declare a custom ``Streamer`` member (``HasCustomStreamerMember()``).
CUSTOM_STREAMER_CLASSES = frozenset(
    {
        "TObject",
        "TString",
        "TTree",
        "TBranch",
        "TBranchElement",
        "TEntryList",
        "TBasket",
        "TClonesArray",
        "TObjArray",
        "TList",
        "THashList",
        "TMap",
        "TRef",
        "TRefArray",
        "TDirectoryFile",
        "TFile",
        "TStreamerInfo",
        "TFormula",
        "TF1",
        "TGraph",
        "TH1",
        "TH1C",
        "TH1S",
        "TH1I",
        "TH1F",
        "TH1D",
        "TH2",
        "TH2C",
        "TH2S",
        "TH2I",
        "TH2F",
        "TH2D",
        "TH3",
        "TH3C",
        "TH3S",
        "TH3I",
        "TH3F",
        "TH3D",
        "TProfile",
        "TProfile2D",
        "TProfile3D",
    }
)

#: Every ``TClass`` instantiated via :meth:`TClass.GetClass`, keyed by normalised class name.
LOADED_CLASSES: dict[str, TClass] = {}


def _reset_after_merge(obj: Any, info: Any = None) -> None:
    """Empty what has been merged into another file: a file, a directory or a tree."""
    from .files import TDirectoryFile, TMemFile, _emptied

    if isinstance(obj, TMemFile):
        obj.ResetAfterMerge(info)
    elif isinstance(obj, TDirectoryFile):
        _emptied(obj)
    else:
        obj.Reset()


def _python_bases(python: Any) -> list[str]:
    """The bases of a class ROOT describes to no file: those of the Python one, but for one made
    here of others than ROOT makes it of, which says what ROOT's are."""
    if python is None:
        return []
    named = vars(python).get("_root_bases_")
    return (
        list(named)
        if named
        else [base.__name__ for base in python.__bases__ if issubclass(base, TObject)]
    )


def _registered_class(name: str, python: type | None = None) -> TClass:
    """Repeated lookups share a descriptor until a new declaration replaces the old one."""
    from .collections import MUTEX

    with MUTEX:
        found = LOADED_CLASSES.get(name)
        if found is not None and found._file_only != found._emulated_from_file():
            found = None
        if found is None or (python is not None and found._python is not python):
            found = TClass(name, python)
            LOADED_CLASSES[name] = found
        return found


def _vector_dictionary(name: str) -> bool:
    """The GenVector templates with built-in ROOT coordinate dictionaries."""
    head, _, coords = name.partition("<")
    return head in {
        "ROOT::Math::DisplacementVector3D",
        "ROOT::Math::PositionVector3D",
        "ROOT::Math::DisplacementVector2D",
        "ROOT::Math::PositionVector2D",
    } and coords.replace(" ", "") in {
        "ROOT::Math::Cartesian3D<double>>",
        "ROOT::Math::Polar3D<double>>",
        "ROOT::Math::Cylindrical3D<double>>",
        "ROOT::Math::CylindricalEta3D<double>>",
        "ROOT::Math::Cartesian2D<double>>",
        "ROOT::Math::Polar2D<double>>",
    }


#: The layouts a ``#pragma read`` rule makes of its source class: ROOT emulates one
#: ``TVirtualStreamerInfo`` per rule and answers that same one every time it is asked, so
#: the key is the target class, the source class and the source's version.
_CONVERSIONS: dict[tuple[str, str, int], Any] = {}


#: The three answers of ROOT's ``TCheckHashRecursiveRemoveConsistency``.
_HASH_INCONSISTENT = 0
_HASH_INCONCLUSIVE = 1
_HASH_CONSISTENT = 2


def _has_local_hash(cls: type | None) -> bool:
    """Does ``cls`` itself override ``TObject::Hash``?"""
    return cls is not None and "Hash" in cls.__dict__


def _has_default_constructor(cls: type | None) -> bool:
    """Can ``cls`` be made with no arguments, as ``TClass::HasDefaultConstructor`` asks?"""
    if cls is None:
        return False
    rows = cls.__dict__.get("_cxx_methods_")
    if rows is None:
        return True
    constructors = [row for row in rows if row[8] == "constructor"]
    return not constructors or any(not row[2] for row in constructors)


def _is_abstract(cls: type | None) -> bool:
    """Does ``cls`` still leave a pure virtual member inherited or declared by it?"""
    if cls is None:
        return False
    pure: set[str] = set()
    for klass in reversed(cls.__mro__):
        own = set(klass.__dict__.get("_cxx_pure_", ()))
        pure |= own
        for row in klass.__dict__.get("_cxx_methods_", ()):
            if row[0] not in own:
                pure.discard(row[0])
    return bool(pure)


def _cannot_probe(cls: type | None) -> bool:
    """Is ``cls`` a class ROOT's checker cannot make and delete an object of?"""
    return not _has_default_constructor(cls) or _is_abstract(cls)


def _class_methods(cls: type | None) -> tuple[Signature, ...]:
    """The functions ``cls`` declares itself, as its translation wrote them in ``_cxx_methods_``."""
    return () if cls is None else tuple(cls.__dict__.get("_cxx_methods_", ()))


def _member_types(cls: type | None) -> list[type | None]:
    """The Python classes of the direct bases and fields of ``cls``, where they are translated."""
    if cls is None:
        return []
    layout = cls.__dict__.get("_cxx_layout_")
    if layout is None:
        return []
    bases = [str(base) for base in layout[1]]
    fields = [str(field[1]) for field in layout[2]]
    return [_declared(spelled) for spelled in (*bases, *fields)]


def _is_polymorphic(cls: type | None) -> bool:
    """Does ``cls`` declare or inherit a virtual function, as C++'s ``isPolymorphic`` asks?"""
    if cls is None:
        return False
    for klass in cls.__mro__:
        if any(row[6] for row in klass.__dict__.get("_cxx_methods_", ())):
            return True
    return False


def _trivial_default_constructor(cls: type | None) -> bool:
    """Is ``cls``'s default constructor trivial, as clang's ``hasTrivialDefaultConstructor``
    asks: no user-declared constructor, no virtual function, and every base and field of a
    translated class has a trivial default constructor too. A field whose class this session
    has no translation for is a fundamental or library type and is taken as trivial."""
    if cls is None:
        return True
    if any(row[8] == "constructor" for row in _class_methods(cls)):
        return False
    if _is_polymorphic(cls):
        return False
    return all(_trivial_default_constructor(part) for part in _member_types(cls))


def _non_trivial_destructor(cls: type | None) -> bool:
    """Does ``cls`` have a destructor beyond an implicit trivial one - its own declared
    destructor, or a base or field whose destructor is non-trivial?"""
    if cls is None:
        return False
    return any(row[8] == "destructor" for row in _class_methods(cls)) or any(
        _non_trivial_destructor(part) for part in _member_types(cls)
    )


def _class_is_aggregate(cls: type | None) -> bool:
    """Is ``cls`` an aggregate in C++20's sense? A class with private fields is not one, and
    the declaration kind is what tells a struct's fields (public by default) from a class's
    (private by default) until the layout records access specifiers."""
    if cls is None or _is_polymorphic(cls):
        return False
    layout = cls.__dict__.get("_cxx_layout_")
    if layout is None or layout[1]:
        return False
    if any(row[8] == "constructor" for row in _class_methods(cls)):
        return False
    kind = cls.__dict__.get("_cxx_decl_", ("", -1, "class"))[2]
    return not layout[2] or kind == "struct"


def _class_has_assign_operator(cls: type | None) -> bool:
    """Did ``cls`` declare its own copy assignment operator?"""
    return any(row[8] == "operator" and row[0] == "operator=" for row in _class_methods(cls))


def _has_declared_constructor(cls: type | None) -> bool:
    """Does ``cls`` declare any constructor?"""
    return any(row[8] == "constructor" for row in _class_methods(cls))


def _has_declared_default_constructor(cls: type | None) -> bool:
    """Does ``cls`` declare a constructor taking no arguments?"""
    return any(row[8] == "constructor" and not row[2] for row in _class_methods(cls))


def _constructor_property(cls: type | None) -> int:
    """The constructor bits clang's ``CXXRecordDecl`` reports for ``cls``."""
    explicit = _has_declared_constructor(cls)
    trivial = _trivial_default_constructor(cls)
    bits = kClassHasExplicitCtor if explicit else 0
    if not explicit and not trivial:
        bits |= kClassHasImplicitCtor
    if _has_declared_default_constructor(cls) or not trivial:
        bits |= kClassHasDefaultCtor
    return bits


def _destructor_property(cls: type | None) -> int:
    """The destructor bits clang reports for ``cls``, as ROOT's bitmask asks for them."""
    if any(row[8] == "destructor" for row in _class_methods(cls)):
        return kClassHasExplicitDtor
    return kClassHasImplicitDtor if _non_trivial_destructor(cls) else 0


def _class_property(cls: type | None) -> int:
    """The ``EClassProperty`` bits ROOT's ``TClingClassInfo::ClassProperty`` answers with."""
    if cls is None:
        return 0
    bits = kClassIsValid | _constructor_property(cls) | _destructor_property(cls)
    if _class_has_assign_operator(cls):
        bits |= kClassHasAssignOpr
    if _is_polymorphic(cls):
        bits |= kClassHasVirtual
    if _is_abstract(cls):
        bits |= kClassIsAbstract
    if _class_is_aggregate(cls):
        bits |= kClassIsAggregate
    return bits


class _HashConsistency:
    """ROOT's ``TCheckHashRecursiveRemoveConsistency``, watching one probe object."""

    def __init__(self, obj: Any, recorded: int) -> None:
        self._probe = obj
        self._recorded = recorded
        self.removed = False

    def RecursiveRemove(self, obj: Any) -> None:
        """The probe left the cleanups only if its destructor gave back its recorded hash."""
        if obj is not self._probe:
            return
        current = obj.__dict__.get("_cleanup_hash")
        if current is None:
            current = obj.Hash()
        if current == self._recorded:
            self.removed = True
        self._probe = None


def _namespace_object(name: str) -> Any:
    """The namespace object ``name`` is bound to, or ``None`` when nothing declared it."""
    parts = name.split("::")
    obj = DECLARED.get(parts[0])
    if obj is None:
        return None
    for part in parts[1:]:
        try:
            obj = getattr(obj, part)
        except AttributeError:
            return None
    return obj


def _namespace_specs(name: str) -> tuple[tuple[Any, ...], ...] | None:
    """The members a declared namespace holds, as its translation noted them."""
    obj = _namespace_object(name)
    found = getattr(obj, "__cxx_members__", None) if obj is not None else None
    return tuple(found) if found is not None else None


def _namespace_methods(name: str) -> tuple[tuple[Any, Any], ...] | None:
    """The functions a declared namespace holds, as its translation noted them."""
    obj = _namespace_object(name)
    found = getattr(obj, "__cxx_methods__", None) if obj is not None else None
    return tuple(found) if found is not None else None


def _template_parts(name: str) -> tuple[type, dict[str, str], str] | None:
    """The declared class template and bound arguments of a template instance's spelling."""
    at = name.find("<")
    if at < 0 or not name.rstrip().endswith(">"):
        return None
    base = name[:at].strip()
    cls = _declared(base) or _declared(base.rsplit("::", 1)[-1])
    if cls is None:
        return None
    info = cls.__dict__.get("_cxx_template_")
    if info is None:
        return None
    names = list(info[0])
    args = _split_parameters(name[at + 1: name.rstrip().rfind(">")])
    bindings = {str(names[i]): args[i] for i in range(min(len(names), len(args)))}
    return cls, bindings, base.rpartition("::")[0]


def _template_default(text: str, bindings: dict[str, str], namespace: str) -> str:
    """A template parameter's default, with class arguments bound and its namespace added."""
    if text in bindings:
        return bindings[text]
    if namespace and re.fullmatch(r"[A-Za-z_]\w*", text):
        from ...wclasses import TYPES

        if text not in TYPES and text not in _RETURN_FUNDAMENTAL:
            return f"{namespace}::{text}"
    return text


def _method_template_args(
    meta: Any, bindings: dict[str, str], namespace: str
) -> tuple[list[str] | None, bool]:
    """The instantiated arguments of a function template's parameters, and whether it packs."""
    if meta is None or not meta[4]:
        return [], False
    args: list[str] = []
    packed = False
    for _, default, pack in meta[4]:
        if pack:
            packed = True
            continue
        if default is None:
            return None, False
        args.append(_template_default(str(default), bindings, namespace))
    return args, packed


def _instantiated_methods(owner: Any, cls: type, bindings: dict[str, str],
                          namespace: str) -> list[Any]:
    """The template methods of ``cls`` ROOT can instantiate without a caller's arguments."""
    found: list[Any] = []
    meta = tuple(cls.__dict__.get("_cxx_method_meta_", ()))
    for index, row in enumerate(cls.__dict__.get("_cxx_methods_", ())):
        if not row[7]:
            continue
        row_meta = meta[index] if index < len(meta) else None
        args, packed = _method_template_args(row_meta, bindings, namespace)
        if args is None or packed:
            continue
        name = f"{row[0]}<{', '.join(args)}>" if args else str(row[0])
        signature = cast(Signature, (name, *row[1:]))
        found.append(TMethod(name, owner, signature, meta=row_meta))
    return found


def _template_method_row(owner: Any, cls: type, wanted: str, bindings: dict[str, str],
                         namespace: str) -> Any:
    """One function-template row of ``cls``, instantiated with ``bindings``."""
    meta = tuple(cls.__dict__.get("_cxx_method_meta_", ()))
    for index, row in enumerate(cls.__dict__.get("_cxx_methods_", ())):
        if not row[7] or str(row[0]) != wanted:
            continue
        row_meta = meta[index] if index < len(meta) else None
        args, _ = _method_template_args(row_meta, bindings, namespace)
        if args is None:
            continue
        name = f"{row[0]}<{', '.join(args)}>" if args else str(row[0])
        return TMethod(name, owner, cast(Signature, (name, *row[1:])), meta=row_meta)
    return None


def _template_given(signature: Any, meta: Any, wanted: tuple[str, ...], mode: int) -> bool:
    """Can a template method's declared parameters be given ``wanted``?"""
    if len(signature[2]) != len(wanted):
        return False
    names = {str(entry[0]) for entry in (meta[4] if meta else ())}
    for got, want in zip(signature[2], wanted, strict=True):
        if str(got) in names:
            continue
        if not _matches(want, _squashed(str(got)), mode):
            return False
    return True


def _substituted_spec(spec: tuple[Any, ...], bindings: dict[str, str]) -> tuple[Any, ...]:
    """A class template instance's data member, its type parameters filled in."""
    return (
        spec[0], _substituted(spec[1], bindings), spec[2], spec[3], spec[4], spec[5], spec[6],
    )


class TClass(TNamed):
    """``TClass``: what ``IsA`` answers - a class's name, version, bases, members and layout."""

    #: What ``ClassDef`` says of the class.
    CLASS_TITLE = "Dictionary of a class"
    kIsTObject = K_IS_TOBJECT
    kHasTClassInit = K_HAS_TCLASS_INIT
    kInterpreted = K_INTERPRETED
    kEmulated = 2
    kForwardDeclared = 1
    kNoInfo = 0
    kLoaded = K_HAS_TCLASS_INIT
    #: The checksum algorithm selected by ROOT 6.40.
    kLatestCheckSum = 8

    #: What ``TClass::GetClass`` is handed back for a class nobody knows: nothing.
    _MISSING: ClassVar[None] = None

    def __init__(self, name: Any = "", python: type | None = None) -> None:
        TNamed.__init__(self, str(name), "")
        self._python = python
        # A dictionary loaded later replaces the emulated TClass, even under the same name.
        self._file_only = self._emulated_from_file()

    def _emulated_from_file(self) -> bool:
        return self._name in FILE_INFOS and not self.HasDictionary()

    # -- what it is -----------------------------------------------------------------------

    def _class(self) -> type | None:
        """The Python class standing for this one: the one it was made with, one C++
        declared, else the namespace's."""
        if self._python is not None:
            return self._python
        return _declared(self._name) or _class_named(self._name)

    def _declared(self) -> type | None:
        from .declared import declared_class

        cls = self._class()
        return cls if declared_class(cls) else _declared(self._name)

    @staticmethod
    def GetClass(name: Any, load: bool = True, silent: bool = False) -> TClass | None:
        """``TClass::GetClass(name)`` - or of a ``typeid`` - the class, or ``nullptr`` for a
        fundamental type, which has none. A class a dictionary the kit cannot see declares is
        taken to be there, as a loaded library would make it."""
        if isinstance(name, TClass):
            return name
        if isinstance(name, type):
            return _registered_class(getattr(name, "__cpp_name__", name.__name__), name)
        if name is None:
            return None
        spelled = getattr(name, "_spelled", None)
        # ROOT keeps a class under the name it shortens the type to - GetClass("string")
        # and GetClass("basic_string<char,char_traits<char> >") are the one class, called
        # "string" - so the same shortening is what this is called by.
        text = _known_as(str(spelled if spelled is not None else name))
        if not text or text in FUNDAMENTAL or _nonclass_member(text):
            return None
        alias = _double32_alias(spelled, text)
        return alias if alias is not None else _lookup_registered(text, load, spelled, silent)

    @staticmethod
    def GetDict(name: Any, load: bool = True, silent: bool = False) -> TClass | None:
        """``TClass::GetDict(name)``: the class's ``TClass`` where a dictionary describes it.

        ROOT keeps this older spelling of ``TClassTable::GetDict`` - a name in any of its
        spellings, and for a namespace the ``TClass`` describing it - because programs ask it
        to decide whether they must load a library first (roottest's ``execfwdDeclarations``
        asks for every class its dictionary was built for and for one it was not).

        ROOT 6.40's signature is ``static DictFuncPtr_t GetDict(const char*)``: the answers
        here are ``TClass``es, and ``load`` and ``silent`` are ``TClassTable::GetDict``'s
        arguments, which no program in the suite passes. Nothing calls the dictionary
        function the pointer would be, so the object that answers truthiness is enough.
        """
        return TClassTable.GetDict(name, load, silent)

    def HasDictionary(self) -> bool:
        """``HasDictionary``: does anything here describe the class's members?"""
        return (
            self._class() is not None
            or self._name in INFOS
            or _template(self._name)
            or _dictionaried(self._name)
            or self._name in ("string", "std::string")
        )

    def GetClassInfo(self) -> ClassInfo | None:
        """``GetClassInfo()``: the interpreter's descriptor of the class - ``nullptr`` when no
        dictionary describes it.

        A macro asks this to decide whether it has to load a library first
        (``if (cl->GetClassInfo() == 0) gROOT->ProcessLine(".L lib.cxx+")``), so a
        class that is here - one PyROOT has, one the interpreter declared, or a
        standard container this kit builds - answers with one, and one nobody
        describes answers ``nullptr``.
        """
        return ClassInfo(self) if self.HasDictionary() or self.HasInterpreterInfo() else None

    def HasInterpreterInfo(self) -> bool:
        """``HasInterpreterInfo``: is the class one the interpreter describes?

        ROOT asks it before it builds a ``TStreamerInfo`` from the class's own
        declaration - a class only a file describes has none, and what is known of
        such a class is what that file says. A standard container is described by
        the interpreter from its template's definition, as ROOT's is.
        """
        return (
            self._class() is not None
            or self._name in INFOS
            or _template(self._name)
            or _instance_types(self._name) is not None
        )

    def IsLoaded(self) -> bool:
        """``IsLoaded``: is the class's state ``kHasTClassInit``, as ROOT answers?"""
        return self.GetState() == self.kHasTClassInit

    def GetAttributeMap(self) -> Any:
        """``GetAttributeMap()``: genreflex/dictionary metadata attached to this class."""
        from .interpmeta import class_attributes

        return class_attributes(self._name)

    def CreateAttributeMap(self) -> Any:
        """``CreateAttributeMap()``: ensure and return this class's :class:`TDictAttributeMap`."""
        from .interpmeta import class_attributes

        return class_attributes(self._name, create=True)

    def HasCustomStreamerMember(self) -> bool:
        """``HasCustomStreamerMember()``: whether the class defines its own custom ``Streamer``."""
        return self._name in CUSTOM_STREAMER_CLASSES

    def GetState(self) -> int:
        """``GetState``: how much is known of the class.

        A standard container is one the interpreter builds from the template's own definition,
        with no dictionary of its own - ``kInterpreted`` - until a dictionary for it is
        generated, which makes it ``kHasTClassInit``. A class only a file describes is
        ``kEmulated``.
        """
        if _dictionaried(self._name) or _vector_dictionary(self._name):
            return K_HAS_TCLASS_INIT
        if self._interpreted():
            return K_INTERPRETED
        if self._name in FORWARD and self._name not in FILE_INFOS:
            return self.kForwardDeclared
        return K_HAS_TCLASS_INIT if self.HasDictionary() else self.kEmulated

    def _interpreted(self) -> bool:
        """An uninstrumented class in a running macro has no generated dictionary."""
        if _template(self._name) or self._name in INTERPRETED:
            return True
        if self._name in FORWARD or self._name in NATIVE_CLASSES:
            return False
        return "<" not in self._name and self.IsForeign()

    def IsForeign(self) -> bool:
        """``IsForeign``: declared without ``ClassDef``, so its objects carry a checksum."""
        from .declared import foreign

        cls = self._declared()
        return cls is not None and foreign(cls)

    def IsVersioned(self) -> bool:
        return not (self.GetClassVersion() <= 1 and self.IsForeign())

    def IsTObject(self) -> bool:
        cls = self._class()
        return isinstance(cls, type) and issubclass(cls, TObject)

    def IsAbstract(self) -> bool:
        """``TClass::Property() & kIsAbstract``: a pure virtual member is still unfulfilled."""
        return _is_abstract(self._class())

    def HasDefaultConstructor(self, testio: bool = False) -> bool:
        """``HasDefaultConstructor``: can the class be made with no arguments?"""
        del testio
        return _has_default_constructor(self._class())

    def HasLocalHashMember(self) -> bool:
        """``HasLocalHashMember``: does the class itself override ``TObject::Hash``?"""
        return _has_local_hash(self._class())

    def HasConsistentHashMember(self) -> bool:
        """``HasConsistentHashMember``: do the class's ``Hash`` overloads clean up on deletion?"""
        if "_hash_consistent" in self.__dict__:
            return bool(self.__dict__["_hash_consistent"])
        result = self._verify_hash_consistency()
        self.__dict__["_hash_consistent"] = result
        return result

    def _verify_hash_consistency(self) -> bool:
        cls = self._class()
        if cls is None or not issubclass(cls, TObject):
            return True
        if _has_local_hash(cls) and _cannot_probe(cls):
            return False
        if self._hash_state() == _HASH_CONSISTENT:
            return True
        failing = self._find_missing_hash_remove()
        func_name = "ROOT::Internal::TCheckHashRecursiveRemoveConsistency::CheckRecursiveRemove"
        if failing is not None:
            message(
                "Error",
                func_name,
                "The class %s overrides TObject::Hash but does not call TROOT::RecursiveRemove "
                "in its destructor (seen while checking %s).",
                failing,
                self._name,
            )
        else:
            message(
                "Error",
                func_name,
                "The class %s or one of its base classes override TObject::Hash but does not "
                "call TROOT::CallRecursiveRemoveIfNeeded in its destructor.\n",
                self._name,
            )
        return False

    def _hash_state(self) -> int:
        cls = self._class()
        if cls is None or not issubclass(cls, TObject):
            return _HASH_CONSISTENT
        if _has_local_hash(cls):
            return self._check_recursive_remove()
        result = _HASH_CONSISTENT
        for base in self._base_classes():
            base_cls = base._class()
            if _has_local_hash(base_cls) and _cannot_probe(base_cls):
                return self._check_recursive_remove()
            state = base._hash_state()
            if state == _HASH_INCONSISTENT:
                result = _HASH_INCONSISTENT
            elif state == _HASH_INCONCLUSIVE:
                return self._check_recursive_remove()
        return result

    def _check_recursive_remove(self) -> int:
        cls = self._class()
        if _cannot_probe(cls):
            return _HASH_INCONCLUSIVE
        from ...pycxx.runtime.objects import delete
        from .objects import SetRequireCleanup
        from .troot import gROOT

        probe = _construct_for_io(cast(type, cls))
        SetRequireCleanup(probe)
        probe.SetBit(TObject.kMustCleanup)
        checker = _HashConsistency(probe, int(probe.Hash()))
        cleanups = gROOT.GetListOfCleanups()
        cleanups.Add(checker)
        writer = next(
            (klass for klass in type(probe).__mro__ if "_destruct" in klass.__dict__),
            None,
        )
        probe.__dict__["_destruct_hash_class"] = writer
        try:
            delete(probe)
        finally:
            probe.__dict__.pop("_destruct_hash_class", None)
            cleanups.Remove(checker)
        return _HASH_CONSISTENT if checker.removed else _HASH_INCONSISTENT

    def _find_missing_hash_remove(self) -> str | None:
        cls = self._class()
        if _has_local_hash(cls) and self._check_recursive_remove() != _HASH_CONSISTENT:
            return self._name
        for base in self._base_classes():
            found = base._find_missing_hash_remove()
            if found is not None:
                return found
        return None

    def Browse(self, obj: Any = None, b: Any = None) -> None:
        """``TClass::Browse(obj, b)``: an object of this class browsed into ``b``.

        A ``TObject`` browses itself, as its own ``Browse`` does - a histogram is drawn,
        a list hands over what it holds. Anything else is shown member by member by
        ROOT's inspector, which a browser with no window to show it in leaves out.
        """
        if obj is not None and self.IsTObject():
            obj.Browse(b)

    def Property(self) -> int:
        value = K_IS_TOBJECT if self.IsTObject() else 0
        return value | (kIsAbstract if self.IsAbstract() else 0)

    def GetResetAfterMerge(self) -> Any:
        """``GetResetAfterMerge``: what empties an object of the class once it has been merged
        into another file, or null - a tree's and a directory's are the ones there are."""
        kept = any(self.InheritsFrom(kind) for kind in ("TTree", "TDirectoryFile"))
        return _reset_after_merge if kept else None

    def InheritsFrom(self, other: Any) -> bool:
        """Is this class ``other`` - a name or a ``TClass`` - or derived from it?"""
        wanted = other.GetName() if isinstance(other, TClass) else str(other)
        if wanted == self._name:
            return True
        python = self._class()
        if python is not None and wanted in (base.__name__ for base in python.mro()):
            return True
        return any(base.InheritsFrom(wanted) for base in self._base_classes())

    def _xml_class_version(self) -> int | None:
        """``ClassVersion`` specified in a genreflex XML ``<class>`` element, if any."""
        from .interpmeta import class_attributes

        attrs = class_attributes(self._name)
        if attrs is None or not attrs.HasKey("ClassVersion"):
            return None
        try:
            return int(attrs.GetPropertyAsString("ClassVersion"))
        except ValueError:
            return None

    def GetClassVersion(self) -> int:
        """``GetClassVersion``: ``ClassDef``'s - -1 for a class declared without one, whose
        layouts are told apart by checksum - and ROOT's own as the donors say.

        A class nothing in memory describes has the version the files that describe it give
        it, which is the class's version for the rest of the session: ``roottest``'s
        ``io/tree/read`` unloads ``classes_C`` and asks a class only ``copy.root`` describes
        for its ``ClassDef``, and ROOT answers with the file's - ``0`` for a class whose
        file says so - where the class in memory would be no answer at all.
        """
        xml_ver = self._xml_class_version()
        if xml_ver is not None:
            return xml_ver
        info = self._layout() or self._file_layout()
        if info is not None:
            return -1 if self.IsForeign() and info[1] <= 1 else info[1]
        made = self._class()
        #: A ``ClassDef`` gives the class a *static* ``Class_Version`` of its own, which is
        #: called as it stands; a class that inherits ``TObjectBase``'s takes an instance, so
        #: it is asked of the class's own ``__dict__`` and a class without one is version 1.
        version = None if made is None else made.__dict__.get("Class_Version")
        return int(version()) if callable(version) else 1

    def GetCheckSum(self, code: int = 0) -> int:
        info = self._layout()
        return info[0] if info is not None else 0

    def FindConversionStreamerInfo(self, classname: Any, checksum: int) -> Any:
        """``FindConversionStreamerInfo``: the layout of ``classname`` a rule converts from.

        A ``#pragma read sourceClass="B" targetClass="A"`` tells this class how to read a
        ``B``, so reading one asks for the layout of ``B`` as the rule leaves it. The answer
        is one emulated layout per rule, which is why asking twice answers the same object:
        roottest's ``misc/execConversions.cxx`` calls this twice and refuses a second one.
        """
        source = TClass(str(classname))
        return self.GetConversionStreamerInfo(source.GetName(), source._version_for(int(checksum)))

    def GetConversionStreamerInfo(self, classname: Any, version: int) -> Any:
        """``GetConversionStreamerInfo``: the rule's layout of ``classname`` at ``version``.

        ``None`` where no rule of this class names ``classname`` as the class it reads from;
        a foreign source class is asked at ``-1``, the version a class without ``ClassDef``
        has, and a rule of no particular version answers it.
        """
        from .schemarules import rules_for

        source, wanted = str(classname).strip(), int(version)
        target = self.GetName()
        declared = rules_for(target, create=False)
        if declared is None or not any(
            rule.GetSourceClass() == source and (wanted < 0 or rule.TestVersion(wanted))
            for rule in declared.FindRules(source)
        ):
            return None
        held = _CONVERSIONS.get((target, source, wanted))
        if held is None:
            held = _CONVERSIONS[(target, source, wanted)] = TVirtualStreamerInfo(
                source, (TClass(source).GetCheckSum(), wanted, ())
            )
        return held

    def _version_for(self, checksum: int) -> int:
        """The version this class's layout at ``checksum`` has, or ``-1`` for a foreign class.

        A class declared without ``ClassDef`` keeps no version of its own - ROOT answers
        ``-1`` for it - while a class with one is asked which of its layouts carries the
        checksum a file recorded.
        """
        if self.IsForeign():
            return -1
        info = self._layout()
        if info is not None and int(info[0]) == int(checksum):
            return int(info[1])
        return self.GetClassVersion()

    def _declaration(self) -> tuple[str, int, str]:
        """Where a class was declared, excluding the interpreter's unnamed input."""
        file, line, kind = getattr(self._declared(), "_cxx_decl_", ("", -1, "class"))
        if self._name not in GENERATED and self._name not in NATIVE_CLASSES:
            return "", -1, kind
        return file, line, kind

    def GetDeclFileName(self) -> str:
        return self._declaration()[0]

    def GetImplFileName(self) -> str:
        return ""

    def GetImplFileLine(self) -> int:
        return -1

    def GetDeclFileLine(self) -> int:
        return self._declaration()[1]

    def Size(self) -> int:
        head = self._name.removeprefix("std::").split("<", 1)[0]
        if head in _STL_CLASS_SIZES:
            return _STL_CLASS_SIZES[head]
        if _synthetic_pair(self._name):
            return _pair_shape(self._name)[0]
        size = getattr(self._declared(), "_cxx_size_", None)
        return int(size) if size is not None else 8 * max(1, len(self._fields()))

    GetClassSize = Size

    def CanSplit(self) -> bool:
        """``CanSplit``: may a member-wise write split an object of this class into its members?

        A class with a streamer of its own is written whole, and so is one with a base that is;
        ``SetCanSplit`` overrides both answers, as ROOT's flag does.
        """
        decided = getattr(self, "_can_split", -1)
        if decided >= 0:
            return decided == 1
        if self._name in _CUSTOM_STREAMER_CLASSES:
            return False
        return not any(
            base.GetName() in _CUSTOM_STREAMER_CLASSES or not base.CanSplit()
            for base in self._base_classes()
        )

    def SetCanSplit(self, canSplit: Any) -> None:
        """``SetCanSplit``: 0 refuses the split of this class's objects for good and 1 forces
        it, whatever the class's own dictionary would say; a negative value hands the question
        back to that dictionary, which is where it starts.

        roottest's ``writeMemberWise`` uses it to write one key of a file member-wise and the
        next whole, from the same class, and reads both back.
        """
        self._can_split = int(canSplit)

    def GetDirectoryAutoAdd(self) -> Any:
        """``GetDirectoryAutoAdd``: what a directory calls on an object of this class as it is
        added to one - the class's own ``DirectoryAutoAdd`` member, for which ROOT's dictionary
        generates the wrapper ``ROOT::DirAutoAdd_t`` - or ``nullptr`` for a class with no such
        member, which is a class a directory leaves alone.
        """
        cls = self._class()
        member = getattr(cls, "DirectoryAutoAdd", None) if cls is not None else None
        return member

    def GetCollectionProxy(self) -> Any:
        """``GetCollectionProxy``: for a standard container, what iterates it - and null for a
        ``pair``, an ``array`` or a ``bitset``, which ROOT does not call collections.

        A class a proxy was copied onto answers that proxy, which is what makes a class of its
        own read and written as the container it is laid out as.
        """
        copied = getattr(self, "_collection_proxy", None)
        if copied is not None:
            return copied
        head = self._name.removeprefix("std::").split("<", 1)[0]
        if not _template(self._name) or head not in COLLECTIONS:
            return None
        from .collectionproxy import TVirtualCollectionProxy

        return TVirtualCollectionProxy(self._name)

    def CopyCollectionProxy(self, other: Any) -> None:
        """``CopyCollectionProxy``: this class is read and written as the collection ``other``
        describes, though no dictionary of its own says so - it is laid out as that container
        is, and ROOT borrows the container's proxy for it.

        The copy keeps the container's spelling, which is where its kind and the type of its
        elements are read from; the collection class it answers is the one it was copied from,
        which is why roottest's ``execWriteCustomCollection`` points ROOT's own proxy at the
        class afterwards.
        """
        from .collectionproxy import TVirtualCollectionProxy

        source = other.GetCollectionClass()
        self._collection_proxy = TVirtualCollectionProxy("" if source is None else source.GetName())

    def GetActualClass(self, obj: Any) -> TClass:
        """``GetActualClass``: the class the object really is, one derived from this or this.

        An object of a class a program declared is that class, viewed through whatever
        pointer it was handed by: the ``ClassB`` in a ``ClassA*`` is a ``ClassB`` to a walk
        that dumps or generates it, as ROOT's dictionary of one answers.
        """
        if isinstance(obj, TObject):
            return cast(TClass, obj.IsA())
        from .declared import declaration_of, declared_class

        cls = type(obj)
        if declared_class(cls):
            actual = TClass(declaration_of(cls).name)
            if actual.InheritsFrom(self):
                return actual
        return self

    def GetBaseClassOffset(self, base: Any) -> int:
        """``GetBaseClassOffset``: where ``base``'s part of this class starts - 0 here, where
        an object is all its classes at once - or -1 when ``base`` is not one of them."""
        return 0 if self.InheritsFrom(base) else -1

    # -- layout -----------------------------------------------------------------------------

    def _layout(self) -> tuple[int, int, tuple[Element, ...]] | None:
        """The class's checksum, version and streamer elements, as it is in memory now.

        Asked quietly: this is ``TClass``'s own introspection, and a read of a file that carries
        its schema answers from the file's records without building anything - the 6.40 oracle's
        ``cms-00/read_test1`` prints no ``TStreamerInfo::Build`` warning where the write that
        made its file printed both.
        """
        cls = self._declared()
        if cls is not None:
            from .declared import catalogue_of, declaration_of

            name = declaration_of(cls).name
            return catalogue_of(cls, warn=False).info(name)
        if _synthetic_pair(self._name) and self._name not in FILE_INFOS:
            return _pair_layout(self._name)
        if self._name in SELECTED_INSTANCES:
            return (0, 1, ())
        return INFOS.get(self._name)

    def _file_layout(self) -> tuple[int, int, tuple[Element, ...]] | None:
        """The class's **own** layout, among those a file described it with, if any.

        A class nothing in memory describes is emulated from a description a file it reads holds
        - ``kEmulated``, which the class to ``pair<reco::Muon::MuonTrackType, edm::Ref<...>>``
        roottest writes for shows - and the *emulation's* layout is the class's own. ROOT builds
        that layout before it registers the file's records, so it is the class's current one and a
        file's copy of it is the same layout, dropped when it is met.

        The emulation's spelling is what ``R__CreateEmulatedElement`` makes of a type name - an
        enum kept as the emulated code, every element titled ``Emulation`` - which is the title
        ``pairEnumEvo``'s own ``printElements`` keeps and clears from every other element. A pair
        nothing in memory describes is therefore its emulated layout even when the first record a
        file happens to hold is the *mapped* one: ``io/stdpair``'s ``0_*_*_0`` families read
        ``ab02.root`` (mapped first, emulated second) and print the emulated layout as current in
        either order, and this kit listed the mapped one until round 118.
        """
        known = FILE_INFOS.get(self._name, [])
        if not known:
            return None
        if _synthetic_pair(self._name):
            own = self._pair_own_layout(known)
            if own is not None:
                return own
        return known[0]

    def _pair_own_layout(self, known: list[Layout]) -> Layout | None:
        """The layout a pair's own emulation - or the declaration it came from - gives it.

        ``DESCRIBED`` says how the session knew the class when the first of its layouts was read:
        with a **library's dictionary** ROOT emulates it, so its own layout is the *emulated*
        spelling; with only an ``#include`` it is laid out **from the declaration**, so its own
        layout is the file's *mapped* spelling. Neither leaves the class made from the file's first
        record. The layout is listed at the class's **own** version - the one the first record a
        file holds gave it (``new TClass(name, fClassVersion)``) - which is what puts a file's other
        layout at ``#2`` rather than ``#1``; and the entry itself is handed back where it already
        names that version, because it must be **the** object the array holds (round 112).
        """
        described = DESCRIBED.get(self._name)
        if not self._own_is_mapped() and described != "dictionary" and not self._reemulated():
            return None
        mapped = self._own_is_mapped()
        own = next((info for info in known if _emulated_spelling(info[2]) is not mapped), None)
        if own is None:
            return None
        version = int(known[0][1])
        return own if int(own[1]) == version else (own[0], version, own[2])

    def _versioned(self) -> bool:
        """Does a listing of one of the class's layouts name their version?

        ROOT names it for the layouts a ``ClassDef`` versions - a class declared with one,
        and one only files describe, which its files version - and not for those it tells
        apart by checksum: a class declared without ``ClassDef``, and a ``pair<A,B>``, which
        is never given one.
        """
        return self.IsVersioned() and not _synthetic_pair(self._name)

    def _current_layout(self) -> Layout | None:
        """The layout ROOT keeps as the class's current one: the class's own as it is in
        memory, or, where a file has already given a layout of that version a checksum of its
        own, the file's - which ROOT keeps as that version's and warns over instead of
        replacing, saying the class should be given the next version.
        """
        current = self._layout()
        if current is None:
            return self._file_layout()
        if not self.IsVersioned():
            return current
        return next(
            (
                info
                for info in FILE_INFOS.get(self._name, [])
                if info[1] == current[1] and info[0] != current[0]
            ),
            current,
        )

    def GetStreamerInfo(self, version: int = 0) -> TStreamerInfo | None:
        """``GetStreamerInfo``: the layout of the class in memory - or, given a version, the
        layout of that version, from a file read if it is not the one in memory.

        A class nothing in memory describes is emulated from the first layout a file it read gave
        it, and ROOT builds every layout it holds - the 6.40 oracle lists all of them with
        ``IsBuilt() 1`` and the action each element is read with - where the layouts of a class in
        memory are listed as the file described them. The object handed back is the one the
        layouts array holds, so a program that compares an entry with this answer finds one
        object, as ``roottest``'s ``pairEnumEvo`` does.
        """
        self.GetStreamerInfos()
        kept = self.__dict__.get("_slots")
        slots: dict[int, TStreamerInfo] = {} if kept is None else kept[1]
        if int(version) in slots:
            # ``TClass::GetStreamerInfo`` is the array's ``At(version)`` - the object a load's
            # duplicate sits at as much as any other, which is what ``pairEnumEvo`` walks.
            found: TStreamerInfo | None = slots[int(version)]
        else:
            _signature, held, _by_version = self._held()
            found = held[0] if held else None
        if found is not None and self._layout() is None:
            found.Build()
        return found

    def _entry(self, layout: Layout, built: bool, from_memory: bool) -> TStreamerInfo:
        """One layout as the class lists it, set against the class in memory where there is one."""
        mine = self._layout() if self._declared() is not None else None
        current = self._current_layout()
        memory = self._compared_with(layout, mine, current)
        return TStreamerInfo(self._name, layout, built=built, versioned=self._versioned(),
                             from_file=not from_memory, memory=memory)  # fmt: skip

    def _compared_with(self, layout: Layout, mine: Layout | None,
                       current: Layout | None) -> tuple[Element, ...] | None:  # fmt: skip
        """The elements a layout is set against, which names a member's ``newtype``.

        ROOT compares a layout with the class **as the session knew it when the file was read**,
        which is what ``DESCRIBED`` keeps. A session that **declared** the class - an ``#include``
        and no dictionary - has the class in memory from the first read, laid out in the emulated
        spelling (``R__CreateEmulatedElement``'s), so *every* file layout is set against that,
        the current one included: ``io/stdpair``'s ``2_*_0_*`` families print the file's mapped
        layout as ``type= 3 newtype=13`` read with action ``203``. The emulated copies *are* that
        spelling, so they are set against nothing and print neither.

        A dictionary - and nothing at all, where the class is made from a file's first record -
        describes no layout of its own here, so only an older layout is set against the class's
        current one, which is what ``0_*``/``1_*`` and ``4_*`` print.
        """
        own = self._own_spelling()
        if own is not None:
            return None if _emulated_spelling(layout[2]) else own
        compared = mine or current
        return compared[2] if compared is not None and layout is not current else None

    def _own_spelling(self) -> tuple[Element, ...] | None:
        """The elements of the class's own layout, where the session *declared* it in time.

        A pair is never given a layout of its own here - ``winfo`` models no layout for one - so
        the class's own layout is read off a file's emulated copy of it, the spelling
        ``R__CreateEmulatedElement`` makes: that is the one ROOT builds from the declaration, and
        it is what round 119 measured must be **recognised from the file's own copy** rather than
        rebuilt, because the checksum of those same elements is not the file's.
        """
        if (DESCRIBED.get(self._name) != "declaration" and not self._reemulated()
                and not self._own_dictionary()):  # fmt: skip
            return None
        own = next(
            (info for info in FILE_INFOS.get(self._name, []) if _emulated_spelling(info[2])), None
        )
        return None if own is None else own[2]

    def _held(self) -> tuple[Any, list[TStreamerInfo], dict[int, TStreamerInfo]]:
        """Every layout the class knows - its current one, then each a file described it with -
        and the same layouts by version, kept once so that what a program compares is one object."""
        mine = self._layout()
        current = self._current_layout()
        signature = (tuple(FILE_INFOS.get(self._name, [])), mine, current,
                     self._versioned(), self._name in RELOADED)  # fmt: skip
        kept = self.__dict__.get("_held_kept")
        if kept is not None and kept[0] == signature:
            return signature, kept[1], kept[2]
        held = self._held_layouts(mine, current)
        by_version: dict[int, TStreamerInfo] = {}
        for entry in held:
            by_version.setdefault(int(entry.GetClassVersion()), entry)
        self.__dict__["_held_kept"] = (signature, held, by_version)
        return signature, held, by_version

    def _own_is_mapped(self) -> bool:
        """Is the class's own layout the file's **mapped** spelling rather than the emulation's?

        Two states lay a class out from something that is not an emulation: a library's dictionary
        of the class **itself** - ROOT files that compiled layout at slot 0 - and an ``#include``
        that declares it. The other two states, a dictionary of a *member's* type and a load that
        re-emulated the class, give it the emulation's spelling instead.
        """
        return self._own_dictionary() or DESCRIBED.get(self._name) == "declaration"

    def _keeps_records(self) -> bool:
        """Does every layout a file recorded stand in the array, rather than a copy being dropped?

        A load that re-emulated a class nothing described leaves each record where it was met, and
        so does a class with a **dictionary of its own**: ROOT lays the class out from that
        dictionary and keeps the emulation it built beside it. A class spelled one way already - a
        declaration's, a member's dictionary's - treats a file's copy of that spelling as that
        layout. A class met in a file before anything declared it keeps the file's too - but
        for a pair, which ROOT emulates from its name whether a file describes it or not.
        """
        # A synthetic pair already uses its first file record as its current layout.
        file_first = (
            not _synthetic_pair(self._name)
            and not self._versioned()
            and self._name in FILE_INFOS
            and DESCRIBED.get(self._name) is None
            and not _synthetic_pair(self._name)
        )
        return self._reemulated() or self._own_dictionary() or file_first

    def _held_layouts(self, mine: Layout | None, current: Layout | None) -> list[TStreamerInfo]:
        """The current layout, the one in memory where the file's is another, then each a file
        described the class with - emulated and built where nothing in memory describes it."""
        keeps = self._keeps_records()
        held = [] if current is None else self._current_entries(current, mine, keeps)
        same = current[0] if current is not None else None
        emulated_built = mine is None and _synthetic_pair(self._name)
        for info in FILE_INFOS.get(self._name, []):
            if keeps or info[0] != same:
                held.append(self._entry(info, emulated_built, False))
        return held

    def _current_entries(
        self, current: Layout, mine: Layout | None, keeps: bool
    ) -> list[TStreamerInfo]:
        """The current layout, the duplicate a load makes of it, and the one in memory."""
        built = mine is not None or _synthetic_pair(self._name)
        entries = [self._entry(current, built, current is mine)]
        if self._name in RELOADED and not keeps:
            # A load re-emulated the class, so its current layout is in the array twice.
            entries.append(self._entry(current, built, current is mine))
        if mine is not None and mine[0] != current[0]:
            entries.append(self._entry(mine, True, True))
        return entries

    def _own_dictionary(self) -> bool:
        """Has a **library** the session loaded a dictionary of the class itself?

        That is a different state from a member's dictionary (``DESCRIBED``'s ``"dictionary"``):
        with the pair's own dictionary loaded ROOT lays the class out **from it** - the file's
        *mapped* spelling - and the emulation it built sits beside that layout, which is why
        ``io/stdpair``'s eight ``3_*`` families list the mapped layout as current, the emulation at
        ``#1`` and the file's own record of the mapped spelling at ``#2``.
        """
        return _dictionaried(self._name)

    def _reemulated(self) -> bool:
        """Did a **load** re-emulate the class after its files were read, nothing describing it?

        ROOT's ``TClass::Update`` runs the emulation again through the collection proxy once the
        types a class's members hold have a dictionary, and a class nothing described gains the
        layout that emulation makes - while every layout its files recorded stays at the slot it
        was met at, which is why ``io/stdpair``'s ``0_*_1_0``/``1_*_1_0`` families list the
        emulation three times round the mapped layout. A load **before** the reads is
        ``DESCRIBED``'s ``"dictionary"`` instead, and there a file's copy of the emulation is that
        same layout, dropped when it is met.
        """
        return DESCRIBED.get(self._name) is None and self._name in RELOADED

    def _indexed_by_version(self, mine: Layout | None) -> bool:
        """Is the layouts array indexed by class version? ROOT's is for a versioned class and for
        an emulated one, whose files numbered the layouts; a class in memory told apart by
        checksum alone lists as it met them."""
        return self._versioned() or (
            mine is None and any(int(info[1]) for info in FILE_INFOS.get(self._name, []))
        )

    def FindStreamerInfo(self, checksum: int) -> TStreamerInfo | None:
        """``FindStreamerInfo``: the layout with that checksum, in memory or read."""
        mine = self._layout()
        if mine is not None and mine[0] == checksum:
            return self.GetStreamerInfo()
        found = [i for i in FILE_INFOS.get(self._name, []) if i[0] == checksum]
        return TStreamerInfo(self._name, found[0], versioned=self._versioned()) if found else None

    def GetStreamerInfos(self) -> Any:
        """``GetStreamerInfos``: every layout known - the one in memory, and each a file read
        describes it with that is not that one.

        ROOT keeps a versioned class's layouts in a ``TObjArray`` **indexed by version**, so
        ``At(n)`` is version ``n``'s and a version the class has no layout of is an empty slot -
        ``roottest``'s ``AddVersion-1-4`` reads a file holding versions 1 and 3 beside a
        library at version 2 and lists them at 1, 2, 3, and a class whose files recorded 2 and
        3 has an empty slot at 1 and ``GetSize()`` 4. A class told apart by checksum has no
        version to be indexed by, so there the layout in memory comes first and each file's
        follows as it was met.
        """
        from .collections import TObjArray

        #: Asking registers the class's own layout at its slot, as ``TClass::GetStreamerInfo``
        #: does, which is what makes a file read afterwards a collision rather than a free slot.
        REGISTERED.add(self._name)
        signature, held, _by_version = self._held()
        kept = self.__dict__.get("_infos_kept")
        if kept is not None and kept[0] == signature:
            return kept[1]
        made = TObjArray(STREAMER_INFO_SLOTS)
        slots: dict[int, TStreamerInfo] = {}
        mine = self._layout()
        if self._own_dictionary() and not self._versioned():
            # A class with a dictionary of its **own** is listed from slot 0: ROOT registers the
            # layout that dictionary gives it there - an unversioned class has no class version to
            # file it under - and each record a file holds from 1, in the order it was met. That is
            # why ``io/stdpair``'s ``3_*`` families print ``#1`` and ``#2`` beside a current layout
            # that is not in the walk at all.
            for entry in held:
                made.Add(entry)
                slots[made.GetEntriesFast() - 1] = entry
            made.Expand(max(made.GetEntriesFast(), STREAMER_INFO_SLOTS))
        elif self._indexed_by_version(mine):
            # A versioned class's layouts, and an emulated class's, are **indexed by class
            # version**: ``At(n)`` is version ``n``'s, a version the class has no layout of is an
            # empty slot, and the array reports the room it has rather than the entries it holds -
            # measured on the 6.40 oracle, a class of two layouts answers ``GetSize() 13`` and
            # ``GetLast() 2``, which is what lets a walk from ``GetSize() - 1`` down to 1 reach
            # the highest version.
            ordered = sorted(held, key=lambda entry: int(entry.GetClassVersion()))
            taken: set[int] = set()
            for entry in ordered:
                version = _free_version(self._name, int(entry.GetClassVersion()), taken)
                while version in taken:
                    # A load can register a layout twice, and one already at its version is the
                    # next free slot: ROOT's array holds the duplicate above the current one.
                    version += 1
                taken.add(version)
                made.AddAt(entry, version)
                slots[version] = entry
            made.Expand(max(made.GetEntriesFast(), STREAMER_INFO_SLOTS))
        else:
            # A class in memory lists its own layout first and each file's as it was met.
            for entry in held:
                made.Add(entry)
                slots[made.GetEntriesFast() - 1] = entry
        self.__dict__["_infos_kept"] = (signature, made)
        self.__dict__["_slots"] = (signature, slots)
        return made

    # -- members and bases --------------------------------------------------------------------

    def _member_layout(self) -> Layout | None:
        """File-only classes expose the same data members and bases as loaded classes."""
        return INFOS.get(self._name) or self._file_layout()

    def _member_specs(self) -> tuple[tuple[Any, ...], ...] | None:
        """A declared class's or namespace's members, with the access and kind ROOT reports."""
        cls = self._declared()
        if cls is not None:
            meta = cls.__dict__.get("_cxx_member_meta_")
            if meta is not None:
                return tuple(meta)
        instance = _instance_types(self._name)
        if instance is not None:
            primary = TClass(self._name.partition("<")[0])
            meta = primary._member_specs()
            if meta is not None:
                bindings = instance[0]
                return tuple(_substituted_spec(spec, bindings) for spec in meta)
        return _namespace_specs(self._name)

    def _fields(self) -> list[tuple[str, str, str, tuple[Any, ...]]]:
        cls = self._declared()
        if cls is not None:
            return [tuple(field) for field in cls.__dict__["_cxx_layout_"][2]]
        instance = _instance_types(self._name)
        if instance is not None:
            primary = TClass(self._name.partition("<")[0])
            return [(n, _substituted(t, instance[0]), c, d) for n, t, c, d in primary._fields()]
        return self._described_fields()

    def _described_fields(self) -> list[tuple[str, str, str, tuple[Any, ...]]]:
        pair = _pair_fields(self._name)
        if pair is not None:
            return pair
        layout = self._member_layout()
        elements = () if layout is None else layout[2]
        members = [e for e in elements if e[0] != "TStreamerBase"]
        return [(e[1], e[8], e[2], tuple(e[7][: e[6]])) for e in members]

    def _cxx_fields(self) -> list[tuple[str, str, str, tuple[Any, ...]]] | None:
        """The members a macro's translation wrote for this class, or ``None`` for a class no
        macro declared - what :func:`_member_offsets` needs and what no other class can answer."""
        return self._fields() if self._declared() is not None else None

    def _base_names(self) -> list[str]:
        instance = _instance_types(self._name)
        if instance is not None and self._declared() is None:
            bindings, patterns = instance
            return [_substituted(base, bindings) for base in patterns]
        streams = stream_bases(self._name)
        return streams if streams is not None else self._described_bases()

    def _described_bases(self) -> list[str]:
        cls = self._declared()
        if cls is not None:
            return [str(base) for base in cls.__dict__["_cxx_layout_"][1]]
        info = self._member_layout()
        if info is not None:
            return [e[1] for e in info[2] if e[0] == "TStreamerBase"]
        return _python_bases(self._class())

    def _base_classes(self) -> list[TClass]:
        return [TClass(name) for name in self._base_names()]

    def GetListOfBases(self) -> Any:
        from .collections import TList

        made = TList()
        for name in self._base_names():
            made.Add(TBaseClass(name, self))
        return made

    def GetBaseClass(self, name: Any) -> TClass | None:
        """``GetBaseClass``: ``name`` if this class derives from it, at any depth - and the class
        itself when it is the name, as a class is-a itself: ROOT answers one's own name back
        (measured on the 6.40 oracle, ``TNamed->GetBaseClass("TNamed")`` is a class), which
        is what a walk over the classes that may fill a pointer of its type finds."""
        wanted = name.GetName() if isinstance(name, TClass) else str(name)
        wanted = _known_as(wanted)
        if wanted == self._name:
            return self
        for base in self._base_classes():
            if base.GetName() == wanted:
                return base
            deeper = base.GetBaseClass(wanted)
            if deeper is not None:
                return deeper
        return None

    def GetListOfEnums(self, load: bool = False) -> Any:
        """``GetListOfEnums``: the enumerations the class - or the namespace - declares.

        ROOT keeps one table of the interpreter's enumerations and answers a class with the
        part of it that class owns, so this is a filter of the session's table and not a
        list of its own: a class declaring no enum answers with an empty ``TListOfEnums``,
        never with ``nullptr`` (roottest's ``execEnumsTest`` dereferences it).

        ``load`` is the autoloading ROOT would do to fill the list in by reading the class's
        payload, which no library here is read for - so it changes nothing, as an enum the
        interpreter has not declared is one nothing here can find.
        """
        from .troot import class_enums

        return class_enums(self._name)

    def GetListOfDataMembers(self, load: bool = True) -> Any:
        """``GetListOfDataMembers``: the class's members - and its enum constants, which C++
        lists as members too (``TObject::kZombie`` is one of ``TNamed``'s)."""
        return TListOfDataMembers(self)

    def GetListOfUsingDataMembers(self, load: bool = True) -> Any:
        """``GetListOfUsingDataMembers``: data members this class or namespace pulls in by
        ``using Base::member``, in declaration order, as ``TDataMember``s."""
        made = TList()
        specs = self._member_specs()
        if specs is not None:
            for spec in specs:
                if spec[4] == "using":
                    made.Add(TDataMember(
                        self, spec[0], spec[1], spec[2], spec[3],
                        kind=spec[4], access=spec[5], flags=spec[6],
                    ))
        return made

    def _constants(self) -> list[str]:
        """The enum constants the class declares itself: the names a dictionary lists beside
        its data members."""
        cls = self._class()
        if cls is None:
            return []
        return [name for name, value in vars(cls).items()
                if _is_constant(name, value)]  # fmt: skip

    def GetListOfAllPublicDataMembers(self, load: bool = True) -> Any:
        """Every data member, this class's and its bases'."""
        made = self.GetListOfDataMembers()
        for base in self._base_classes():
            for member in base.GetListOfAllPublicDataMembers():
                made.Add(member)
        return made

    def GetDataMember(self, name: Any) -> TDataMember | None:
        """``GetDataMember``: a member by name - this class's or a base's, as ROOT finds one."""
        wanted = str(name).split("[")[0]
        return next(
            (m for m in self.GetListOfAllPublicDataMembers() if m.GetName() == wanted), None
        )

    def GetDataMemberOffset(self, name: Any) -> int:
        """``GetDataMemberOffset(name)``: where a data member starts in the object, in bytes.

        ``0`` is what ROOT answers for a member it cannot place, which a program checks before
        it steps an object by that offset; the numbers here are the class's own
        ``_cxx_offsets_`` - the translation's for a class a macro declared, and ROOT's own
        layout for the classes this kit ships that a program writes through, such as
        ``TBasket`` and the byte it keeps its IO features in.
        """
        wanted = str(name).split("[")[0]
        started = _member_offsets(self)
        if started is None:
            cls = self._class()
            found = cls.__dict__.get("_cxx_offsets_") if cls is not None else None
            started = dict(found) if found is not None else {}
        return int(started.get(wanted, 0))

    def GetMissingDictionaries(self, result: Any, recurse: bool = False) -> None:
        """``GetMissingDictionaries``: fill ``result`` - a ``THashTable`` - with the ``TClass``es
        of the classes no dictionary describes.

        The class itself where nothing describes it, and the class of each of its data
        members - a member of ``std::vector<Elem>`` adds ``vector<Elem>`` and, a standard
        container's elements being what the interpreter describes of it, ``Elem``. With
        ``recurse`` those classes' own members are walked too; without it a class it found is
        listed and not walked, as ROOT lists what a class refers to and leaves the descent to
        the walk into it. A class a dictionary here describes - ROOT's own, or one a built
        dictionary was loaded for - is not among them.
        """
        self._missing_into(result, bool(recurse), set(), members=True)

    def _missing_into(self, result: Any, recurse: bool, seen: set[str], members: bool) -> None:
        """Add the classes ``self`` refers to that no dictionary describes, walking their
        members when ``members`` - or a recursion, or a description - says to."""
        if self._name in seen:
            return
        seen.add(self._name)
        described = not self._dictless()
        if not described:
            result.Add(self)  # ``seen`` has each class once, however many members are of it
            for base in self._base_names():
                TClass(base)._missing_into(result, recurse, seen, members=False)
        if recurse or members or described:
            for klass in self._referenced(recurse):
                klass._missing_into(result, recurse, seen, members=recurse)

    def _referenced(self, recurse: bool) -> list[TClass]:
        """The classes the class's data members are, as ``GetMissingDictionaries`` walks them:
        each member's own class, a standard container's elements', and with ``recurse`` the
        arguments of any template instance.

        An instance of a standard container or of a wrapper has no data members to read here -
        the interpreter describes ``vector<Elem>`` from its element - so what it refers to is
        what it holds.
        """
        if _template(self._name) or _wrapper(self._name):
            return _classes_of(_arguments(self._name))
        found = self._member_classes(recurse)
        if recurse:
            found.extend(_classes_of(_arguments(self._name)))
        return found

    def _member_classes(self, recurse: bool) -> list[TClass]:
        """Each data member's class, and - a standard container's or a wrapper's, whose
        elements the interpreter describes as its members - the classes it holds."""
        found: list[TClass] = []
        for _, spelled, _, _ in self._fields():
            name = _class_spelling(str(spelled))
            if name is None:
                continue
            found.append(TClass(name))
            if recurse or _template(name) or _wrapper(name):
                found.extend(_classes_of(_arguments(name)))
        return found

    def _dictless(self) -> bool:
        """Is this a class no dictionary describes?

        ROOT's own classes are described by the kit's layouts, and one a loaded dictionary
        selected is described by it - a dictionary's other classes, translated with it, have
        no dictionary of their own. A standard container is described where ROOT's own
        dictionaries instantiate it, for the built-in types, and otherwise only where one was
        generated for it: a member of ``std::vector<Elem>`` is ``vector<Elem>`` even when
        ``Elem`` itself has a dictionary. A wrapper that streams what it holds -
        ``std::unique_ptr<T>``, ``std::array<T, N>``, ``std::tuple<...>`` - is described by
        what it holds, and is never itself a class a dictionary is missing for.
        """
        name = self._name
        if name in INFOS or name in GENERATED or _last(name) in GENERATED:
            return False
        if _instance(name):
            if _wrapper(name):
                return False
            if _template(name):
                return not all(_built_in(each) for each in _arguments(name))
            return True
        return _declared(name) is not None or _class_named(name) is None

    def BuildRealData(self, name: Any = None) -> None:
        """``BuildRealData``: work out the flat list of the class's persistent members.

        ROOT builds it from the interpreter's description of the class and caches it, which
        is what makes it right to ask once ``gInterpreter->Declare`` has made the class known:
        asking before that would have been too soon, and ROOT's own comment on
        ``execInitOrder`` says so. ``name`` is a ``TClass`` to build the real data of instead,
        as ROOT lets a caller hand one in.
        """
        target = name if isinstance(name, TClass) else self
        REAL_INFOS[target.GetName()] = _real_data_of(target)

    def GetListOfRealData(self) -> Any:
        """``GetListOfRealData``: the persistent members, each at the offset it is held at.

        A class's members as an object of it holds them: the class's own, then the ones it
        inherits with nothing in front of their names, and a member that is an object of a
        class of its own followed by that object's members named after it. A class nothing
        has asked the real data of yet is built here, as ROOT builds one on demand.
        """
        from .collections import TList

        if self._name not in REAL_INFOS:
            REAL_INFOS[self._name] = _real_data_of(self)
        made = TList()
        for data in REAL_INFOS[self._name]:
            made.Add(data)
        return made

    def GetListOfMethods(self, load: bool = True) -> Any:
        """``GetListOfMethods``: the class's own functions, by name.

        A class C++ declared lists the functions its translation describes, and after them the
        ones only the namespace's class carries - ``Class``, ``IsA``, the ``ClassDef`` helpers.
        A class only the interpreter describes lists the functions a search has made so far, as
        ROOT's list of them holds what the interpreter has been asked for.
        """
        made = TListOfFunctions()
        made._function_owner = self
        for method in self._methods():
            made.Add(method)
        return made

    def GetListOfMethodOverloads(self, name: Any) -> Any:
        """``GetListOfMethodOverloads``: every method of this class called ``name``."""
        made = TListOfFunctions()
        made._function_owner = self
        for method in self._methods():
            if method.GetName() == str(name):
                made.Add(method)
        return made

    def GetNmethods(self) -> int:
        """``GetNmethods``: number of methods declared directly on this class."""
        return len(self.GetListOfMethods())

    def GetNdata(self) -> int:
        """``GetNdata``: number of data members declared directly on this class."""
        return len(self.GetListOfDataMembers())

    def GetListOfAllPublicMethods(self, load: bool = True) -> Any:
        """Every public method, this class's and its bases'."""
        made = self.GetListOfMethods(load)
        for base in self._base_classes():
            for method in base.GetListOfAllPublicMethods(load):
                made.Add(method)
        return made

    def GetMenuItems(self, items: Any = None) -> Any:
        """``GetMenuItems``: list of context-menu method items on this class."""
        from .collections import TList

        return items if items is not None else TList()

    def GetMenuList(self) -> Any:
        """``GetMenuList``: the items of the menu a right click on an object opens, which at
        first are one, standing for all ROOT's own; what a macro adds to it stays in it."""
        from .classmenus import menu_of

        return menu_of(self)

    def MakeCustomMenuList(self) -> None:
        """``MakeCustomMenuList``: each function of the menu an item of its own, to change."""
        from .classmenus import write_out

        write_out(self)

    def GetSchemaRules(self, create: bool = False) -> Any:
        """``GetSchemaRules``: the :class:`TSchemaRuleSet` registered for this class."""
        from .schemarules import rules_for

        found = rules_for(self._name, create=create)
        if found is not None:
            found.SetClass(self)
        return found

    def AddRule(self, rule: Any) -> None:
        """``AddRule``: parse and attach a schema-evolution rule string to this class."""
        from .schemarules import register_rule

        text = str(rule)
        if "targetClass=" not in text:
            text = f'targetClass="{self._name}" {text}'
        register_rule(text)

    def AdoptSchemaRules(self, rules: Any) -> None:
        """``AdoptSchemaRules``: replace this class's schema rule set with ``rules``."""
        from .schemarules import RULES

        rules.SetClass(self)
        RULES[self._name] = rules

    def _methods(self) -> list[Any]:
        """The class's functions as :meth:`GetListOfMethods` lists them.

        A class's are made once and kept, so the ``TMethod`` a search answers with is still the
        list's after - and whatever a dictionary does to the class later.
        """
        cls = self._class()
        if cls is None:
            rows = _namespace_methods(self._name)
            if rows is not None:
                return [
                    TMethod(signature[0], self, tuple(signature), meta=meta)
                    for signature, meta in rows
                ]
            template = _template_parts(self._name)
            if template is not None:
                return _instantiated_methods(self, *template)
            kept = INTERPRETED_METHODS.get(self._name)
            if kept:
                return kept
            if self._name in ("std::string", "string"):
                return [TMethod("find", self, _STRING_FIND)]
            return self._pointer_methods()
        kept = METHODS.get(cls)
        if kept is None:
            kept = METHODS[cls] = self._made_methods(cls)
        return kept

    def _pointer_methods(self) -> list[TMethod]:
        """Standard smart pointers have public members even without a class declaration."""
        head = self._name.partition("<")[0]
        args = _arguments(self._name)
        if head not in ("shared_ptr", "__shared_ptr", "unique_ptr") or not args:
            return []
        pointer = args[0] + "*"
        assigned = self._name + "&&" if head == "unique_ptr" else "const " + self._name + "&"
        methods: list[tuple[str, str, tuple[str, ...], bool]] = [
            ("get", pointer, (), True),
            ("operator->", pointer, (), True),
            ("operator=", self._name + "&", (assigned,), False),
            ("swap", "void", (self._name + "&",), False),
            ("reset", "void", (), False),
            ("operator bool", "bool", (), True),
        ]
        if head == "unique_ptr":
            methods.append(("release", pointer, (), False))
        else:
            methods.append(("use_count", "long", (), True))
        return [
            TMethod(n, self, (n, result, params, const, False, False, False, False, ""))
            for n, result, params, const in methods
        ]

    def _made_methods(self, cls: type) -> list[Any]:
        """The ``TMethod`` of each function ``cls`` describes, then one a Python name alone made."""
        every = list(cls.__dict__.get("_cxx_methods_", ()))
        meta = tuple(cls.__dict__.get("_cxx_method_meta_", ()))
        described: list[tuple[tuple[Any, ...], Any]] = []
        for index, signature in enumerate(every):
            row_meta = meta[index] if index < len(meta) else None
            if signature[7] or (row_meta is not None and row_meta[1] == "delete"):
                continue
            described.append((signature, row_meta))
        found = [
            TMethod(signature[0], self, tuple(signature), meta=row_meta)
            for signature, row_meta in described
        ]
        builtins = _BUILTIN_SIGNATURES.get(cls.__name__, ())
        built = [TMethod(signature[0], self, tuple(signature)) for signature in builtins]
        found.extend(built)
        found.extend(self._implicit_specials(cls, every, meta))
        found.extend(self._using_methods(cls))
        found.extend(self._using_constructors(cls))
        raw_sigs = [signature for signature, _ in described] + list(builtins)
        found.extend(self._python_only(cls, _spelled_names(every, raw_sigs)))
        return found

    def _using_methods(self, cls: type) -> list[Any]:
        """Methods pulled in by a class-scope ``using Base::name;`` declaration."""
        return [
            TMethod(row[0], self, tuple(row), meta=meta, using=True, target_access=origin)
            for row, meta, origin in _using_method_rows(cls)
        ]

    def _using_constructors(self, cls: type) -> list[Any]:
        """Constructors a class inherits from ``using Base::Base;``."""
        return [
            TMethod(row[0], self, tuple(row), meta=meta, using=True, target_access=origin)
            for row, meta, origin in _using_constructor_rows(cls)
        ]

    def _method_group(self, wanted: str) -> list[Any]:
        """Every method of one name, including the ones a group lookup materialises."""
        cls = self._class()
        if cls is None:
            if _namespace_methods(self._name) is not None:
                return [m for m in self._methods() if m.GetName() == wanted]
            template = _template_parts(self._name)
            if template is not None:
                made = self._template_method(wanted)
                return [made] if made is not None else []
            return []
        return _group_methods(self, cls, wanted)

    def _template_method(self, wanted: str) -> Any:
        """The template method named ``wanted`` if ROOT can instantiate it, else ``None``."""
        cls = self._class()
        template = _template_parts(self._name)
        if cls is None and template is not None:
            cls, bindings, namespace = template
        elif cls is not None:
            bindings, namespace = {}, self._name.rpartition("::")[0]
        else:
            return None
        return _template_method_row(self, cls, wanted, bindings, namespace)

    def _python_only(self, cls: type, spelled: set[str]) -> list[Any]:
        """The ``TMethod`` of each attribute the class has only because Python gave it the name."""
        found: list[Any] = []
        for name in sorted(vars(cls)):
            # Each overload's generated helper is already represented by its C++ signature.
            public = re.sub(r"__[0-9]+$", "", name)
            if public in spelled or name.startswith("_") or not callable(getattr(cls, name)):
                continue
            found.append(TMethod(name, self))
        return found

    def _implicit_specials(self, cls: type, signatures: Any, metas: Any) -> list[Any]:
        """The members C++ declares for a class that does not spell them, as ROOT lists them.

        A dictionary describes every one of them, in this order - ``TheStruct`` in
        ``assertTmpltDefArgCtor`` is listed as ``(char*)``, ``()``, ``(const TheStruct&)``,
        ``operator=(const TheStruct&)``, ``(TheStruct&&)``, ``operator=(TheStruct&&)`` and
        ``~TheStruct()`` - and the move operations are the ones a user-declared destructor, copy
        constructor or assignment takes away: ``NoCtor``, whose destructor is its own, lists the
        copy pair and no move.
        """
        name = cls.__name__
        own = _own_specials(
            name, signatures, metas, base_moves=_base_specials(cls)[1],
        )
        assign_constexpr = not signatures and not _base_names(cls)
        made: list[tuple[tuple[Any, ...], tuple[Any, ...]]] = []
        if own.default and _base_specials(cls)[0]:
            made.append((_special(name, "", "constructor"), _implicit_meta((), True)))
        entries = (
            (f"const {name}&", "constructor", own.copy_ctor, True),
            (f"const {name}&", "assignment", own.copy_assign, assign_constexpr),
            (f"{name}&&", "constructor", own.moves, True),
            (f"{name}&&", "assignment", own.moves, assign_constexpr),
        )
        for written, kind, absent, constexpr in entries:
            if absent:
                row = _special(name, written, kind)
                made.append((row, _implicit_meta(row[2], constexpr)))
        if own.destructor:
            row = (f"~{name}", "void", (), False, False, True, False, False, "destructor")
            made.append((row, _implicit_meta((), True)))
        return [TMethod(row[0], self, tuple(row), meta=meta) for row, meta in made]

    def GetMethodAny(self, name: Any) -> Any:
        return next((m for m in self.GetListOfMethods() if m.GetName() == str(name)), None)

    def GetMethodAllAny(self, name: Any) -> Any:
        found = self.GetMethodAny(name)
        if found is not None:
            return found
        for base in self._base_classes():
            found = base.GetMethodAllAny(name)
            if found is not None:
                return found
        return None

    def GetMethod(self, method: Any, params: Any = "", isconst: bool = False) -> Any:
        """``GetMethod``: the function called ``method`` that ``params`` - its parameters'
        types, comma separated - can be given, as ``GetMethodWithPrototype`` finds it."""
        return self.GetMethodWithPrototype(method, params, isconst, kConversionMatch)

    def GetMethodWithPrototype(self, name: Any, proto: Any = "", isconst: bool = False,
                               mode: int = kConversionMatch) -> Any:  # fmt: skip
        """``GetMethodWithPrototype``: the function called ``name`` that ``proto`` - its
        parameters' types - can be given, or ``nullptr`` when the class has none.

        ``isconst`` asks for one a const object can call: a const member or a static one. A
        non-const object prefers the non-const overload, as C++ overload resolution does. A
        function looked up in a class only the interpreter describes is made here and stays in
        its list, as ROOT asks the interpreter for it and keeps the ``TMethod`` it made: that is
        what lets a program hold the method across the dictionary a later
        ``GenerateDictionary`` gives the class (roottest's ``ReuseMethod``).
        """
        wanted = _parameters(proto)
        candidates = [
            found for found in self._methods()
            if found.GetName() == str(name) and found._given(wanted, int(mode), bool(isconst))
        ]  # fmt: skip
        if candidates:
            return _preferred(candidates, bool(isconst))
        inherited = self._base_method(name, proto, isconst, mode)
        if inherited is not None:
            return inherited
        return self._interpreted_method(name, proto, wanted, isconst, mode)

    def _base_method(self, name: Any, proto: Any, isconst: bool, mode: int) -> Any:
        """The base class's lookup answer, if any base has one."""
        for base in self._base_classes():
            inherited = base.GetMethodWithPrototype(name, proto, isconst, mode)
            if inherited is not None:
                return inherited
        return None

    def _interpreted_method(self, name: Any, proto: Any, wanted: tuple[str, ...],
                            isconst: bool, mode: int) -> Any:
        """The function template or interpreter-made method matching the lookup, or None."""
        cls = self._class()
        if cls is not None:
            template = self._template_prototype(cls, str(name), wanted, bool(isconst), int(mode))
            if template is not None:
                return template
        if not self._made_here(str(name), str(proto)):
            return None
        made = TMethod(str(name), self)
        INTERPRETED_METHODS.setdefault(self._name, []).append(made)
        return made

    def _template_prototype(self, cls: type, name: str, wanted: tuple[str, ...],
                            isconst: bool, mode: int) -> Any:
        """The function template of ``cls`` that ``wanted`` instantiates, if any."""
        meta = tuple(cls.__dict__.get("_cxx_method_meta_", ()))
        for index, row in enumerate(cls.__dict__.get("_cxx_methods_", ())):
            if not row[7] or str(row[0]) != name:
                continue
            if isconst and not (row[3] or row[4]):
                continue
            row_meta = meta[index] if index < len(meta) else None
            if not _template_given(row, row_meta, wanted, mode):
                continue
            return TMethod(name, self, tuple(row), meta=row_meta)
        return None

    def GetFunctionTemplate(self, name: Any) -> Any:
        """``GetFunctionTemplate``: the member function template called ``name``, or ``nullptr``."""
        cls = self._class()
        if cls is None:
            return None
        kept = TEMPLATES.get(cls)
        if kept is None:
            kept = TEMPLATES[cls] = [
                TFunctionTemplate(each[0], self, tuple(each))
                for each in cls.__dict__.get("_cxx_methods_", ())
                if each[7]
            ]
        return next((each for each in kept if each.GetName() == str(name)), None)

    def _made_here(self, name: str, proto: str) -> bool:
        """Is the function one this kit makes for a class only the interpreter describes - a
        member every container declares with no argument, and nothing else?"""
        return self.GetState() == K_INTERPRETED and not proto and name in CONTAINER_METHODS

    # -- objects ---------------------------------------------------------------------------

    def New(self, *args: Any) -> Any:
        """``TClass::New``: a default-made object of the class - a container of the kit's for
        a standard container's, falling back to an I/O-constructor tag or bare allocation when
        the class hides its default constructor behind ``TRootIOCtor``."""
        if _template(self._name):
            from .declared import new_value

            return new_value(self._name)
        cls = self._class()
        if cls is None:
            raise TypeError(f"xrdroot.pyroot has no class {self._name} to make one of")
        if _is_abstract(cls):
            return None
        if self._name in NATIVE_CLASSES:
            return cls(*args)
        return _construct_for_io(cls)

    def DynamicCast(self, base: TClass, obj: Any, up: bool = True) -> Any:
        """``DynamicCast``: ``obj``, of this class, seen as of ``base`` - or, with ``up``
        false, ``obj`` of ``base`` seen as of this class again - as PyROOT gives it back:
        an object of the other type over the same state, and the original on the way back."""
        wanted = base._class() if up else self._class()
        if wanted is None or type(obj) is wanted:
            return obj
        original = obj.__dict__.get("_cast_of")
        if type(original) is wanted:
            return original
        view: Any = object.__new__(wanted)
        view.__dict__ = obj.__dict__.copy()
        view.__dict__["_cast_of"] = obj
        return view

    def AdoptStreamer(self, streamer: Any) -> None:
        """``AdoptStreamer``: install a custom streamer callable for this class."""
        self._custom_streamer = streamer

    def GetStreamer(self) -> Any:
        """``GetStreamer``: the custom streamer installed for this class, or ``None``."""
        return getattr(self, "_custom_streamer", None)

    def Streamer(self, obj: Any, buf: Any, onfile_class: Any = None) -> None:  # type: ignore[override]
        """``Streamer``: ``obj`` written into ``buf`` - or read from it, as it goes.

        C++ overloads this name in ``TClass``: ``Streamer(obj, buf)`` here hides
        ``TObject::Streamer(buf)`` there, an object streamed by its class, and Python's one
        name for both is why the signature differs from the base's.
        """
        custom = self.GetStreamer()
        if custom is not None:
            custom(buf, obj)
            return
        buf.StreamObject(obj, self)

    def Destructor(self, obj: Any, dtorOnly: bool = False) -> None:
        """``Destructor``: what the object's destructor does, which Python's collector frees."""
        destruct = getattr(obj, "_destruct", None)
        if callable(destruct):
            destruct()

    def IgnoreTObjectStreamer(self, ignore: bool = True) -> None:
        """``IgnoreTObjectStreamer``: objects of the class written without their ``TObject``."""
        from ...wobjects import IGNORED

        if ignore:
            IGNORED.add(self._name)
        else:
            IGNORED.discard(self._name)

    def CanIgnoreTObjectStreamer(self) -> bool:
        from ...wobjects import IGNORED

        return self._name in IGNORED

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TClass) and (self._name, self._file_only) == (
            other._name,
            other._file_only,
        )

    def __hash__(self) -> int:
        return hash(self._name)

    def __repr__(self) -> str:
        return f"<TClass {self._name}>"


class TBaseClass(TNamed):
    """``TBaseClass``: one base of a class, as ``GetListOfBases`` lists it."""

    def __init__(self, name: str, owner: TClass) -> None:
        TNamed.__init__(self, name, "")
        self._owner = owner

    def GetClassPointer(self, load: bool = True) -> TClass:
        return TClass(self._name)

    def GetDelta(self) -> int:
        return 0

    def IsSTLContainer(self) -> int:
        return 0


def _member_offsets(owner: Any) -> dict[str, int] | None:
    """Each data member's byte offset by name in a class a macro declared - a base's members among
    them - or ``None`` when this kit does not work that class's layout out.

    The numbers are the translation's own, written on the class it emitted (``_cxx_offsets_``, from
    :func:`xrdroot.pycxx.sizes.member_offsets`). A pair needs the actual template arguments
    to tell where the first member ends and the second begins.
    """
    if _synthetic_pair(owner._name):
        return {"first": 0, "second": _pair_shape(owner._name)[2]}
    if owner._cxx_fields() is None:
        return None
    cls = owner._declared()
    found = cls.__dict__.get("_cxx_offsets_") if cls is not None else None
    return dict(found) if found is not None else None


def _type_property(spelled: str) -> int:
    """``TClingDeclInfo::Property``'s type bits: const, pointer, reference, builtin."""
    from ...wclasses import TYPES

    text = str(spelled).strip()
    bits = 0
    while text.startswith("const "):
        bits |= kIsConstant
        text = text[len("const "):].strip()
    if text.endswith("*const"):
        bits |= kIsPointer | kIsConstPointer | kIsConstant
        text = text[: -len("const")].rstrip("* ").strip()
    elif text.endswith("*"):
        bits |= kIsPointer
        text = text.rstrip("*").strip()
    elif text.endswith("&"):
        bits |= kIsReference
        text = text.rstrip("&").strip()
    base = text.split("<", 1)[0].strip()
    if base in TYPES:
        bits |= kIsFundamental
    elif base:
        bits |= kIsClass
    return bits


#: C++ built-in type names ``TClingDeclInfo::Property`` marks fundamental. The
#: in-tree ``TYPES`` table is for data members and lacks ``void``, which is a builtin type as
#: far as clang's ``QualType::isBuiltinType`` is concerned.
_RETURN_FUNDAMENTAL = frozenset({
    "void", "bool", "char", "signed char", "unsigned char", "short", "short int",
    "unsigned short", "int", "unsigned int", "long", "long int", "unsigned long",
    "long long", "unsigned long long", "float", "double", "long double", "wchar_t",
    "char8_t", "char16_t", "char32_t", "Int_t", "UInt_t", "Long_t", "ULong_t",
    "Long64_t", "ULong64_t", "Float_t", "Double_t", "Bool_t", "Char_t", "UChar_t",
    "Short_t", "UShort_t", "Size_t", "Option_t",
})


def _method_return_bits(spelled: Any) -> int:
    """The type bits ``TClingDeclInfo::Property`` adds for a method's return type.

    Clang strips arrays, references and pointers before asking ``isBuiltinType``, and never
    sets ``kIsClass``: a class return contributes nothing beyond the reference or pointer bits.
    """
    text = str(spelled).strip()
    bits = 0
    while text:
        if text.startswith("const "):
            bits |= kIsConstant
            text = text[len("const "):].strip()
        elif text.endswith("*const"):
            bits |= kIsPointer | kIsConstPointer | kIsConstant
            text = text[: -len("const")].rstrip("* ").strip()
        elif text.endswith("*"):
            bits |= kIsPointer
            text = text.rstrip("*").strip()
        elif text.endswith("&"):
            bits |= kIsReference
            text = text.rstrip("&").strip()
        elif text.endswith("]"):
            at = text.rfind("[")
            if at < 0:
                break
            bits |= kIsArray
            text = text[:at].strip()
        else:
            break
    base = text.split("<", 1)[0].strip()
    if base in _RETURN_FUNDAMENTAL:
        bits |= kIsFundamental
    return bits


def _qualified_param(text: str, owner: str) -> str:
    """A parameter type's class written with the namespace of the class declaring the method."""
    namespace = owner.rpartition("::")[0]
    if not namespace or "::" in text.split("<", 1)[0]:
        return text
    match = re.match(r"^(const\s+)?([A-Za-z_]\w*)(.*)$", text.strip())
    if match is None:
        return text
    lead, base, tail = match.groups()
    from ...wclasses import TYPES

    if base in TYPES or base in _RETURN_FUNDAMENTAL:
        return text
    candidate = f"{namespace}::{base}"
    if _declared(candidate) is None:
        return text
    return f"{lead or ''}{candidate}{tail}"


def _meta_signature(signature: Any, meta: Any, owner: str = "") -> str:
    """ROOT's ``TClingMethodInfo::CreateSignature`` over a translated method's metadata."""
    names = meta[2] if meta[2] is not None else ()
    defaults = meta[3] if meta[3] is not None else ()
    mode = TClassEdit.kDropStd | TClassEdit.kDropStlDefault | TClassEdit.kKeepOuterConst
    parts = [
        _meta_parameter(param, index, names, defaults, owner, mode)
        for index, param in enumerate(signature[2])
    ]
    body = ", ".join(parts)
    if meta[5]:
        body += ",..."
    suffix = " const" if signature[3] else ""
    return f"({body}){suffix}"


def _meta_parameter(param: Any, index: int, names: Any, defaults: Any,
                    owner: str, mode: int) -> str:
    """One parameter's ROOT spelling, with its name and default when declared."""
    text = short_type(_qualified_param(str(param), owner), mode)
    name = names[index] if index < len(names) else ""
    if name:
        text += f" {name}"
    default = defaults[index] if index < len(defaults) else None
    if default is not None:
        text += f" = {default}"
    return text


def _meta_property(signature: Any, meta: Any, using: bool, target_access: str) -> int:
    """``TClingMethodInfo::Property`` for a method whose access and constexpr the engine noted."""
    access = meta[0]
    bits = kIsCompiled | _access_property(access) | _using_property(access, using, target_access)
    bits |= _signature_property(signature, meta)
    returns = "void" if signature[8] in ("constructor", "destructor") else signature[1]
    return bits | _method_return_bits(returns)


def _using_property(access: str, using: bool, target_access: str) -> int:
    """The reachability and ``using`` bits of a method's property word."""
    bits = kIsNotReacheable if access != "public" else 0
    if using:
        bits |= kIsUsing
        if target_access != "public":
            bits |= kIsNotReacheable
    return bits


def _signature_property(signature: Any, meta: Any) -> int:
    """The constexpr, static, const, virtual and pure bits of a method's property word."""
    bits = 0
    if meta[6]:
        bits |= kIsConstexpr
    if signature[4]:
        bits |= kIsStatic
    if signature[3]:
        bits |= kIsConstMethod
    if signature[6]:
        bits |= kIsVirtual
    if meta[1] == "0":
        bits |= kIsPureVirtual
    return bits


def _extra_property_bits(signature: Any, meta: Any) -> int:
    """The inlined, compiled and template-specification bits of ``ExtraProperty``."""
    bits = kIsInlined if signature[5] else 0
    templated = bool(signature[7]) or (meta is not None and bool(meta[4]))
    if templated:
        bits |= kIsCompiled
        if meta is not None:
            bits |= kIsTemplateSpec
    return bits


def _access_property(access: str) -> int:
    if access == "protected":
        return kIsProtected
    if access == "private":
        return kIsPrivate
    return kIsPublic


#: The bits each member flag in ``_cxx_member_meta_`` adds to ``TDataMember.Property``.
_FLAG_PROPERTY = {
    "static": kIsStatic,
    "const": kIsConstant,
    "constexpr": kIsConstexpr,
    "union": kIsUnionMember,
}

#: The bits each non-field member kind adds; enums are answered before this table.
_KIND_PROPERTY = {"static": kIsStatic, "using": kIsUsing}


def _flags_property(flags: tuple[str, ...]) -> int:
    bits = 0
    for flag in flags:
        bits |= _FLAG_PROPERTY.get(flag, 0)
    return bits


def _kind_property(kind: str) -> int:
    return _KIND_PROPERTY.get(kind, 0)


class TDataMember(TNamed):
    """``TDataMember``: one data member of a class, as declared - transient ones included."""

    def __init__(self, owner: TClass | None, name: str, spelled: str, comment: str,
                 dims: tuple[Any, ...], *, kind: str = "field", access: str = "public",
                 flags: tuple[str, ...] = ()) -> None:  # fmt: skip
        from .declared import comment_of

        TNamed.__init__(self, str(name), comment_of(comment))
        self._owner = owner
        self._spelled = str(spelled)
        self._dims = tuple(int(d) if d is not None else 0 for d in dims)
        self._kind = kind
        self._access = access
        self._flags = flags

    def Property(self) -> int:
        """``Property``: the access, type and storage bits ROOT's ``TDataMember`` reports."""
        access = self._access
        bits = _access_property(access)
        if self._kind == "enum":
            return bits | kIsEnum | kIsStatic
        bits |= _type_property(self._spelled)
        bits |= _kind_property(self._kind) | _flags_property(self._flags)
        if self._dims:
            bits |= kIsArray
        if access != "public":
            bits |= kIsNotReacheable
        return bits

    def GetClass(self) -> TClass | None:
        return self._owner

    def _owner_name(self) -> str:
        """The class's name, or nothing for a global variable, which no class owns."""
        return "" if self._owner is None else self._owner.GetName()

    def GetAttributeMap(self) -> Any:
        """``GetAttributeMap()``: genreflex ``<field>`` attribute map for this member."""
        from .interpmeta import member_attributes

        return member_attributes(self._owner_name(), self._name)

    def CreateAttributeMap(self) -> Any:
        """``CreateAttributeMap()``: ensure and return this member's :class:`TDictAttributeMap`."""
        from .interpmeta import member_attributes

        return member_attributes(self._owner_name(), self._name, create=True)

    def GetTypeName(self) -> str:
        """The type as the dictionary names it, less the stars of a pointer: ``Double32_t``,
        ``Int_t``, ``vector<int>``."""
        return self.GetFullTypeName().rstrip("*")

    def _qualified_spelling(self) -> tuple[str, str]:
        """The leading ``const`` of the member's spelling, and the rest."""
        text = self._spelled.strip()
        if text.startswith("const "):
            return "const ", text[len("const "):]
        return "", text

    def GetFullTypeName(self) -> str:
        from ...wdeclared import normalised

        prefix, text = self._qualified_spelling()
        return prefix + normalised(text, resolve=False) if text else ""

    def GetTrueTypeName(self) -> str:
        from ...wdeclared import normalised

        prefix, text = self._qualified_spelling()
        return prefix + normalised(text) if text else ""

    def _xml_transient(self) -> bool:
        """Whether genreflex XML marked this member transient or non-persistent."""
        attrs = self.GetAttributeMap()
        if attrs is None:
            return False
        if attrs.HasKey("transient") and attrs.GetPropertyAsString("transient").lower() == "true":
            return True
        return bool(
            attrs.HasKey("persistent")
            and attrs.GetPropertyAsString("persistent").lower() == "false"
        )

    def GetTitle(self) -> str:
        if not self._title and self._xml_transient():
            return "!"
        return super().GetTitle()

    def IsPersistent(self) -> bool:
        return not self._title.startswith("!") and not self._xml_transient()

    def IsaPointer(self) -> bool:
        return self._spelled.endswith("*")

    def IsBasic(self) -> bool:
        from ...wclasses import TYPES
        from ...wdeclared import parse_type

        found = parse_type(self._spelled)
        return not found.args and found.name in TYPES

    def IsEnum(self) -> bool:
        return self._kind == "enum"

    def SetterMethod(self, klass: Any = None) -> Any:
        """``SetterMethod(cl)``: a :class:`TMethodCall` bound to ``Set<Member>``."""
        from .interpmeta import TMethodCall

        stem = self._name[1:] if len(self._name) > 1 and self._name[0] == "f" else self._name
        owner = klass if klass is not None else self._owner
        return TMethodCall(owner, f"Set{stem}")

    def GetterMethod(self, klass: Any = None) -> Any:
        """``GetterMethod(cl)``: a :class:`TMethodCall` bound to ``Get<Member>``."""
        from .interpmeta import TMethodCall

        stem = self._name[1:] if len(self._name) > 1 and self._name[0] == "f" else self._name
        owner = klass if klass is not None else self._owner
        return TMethodCall(owner, f"Get{stem}")

    def IsSTLContainer(self) -> int:
        from ...wdeclared import STL_KINDS, parse_type

        return STL_KINDS.get(parse_type(self._spelled).name, 0)

    def GetArrayDim(self) -> int:
        return len(self._dims)

    def GetMaxIndex(self, dim: int) -> int:
        return self._dims[dim] if 0 <= dim < len(self._dims) else -1

    def GetArrayIndex(self) -> str:
        """``GetArrayIndex``: the counter a ``//[n]`` comment names, or nothing."""
        from ...wdeclared import Field, _counter_of

        counter = _counter_of(Field(self._name, self._spelled, self._title, self._dims))
        return counter or ""

    def GetUnitSize(self) -> int:
        from ...wclasses import TYPES
        from ...wdeclared import parse_type

        found = TYPES.get(parse_type(self._spelled).name)
        return 8 if self.IsaPointer() or found is None else found[2]

    def GetOffset(self) -> int:
        """``GetOffset``: where the member starts in its class, as the Itanium C++ ABI lays it out.

        A macro writes into an object by byte offset - ``*(int *)(((char *)obj) +
        member->GetOffset())`` is how roottest's ``datamodelevolution`` fills a class - so this is
        the member's own offset: each member at the next offset its alignment allows, in the order
        the class declares them, and a base's at where the base puts it. A member of a class whose
        layout this kit does not work out answers 0, as it always has.
        """
        found = _member_offsets(self._owner) or {}
        return found.get(self._name, 0)

    def GetOffsetCint(self) -> int:
        """``GetOffsetCint``: the member's byte offset as CINT reports it.

        This kit has no separate CINT layout, so the offset the layout walk works out is the one
        CINT would have recorded; a class whose layout it cannot work out answers zero, as
        :meth:`GetOffset` does.
        """
        return self.GetOffset()

    def GetDataType(self) -> Any:
        """``GetDataType``: the ``TDataType`` a basic member's own type is, ``None`` for a class.

        ``TDataMember::GetDataType`` is how a macro picks a member's filler by kind - roottest's
        ``datamodelevolution`` switches on ``GetDataType()->GetType()`` inside
        ``if (member->IsBasic())`` - so the code, the name and the size come from the one table the
        writer uses for a member's leaf.
        """
        from ...wclasses import TYPES

        found = TYPES.get(self.GetTrueTypeName())
        return None if found is None else TDataType(found[1], found[0], found[2])

    def GetComment(self) -> str:
        return self._title


#: The bytes and alignment of the types whose width nothing else here needs - the kit writes
#: a container member by member and never had to know how wide one is. ROOT's ``std::vector``
#: is three pointers and ``std::string`` a pointer and a small buffer, the same on every
#: machine this runs on.
_FIXED_SIZES: dict[str, tuple[int, int]] = {
    "vector": (24, 8), "string": (32, 8), "map": (48, 8), "set": (48, 8), "list": (24, 8),
}  # fmt: skip


def _aligned(offset: int, align: int) -> int:
    """The first place at or after ``offset`` a value aligned to ``align`` starts."""
    return (offset + align - 1) // align * align


def _dims_of(spelled: str, dims: tuple[Any, ...]) -> tuple[int, ...]:
    """The dimensions a member declared as ``spelled`` with ``dims`` holds.

    ``std::array<T, N>`` is an array of ``N`` as far as a real-data listing goes, which ROOT
    names ``m_a[3]`` rather than ``m_a``, and which is the one container whose width the
    declaration itself gives.
    """
    from ...wdeclared import parse_type

    found = tuple(int(dim) for dim in dims if dim is not None)
    parsed = parse_type(str(spelled).strip())
    if parsed.name == "array" and len(parsed.args) == 2:
        found += (int(parsed.args[1].name),)
    return found


def _size_align(spelled: str, seen: tuple[str, ...] = ()) -> tuple[int, int]:
    """``sizeof`` and ``alignof`` of one value of a member declared as ``spelled``, which is
    what places the member after it: a type nothing here knows - a class only a file describes,
    a template instantiation with no layout - takes no room. ``std::array<T, N>`` is one value
    of ``T`` here, so that a caller counting its ``N`` does not count them twice."""
    from ...wclasses import TYPES
    from ...wdeclared import parse_type

    text = str(spelled).strip()
    if text.endswith("*"):
        return (8, 8)
    parsed = parse_type(text)
    if parsed.name == "array" and len(parsed.args) == 2:
        return _size_align(parsed.args[0].name, seen)
    if not parsed.args and parsed.name in TYPES:
        return (TYPES[parsed.name][2], TYPES[parsed.name][2])
    if parsed.name in _FIXED_SIZES:
        return _FIXED_SIZES[parsed.name]
    return _class_size(TClass(parsed.name), seen)


def _pair_member(spelling: str) -> tuple[int, int]:
    """Use the active standard library sizes for the objects stored inline in a pair."""
    head = spelling.removeprefix("std::").partition("<")[0]
    if head == "pair":
        size, alignment, _ = _pair_shape(spelling)
        return size, alignment
    if head in _STL_CLASS_SIZES:
        return _STL_CLASS_SIZES[head], 8
    size, alignment = _size_align(spelling)
    # For an emulated class ROOT reserves a pointer and a word of bookkeeping.
    return (size, alignment) if size else (16, 8)


def _pair_shape(name: str) -> tuple[int, int, int]:
    """The complete object includes trailing padding to align the next pair in a vector."""
    fields = _pair_fields(name)
    if fields is None:
        return 0, 1, 0
    first, left = _pair_member(fields[0][1])
    second, right = _pair_member(fields[1][1])
    offset = _aligned(first, right)
    alignment = max(left, right)
    return _aligned(offset + second, alignment), alignment, offset


def _class_size(cls: TClass, seen: tuple[str, ...] = ()) -> tuple[int, int]:
    """The bytes an object of ``cls`` takes and what it is aligned to: each base's and then
    each own member's place, every one of them aligned to what it holds."""
    if cls.GetName() in seen:
        return (0, 1)
    seen += (cls.GetName(),)
    offset, align = 0, 1
    for base in cls._base_names():
        size, base_align = _class_size(TClass(base), seen)
        offset, align = _aligned(offset, base_align) + size, max(align, base_align)
    for _name, spelled, comment, dims in cls._fields():
        if comment.startswith("!"):
            continue
        size, member_align = _size_align(spelled, seen)
        count = 1
        for dim in _dims_of(spelled, dims):
            count *= dim
        offset, align = _aligned(offset, member_align) + size * count, max(align, member_align)
    return (_aligned(offset, align), align)


def _object_class(spelled: str) -> TClass | None:
    """The class a member declared as ``spelled`` is an object of, whose own members are that
    member's - a pointer's are not held by the object, and a container's are a listing of its
    own.

    A member of a class template's instantiation - ``MyVector<Double32_t> v1`` - is such an
    object too, and ROOT lists its members as ``v1.d32``: the instantiation is asked for by
    the whole spelling, since it is the instantiation and not the template that holds the
    layout. A standard container declares none, so a member of one has none either.
    """
    from ...wdeclared import parse_type

    text = str(spelled).strip()
    if text.endswith("*"):
        return None
    parsed = parse_type(text)
    if parsed.name in _FIXED_SIZES or parsed.name == "array":
        return None
    deeper = TClass(text)
    return deeper if deeper._fields() else None


def _bases_at(cls: TClass, prefix: str, base: int,
              seen: tuple[str, ...]) -> tuple[list[TRealData], int]:  # fmt: skip
    """Each base's members at the place the base starts, and the first offset after them."""
    made: list[TRealData] = []
    offset = 0
    for name in cls._base_names():
        size, align = _class_size(TClass(name), seen)
        offset = _aligned(offset, align)
        made.extend(_real_members(TClass(name), prefix, base + offset, seen))
        offset += size
    return made, offset


def _members_from(cls: TClass, prefix: str, base: int, offset: int,
                  seen: tuple[str, ...]) -> list[TRealData]:  # fmt: skip
    """Each persistent member of the class at the place it is held from ``offset`` on, and the
    members of the object it holds after it."""
    made: list[TRealData] = []
    listed = {member.GetName(): member for member in cls.GetListOfDataMembers()}
    for name, spelled, comment, dims in cls._fields():
        member = listed.get(name)
        if comment.startswith("!") or member is None:
            continue
        size, align = _size_align(spelled, seen)
        offset = _aligned(offset, align)
        found = _dims_of(spelled, dims)
        where = prefix + name + "".join(f"[{dim}]" for dim in found)
        made.append(TRealData(where, cls, member, base + offset))
        deeper = _object_class(spelled)
        if deeper is not None:
            made.extend(_real_members(deeper, prefix + name + ".", base + offset, seen))
        offset += size * max(1, _count(found))
    return made


def _real_members(cls: TClass, prefix: str, base: int,
                  seen: tuple[str, ...] = ()) -> list[TRealData]:  # fmt: skip
    """``TClass::BuildRealData``'s walk of one class: each persistent member at the place it
    is held, and, for a member that is an object of a class of its own, that class's members
    after it, named the member's name and then their own after a dot.

    A base's members are the object's own with no name in front of them. ROOT lists them
    after the class's own, though they are held before them, so the offset a base's members
    are given is the one the base really starts at and the order is ROOT's."""
    if cls.GetName() in seen:
        return []
    seen += (cls.GetName(),)
    inherited, offset = _bases_at(cls, prefix, base, seen)
    # ROOT lists a class's own members before the ones it inherits - ``Derived``'s ``fValue``
    # is its first real data and its base ``TObject``'s two come after - which is not the
    # order they are held in, as the base's bytes are the object's first.
    return _members_from(cls, prefix, base, offset, seen) + inherited


def _count(dims: tuple[int, ...]) -> int:
    """How many values a member of those dimensions holds."""
    count = 1
    for dim in dims:
        count *= dim
    return count


def _real_data_of(cls: TClass) -> list[TRealData]:
    """The flat list of a class's persistent members, as ROOT builds one on demand."""
    return _real_members(cls, "", 0)


class TRealData(TNamed):
    """``TRealData``: one persistent data member of an object, where the object holds it."""

    CLASS_TITLE = "Description of persistent data members"

    def __init__(self, name: str, owner: TClass, member: TDataMember, this_offset: int) -> None:
        TNamed.__init__(self, name, self.CLASS_TITLE)
        self._owner, self._member, self._this_offset = owner, member, this_offset

    def GetClass(self) -> TClass:
        return self._owner

    def GetDataMember(self) -> TDataMember:
        return self._member

    def GetThisOffset(self) -> int:
        return self._this_offset

    def GetOffset(self) -> int:
        return self._this_offset

    def IsPointer(self) -> bool:
        return self._member.IsaPointer()


class TStreamerInfo(TNamed):
    """``TStreamerInfo``: one layout of one class - its checksum, version and elements."""

    CLASS_TITLE = "Streamer information for one class version"

    def __init__(
        self, name: Any = "", info: tuple[int, int, tuple[Element, ...]] | None = None,
        built: bool = False, versioned: bool = True, from_file: bool = False,
        memory: tuple[Element, ...] | None = None,
    ) -> None:  # fmt: skip
        TNamed.__init__(self, str(name), "")
        self._layout = info
        self._checksum, self._version, elements = info if info is not None else (0, 1, ())
        self._memory = memory
        self._elements = [element_of(e) for e in elements]
        for element in self._elements:
            element._on_file = not built
        self._built = built
        self._versioned = versioned
        self._from_file = from_file
        self._as_read = False
        for element, offset in zip(self._elements, self._offsets(), strict=True):
            element._offset = offset

    def as_read(self) -> TStreamerInfo:
        """This layout as a file's record holds it, which nobody has laid out."""
        self._as_read = True
        for element in self._elements:
            element._offset = 0
        return self

    def GetClass(self) -> TClass:
        return TClass(self._name)

    def GetNumber(self) -> int:
        """Give this version a stable slot in the session's streamer list."""
        from .troot import gROOT

        infos = gROOT.GetListOfStreamerInfo()
        for index, held in enumerate(infos):
            if held is self:
                return index
        infos.Add(self)
        return int(infos.GetSize()) - 1

    def GetSize(self) -> int:
        """Size in memory includes alignment padding absent from the file."""
        return self.GetClass().Size()

    def GetClassVersion(self) -> int:
        return self._version

    def GetCheckSum(self, code: int = 0) -> int:
        return self._checksum

    def GetElements(self) -> Any:
        from .collections import TObjArray

        made = TObjArray()
        for element in self._elements:
            made.Add(element)
        return made

    def GetElement(self, index: int) -> TStreamerElement | None:
        return self._elements[index] if 0 <= index < len(self._elements) else None

    def GetNelement(self) -> int:
        return len(self._elements)

    def IsBuilt(self) -> bool:
        return self._built

    def Build(self, isTransient: bool = False) -> None:
        self._built = True

    def BuildCheck(self, file: Any = None, load: bool = True) -> bool:
        """``BuildCheck``: register and check this layout against the in-memory class."""
        del file, load
        self._built = True
        return not self._unmatched()

    def ForceWriteInfo(self, file: Any = None, force: bool = False) -> None:
        """``ForceWriteInfo``: record this class on ``file`` so its ``StreamerInfo`` is written."""
        del force
        self._built = True
        writer = getattr(file, "_writing", None)
        if writer is not None:
            self._carry(writer)

    def _carry(self, writer: Any) -> None:
        """A user class needs the actual streamer record, including dependent layouts."""
        from ...writer import info_entry
        from .declared import catalogue_for

        if self._layout is None or self._name in INFOS:
            writer._used[self._name] = None
            return
        layouts = {}
        if not self._from_file:
            catalogue = catalogue_for(self._name, warn=False)
            catalogue.info(self._name)
            layouts.update(catalogue.entries())
            writer._used.update(catalogue.used)
        layouts[self._name] = self._layout
        for name, (checksum, version, elements) in layouts.items():
            writer._carried[name, version] = info_entry(name, checksum, version, elements)
        writer._streamer_record = None

    def CompareContent(
        self,
        cl: Any,
        info: Any,
        warn: bool = False,
        complete: bool = False,
        file: Any = None,
    ) -> bool:
        """``CompareContent``: whether ``info`` has the same element names and types as this."""
        del cl, warn, complete, file
        other_elems = getattr(info, "_elements", None)
        if other_elems is None or len(other_elems) != len(self._elements):
            return False
        return all(
            a.GetName() == b.GetName() and a.GetTypeName() == b.GetTypeName()
            for a, b in zip(self._elements, other_elems, strict=True)
        )

    def IsCompiled(self) -> bool:
        return self._built

    def _unmatched(self) -> bool:
        """Are the elements listed as ROOT lists those of a file's layout it cannot set
        against the class in memory - the class having a layout of that version now, with a
        checksum the file's does not have?

        ROOT then marks each element with no counterpart as a pointer to what the file
        recorded - a type a hundred above the file's own - its offset missing, and no new
        type, which is what ``checkWarn`` reads back.
        """
        cls = TClass(self._name)
        mine = cls._layout()
        compared = self._from_file and not self._as_read and cls.IsVersioned()
        return (
            compared and mine is not None and mine[1] == self._version and mine[0] != self._checksum
        )

    def _new_types(self) -> list[int]:
        """Each element's *new* type: the code the same member has in the layout in memory,
        where a file spelled it another way - an enum a file wrote as the ``int`` it was
        declared as, which today's ROOT reads as ``kEnum``.

        ROOT keeps that code on the element - ``fNewType``, which its listing names and which
        adds two hundred to the action the element is read with - and it is what
        ``BuildCheck`` reads back when it compares a file's layout with the one in memory.
        """
        if self._memory is None:
            return [0] * len(self._elements)
        mine = {element[1]: element for element in self._memory}
        found: list[int] = []
        for element in self._elements:
            other = mine.get(element._name)
            spelled_alike = other is not None and other[8] == element.GetTypeName()
            new_type = other[3] if other is not None else element.GetType()
            found.append(new_type if spelled_alike and new_type != element.GetType() else 0)
        return found

    def _offsets(self) -> list[int]:
        """Each element's offset, accumulated as ROOT accumulates it in ``TStreamerInfo::BuildOld``:
        the offset so far rounded up to the element's alignment, then the element's size added -
        ``offset = AlignUp(offset, element->GetAlignment()); SetOffset(offset); offset +=
        element->GetSize()`` (``io/io/src/TStreamerInfo.cxx``). Measured on the 6.40 oracle: the
        pair's enum is at 0 and the 24-byte ``edm::Ref`` at 4, and ``pair<int,string>``'s string,
        which this kit models, at 8. One still as a file's record holds it is laid out nowhere.
        """
        if self._as_read:
            return [0] * len(self._elements)
        if self._from_file and TClass(self._name)._layout() is None:
            # A class nothing in memory describes keeps the offsets its file's layout was read
            # with: ROOT lays them out then, and what the session learns afterwards - a loaded
            # library, an ``#include`` - does not lay them out again.
            frozen = FROZEN_OFFSETS.get((self._name, self._checksum))
            if frozen is not None and len(frozen) == len(self._elements):
                return list(frozen)
        if _synthetic_pair(self._name) and self._name not in FILE_INFOS:
            return [0, _pair_shape(self._name)[2]]
        return list(_accumulated(self._elements))

    def ls(self, option: str = "") -> None:
        """``ls``: ROOT's ``StreamerInfo for class`` line, each element, and - for the layout
        in memory, which ROOT builds - the actions each element is read with."""
        version = f", version={self._version}" if self._versioned else ""
        unmatched = self._unmatched()
        new_types = self._new_types()
        offsets = self._offsets()
        print(f"\nStreamerInfo for class: {self._name}{version}, checksum={self._checksum:#x}")
        for element, new_type, at in zip(self._elements, new_types, offsets, strict=True):
            element.ls(option, unmatched, new_type, at)
        if not self._built:
            return
        pairs = zip(self._elements, new_types, offsets, strict=True)
        for index, (element, new_type, at) in enumerate(pairs):
            kind = element.GetType() + (200 if new_type else 100 if unmatched else 0)
            offset = _MISSING_OFFSET if unmatched else at
            length = max(1, element.GetArrayLength())
            print(f"   i={index:2d}, {element.GetName():<15} type={kind:3d}, "
                  f"offset={offset:3d}, len={length}, method=0")  # fmt: skip


#: ``TVirtualStreamerInfo``: the interface ``TStreamerInfo`` fills in.
class TVirtualStreamerInfo(TStreamerInfo):
    """``TVirtualStreamerInfo``: its static switches, which this writer's choices answer."""

    _member_wise = True

    @staticmethod
    def SetStreamMemberWise(enable: bool = True) -> bool:
        """``SetStreamMemberWise``: containers of objects written member by member, as ROOT 6
        writes them - the previous setting handed back."""
        previous = TVirtualStreamerInfo._member_wise
        TVirtualStreamerInfo._member_wise = bool(enable)
        return previous

    @staticmethod
    def GetStreamMemberWise() -> bool:
        return TVirtualStreamerInfo._member_wise

    @staticmethod
    def SetCanDelete(opt: bool = True) -> None:
        """``SetCanDelete``: who deletes what is read, which Python's collector decides."""

    @staticmethod
    def SetFactory(factory: Any) -> None:
        """``SetFactory``: there is one way to describe classes here."""


#: ``TStreamerInfo``'s element offset when the layout's elements were never laid out: the
#: reference ``roottest``'s ``checkWarn1`` was made against prints this instead of a number.
_UNLAID_OFFSET = "n/a"


def _offset_column(offset: int | None) -> str:
    """An offset's place in a listing: the number, or ``n/a`` for one nothing has laid out."""
    return _UNLAID_OFFSET if offset is None else f"{offset:3d}"


class TStreamerElement(TNamed):
    """``TStreamerElement``: one base or data member of a class's layout."""

    #: Whether it was read from a file, whose elements carry the bits that say how what is
    #: read is to be kept - ``kDoNotDelete``, which a listing shows.
    _on_file = False
    #: The containing streamer assigns a position when it lays out the class.
    _offset = 0

    def __init__(self, element: Element | None = None) -> None:
        _kind, name, title, stype, size, alen, adim, maxidx, typename, extras = (
            element if element is not None else ("", "", "", 0, 0, 0, 0, (0,) * 5, "", ())
        )
        TNamed.__init__(self, name, title)
        self._stype, self._size, self._alen, self._adim = stype, size, alen, adim
        self._maxidx, self._typename, self._extras = tuple(maxidx), typename, tuple(extras)

    def GetType(self) -> int:
        return self._stype

    def GetTypeName(self) -> str:
        return self._typename

    def GetTypeNameBasic(self) -> str:
        return self._typename

    def GetSize(self) -> int:
        return self._size

    def GetArrayLength(self) -> int:
        return self._alen

    def GetArrayDim(self) -> int:
        return self._adim

    def GetMaxIndex(self, index: int) -> int:
        return self._maxidx[index] if 0 <= index < len(self._maxidx) else 0

    def GetOffset(self) -> int:
        return self._offset

    def IsBase(self) -> bool:
        return False

    def IsaPointer(self) -> bool:
        return self._typename.endswith("*")

    def GetFullName(self) -> str:
        """The name with its array dimensions: ``arr[2][3]``."""
        return self._name + "".join(f"[{d}]" for d in self._maxidx[: self._adim])

    def GetClassPointer(self) -> TClass | None:
        return TClass.GetClass(self._typename.rstrip("*"))

    def GetClass(self) -> TClass | None:
        """``GetClass``: the ``TClass`` of the member's type, or ``nullptr`` for a number.

        A container's is the container's own class and not the held type's - ROOT asks for
        the type name's class, which is why ``roottest``'s ``cling/stl/map`` asks it of a
        ``map<int,map<int,int> >`` member to show that map has a collection proxy and is not
        emulated, a question about the map and not about the ``int`` it holds.
        """
        return self.GetClassPointer()

    def _sequence(self) -> str:
        return ""

    def ls(self, option: str = "", unmatched: bool = False, newtype: int = 0, at: int = 0) -> None:
        """``ls``: the element's line of a ``TStreamerInfo`` listing.

        An element of a file's layout the class in memory cannot be set against - one
        ``unmatched`` says so of the whole layout - is listed at ROOT's missing offset, with
        no new type; one the class in memory types another way names that code instead.
        """
        where = f"offset={_MISSING_OFFSET}" if unmatched else f"offset={at:3d}"
        new = "newtype=-1 " if unmatched else f"newtype={newtype:2d} " if newtype else ""
        print(f"  {self._typename:<14} {self.GetFullName():<15} {where} "
              f"type={self._stype:2d} {new}{self._sequence()}{self._title:<20}")  # fmt: skip


class TStreamerBase(TStreamerElement):
    def IsBase(self) -> bool:
        return True

    def GetBaseVersion(self) -> int:
        return int(str(self._extras[0])) if self._extras else 0

    def ls(self, option: str = "", unmatched: bool = False, newtype: int = 0, at: int = 0) -> None:
        where = f"offset={_MISSING_OFFSET}" if unmatched else f"offset={at:3d}"
        new = "newtype=-1 " if unmatched else f"newtype={newtype:2d} " if newtype else ""
        print(f"  {self._name:<14} {'BASE':<15} {where} "
              f"type={self._stype:2d} {new}{self._title:<20}")  # fmt: skip


class TStreamerBasicType(TStreamerElement):
    pass


class TStreamerBasicPointer(TStreamerElement):
    def GetCountName(self) -> str:
        return str(self._extras[1]) if len(self._extras) > 1 else ""


class TStreamerLoop(TStreamerBasicPointer):
    pass


class TStreamerString(TStreamerElement):
    pass


class TStreamerObject(TStreamerElement):
    pass


class TStreamerObjectAny(TStreamerElement):
    pass


class TStreamerObjectPointer(TStreamerElement):
    pass


class TStreamerObjectAnyPointer(TStreamerElement):
    pass


class TStreamerSTL(TStreamerElement):
    """``TStreamerSTL``: a standard container member - which container, and of what."""

    def GetSTLtype(self) -> int:
        return int(str(self._extras[0])) if self._extras else 0

    def GetCtype(self) -> int:
        return int(str(self._extras[1])) if len(self._extras) > 1 else 0

    def _sequence(self) -> str:
        # ROOT's "(nodelete)", which a file sets on a map and on a container of pointers.
        nodelete = self.GetSTLtype() in (4, 5, 12, 13) or self.GetCtype() == 63
        return " (nodelete) " if nodelete and self._on_file else ""

    def ls(self, option: str = "", unmatched: bool = False, newtype: int = 0, at: int = 0) -> None:
        where = f"offset={_MISSING_OFFSET}" if unmatched else f"offset={at:3d}"
        new = "newtype=-1 " if unmatched else f"newtype={newtype:2d} " if newtype else ""
        print(f"  {self._typename:<14} {self.GetFullName():<15} {where} "
              f"type={self._stype:2d} {new}stl={self.GetSTLtype()} ctype={self.GetCtype()} "
              f"{self._sequence()}{self._title:<20}")  # fmt: skip


class TStreamerSTLstring(TStreamerSTL):
    pass


#: Each element's class, by the ``TStreamerElement`` subclass that wrote it.
_KINDS: tuple[type[TStreamerElement], ...] = (
    TStreamerBase, TStreamerBasicType, TStreamerBasicPointer, TStreamerLoop, TStreamerString,
    TStreamerObject, TStreamerObjectAny, TStreamerObjectPointer, TStreamerObjectAnyPointer,
    TStreamerSTL, TStreamerSTLstring,
)  # fmt: skip
ELEMENT_CLASSES: dict[str, type[TStreamerElement]] = {cls.__name__: cls for cls in _KINDS}


def element_of(element: Element) -> TStreamerElement:
    """The ``TStreamerElement`` an element of a layout is, of its own subclass - a container's
    ``kStreamer``, which a file says in its place, read back as the ``kSTL`` it is: as
    ``kSTLp`` for a pointer to one, and with ``kOffsetL`` on top for an array."""
    if element[0] in ("TStreamerSTL", "TStreamerSTLstring") and element[3] == 500:
        stype = 71 if element[8].endswith("*") else 300
        element = (*element[:3], stype + (20 if element[5] else 0), *element[4:])
    return ELEMENT_CLASSES.get(element[0], TStreamerElement)(element)


#: The ``EFunctionProperty`` bit each kind of C++ function is, as ``TDictionary`` numbers them.
FUNCTION_KINDS = {"constructor": kIsConstructor, "destructor": kIsDestructor,
                  "operator": kIsOperator}  # fmt: skip


def _parameters(proto: Any) -> tuple[str, ...]:
    """``GetMethod``'s parameter list as the types it is made of: ``"int, char*"`` is two.

    ``""`` is a function taking none, and a ``void`` written out is taken as none, as C++
    takes it. A type is compared with its spaces and its ``std::`` out - the spellings a
    caller may differ in - and a default it wrote out is not part of the type.
    """
    text = str(proto).strip()
    if not text:
        return ()
    found = tuple(_squashed(part) for part in _split_parameters(text))
    return () if found == ("void",) else found


def _split_parameters(text: str) -> list[str]:
    """``text`` split at the commas outside brackets, so ``map<int, char>, bool`` is two."""
    parts: list[str] = []
    depth, start = 0, 0
    for at, letter in enumerate(text):
        if letter in "<([":
            depth += 1
        elif letter in ">)]":
            depth -= 1
        elif letter == "," and not depth:
            parts.append(text[start:at])
            start = at + 1
    parts.append(text[start:])
    return parts


def _squashed(one: str) -> str:
    """A type as two spellings of it are compared: no spaces, no ``std::``, no default."""
    text = one.split("=", 1)[0]
    return text.replace(" ", "").replace("std::", "")


def _matches(wanted: str, declared: str, mode: int) -> bool:
    """Can an argument of type ``wanted`` be passed to a parameter declared ``declared``?

    An exact match takes the type as declared; a conversion match also takes the ones C++
    would - a ``char*`` for a ``const char*``, which is a pointer to more than it promises.
    """
    if wanted == declared:
        return True
    return mode == kConversionMatch and wanted == declared.replace("const", "")


def _preferred(candidates: list[Any], isconst: bool) -> Any:
    """The overload of ``candidates`` a search answers with.

    A const object's is a const - or a static - function; a non-const object's is the non-const
    overload, as C++ prefers it, and a const one where that is all the class declares.
    """

    def rank(found: Any) -> int:
        signature = found._signature
        const = signature is not None and signature[3]
        static = signature is not None and signature[4]
        if isconst:
            return 0 if const else (2 if static else 1)
        return 2 if const else (3 if static else 0)

    return min(candidates, key=rank)


def _python_name(name: str) -> str:
    """The Python attribute a C++ function's name is written as in a class of the kit's."""
    from ...pycxx.symbols import member_name

    return member_name(name)


class _OwnSpecials(NamedTuple):
    """Which of C++'s special members a class leaves to the compiler - absent from its own list."""

    default: bool
    copy_ctor: bool
    copy_assign: bool
    moves: bool
    destructor: bool


def _spelled_names(every: Any, raw_sigs: Any) -> set[str]:
    """The Python names the class's signatures already account for.

    A member function template is listed by ``GetFunctionTemplate``, not here - but its Python
    attribute is no method of the class either.
    """
    return {_python_name(signature[0]) for signature in (*every, *raw_sigs)}


def _special(name: str, written: str, kind: str) -> tuple[Any, ...]:
    """The ``_cxx_methods_`` row of one special member C++ declares for a class."""
    if kind == "assignment":
        return (
            "operator=", f"{name}&", (written,), False, False, True, False, False, "operator",
        )
    params = () if not written else (written,)
    return (name, name, params, False, False, True, False, False, "constructor")


def _implicit_meta(params: tuple[str, ...], constexpr: bool) -> tuple[Any, ...]:
    """The metadata row for an implicit special member."""
    return (
        "public", None, tuple("" for _ in params), tuple(None for _ in params), (), False,
        constexpr,
    )  # fmt: skip


def _takes(signatures: Any, called: str, written: str) -> bool:
    """Does the class declare ``called`` taking exactly one parameter of type ``written``?"""
    wanted = written.replace(" ", "")
    return any(
        signature[0] == called
        and tuple(param.replace(" ", "") for param in signature[2]) == (wanted,)
        for signature in signatures
    )


def _base_type_name(spelled: Any) -> str:
    """A parameter or return type's class name without ``const``, pointers or scope."""
    text = str(spelled).strip()
    text = text.replace("const ", "").rstrip("&* ").strip()
    return text.rsplit("::", 1)[-1]


def _is_copy_like(name: str, row: Any, meta: Any) -> bool:
    """A constructor that can copy: first parameter the class, every later one defaulted."""
    if row[8] != "constructor" or row[7]:
        return False
    params = row[2]
    if not params or _base_type_name(params[0]) != name.rsplit("::", 1)[-1]:
        return False
    if len(params) == 1:
        return True
    defaults = meta[3] if meta is not None else ()
    return _later_defaulted(defaults, len(params))


def _later_defaulted(defaults: Any, count: int) -> bool:
    """Whether every parameter after the first has a default."""
    return all(
        index < len(defaults) and defaults[index] is not None for index in range(1, count)
    )


def _copy_spelled(name: str, signatures: Any, metas: Any = ()) -> tuple[bool, bool]:
    """Whether the class spells a copy constructor and whether it spells a copy assignment."""
    pairs = [
        (row, metas[index] if index < len(metas) else None)
        for index, row in enumerate(signatures)
    ]
    copy_ctor = any(_is_copy_like(name, row, meta) for row, meta in pairs)
    copy_assign = _takes(signatures, "operator=", f"const {name}&") or _takes(
        signatures, "operator=", f"{name}&"
    )
    return copy_ctor, copy_assign


def _move_spelled(name: str, signatures: Any) -> bool:
    """Whether the class spells a move constructor or a move assignment."""
    return _takes(signatures, name, f"{name}&&") or _takes(signatures, "operator=", f"{name}&&")


def _moves_left(copy_ctor: bool, copy_assign: bool, move: bool, destructor: bool) -> bool:
    """Whether C++ leaves the move pair to be made: nothing of the other four is spelled."""
    return not (move or destructor or copy_ctor or copy_assign)


def _own_specials(
    name: str, signatures: Any, metas: Any = (), *, base_moves: bool = True
) -> _OwnSpecials:
    """Which special members a class declares, and so which ones the compiler's are.

    A user-declared destructor, copy constructor or copy assignment suppresses the move
    operations C++ would otherwise give the class, which is why the two answers differ: the
    copy pair is absent unless spelled, the move pair unless spelled **and** nothing of the
    other three is. A derived class's move pair is also gone when its base has none.
    """
    copy_ctor, copy_assign = _copy_spelled(name, signatures, metas)
    move = _move_spelled(name, signatures)
    destructor = any(signature[0] == f"~{name}" for signature in signatures)
    taken = any(signature[-1] == "constructor" for signature in signatures)
    return _OwnSpecials(
        default=not taken,
        copy_ctor=not copy_ctor,
        copy_assign=not copy_assign,
        moves=_moves_left(copy_ctor, copy_assign, move, destructor) and base_moves,
        destructor=not destructor,
    )


def _base_bases(cls: type) -> tuple[tuple[str, str], ...]:
    """The class's bases and their access, from what the translator emitted."""
    bases = cls.__dict__.get("_cxx_bases_")
    if bases is not None:
        return tuple((str(name), str(access)) for name, access in bases)
    layout = cls.__dict__.get("_cxx_layout_")
    if layout and len(layout) >= 2:
        return tuple((str(name), "public") for name in layout[1])
    return ()


def _base_names(cls: type) -> tuple[str, ...]:
    return tuple(name for name, _ in _base_bases(cls))


def _find_declared(name: str) -> type | None:
    """The Python class a translator-emitted base name names."""
    found = _declared(name)
    if found is None and "::" in name:
        found = _declared(name.rsplit("::", 1)[-1])
    return found


def _row_defaults(row: Any, meta: Any) -> tuple[Any, ...]:
    if meta is not None:
        return tuple(meta[3])
    return tuple(None for _ in row[2])


def _class_has_default(cls: type) -> bool:
    """Whether a class's own default constructor can be called with no arguments."""
    every = list(cls.__dict__.get("_cxx_methods_", ()))
    meta = tuple(cls.__dict__.get("_cxx_method_meta_", ()))
    ctors = [
        (row, meta[index] if index < len(meta) else None)
        for index, row in enumerate(every)
        if row[8] == "constructor"
    ]
    if not ctors:
        return _default_from_bases(cls)
    return any(_ctor_takes_no_arguments(row, row_meta) for row, row_meta in ctors)


def _default_from_bases(cls: type) -> bool:
    """Whether a class with no declared constructor is default-constructible."""
    bases = _base_bases(cls)
    return _base_specials(cls)[0] if bases else True


def _ctor_takes_no_arguments(row: Any, row_meta: Any) -> bool:
    """Whether one constructor row can be called with no arguments."""
    if row[7]:
        return False
    if row_meta is not None and row_meta[1] == "delete":
        return False
    return all(value is not None for value in _row_defaults(row, row_meta))


def _class_allows_moves(cls: type) -> bool:
    """Whether a class has a move pair of its own, so a derived class may have one too."""
    every = list(cls.__dict__.get("_cxx_methods_", ()))
    name = cls.__name__
    if any(_is_exact_move(name, row) for row in every):
        return True
    copy_ctor, copy_assign = _copy_spelled(name, every)
    move = _move_spelled(name, every)
    destructor = any(row[0] == f"~{name}" for row in every)
    if not _moves_left(copy_ctor, copy_assign, move, destructor):
        return False
    return _base_specials(cls)[1] if _base_bases(cls) else True


def _base_specials(cls: type) -> tuple[bool, bool]:
    """Whether every base can be default-constructed and moved."""
    default = True
    moves = True
    for name, _ in _base_bases(cls):
        other = _find_declared(name)
        if other is None:
            continue
        if not _class_has_default(other):
            default = False
        if not _class_allows_moves(other):
            moves = False
    return default, moves


def _is_exact_move(name: str, row: Any) -> bool:
    return (
        row[8] == "constructor"
        and not row[7]
        and row[0] == name
        and len(row[2]) == 1
        and _base_type_name(row[2][0]) == name.rsplit("::", 1)[-1]
    )


def _is_exact_copy_or_move(name: str, row: Any) -> bool:
    """A constructor taking just a reference to the class itself - copy or move."""
    return (
        row[8] == "constructor"
        and not row[7]
        and len(row[2]) == 1
        and _base_type_name(row[2][0]) == name.rsplit("::", 1)[-1]
    )


def _using_entries(cls: type) -> list[tuple[tuple[str, ...], str]]:
    raw = cls.__dict__.get("_cxx_uses_") or ()
    return [(tuple(str(part) for part in parts), str(access)) for parts, access in raw]


def _is_ctor_use(parts: tuple[str, ...]) -> bool:
    return (
        len(parts) >= 2
        and parts[-1].rsplit("::", 1)[-1] == parts[-2].rsplit("::", 1)[-1]
    )


def _match_base(cls: type, parts: tuple[str, ...]) -> tuple[str, str, type | None] | None:
    token = "::".join(parts).rsplit("::", 1)[-1]
    for name, access in _base_bases(cls):
        if name == "::".join(parts) or name.rsplit("::", 1)[-1] == token:
            return name, access, _find_declared(name)
    return None


def _worse_access(one: str, other: str) -> str:
    order = {"public": 0, "protected": 1, "private": 2}
    return one if order.get(one, 0) >= order.get(other, 0) else other


def _meta_access(meta: Any, access: str) -> Any:
    if meta is None:
        return None
    return (access, *meta[1:])


def _using_target_rows(other: type | None, name: str, seen: set[tuple[int, str]]) -> list[Any]:
    """The original rows a class-scope ``using`` of ``name`` finally names."""
    if other is None:
        return []
    key = (id(other), name)
    if key in seen:
        return []
    seen.add(key)
    found = _own_using_rows(other, name)
    for parts, _ in _using_entries(other):
        found.extend(_follow_using(other, parts, name, seen))
    return found


def _own_using_rows(other: type, name: str) -> list[Any]:
    """The rows of ``other`` itself that a class-scope ``using`` of ``name`` names."""
    every = list(other.__dict__.get("_cxx_methods_", ()))
    meta = tuple(other.__dict__.get("_cxx_method_meta_", ()))
    found: list[Any] = []
    for index, row in enumerate(every):
        if row[7] or row[0] != name:
            continue
        row_meta = meta[index] if index < len(meta) else None
        origin = row_meta[0] if row_meta is not None else "public"
        found.append((row, row_meta, origin))
    return found


def _follow_using(other: type, parts: tuple[str, ...], name: str,
                  seen: set[tuple[int, str]]) -> list[Any]:
    """Follow one of ``other``'s own ``using`` declarations to the rows it names."""
    if _is_ctor_use(parts) or parts[-1].rsplit("::", 1)[-1] != name:
        return []
    matched = _match_base(other, parts[:-1])
    if matched is None:
        return []
    return _using_target_rows(matched[2], name, seen)


def _using_method_rows(cls: type) -> list[Any]:
    """Rows and metadata for methods a transitively importable ``using`` brings in."""
    found: list[Any] = []
    for parts, access in _using_entries(cls):
        if _is_ctor_use(parts):
            continue
        name = parts[-1].rsplit("::", 1)[-1]
        matched = _match_base(cls, parts[:-1])
        if matched is None:
            continue
        for row, row_meta, origin in _using_target_rows(matched[2], name, set()):
            new_row = (name, row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8])
            new_meta = _meta_access(row_meta, access)
            found.append((new_row, new_meta, origin))
    return found


def _using_constructor_rows(cls: type) -> list[Any]:
    """Rows and metadata for constructors a class inherits with ``using Base::Base``."""
    found: list[Any] = []
    for parts, _ in _using_entries(cls):
        found.extend(_ctor_use_rows(cls, parts))
    return found


def _ctor_use_rows(cls: type, parts: tuple[str, ...]) -> list[Any]:
    """The inherited constructor rows one ``using Base::Base`` declaration names."""
    if not _is_ctor_use(parts):
        return []
    matched = _match_base(cls, parts[:-1])
    if matched is None:
        return []
    base_name, path_access, other = matched
    if other is None:
        return []
    base_short = base_name.rsplit("::", 1)[-1]
    return _inherited_rows(cls, base_short, path_access, other)


def _inherited_rows(cls: type, base_short: str, path_access: str, other: type) -> list[Any]:
    """The constructors of ``other`` that ``cls`` inherits, with their metadata."""
    every = list(other.__dict__.get("_cxx_methods_", ()))
    meta = tuple(other.__dict__.get("_cxx_method_meta_", ()))
    found: list[Any] = []
    for index, row in enumerate(every):
        row_meta = meta[index] if index < len(meta) else None
        if _ctor_row_skipped(base_short, row, row_meta):
            continue
        found.append(_inherited_row(cls, row, row_meta, path_access))
    return found


def _ctor_row_skipped(base_short: str, row: Any, row_meta: Any) -> bool:
    """Whether a base constructor row is not one a derived class inherits."""
    if row[7] or row[8] != "constructor" or not row[2]:
        return True
    if row_meta is not None and row_meta[1] == "delete":
        return True
    return _is_exact_copy_or_move(base_short, row)


def _inherited_row(cls: type, row: Any, row_meta: Any, path_access: str) -> tuple[Any, Any, str]:
    """One inherited constructor row, with the derived name and the wider access."""
    base_access = row_meta[0] if row_meta is not None else "public"
    access = _worse_access(base_access, path_access)
    new_row = (
        cls.__name__, cls.__name__, row[2], row[3], row[4], row[5], row[6], row[7], row[8]
    )
    new_meta = (
        access, None,
        row_meta[2] if row_meta is not None else (),
        row_meta[3] if row_meta is not None else (),
        row_meta[4] if row_meta is not None else (),
        row_meta[5] if row_meta is not None else False,
        row_meta[6] if row_meta is not None else False,
    )  # fmt: skip
    return new_row, new_meta, base_access


def _group_deleted_methods(owner: TClass, cls: type, wanted: str) -> list[Any]:
    meta = tuple(cls.__dict__.get("_cxx_method_meta_", ()))
    found: list[Any] = []
    for index, row in enumerate(cls.__dict__.get("_cxx_methods_", ())):
        row_meta = meta[index] if index < len(meta) else None
        if row[0] != wanted or row_meta is None or row_meta[1] != "delete":
            continue
        live = (row[0], row[1], row[2], row[3], row[4], True, row[6], row[7], row[8])
        found.append(TMethod(live[0], owner, live, meta=row_meta))
    return found


def _group_using_constructors(owner: TClass, cls: type, wanted: str) -> list[Any]:
    """The copy and move constructors a ``using Base::Base`` brings into an overload group."""
    if wanted != cls.__name__:
        return []
    found: list[Any] = []
    for parts, _ in _using_entries(cls):
        found.extend(_group_ctor_rows(owner, cls, parts, wanted))
    return found


def _group_ctor_rows(owner: TClass, cls: type, parts: tuple[str, ...],
                     wanted: str) -> list[Any]:
    """The inherited copy and move rows one ``using`` declaration brings in."""
    if not _is_ctor_use(parts):
        return []
    matched = _match_base(cls, parts[:-1])
    if matched is None:
        return []
    base_name, path_access, _ = matched
    base_short = base_name.rsplit("::", 1)[-1]
    base_class = TClass.GetClass(base_name)
    if base_class is None:
        return []
    return _group_ctor_matches(owner, base_class, base_short, path_access, wanted)


def _group_ctor_matches(owner: TClass, base_class: Any, base_short: str,
                        path_access: str, wanted: str) -> list[Any]:
    """The base class's copy and move constructors as methods of the derived class."""
    found: list[Any] = []
    for method in base_class._methods():
        row = method._signature
        if row is None or not _is_exact_copy_or_move(base_short, row):
            continue
        row_meta = method._meta
        if row_meta is None:
            continue
        access = _worse_access(row_meta[0], path_access)
        live = (wanted, wanted, row[2], row[3], row[4], row[5], row[6], row[7], row[8])
        found.append(
            TMethod(
                wanted, owner, live, meta=_meta_access(row_meta, access), using=True,
                target_access=row_meta[0],
            )
        )  # fmt: skip
    return found


def _group_methods(owner: TClass, cls: type, wanted: str) -> list[Any]:
    """The rows ``GetListForObject`` answers with, including materialised ones."""
    found = [method for method in owner._methods() if method.GetName() == wanted]
    found.extend(_group_deleted_methods(owner, cls, wanted))
    found.extend(_group_using_constructors(owner, cls, wanted))
    _append_default_ctor(owner, cls, wanted, found)
    return found


def _append_default_ctor(owner: TClass, cls: type, wanted: str,
                         found: list[Any]) -> None:
    """Append the default constructor ROOT materialises for a derived class without one."""
    every = list(cls.__dict__.get("_cxx_methods_", ()))
    own = _own_specials(cls.__name__, every, tuple(cls.__dict__.get("_cxx_method_meta_", ())))
    zero = any(method.GetName() == wanted and len(method._signature[2]) == 0
               for method in found if method._signature is not None)
    if wanted != cls.__name__ or not own.default or zero or _base_specials(cls)[0]:
        return
    row = (wanted, wanted, (), False, False, True, False, False, "constructor")
    found.append(TMethod(wanted, owner, row, meta=("public", None, (), (), (), False, False)))


def _instance(name: str) -> bool:
    """Is ``name`` a template made a class by its arguments - ``vector<Elem>``, ``Tmplt<int>``?"""
    return "<" in name and name.endswith(">")


def _wrapper(name: str) -> bool:
    """Is ``name`` an instance of one of the standard ways of holding one thing?"""
    return name.split("<", 1)[0] in WRAPPERS


def _arguments(name: str) -> list[str]:
    """The template arguments ``name`` is an instance with: ``map<int,char>`` gives two."""
    if "<" not in name or not name.endswith(">"):
        return []
    inside = name[name.index("<") + 1 : -1]
    return [part.strip() for part in _split_parameters(inside)]


def _class_spelling(spelled: str) -> str | None:
    """The class a member's type as written names - ``TNamed*`` is ``TNamed`` - or none for a
    type that is no class: a number, a pointer to nothing, the ``void`` of a member that is
    not there."""
    text = re.sub(r"\[[^\]]*\]", "", spelled).strip()
    while text.endswith(("*", "&")):
        text = text[:-1].strip()
    text = text.removeprefix("const ").strip()
    if not text or text in FUNDAMENTAL or text in NUMBERS or text == "void":
        return None
    if text[0].isdigit() or text[0] == "-":  # ``std::array<Elem, 4>``'s length
        return None
    return _known_as(text)


#: The standard ways of holding one thing that ROOT streams by what they hold - no dictionary
#: of their own describes them, and one is never a class a dictionary is missing for.
WRAPPERS = frozenset({"unique_ptr", "shared_ptr", "array", "tuple", "optional", "variant",
                      "atomic", "weak_ptr"})  # fmt: skip


def _classes_of(spellings: list[str]) -> list[TClass]:
    """The classes the template arguments ``spellings`` name, the ones that name a class."""
    return [TClass(name) for name in map(_class_spelling, spellings) if name is not None]


def _built_in(spelled: str) -> bool:
    """Is a template argument one ROOT's own container dictionaries instantiate - a built-in
    number or a string - rather than a class of a program's own that needs one of its own?"""
    text = _squashed(spelled)
    while text.endswith("*"):
        text = text[:-1]
    return text in NUMBERS or text in ("string", "bool", "char")


def _code_of_type(info: Any) -> int:
    """``TDataType::GetType``: the ``EDataType`` code ROOT gives the C++ type ``info``.

    The identity a ``type_info`` answers with is the Itanium mangled name, which is the key
    :mod:`.datatypes` - the family that keeps the table of codes - looks it up by.
    """
    return _datatypes.BY_MANGLED.get(str(info.name()), _datatypes.kOther_t)


class TMethodArg(str):
    """``TMethodArg``: one parameter in a ``TMethod`` signature.

    Subclasses ``str`` so equality with type-name strings stays intact while ROOT callers can
    read ``GetFullTypeName()``, ``GetTypeName()``, ``GetDefault()``, ``Property()``, and
    ``GetName()``.
    """

    def GetFullTypeName(self) -> str:
        """``GetFullTypeName``: the parameter type with qualifiers (e.g. ``const char*``)."""
        return str(self).split("=", 1)[0].strip()

    def GetTypeName(self) -> str:
        """``GetTypeName``: the base type stripped of ``const`` and pointer/reference sigils."""
        return self.GetFullTypeName().replace("const ", "").rstrip("&* ").strip()

    def GetTypeNormalizedName(self) -> str:
        """``GetTypeNormalizedName``: canonicalised type spelling via ``TClassEdit``."""
        return short_type(self.GetTypeName())

    def GetDefault(self) -> str:
        """``GetDefault``: default argument expression if present after ``=``, else ``""``."""
        text = str(self)
        return text.split("=", 1)[1].strip() if "=" in text else ""

    def Property(self) -> int:
        """``Property``: ``EProperty`` bitmask for ``const``/pointer/reference/default."""
        head = self.GetFullTypeName()
        bits = 0
        if "const" in head:
            bits |= kIsConstant
        if "*" in head:
            bits |= kIsPointer
        if "&" in head:
            bits |= kIsReference
        if "=" in str(self):
            bits |= kIsDefault
        return bits

    def GetName(self) -> str:
        """``GetName``: parameter name (signatures store types only)."""
        return ""


class TProtoClass(TNamed):
    """``TProtoClass``: lightweight pre-loaded class metadata persisted in PCM/rootmap files."""

    CLASS_TITLE = "Persistent prototype of a TClass"

    def __init__(self, cl: Any = None) -> None:
        if isinstance(cl, TClass):
            name, version = cl.GetName(), cl.GetClassVersion()
            self._tclass: TClass | None = cl
        else:
            name, version = (str(cl) if cl is not None else ""), 1
            self._tclass = TClass.GetClass(name, False) if name else None
        TNamed.__init__(self, name, name)
        self._version = int(version)

    def GetClassName(self) -> str:
        return self._name

    def GetClassVersion(self) -> int:
        return self._version

    def GetListOfDataMembers(self) -> Any:
        from .collections import TList

        return self._tclass.GetListOfDataMembers() if self._tclass is not None else TList()

    def GetListOfBaseClasses(self) -> Any:
        from .collections import TList

        return self._tclass.GetListOfBases() if self._tclass is not None else TList()

    def FillTClass(self, cl: Any) -> bool:
        """``FillTClass(cl)``: populate ``cl``'s version from this prototype (True on match)."""
        if cl is None or getattr(cl, "GetName", lambda: "")() != self._name:
            return False
        cl._version = self._version
        return True


#: The identifier ``TMethod::GetDeclId`` answers, unique for each method made in a session.
_DECL_ID = 0

#: Methods by that identifier, so ``MethodInfo_Factory`` can find a declaration again.
_DECL_METHODS: dict[int, Any] = {}


class TMethod(TNamed):
    """``TMethod``: one function of a class, as ``GetListOfMethods`` lists it.

    A class C++ declared describes its functions in its translation, so a method made for it
    knows its signature - what ``GetReturnTypeName``, ``GetPrototype`` and ``ExtraProperty``
    answer with. One made from a Python name alone knows none of that, and is found only where
    no prototype is asked for.
    """

    CLASS_TITLE = "Method or function descriptor"

    def __init__(self, name: Any, owner: TClass | None = None,
                 signature: Signature | None = None, *, meta: Any = None,
                 using: bool = False, target_access: str | None = None) -> None:  # fmt: skip
        TNamed.__init__(self, str(name), "")
        self._owner = owner
        self._signature = signature
        self._meta = meta
        self._using = using
        self._target_access = target_access if target_access is not None else (
            meta[0] if meta is not None else "public"
        )
        global _DECL_ID
        _DECL_ID += 1
        self._decl_id = _DECL_ID
        _DECL_METHODS[self._decl_id] = self

    def GetDeclId(self) -> int:
        """``GetDeclId``: the declaration's identifier in this session."""
        return self._decl_id

    def GetClass(self) -> TClass | None:
        """``GetClass``: the class the function is a member of."""
        return self._owner

    def GetReturnTypeName(self) -> str:
        """``GetReturnTypeName``: the type it returns, as it was declared - ``int&``, ``void``."""
        return "" if self._signature is None else self._signature[1]

    def GetPrototype(self) -> str:
        """``GetPrototype``: the declaration ROOT prints it as, ``int Holder::data() const``."""
        if self._signature is None:
            return f"{self.GetName()}(...)"
        owner = self._owner.GetName() if self._owner is not None else ""
        if self._meta is None:
            returns, params, const = self._signature[1], self._signature[2], self._signature[3]
            spelled = ", ".join(params)
            return f"{returns} {owner}::{self.GetName()}({spelled})" + (" const" if const else "")
        returns = owner if self._signature[8] == "constructor" else self._signature[1]
        return f"{returns} {owner}::{self.GetName()}{self.GetSignature()}"

    def GetSignature(self) -> str:
        """``GetSignature``: parenthesised parameter list, e.g. ``(const char*)``."""
        if self._signature is None:
            return "()"
        if self._meta is None:
            return f"({', '.join(self._signature[2])})"
        owner = self._owner.GetName() if self._owner is not None else ""
        return _meta_signature(self._signature, self._meta, owner)

    def GetNargs(self) -> int:
        """``GetNargs``: how many parameters the declaration names; none when it is unknown."""
        if self._signature is None:
            return 0
        return len(self._signature[2])

    def GetNargsOpt(self) -> int:
        """``GetNargsOpt``: how many trailing parameters have defaults."""
        if self._signature is None:
            return 0
        if self._meta is not None:
            defaults = self._meta[3]
            return sum(1 for value in defaults if value is not None)
        raw: tuple[Any, ...] = self._signature
        return int(raw[9]) if len(raw) > 9 else 0

    def GetListOfMethodArgs(self) -> list[TMethodArg]:
        """``GetListOfMethodArgs``: the parameter types in ROOT's order.

        Each item is a :class:`TMethodArg` subclassing ``str``, so both string equality and
        ``GetFullTypeName()``/``GetTypeName()`` work as ROOT callers expect.
        """
        if self._signature is None:
            return []
        return [TMethodArg(param) for param in self._signature[2]]

    def Property(self) -> int:
        """``Property()``: ROOT's ``EProperty`` bitmask (public, const, static)."""
        if self._signature is not None and self._meta is not None:
            return _meta_property(self._signature, self._meta, self._using, self._target_access)
        bits = kIsPublic
        if self._signature is not None:
            if self._signature[3]:
                bits |= kIsConstMethod
            if self._signature[4]:
                bits |= kIsStatic
        return bits

    def ExtraProperty(self) -> int:
        """``ExtraProperty``: the ``EFunctionProperty`` bits the function is - an inlined one,
        a constructor, a destructor, an operator, a conversion."""
        if self._signature is None:
            return 0
        kind = self._signature[8]
        bits = FUNCTION_KINDS.get(kind, 0)
        if kind == "operator" and self._converts():
            bits = kIsConversion  # a conversion is no operator to ROOT, but a cast
        return bits | _extra_property_bits(self._signature, self._meta)

    def _converts(self) -> bool:
        """Is it a conversion operator - ``operator int``, and not ``operator+``?"""
        spelled = self.GetName()[len("operator") :].strip()
        return bool(spelled) and (spelled[0].isalpha() or spelled[0] == "_")

    def _const_ok(self, const: bool, static: bool, kind: str, isconst: bool, mode: int) -> bool:
        """Whether this method's constness satisfies an ``isconst`` / ``mode`` lookup."""
        if isconst and not (const or static) and kind not in ("constructor", "destructor"):
            return False
        return not (mode == kExactMatch and not isconst and const and not static)

    def _given(self, wanted: tuple[str, ...], mode: int, isconst: bool) -> bool:
        """Can it be called with arguments of ``wanted`` on a const object, or not?"""
        if self._signature is None:
            return not wanted
        const, static, kind = self._signature[3], self._signature[4], self._signature[8]
        if not self._const_ok(const, static, kind, isconst, mode):
            return False
        declared = tuple(_squashed(each) for each in self._signature[2])
        if len(declared) != len(wanted):
            return False
        return all(_matches(one, other, mode)
                   for one, other in zip(wanted, declared, strict=True))  # fmt: skip


#: The ``std::string::find`` overload ROOT's ``ROOT_6523`` test looks for.
_STRING_FIND: tuple[Any, ...] = (
    "find",
    "size_t",
    ("const basic_string&", "size_type"),
    True,
    False,
    False,
    False,
    False,
    "method",
)


#: C++ signatures for core built-in ROOT methods so reflection and ``Execute`` see exact prototypes.
_BUILTIN_SIGNATURES: dict[str, tuple[tuple[Any, ...], ...]] = {
    "TObject": (
        ("Print", "void", ("const char*",), True, False, False, False, False, "method", 1),
        (
            "SysError", "void", ("const char* method", "const char* msgfmt,..."),
            True, False, False, False, False, "method", 2,
        ),
    ),
    "TNamed": (
        ("Sizeof", "Int_t", (), True, False, False, False, False, "method", 0),
        ("SetName", "void", ("const char*",), False, False, False, False, False, "method", 0),
    ),
    "TH1": (
        ("Reset", "void", ("const char*",), False, False, False, False, False, "method", 1),
        (
            "Divide",
            "Bool_t",
            ("const TF1*", "Double_t"),
            False,
            False,
            False,
            False,
            False,
            "method",
            1,
        ),
    ),
    "TH1F": (("Reset", "void", ("const char*",), False, False, False, False, False, "method", 1),),
}


def _double32_alias(spelled: Any, text: str) -> TClass | None:
    """Resolve ``typeid`` of ``...<double>`` to a previously loaded ``Double32_t`` class."""
    if spelled is None or text in LOADED_CLASSES or "double" not in text:
        return None
    alt = re.sub(r"\bdouble\b", "Double32_t", text)
    return LOADED_CLASSES.get(alt)


def _load_container(text: str) -> None:
    """Type information for a standard collection asks for its dictionary library."""
    from .system import gSystem
    from .troot import gInterpreter

    head = text.partition("<")[0]
    if gInterpreter.autoloading and head in COLLECTIONS:
        gSystem.Load(f"lib{head}Dict")
        note_generated_dictionary(text)


def _lookup_registered(text: str, load: bool, spelled: Any, silent: bool = False) -> TClass | None:
    """Autoload ``text`` when asked, returning ``None`` for enumerations."""
    _autoload_shared_lib(text, load, spelled)
    if _is_registered_enum(text):
        return None
    if not silent and text in UNSELECTED_DICT and text not in _WARNED_UNSELECTED:
        _WARNED_UNSELECTED.add(text)
        message("Warning", "TClass::Init", "no dictionary for class %s is available", text)
    return _registered_class(dictionary_name(text, load))


def _autoload_qualified(text: str) -> None:
    """Autoload a qualified class or scoped enumeration through the interpreter."""
    from .troot import _translator, gInterpreter

    if not gInterpreter.autoloading or gInterpreter.AutoLoad(text):
        return
    load_enum = _translator("autoload_enum")
    if load_enum is not None:
        load_enum(text)


def _autoload_shared_lib(text: str, load: bool, spelled: Any = None) -> None:
    """Look up type information, explicitly mapped libraries and qualified names."""
    if spelled is not None and load:
        _load_container(text)
    if not load or _declared(text) is not None or _class_named(text) is not None:
        return
    from .interpmeta import get_class_shared_libs

    lib = get_class_shared_libs(text)
    if lib:
        from .system import gSystem

        gSystem.Load(lib)
    else:
        _autoload_qualified(text)


def _is_registered_enum(name: str) -> bool:
    """Whether ``name`` resolves to a registered ``TEnum`` rather than a class."""
    from .troot import find_enum

    return find_enum(name) is not None and _declared(name) is None and _class_named(name) is None


#: LP64 ``sizeof`` for standard library containers reported by ``TClass::GetClassSize``.
_STL_CLASS_SIZES: dict[str, int] = {
    "deque": 48,
    "vector": 24,
    "list": 24,
    "forward_list": 8,
    "set": 24,
    "multiset": 24,
    "map": 24,
    "multimap": 24,
    "unordered_set": 40,
    "unordered_multiset": 40,
    "unordered_map": 40,
    "unordered_multimap": 40,
    "string": 24,
    "basic_string": 24,
}

#: ROOT classes with custom streamers that forbid branch splitting (ROOT-10728).
_CUSTOM_STREAMER_CLASSES: frozenset[str] = frozenset(
    {
        "TH1",
        "TH1C",
        "TH1S",
        "TH1I",
        "TH1F",
        "TH1D",
        "TH1L",
        "TH2",
        "TH2C",
        "TH2S",
        "TH2I",
        "TH2F",
        "TH2D",
        "TH2L",
        "TH3",
        "TH3C",
        "TH3S",
        "TH3I",
        "TH3F",
        "TH3D",
        "TH3L",
        "TProfile",
        "TProfile2D",
        "TProfile3D",
        "TGraph",
        "TGraphErrors",
        "TGraphAsymmErrors",
        "TGraph2D",
        "TFormula",
        "TF1",
        "TF2",
        "TF3",
        "TClonesArray",
        "TObjArray",
        "TList",
        "THashList",
        "TString",
    }
)


class TListOfDataMembers(TList):
    """A member list can be refreshed after a forward declaration becomes complete."""

    def __init__(self, owner: TClass) -> None:
        super().__init__()
        self._class_owner = owner
        self.Load()

    def Load(self) -> None:
        owner = self._class_owner
        self.Clear()
        if owner.GetState() == TClass.kForwardDeclared:
            return
        specs = owner._member_specs()
        if specs is not None:
            for spec in specs:
                if spec[4] == "using":
                    continue
                self.Add(TDataMember(
                    owner, spec[0], spec[1], spec[2], spec[3],
                    kind=spec[4], access=spec[5], flags=spec[6],
                ))
            return
        for field in owner._fields():
            self.Add(TDataMember(owner, *field))
        for name in owner._constants():
            self.Add(TDataMember(owner, name, "int", "", ()))


class TListOfFunctions(TList):
    """``TListOfFunctions``: a ``TClass``'s method table supporting overload-group lookup."""

    _function_owner: TClass | None = None

    def FindObject(self, name: Any) -> Any:
        """``FindObject``: the method named ``name``, materialising a template instance."""
        found = TList.FindObject(self, name)
        if found is not None or not isinstance(name, str):
            return found
        owner = getattr(self, "_function_owner", None)
        if owner is None:
            return None
        return owner._template_method(name)

    def GetListForObject(self, name: Any) -> TList | None:
        """Return a ``TList`` of all methods named ``name`` (or ``None`` if absent)."""
        wanted = str(name)
        found = TList()
        owner = getattr(self, "_function_owner", None)
        items = owner._method_group(wanted) if owner is not None else [
            item for item in self if getattr(item, "GetName", lambda: "")() == wanted
        ]
        for item in items:
            found.Add(item)
        return found if found.GetSize() > 0 else None


class TFunctionTemplate(TMethod):
    """``TFunctionTemplate``: a member function template, as ``GetFunctionTemplate`` finds it.

    No instance of it is made here, so what it says of its parameters is what the template
    declared them as; that it is inline and a template is what a search of it asks.
    """

    CLASS_TITLE = "Template function descriptor"


# ROOT has one ``TDataType``, and this merge found it written twice: the class a dictionary
# reports - ``GetDataType``, the name, the size - is the one above, and the codes a C++
# type's ``type_info`` is looked up in landed in :mod:`.datatypes`. The two independent
# additions are one class, and it is left under that name too, so that whether a program asks
# the namespace or the family the codes came from it gets the one class that answers both of
# ROOT's questions.
def _construct_for_io(cls: type) -> Any:
    """Instantiate ``cls`` via default ctor, I/O-tag ctor, or bare allocation."""
    try:
        return cls()
    except TypeError:
        pass
    try:
        return cls(None)
    except TypeError:
        return object.__new__(cls)


_datatypes.TDataType = TDataType  # type: ignore[attr-defined]  # one class, one name
