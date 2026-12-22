"""ROOT's remaining core plumbing: the small utilities real, the interfaces recorded.

``TBase64``, ``TMD5``, ``TArrayL64``, ``TPoint``, ``TRefCnt``, ``TRegexp`` and ``TColorNumber``
are implemented for what they do. The rest - ``TVirtual*`` interfaces, handlers, iterators and
imp classes - are recorded: an interface has no behaviour of its own, and a handler exists to be
registered with something that dispatches events this kit does not run.
"""

from __future__ import annotations

from typing import Any

from .strings import TString

#: Every ROOT name this module answers for - every one but ``TApplication``, which is a
#: real class the interpreter's runtime owns and this list's stub would shadow.
NAMES = (
"TApplicationImp", "TArrayL64", "TAttBBox", "TAttBBox2D", "TAttPad", "TBase64",
"TBrowserImp", "TBtInnerNode", "TBtItem", "TBtLeafNode", "TBtNode", "TBtree", "TBtreeIter",
"TBuffer3D", "TBuffer3DCutTube", "TBuffer3DSphere", "TBuffer3DTube", "TBuffer3DTubeSeg",
"TBuffer3DTypes", "TCanvasImp", "TClassGenerator", "TClassRef",
"TClassStreamer", "TColorNumber", "TContextMenuImp", "TControlBarImp",
"TDictionary", "TExMap", "TExMapIter", "TExceptionHandler",
"TFileHandler", "TFileInfoMeta", "TFileMergeInfo", "TFunction",
"TGLManager", "TGLPaintDevice", "TGlobalMappedFunction", "TGuiFactory",
"TInspectorImp", "TIsAProxy", "TListOfDataMembers",
"TListOfEnumsWithLockIter", "TListOfFunctionTemplates",
"TListOfFunctionsIter", "TLockGuard", "TMD5", "TMacOSXSystem", "TMemberInspector",
"TMemberStreamer", "TMessageHandler", "TNotifyLinkBase",
"TObjOptLink", "TObjectRefSpy", "TObjectSpy", "TObjectTable", "TOptionListItem",
"TOrdCollectionIter", "TPickerStackGuard", "TPoint", "TProcessEventTimer",
"TQClass", "TQCommand", "TQConnection", "TQObject", "TQUndoManager", "TRealData",
"TRedirectOutputGuard", "TRefArrayIter", "TRefCnt", "TRefTable", "TRegexp", "TRemoteObject",
"TRootIOCtor", "TSignalHandler", "TStdExceptionHandler", "TStorage",
"TStreamerArtificial", "TStringLong", "TStringToken", "TSysEvtHandler", "TTime", "TToggle",
"TToggleGroup", "TUnixSystem", "TVersionCheck",
"TVirtualArray", "TVirtualGLManip", "TVirtualGLPainter", "TVirtualIsAProxy",
"TVirtualMapFile", "TVirtualMonitoringReader", "TVirtualMonitoringWriter", "TVirtualMutex",
"TVirtualObject", "TVirtualPad", "TVirtualPadEditor", "TVirtualPadPainter", "TVirtualPerfStats",
"TVirtualQConnection", "TVirtualRefProxy", "TVirtualTableInterface", "TVirtualViewer3D",
"UserGroup_t", "WindowAttributes_t",
)

__all__ = list(NAMES)


class TClassRef:
    """Resolve a class by name again when a file or dictionary supplies its definition."""

    def __init__(self, name: Any = "") -> None:
        self._name = str(name.GetName() if hasattr(name, "GetName") else name)

    def GetName(self) -> str:
        return self._name

    def GetClass(self) -> Any:
        from .reflection import FILE_INFOS, TClass

        found = TClass.GetClass(self._name)
        if found is None or not (found.IsLoaded() or self._name in FILE_INFOS):
            return None
        return found

    def __getattr__(self, name: str) -> Any:
        """A translated arrow follows the current dictionary, even after a reload."""
        if name.startswith("_"):
            raise AttributeError(name)
        found = self.GetClass()
        if found is None:
            raise AttributeError(name)
        return getattr(found, name)


class Recorded:
    """What an interface, a handler or an iterator answers here: the names a macro sets."""

    ClassName = "Recorded"

    def __init__(self, *given: Any, **named: Any) -> None:
        #: What the constructor was handed, and the name and title ROOT's ``TNamed`` keeps.
        self._given, self._named = given, named
        self._name, self._title = "", ""

    def SetName(self, name: str) -> None:
        """Set the object's name."""
        self._name = str(name)
        return None

    def GetName(self) -> str:
        """The name last set."""
        return self._name

    def SetTitle(self, title: str) -> None:
        """Set the object's title."""
        self._title = str(title)
        return None

    def GetTitle(self) -> str:
        """The title last set."""
        return self._title

    def SetNameTitle(self, name: str, title: str) -> None:
        """Set both at once, as ROOT's ``TNamed::SetNameTitle`` does."""
        self._name, self._title = str(name), str(title)
        return None

    def Add(self, *given: Any) -> None:
        """Add something: recorded by the caller keeping it, which nothing here needs."""
        return None

    def Remove(self, *given: Any) -> None:
        """Remove something."""
        return None

    def Clear(self, *given: Any) -> None:
        """Forget what was added."""
        return None

    def Print(self, *given: Any) -> None:
        """Print: ROOT would list the object's state, which is only what was set."""
        return None

    def ls(self, *given: Any) -> None:
        """ROOT's terse listing, which prints a name and a title."""
        return None

    def Delete(self, *given: Any) -> None:
        """Delete what the object holds."""
        return None


def _recorded(name: str) -> type[Recorded]:
    """The recorded class for one ROOT interface, handler or iterator name."""
    return type(name, (Recorded,), {"ClassName": name})


class TBase64:
    """ROOT's base64 coder: the encoding a ``TMessage``'s text and a ``TObjString`` use."""

    ClassName = "TBase64"

    @staticmethod
    def Encode(text: Any) -> TString:
        """The base64 of ``text``, as ``TBase64::Encode`` gives it."""
        import base64

        return TString(base64.b64encode(str(text).encode()).decode())

    @staticmethod
    def Decode(text: Any) -> TString:
        """The text a base64 string carries."""
        import base64

        return TString(base64.b64decode(str(text).encode()).decode())

class TMD5:
    """ROOT's MD5 digest, over the bytes a file or a string was given as."""

    ClassName = "TMD5"

    def __init__(self, text: str = "") -> None:
        #: The digest of the text, as hex, and its length in bytes.
        self._text = text

    def AsString(self) -> str:
        """The digest as ROOT prints it: 32 hex digits."""
        import hashlib

        return hashlib.md5(self._text.encode(), usedforsecurity=False).hexdigest()

    def GetDigest(self) -> bytes:
        """The 16 digest bytes."""
        import hashlib

        return hashlib.md5(self._text.encode(), usedforsecurity=False).digest()

    def Update(self, text: str) -> None:
        """Add text to what is digested."""
        self._text += text

class TArrayL64:
    """ROOT's ``TArrayL64``: a fixed-length array of 64-bit integers, indexed from zero."""

    ClassName = "TArrayL64"

    def __init__(self, size: int = 0, values: Any = None) -> None:
        #: The elements, zero-filled to the size asked for.
        self._values = [int(v) for v in values] if values is not None else [0] * int(size)

    def GetSize(self) -> int:
        """How many elements the array holds."""
        return len(self._values)

    def __getitem__(self, index: int) -> int:
        return self._values[index]

    def __setitem__(self, index: int, value: int) -> None:
        self._values[index] = int(value)

    def GetArray(self) -> list[int]:
        """Every element, as a Python list."""
        return list(self._values)

    def Set(self, size: int) -> None:
        """Resize, keeping what fits and zero-filling the rest."""
        self._values = (self._values + [0] * int(size))[: int(size)]

class TPoint:
    """ROOT's ``TPoint``: two integers, the position of a drawable on a pad."""

    ClassName = "TPoint"

    def __init__(self, x: int = 0, y: int = 0) -> None:
        #: The pair, as ROOT's ``fX`` and ``fY`` keep them.
        self.fX, self.fY = int(x), int(y)

    def GetX(self) -> int:
        """The horizontal coordinate."""
        return self.fX

    def GetY(self) -> int:
        """The vertical coordinate."""
        return self.fY

class TRefCnt:
    """ROOT's reference count, which says whether an object may be deleted."""

    ClassName = "TRefCnt"

    def __init__(self, count: int = 0) -> None:
        #: The count itself.
        self._count = int(count)

    def Add(self, how: int = 1) -> None:
        """Add to the count."""
        self._count += int(how)

    def Remove(self, how: int = 1) -> None:
        """Take away from the count."""
        self._count -= int(how)

    def References(self) -> int:
        """The count."""
        return self._count

class TRegexp:
    """ROOT's regular expression, which is a compiled pattern and a match test."""

    ClassName = "TRegexp"

    def __init__(self, pattern: str = "", glob: bool = False) -> None:
        #: The compiled pattern; ROOT's glob form is a shell-style pattern instead.
        import fnmatch
        import re

        self._pattern = pattern
        self._match = ((lambda text: fnmatch.fnmatch(text, pattern))
                       if glob else re.compile(pattern).search)

    def Match(self, text: str) -> bool:
        """Whether ``text`` matches, as ``TRegexp::Match`` answers."""
        return bool(self._match(text))

    def Status(self) -> int:
        """0 when the pattern compiled - it had to, to get this far."""
        return 0

class TColorNumber:
    """ROOT's colour index: a number that a pad resolves to a colour."""

    ClassName = "TColorNumber"

    def __init__(self, number: int = 0) -> None:
        #: The index into ROOT's colour table.
        self._number = int(number)

    def GetNumber(self) -> int:
        """The index."""
        return self._number

    def operator(self) -> int:
        """The index as an integer, as ROOT's implicit conversion gives it."""
        return self._number

for _name in NAMES:
    if _name not in globals():
        globals()[_name] = _recorded(_name)
del _name
