"""``TBufferXML`` and ``TXMLFile``: XML serialisation and XML-backed ROOT files.

ROOT writes objects to XML via ``TBufferXML::ConvertToXML`` / ``ConvertFromXML`` and stores
keyed collections of XML-encoded objects in ``TXMLFile``. Both sit cleanly on top of the same
JSON-compatible object graph that :mod:`.jsonbuffer` already extracts and rebuilds for ROOT
classes, standard containers and translated C++ structs.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .buffers import TBuffer
from .collections import TList
from .jsonbuffer import TBufferJSON
from .messages import message
from .objects import TNamed

__all__ = ["TBufferXML", "TXMLFile"]

#: The class of a directory in a file, by which its key is told from an object's.
DIRECTORY = "TDirectoryFile"


def _scalar_to_xml(value: Any, tag: str, attrib: dict[str, str]) -> ET.Element:
    """Encode a scalar JSON value (``None``, ``bool``, ``int``, ``float``, ``str``) to XML."""
    if value is None:
        attrib["type"] = "null"
        return ET.Element(tag, attrib)
    if isinstance(value, bool):
        kind, text = "bool", ("true" if value else "false")
    elif isinstance(value, int):
        kind, text = "int", str(value)
    elif isinstance(value, float):
        kind, text = "float", repr(value)
    else:
        kind, text = "str", str(value)
    attrib["type"] = kind
    elem = ET.Element(tag, attrib)
    elem.text = text
    return elem


def _json_to_xml(value: Any, tag: str = "Item", name: str | None = None) -> ET.Element:
    """Encode a JSON-shaped Python value into an :class:`xml.etree.ElementTree.Element`."""
    attrib: dict[str, str] = {"name": name} if name is not None else {}
    if isinstance(value, dict):
        return _dict_to_xml(value, tag, attrib)
    if isinstance(value, list):
        attrib["type"] = "list"
        elem = ET.Element(tag, attrib)
        for item in value:
            elem.append(_json_to_xml(item, "Entry"))
        return elem
    return _scalar_to_xml(value, tag, attrib)


def _dict_to_xml(mapping: dict[str, Any], tag: str, attrib: dict[str, str]) -> ET.Element:
    """Encode a mapping (typically a ROOT object record with ``_typename``) to XML."""
    typename = mapping.get("_typename")
    if isinstance(typename, str) and typename:
        attrib["class"] = typename
    attrib["type"] = "dict"
    elem = ET.Element(tag, attrib)
    for key, val in mapping.items():
        elem.append(_json_to_xml(val, "Member", name=str(key)))
    return elem


#: Scalar decoders indexed by XML ``type`` attribute.
_XML_SCALARS: dict[str, Any] = {
    "null": lambda _t: None,
    "bool": lambda t: t.lower() == "true",
    "int": int,
    "float": float,
}


def _xml_to_json(elem: ET.Element) -> Any:
    """Decode an element produced by :func:`_json_to_xml` back to a JSON-shaped value."""
    kind = elem.attrib.get("type", "str")
    if kind == "list":
        return [_xml_to_json(child) for child in elem]
    if kind == "dict":
        return {child.attrib.get("name", child.tag): _xml_to_json(child) for child in elem}
    decoder = _XML_SCALARS.get(kind)
    text = elem.text or ""
    return decoder(text) if decoder is not None else text


class TBufferXML(TBuffer):
    """``TBufferXML``: serialise and deserialise ROOT objects as XML documents."""

    CLASS_TITLE = "XML serialisation buffer"

    @staticmethod
    def ConvertToXML(
        obj: Any, GenericLayout: bool = False, UseNamespaces: bool = False
    ) -> str:
        """``ConvertToXML(obj)``: render ``obj`` as a ROOT XML document string."""
        del GenericLayout, UseNamespaces
        payload = json.loads(str(TBufferJSON.ConvertToJSON(obj)))
        root = ET.Element("root")
        root.append(_json_to_xml(payload, "Object"))
        ET.indent(root, space="  ")
        return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"

    @staticmethod
    def ToXML(obj: Any, GenericLayout: bool = False, UseNamespaces: bool = False) -> str:
        """``ToXML(obj)``: alias for :meth:`ConvertToXML`."""
        return TBufferXML.ConvertToXML(obj, GenericLayout, UseNamespaces)

    @staticmethod
    def ConvertFromXML(
        xml: Any, GenericLayout: bool = False, UseNamespaces: bool = False
    ) -> Any:
        """``ConvertFromXML(xml)``: rebuild an object from XML text."""
        del GenericLayout, UseNamespaces
        text = str(xml).strip()
        if not text:
            return None
        root = ET.fromstring(text)
        node = root.find("Object") if root.tag == "root" else root
        if node is None:
            return None
        decoded = _xml_to_json(node)
        if not isinstance(decoded, dict):
            return decoded
        return TBufferJSON.ConvertFromJSON(json.dumps(decoded))

    @staticmethod
    def ConvertFromXMLAny(xml: Any, cl: Any = None) -> Any:
        """``ConvertFromXMLAny(xml[, cl])``: rebuild any object from XML text."""
        del cl
        return TBufferXML.ConvertFromXML(xml)

    @staticmethod
    def FromXML(xml: Any) -> Any:
        """``FromXML(xml)``: alias for :meth:`ConvertFromXML`."""
        return TBufferXML.ConvertFromXML(xml)


class TXMLDirectory(TNamed):
    """What an XML file keeps its keys in: the file itself, and each directory in it.

    ROOT has no class of this name. Its directories in an XML file are the ``TDirectoryFile``
    they are in any other, whose keys are nodes within the directory's own ``<XmlKey>``.
    """

    def __init__(self, name: Any = "", title: Any = "") -> None:
        super().__init__(str(name), str(title))
        self._keys: dict[str, Any] = {}

    def ClassName(self) -> str:
        return DIRECTORY

    def mkdir(self, name: Any, title: Any = "", returnExistingDirectory: bool = False) -> Any:
        """``mkdir``: a directory below this one, and ``a/b`` makes both."""
        head, _slash, rest = str(name).strip("/").partition("/")
        found = self._keys.get(head)
        if found is None:
            found = self._keys[head] = TXMLDirectory(head, head if rest else str(title) or head)
        elif not rest and not returnExistingDirectory:
            message("Error", "TDirectoryFile::mkdir", "An object with name %s exists already", head)
            return None
        return found.mkdir(rest, title, returnExistingDirectory) if rest else found

    def GetDirectory(self, path: Any) -> Any:
        """``GetDirectory``: the directory of that path, or ``None`` where there is none."""
        found = self.Get(path)
        return found if isinstance(found, TXMLDirectory) else None

    def WriteObject(self, obj: Any, name: Any = "", option: Any = "") -> int:
        """``WriteObject(obj, name)``: store ``obj`` under ``name``."""
        del option
        key = str(name) or (obj.GetName() if hasattr(obj, "GetName") else type(obj).__name__)
        self._keys[key] = obj
        return 1

    def WriteObjectAny(self, obj: Any, classname: Any, name: Any = "") -> int:
        """``WriteObjectAny(obj, classname, name)``: store any object under ``name``."""
        del classname
        return self.WriteObject(obj, name)

    def Get(self, name: Any) -> Any:
        """``Get(name)``: return the object stored under ``name`` (or ``None``), a path of
        directories before it or not."""
        head, _slash, rest = str(name).split(";", 1)[0].strip("/").partition("/")
        found = self._keys.get(head)
        if not rest:
            return found
        return found.Get(rest) if isinstance(found, TXMLDirectory) else None

    def GetObject(self, name: Any, target: Any) -> Any:
        """``GetObject(name, ptr)``: fetch ``name`` and store it in ``target`` when a cell."""
        found = self.Get(name)
        if hasattr(target, "value"):
            target.value = found
        return found

    def GetListOfKeys(self) -> TList:
        """``GetListOfKeys()``: ``TList`` of ``TNamed`` descriptors for stored keys."""
        made = TList()
        for key_name, obj in self._keys.items():
            cname = obj.ClassName() if hasattr(obj, "ClassName") else type(obj).__name__
            made.Add(TNamed(key_name, str(cname)))
        return made

    def _fill(self, parent: ET.Element) -> None:
        """Each key written as an ``<XmlKey>`` within ``parent``, a directory's own within it."""
        for name, obj in self._keys.items():
            key = ET.SubElement(parent, "XmlKey", {"name": name, "cycle": "1"})
            if isinstance(obj, TXMLDirectory):
                key.set("title", obj.GetTitle())
                ET.SubElement(key, "Object", {"class": DIRECTORY})
                obj._fill(key)
                continue
            payload = json.loads(str(TBufferJSON.ConvertToJSON(obj)))
            key.append(_json_to_xml(payload, "Object"))

    def _read(self, parent: ET.Element) -> None:
        """The keys held within ``parent``, as :meth:`_fill` wrote them."""
        for key in parent.findall("XmlKey"):
            name, held = key.get("name", ""), key.find("Object")
            if not name or held is None:
                continue
            if held.get("class") == DIRECTORY:
                found = self._keys[name] = TXMLDirectory(name, key.get("title", name))
                found._read(key)
            else:
                text = json.dumps(_xml_to_json(held))
                self._keys[name] = TBufferJSON.ConvertFromJSON(text)


class TXMLFile(TXMLDirectory):
    """``TXMLFile``: a ROOT file storing named objects as an XML document on disk."""

    CLASS_TITLE = "ROOT file in XML format"

    def ClassName(self) -> str:
        return "TXMLFile"

    def __init__(
        self,
        filename: Any = "",
        option: Any = "READ",
        title: Any = "",
        compression: int = 1,
    ) -> None:
        super().__init__(str(filename), str(title))
        self._option = str(option).upper()
        self._compression = int(compression)
        self._layout = 2
        self._open_flag = False
        self._zombie = False
        self._open_file()

    def _open_file(self) -> None:
        """Load existing XML keys on READ/UPDATE, or prepare an empty file on RECREATE/NEW."""
        path = Path(self._name) if self._name else None
        if path is None:
            self._zombie = True
            return
        if self._option in ("RECREATE", "NEW", "CREATE"):
            self._open_flag = True
            return
        if not path.exists():
            self._zombie = True
            return
        self._read(ET.fromstring(path.read_text(encoding="utf-8")))
        self._open_flag = True

    @classmethod
    def Open(
        cls,
        filename: Any,
        option: Any = "READ",
        title: Any = "",
        compression: int = 1,
    ) -> TXMLFile:
        """``TXMLFile::Open``: open or create an XML-backed ROOT file."""
        return cls(filename, option, title, compression)

    def IsOpen(self) -> bool:
        return self._open_flag

    def IsZombie(self) -> bool:
        return self._zombie

    def GetXmlLayout(self) -> int:
        return self._layout

    def SetXmlLayout(self, layout: int) -> None:
        self._layout = int(layout)

    def cd(self, path: Any = "") -> bool:
        """``cd()``: report whether this XML file is open as the current directory."""
        del path
        return self._open_flag

    def Write(self, name: Any = "", option: int = 0, bufsize: int = 0) -> int:
        """``Write()``: flush all keyed objects to the XML file on disk."""
        del name, option, bufsize
        if not self._open_flag or self._option == "READ":
            return 0
        root = ET.Element("root", {"setup": f"{self._layout}x0"})
        self._fill(root)
        ET.indent(root, space="  ")
        text = '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"
        Path(self._name).write_text(text, encoding="utf-8")
        return len(text)

    def Close(self, option: Any = "") -> None:
        """``Close()``: flush pending writes and mark the file closed."""
        del option
        if self._open_flag and self._option != "READ":
            self.Write()
        self._open_flag = False

    def _destruct(self) -> None:
        """``delete file``: closed, and so written, as ROOT's destructor does."""
        self.Close()

    def __enter__(self) -> TXMLFile:
        return self

    def __exit__(self, *why: Any) -> None:
        self.Close()
