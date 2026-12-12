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

import re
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
    """An element: its name, namespace, attributes, text and children."""

    def __init__(
        self,
        name: str,
        ns: Namespace | None = None,
        content: str | None = None,
        kind: str = "xml",
    ) -> None:
        self.name, self.ns, self.content = name, ns, content
        self.kind = kind
        self.attrs: list[tuple[str, str]] = []
        self.declared: list[Namespace] = []
        self.children: list[Node] = []
        self.parent: Node | None = None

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


def _written(node: Node, depth: int) -> list[str]:
    pad = "  " * depth
    attrs = [f' xmlns:{ns.name}="{ns.reference}"' for ns in node.declared]
    attrs += [f' {name}="{value}"' for name, value in node.attrs]
    head = f"{pad}<{node.tag()}{''.join(attrs)}"
    if not node.children:
        text = node.content
        return [f"{head}/>" if text is None else f"{head}>{text}</{node.tag()}>"]
    lines = [f"{head}>"]
    for child in node.children:
        lines += _written(child, depth + 1)
    return [*lines, f"{pad}</{node.tag()}>"]


def to_string(document: Document) -> str:
    """Format ``document`` as an XML string laid out like ``TXMLEngine::SaveDoc``."""
    lines = [f'<?xml version="{document.version}"?>']
    lines += _written(document.root, 0) if document.root is not None else []
    return "\n".join(lines) + "\n"


def save(document: Document, path: Any) -> None:
    """``SaveDoc``: the document written as ``TXMLEngine`` lays one out."""
    Path(path).write_text(to_string(document))


def _declared(element: Any) -> list[Namespace]:
    """The namespaces an element declares, ``xmlns:prefix="reference"``."""
    return [Namespace(name[6:], value) for name, value in element.attributes.items()
            if name.startswith("xmlns:")]  # fmt: skip


def _text(element: Any) -> str | None:
    """An element's own text, the blanks between its children left out; ``None`` for none."""
    texts = [c.data for c in element.childNodes if c.nodeType == c.TEXT_NODE and c.data.strip()]
    return "".join(texts) if texts else None


def _namespace(tag: str, declared: list[Namespace], scope: dict[str, Namespace]) -> Any:
    """The namespace of an element: its prefix's, or - with none - the one it declares."""
    prefix = tag.rpartition(":")[0]
    if prefix:
        return scope.get(prefix)
    return declared[0] if declared else None


#: External SYSTEM entity declarations inside a ``<!DOCTYPE ... [ ... ]>`` subset.
_ENTITY_DECL = re.compile(r'<!ENTITY\s+(\w+)\s+SYSTEM\s+"([^"]+)"\s*>')
_DOCTYPE_BLOCK = re.compile(r"<!DOCTYPE\b[^>]*\[(.*?)\]\s*>", re.S)


def _expand_entities(text: str, base_dir: Path) -> str:
    """Resolve local ``<!ENTITY name SYSTEM "path">`` declarations against ``base_dir``."""
    entities: dict[str, str] = {}
    for block in _DOCTYPE_BLOCK.finditer(text):
        for name, rel in _ENTITY_DECL.findall(block.group(1)):
            target = base_dir / rel
            if target.exists():
                entities[name] = target.read_text(encoding="utf-8")
    cleaned = _DOCTYPE_BLOCK.sub("", text)
    for name, body in entities.items():
        cleaned = cleaned.replace(f"&{name};", body)
    return cleaned


def _node(element: Any, scope: dict[str, Namespace]) -> Node:
    """One element read, with namespaces plus child text/comment nodes preserved."""
    declared = _declared(element)
    scope = {**scope, **{ns.name: ns for ns in declared}}
    node = Node(element.tagName.rpartition(":")[2], _namespace(element.tagName, declared, scope))
    node.declared = declared
    node.attrs = [(k, v) for k, v in element.attributes.items() if not k.startswith("xmlns:")]
    node.content = _text(element)
    for child in element.childNodes:
        if child.nodeType == child.ELEMENT_NODE:
            node.add(_node(child, scope))
        elif child.nodeType == child.TEXT_NODE and child.data.strip():
            node.add(Node(child.data.strip(), kind="content"))
        elif child.nodeType == child.COMMENT_NODE:
            node.add(Node(child.data.strip(), kind="comment"))
    return node


def parse_string(text: str, base_dir: Path | None = None) -> Document | None:
    """Parse XML text (with optional local ``SYSTEM`` entities) into a :class:`Document`."""
    expanded = _expand_entities(str(text), base_dir or Path.cwd())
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
    return parse_string(target.read_text(encoding="utf-8", errors="replace"), target.parent)
