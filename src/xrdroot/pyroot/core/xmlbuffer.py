"""``TBufferXML`` and ``TXMLFile``: XML serialisation and XML-backed ROOT files.

ROOT writes objects to XML via ``TBufferXML::ConvertToXML`` / ``ConvertFromXML`` and stores
keyed collections of XML-encoded objects in ``TXMLFile``. Both sit cleanly on top of the same
JSON-compatible object graph that :mod:`.jsonbuffer` already extracts and rebuilds for ROOT
classes, standard containers and translated C++ structs.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .buffers import TBuffer
from .collections import TList
from .directories import forget_file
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


@dataclass(frozen=True)
class _Written:
    """How ROOT writes one class in its specialised layout: the version stamped on the class's
    element, the members its own streamer writes, and the bases it writes first."""

    version: int
    members: tuple[tuple[str, str], ...]
    bases: tuple[tuple[str, int, tuple[tuple[str, str], ...]], ...] = ()


#: The type name ROOT's ``%e`` writes, by the C++ type of the member that holds one.
_FLOATS = frozenset({"Float_t", "Double_t", "Float16_t", "Double32_t"})
#: ``TPolyMarker3D``'s own members, which its hand-written streamer writes after its bases.
_POINTS = (("fN", "Int_t"), ("fP", "Float_t*"), ("fOption", "TString"))
#: The ``TObject`` every class has, written as a node of its own - attributes and no version -
#: when it is not the class's first base, as ``TPolyMarker3D`` shows.
_TOBJECT = ("TObject", 0, (("fUniqueID", "UInt_t"), ("fBits", "UInt_t")))


#: The classes this writes the way ``TBufferXML`` does: ``<Object class=…>`` around one element
#: per class, a base in an element of its own with the version its streamer info carries, and
#: each member as ``v``, as ``str`` for a ``TString`` or as the ``<Array>`` a pointer to basic
#: types is written as. A class absent from here - one whose layout has not been checked
#: against ROOT's own output - goes out as the JSON-shaped document below instead.
LAYOUTS: dict[str, _Written] = {
    "TPolyMarker3D": _Written(
        3,
        (*_POINTS, ("fName", "TString")),
        (
            _TOBJECT,
            ("TAttMarker", 3, (("fMarkerColor", "Short_t"), ("fMarkerStyle", "Short_t"),
                               ("fMarkerSize", "Float_t"))),
        ),
    ),
}


def _written_value(value: Any, ctype: str) -> str:
    """One member's value as ROOT prints it: a float as ``%e``, a number as its digits."""
    if ctype in _FLOATS:
        return f"{float(value or 0.0):.6e}"
    return str(int(value or 0))


def _written_member(name: str, ctype: str, value: Any) -> ET.Element:
    """One member as ROOT writes it: ``<fN v="10"/>``, ``<fName str="x"/>``, or the ``<Array>``
    of typed elements a pointer to basic types is written as."""
    if ctype == "TString":
        return ET.Element(name, {"str": "" if value is None else str(value)})
    if ctype.endswith("*"):
        member = ET.Element(name)
        array = ET.SubElement(member, "Array")
        for one in value or ():
            ET.SubElement(array, ctype[:-1], {"v": _written_value(one, ctype[:-1])})
        return member
    return ET.Element(name, {"v": _written_value(value, ctype)})


def _written_object(obj: Any) -> ET.Element | None:
    """``obj`` as ROOT's specialised layout writes it, or ``None`` for a class this has no
    checked layout for."""
    payload = json.loads(str(TBufferJSON.ConvertToJSON(obj)))
    if not isinstance(payload, dict):
        return None
    classname = str(payload.get("_typename", ""))
    written = LAYOUTS.get(classname)
    if written is None:
        return None
    top = ET.Element("Object", {"class": classname})
    element = ET.SubElement(top, classname, {"version": str(written.version)})
    for base, version, members in written.bases:
        if version:
            ET.SubElement(element, base, {"version": str(version)}).extend(
                _written_member(name, ctype, payload.get(name)) for name, ctype in members)
        else:
            ET.SubElement(element, base, {name: _written_value(payload.get(name), ctype)
                                          for name, ctype in members})
    element.extend(_written_member(name, ctype, payload.get(name))
                   for name, ctype in written.members)
    return top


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


def _is_object_node(node: ET.Element) -> bool:
    """Is ``node`` an object written in ROOT's specialised layout, ``<Object class=…>`` with the
    classes and members below it - rather than the JSON-shaped document this also reads?"""
    return (node.tag == "Object" and "class" in node.attrib
            and not any(child.tag == "Member" for child in node))


def _number(text: str) -> Any:
    """A member's ``v`` attribute as the number it is: a whole one as an ``int``, else a float."""
    try:
        return int(text)
    except ValueError:
        return float(text)


def _read_object(node: ET.Element) -> dict[str, Any]:
    """The flat member record ROOT's specialised layout holds: each class element's members
    merged into the object's, a base's included, since that is the shape a class's record is."""
    flat: dict[str, Any] = {"_typename": node.attrib.get("class", "")}
    for child in node:
        _read_child(flat, child)
    return flat


def _read_child(flat: dict[str, Any], child: ET.Element) -> None:
    """One element of a class element: a member - ``v``, ``str`` or an ``<Array>`` - or a base,
    whose own members join the object's."""
    if "v" in child.attrib:
        flat[child.tag] = _number(child.attrib["v"])
    elif "str" in child.attrib:
        flat[child.tag] = child.attrib["str"]
    elif len(child) and child[0].tag == "Array":
        flat[child.tag] = [_number(one.attrib.get("v", "0")) for one in child[0]]
    else:
        for name, text in child.attrib.items():
            if name != "version":
                flat[name] = _number(text)
        for inside in child:
            _read_child(flat, inside)


class TBufferXML(TBuffer):
    """``TBufferXML``: serialise and deserialise ROOT objects as XML documents."""

    CLASS_TITLE = "XML serialisation buffer"

    @staticmethod
    def ConvertToXML(
        obj: Any, GenericLayout: bool = False, UseNamespaces: bool = False
    ) -> str:
        """``ConvertToXML(obj)``: render ``obj`` as a ROOT XML document string."""
        del GenericLayout, UseNamespaces
        written = _written_object(obj)
        if written is not None:
            ET.indent(written, space="  ")
            return ET.tostring(written, encoding="unicode").replace(" />", "/>") + "\n"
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
        decoded = _read_object(node) if _is_object_node(node) else _xml_to_json(node)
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

    def WriteTObject(self, obj: Any, name: Any = None, option: Any = "", bufsize: int = 0) -> int:
        """``WriteTObject(obj, name)``: store ``obj`` under ``name``, as ``WriteObject`` does -
        what ``TObject::Write`` reaches for once an XML file is the current directory."""
        del bufsize
        return self.WriteObject(obj, obj.GetName() if name is None else name, option)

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

    def GetList(self) -> TList:
        """``GetList()``: the objects kept here, as a list to walk."""
        made = TList()
        for obj in self._keys.values():
            made.Add(obj)
        return made

    def Append(self, obj: Any, replace: bool = False) -> None:
        """``Append(obj)``: keep ``obj`` under its own name, as ``gDirectory`` does when a
        histogram is made in it - refusing, as ROOT does, a second object of that name."""
        name = obj.GetName() if hasattr(obj, "GetName") else type(obj).__name__
        if name in self._keys and not replace:
            message(
                "Error", "TDirectoryFile::Append", "An object with name %s exists already", name
            )
            return
        self._keys[name] = obj

    def Remove(self, obj: Any) -> Any:
        """``Remove(obj)``: drop ``obj`` from the objects kept here, which a histogram asks
        for when it is destroyed."""
        for name, held in list(self._keys.items()):
            if held is obj:
                del self._keys[name]
        return obj

    def FindObject(self, name: Any) -> Any:
        """``FindObject(name)``: the object kept under ``name``, or ``None``."""
        return self.Get(name)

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

    def GetFile(self) -> Any:
        """``GetFile``: the file this directory is in, which an XML file is itself."""
        return self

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
        forget_file(self)  # a closed file is no longer ``gFile``, as ROOT leaves it null

    def _destruct(self) -> None:
        """``delete file``: closed, and so written, as ROOT's destructor does."""
        self.Close()

    def __enter__(self) -> TXMLFile:
        return self

    def __exit__(self, *why: Any) -> None:
        self.Close()
