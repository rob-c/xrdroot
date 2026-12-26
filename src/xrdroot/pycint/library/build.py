"""Building a library: rootcling's dictionary, a library from sources, ACLiC's ``macro_C.so``.

Each is a translation written to ``<name>.xrdlib`` (:mod:`.manifest`). A
dictionary or a library is its files translated as one unit, as a unity
build compiles them; ACLiC's is the macro's own translation, with the
function named like the file as its entry. What a build cannot do it says as
rootcling says a missing file - ``fatal error: 'x.h' file not found`` and then
``Error: rootcling: compilation failure`` - and fails with a
:class:`BuildError`; C++ the translator refuses is raised as the refusal it is
(``xrdroot build`` says it on one line and exits 2, a session asking ACLiC
says it as a compiler would, then ``Compilation failed!``); what a LinkDef or
selection file asks for and the headers do not declare is ``Warning: Unused
class rule: Foo``, as both rootcling and genreflex warn and carry on.
"""

from __future__ import annotations

import fnmatch
import hashlib
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...pycxx import cache
from ...pycxx.errors import CxxError
from ..dialect import LIBRARY as DIALECT
from . import checks
from .manifest import (
    SUFFIX,
    Library,
    read,
    reflex_rootmap_classes,
    write,
    write_reflex_rootmap,
    write_rootmap,
)
from .selection import (
    linkdef_class_rules,
    parse_linkdef,
    requested,
    selected,
    selection_metadata,
    xml_class_rules,
    xml_io_rules,
    xml_pattern_rules,
    xml_rules,
)
from .translate import Declared, declared_in, digest, rename_rules, translated_unit

__all__ = [
    "BuildError",
    "Strictness",
    "build_dictionary",
    "generate_dictionary",
    "build_library",
    "build_aclic",
    "explained",
    "translator_version",
]


class BuildError(CxxError):
    """A build that failed: the tool's last word. The compiler's errors before it are on
    standard error already."""


def translator_version() -> str:
    """The translator's version, as its cache keys a translation: a library written by
    another is translated again rather than trusted."""
    return cache.key("", "<library>", DIALECT)


def _missing(paths: Sequence[Path], tool: str) -> None:
    """Refuse, as rootcling does, files that are not there."""
    for path in paths:
        if not path.is_file():
            sys.stderr.write(f"fatal error: '{path}' file not found\n")
            raise BuildError(f"{tool}: compilation failure ({path})")


def explained(why: CxxError) -> BuildError:
    """A translator's refusal said as a compiler's error at the C++ line, then ACLiC's last
    word: what a session that asked ACLiC for a library says."""
    where = why.where
    spot = f"{where.file}:{where.line}:1: " if where is not None else ""
    sys.stderr.write(f"{spot}error: {why.why}\n")
    return BuildError("Compilation failed!")


def _template_notes(notes: Any) -> dict[str, Any]:
    """Enumerations have a separate place in the manifest, shared with rootmap."""
    found = notes or {}
    return {
        "templates": list(found.get("templates", ())),
        "rules": list(found.get("rules", ())),
    }


def _unit(
    name: str,
    files: Sequence[Path],
    includes: Sequence[Path],
    *,
    prefix: str = "",
    suffix: str = "",
) -> tuple[Library, Declared]:
    """``files`` translated as one unit into the library ``name``, and what they declare.
    What the translator refuses is raised as it refuses it: a build that cannot be done,
    not one that failed."""
    source = "".join(f'#include "{path.resolve()}"\n' for path in files)
    source = prefix + source + suffix
    unity = str(Path.cwd() / name)
    directories = [*includes, *(path.parent for path in files), Path.cwd()]
    made, found = translated_unit(source, unity, list(dict.fromkeys(directories)))
    inputs = [str(path.resolve()) for path in files]
    headers = _absolute(made.included)
    return Library(
        name, "library", made.python, unity, dict(made.source_map), sources=inputs,
        headers=headers, digest=digest(inputs + headers),
        translator=translator_version(), names=found.top, namespaces=found.namespaces,
        classes=found.classes, enums=[note.as_stored() for note in found.enums],
        rules=_rules_declared([*inputs, *headers]), aliases=found.aliases, functions=made.functions,
        templates=found.templates, template_notes=_template_notes(made.notes),
    ), found  # fmt: skip


def _rules_declared(paths: Sequence[str]) -> list[dict[str, Any]]:
    """Every ``#pragma read`` rule the unit declares, read off each file it was built from and
    each header it read.

    rootcling reads a header into a dictionary exactly as it reads the file that includes it,
    so a rule a header declares is one the dictionary carries. roottest's data-model
    evolution keeps all of its rules in ``DataModelV1.h``, which a macro only includes, and
    the rules of ``00/test1`` are what makes a transient member come back reset and a cache
    come back filled from what the file kept.
    """
    found: list[dict[str, Any]] = []
    for path in paths:
        for rule in rename_rules(Path(path).read_text(encoding="utf-8", errors="replace")):
            if rule not in found:
                found.append(rule)
    return found


def _absolute(paths: list[str]) -> list[str]:
    """``paths`` absolute, each once: what a library's up-to-date check hashes."""
    return list(dict.fromkeys(str(Path(path).resolve()) for path in paths))


def _unused(rules: list[str], found: Declared) -> list[str]:
    """``Warning: Unused class rule: Foo`` for each rule naming nothing declared - unless it
    is the standard library's or ROOT's own class."""
    return [f"Warning: Unused class rule: {rule}" for rule in rules
            if not found.knows(rule) and not _elsewhere(rule)]  # fmt: skip


#: The standard library's class templates, which a rule may name without ``std::``.
STANDARD = frozenset(
    "vector list deque map multimap set multiset unordered_map unordered_multimap "
    "unordered_set unordered_multiset pair tuple array bitset string complex valarray "
    "shared_ptr unique_ptr weak_ptr atomic function optional variant".split()
)


def _elsewhere(rule: str) -> bool:
    """Whether ``rule`` names a class of the standard library or of ROOT itself."""
    bare = rule.split("<", 1)[0].strip().removeprefix("::")
    if bare.startswith("std::") or bare in STANDARD:
        return True
    from ... import pyroot

    head = bare.split("::")[0]
    return hasattr(pyroot, head)


def _headers(headers: str, includes: list[Path]) -> list[Path]:
    """Resolve quoted headers as local files, leaving system declarations to the dialect."""
    files: list[Path] = []
    for item in headers.split(";"):
        name = item.strip().strip('<>"')
        if not name:
            continue
        paths = (directory / name for directory in [Path.cwd(), *includes])
        found = next((path for path in paths if path.is_file()), None)
        if found is not None:
            files.append(found.resolve())
        elif not _virtual_header(name):
            raise BuildError(f"Header '{name}' was not found on the interpreter's include path.")
    return list(dict.fromkeys(files))


def _virtual_header(name: str) -> bool:
    """Standard headers and the dialect's own classes already have their implementations."""
    if name in STANDARD or name in {"utility", "memory", "string_view", "type_traits"}:
        return True
    from ... import pyroot

    return name == "ROOT/RVec.hxx" or hasattr(pyroot, Path(name).stem)


def _generated(classes: list[str], headers: str) -> Library:
    """Form one translation unit, forcing concrete template types through typedefs.

    A typedef uses the type without constructing an instance, so a private or absent
    default constructor does not get in the way of reflecting a specialisation.
    """
    from .aclic import _flags

    defines, includes = _flags()
    files = _headers(headers, includes)
    suffix = "".join(
        f"typedef {name} __dictionary_type_{i};\n" for i, name in enumerate(classes) if "<" in name
    )
    library, found = _unit("AutoDict", files, includes, prefix="".join(defines), suffix=suffix)
    absent = _unused(classes, found)
    if absent:
        raise BuildError(" ".join(absent))
    library.aliases = {k: v for k, v in library.aliases.items()
                       if not k.startswith("__dictionary_type_")}  # fmt: skip
    signature = repr((classes, library.sources, defines, library.digest))
    library.name = "AutoDict_" + hashlib.sha256(signature.encode()).hexdigest()[:16]
    library.kind, library.selected = "dictionary", classes
    return library


def generate_dictionary(classes: str, headers: str) -> int:
    """Install a generated dictionary in this session, only after the unit translates."""
    from ...pyroot.core.messages import message
    from .loading import load_library

    selected_names = [name.strip() for name in classes.split(";") if name.strip()]
    try:
        library = _generated(selected_names, headers)
    except CxxError as why:
        message("Error", "TInterpreter::TCling::GenerateDictionary", str(why))
        return 0
    load_library(library)
    return 1


def _select_alias_targets(library: Library, text: str) -> None:
    """Selecting a class through a typedef gives the underlying type a dictionary.
    Selecting just the typedef leaves the underlying type interpreted.
    """
    for rule in parse_linkdef(text):
        if rule.kind in ("class", "struct") and rule.name in library.selected:
            target = library.aliases.get(rule.name)
            if target and target not in library.selected:
                library.selected.append(target)


#: Matches STL container instantiations declared in a header for pattern-based selection.
_STL_INST = re.compile(
    r"\b(?:std::)?(?P<kind>map|multimap|vector|list|deque|set|multiset|"
    r"unordered_map|unordered_multimap|unordered_set|unordered_multiset|"
    r"pair|tuple|bitset)\s*<"
)
#: Matches simple C++ ``typedef <target> <alias>;`` lines in headers.
_TYPEDEF_LINE = re.compile(r"^\s*typedef\s+(?P<target>[^;]+?)\s+(?P<alias>[A-Za-z_]\w*)\s*;", re.M)


def _qualified_target(name: str, target: str, classes: Sequence[str]) -> str:
    """Qualify an unqualified alias target with its namespace prefix when declared there."""
    prefix, sep, _ = name.rpartition("::")
    candidate = f"{prefix}::{target}"
    return candidate if sep and "::" not in target and candidate in classes else target


def _select_xml_alias_targets(library: Library, text: str) -> None:
    """Selecting a typedef via ``<class name="..."/>`` also selects its target class."""
    for name in xml_class_rules(text):
        target = library.aliases.get(name) if name in library.selected else None
        if target:
            qualified = _qualified_target(name, target, library.classes)
            if qualified not in library.selected:
                library.selected.append(qualified)


#: Single-element sequence containers whose optional second template parameter is an allocator.
_SEQ_CONTAINERS = frozenset({"vector", "list", "deque", "forward_list"})


def _normalised_stl(kind: str, args: str) -> str:
    """Normalise an STL instantiation as ROOT's ``TClassEdit`` normalises it."""
    if kind in _SEQ_CONTAINERS and "," in args:
        args = args.split(",", 1)[0]
    cleaned = re.sub(r"\bstd::", "", args)
    cleaned = re.sub(r"\s*,\s*", ",", cleaned).strip()
    cleaned = re.sub(r"\s*\*", "*", cleaned)
    return f"{kind}<{cleaned}>"


def _stl_matches_any(kind: str, args: str, patterns: list[str]) -> bool:
    tight = re.sub(r"\s+", "", args)
    compact = f"std::{kind}<{tight}>"
    candidates = (compact, compact.replace("std::string", "string"), compact.removeprefix("std::"))
    return any(fnmatch.fnmatchcase(c, pat) for c in candidates for pat in patterns)


def _template_arguments(text: str, start: int) -> str:
    """Find the closing angle of the outer type, including nested specialisations."""
    depth = 1
    for i in range(start, len(text)):
        char = text[i]
        if char in ";{}":
            break
        depth += (char == "<") - (char == ">")
        if not depth:
            return text[start:i]
    return ""


def _stl_in_file(path: Path, patterns: list[str]) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    found = []
    for hit in _STL_INST.finditer(text):
        args = _template_arguments(text, hit.end())
        if args and _stl_matches_any(hit["kind"], args, patterns):
            found.append(_normalised_stl(hit["kind"], args))
    return found


def _pattern_selection(
    files: Sequence[Path], selection: Path | None, declared: Declared, excluded: set[str]
) -> list[str]:
    """Match genreflex patterns against classes and STL instantiations in the headers."""
    if selection is None:
        return []
    text = selection.read_text(encoding="utf-8", errors="replace")
    patterns = [p.replace(" ", "") for p in xml_pattern_rules(text)]
    if not patterns:
        return []
    containers = _selected_stl(files, patterns, excluded)
    if not containers:
        # Header-only patterns use an empty selection to register the header at load time.
        return []
    # A manifest with concrete container names must include the other selections as well.
    aliases = _header_typedefs(files, declared.aliases)
    entries = _selected_candidates(text, declared, aliases, excluded)
    return [name for name, _ in entries] + containers


def _selected_stl(files: Sequence[Path], patterns: list[str], excluded: set[str]) -> list[str]:
    """Apply explicit exclusions after expanding container patterns in the headers."""
    omitted = {_compact_template(name.removeprefix("std::")) for name in excluded}
    containers = (name for path in files for name in _stl_in_file(path, patterns))
    return [name for name in containers if name not in omitted]


def _header_typedefs(files: Sequence[Path], aliases: dict[str, str]) -> dict[str, str]:
    """Map each alias in ``aliases`` to its C++ target spelling from ``files``."""
    raw_targets: dict[str, str] = {}
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in _TYPEDEF_LINE.finditer(text):
            raw_targets[match.group("alias")] = match.group("target").strip()
    resolved: dict[str, str] = {}
    for alias, target in aliases.items():
        prefix, sep, short = alias.rpartition("::")
        spelled = raw_targets.get(short)
        if spelled:
            resolved[alias] = f"{prefix}::{spelled}" if sep and "::" not in spelled else spelled
        else:
            resolved[alias] = target
    return resolved


def _space_template(name: str) -> str:
    """Format template commas with ``", "`` as clang/genreflex prints its display name."""
    return re.sub(r",\s*", ", ", name)


def _compact_template(name: str) -> str:
    """Format template commas without spaces as ROOT's normalised name spells them."""
    return re.sub(r",\s*", ",", name)


def _record_unique(
    out: list[tuple[str, str]],
    seen: set[str],
    excl: set[str],
    target: str,
    via_alias: str,
) -> None:
    key = _compact_template(target)
    if key not in excl and key not in seen:
        seen.add(key)
        out.append((target, via_alias))


def _selected_candidates(
    sel_text: str, found: Declared, cpp_aliases: dict[str, str], excluded: set[str]
) -> list[tuple[str, str]]:
    """Ordered ``(target, via_alias)`` pairs selected by ``sel_text``, deduplicated."""
    excl = {_compact_template(e) for e in excluded}
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in xml_rules(sel_text):
        _record_unique(out, seen, excl, cpp_aliases.get(raw, raw), "")
    for pat in xml_pattern_rules(sel_text):
        for alias, target in cpp_aliases.items():
            if fnmatch.fnmatchcase(alias, pat):
                _record_unique(out, seen, excl, target, alias)
        for cls in found.classes:
            if cls not in cpp_aliases and fnmatch.fnmatchcase(cls, pat):
                _record_unique(out, seen, excl, cls, "")
    return out


def _report_selected(
    selection: Path | None, files: Sequence[Path], found: Declared, excluded: set[str]
) -> None:
    """Print genreflex ``--verbose`` ``Selected class -> ...`` lines to stdout."""
    if selection is None:
        return
    sel_text = selection.read_text(encoding="utf-8", errors="replace")
    cpp_aliases = _header_typedefs(files, found.aliases)
    for target, alias in _selected_candidates(sel_text, found, cpp_aliases, excluded):
        shown, root_name = _space_template(target), _compact_template(target)
        if alias:
            sys.stdout.write(
                f"Selected class (through typedef/alias {alias}) -> {shown} for ROOT: {root_name}\n"
            )
        else:
            sys.stdout.write(f"Selected class -> {shown} for ROOT: {root_name}\n")


#: Matches ``#include <header>`` lines for STL container ordering under ``--debug``.
_STD_INCLUDE = re.compile(r"^\s*#\s*include\s*<([a-z_]+)>", re.M)
#: Built-in C++ scalar/string keywords allowed inside pure-STL autoparse exclusions.
_BUILTIN_ATOMS = frozenset(
    "bool char short int long float double void signed unsigned size_t string".split()
)
#: Extended STL container names including ``forward_list``.
_STL_CONTAINERS = STANDARD | frozenset({"forward_list"})


def _format_autoparse(spec: str) -> str:
    """Normalise an STL class name as ROOT's autoparse diagnostics spell it."""
    cleaned = re.sub(r"\bstd::", "", spec.strip())
    cleaned = re.sub(r"\s*,\s*", ",", cleaned)
    cleaned = re.sub(r"\s*<\s*", "<", cleaned)
    cleaned = re.sub(r"\s*>", ">", cleaned)
    while ">>" in cleaned:
        cleaned = cleaned.replace(">>", "> >")
    return cleaned


def _resolve_raw_typedefs(spec: str, typedefs: dict[str, str]) -> str:
    """Substitute header typedef names inside ``spec``."""
    return re.sub(r"\b([A-Za-z_]\w*)\b", lambda m: typedefs.get(m.group(1), m.group(1)), spec)


def _is_pure_stl(spec: str) -> bool:
    """Whether ``spec`` is a template instantiation built solely from STL and scalar types."""
    head, sep, _ = spec.partition("<")
    if not sep or head not in _STL_CONTAINERS:
        return False
    tokens = re.findall(r"[A-Za-z_]\w*", spec)
    return all(tok in _STL_CONTAINERS or tok in _BUILTIN_ATOMS for tok in tokens)


def _header_stl_context(files: Sequence[Path]) -> tuple[dict[str, int], dict[str, str], set[str]]:
    """Return ``(include_order, raw_typedefs, header_stl_types)`` extracted from ``files``."""
    order: dict[str, int] = {}
    typedefs: dict[str, str] = {}
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for hit in _STD_INCLUDE.finditer(text):
            order.setdefault(hit.group(1), len(order))
        for hit in _TYPEDEF_LINE.finditer(text):
            typedefs[hit.group("alias")] = hit.group("target").strip()
    in_header = {
        _format_autoparse(_resolve_raw_typedefs(val, typedefs)) for val in typedefs.values()
    }
    return order, typedefs, in_header


def _mention_order(selected_stl: list[str]) -> dict[str, int]:
    """Reverse-mention order matching Clang's template specialization list."""
    rank: dict[str, int] = {}
    selected_set = set(selected_stl)
    for item in reversed(selected_stl):
        rank.setdefault(item, len(rank))
        for candidate in selected_set:
            if candidate in item:
                rank.setdefault(candidate, len(rank))
    return rank


def _report_excluded_autoparse(selection: Path | None, files: Sequence[Path]) -> None:
    """Print genreflex ``--debug`` autoparse exclusion lines for pure-STL selected classes."""
    if selection is None:
        return
    sel_text = selection.read_text(encoding="utf-8", errors="replace")
    order, typedefs, in_header = _header_stl_context(files)
    stl_items = [
        norm
        for raw in xml_rules(sel_text)
        if _is_pure_stl(norm := _format_autoparse(_resolve_raw_typedefs(raw, typedefs)))
    ]
    ranks = _mention_order(stl_items)
    ordered = sorted(
        dict.fromkeys(stl_items),
        key=lambda item: (
            order.get(item.partition("<")[0], 999),
            0 if item in in_header else 1,
            ranks[item],
        ),
    )
    for item in ordered:
        sys.stdout.write(f"Info: Class {item} is not included in the set of autoparse keys.\n")


def _rootmap_already_covered(place: Path, library: Library) -> bool:
    """Whether existing ``.rootmap`` files in ``place`` already cover ``library``'s classes."""
    classes = reflex_rootmap_classes(library)
    if not classes:
        return False
    covered = {
        cls
        for path in place.glob("*.rootmap")
        for cls in re.findall(r"^\s*class\s+(.+?)\s*$", path.read_text(errors="replace"), re.M)
    }
    return all(cls in covered for cls in classes)


def _write_dictrflx_artifacts(
    library: Library, place: Path, rootmap: bool, rootmap_file: Path | None
) -> None:
    """Write ``<stem>.cxx`` streamer stubs and default ``<stem>.rootmap`` for ``*_dictrflx``."""
    stem = library.name.removeprefix("lib").removesuffix("_dictrflx")
    classes = library.selected or library.classes
    streamers = [
        f"void {cls}::Streamer(TBuffer &R__b) {{}}"
        for cls in classes
        if library.attributes.get(cls, {}).get("noStreamer", "").lower() != "true"
    ]
    (place / f"{stem}.cxx").write_text("\n".join(streamers) + "\n", encoding="utf-8")
    rmap_path = place / f"{stem}.rootmap"
    if (
        rootmap
        and rootmap_file is None
        and not rmap_path.exists()
        and not _rootmap_already_covered(place, library)
    ):
        write_reflex_rootmap(library, rmap_path)


def _emit_reflex_artifacts(
    library: Library, place: Path, rootmap: bool, rootmap_file: Path | None
) -> None:
    """Write genreflex's ``<stem>.cxx`` streamer stub and default ``<stem>.rootmap``."""
    if library.name.endswith("_dictrflx"):
        _write_dictrflx_artifacts(library, place, rootmap, rootmap_file)
    elif library.name.endswith("_rflx"):
        stem = library.name.removeprefix("lib")
        (place / f"{stem}.cxx").write_text(
            "// generated reflex dictionary stub\n", encoding="utf-8"
        )


def _append_unique_rules(library: Library, rules: list[dict[str, Any]]) -> None:
    """Append schema-evolution rules to ``library.rules`` without duplicates."""
    for rule in rules:
        if rule not in library.rules:
            library.rules.append(rule)


def _attach_rules(library: Library, linkdef: Path | None, selection: Path | None) -> None:
    """Attach LinkDef alias targets and LinkDef/XML schema-evolution rules to ``library``."""
    if linkdef is not None:
        text = linkdef.read_text(encoding="utf-8")
        _select_alias_targets(library, text)
        _append_unique_rules(library, rename_rules(text))
    if selection is not None:
        sel_text = selection.read_text(encoding="utf-8", errors="replace")
        _select_xml_alias_targets(library, sel_text)
        _append_unique_rules(library, xml_io_rules(sel_text))


def _write_dict_source(library: Library, files: Sequence[Path], target: Path) -> None:
    """Write rootcling's ``$clingAutoload$`` forward-declaration stub to ``target``."""
    header = files[0].name if files else ""
    classes = library.selected or library.classes
    lines = [
        f'class __attribute__((annotate("$clingAutoload${header}")))  {cls};' for cls in classes
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _write_dictionary_files(
    library: Library,
    place: Path,
    *,
    files: Sequence[Path] = (),
    genreflex: bool,
    rootmap: bool,
    rootmap_file: Path | None,
    dict_source: Path | None = None,
) -> Path:
    """Write ``.xrdlib`` plus any explicit or default genreflex ``.rootmap`` / ``.cxx``."""
    written = write(library, place)
    if rootmap_file is not None:
        write_rootmap(library, rootmap_file)
    if dict_source is not None:
        _write_dict_source(library, files, dict_source)
    if genreflex:
        _emit_reflex_artifacts(library, place, rootmap, rootmap_file)
    return written


def _finish_dictionary(
    library: Library,
    place: Path,
    *,
    files: Sequence[Path],
    found: Declared,
    linkdef: Path | None,
    selection: Path | None,
    rootmap: bool,
    rootmap_file: Path | None,
    dict_source: Path | None = None,
    verbose: bool = False,
    debug: bool = False,
) -> Path:
    """Attach selection metadata, write ``.xrdlib``, and optionally emit a ``.rootmap``."""
    attrs, excluded = selection_metadata(linkdef, selection)
    library.kind, library.rootmap = "dictionary", rootmap
    base_sel = [item for item in selected(linkdef, selection) if item not in excluded]
    matches = _pattern_selection(files, selection, found, excluded)
    library.selected = list(dict.fromkeys([*base_sel, *matches]))
    library.attributes = attrs
    _attach_rules(library, linkdef, selection)
    if verbose:
        _report_selected(selection, files, found, excluded)
    if debug:
        _report_excluded_autoparse(selection, files)
    return _write_dictionary_files(
        library,
        place,
        files=files,
        genreflex=selection is not None and linkdef is None,
        rootmap=rootmap,
        rootmap_file=rootmap_file,
        dict_source=dict_source,
    )


def _dictionary_warnings(
    files: Sequence[Path],
    asked: list[str],
    found: Declared,
    parsed: checks.Parsed,
    genreflex: bool,
) -> list[str]:
    warnings = _unused(asked, found) + checks.io_targets(parsed, found.members)
    return warnings + checks.private_nested(files, asked) if genreflex else warnings


def _resolve_selection(
    linkdef: Path | None, selection: Path | None
) -> tuple[Path | None, Path | None, bool]:
    """Promote an XML LinkDef argument to a genreflex selection file."""
    if selection is None and linkdef is not None and linkdef.suffix.lower() == ".xml":
        selection, linkdef = linkdef, None
    return linkdef, selection, selection is not None and linkdef is None


def build_dictionary(
    name: str,
    files: Sequence[Path],
    *,
    linkdef: Path | None = None,
    selection: Path | None = None,
    includes: Sequence[Path] = (),
    out: Path | None = None,
    rootmap: bool = True,
    rootmap_file: Path | None = None,
    dict_source: Path | None = None,
    libraries: Sequence[str] = (),
    strict: Strictness | None = None,
    verbose: bool = False,
    debug: bool = False,
) -> Path:
    """rootcling's (or genreflex's) dictionary of ``files`` as ``lib<name>.xrdlib``; its path.

    What the generator would refuse is refused first, as it refuses it (:mod:`.checks`);
    ``strict`` asks for what only a generator run by hand does."""
    strict = strict or Strictness()
    linkdef, selection, genreflex = _resolve_selection(linkdef, selection)
    _missing([*files, *(p for p in (linkdef, selection) if p is not None)],
             "genreflex" if genreflex else "rootcling")  # fmt: skip
    if strict.selection_required:
        checks.unselected(files, linkdef, selection)
    parsed = checks.before(files, linkdef, selection, genreflex)
    place, named = out or Path.cwd(), _library_name(name)
    inputs, existing = _added(place, named, files)
    library, found = _unit(named, inputs, includes)
    asked = requested(linkdef, selection)
    checks.deleters(found.deleters, asked)
    _warned(_dictionary_warnings(files, asked, found, parsed, genreflex), strict.fail_on_warnings)
    library.libraries = _joined(existing, libraries)
    return _finish_dictionary(
        library,
        place,
        files=inputs,
        found=found,
        linkdef=linkdef,
        selection=selection,
        rootmap=rootmap,
        rootmap_file=rootmap_file,
        dict_source=dict_source,
        verbose=verbose,
        debug=debug,
    )


@dataclass(frozen=True)
class Strictness:
    """What a generator run by hand checks that a build's dictionary step does not ask for."""

    #: rootcling's refusal of a dictionary with no LinkDef, selection or ``#pragma link``.
    selection_required: bool = False
    #: genreflex's ``--fail_on_warnings``.
    fail_on_warnings: bool = False


def _warned(warnings: list[str], fatal: bool) -> None:
    """The warnings said; under ``--fail_on_warnings``, the build stopped by them."""
    checks.said(warnings)
    if warnings and fatal:
        raise checks.GeneratorError(1)


def check_selection(
    files: Sequence[Path], *, linkdef: Path | None = None, selection: Path | None = None
) -> None:
    """genreflex's ``--selSyntaxOnly``: the selection parsed and what it says reported, with no
    dictionary written. genreflex refuses a duplicate rule only when it goes on to generate, so
    nothing is refused here."""
    tool = "genreflex" if selection is not None and linkdef is None else "rootcling"
    _missing([*files, *(each for each in (linkdef, selection) if each is not None)], tool)
    checks.before(files, linkdef, selection, tool == "genreflex", fatal_duplicates=False)


def build_library(
    name: str,
    files: Sequence[Path],
    *,
    includes: Sequence[Path] = (),
    out: Path | None = None,
    libraries: Sequence[str] = (),
) -> Path:
    """A library compiled from ``files``, as ``lib<name>.xrdlib``; its path.

    It carries no rootmap: as a library ROOT links without a dictionary, it is
    there once loaded, and found by no name before. Built where a library of
    that name is already - the dictionary CMake compiles with its sources - it
    adds the sources to it, keeping what it was.
    """
    _missing(files, "xrdroot build library")
    place, named = out or Path.cwd(), _library_name(name)
    inputs, existing = _added(place, named, files)
    library, _ = _unit(named, inputs, includes)
    if existing is not None:
        library.kind, library.rootmap = existing.kind, existing.rootmap
    else:
        library.rootmap = False
    library.libraries = _joined(existing, libraries)
    return write(library, place)


def _added(place: Path, name: str, files: Sequence[Path]) -> tuple[list[Path], Library | None]:
    """The files a library is built from: those of the library of that name already there,
    if one is, and ``files`` added to them."""
    existing = read(place / f"{name}{SUFFIX}")
    before = [Path(each) for each in existing.resolved(existing.sources)] if existing else []
    return list(dict.fromkeys([*before, *(each.resolve() for each in files)])), existing


def _joined(existing: Library | None, libraries: Sequence[str]) -> list[str]:
    """The libraries to load first: the existing library's, and those given."""
    return list(dict.fromkeys([*(existing.libraries if existing else []), *libraries]))


def _library_name(name: str) -> str:
    """``Foo`` as ``libFoo``, the file a linker makes of it; ``libFoo`` stays."""
    return name if name.startswith("lib") else f"lib{name}"


def _aclic_selected(raw_text: str, found: Declared) -> list[str]:
    """Classes ACLiC gives a dictionary to: macro-local classes plus ``#pragma link``."""
    stripped = re.sub(r"^\s*#\s*include\b.*$", "", raw_text, flags=re.M)
    own = declared_in(stripped).classes
    linked = linkdef_class_rules(raw_text)
    chosen = list(dict.fromkeys([*own, *linked]))
    return chosen if chosen and set(chosen) != set(found.classes) else []


def build_aclic(
    macro: Path,
    name: str,
    out: Path,
    defines: Path | None = None,
    includes: Sequence[Path] = (),
) -> Library:
    """ACLiC's library of ``macro``: its translation, as ``<out>/<name>.xrdlib``; what the
    translator refuses is raised as it refuses it. ``defines`` is a header of the
    ``#define`` s the compiler would have been given, read before the macro."""
    _missing([macro], "ACLiC")
    raw_text = macro.read_text(encoding="utf-8", errors="replace")
    text = raw_text
    if defines is not None:
        text = f'#include "{defines.resolve()}"\n#include "{macro.resolve()}"\n'
    made, found = translated_unit(text, str(macro), [macro.parent, *includes])
    own_selected = _aclic_selected(raw_text, found)
    inputs = [str(macro.resolve())]
    headers = _absolute(made.included)
    library = Library(
        name, "aclic", made.python, str(macro), dict(made.source_map), made.entry, made.unnamed,
        made.returns, sources=inputs, headers=headers, digest=digest(inputs + headers),
        translator=translator_version(),
        names=found.top, namespaces=found.namespaces, classes=found.classes, rootmap=False,
        enums=[note.as_stored() for note in found.enums],
        rules=_rules_declared([*inputs, *headers]),
        aliases=found.aliases, functions=made.functions, selected=own_selected,
        templates=found.templates, template_notes=_template_notes(made.notes),
    )  # fmt: skip
    write(library, out)
    return library
