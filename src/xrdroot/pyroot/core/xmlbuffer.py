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
from .objects import TNamed

__all__ = ["TBufferXML", "TXMLFile"]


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


class TXMLFile(TNamed):
    """``TXMLFile``: a ROOT file storing named objects as an XML document on disk."""

    CLASS_TITLE = "ROOT file in XML format"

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
        self._keys: dict[str, Any] = {}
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
        self._load_disk(path)
        self._open_flag = True

    def _load_disk(self, path: Path) -> None:
        """Parse every keyed ``<XmlKey>`` entry from ``path``."""
        root = ET.fromstring(path.read_text(encoding="utf-8"))
        for key_elem in root.findall("XmlKey"):
            key_name = key_elem.attrib.get("name", "")
            obj_elem = key_elem.find("Object")
            if key_name and obj_elem is not None:
                self._keys[key_name] = TBufferJSON.ConvertFromJSON(
                    json.dumps(_xml_to_json(obj_elem))
                )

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
        """``Get(name)``: return the object stored under ``name`` (or ``None``)."""
        key = str(name).split(";", 1)[0]
        return self._keys.get(key)

    def GetObject(self, name: Any, target: Any) -> Any:
        """``GetObject(name, ptr)``: fetch ``name`` and store it in ``target`` when a cell."""
        found = self.Get(name)
        if hasattr(target, "value"):
            target.value = found
        return found

    def cd(self, path: Any = "") -> bool:
        """``cd()``: report whether this XML file is open as the current directory."""
        del path
        return self._open_flag

    def GetListOfKeys(self) -> TList:
        """``GetListOfKeys()``: ``TList`` of ``TNamed`` descriptors for stored keys."""
        made = TList()
        for key_name, obj in self._keys.items():
            cname = obj.ClassName() if hasattr(obj, "ClassName") else type(obj).__name__
            made.Add(TNamed(key_name, str(cname)))
        return made

    def Write(self, name: Any = "", option: int = 0, bufsize: int = 0) -> int:
        """``Write()``: flush all keyed objects to the XML file on disk."""
        del name, option, bufsize
        if not self._open_flag or self._option == "READ":
            return 0
        root = ET.Element("root", {"setup": f"{self._layout}x0"})
        for key_name, obj in self._keys.items():
            key_elem = ET.SubElement(root, "XmlKey", {"name": key_name, "cycle": "1"})
            payload = json.loads(str(TBufferJSON.ConvertToJSON(obj)))
            key_elem.append(_json_to_xml(payload, "Object"))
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

    _destruct = Close

    def __enter__(self) -> TXMLFile:
        return self

    def __exit__(self, *why: Any) -> None:
        self.Close()
