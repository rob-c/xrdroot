"""The XML documents ``TXMLEngine`` makes, reads and writes: elements, attributes, namespaces.

A node has a name, perhaps a namespace (a prefix and the reference it
stands for, declared on some node as ``xmlns:prefix="reference"``), its
attributes in the order they were given, perhaps text, and its children.
Written, a document is ``<?xml version="1.0"?>`` and its root, each child
two spaces further in, an element with only text on one line and one with
nothing in it closed at once (``<a x="1"/>``) - as ``TXMLEngine::SaveDoc``
lays one out. Read, a namespace declaration is the node's namespace, not
one of its attributes, and every prefixed node below it takes it.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any
from xml.dom import minidom
from xml.parsers.expat import ExpatError

__all__ = ["Node", "Namespace", "Document", "save", "to_string", "parse", "parse_string"]


class Namespace:
    """A prefix and the reference it stands for."""

    def __init__(self, name: str, reference: str) -> None:
        self.name, self.reference = name, reference


class Node:
    """An element: its name, namespace, attributes and children - or, by its ``kind``, the
    text (``"content"``) or a comment among an element's children, which its name then is."""

    def __init__(
        self,
        name: str,
        ns: Namespace | None = None,
        content: str | None = None,
        kind: str = "xml",
    ) -> None:
        self.name, self.ns = name, ns
        self.kind = kind
        self.attrs: list[tuple[str, str]] = []
        self.declared: list[Namespace] = []
        self.children: list[Node] = []
        self.parent: Node | None = None
        if content is not None:
            self.content = content

    @property
    def content(self) -> str | None:
        """Its text: the first of its children, when that one is text, as ``GetNodeContent``."""
        first = self.children[0] if self.children else None
        return first.name if first is not None and first.kind == "content" else None

    @content.setter
    def content(self, text: str) -> None:
        if self.content is not None:
            self.children[0].name = text
            return
        self.add(Node(text, kind="content"))
        self.children.insert(0, self.children.pop())

    def add(self, child: Node, after: Node | None = None) -> None:
        """``child`` among this node's children: after ``after``, or at the end - moved there,
        if it was one of them already, as ``AddChildAfter`` relinks it."""
        if child in self.children:
            self.children.remove(child)
        child.parent = self
        at = self.children.index(after) + 1 if after in self.children else len(self.children)
        self.children.insert(at, child)

    def following(self) -> Node | None:
        """The next of its parent's children, or ``None``."""
        siblings = self.parent.children if self.parent is not None else []
        at = next((i for i, one in enumerate(siblings) if one is self), len(siblings))
        return siblings[at + 1] if at + 1 < len(siblings) else None

    def tag(self) -> str:
        """Its name as written: prefixed by its namespace - unless it declares it itself."""
        own = self.ns is None or any(ns is self.ns for ns in self.declared)
        return self.name if own else f"{self.ns.name}:{self.name}"  # type: ignore[union-attr]


class Document:
    """A document: its version and its root element."""

    def __init__(self, version: str = "1.0") -> None:
        self.version = version
        self.root: Node | None = None


def _opening(node: Node) -> str:
    """An element's name, the namespaces it declares and its attributes, as its tag says them."""
    attrs = [f' xmlns:{ns.name}="{ns.reference}"' for ns in node.declared]
    attrs += [f' {name}="{value}"' for name, value in node.attrs]
    return f"{node.tag()}{''.join(attrs)}"


def _element(node: Node, depth: int) -> list[str]:
    """The lines of an element: text alone in it on the element's own line, and among other
    children on one of its own."""
    pad, text = "  " * depth, node.content
    if not node.children:
        return [f"{pad}<{_opening(node)}/>"]
    if len(node.children) == 1 and text is not None:
        return [f"{pad}<{_opening(node)}>{text}</{node.tag()}>"]
    inside = [line for child in node.children for line in _written(child, depth + 1)]
    return [f"{pad}<{_opening(node)}>", *inside, f"{pad}</{node.tag()}>"]


def _written(node: Node, depth: int) -> list[str]:
    """The lines of a node: an element's, a text's or a comment's."""
    if node.kind == "xml":
        return _element(node, depth)
    said = node.name if node.kind == "content" else f"<!--{node.name}-->"
    return ["  " * depth + said]


def to_string(document: Document, layout: int = 1) -> str:
    """Format ``document`` as an XML string laid out like ``TXMLEngine::SaveDoc``: a line a
    node, or everything on one line for a ``layout`` of 0."""
    lines = [f'<?xml version="{document.version}"?>']
    lines += _written(document.root, 0) if document.root is not None else []
    return "".join(line.lstrip() for line in lines) if not layout else "\n".join(lines) + "\n"


def save(document: Document, path: Any, layout: int = 1) -> None:
    """``SaveDoc``: the document written as ``TXMLEngine`` lays one out."""
    Path(path).write_text(to_string(document, layout))


def _declared(element: Any) -> list[Namespace]:
    """The namespaces an element declares, ``xmlns:prefix="reference"``."""
    return [Namespace(name[6:], value) for name, value in element.attributes.items()
            if name.startswith("xmlns:")]  # fmt: skip


def _namespace(tag: str, declared: list[Namespace], scope: dict[str, Namespace]) -> Any:
    """The namespace of an element: its prefix's, or - with none - the one it declares."""
    prefix = tag.rpartition(":")[0]
    if prefix:
        return scope.get(prefix)
    return declared[0] if declared else None


#: External SYSTEM entity declarations inside a ``<!DOCTYPE ... [ ... ]>`` subset.
_ENTITY_DECL = re.compile(r'<!ENTITY\s+(\w+)\s+SYSTEM\s+"([^"]+)"\s*>')
_DOCTYPE_BLOCK = re.compile(r"<!DOCTYPE\b[^>]*\[(.*?)\]\s*>", re.S)
#: Marks where an entity's expansion ends. ``TXMLEngine`` adds the text that follows a
#: substitution as a content node whatever it holds - ``main.xml``'s last node is the newline
#: after ``&child4;`` - while the indentation before an element is skipped; the mark says which
#: text node is which once the expansion has been parsed.
_ENTITY_REST = "\ue000"


#: A reference to a declared entity, ``&name;``.
_ENTITY_REF = re.compile(r"&(\w+);")


class _Blocked(Exception):
    """An entity's file the parser will not read, ``TXMLEngine``'s ``-15``: a path that is
    absolute or leads up out of the document's directory."""

    def __init__(self, line: int) -> None:
        super().__init__(line)
        self.line = line


def _below(rel: str) -> str | None:
    """The path an entity's file is read from, or ``None`` for one ``VerifyFilePath`` blocks.

    ROOT lets a document include only what lies at or below the directory it is read in, so a
    written path is normalised as ``std::filesystem::proximate`` normalises it and then refused
    if it is absolute or begins with ``..``: ``../include.xml`` is out, ``dir/../include.xml``
    is not.
    """
    normal = os.path.normpath(rel)
    parts = Path(normal).parts
    return None if Path(normal).is_absolute() or (parts and parts[0] == "..") else normal


def _expand_entities(text: str, base_dir: Path) -> str:
    """Resolve local ``<!ENTITY name SYSTEM "path">`` declarations against ``base_dir``.

    A refused path raises :class:`_Blocked` with the line the reference is on, which is where
    ``DisplayError`` says so; the ``<!DOCTYPE`` subset is dropped afterwards, so the lines
    counted are the ones of the document as it was written.
    """
    files: dict[str, str | None] = {}
    for block in _DOCTYPE_BLOCK.finditer(text):
        for name, rel in _ENTITY_DECL.findall(block.group(1)):
            files[name] = _below(rel)

    def expanded(found: re.Match[str]) -> str:
        if found.group(1) not in files:
            return found.group(0)
        rel = files[found.group(1)]
        if rel is None:
            raise _Blocked(text.count("\n", 0, found.start()) + 1)
        target = base_dir / rel
        if not target.exists():
            return found.group(0)
        # Only the file's root element joins the document: ROOT inserts the children of the
        # document it parses, so whatever the file keeps outside that element - its last
        # newline - is no content node of the node the reference stands in.
        return target.read_text(encoding="utf-8").strip() + _ENTITY_REST

    return _DOCTYPE_BLOCK.sub("", _ENTITY_REF.sub(expanded, text))


def _says_blocked(line: int, method: str = "ParseString") -> None:
    """What ``DisplayError`` says for a blocked entity: the line its reference is on."""
    print(f"Error in <TXMLEngine::{method}>: Block access to external XML file at line {line}",
          file=sys.stderr)  # fmt: skip


def _kept_text(data: str) -> str | None:
    """The text one of an element's text nodes keeps: what was written, or ``None`` for the
    indentation between elements, which ``TXMLEngine``'s parser skips. Text that followed an
    entity is kept as it is, whitespace and all, since ROOT adds it as a content node."""
    if _ENTITY_REST in data:
        return data.replace(_ENTITY_REST, "") or None
    return data.lstrip() if data.strip() else None


def _node(element: Any, scope: dict[str, Namespace]) -> Node:
    """One element read, with namespaces plus child text/comment nodes preserved."""
    declared = _declared(element)
    scope = {**scope, **{ns.name: ns for ns in declared}}
    node = Node(element.tagName.rpartition(":")[2], _namespace(element.tagName, declared, scope))
    node.declared = declared
    node.attrs = [(k, v) for k, v in element.attributes.items() if not k.startswith("xmlns:")]
    for child in element.childNodes:
        if child.nodeType == child.ELEMENT_NODE:
            node.add(_node(child, scope))
        elif child.nodeType == child.TEXT_NODE and (text := _kept_text(child.data)) is not None:
            node.add(Node(text, kind="content"))
        elif child.nodeType == child.COMMENT_NODE:
            node.add(Node(child.data, kind="comment"))
    return node


def parse_string(
    text: str, base_dir: Path | None = None, method: str = "ParseString"
) -> Document | None:
    """Parse XML text (with optional local ``SYSTEM`` entities) into a :class:`Document`.

    ``method`` is which of the engine's methods is reading, which is the name a refused entity is
    reported under: ``ParseString`` for text, ``ParseFile`` for a document read from a file.
    """
    try:
        expanded = _expand_entities(str(text), base_dir or Path.cwd())
    except _Blocked as blocked:
        _says_blocked(blocked.line, method)
        return None
    try:
        read = minidom.parseString(expanded)
    except ExpatError:
        return None
    document = Document(read.version or "1.0")
    document.root = _node(read.documentElement, {}) if read.documentElement else None
    return document


def parse(path: Any) -> Document | None:
    """``ParseFile``: the document in ``path``, or ``None`` for one that is not there or not XML."""
    target = Path(path)
    if not target.exists():
        return None
    text = target.read_text(encoding="utf-8", errors="replace")
    return parse_string(text, target.parent, "ParseFile")
