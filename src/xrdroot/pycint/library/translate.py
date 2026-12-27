"""Translating what a library is built from, and reading off what it declares.

A library's headers and sources are one translation unit here, as a unity
build makes them: each is ``#include``-d in turn, so a header the others
include is read once behind its guard and an out-of-line method finds its
class. The unit is translated in ROOT's dialect, and besides the Python the
declarations are read from the parsed unit - each class with its namespaces,
what a rootmap lists and a LinkDef selects.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ...pycxx.apart import as_written
from ...pycxx.ctype import SIZES, CType
from ...pycxx.dialect import using
from ...pycxx.emit_module import Translator
from ...pycxx.instantiate import mangled
from ...pycxx.nodes import (
    Binary,
    ClassDecl,
    DeclStmt,
    EnumDecl,
    Expr,
    Function,
    Literal,
    Name,
    Namespace,
    SizeOf,
    Stmt,
    Typedef,
    Unary,
    Unit,
    UsingDecl,
    VarDecl,
)
from ...pycxx.parse_decl import parse
from ...pycxx.preprocessor import preprocess
from ...pycxx.program import Program
from ...pycxx.translation import Translation
from ...pycxx.typeids import spelled
from ..dialect import LIBRARY as DIALECT

__all__ = [
    "Declared",
    "EnumNote",
    "RenameNote",
    "translated_unit",
    "declared",
    "declared_in",
    "enums_of",
    "with_extra_includes",
    "rename_rules",
    "digest",
]


@dataclass
class EnumNote:
    """An enumeration a unit declares, as ROOT's interpreter knows one: its name as C++
    writes it, its constants and their values in the order written, whether it is scoped,
    and the integer type it was declared with.

    A dictionary carries these beside the classes it describes because a program asks the
    interpreter for an enumeration by name - ``TEnum::GetEnum("myNamespace::A")`` - and a
    header's enumerations are known as soon as its dictionary is loaded, before anything
    reads the header.
    """

    qualified: str
    items: list[tuple[str, int]] = field(default_factory=list)
    scoped: bool = False
    #: The integer type after ``:``, spelled as C++ spells it - ``short`` - or empty.
    underlying: str = ""

    def as_stored(self) -> dict[str, Any]:
        """The note as a library's file keeps it, which is plain JSON."""
        return {"name": self.qualified, "items": [list(each) for each in self.items],
                "scoped": self.scoped, "underlying": self.underlying}  # fmt: skip

    @staticmethod
    def of_stored(stored: dict[str, Any]) -> EnumNote:
        """The note a library's file kept."""
        return EnumNote(str(stored["name"]),
                        [(str(name), int(value)) for name, value in stored.get("items", ())],
                        bool(stored.get("scoped")), str(stored.get("underlying", "")))  # fmt: skip


@dataclass
class Declared:
    """What a unit declares, by C++ name: classes qualified, namespaces nested."""

    #: Every class, struct, union, enum and typedef, qualified: ``ns::Inner``.
    classes: list[str] = field(default_factory=list)
    #: The functions, variables and enumerators at namespace scope, qualified.
    others: list[str] = field(default_factory=list)
    #: Each namespace's members by name, nested: ``{"ns": {"A": None, "in": {...}}}`` - with
    #: the name a member has in the translation, where that is another: one that a second
    #: namespace declares too, which the translator keeps apart by its namespace.
    namespaces: dict[str, Any] = field(default_factory=dict)
    #: The names at the top, outside any namespace.
    top: list[str] = field(default_factory=list)
    #: Each class's data members, by the class's qualified name.
    members: dict[str, list[str]] = field(default_factory=dict)
    #: Owning pointers whose deleter cannot be reconstructed from a ROOT file.
    deleters: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    #: Every enumeration declared, in the order met, each once by its qualified name.
    enums: list[EnumNote] = field(default_factory=list)
    #: Each typedef that is a type by another name - no pointer - by its qualified name, with
    #: the type's, or the class an instantiation is translated as:
    #: ``{"ns::Alias": "ns::Class", "Boxed": "Box__int"}``.
    aliases: dict[str, str] = field(default_factory=dict)
    #: Each namespace's data members, by its qualified name: flattened through anonymous
    #: namespaces and inline namespaces, each ``(name, type, comment, dimensions, kind,
    #: access, flags)`` as ``TDataMember`` reads them.
    namespace_members: dict[str, tuple[tuple[Any, ...], ...]] = field(default_factory=dict)
    #: Each namespace's functions, by its qualified name: (signature row, metadata row)
    #: pairs as a ``TMethod`` reads them, flattened through anonymous and inline namespaces.
    namespace_methods: dict[str, tuple[tuple[Any, Any], ...]] = field(default_factory=dict)
    #: Each class template, by its qualified name: its parameter names, and the default of
    #: each as C++ wrote it - ``None`` where it has none. ROOT's dictionary keeps these
    #: because cling instantiates a template from them, which is why ``DataVector<int>`` is
    #: the ``DataVector<int,double>`` its second parameter's default makes it.
    templates: dict[str, list[list[Any]]] = field(default_factory=dict)

    def knows(self, name: str) -> bool:
        """Whether ``name`` - ``ns::A``, ``A<int>`` - is a class or namespace declared here."""
        bare = name.split("<", 1)[0].strip().removeprefix("::")
        if bare in self.classes or bare in self.others:
            return True
        return self._namespace(bare) is not None

    def _namespace(self, qualified: str) -> Any:
        found: Any = self.namespaces
        for part in qualified.split("::"):
            if not isinstance(found, dict) or part not in found:
                return None
            found = found[part]
        return found


#: ``#pragma extra_include "header"``: a header rootcling reads into a dictionary and the
#: compiler never sees. ROOT defines ``__ROOTCLING__`` for that pass, which is how the pragma
#: is usually guarded; a library build here is the one pass a dictionary and a compile share,
#: so the pragma is read off the text itself.
EXTRA_INCLUDE = re.compile(r'^[ \t]*#[ \t]*pragma[ \t]+extra_include[ \t]*"([^"]+)"', re.M)

#: ``#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" source="float charged"
#: target="sumCharged" code="{ sumCharged = onfile.charged; }"``: the schema-evolution rule
#: rootcling reads off a header or a macro, its fields in any order and each in quotes. It is
#: read off the text for the same reason ``extra_include`` is: the one pass a dictionary and a
#: compile share is the pass that defines ``__ROOTCLING__``, which is what guards the pragma.
READ_PRAGMA = re.compile(
    r"^[ \t]*#[ \t]*pragma[ \t]+read[ \t]+"
    r'(?P<fields>(?:\w+[ \t]*=[ \t]*"(?:[^"\\]|\\.)*"[ \t]*)+);?[ \t]*$',
    re.M,
)
#: One field of a rule: its name, and its value as the pragma quotes it - a rule's ``code``
#: is C++ source held in a quoted field, so its own quotes arrive escaped (``\"``) and the
#: field runs on past them.
RULE_FIELD = re.compile(r"(\w+)[ \t]*=[ \t]*\"((?:[^\"\\]|\\.)*)\"")
#: A field's value with the pragma's quoting taken off: ``\"`` is a quote the C++ text holds
#: and ``\\`` a backslash, exactly as ROOT's own reader of the pragma unquotes them.
_UNQUOTED = re.compile(r"\\(.)")


#: Single-line trailing Doxygen block comments (``/*!<! ... */``, ``/**<! ... */``) rewritten
#: to ``//`` form before lexing so the comment extractor sees ROOT's transient ``!`` marker.
_DOXYGEN_BLOCK = re.compile(r"(;[ \t]*)/\*([!*]<[^\n]*?)\*/(?=[ \t]*(?:\r?\n|$))")


def normalise_doxygen_blocks(source: str) -> str:
    """Turn trailing Doxygen block comments into ``//`` comments so member notes keep them."""
    return _DOXYGEN_BLOCK.sub(r"\1//\2", source)


def with_extra_includes(source: str) -> str:
    """``source`` with every header a ``#pragma extra_include`` names included before it.

    rootcling parses those headers for the same reason it parses the file: their declarations
    are what the dictionary describes, and the session then has them - ``dictgen_base``'s
    ``myextra.h`` declares ``f()``, which the macro itself never includes.
    """
    named = EXTRA_INCLUDE.findall(source)
    if not named:
        return source
    return "".join(f'#include "{each}"\n' for each in named) + source


@dataclass
class RenameNote:
    """A schema-evolution rule a unit declares, as a library keeps it: the member on file
    a rule's ``source`` names moves into the member its ``target`` names, of the class the
    rule spells.

    A dictionary carries these beside the classes it describes because a read consults
    them by name when it fills the class the session declares from a file an older model
    wrote - a member the file holds under another name is what a rule is for
    (roottest/root/io/datamodelevolution/cms-00's rename trio).
    """

    #: The class the moved member belongs to, as its rule's ``targetClass`` spells it.
    targetClass: str
    #: The member on file the value comes from.
    source: str
    #: The member of the class the value moves into.
    target: str

    def as_stored(self) -> dict[str, Any]:
        """The note as a library's file keeps it, which is plain JSON."""
        return {"targetClass": self.targetClass, "source": self.source, "target": self.target}


def rename_rules(source: str) -> list[dict[str, Any]]:
    """Schema-evolution rules ``source`` declares with ``#pragma read``.

    Simple same-class member renames keep their compact ``targetClass``/``source``/``target``
    form for fast field lookup; general rules (cross-class aliases, versioned ``code`` blocks,
    delayed ``TClass`` registrations) are kept with their parsed fields so ``TSchemaRuleSet``
    and read-time code evaluation honour them too.
    """
    joined = re.sub(r"\\\r?\n", " ", source)
    found: list[dict[str, Any]] = []
    for pragma in READ_PRAGMA.finditer(joined):
        fields = {
            name: _UNQUOTED.sub(r"\1", value)
            for name, value in RULE_FIELD.findall(pragma.group("fields"))
        }
        rule = _renamed_of(fields)
        if rule is not None:
            found.append(rule.as_stored())
        elif fields.get("sourceClass") and fields.get("targetClass"):
            found.append(dict(fields))
    return found


def _renamed_of(fields: dict[str, str]) -> RenameNote | None:
    """The rule the fields declare, when it moves one member of one class and no more.

    Both classes must be the same one - a member renamed inside its own class - because
    the read that consults the rule knows the class it fills, not the class the file was
    written with. The target is a member of its own: a rule whose target is a member of a
    member (``m_d.m_punit``) moves a value somewhere this fill does not reach.
    """
    spelled = [fields.get(name, "") for name in ("sourceClass", "targetClass", "source", "target")]
    if not all(spelled):
        return None
    if _bare(spelled[0]) != _bare(spelled[1]):
        return None
    source = _one_member(spelled[2])
    target = spelled[3].strip()
    if source is None or not target or "." in target or source == target:
        return None
    if not _moves(fields.get("code", ""), target, source):
        return None
    return RenameNote(_bare(spelled[1]), source, target)


def _bare(classname: str) -> str:
    """A class's bare name - ``LHCb::Track`` is ``Track`` - which is the name a read finds
    the declared class by, the same name a translation gives the class."""
    return classname.strip().split("::")[-1].strip()


def _one_member(source: str) -> str | None:
    """The one member a rule's ``source`` names, when it names exactly one: ``float
    charged`` is ``charged``, with or without the type; ``int m_unit; ClassAIns m_d;``
    names two, and a rule that moves two members is not one move."""
    declarations = [each for each in source.split(";") if each.strip()]
    if len(declarations) != 1:
        return None
    tokens = declarations[0].split()
    return tokens[-1] if tokens else None


def _moves(code: str, target: str, source: str) -> bool:
    """Whether the rule's code is the move itself - ``{ sumCharged = onfile.charged; }``,
    or no code at all, which is the same move - and nothing more: code with arithmetic or
    a call (``m_unit = 10*onfile.m_unit``) is a rule this kit cannot run."""
    if not code.strip():
        return True
    body = re.fullmatch(r"\s*\{(.*)\}\s*", code, re.S)
    if body is None:
        return False
    move = r"\s*" + re.escape(target) + r"\s*=\s*onfile\." + re.escape(source) + r"\s*;\s*"
    return re.fullmatch(move, body[1]) is not None


def translated_unit(
    source: str, file: str, directories: list[Path]
) -> tuple[Translation, Declared]:
    """``source``, as the file ``file``, translated in ROOT's dialect; and what it declares,
    read before the translator settles each name in its class."""
    with using(DIALECT):
        prepared = normalise_doxygen_blocks(with_extra_includes(source))
        tokens, included = preprocess(prepared, file, directories)
        unit = parse(tokens)
        notes = DIALECT.parsed(unit)
        found = declared(unit)
        translator = Translator(Program(unit), file, Path(file).stem)
        out = translator.translate()
    made = Translation(out.text(), file, out.source_map(), translator.entry,
                       [str(path) for path in included], unit.unnamed is not None,
                       translator.entry_returns, notes=notes,
                       functions=translator.functions)  # fmt: skip
    return made, found


def declared_in(source: str) -> Declared:
    """What ``source``, a few lines of C++, declares: its namespaces' members, nested."""
    with using(DIALECT):
        tokens, _ = preprocess(source, "<namespaces>", [])
        return declared(parse(tokens))


def declared(unit: Unit) -> Declared:
    """What ``unit`` declares at namespace scope, read off its declarations."""
    found = Declared()
    _walk(unit.decls, [], found, found.namespaces)
    found.enums = enums_of(unit)
    found.namespace_members = namespace_members_of(unit)
    found.namespace_methods = namespace_methods_of(unit)
    return found


def _walk(decls: list[Stmt], scope: list[str], found: Declared, members: dict[str, Any]) -> None:
    for decl in decls:
        if isinstance(decl, Namespace):
            _namespace(decl, scope, found, members)
            continue
        for name, is_class in _names(decl):
            _record(found, members, scope, name, is_class)
        if isinstance(decl, Typedef):
            _alias(decl, scope, found)
        if isinstance(decl, ClassDecl):
            _nested(decl, [*scope, decl.name], found)
            _template_of(decl, scope, found)


def _alias(decl: Typedef, scope: list[str], found: Declared) -> None:
    """Note a typedef that is a type by another name, and the type it is.

    A translation keeps no typedef: the translator reads each one through as it parses, so
    ``ctype`` is already the type at the end of a chain of them. A library has to say what
    each is, or a program naming one without its header finds nothing by that name.
    """
    ctype = decl.ctype
    changed = ctype.pointer or ctype.reference or ctype.dims or ctype.callable
    qualified = as_written("::".join([*scope, decl.name]))
    if not changed and ctype.name != qualified:  # ``typedef struct S S;`` is S already
        found.aliases[qualified] = _instance(ctype) if ctype.args else ctype.name


def _instance(ctype: CType) -> str:
    """The class an instantiation is translated as: ``ns::Box<ns::K>`` is ``Box__ns_K``, which
    the translator names by the template's own name and its arguments as C++ spells them."""
    bare = replace(ctype, name=ctype.name.rpartition("::")[2], const=False)
    return mangled(spelled(bare, {}) or "")


def _namespace(decl: Namespace, scope: list[str], found: Declared, members: Any) -> None:
    if decl.name is None:  # an unnamed namespace's names are the enclosing one's
        _walk(decl.body, scope, found, members)
        return
    inner = members.setdefault(decl.name, {})
    if not scope:
        _add(found.top, decl.name)
    _walk(decl.body, [*scope, decl.name], found, inner)


def _custom_deleter(kind: CType) -> str:
    """The compiled class owns a pointer, but an arbitrary cleanup function is not streamable."""
    if kind.name.removeprefix("std::") != "unique_ptr" or len(kind.args) != 2:
        return ""
    item, deleter = kind.args
    if deleter.name.removeprefix("std::") == "default_delete":
        return ""
    if deleter.name.removeprefix("std::") == "function":
        # PyCXX retains the callable marker. A unique_ptr deleter is invoked with T*.
        return f"function<void({spelled(item, {})}*)>"
    return (spelled(deleter, {}) or deleter.name).replace("std::", "")


def _fields(owner: ClassDecl, name: str, found: Declared) -> None:
    fields = [v for group in owner.members if isinstance(group, DeclStmt) for v in group.decls]
    found.members[name] = [v.name for v in fields]
    for member in fields:
        deleter = _custom_deleter(member.ctype)
        if deleter:
            found.deleters.setdefault(name, []).append((member.name, deleter))


def _nested(owner: ClassDecl, scope: list[str], found: Declared) -> None:
    """A class's data members, and the classes, typedefs and enums declared inside it:
    ``Outer::Inner``, known to a rootmap and a LinkDef by that name.

    A class template declared inside another - ``DataVector<int>::Nested<int>`` - is a
    template of its own, with parameters and defaults of its own, which a name spelling
    the instance leaves to be filled in.
    """
    _fields(owner, as_written("::".join(scope)), found)
    for decl in owner.members:
        if isinstance(decl, (ClassDecl, Typedef, EnumDecl)) and decl.name:
            _add(found.classes, as_written("::".join([*scope, decl.name])))
        if isinstance(decl, ClassDecl):
            _nested(decl, [*scope, decl.name], found)
            _template_of(decl, scope, found)


def enums_of(unit: Unit) -> list[EnumNote]:
    """The enumerations ``unit`` declares, each once by its qualified name, in the order met.

    ROOT's interpreter knows an enumeration as soon as it has read the declaration - the line
    declaring it need not have run - so what a translated program declares is noted as it is
    parsed. This walk is the enumerations' alone, since every line a session runs is parsed
    again.
    """
    found = Declared()
    _enums(unit.decls, [], found, {})
    return found.enums


def namespace_members_of(unit: Unit) -> dict[str, tuple[tuple[Any, ...], ...]]:
    """Each namespace's data members, qualified, with access and flags for reflection.

    An unnamed namespace's members belong to the enclosing namespace, an inline namespace's
    to its parent too, and a using-declaration copies the declaring variable's type.
    """
    table: dict[str, dict[str, tuple[Any, ...]]] = {}
    pending: list[tuple[str, list[str]]] = []
    hoists: list[tuple[str, str]] = []
    _collect_namespace(unit.decls, [], table, pending, hoists)
    for scope, parts in pending:
        entry = _used_namespace_member(scope, parts, table)
        if entry is not None:
            table.setdefault(scope, {})[entry[0]] = entry
    for parent, child in hoists:
        table.setdefault(parent, {}).update(
            {entry[0]: entry for entry in table.get(child, {}).values()}
        )
    return {name: tuple(entries.values()) for name, entries in table.items()}


def namespace_methods_of(unit: Unit) -> dict[str, tuple[tuple[Any, Any], ...]]:
    """Each namespace's functions, qualified, with the access and defaults reflection reads."""
    table: dict[str, dict[str, list[tuple[Any, Any]]]] = {}
    pending: list[tuple[str, list[str]]] = []
    hoists: list[tuple[str, str]] = []
    _collect_methods(unit.decls, [], table, pending, hoists)
    for scope, parts in pending:
        copied = _used_namespace_method(scope, parts, table)
        if copied:
            table.setdefault(scope, {})[parts[-1]] = copied
    for parent, child in hoists:
        target = table.setdefault(parent, {})
        for name, rows in table.get(child, {}).items():
            target.setdefault(name, []).extend(rows)
    return {
        name: tuple(pair for rows in entries.values() for pair in rows)
        for name, entries in table.items()
    }


def _collect_methods(
    decls: list[Any],
    scope: list[str],
    table: dict[str, dict[str, list[tuple[Any, Any]]]],
    pending: list[tuple[str, list[str]]],
    hoists: list[tuple[str, str]],
) -> None:
    qualified = "::".join(scope)
    current = table.setdefault(qualified, {}) if scope else None
    for decl in decls:
        if isinstance(decl, Namespace):
            _collect_method_namespace(decl, scope, qualified, current, table, pending, hoists)
        elif isinstance(decl, Function) and current is not None and not decl.scope:
            pair = _namespace_method(decl)
            current.setdefault(pair[0][0], []).append(pair)
        elif isinstance(decl, UsingDecl) and current is not None:
            pending.append((qualified, list(decl.parts)))


def _collect_method_namespace(
    decl: Namespace,
    scope: list[str],
    qualified: str,
    current: dict[str, list[tuple[Any, Any]]] | None,
    table: dict[str, dict[str, list[tuple[Any, Any]]]],
    pending: list[tuple[str, list[str]]],
    hoists: list[tuple[str, str]],
) -> None:
    if decl.name is None:
        _collect_methods(decl.body, scope, table, pending, hoists)
        return
    inner = [*scope, *decl.name.split("::")]
    table.setdefault("::".join(inner), {})
    _collect_methods(decl.body, inner, table, pending, hoists)
    if decl.inline and current is not None:
        hoists.append((qualified, "::".join(inner)))


def _namespace_method(func: Function) -> tuple[Any, Any]:
    returns = _meta_type(func.returns)
    params = tuple(_meta_type(param.ctype) for param in func.params)
    row = (
        str(func.name), returns, params, bool(func.const), bool(func.static),
        bool(func.inlined), bool(func.virtual), bool(func.template), str(func.kind),
    )  # fmt: skip
    defaults = tuple(
        _default_text(param.default) if param.default is not None else None
        for param in func.params
    )
    meta = (
        str(func.access or "public"), func.special,
        tuple(param.name or "" for param in func.params), defaults,
        _method_template(func), bool(func.variadic), bool(func.constant_evaluation),
    )  # fmt: skip
    return row, meta


def _method_template(func: Function) -> tuple[tuple[str, str | None, bool], ...]:
    names = list(func.template or ())
    defaults = list(func.defaults or ())
    packs = list(getattr(func, "template_packs", ()) or ())
    found: list[tuple[str, str | None, bool]] = []
    for index, name in enumerate(names):
        default = defaults[index] if index < len(defaults) else None
        pack = bool(packs[index]) if index < len(packs) else False
        found.append((str(name), _default_text(default) if default is not None else None, pack))
    return tuple(found)


def _used_namespace_method(
    scope: str, parts: list[str], table: dict[str, dict[str, list[tuple[Any, Any]]]]
) -> list[tuple[Any, Any]] | None:
    if len(parts) < 2:
        return None
    name = parts[-1]
    qualifier = parts[:-1]
    scoped = scope.split("::") if scope else []
    for index in range(len(scoped), -1, -1):
        candidate = "::".join([*scoped[:index], *qualifier])
        rows = table.get(candidate, {}).get(name)
        if rows:
            return list(rows)
    return None


def _collect_namespace(
    decls: list[Any],
    scope: list[str],
    table: dict[str, dict[str, tuple[Any, ...]]],
    pending: list[tuple[str, list[str]]],
    hoists: list[tuple[str, str]],
) -> None:
    qualified = "::".join(scope)
    current = table.setdefault(qualified, {}) if scope else None
    for decl in decls:
        _collect_decl(decl, scope, qualified, current, table, pending, hoists)


def _collect_decl(
    decl: Any,
    scope: list[str],
    qualified: str,
    current: dict[str, tuple[Any, ...]] | None,
    table: dict[str, dict[str, tuple[Any, ...]]],
    pending: list[tuple[str, list[str]]],
    hoists: list[tuple[str, str]],
) -> None:
    if isinstance(decl, Namespace):
        _collect_namespace_decl(decl, scope, qualified, current, table, pending, hoists)
    elif isinstance(decl, DeclStmt) and current is not None:
        for var in decl.decls:
            current[var.name] = _namespace_member(var)
    elif isinstance(decl, UsingDecl) and current is not None:
        pending.append((qualified, list(decl.parts)))


def _collect_namespace_decl(
    decl: Namespace,
    scope: list[str],
    qualified: str,
    current: dict[str, tuple[Any, ...]] | None,
    table: dict[str, dict[str, tuple[Any, ...]]],
    pending: list[tuple[str, list[str]]],
    hoists: list[tuple[str, str]],
) -> None:
    if decl.name is None:
        _collect_namespace(decl.body, scope, table, pending, hoists)
        return
    inner = [*scope, *decl.name.split("::")]
    table.setdefault("::".join(inner), {})
    _collect_namespace(decl.body, inner, table, pending, hoists)
    if decl.inline and current is not None:
        hoists.append((qualified, "::".join(inner)))


def _namespace_member(var: VarDecl) -> tuple[Any, ...]:
    flags: list[str] = []
    if var.ctype.const:
        flags.append("const")
    if var.constexpr:
        flags.append("constexpr")
    dims = tuple(_meta_dimension(dim) for dim in var.ctype.dims)
    return (
        var.name, _meta_type(var.ctype), var.comment, dims, "static", "public", tuple(flags),
    )


def _used_namespace_member(
    scope: str, parts: list[str], table: dict[str, dict[str, tuple[Any, ...]]]
) -> tuple[Any, ...] | None:
    """``using ns::name;`` in ``scope``: the target's entry marked as a using-declaration."""
    if len(parts) < 2:
        return None
    name = parts[-1]
    qualifier = parts[:-1]
    scoped = scope.split("::") if scope else []
    for index in range(len(scoped), -1, -1):
        candidate = "::".join([*scoped[:index], *qualifier])
        target = table.get(candidate, {}).get(name)
        if target is not None:
            flags = list(target[6])
            if target[4] == "static" and "static" not in flags:
                flags.append("static")
            return (name, target[1], target[2], target[3], "using", "public", tuple(flags))
    return None


def _meta_dimension(dim: Any) -> int | None:
    return dim if isinstance(dim, int) else None


def _meta_argument(arg: Any) -> str:
    if isinstance(arg, CType):
        return _meta_type(arg)
    return str(getattr(arg, "value", arg))


def _meta_type(ctype: CType) -> str:
    """A type as a namespace variable's dictionary spells it: typedefs and const kept."""
    name = ctype.written or ctype.name
    if ctype.args:
        name = f"{name}<{', '.join(_meta_argument(arg) for arg in ctype.args)}>"
    stars = "*" * ctype.pointer + ("const" if ctype.const_pointer else "")
    text = name + stars + "&" * int(ctype.reference)
    return f"const {text}" if ctype.const and not text.startswith("const ") else text


def variables_of(unit: Unit) -> dict[str, str]:
    """The variables ``unit`` declares outside any function, class or namespace, each with its
    arithmetic type or the pointer it is, ``TH1F*`` - or with nothing, where it is neither."""
    return {decl.name: _kept_type(decl.ctype)
            for stmt in unit.decls if isinstance(stmt, DeclStmt)
            for decl in stmt.decls if isinstance(decl, VarDecl)}  # fmt: skip


def _kept_type(ctype: CType) -> str:
    if ctype.scalar:
        return ctype.name
    return f"{ctype.name}*" if ctype.pointer == 1 and not ctype.dims else ""


def _enums(decls: list[Any], scope: list[str], found: Declared, known: dict[str, int]) -> None:
    """Every enumeration ``decls`` declare, noting each with ``known`` - the constants of the
    enumerations declared before it, by name as C++ writes them - and adding its own."""
    for decl in decls:
        if isinstance(decl, Namespace):
            inside = scope if decl.name is None else [*scope, decl.name]
            _enums(decl.body, inside, found, known)
        elif isinstance(decl, EnumDecl):
            _note_enum(found, scope, decl.name, decl, known)
        elif isinstance(decl, ClassDecl) and decl.name:
            _enums(decl.members, [*scope, decl.name], found, known)
        elif isinstance(decl, DeclStmt):
            _enums(decl.decls, scope, found, known)


def _note_enum(found: Declared, scope: list[str], name: str | None, decl: EnumDecl,
               known: dict[str, int]) -> None:  # fmt: skip
    """Keep the enumeration ``name``, declared in ``scope``, as the interpreter knows it.

    An enumeration with no name of its own - ``enum {kA};`` - is one nothing looks up and so
    is not noted, and one already met - a header included again behind no guard - is kept
    once, as ROOT's table keeps one ``TEnum`` per enumeration. One none of whose constants
    this can work out is not noted either: ROOT's table would hold the constants, and an
    enumeration with none is a name a lookup finds but nothing about it is true.
    """
    if not name:
        return
    qualified = as_written("::".join([*scope, name]))
    if any(note.qualified == qualified for note in found.enums):
        return
    items = _constants(decl, known)
    if decl.items and not items:
        return
    underlying = decl.underlying.name if decl.underlying is not None else ""
    found.enums.append(EnumNote(qualified, items, decl.scoped, underlying))
    known.update({f"{qualified}::{item}": value for item, value in items})


def _constants(decl: EnumDecl, known: dict[str, int]) -> list[tuple[str, int]]:
    """Each enumerator and its value by the name the program gave it. ``known`` keeps the name
    the translation has, which is what a later declaration calls it by."""
    valued = _valued(decl, known)
    known.update(dict(valued))
    return [(as_written(item), value) for item, value in valued]


def _valued(decl: EnumDecl, known: dict[str, int]) -> list[tuple[str, int]]:
    """Each enumerator and its value, counted on from the last as C++ counts, as far as the
    declarations say: an enumerator given something only a compiler works out - a call, a
    value of a type nothing here declares - ends the list, since a wrong value in the table is
    worse than none.

    ``known`` holds the constants of the enumerations declared before this one, by the name
    C++ writes - ``A::kX`` - since an enumerator may be given another enumeration's, and the
    enumeration's own as they are counted.
    """
    values: list[tuple[str, int]] = []
    last = -1
    for name, value in decl.items:
        resolved = (last + 1 if value is None
                    else _number(value, known))  # fmt: skip
        if resolved is None:
            break
        known[name] = last = resolved
        values.append((name, resolved))
    return values


def _quotient(a: int, b: int) -> int:
    """C++'s integer division: truncated towards zero, which Python's ``//`` does not."""
    return abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)


#: The arithmetic and bit operations an enumerator's value may be written with, as C++'s
#: integers do them.
ENUMERATOR_OPERATIONS: dict[str, Any] = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": _quotient,
    "%": lambda a, b: a - b * _quotient(a, b),
    "<<": lambda a, b: a << b,
    ">>": lambda a, b: a >> b,
    "&": lambda a, b: a & b,
    "|": lambda a, b: a | b,
    "^": lambda a, b: a ^ b,
}


def _number(value: Expr, known: dict[str, int]) -> int | None:
    """An enumerator's value when it is an integer this can work out: a number written out -
    ``3``, ``-1``, ``+81`` - ``true``, another enumeration's constant, ``sizeof`` of a type
    whose size is known, or arithmetic and bit operations on those.

    Anything else - a call, a float, a constant of a type this knows nothing of - is ``None``,
    which is where the list of values stops.
    """
    if isinstance(value, Literal):
        if value.kind == "bool":
            return int(bool(value.value))
        return int(value.value) if value.kind in ("int", "char") else None
    if isinstance(value, Unary):
        return _unary_number(value, known)
    if isinstance(value, SizeOf):
        return _size(value)
    if isinstance(value, Binary):
        return _binary_number(value, known)
    return _named_number(value, known)


#: The unary operations an enumerator's value may be written with, as C++'s integers do them:
#: ``~mask`` is the complement and ``!value`` an ``int``, which is how C++ types it.
UNARY_OPERATIONS: dict[str, Any] = {
    "-": lambda value: -value,
    "+": lambda value: value,
    "~": lambda value: -value - 1,
    "!": lambda value: int(not value),
}


def _unary_number(value: Unary, known: dict[str, int]) -> int | None:
    """``-kA``, ``+81``, ``~mask``, ``!value``: the operation, when its operand is known."""
    operation = UNARY_OPERATIONS.get(value.op)
    inner = _number(value.operand, known)
    if operation is None or inner is None:
        return None
    return int(operation(inner))


def _binary_number(value: Binary, known: dict[str, int]) -> int | None:
    """``1 << 14``, ``kA | kB``: C++'s integer operation, when both sides are known ones.

    One C++ would refuse outright - ``1 / 0`` - is no value either, and must not raise.
    """
    operation = ENUMERATOR_OPERATIONS.get(value.op)
    left, right = _number(value.left, known), _number(value.right, known)
    if operation is None or left is None or right is None:
        return None
    try:
        return int(operation(left, right))
    except (ArithmeticError, ValueError):
        return None


def _size(value: SizeOf) -> int | None:
    """``sizeof(int)`` or ``alignof(int)``, which are numbers C++ writes into an enumerator's
    value - for a fundamental type, whose size and alignment are the same number. A class's
    size is its own program's to know, and is no number here."""
    if value.ctype is None or value.operand is not None or value.ctype.pointer:
        return None
    found = SIZES.get(value.ctype.name)
    return None if found is None else found


def _named_number(value: Expr, known: dict[str, int]) -> int | None:
    """A constant of an enumeration declared before this one: ``kA``, ``A::kX``.

    ``known`` holds each of those both as C++ writes it there and by its own name, since C++
    finds an enumerator of an unscoped enumeration either way; a name of the program's that is
    no enumerator at all is none of them, and is where the list of values stops.
    """
    if not isinstance(value, Name):
        return None
    return known.get("::".join(value.parts))


def _names(decl: Stmt) -> list[tuple[str, bool]]:
    """The names one declaration declares, each with whether it names a type."""
    if isinstance(decl, (ClassDecl, Typedef)):
        return [(decl.name, True)]
    if isinstance(decl, EnumDecl):
        return _enumerated(decl)
    if isinstance(decl, Function):
        return [] if decl.scope else [(decl.name, False)]
    if isinstance(decl, DeclStmt):
        # ``int A::n = 1;`` defines a class's static member, which is no name of its own.
        return [(each.name, False) for each in decl.decls if "::" not in each.name]
    return []


def _enumerated(decl: EnumDecl) -> list[tuple[str, bool]]:
    """An enum's name, and its enumerators unless it is scoped."""
    named = [(decl.name, True)] if decl.name else []
    return named + ([] if decl.scoped else [(item, False) for item, _ in decl.items])


def _record(found: Declared, members: Any, scope: list[str], name: str, is_class: bool) -> None:
    own = as_written(name)
    _add(found.classes if is_class else found.others, "::".join([*scope, own]))
    if scope:
        members.setdefault(own, None if own == name else name)
    else:
        _add(found.top, name)


def _template_of(decl: ClassDecl, scope: list[str], found: Declared) -> None:
    """Note a class template's parameters and their defaults, which a dictionary keeps so that
    an instance of it can be made the way cling makes one when ROOT asks for the class.

    A default no translator here reads - a call, an expression - is noted as none, and then
    an instance the name leaves it to is one nothing here can make: a wrong layout would be
    worse than none.
    """
    parameters = [as_written(parameter) for parameter in decl.template or []]
    if not parameters:
        return
    defaults = [_default_text(default) for default in decl.defaults]
    found.templates["::".join([*scope, as_written(decl.name)])] = [parameters, defaults]


def _default_text(default: Any) -> str | None:
    """A template parameter's default as C++ writes it: ``double``, ``std::vector<int>``, ``3``."""
    if default is None:
        return None
    if isinstance(default, Literal):
        return str(default.value)
    if isinstance(default, CType):
        return spelled(default, {}) or None
    return None


def _add(names: list[str], name: str) -> None:
    if name not in names:
        names.append(name)


def digest(paths: list[str]) -> str:
    """A hash of the text of every file in ``paths``: the same only if none has changed."""
    hashed = hashlib.sha256()
    for path in paths:
        hashed.update(path.encode("utf-8", "surrogatepass") + b"\0")
        try:
            hashed.update(Path(path).read_bytes())
        except OSError:
            hashed.update(b"\0missing\0")
    return hashed.hexdigest()
