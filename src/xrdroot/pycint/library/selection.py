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
from pathlib import Path

__all__ = ["requested", "patterned", "selected", "linkdef_rules", "xml_rules", "xml_attributes"]

#: ``#pragma link C++ class Foo+;``: the kind of thing selected and its name.
LINK = re.compile(
    r"^\s*#\s*pragma\s+link\s+C\+\+\s+(?:options\s*=\s*\S+\s+)?"
    r"(?P<kind>class|struct|union|namespace|enum|typedef)\s+(?P<name>[^;]+?)\s*;",
    re.M,
)

#: What a LinkDef rule may end with after the name: streamer and I/O options.
OPTIONS = "+-!"


def linkdef_rules(text: str) -> list[str]:
    """The types a LinkDef's ``#pragma link C++`` lines select, by name, options taken off."""
    return [found["name"].rstrip(OPTIONS).strip() for found in LINK.finditer(text)]


#: What genreflex leaves out of a selection file: comments, and ``<exclusion>`` sections.
IGNORED = re.compile(r"<!--.*?-->|<exclusion\b.*?</exclusion\s*>", re.S)

#: An element naming a type: ``<class name="std::vector<TH1F>" />``. genreflex reads the
#: file leniently - a name keeps its ``<`` and ``>`` unescaped - and so does this.
ELEMENT = re.compile(
    r"<(?P<tag>class|struct|union|namespace|enum|typedef)\b(?P<attributes>(?:\s+[\w:-]+\s*=\s*"
    r'(?:"[^"]*"|\'[^\']*\'))*)\s*/?>'
)

#: An element's ``name`` attribute.
NAME = re.compile(r"""\bname\s*=\s*(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)')""")


#: Any XML attribute key="value" pair on a genreflex selection element.
ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def xml_attributes(text: str) -> dict[str, dict[str, str]]:
    """Extra attributes (``id``, custom properties) on each genreflex ``<class>`` element."""
    found: dict[str, dict[str, str]] = {}
    for element in ELEMENT.finditer(IGNORED.sub("", text)):
        if element["tag"] not in ("class", "struct"):
            continue
        pairs = {m.group(1): (m.group(2) if m.group(2) is not None else m.group(3))
                 for m in ATTR.finditer(element["attributes"])}
        name = pairs.pop("name", None)
        if name and pairs:
            found[name] = pairs
    return found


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


def requested(linkdef: Path | None, selection: Path | None) -> list[str]:
    """Every type the LinkDef and the selection file ask for, in their order."""
    rules: list[str] = []
    if linkdef is not None:
        rules += linkdef_rules(linkdef.read_text(encoding="utf-8", errors="replace"))
    if selection is not None:
        rules += xml_rules(selection.read_text(encoding="utf-8", errors="replace"))
    return [rule for rule in rules if "*" not in rule]
