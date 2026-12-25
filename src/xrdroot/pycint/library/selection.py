"""What a dictionary is asked to select: a LinkDef's ``#pragma link`` lines, a genreflex XML.

rootcling reads ``#pragma link C++ class Foo+;`` and genreflex ``<class
name="Foo"/>``; each names a class, struct, namespace, enum or typedef the
headers must declare. A rule naming nothing declared is not fatal to ROOT:
rootcling and genreflex both say ``Warning: Unused class rule: Foo`` and
build the dictionary anyway, so that is what is said here. Functions and
globals are not checked, as neither tool checks them; nor are patterns, the
standard library's classes, or ROOT's own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = [
    "LinkDefRule",
    "parse_linkdef",
    "parse_selection_xml",
    "selection_metadata",
    "requested",
    "patterned",
    "selected",
    "linkdef_rules",
    "linkdef_class_rules",
    "xml_rules",
    "xml_class_rules",
    "xml_pattern_rules",
    "xml_io_rules",
    "xml_attributes",
]

#: ``#pragma link C++ class Foo+;``: the kind of thing selected and its name.
LINK = re.compile(
    r"^\s*#\s*pragma\s+link\s+C\+\+\s+(?:options\s*=\s*\S+\s+)?"
    r"(?P<kind>class|struct|union|namespace|enum|typedef)\s+(?P<name>[^;]+?)\s*;",
    re.M,
)

#: Full ``#pragma link`` matcher covering ``C++`` and ``off`` rules, options, and directives.
_FULL_LINK = re.compile(
    r"^\s*#\s*pragma\s+link\s+(?P<action>C\+\+|off)\s+"
    r"(?:options\s*=\s*(?P<opts>\S+)\s+)?"
    r"(?P<body>[^;]*?)\s*;",
    re.M,
)

#: ``version(N)`` inside a ``#pragma link C++ options=version(N)`` clause.
_VERSION_OPT = re.compile(r"version\(\s*(-?\d+)\s*\)")

#: What a LinkDef rule may end with after the name: streamer and I/O options.
OPTIONS = "+-!"

#: Single-keyword LinkDef directives that carry no symbol name.
_FLAG_DIRECTIVES = frozenset({"nestedclasses", "nestedtypedefs", "all"})


@dataclass(frozen=True)
class LinkDefRule:
    """One parsed ``#pragma link`` directive from a ROOT ``LinkDef.h`` file."""

    kind: str
    name: str = ""
    streamer_v3: bool = False
    no_streamer: bool = False
    no_input_operator: bool = False
    version: int | None = None
    off: bool = False
    ntuple_streamer: str = ""


def _streamer_mode(opts: str | None) -> str:
    mode = re.search(r"rntupleStreamerMode\((true|false)\)", opts or "")
    return mode[1] if mode else ""


def _parse_link_body(action: str, opts: str | None, body: str) -> LinkDefRule | None:
    """Turn one matched ``#pragma link`` body into a :class:`LinkDefRule`."""
    tokens = body.strip().split(None, 1)
    if not tokens:
        return None
    kind = tokens[0]
    rest = tokens[1].strip() if len(tokens) > 1 else ""
    off = action == "off"
    ver_match = _VERSION_OPT.search(opts) if opts else None
    version = int(ver_match.group(1)) if ver_match else None
    if kind in _FLAG_DIRECTIVES and not rest:
        return LinkDefRule(kind=kind, off=off, version=version)
    raw = rest.strip('"').strip("'") if kind == "defined_in" else rest
    tail = raw[len(raw.rstrip(OPTIONS)) :]
    clean = raw.rstrip(OPTIONS).strip()
    return LinkDefRule(
        kind=kind,
        ntuple_streamer=_streamer_mode(opts),
        name=clean,
        streamer_v3="+" in tail,
        no_streamer="-" in tail,
        no_input_operator="!" in tail,
        version=version,
        off=off,
    )


def parse_linkdef(text: str) -> list[LinkDefRule]:
    """Parse every ``#pragma link`` directive in ``text`` (classes, functions, globals, options)."""
    rules: list[LinkDefRule] = []
    for match in _FULL_LINK.finditer(text):
        parsed = _parse_link_body(match.group("action"), match.group("opts"), match.group("body"))
        if parsed is not None:
            rules.append(parsed)
    return rules


def linkdef_rules(text: str) -> list[str]:
    """The types a LinkDef's ``#pragma link C++`` lines select, by name, options taken off."""
    return [found["name"].rstrip(OPTIONS).strip() for found in LINK.finditer(text)]


def linkdef_class_rules(text: str) -> list[str]:
    """The classes a LinkDef's ``#pragma link C++`` lines select, by name, options taken off.

    ``TClass`` answers for a class and for nothing else, so a namespace, enum or typedef rule
    is left out; so is a name carrying ``*``, which is a wildcard rootcling expands over the
    classes it compiled and no class list here can spell. ACLiC reads ``#pragma link`` from the
    macro it compiles - ROOT's own ``crtdbg.C`` asks for its class that way - and that pragma is
    what makes the class one the library dictionaries.
    """
    return [
        found["name"].rstrip(OPTIONS).strip()
        for found in LINK.finditer(text)
        if found["kind"] in ("class", "struct") and "*" not in found["name"]
    ]


#: What genreflex leaves out of a selection file: comments, and ``<exclusion>`` sections.
IGNORED = re.compile(r"<!--.*?-->|<exclusion\b.*?</exclusion\s*>", re.S)

#: An element naming a type: ``<class name="std::vector<TH1F>" />``. genreflex reads the
#: file leniently - a name keeps its ``<`` and ``>`` unescaped - and so does this.
ELEMENT = re.compile(
    r"<(?P<tag>class|struct|union|namespace|enum|typedef)\b(?P<attributes>(?:\s+[\w:-]+\s*=\s*"
    r'(?:"[^"]*"|\'[^\']*\'))*)\s*/?>'
)

#: Broader genreflex element matcher including ``<function>``, ``<variable>``, ``<field>``
#: and ``<member>``.
_GENREFLEX_TAG = re.compile(
    r"<(?P<tag>class|struct|union|namespace|enum|typedef|function|variable|field|member)\b"
    r'(?P<attributes>(?:\s+[\w:-]+\s*=\s*(?:"[^"]*"|\'[^\']*\'))*)\s*/?>'
)

#: ``<exclusion>...</exclusion>`` block in a genreflex ``selection.xml`` file.
_EXCLUSION_BLOCK = re.compile(r"<exclusion\b[^>]*>(.*?)</exclusion\s*>", re.S)

#: ``<class ...>...</class>`` body matcher for nested ``<field ...>`` metadata elements.
_CLASS_BLOCK = re.compile(
    r"<(?P<tag>class|struct)\b(?P<attributes>(?:\s+[\w:-]+\s*=\s*"
    r'(?:"[^"]*"|\'[^\']*\'))*)\s*>(?P<body>.*?)</(?P=tag)\s*>',
    re.S,
)

#: Nested ``<field ...>`` or ``<member ...>`` inside a genreflex ``<class>`` block.
_FIELD_TAG = re.compile(
    r"<(?:field|member)\b(?P<attributes>(?:\s+[\w:-]+\s*=\s*"
    r'(?:"[^"]*"|\'[^\']*\'))*)\s*/?>'
)

#: An element's ``name`` attribute.
NAME = re.compile(r"""\bname\s*=\s*(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)')""")


#: Any XML attribute key="value" pair on a genreflex selection element.
ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def _attrs_dict(raw: str) -> dict[str, str]:
    """Extract all XML ``key="value"`` pairs from an element attribute string."""
    return {
        m.group(1): (m.group(2) if m.group(2) is not None else m.group(3))
        for m in ATTR.finditer(raw)
    }


def _collect_genreflex_tags(chunk: str) -> list[dict[str, Any]]:
    """Collect every genreflex selection tag and its parsed attributes from ``chunk``."""
    entries: list[dict[str, Any]] = []
    for match in _GENREFLEX_TAG.finditer(chunk):
        attrs = _attrs_dict(match.group("attributes"))
        entries.append({"tag": match.group("tag"), "attributes": attrs})
    return entries


def _is_transient_member(entry: dict[str, Any]) -> bool:
    """Whether a parsed genreflex ``<field>``/``<member>`` entry marks its member transient."""
    if entry["tag"] not in ("field", "member"):
        return False
    attrs = entry["attributes"]
    if "name" not in attrs:
        return False
    return bool(
        attrs.get("transient", "").lower() == "true"
        or attrs.get("persistent", "").lower() == "false"
    )


def parse_selection_xml(text: str) -> dict[str, Any]:
    """Parse a genreflex ``selection.xml`` into ``selected``, ``excluded``, and ``transient``."""
    no_comments = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    excluded: list[dict[str, Any]] = []
    for block in _EXCLUSION_BLOCK.finditer(no_comments):
        excluded.extend(_collect_genreflex_tags(block.group(1)))
    included_chunk = _EXCLUSION_BLOCK.sub("", no_comments)
    selected_entries = _collect_genreflex_tags(included_chunk)
    transient = [
        entry["attributes"]["name"] for entry in selected_entries if _is_transient_member(entry)
    ]
    return {"selected": selected_entries, "excluded": excluded, "transient": transient}


def xml_attributes(text: str) -> dict[str, dict[str, str]]:
    """Extra attributes (``id``, custom properties) on each genreflex ``<class>`` element."""
    found: dict[str, dict[str, str]] = {}
    for element in ELEMENT.finditer(IGNORED.sub("", text)):
        if element["tag"] not in ("class", "struct"):
            continue
        pairs = {
            m.group(1): (m.group(2) if m.group(2) is not None else m.group(3))
            for m in ATTR.finditer(element["attributes"])
        }
        name = pairs.pop("name", None)
        if name and pairs:
            found[name] = pairs
    return found


def xml_field_attributes(text: str) -> dict[str, dict[str, str]]:
    """Nested ``<field name="..." ...>`` attributes inside genreflex ``<class>`` blocks."""
    found: dict[str, dict[str, str]] = {}
    cleaned = IGNORED.sub("", text)
    for block in _CLASS_BLOCK.finditer(cleaned):
        cls_attrs = _attrs_dict(block.group("attributes"))
        cls_name = cls_attrs.get("name")
        if not cls_name:
            continue
        for field_match in _FIELD_TAG.finditer(block.group("body")):
            f_attrs = _attrs_dict(field_match.group("attributes"))
            field_name = f_attrs.pop("name", None)
            if field_name and f_attrs:
                found[f"__member__:{cls_name}:{field_name}"] = f_attrs
    return found


def _xml_rootmap_meta(text: str) -> dict[str, dict[str, str]]:
    """Extract ``rootmap="false"`` exclusions and ``pattern`` selectors from selection XML."""
    no_rm: list[str] = []
    patterns: list[str] = []
    for element in ELEMENT.finditer(IGNORED.sub("", text)):
        pairs = _attrs_dict(element.group("attributes"))
        spec = pairs.get("name") or pairs.get("pattern") or ""
        if not spec:
            continue
        patterns.append(spec)
        if pairs.get("rootmap", "").lower() == "false":
            no_rm.append(spec)
    if not no_rm:
        return {}
    return {
        "__no_rootmap__": {"rules": "\n".join(no_rm)},
        "__patterns__": {"rules": "\n".join(patterns)},
    }


def xml_pattern_rules(text: str) -> list[str]:
    """The ``pattern="..."`` selectors in a genreflex XML file outside ``<exclusion>``."""
    patterns: list[str] = []
    for element in ELEMENT.finditer(IGNORED.sub("", text)):
        if element["tag"] not in ("class", "struct"):
            continue
        pat = _attrs_dict(element["attributes"]).get("pattern")
        if pat:
            patterns.append(pat)
    return patterns


#: ``<ioread ...>...</ioread>`` or ``<read ...>...</read>`` schema-evolution rule block.
_IOREAD_BLOCK = re.compile(
    r"<(?P<tag>ioread|read)\b(?P<attributes>(?:\s+[\w:-]+\s*=\s*"
    r'(?:"[^"]*"|\'[^\']*\'))*)\s*>(?P<body>.*?)</(?P=tag)\s*>',
    re.S,
)

#: Optional ``<![CDATA[...]]>`` wrapper inside an ``<ioread>`` body.
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)


def _unescape_io_code(raw: str) -> str:
    """Strip ``<![CDATA[...]]>`` and unescape XML-escaped quotes and newlines in rule code."""
    text = _CDATA.sub(r"\1", raw).strip()
    return text.replace('\\"', '"').replace("\\\\n", "\\n")


def xml_io_rules(text: str) -> list[dict[str, str]]:
    """Schema-evolution ``<ioread>`` / ``<read>`` rules declared in a genreflex XML file."""
    found: list[dict[str, str]] = []
    for match in _IOREAD_BLOCK.finditer(IGNORED.sub("", text)):
        attrs = _attrs_dict(match.group("attributes"))
        if not (attrs.get("sourceClass") and attrs.get("targetClass")):
            continue
        code = _unescape_io_code(match.group("body"))
        if code:
            attrs["code"] = code
        found.append(attrs)
    return found


def xml_class_rules(text: str) -> list[str]:
    """The ``<class>`` / ``<struct>`` names selected in a genreflex XML file."""
    names: list[str] = []
    for element in ELEMENT.finditer(IGNORED.sub("", text)):
        if element["tag"] not in ("class", "struct"):
            continue
        found = NAME.search(element["attributes"])
        if found is not None:
            names.append(found["double"] if found["double"] is not None else found["single"])
    return names


def xml_rules(text: str) -> list[str]:
    """The types a genreflex selection file selects by ``name``, outside ``<exclusion>``."""
    names: list[str] = []
    for element in ELEMENT.finditer(IGNORED.sub("", text)):
        found = NAME.search(element["attributes"])
        if found is not None:
            names.append(found["double"] if found["double"] is not None else found["single"])
    return names


#: A genreflex element's ``pattern`` attribute, ``pattern="myTyped*"``, which selects whatever
#: of the headers matches it rather than the one name the attribute a list can be read from is.
PATTERN = re.compile(r"""\bpattern\s*=\s*["']""")


def patterned(linkdef: Path | None, selection: Path | None) -> bool:
    """Does the selection name classes by pattern, so that what it selects is not its list?

    A LinkDef's ``#pragma link C++ class geo::*;`` and a genreflex element's
    ``pattern="secondOrderType*"`` select every class the headers declare that matches, so a
    dictionary built from one describes more than the names such a file can be read for.
    """
    if linkdef is not None and any("*" in rule for rule in linkdef_rules(
            linkdef.read_text(encoding="utf-8", errors="replace"))):  # fmt: skip
        return True
    if selection is not None:
        text = selection.read_text(encoding="utf-8", errors="replace")
        return PATTERN.search(IGNORED.sub("", text)) is not None
    return False


def selected(linkdef: Path | None, selection: Path | None) -> list[str]:
    """The classes a selection gives a dictionary to, by name.

    None where it names them by pattern, because then it selects whatever of the headers
    matches and every class the dictionary was built from has one.
    """
    return [] if patterned(linkdef, selection) else requested(linkdef, selection)


def _rule_meta(rule: LinkDefRule) -> dict[str, str]:
    """Convert a parsed :class:`LinkDefRule`'s flags into a property dictionary."""
    flags = (
        ("streamer_v3", "true" if rule.streamer_v3 else ""),
        ("rntupleStreamerMode", rule.ntuple_streamer),
        ("noStreamer", "true" if rule.no_streamer else ""),
        ("noInputOperator", "true" if rule.no_input_operator else ""),
        ("ClassVersion", "" if rule.version is None else str(rule.version)),
    )
    return {key: val for key, val in flags if val}


def _linkdef_attributes(text: str) -> tuple[dict[str, dict[str, str]], set[str]]:
    """Extract per-class metadata attributes and excluded class names from a LinkDef."""
    attrs: dict[str, dict[str, str]] = {}
    excluded: set[str] = set()
    for rule in parse_linkdef(text):
        if rule.kind not in ("class", "struct") or not rule.name:
            continue
        if rule.off:
            excluded.add(rule.name)
        elif "*" not in rule.name:
            meta = _rule_meta(rule)
            if meta:
                attrs.setdefault(rule.name, {}).update(meta)
    return attrs, excluded


def _merge_selection_xml(text: str, attrs: dict[str, dict[str, str]], excluded: set[str]) -> None:
    """Merge class, field, rootmap, exclusion, and transient metadata from selection XML."""
    for mapping_src in (xml_attributes(text), xml_field_attributes(text), _xml_rootmap_meta(text)):
        for key, mapping in mapping_src.items():
            attrs.setdefault(key, {}).update(mapping)
    parsed = parse_selection_xml(text)
    excluded.update(
        name for entry in parsed["excluded"] if (name := entry["attributes"].get("name"))
    )
    if parsed["transient"]:
        attrs.setdefault("__transient__", {})["fields"] = ",".join(parsed["transient"])


def selection_metadata(
    linkdef: Path | None, selection: Path | None
) -> tuple[dict[str, dict[str, str]], set[str]]:
    """Collect per-class dictionary attributes and explicitly excluded class names."""
    attrs: dict[str, dict[str, str]] = {}
    excluded: set[str] = set()
    if linkdef is not None:
        ld_attrs, ld_excl = _linkdef_attributes(
            linkdef.read_text(encoding="utf-8", errors="replace")
        )
        attrs.update(ld_attrs)
        excluded.update(ld_excl)
    if selection is not None:
        _merge_selection_xml(
            selection.read_text(encoding="utf-8", errors="replace"), attrs, excluded
        )
    return attrs, excluded


def requested(linkdef: Path | None, selection: Path | None) -> list[str]:
    """Every type the LinkDef and the selection file ask for, in their order."""
    rules: list[str] = []
    if linkdef is not None:
        rules += linkdef_rules(linkdef.read_text(encoding="utf-8", errors="replace"))
    if selection is not None:
        rules += xml_rules(selection.read_text(encoding="utf-8", errors="replace"))
    return [rule for rule in rules if "*" not in rule]
