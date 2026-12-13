"""``TMapFile``: objects shared between processes through a file they all map into memory.

A producer makes the file, fills its histograms and calls ``Update``; a consumer in another
process opens the same file and has a copy of each as it stood at the last update, for as
long as it cares to look. ``hprod.C`` and ``hcons.C`` are the pair of ROOT's tutorials.

The file's layout is :mod:`xrdroot.mapped`'s and not ROOT's, whose mapped files hold its
C++ heap: the two processes are both xrdroot's. What a method says about that heap has no
answer here, and is refused.
"""

from __future__ import annotations

import os
from typing import Any

from ...errors import FormatError, UnsupportedFeatureError
from ...mapped import MappedFile, Record
from .directories import TDirectory, current_directory, set_current
from .messages import message
from .net import TMessage, kMESS_OBJECT
from .objects import TObject

__all__ = ["TMapFile", "TMapRec"]

#: A row of ``ls``: an object's name, its class and how many bytes it takes.
ROW = "%-20s %-20s %-10s"
#: What each option asks for: to make the file, and whether it may be there already.
MAKING = {"NEW": False, "CREATE": False, "RECREATE": True}


class _MapDirectory(TDirectory):
    """The directory a mapped file has in memory: what is made while it is the current one is
    in the file too, from its next ``Update`` on."""

    def __init__(self, mapped: TMapFile) -> None:
        super().__init__(mapped.GetName(), mapped.GetTitle())
        self._mapped = mapped

    def ClassName(self) -> str:
        return "TDirectoryFile"  # what ROOT makes it of

    def Append(self, obj: Any, replace: bool = False) -> None:
        super().Append(obj, replace)
        self._mapped.Add(obj)


class TMapRec:
    """``TMapRec``: one object of a mapped file - its name, its class, and what is next."""

    def __init__(self, mapped: TMapFile, names: list[str], at: int) -> None:
        self._mapped, self._names, self._at = mapped, names, at

    def GetName(self) -> str:
        return self._names[self._at]

    def GetClassName(self) -> str:
        return self._record().classname

    def GetBufSize(self) -> int:
        """``GetBufSize``: how many bytes the object takes, once it has been written."""
        return len(self._record().payload)

    def GetObject(self) -> Any:
        """``GetObject``: the object itself in the process that added it, and no other."""
        return self._mapped._objects.get(self.GetName())

    def GetNext(self, offset: int = 0) -> TMapRec | None:
        """``GetNext``: the object after this one, or null."""
        after = self._at + 1
        return TMapRec(self._mapped, self._names, after) if after < len(self._names) else None

    def _record(self) -> Record:
        return self._mapped._records().get(self.GetName(), Record())


class TMapFile(TObject):
    """``TMapFile::Create(name, option, size, title)``: the objects a file in memory holds."""

    #: The size of the file where none is asked for: 512 kilobytes.
    kDefaultMapSize = 0x80000

    def __init__(self, name: str, title: str, size: int) -> None:
        super().__init__()
        self._name, self._title, self._size = name, title, size
        self._file: MappedFile | None = None
        self._option = "READ"
        #: The objects added in this process, which ``Update`` writes as they are then.
        self._objects: dict[str, Any] = {}
        self._directory: Any = None
        self._zombie = False

    @staticmethod
    def Create(
        name: Any, option: Any = "READ", size: int = kDefaultMapSize, title: Any = ""
    ) -> TMapFile:
        """``Create``: make the file (``NEW``, ``RECREATE``), or map one that is there to be
        read (``READ``) or written as well (``UPDATE``, which makes one that is not).

        One that cannot be made or read is ROOT's error, and a file that is closed.
        """
        made = TMapFile(os.path.expandvars(str(name)), str(title), int(size))
        made._open(str(option).upper())
        if made._file is None:
            made._zombie = True
        else:
            made._opened()
        return made

    def _open(self, option: str) -> None:
        there = os.path.exists(self._name)
        if option not in (*MAKING, "UPDATE"):
            option = "READ"
        if there and MAKING.get(option) is False:
            message("Error", "TMapFile::TMapFile", "file %s already exists", self._name)
        elif option == "READ" and not there:
            message("Error", "TMapFile::TMapFile", "file %s does not exist", self._name)
        else:
            self._map("CREATE" if option in MAKING or not there else option)

    def _map(self, option: str) -> None:
        try:
            if option == "CREATE":
                self._file = MappedFile.create(self._name, self._size, self._title)
            else:
                self._file = MappedFile(self._name, writable=option == "UPDATE")
        except FormatError as why:
            message("Error", "TMapFile::TMapFile", "%s; ROOT's own are its C++ heap, which "
                    "only ROOT can map", str(why))  # fmt: skip
            return
        except OSError as why:
            message("SysError", "TMapFile::TMapFile", "file %s can not be opened %s", self._name,
                    str(why.strerror))  # fmt: skip
            return
        self._option = option
        self._size, self._title = self._file.size, self._file.title

    def _opened(self) -> None:
        from .troot import gROOT

        gROOT.GetListOfMappedFiles().Add(self)
        self._directory = _MapDirectory(self)
        set_current(self._directory)

    # -- what it is ----------------------------------------------------------

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def GetOption(self) -> str:
        """``GetOption``: how it was opened, ``CREATE`` for every way of making one."""
        return self._option

    def GetSize(self) -> int:
        """``GetSize``: the size asked for, which is mapped in whole pages."""
        return self._size

    def GetDirectory(self) -> Any:
        return self._directory

    def IsZombie(self) -> bool:
        """``IsZombie``: whether the file could not be made, or opened."""
        return self._zombie

    def IsFolder(self) -> bool:
        return self._file is not None

    def IsWritable(self) -> bool:
        return self._file is not None and self._file.writable

    def GetBaseAddr(self) -> int:
        """``GetBaseAddr``: where the file begins in this process's memory."""
        return 0 if self._file is None else self._file.address

    def GetBreakval(self) -> int:
        """``GetBreakval``: where what is in the file ends."""
        return 0 if self._file is None else self._file.address + self._file.used

    def GetFd(self) -> int:
        """``GetFd``: the descriptor of the file, or ``-1`` for one that is closed."""
        return -1 if self._file is None else self._file._file.fileno()

    def GetMmallocDesc(self) -> Any:
        raise _no_heap("GetMmallocDesc")

    def OrgAddress(self, addr: Any) -> Any:
        raise _no_heap("OrgAddress")

    @staticmethod
    def WhichMapFile(addr: Any) -> Any:
        raise _no_heap("WhichMapFile")

    @staticmethod
    def SetMapAddress(addr: Any) -> None:
        raise _no_heap("SetMapAddress")

    def cd(self, path: Any = None) -> bool:
        """``cd``: make the file's directory the current one."""
        return self._directory is not None and bool(self._directory.cd(path))

    def Print(self, option: Any = "") -> None:
        """``Print``: the file, and where in memory it is."""
        print(f"Memory mapped file:   {self._name}")
        print(f"Title:                {self._title}")
        if self._file is None:
            print("Option:               file closed")
            return
        first = self.GetBaseAddr()
        length = self._file.length
        print(f"Option:               {self._option}")
        print(f"Mapped Memory region: {first:#x} - {first + length:#x} ({length / 2**20:.2f} MB)")
        print(f"Current breakval:     {self.GetBreakval():#x}")

    def ls(self, option: Any = "") -> None:
        """``ls``: the objects, their classes and how many bytes each takes."""
        if self._file is None:
            return
        print(ROW % ("Object", "Class", "Size"))
        records = self._records()
        if not records:
            print("*** no objects stored in memory mapped file ***")
        for name, record in records.items():
            print(ROW % (name, record.classname or "(null)", len(record.payload)))

    def Browse(self, browser: Any = None) -> None:
        """``Browse``: each object, as it stands, handed to the browser."""
        for name in self._records():
            browser.Add(self.Get(name), name)

    # -- what is in it -------------------------------------------------------

    def _records(self) -> dict[str, Record]:
        return {} if self._file is None else self._file.records()

    def _recorded(self, at: int) -> TMapRec | None:
        names = list(self._records())
        return TMapRec(self, names, at % len(names)) if names else None

    def GetFirst(self) -> TMapRec | None:
        """``GetFirst``: the first object's record, from which ``GetNext`` goes on."""
        return self._recorded(0)

    def GetLast(self) -> TMapRec | None:
        return self._recorded(-1)

    def Add(self, obj: Any, name: Any = "") -> None:
        """``Add``: share ``obj``, by its own name or another, in place of any of that name.

        It is there for others from the next ``Update``. A file opened to be read takes
        nothing, as in ROOT.
        """
        if not self.IsWritable():
            return
        called = str(name) or str(obj.GetName())
        self._objects[called] = obj
        with self._file.changing() as records:  # type: ignore[union-attr]
            records.pop(called, None)
            records[called] = Record()

    def Update(self, obj: Any = None) -> None:
        """``Update``: write every object added as it is now, or ``obj`` alone."""
        if not self.IsWritable():
            return
        fresh = {name: Record(held.ClassName(), _streamed(held))
                 for name, held in self._objects.items() if obj is None or held is obj}  # fmt: skip
        try:
            with self._file.changing() as records:  # type: ignore[union-attr]
                records.update(fresh)
        except OverflowError as full:
            message("Fatal", "TMapFile::Update", "storage exhausted: %s. Give TMapFile::Create a "
                    "larger size", str(full))  # fmt: skip

    def Remove(self, obj: Any) -> Any:
        """``Remove``: share an object, given itself or by name, no more; the object back, or
        null for one that was not there - or one another process added."""
        if not self.IsWritable():
            return None
        names = [name for name, held in self._objects.items() if held is obj] or [str(obj)]
        with self._file.changing() as records:  # type: ignore[union-attr]
            records.pop(names[0], None)
        return self._objects.pop(names[0], None)

    def RemoveAll(self) -> None:
        """``RemoveAll``: share nothing."""
        if self.IsWritable():
            self._objects.clear()
            with self._file.changing() as records:  # type: ignore[union-attr]
                records.clear()

    def Get(self, name: Any, retObj: Any = None) -> Any:
        """``Get``: a copy of the object as last updated, in no directory, or null.

        ROOT deletes ``retObj``, the copy got before, which Python does when it is let go.
        """
        record = self._records().get(str(name))
        if record is None or not record.classname:
            return None
        message = TMessage(kMESS_OBJECT)
        message.WriteBuf(record.payload)
        here = current_directory()
        set_current(None)
        try:
            found = TMessage._received(message.Buffer()[4:]).ReadObject()
        finally:
            set_current(here)
        if hasattr(found, "SetDirectory"):
            found.SetDirectory(None)
        return found

    def Close(self, option: Any = "") -> None:
        """``Close``: let the file go. It stays on disk with what was last written to it."""
        if self._file is None:
            return
        from .troot import gROOT

        self._file.close()
        self._file = None
        gROOT.GetListOfMappedFiles().Remove(self)
        if current_directory() is self._directory:
            gROOT.cd()

    def _destruct(self) -> None:
        self.Close()


def _streamed(obj: Any) -> bytes:
    """An object's bytes, as a message between two processes carries them."""
    message = TMessage(kMESS_OBJECT)
    message.WriteObject(obj)
    return bytes(message.Buffer()[8:])


def _no_heap(method: str) -> UnsupportedFeatureError:
    return UnsupportedFeatureError(
        f"TMapFile::{method} is about the C++ heap that ROOT keeps in its mapped file, and there "
        "is none in the one made here, which holds each object's bytes: share objects with Add "
        "and Update, and take them with Get."
    )
