"""``TObject``'s bookkeeping, in ``core`` so every layer can answer as ROOT does.

ROOT's ``TObject`` is the root of every class, and most of what it declares is bookkeeping
rather than physics: the class's name and version, a stored drawing option, a distance to a
pad pixel, the no-ops that stand where a GUI would open. A class below ``pyroot`` - RooStats'
``TSPlot`` is one - has to answer those too and may not import ``pyroot`` for them, so they
live here, and ``pyroot``'s own ``TObject`` derives from this.
"""

from __future__ import annotations

import typing as _typing
from typing import Any

from .errors import UnsupportedFeatureError

__all__ = ["BITS", "RootClass", "TObjectBase", "as_proxy"]

#: The packages whose classes stand in for ROOT's own, which a program's are not.
HERE = ("xrdroot", "pyroofit")

#: ``TObject::EStatusBits``: the bits every object carries. A macro writes them as
#: ``TObject::kZombie``, and a dictionary lists them among the class's own members.
BITS = {
    "kCanDelete": 1 << 0,
    "kMustCleanup": 1 << 3,
    "kIsReferenced": 1 << 4,
    "kHasUUID": 1 << 5,
    "kCannotPick": 1 << 6,
    "kNoContextMenu": 1 << 8,
    "kInvalidObject": 1 << 13,
    "kIsOnHeap": 0x01000000,
    "kNotDeleted": 0x02000000,
    "kZombie": 0x04000000,
    "kInconsistent": 0x08000000,
}


def as_proxy(value: Any) -> str | None:
    """How PyROOT shows ``value``, a class standing in for one of ROOT's or an object of one:
    by its C++ name in ``cppyy.gbl``. ``None`` for a class a program derives in Python, which
    cppyy leaves Python to show."""
    made = value if isinstance(value, type) else type(value)
    if made.__module__.partition(".")[0] not in HERE:
        return None
    name = next(one.__name__ for one in made.__mro__ if not one.__name__.startswith("_"))
    if made is value:
        return f"<class cppyy.gbl.{name} at {id(value):#x}>"
    return f"<cppyy.gbl.{name} object at {id(value):#x}>"


class RootClass(type):
    """The class of ROOT's classes, which shows them as PyROOT does."""

    def __repr__(cls) -> str:
        return as_proxy(cls) or super().__repr__()


class TObjectBase(metaclass=RootClass):
    """The half of ``TObject`` that needs nothing above it: identity, options and no-ops."""

    #: What ``ClassDef`` says of the class, which is a ``TObject``'s title.
    CLASS_TITLE = "Basic ROOT object"

    def __init__(self, *_: Any) -> None:
        """Nothing to set: every answer below is a default until something replaces it."""

    def ClassName(self) -> str:
        """ROOT's ``ClassName``: the name a macro sees, and what ``Class()`` reports."""
        return type(self).__name__

    def Class_Name(self) -> str:
        """``Class_Name``: the name the class was compiled with."""
        return self.ClassName()

    @staticmethod
    def Class_Version() -> int:
        """``Class_Version``: the class's streamer version, one for a class never changed."""
        return 1

    def InheritsFrom(self, other: Any) -> bool:
        """Whether this object is one of ``other``'s, as ROOT's class hierarchy asks."""
        return str(other) in (self.ClassName(), "TObject")

    def Hash(self) -> int:
        """``Hash``: ROOT's hash of the object's name, which ``CheckedHash`` verifies."""
        name = getattr(self, "GetName", None)
        return hash(str(name()) if name is not None else self.ClassName())

    def CheckedHash(self) -> int:
        """``CheckedHash``: the hash, with ROOT's consistency check - there is none to make."""
        return self.Hash()

    def HasInconsistentHash(self) -> bool:
        return False

    def DeclFileName(self) -> str:
        """The header the class was declared in, which a translation does not have."""
        return ""

    def ImplFileName(self) -> str:
        return ""

    def DeclFileLine(self) -> int:
        return 0

    def ImplFileLine(self) -> int:
        return 0

    def Dictionary(self) -> Any:
        """``Dictionary``: the class description ``Class()`` already gives."""
        return getattr(self, "Class", lambda: None)()

    def GetOption(self) -> str:
        """``GetOption``: the drawing option last set, which a pad reads."""
        return str(getattr(self, "_drawn_option", ""))

    def SetOption(self, option: str) -> None:
        self._drawn_option = str(option)

    def GetDrawOption(self) -> str:
        """``GetDrawOption``: the option a ``Draw`` used, which is this object's own."""
        return self.GetOption()

    def SetDrawOption(self, option: str) -> None:
        self._drawn_option = str(option)

    def GetDtorOnly(self) -> bool:
        """Whether only the destructor runs on delete, which a Python object need not track."""
        return bool(getattr(self, "_dtor_only", False))

    def SetDtorOnly(self, only: Any) -> None:
        self._dtor_only = bool(only)

    def DistancetoPrimitive(self, x: int, y: int) -> int:
        """``DistancetoPrimitive``: how far a pad pixel is from the object - far, by default."""
        return 9999

    def Browse(self, browser: Any = None) -> None:
        """``Browse``: ROOT opens a browser window on the object; there is no window."""

    def Inspect(self) -> None:
        """``Inspect``: ROOT's object inspector, which needs its GUI."""

    def DrawClass(self) -> None:
        """``DrawClass``: ROOT draws the class's description on a pad, which a canvas cannot."""

    def UseCurrentStyle(self) -> None:
        """``UseCurrentStyle``: adopt ``gStyle``, which the drawing code reads as it goes."""

    def Execute(self, *_: Any) -> None:
        """``Execute``: ROOT runs the event loop for a pad object."""

    def ExecuteEvent(self, *_: Any) -> None:
        """``ExecuteEvent``: ROOT handles a mouse or keyboard event on the object."""

    def Notify(self, *_: Any) -> Any:
        """``Notify``: ROOT tells a cleaned-up object about a deletion; nothing is cleaned."""

    def MayNotUse(self, method: str = "") -> None:
        """``MayNotUse``: ROOT's note that a name is not this class's."""

    def Obsolete(self, method: str = "") -> None:
        """``Obsolete``: ROOT's note that a method is obsolete."""

    def ShowMembers(self, *_: Any) -> None:
        """``ShowMembers``: a dictionary walks the members; a Python object has ``__dict__``."""

    def StreamerNVirtual(self, *_: Any) -> None:
        """``StreamerNVirtual``: the streamer of a class with no virtual base of its own."""

    def Clear(self, *_: Any) -> None:
        """``Clear``: empty the object's contents, which for a plain object is nothing."""

    def HandleTimer(self, *_: Any) -> bool:
        """``HandleTimer``: whether a timer was handled, which no object here is waiting on."""
        return False

    def IsDestructed(self) -> bool:
        return False

    def IsOnHeap(self) -> bool:
        """Every object here lives in Python's heap."""
        return True

    def IsSortable(self) -> bool:
        """``IsSortable``: whether collections may order objects of this class."""
        return False

    def Read(self, *_: Any) -> int:
        """``Read``: read the object from a buffer, which a class's own streamer does."""
        return 0

    def Fatal(self, method: str, fmt: str, *args: Any) -> _typing.NoReturn:
        """``Fatal``: ROOT's last message, after which the macro stops.

        ROOT aborts the process here; the refusal says what stopped and where, because killing
        a reader's process is not this kit's to do.
        """
        raise UnsupportedFeatureError(
            f"{self.ClassName()}::{method} is fatal in ROOT: {fmt % args if args else fmt}; "
            f"it stops the macro there rather than aborting the process"
        )

    def AbstractMethod(self, method: str) -> _typing.NoReturn:
        """``AbstractMethod``: ROOT's complaint about a call of a method a class must override."""
        raise UnsupportedFeatureError(
            f"{self.ClassName()}::{method} is abstract in ROOT and has to be overridden; this "
            f"class answers the virtual functions a macro calls and not this one"
        )

    def SysError(self, method: str, fmt: str, *args: Any) -> None:
        """``SysError``: ROOT's message about the system, which is a refusal here."""
        raise UnsupportedFeatureError(
            f"{self.ClassName()}::{method} reports a system error in ROOT: "
            f"{fmt % args if args else fmt}"
        )
