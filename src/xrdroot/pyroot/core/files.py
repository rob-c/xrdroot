"""``TFile``, ``TDirectoryFile`` and ``TKey``: ROOT files, read, written and updated.

``TFile("out.root", "RECREATE")`` is :func:`xrdroot.create`, ``"UPDATE"``
:func:`xrdroot.update` over the file already there, and ``"READ"``
:func:`xrdroot.open_root`, which reads any URL the library can; the file
opened becomes the current directory, so the histograms a script books
after it are kept in it and ``Write()`` writes them. ``Get`` hands back the
namespace's classes - a ``TH1F`` read is a ``TH1F`` - and keeps a histogram
read in the directory's memory, as ROOT does, so a second ``Get`` is the
same object. ``Close`` finishes the file; one still open when the program
ends is closed then, as ROOT closes it.

``ls`` prints ROOT's listing: the file, what is in memory, then every key,
the newest cycle of a name marked ``[current cycle]`` when an older is
kept too.

The file at the end of the module is ``TWebFile``: the same reading over
``http`` or ``https``, where every byte is a request to the server, and
where writing is the one thing it never does.
"""

from __future__ import annotations

import atexit
import errno
import fnmatch
import io
import os
import shutil
import struct
import sys
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as _np

from ...compression import spelled
from ...cppstd.cells import Cell
from ...cppstd.containers import std
from ...errors import FormatError, ROOTError, UnsupportedFeatureError
from ...remote import WebFile, fetch, is_remote
from ...wdeclared import COMPLEX_TEMPLATES, Catalogue, parse_type
from ...wdobjects import write_value
from ...writer import Record as _Record
from ...writer import WBuffer, info_entry, object_payload, record_payload
from ..binding import handlers
from .collections import THashList
from .declared import catalogue_for, made_from, payload_of, plain_value
from .directories import TDirectory, current_directory, forget_file, set_current
from .filecache import CACHE, cached, set_directory, wants_cache
from .filemap import print_map
from .messages import from_script, message
from .objects import Indent, TNamed, TObject, templated
from .paths import expanded
from .records import recorded
from .references import file_process, release_processes, settle
from .wrapping import from_members, wrap

__all__ = [
    "TFile",
    "TFileOpenHandle",
    "TMemFile",
    "TDirectoryFile",
    "TKey",
    "TCurlFile",
    "TWebFile",
]

#: ``TFile``'s modes, as ROOT reads the option: upper-cased, with its synonyms.
MODES = {
    "": "READ",
    "READ": "READ",
    "NEW": "CREATE",
    "CREATE": "CREATE",
    "RECREATE": "RECREATE",
    "UPDATE": "UPDATE",
    "READ_WITHOUT_GLOBALREGISTRATION": "READ",
}
#: The setting ROOT writes a file with when it is not told one: zlib at level 1.
DEFAULT_COMPRESSION = 101
#: The options that would have the file written rather than read, none of which a URL can take.
WRITING = ("RECREATE", "UPDATE", "CREATE", "NEW")


def _write_mode(option: str) -> bool:
    """Would ``option`` - ROOT's, in any case and with its other words - have the file written?"""
    settled = option.upper().strip()
    return any(mode in settled for mode in WRITING)


def _refused_write(name: str, option: Any) -> UnsupportedFeatureError:
    """The refusal a writing mode over ``http`` or ``https`` is given, by both of ROOT's doors.

    ROOT answers ``TFile::TFile`` with "please use TFile::Open to access remote files"
    and a zombie; a transport that would write a URL is worse than either, so here it
    is one sentence that says what is unsupported and what to do instead.
    """
    said = str(option)
    return UnsupportedFeatureError(
        f"the file at {name} is read over HTTP and can never be written there, so {said!r} is "
        f"refused: open it with TFile.Open({name!r}) or the READ option, and write a local "
        f"file to copy to the server instead."
    )


#: ``TFile::fgReadaheadSize``: the bytes a batch of blocks is read ahead by - ROOT's 256 kB,
#: shared by every file because ROOT's is a static.
READAHEAD_SIZE = 256000
#: The classes a directory keeps in memory once read, as ``TH1`` and ``TTree`` add themselves.
KEPT = ("TH1", "TTree")


class TOther(TObject):
    """An object of a class the namespace has no wrapper for: its class, name and members.

    ``._xrd`` is what xrdroot read - its members, or its own object - so a
    script can still ask its name, and the rest is there to be looked at.
    """

    def __init__(self, classname: str = "TObject", xrd: Any = None) -> None:
        super().__init__()
        self._classname, self._xrd = str(classname), xrd

    def _named(self) -> dict[str, Any]:
        named = self._xrd.get("TNamed") if isinstance(self._xrd, dict) else None
        return named if isinstance(named, dict) else {}

    def ClassName(self) -> str:
        return self._classname

    def GetName(self) -> str:
        return str(self._named().get("fName", self._classname))

    def GetTitle(self) -> str:
        return str(self._named().get("fTitle", ""))


class TKey(TNamed):
    """``TKey``: the label in front of a record - its class, name, title and cycle."""

    CLASS_TITLE = "Header description of a logical record on file"

    def __init__(self, name: Any = "", title: Any = "", classname: Any = "", cycle: int = 1,
                 directory: Any = None, key: Any = None) -> None:  # fmt: skip
        if isinstance(name, TDirectoryFile):  # TKey(directory, key, pidoffset)
            _copied_key(self, name, title)
            return
        if isinstance(name, int):
            # ``TKey(Long64_t offset, Int_t size, TDirectory *dir)``: the key of the record at
            # ``offset`` of a buffer a program holds, filled in by ``ReadKeyBuffer`` - ROOT's
            # own way of walking a file record by record without reading the objects.
            super().__init__("", "")
            self._classname, self._cycle = "", 1
            self._directory, self._key = classname, None
            self._offset = int(name)
            return
        super().__init__(name, title)
        self._classname, self._cycle = str(classname), int(cycle)
        self._directory, self._key = directory, key

    def ReadKeyBuffer(self, buffer: Any) -> None:
        """``ReadKeyBuffer``: this key read out of the bytes at the front of ``buffer``.

        The bytes are a file's own, held by the program: the key's fixed part, then its
        class, name and title as three counted strings, and then, past ``GetKeylen()``
        bytes, the record it introduces. Both key layouts are read - the small one of a
        file under two gigabytes and the wide one past that - because a file being walked
        may hold either.
        """
        import struct
        from types import SimpleNamespace

        raw = _buffered_bytes(buffer)
        if len(raw) < 26:
            raise ValueError(
                f"a TKey needs 26 bytes to read, and the buffer holds {len(raw)}: there is "
                f"no key here"
            )
        nbytes, version, objlen = struct.unpack_from(">ihi", raw, 0)
        keylen, cycle = struct.unpack_from(">hh", raw, 14)
        wide = version > 1000
        seek_key, seek_pdir = struct.unpack_from(">qq" if wide else ">ii", raw, 18)
        at = 34 if wide else 26
        names = []
        for _ in range(3):
            length = raw[at]
            names.append(raw[at + 1 : at + 1 + length].decode("utf-8", "surrogateescape"))
            at += 1 + length
        self._classname, self._cycle = names[0], int(cycle)
        self._name, self._title = names[1], names[2]
        self._key = SimpleNamespace(
            nbytes=int(nbytes), objlen=int(objlen), keylen=int(keylen),
            seek_key=int(seek_key), seek_pdir=int(seek_pdir),
        )  # fmt: skip

    def GetSeekPdir(self) -> int:
        """``GetSeekPdir``: where the key of the directory this record is in begins."""
        return int(getattr(self._key, "seek_pdir", 0))

    def GetClassName(self) -> str:
        return self._classname

    def SetName(self, name: Any) -> None:
        """``SetName``: the key is found by its new name in its directory from now on."""
        super().SetName(name)
        if isinstance(self._directory, TDirectoryFile):
            self._directory._index = None

    def GetCycle(self) -> int:
        return self._cycle

    def GetMotherDir(self) -> Any:
        return self._directory

    def GetNbytes(self) -> int:
        return int(getattr(self._key, "nbytes", 0))

    def GetObjlen(self) -> int:
        return int(getattr(self._key, "objlen", 0))

    def GetKeylen(self) -> int:
        return int(getattr(self._key, "keylen", 0))

    def GetSeekKey(self) -> int:
        return int(getattr(self._key, "seek_key", 0))

    def GetDatime(self) -> Any:
        from .timing import TDatime

        made = TDatime()
        when = getattr(self._key, "time", None)
        if when is not None:
            made.Set(when.year, when.month, when.day, when.hour, when.minute, when.second)
        return made

    def _is_directory(self) -> bool:
        """Whether the key labels a directory, which the file reads as one of its own."""
        return self._classname in ("TDirectory", "TDirectoryFile")

    def IsFolder(self) -> bool:
        """``IsFolder``: whether what the key labels is a folder - a directory, a tree, a list.

        ROOT makes a dummy object of the key's class and asks it; the classes that
        answer yes are the ones whose bases include one of :data:`FOLDER_CLASSES`.
        """
        return self._is_directory() or _folder_class(self._classname)

    def Browse(self, b: Any = None) -> None:
        """``Browse``: what the key labels, read, and browsed in its turn.

        An object already in memory is browsed as it is when it is a folder; anything
        else is read from the file afresh, as ROOT rereads it in case it has changed.
        """
        if self._directory is None:
            return
        found = self._directory.GetList().FindObject(self.GetName())
        if found is None or not found.IsFolder():
            found = self.ReadObj()
        if b is not None and found is not None:
            found.Browse(b)
            b.SetRefreshFlag(True)

    def Delete(self, option: Any = "") -> None:
        """``Delete``: the record given back to the file, and the key out of its directory's
        list, as ROOT takes it. A key of a file open to read only is left where it is, with an
        error, where ROOT crashes."""
        writer = None if self._directory is None else self._directory._writable()
        if writer is None:
            message("Error", "TKey::Delete", "%s is in no file open to be written", self.GetName())
            return
        writer.delete(self.GetName(), self._cycle)
        self._directory._forget_key(self)

    def WriteFile(self, cycle: int = 1, f: Any = None) -> int:
        """``WriteFile``: how many bytes the record has in the file - where it is already, for a
        record is written here as its key is made."""
        return self.GetNbytes()

    @templated
    def ReadObj(self) -> Any:
        """``ReadObj``: the object this key labels, this cycle of it."""
        return self._directory.Get(f"{self.GetName()};{self._cycle}")

    ReadObjectAny = ReadObject = ReadObj

    def Print(self, option: str = "") -> None:
        print(f"TKey Name = {self.GetName()}, Title = {self.GetTitle()}, Cycle = {self._cycle}")

    def ls(self, current: Any = None) -> None:
        """``ls``: ``KEY: class<TAB>name;cycle<TAB>title``, and which cycle, when told."""
        line = f"{Indent.text()}KEY: {self._classname}\t{self.GetName()};{self._cycle}"
        line += f"\t{self.GetTitle()}"
        if isinstance(current, bool):
            line += " [current cycle]" if current else " [backup cycle]"
        print(line)


def _buffered_bytes(buffer: Any) -> bytes:
    """The bytes of a C buffer a program holds: an array, a view, or bytes already."""
    whole = getattr(buffer, "tobytes", None)
    if whole is not None:
        return bytes(whole())
    if isinstance(buffer, (bytes, bytearray, memoryview)):
        return bytes(buffer)
    return bytes(bytearray(int(value) & 0xFF for value in buffer))


def _listing_marks(keys: list[TKey]) -> list[Any]:
    """What ``ls`` says of each key: current or backup, when a name has more than one cycle."""
    marks: list[Any] = []
    for at, key in enumerate(keys):
        first = at == 0 or keys[at - 1].GetName() != key.GetName()
        backup = at + 1 < len(keys) and keys[at + 1].GetName() == key.GetName()
        marks.append((True if backup else None) if first else False)
    return marks


class _WriteDepth(threading.local):
    """How deep a directory's ``Write`` is nested on this thread, so that only the outermost
    one checkpoints: threads writing files of their own each finish their own ``Write``."""

    value = 0


#: How deeply this thread's directory writes are nested now.
_WRITE_DEPTH = _WriteDepth()


#: The classes whose objects, and whose subclasses' objects, are folders a browser opens.
FOLDER_CLASSES = frozenset({"TDirectory", "TCollection", "TTree", "TFolder", "TMap"})


def _folder_class(classname: str) -> bool:
    """Whether a class named ``classname`` is a folder: one of its bases is one of ROOT's."""
    import xrdroot.pyroot as namespace

    found = getattr(namespace, classname, None)
    bases = getattr(found, "__mro__", ())
    return bool({getattr(kind, "_classname", None) or kind.__name__ for kind in bases}
                & FOLDER_CLASSES)  # fmt: skip


class TDirectoryFile(TDirectory):
    """``TDirectoryFile``: a directory in a file - its keys on file, and what is in memory."""

    CLASS_TITLE = "Describe directory structure in a ROOT file"

    def __init__(
        self, name: Any = "", title: Any = "", classname: str = "", mother: Any = None
    ) -> None:
        super().__init__(name, title, mother=mother)
        self._keys: list[TKey] = []
        #: The keys by name - see :meth:`_named` - with the list they index and its length.
        self._index: tuple[list[TKey], int, dict[str, list[TKey]]] | None = None
        self._subdirs: dict[str, TDirectoryFile] = {}
        self._read: dict[str, Any] = {}
        self._writer: Any = None
        if mother is not None:
            self._keys_from(self._reader())

    # -- where it is on file ------------------------------------------------------------

    def _path(self) -> str:
        """Where this directory is from the top of its file: ``""`` for the file itself."""
        if self._mother is None or not isinstance(self._mother, TDirectoryFile):
            return ""
        above = self._mother._path()
        return f"{above}/{self.GetName()}" if above else self.GetName()

    def _seeks(self) -> tuple[int, int] | None:
        """Where this directory's key and its parent's record sit, while written or read."""
        writer = self._writable()
        if writer is not None:
            return int(writer._seek), int(writer._parent_seek)
        if self.GetFile() is self:
            extent = getattr(self._reading, "_extent", (0, 0))
            return int(extent[0]), 0
        mother = self._mother
        if isinstance(mother, TDirectoryFile):
            for key in mother._keys:
                if key.GetName() == self.GetName():
                    return key.GetSeekKey(), key.GetSeekPdir()
        return None

    def GetSeekDir(self) -> int:
        """``TDirectory::GetSeekDir()``: where this directory's key starts in its file."""
        found = self._seeks()
        return 0 if found is None else found[0]

    def GetSeekParent(self) -> int:
        """``TDirectory::GetSeekParent()``: where its parent directory's key starts."""
        found = self._seeks()
        return 0 if found is None else found[1]

    def GetFile(self) -> Any:
        return self._mother.GetFile() if isinstance(self._mother, TDirectoryFile) else None

    def _reader(self) -> Any:
        """The xrdroot directory this is on file, or ``None`` for one only being written."""
        top = self.GetFile()._reading if self.GetFile() is not None else None
        if top is None:
            return None
        path = self._path()
        if not path:
            return top
        try:
            return top[path]
        except KeyError:
            return None  # a directory made in this session, not on file yet

    def _writable(self) -> Any:
        """The xrdroot directory this writes into, or ``None`` for a file opened to read.

        Another part of the kit - a tree being written - asks for this to put
        its records where this directory is.
        """
        held = self.GetFile()
        top = held._writing if held is not None else None
        if top is None:
            return None
        if self._writer is None:
            path = self._path()
            self._writer = top.mkdir(path) if path else top
        return self._writer

    @property
    def _xrd(self) -> Any:
        """What another part of the kit writes a tree into: the xrdroot directory, keys noted."""
        writable = self._writable()
        return None if writable is None else _Noting(writable, self)

    def _keys_from(self, reader: Any) -> None:
        if reader is None:
            return
        names = {name: at for at, name in enumerate(dict.fromkeys(
            key.name for key in reader.all_keys()))}  # fmt: skip
        found = sorted(reader.all_keys(), key=lambda key: (names[key.name], -key.cycle))
        for key in found:
            classname = "TDirectoryFile" if key.classname == "TDirectory" else key.classname
            self._keys.append(TKey(key.name, key.title, classname, key.cycle, self, key))

    def IsWritable(self) -> bool:
        return self.GetFile() is not None and self.GetFile()._writing is not None

    # -- keys and reading -----------------------------------------------------------------

    def GetListOfKeys(self) -> THashList:
        made = THashList()
        for key in self._keys:
            made.Add(key)
        return made

    def Browse(self, b: Any = None) -> None:
        """``Browse``: what is only in memory, then each key as ``name;cycle``.

        An object both read and on file is handed over itself, and its key too unless
        it is a folder other than a tree - so a subdirectory shows once, opened, and a
        histogram shows as the object and as the key it came from, as ROOT shows them.
        """
        if b is None:
            return
        self.cd()
        keys = self.GetListOfKeys()
        for obj in list(self.GetList()):
            if keys.FindObject(obj.GetName()) is None:
                b.Add(obj, obj.GetName())
        previous = ""
        for key in keys:
            skip = key.GetName() != previous and self._browsed_in_memory(key.GetName(), b)
            if not skip:
                b.Add(key, f"{key.GetName()};{key.GetCycle()}")
            previous = key.GetName()

    def _browsed_in_memory(self, name: str, b: Any) -> bool:
        """Hand the object of that name over when it is in memory; whether its key is then
        left out, which it is for a folder that is not a tree."""
        obj = self.GetList().FindObject(name)
        if obj is None:
            return False
        b.Add(obj, obj.GetName())
        return bool(obj.IsFolder() and not obj.InheritsFrom("TTree"))

    def FindKey(self, keyname: Any) -> Any:
        """``FindKey("name;cycle")``: the key of that cycle, or the newest without one."""
        name, _, cycle = str(keyname).partition(";")
        return self.GetKey(name, int(cycle) if cycle else 9999)

    def FindKeyAny(self, keyname: Any) -> Any:
        """``FindKeyAny``: the key here, or in the first directory below that has it."""
        found = self.FindKey(keyname)
        if found is not None:
            return found
        for key in self._keys:
            below = self._named_directory(key.GetName()) if key._is_directory() else None
            found = below.FindKeyAny(keyname) if below is not None else None
            if found is not None:
                return found
        return None

    def GetNkeys(self) -> int:
        return len(self._keys)

    def GetKey(self, name: Any, cycle: int = 9999) -> Any:
        """``GetKey``: the key of ``name`` - its newest cycle, or ``cycle`` if given."""
        found = self._named(str(name))
        chosen = [key for key in found if key.GetCycle() == cycle] or found
        return max(chosen, key=lambda key: key.GetCycle()) if chosen else None

    @templated
    def Get(self, namecycle: Any) -> Any:
        """``Get("name")``, ``Get("name;2")`` or ``Get("dir/name")``: an object here or below."""
        text = str(namecycle)
        head, _, rest = text.partition("/")
        if rest:
            below = self.GetDirectory(head)
            return None if below is None else below.Get(rest)
        name, _, cycle = text.partition(";")
        if not cycle:
            here = self._list.FindObject(name)
            if here is not None:
                return here
        return self._read_key(name, cycle)

    def _read_key(self, name: str, cycle: str) -> Any:
        """The object a key labels, read once, kept in memory if ROOT keeps its kind."""
        key = self.GetKey(name, int(cycle) if cycle else 9999)
        if key is None:
            return None
        if key._is_directory():
            return self._subdirectory(key.GetName(), key.GetTitle())
        label = f"{key.GetName()};{key.GetCycle()}"
        if label not in self._read:
            try:
                self._read[label] = self._fetched(label, key)
            except FormatError:
                return None
        return self._read[label]

    def _fetched(self, label: str, key: TKey) -> Any:
        """Read one record; a histogram or tree of the newest cycle stays in memory here."""
        if key.GetClassName() == "ROOT::RNTuple":  # an RNTuple is read by its own reader
            from ..ntuple.browsing import RNTuple

            return RNTuple(self._reading[key.GetName()])
        read = self._record_of(label, key)
        found = _object_of(key, read)
        settle(found, read, self.GetFile())
        restored = _decode_cutflow(found)
        if restored is not None:
            return restored
        newest = key is self.GetKey(key.GetName())
        if newest and any(_inherits(found, kind) for kind in KEPT):
            self.Append(found, True)
        return found

    def _record_of(self, label: str, key: TKey) -> Any:
        """A key's record as read: from the file - or, from one still being written, from
        what this session wrote under it."""
        reader = self._reader()
        again = getattr(key._key, "read", None)
        if again is not None and (reader is None or isinstance(key._key, _CopiedRecord)):
            return again()
        return reader[label]

    def _subdirectory(self, name: str, title: str = "") -> TDirectoryFile:
        if name not in self._subdirs:
            self._subdirs[name] = TDirectoryFile(name, title, mother=self)
        return self._subdirs[name]

    def GetDirectory(self, path: Any, printError: bool = False, funcname: str = "") -> Any:
        """``GetDirectory``: ``"a/b"`` below, ``".."`` up, ``"file.root:/a"`` from the top."""
        text = str(path)
        if ":" in text:
            text = text.split(":", 1)[1]
            here: Any = self.GetFile()
        else:
            here = self
        for part in [p for p in text.split("/") if p and p != "."]:
            here = here._mother if part == ".." else here._named_directory(part)
            if here is None:
                return None
        return here

    def _named_directory(self, name: str) -> Any:
        found = self._list.FindObject(name)
        if isinstance(found, TDirectory):
            return found
        key = self.GetKey(name)
        if key is None or not key._is_directory():
            return None
        return self._subdirectory(name, key.GetTitle())

    def __getattr__(self, name: str) -> Any:
        """``f.hpx``: an object by name as an attribute, as PyROOT's files give them."""
        if name.startswith("_"):
            raise AttributeError(name)
        found = self.Get(name)
        if found is None:
            raise AttributeError(f"{self.ClassName()} {self.GetName()!r} has no object {name!r}")
        return found

    # -- writing ----------------------------------------------------------------------------

    def WriteObject(self, obj: Any, name: Any = None, option: Any = "", bufsize: int = 0) -> int:
        """``WriteObject(obj, name)``: ``obj`` written here, as ROOT's templated overload does.

        ROOT resolves ``WriteObject(&value, "name")`` to the template that asks the dictionary
        for ``T``'s class, so a ``std::string`` is written as the class ``string`` and a
        container as its own class - not as a ``TObject``, which is the other overload. A
        translated ``&value`` names a cell that holds it.
        """
        held = obj.value if isinstance(obj, Cell) else obj
        own = held.GetName() if name is None and _named(held) else name
        return self.WriteTObject(held, own, option)

    def WriteTObject(self, obj: Any, name: Any = None, option: Any = "", bufsize: int = 0) -> int:
        """``WriteTObject``: ``obj`` written here under ``name`` or its own, as the next cycle."""
        obj = obj.value if isinstance(obj, Cell) else obj
        writer = self._writable()
        called = str(name) if name else _made_name(obj)
        if writer is None:
            message(
                "Error",
                "TDirectoryFile::WriteTObject",
                "Directory %s is not writable",
                self.GetName(),
            )
            return 0
        own = getattr(obj, "_write_into", None)
        if own is not None:
            return int(own(self, called))
        encoded = _encode_cutflow(obj, called)
        if encoded is not None:
            obj = encoded
        if self._write_known(writer, obj, called):
            return 1
        return self._write_boxed(writer, obj, called)

    def _write_known(self, writer: Any, obj: Any, called: str) -> bool:
        """``obj`` written as the class it says it is, if a route here knows that class."""
        declared = payload_of(obj)
        if declared is not None:  # an object of a class C++ declared, by its declaration
            writer.write(called, declared, title=declared.title)
            key = self._note_key(called, declared.title, declared.classname)
            key._key = _Written(declared)
            return True
        if self._write_container(writer, obj, called):
            return True
        if hasattr(obj, "GetTitle"):
            return False  # an object of ROOT's own, written below as its own class's record
        # A value of no class of ROOT's own - a ``std::string``, a ``complex<float>`` - is
        # written as the class it is, which is what ROOT's templated overload does with it.
        self._write_any(_declared_name(obj), obj, called)
        return True

    def _write_boxed(self, writer: Any, obj: Any, called: str) -> int:
        """An object of ROOT's own, written as the record its own class makes of it."""
        known = len(writer._file._processes())
        from ..graphics.padfile import _boxed

        made = _boxed(obj, recorded(obj, writer), {})
        writer.write(called, made, title=obj.GetTitle())
        key = self._note_key(called, obj.GetTitle(), obj.ClassName())
        key._key = _WrittenObject(made)
        self._note_processes(writer, known)
        return 1

    def _note_processes(self, writer: Any, known: int) -> None:
        """List the ``ProcessID`` records that writing an object made the file keep, which
        are keys of the file's own directory like any other."""
        if len(writer._file._processes()) == known:
            return
        for name, uuid in writer._file.processes_behind(known):
            self.GetFile()._note_key(name, uuid, "TProcessID")

    def WriteObjectAny(
        self, obj: Any, classname: Any, name: Any, option: Any = "", bufsize: int = 0
    ) -> int:
        """``WriteObjectAny(obj, "MyClass", name)``: ``obj`` written here as an object of
        ``classname``, which is the name its key carries.

        An object of a class that says what it is - one C++ declared, or one of ROOT's that
        knows its own name - is written as itself, the class name given agreeing with it. A
        value of no such class, a ``complex<float>`` written as one, has only the name it is
        handed, so the class name given is the one both its key and its record carry. A
        standard container is written as ``WriteObject`` writes it.
        """
        if payload_of(obj) is not None or hasattr(obj, "GetTitle"):
            return self.WriteTObject(obj, name, option)
        return self._write_any(str(classname), obj, name)

    def _write_any(self, classname: str, value: Any, name: Any) -> int:
        """``value`` written here under ``classname``, which no class of its Python type is."""
        writer = self._writable()
        called = str(name) if name else classname
        if writer is None:
            message(
                "Error",
                "TDirectoryFile::WriteObjectAny",
                "Directory %s is not writable",
                self.GetName(),
            )
            return 0
        if self._write_container(writer, value, called):
            return 1
        writer.write(called, _ValueObject(classname, value))
        self._note_key(called, "", classname)
        return 1

    def _write_container(self, writer: Any, value: Any, called: str) -> bool:
        """A standard container written here, whose own class is the key's: ``vector<float>``,
        whatever name of it - ``std::vector<float>`` - it was handed with."""
        held = _CollectionKey.of(value, called, writer)
        if held is None:
            return False
        writer.write(called, held)
        self._note_key(called, held.title, held.classname)
        return True

    def _note_key(self, name: str, title: str, classname: str) -> TKey:
        """A key for a record just written: the next cycle, listed before the older ones."""
        cycle = max((key.GetCycle() for key in self._named(name)), default=0) + 1
        return self._list_key(TKey(name, title, classname, cycle, self))

    def _forget_key(self, key: TKey) -> None:
        """A key whose record has gone, out of the list of keys."""
        self._keys = [held for held in self._keys if held is not key]
        self._read.pop(f"{key.GetName()};{key.GetCycle()}", None)

    def _list_key(self, made: TKey) -> TKey:
        """The newest cycle of its name put in the list of keys."""
        name = made.GetName()
        older = self._named(name)
        at = self._keys.index(older[0]) if older else len(self._keys)
        self._keys.insert(at, made)
        assert self._index is not None  # made by _named, just now
        index = self._index[2]
        index.setdefault(name, []).insert(0, made)
        self._index = (self._keys, len(self._keys), index)
        return made

    def _named(self, name: str) -> list[TKey]:
        """Every key of ``name`` here, in the order of the list of keys.

        A file of ten thousand histograms is written and read a name at a time, and a
        pass over every key for each name made that take a time growing with the square
        of the keys. The index is kept up as keys are noted here, and made again when
        the list was replaced or changed length behind this directory's back.
        """
        index = self._index
        if index is None or index[0] is not self._keys or index[1] != len(self._keys):
            made: dict[str, list[TKey]] = {}
            for key in self._keys:
                made.setdefault(key.GetName(), []).append(key)
            index = self._index = (self._keys, len(self._keys), made)
        return index[2].get(name, [])

    def Write(self, name: Any = None, option: int = 0, bufsize: int = 0) -> int:
        """``Write``: every object in memory here written, and every directory below its own.

        ROOT writes the file's bookkeeping as it goes, so what has been written is a file on
        disk that a program can open and read straight away - ``testTChainSaveAsCxx`` and
        ROOT's own ``w.C`` probe both write a file and read it back in one run. The file stays
        open for writing and what is written next is appended.
        """
        if self._writable() is None:
            message(
                "Error", "TDirectoryFile::Write", "file %s not opened in write mode", self.GetName()
            )
            return 0
        held = self.GetFile()
        assert held is not None, "a directory that writes is one with a file under it"
        #: A directory's Write writes its directories too, so a file with 40 000 of them nests
        #: 40 000 deep. Only the outermost checkpoints: ROOT lays the bookkeeping out once per
        #: ``Write``, and a checkpoint at every level rewrote the whole key list once per
        #: directory - 421 times in ``execmanydirs``, which then took 509 s against ROOT's 6.
        _WRITE_DEPTH.value += 1
        try:
            total = super().Write(name, option, bufsize)
        finally:
            _WRITE_DEPTH.value -= 1
        if _WRITE_DEPTH.value == 0:
            held._writing.checkpoint()
        return total

    def mkdir(self, name: Any, title: Any = "", returnExistingDirectory: bool = False) -> Any:
        """``mkdir``: a directory below this one - on file too - and ``a/b`` makes both."""
        if self.GetFile() is None:  # a directory in no file: its directories are in memory too
            return super().mkdir(name, title, returnExistingDirectory)
        head, _, rest = str(name).strip("/").partition("/")
        found = self._named_directory(head)
        if found is None:
            if self._writable() is None:
                message(
                    "Error",
                    "TDirectoryFile::mkdir",
                    "Can not create directory %s in a file opened to read",
                    head,
                )
                return None
            found = self._subdirectory(head, (str(title) or head) if not rest else head)
            self.Append(found)
            found._writable()
            self._note_key(head, found.GetTitle(), "TDirectoryFile")
        elif not rest and not returnExistingDirectory:
            message("Error", "TDirectoryFile::mkdir", "An object with name %s exists already", head)
            return None
        return found.mkdir(rest, title, returnExistingDirectory) if rest else found

    # -- listing -----------------------------------------------------------------------------

    def ls(self, option: str = "") -> None:
        """``ls``: this directory, what is in memory here, then every key, one level in."""
        print(f"{Indent.text()}{self.ClassName()}*\t\t{self.GetName()}\t{self.GetTitle()}")
        text = str(option).strip()
        Indent.deeper()
        try:
            if not text.startswith("-d"):
                self._ls_objects(option)
            if not text.startswith("-m"):
                self._ls_keys(text[2:] if text.startswith("-d") else text)
        finally:
            Indent.deeper(-1)

    def _ls_objects(self, option: str) -> None:
        from .directories import _chosen

        for obj in _chosen(self._list, option):
            obj.ls(option)

    def _ls_keys(self, pattern: str) -> None:
        import fnmatch

        keys = [
            key for key in self._keys if not pattern or fnmatch.fnmatchcase(key.GetName(), pattern)
        ]
        for key, mark in zip(keys, _listing_marks(keys), strict=False):
            key.ls(mark)

    def MakeProject(self, dirname: Any, classes: Any = "*", option: Any = "new") -> None:
        """``TFile::MakeProject``: what classes the file describes written out as a project.

        ROOT writes, under ``dirname``, a header per class no loaded dictionary already
        describes, and the project header, LinkDef and ``G__`` source that make a library of
        them; a reader then includes ``<dirname>/<Class>.h`` and gets the class back. What
        the file describes is what is written - its streamer infos, and the C++ type of an
        RNTuple record's fields - so a file that describes a class in neither way writes no
        header for it, rather than one guessed from the values.

        ``classes`` selects by name, as ``*`` selects everything; ``option`` with
        ``recreate`` in it empties ``dirname`` first. ROOT compiles the library when the
        option ends in ``+``; nothing is compiled here, because a translation reads the
        header it is given, so the project is usable as soon as it is written.
        """
        write_project(self, str(dirname), str(classes), str(option))

    def Save(self) -> None:
        """``Save``: what the directory holds made part of the file, as ``TDirectoryFile::Save``.

        ROOT's ``SaveSelf`` writes the key list and the directory's header only for a directory
        modified since the last write, and everything written here is in the file when it is
        written - a tree's ``Write`` finishes its record, and a key is made with its record. So
        this asks the file to lay its bookkeeping out again, which for a write-through file is
        nothing, and does nothing at all to a file opened to read.
        """
        writer = self._writable()
        if writer is not None:
            writer.checkpoint()

    def Close(self, option: str = "") -> None:
        """``Close``: what is in memory here forgotten - a tree never written included, which
        ``TDirectoryFile::Close`` leaves out of the file as it does every other object."""
        for below in self._subdirs.values():
            below.Close(option)
        self.Clear()
        here = current_directory()
        if here is self:
            set_current(self._mother if self._mother is not None else _top())


def _compression(settings: int) -> tuple[str | None, int | None]:
    """The writer's algorithm and level for one of ROOT's settings; level 0 stores raw."""
    return spelled(settings)


def _top() -> Any:
    from .troot import gROOT

    return gROOT


#: The classes of tree a key may label, which the trees part of the kit reads.
TREES = ("TTree", "TNtuple", "TNtupleD", "TChain")


def _tree(read: Any, key: TKey) -> Any:
    """A tree read, as the trees part of the kit hands one back - ``None`` for anything else."""
    import importlib
    import importlib.util

    if key.GetClassName() not in TREES or importlib.util.find_spec("xrdroot.pyroot.trees") is None:
        return None
    trees = importlib.import_module("xrdroot.pyroot.trees")
    return trees.wrap(read, key.GetClassName(), key._key)


class _CopiedRecord:
    """A record copied from another file, which that file still reads."""

    def __init__(self, source: Any, key: Any) -> None:
        self.source, self.key = source, key

    def __getattr__(self, name: str) -> Any:
        return getattr(self.key, name)

    def read(self) -> Any:
        return self.source._read(self.key)


def _copied_key(made: TKey, directory: TDirectoryFile, key: TKey) -> None:
    """``TKey(directory, key, pidoffset)``: the next cycle of a key's name in another directory,
    and its record there, byte for byte."""
    from ...merging.records import copy_record

    writer, reader = directory._writable(), key._directory._reader()
    if writer is None or reader is None or key._key is None or not hasattr(key._key, "seek_key"):
        raise UnsupportedFeatureError(
            f"a TKey for {key.GetName()} in {directory.GetName()} is a copy of its record, which "
            "takes a file opened with that record in it already and a directory open to be "
            "written; write the object itself with TDirectoryFile::WriteTObject instead"
        )
    copy_record(writer, key.GetName(), key._key, reader._source, {})
    cycle = max((held.GetCycle() for held in directory._named(key.GetName())), default=0) + 1
    record = _CopiedRecord(reader, key._key)
    made.__init__(  # type: ignore[misc]
        key.GetName(), key.GetTitle(), key.GetClassName(), cycle, directory, record
    )
    directory._list_key(made)


class _WrittenObject:
    """A record of an object this session wrote, kept so that the file, still open for
    writing, can read it back: the very object the record was made from.

    A histogram and a tree stay in this directory's list, as ROOT appends them, and ``Get``
    finds them there. Everything else is only in the file's bytes, which ``_reader`` reads
    once the file is closed - so, open, it is this that answers.
    """

    def __init__(self, made: Any) -> None:
        self.made = made

    def read(self) -> Any:
        """What this file's reader answers for the record once the file is closed: the members
        a ``Record`` was made of, or the engine object the record already is."""
        return self.made.members if isinstance(self.made, _Record) else self.made


class _Written:
    """A record of an object of a declared class this session wrote, kept so that the file,
    still open for writing, can read it back - and say how long it is."""

    def __init__(self, declared: Any) -> None:
        self.classname, self.catalogue = declared.classname, declared.catalogue
        self.payload = declared.root_payload(0)[0]
        self.objlen = self.nbytes = len(self.payload)

    def read(self) -> Any:
        from ...buffer import Buffer
        from ...rdobjects import reader_for

        return reader_for(self.classname, self.catalogue)(Buffer(self.payload))


def _note_layouts(reading: Any) -> None:
    """Note the layouts a file opened describes its classes with, as ROOT notes them against
    each class on opening it - a file whose description cannot be read noting none."""
    from ...errors import FormatError
    from ...streamers import read_infos
    from .reflection import note_file_infos

    try:
        version = int(getattr(reading, "version", 0) or 0) % 1_000_000
        note_file_infos(read_infos(reading._source), preserve_order=0 < version < 64000)
    except (FormatError, ROOTError):
        return


def _object_of(key: TKey, read: Any) -> Any:
    """The object a key's record read is: a tree made of it, the pyroot class standing for it -
    or, a record nothing made an object of yet, the class its members and name describe."""
    found = _tree(read, key) or wrap(read)
    if found is read:
        found = _items_dressed(key.GetClassName(), found)
    if found is read and not isinstance(found, TObject) and not _own_classes(found):
        # Nothing made the record into an object, so it is one read as its members: a value
        # the kit makes instead - a std::complex - is an object already, and is left as it is.
        named = str(getattr(found, "classname", "") or key.GetClassName())  # as it was read
        return _dressed(key.GetClassName(), found, named)
    return found


def _dressed(classname: str, members: Any, named: str) -> Any:
    """A record read as its members, made into its class: one the kit makes again, one C++
    declared, a value such as a ``std::complex``, or else an object that only says what it is
    - by ``named``, the class it was read as."""
    made = _root_array(classname, members)
    if made is None:
        made = from_members(classname, members)  # a null TRef is false, and made
    if made is None:
        made = made_from(classname, members)
    if made is None:
        made = _value_of(classname, members)
    return made if made is not None else TOther(named, members)


def _root_array(classname: str, members: Any) -> Any:
    """A ``TArray`` of ROOT's read as the numbers it holds, made into its own class.

    ``TArray``'s ``Streamer`` writes no members a reader can name - a count and a run of
    numbers, and the numbers are what reading one gives - so a ``TArrayD`` and a ``TArrayF``
    of the same count read alike and only the key's class name tells them apart.
    """
    from ..vectors import array_from

    return array_from(classname, members)


def _value_of(classname: str, members: Any) -> Any:
    """A class the kit has a value of rather than a class of ours: a ``std::string``, whose
    record in a file is its bytes and which a script compares with the bytes it wrote;
    a ``std::complex<T>``, whose record in a file is its ``_real`` and ``_imag`` - the two
    numbers of that width made the complex they are - and ``None`` for every other class."""
    found = parse_type(classname)
    if found.name in ("string", "string_view") and not found.stars:
        return _string_value(members)
    if found.name == "pair" and len(found.args) == 2:
        from .declared import converted

        return converted(members, found, None)
    if found.name not in COMPLEX_TEMPLATES or found.stars or not found.args:
        return None
    if not isinstance(members, Mapping):
        return None
    made = std.complex[found.args[0].text()]
    return made(members.get("_real", 0.0), members.get("_imag", 0.0))


def _string_value(members: Any) -> Any:
    """A ``std::string`` read as its text, made the engine's string - which compares equal to the
    ``bytes`` it was written from, as cppyy's does - and nothing at all for any other record."""
    return std.string(members) if isinstance(members, str) else None


def _items_dressed(classname: str, read: Any) -> Any:
    """A standard container read back with its class-typed items dressed as the engine's
    objects: each item given the pyroot object it stands for, so that reading a container
    of histograms meets the same objects reading one histogram on its own does. Numbers,
    strings and complexes are the values the reader already made, and a container of them -
    or anything no container class names - is returned unchanged."""
    from ...cppstd.containers import class_for

    found: Any = class_for(classname)
    if found is None or type(read) is not found:
        return read
    listed = _kinds_of(found)
    if all(
        _number(one) is not None
        or str(getattr(one, "__cpp_name__", "")).startswith("complex<")
        for one in listed
    ):
        # Numbers, strings and complexes are values the reader already made: a complex is not
        # a record to rebuild a container from, and rebuilding one would ask its factory to
        # convert what needs no converting.
        return read
    return found([_dressed_item(one, listed) for one in read])


def _dressed_item(item: Any, kinds: tuple[Any, ...]) -> Any:
    """One item of a container read back: a map's pair with each side dressed by its own
    kind, and a one-kind item dressed as itself."""
    if len(kinds) == 2:
        first, second = tuple(item)[:2]
        return (_dressed_half(first, kinds[0]), _dressed_half(second, kinds[1]))
    return _dressed_half(item, kinds[0])


#: A container read back with its class-typed items dressed, for whatever reads one - a
#: branch's value, as a key's is.
items_dressed = _items_dressed


def _dressed_half(half: Any, kind: Any) -> Any:
    """One side of an item: a nested container dressed through its own items, a class read as
    its members made the object the layer knows - a ``TNamed`` inside a map, as a key of its
    own comes back - and anything else the pyroot object the engine's object stands for: a
    histogram inside a map comes back the same ``TH1F`` its own key would answer.
    """
    spelled = str(getattr(kind, "__cpp_name__", "")) or str(
        getattr(type(half), "__cpp_name__", "")
    )
    nested = _items_dressed(spelled, half)
    if nested is not half:
        return nested
    if isinstance(half, Mapping):
        made = from_members(spelled, half) or made_from(spelled, half)
        return half if made is None else made
    return wrap(half)


class _Noting:
    """A writable xrdroot directory that notes, as a key of its owner, each tree made in it."""

    def __init__(self, writable: Any, owner: TDirectoryFile) -> None:
        self._writable, self._owner = writable, owner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._writable, name)

    def tree(self, name: str, *args: Any, **kwargs: Any) -> Any:
        """``tree``: the tree made as the writable directory makes it, and its key noted."""
        made = self._writable.tree(name, *args, **kwargs)
        held = self._owner._list.FindObject(name)
        classname = held.ClassName() if held is not None else "TTree"
        self._owner._note_key(name, str(kwargs.get("title") or ""), classname)
        return made


def _inherits(obj: Any, kind: str) -> bool:
    return bool(hasattr(obj, "InheritsFrom") and obj.InheritsFrom(kind))


def _file_title(reading: Any) -> str:
    """The title a file was written with, from the key in front of its own record."""
    from ...buffer import Buffer
    from ...file import Key

    source = reading._source
    begin = struct.unpack(">i", source.read(8, 4))[0]
    nbytes = struct.unpack(">i", source.read(begin, 4))[0]
    return str(Key(Buffer(source.read(begin, min(nbytes, 512)))).title)


#: The bytes of a file's own header a walk reads first: ``root``, the version, and where the
#: first record, the last byte, the free segments and the streamer info lie.
WALK_FRONT = 64

#: What a walk reads at each record: one key header with its class name, name and title, and
#: the start of the record after it - ``TKeyMapIterable::TIterator::Next``'s own buffer.
WALK_HEADER = 512


def _key_strings(chunk: bytes, at: int) -> list[str]:
    """The three counted strings of a key, from ``at`` on in ``chunk``: class, name, title.

    A length of ``0xFF`` introduces a longer string, whose length is the four bytes after
    it - ``TString::ReadBuffer``'s own escape, which a long title needs - and a string that
    would run past what was read is cut where the buffer ends, as ROOT cuts it.
    """
    found: list[str] = []
    for _ in range(3):
        if at >= len(chunk):
            found.append("")
            continue
        length = chunk[at]
        at += 1
        if length == 0xFF:
            length = int.from_bytes(chunk[at : at + 4], "big")
            at += 4
        length = max(0, min(length, len(chunk) - at))
        found.append(chunk[at : at + length].decode("utf-8", "surrogateescape"))
        at += length
    return found


class _TKeyWalk:
    """``ROOT::Detail::TKeyMapIterable``: a file's own records, walked from its first byte.

    A file is walked by its bytes rather than by the key lists they hold, which is how a
    test finds a record no list names: ROOT reads a key header wherever one starts and
    steps over the record it introduces, so an RNTuple's unlisted ``RBlob``s turn up, and so
    does the room a deleted record left - stated on disk as a negative length, which a walk
    reports as a gap of its size.
    """

    def __init__(self, handle: Any) -> None:
        self._handle = handle
        self._seek_free = -1
        self._seek_info = -1
        self._seek_keys = -1

    def read(self, at: int, size: int) -> bytes:
        """``size`` bytes of the file from ``at``, or fewer where the file has fewer."""
        self._handle.seek(int(at))
        return bytes(self._handle.read(int(size)))

    def nodes(self) -> list[Any]:
        """What the walk found, in the order it lies: keys, and the gaps between them."""
        from .rangecast import TKeyMapNode

        front = self.read(0, WALK_FRONT)
        if len(front) < WALK_FRONT or not front.startswith(b"root"):
            return []
        begin, end = struct.unpack_from(">ii", front, 8)
        self._seek_free = struct.unpack_from(">i", front, 16)[0]
        self._seek_info = struct.unpack_from(">i", front, 37)[0]
        self._seek_keys = self._keys_at(begin, struct.unpack_from(">i", front, 28)[0])
        found: list[Any] = []
        at = begin
        while begin <= at < end:
            chunk = self.read(at, self._step(at, end))
            nbytes = int.from_bytes(chunk[0:4], "big", signed=True)
            if nbytes == 0:
                found.append(TKeyMapNode(at, TKeyMapNode.kError))
                break
            if nbytes < 0:
                found.append(TKeyMapNode(at, TKeyMapNode.kGap, -nbytes))
                at -= nbytes
                continue
            found.append(self._key(at, nbytes, chunk))
            at += nbytes
        return found

    def _step(self, at: int, end: int) -> int:
        """How much a walk reads at ``at``: a header's worth, or what is left of the file."""
        if at + WALK_HEADER >= end:
            return max(end - at - 1, 1)
        return WALK_HEADER

    def _keys_at(self, begin: int, nbytes_name: int) -> int:
        """Where the top directory's key list lies: the ``fSeekKeys`` its own record keeps.

        ROOT reads that record's payload - its version, its two timestamps, the sizes of the
        key list and of the record's own name, then the three offsets - to know where the
        keys are and, through that, to name the record holding them.
        """
        info = self.read(begin + nbytes_name, 40)
        wide = int.from_bytes(info[0:2], "big", signed=True) > 1000
        return int.from_bytes(info[34:42] if wide else info[26:30], "big", signed=True)

    def _key(self, address: int, nbytes: int, chunk: bytes) -> Any:
        """The key stated at ``address``, whose record takes ``nbytes`` bytes in all."""
        from .rangecast import TKeyMapNode

        node = TKeyMapNode(address, TKeyMapNode.kKey, nbytes)
        node.fKeyVersion = int.from_bytes(chunk[4:6], "big", signed=True)
        node.fObjLen = int.from_bytes(chunk[6:10], "big", signed=True)
        node.fDatime = int.from_bytes(chunk[10:14], "big", signed=True)
        node.fKeyLen = int.from_bytes(chunk[14:16], "big", signed=True)
        node.fCycle = int.from_bytes(chunk[16:18], "big", signed=True)
        wide = node.fKeyVersion > 1000
        if wide:
            node.fSeekKey = int.from_bytes(chunk[18:26], "big", signed=True)
            node.fSeekPdir = int.from_bytes(chunk[26:34], "big", signed=True)
        else:
            node.fSeekKey = int.from_bytes(chunk[18:22], "big", signed=True)
            node.fSeekPdir = int.from_bytes(chunk[22:26], "big", signed=True)
        names = _key_strings(chunk, 34 if wide else 26)
        node.fClassName, node.fKeyName, node.fKeyTitle = self._named(address, names)
        return node

    def _named(self, address: int, names: list[str]) -> list[str]:
        """A key's class, name and title, with the names ROOT gives a file's own records.

        The record holding the free segments, the streamer info or the key list is written
        without a class name - ROOT makes a dummy key of its own there - so ROOT names each
        by where it lies, which is what ``TFile::Map`` prints.
        """
        if address == self._seek_free:
            names[0] = "FreeSegments"
        elif address == self._seek_info:
            names[0] = "StreamerInfo"
        elif address == self._seek_keys:
            names[0] = "KeysList"
        return names


class _TKeyMapIter:
    """An iterator over a ``WalkTKeys`` result: ``++``, ``*it`` and ``it->field`` as C++
    spells them, and ordinary Python iteration for a script."""

    __slots__ = ("_nodes", "_at")

    def __init__(self, nodes: list[Any], at: int) -> None:
        self._nodes, self._at = nodes, at

    def __iter__(self) -> _TKeyMapIter:
        return self

    def __next__(self) -> Any:
        if self._at >= len(self._nodes):
            raise StopIteration
        self._at += 1
        return self._nodes[self._at - 1]

    def __iadd__(self, step: int) -> _TKeyMapIter:
        self._at += int(step)
        return self

    def __deref__(self) -> Any:
        return self._nodes[self._at]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._nodes[self._at], name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _TKeyMapIter):
            return NotImplemented
        return self._nodes is other._nodes and self._at == other._at

    def __ne__(self, other: object) -> bool:
        same = self.__eq__(other)
        return NotImplemented if same is NotImplemented else not same


class _TKeyMap:
    """What ``TFile::WalkTKeys`` answers: the nodes a walk found, in the order it found them.

    ROOT's is an input range, so a macro may iterate it or name its ``begin`` and ``end``;
    both are here, the second as an iterator just past the last node.
    """

    def __init__(self, nodes: list[Any]) -> None:
        self._nodes = list(nodes)

    def __iter__(self) -> Any:
        return iter(self._nodes)

    def __len__(self) -> int:
        return len(self._nodes)

    def __getitem__(self, index: Any) -> Any:
        return self._nodes[index]

    def begin(self) -> Any:
        """``begin``: an iterator at the walk's first node."""
        return _TKeyMapIter(self._nodes, 0)

    def end(self) -> Any:
        """``end``: an iterator just past the last node, as C++'s end iterator is."""
        return _TKeyMapIter(self._nodes, len(self._nodes))

    def __repr__(self) -> str:
        return f"<ROOT::Detail::TKeyMapIterable of {len(self._nodes)}>"


def _scanned(name: str) -> float:
    """``TFile::GetCompressionFactor`` of the file at ``name`` on disk, or 1 for none."""
    from ...file import Source, record_sizes, single

    if not (_local(name) and os.path.exists(name)):
        return 1.0
    with open(name, "rb") as handle:
        front = handle.read(100)
        if not front.startswith(b"root"):
            return 1.0
        begin = struct.unpack_from(">i", front, 8)[0]
        stored, unpacked = record_sizes(Source(handle, name, owned=False), begin,
                                        os.path.getsize(name))  # fmt: skip
    return single(unpacked / stored)


def _exists(name: str) -> bool:
    """Is there a file at ``name`` already? Asked only of a local one; a URL is taken to be."""
    if not _local(name):
        return True
    return os.path.exists(name[7:] if name.startswith("file://") else name)


def _local(name: str) -> bool:
    return "://" not in name or name.startswith("file://")


def _fetched(name: str) -> Any:
    """What a file is read from: its path, or - for a URL - the bytes fetched from it."""
    return io.BytesIO(fetch(name)) if is_remote(name) else name


#: The bytes ROOT reads of a file to tell a ROOT file from what is not one: ``kBEGIN`` bytes
#: before the first record and the 200 after it, one ``SysRead`` of ``TFile::Init``.
HEADER = 300


def _spoken(name: str) -> str:
    """What ROOT's ``TFile::TFile`` messages name a file by.

    ``gSystem->ExpandPathName`` makes a local path absolute before the file is opened, and ROOT
    complains about the absolute name - ``file /here/x.root does not exist`` - while the file
    itself keeps the name it was given, which is what ``GetName`` answers.
    """
    return os.path.abspath(name) if _local(name) else name


def _not_a_root_file(name: str) -> None:
    """ROOT's complaints about a file that is not one, in the words ``TFile::Init`` uses.

    It reads :data:`HEADER` bytes: a read that fails outright is a ``SysError`` naming the
    system's reason, one that comes back short says how many bytes there were, and one that
    is whole but does not begin with ``root`` is a file that is not a ROOT file. Its words
    are the file's own name, as ``GetName`` answers it rather than as the path was made
    absolute.
    """
    if _local(name) and os.path.isdir(name):
        message("SysError", "TFile::ReadBuffer", "error reading from file %s %s", name,
                os.strerror(errno.EISDIR))  # fmt: skip
        message("Error", "TFile::Init", "%s failed to read the file type data.", name)
        return
    size = os.path.getsize(name) if _local(name) and os.path.exists(name) else 0
    if size < HEADER:
        message("Error", "TFile::ReadBuffer",
                "error reading all requested bytes from file %s, got %d of %d", name, size, HEADER)
        message("Error", "TFile::Init", "%s failed to read the file type data.", name)
        return
    message("Error", "TFile::Init", "%s not a ROOT file", name)


class TFileOpenHandle(TNamed):
    """``TFileOpenHandle``: a file ``AsyncOpen`` was asked to open, opened by ``Open``."""

    def __init__(
        self, name: Any = "", option: Any = "READ", ftitle: Any = "", compress: int = 101
    ) -> None:
        super().__init__(str(name), str(ftitle))
        self._args = (str(name), option, ftitle, compress)


class TFile(TDirectoryFile):
    """``TFile``: a ROOT file - read, made anew, or added to - and the directory at its top."""

    CLASS_TITLE = "ROOT file"

    #: ``TFile::EStatusBits::k630forwardCompatibility``: forward-compatibility flag for v6.30.
    k630forwardCompatibility = 1 << 16

    #: ``TFile::fgReadaheadSize``: one setting for every file, as ROOT's static is.
    _readahead_size = READAHEAD_SIZE
    #: ``TFile::EStatusBits``: the bit of a file an error was made writing. An error raises here,
    #: so nothing sets it.
    kWriteError = 1 << 14

    def __init__(
        self,
        fname: Any = "",
        option: Any = "READ",
        ftitle: Any = "",
        compress: int = DEFAULT_COMPRESSION,
    ) -> None:
        name = expanded(fname)
        raw_opt = str(option).upper().strip()
        if is_remote(name) and _write_mode(str(option)):  # ROOT's own refusal of this call
            raise _refused_write(name, option)
        super().__init__(name, str(ftitle))
        self._option = MODES.get(raw_opt, "READ")
        self._compress = int(compress)
        self._reading: Any = None
        self._writing: Any = None
        self._cache_read: Any = None
        self._cache_reads: list[tuple[Any, Any]] = []
        self._zombie = False
        self._uuid: Any = None
        #: ``fOffset``: where the next ``ReadBuffer`` reads, which ``Seek`` moves.
        self._offset = 0
        #: ``fBytesWrite`` as the file was closed with it.
        self._bytes_written = 0
        self._apply_env_bits()
        self._open(name)
        if self._zombie and from_script():  # PyROOT's pythonization of the constructor
            raise OSError(f"Failed to open file {name}")
        if not self._zombie:
            self._register(raw_opt != "READ_WITHOUT_GLOBALREGISTRATION")

    def _apply_env_bits(self) -> None:
        """Apply ``TFile`` status bits requested via ``gEnv`` (e.g. v6.30 forward compatibility)."""
        from .environ import gEnv

        if int(gEnv.GetValue("TFile.v630forwardCompatibility", 0)):
            self.SetBit(self.k630forwardCompatibility)

    def _register(self, globally: bool) -> None:
        """Register an opened file in ``gROOT`` (unless opted out) and make it current."""
        if globally:
            from .troot import gROOT

            gROOT.GetListOfFiles().Add(self)
        _OPEN[id(self)] = self
        self.cd()

    def GetUUID(self) -> Any:
        """``TFile::GetUUID()``: the file's UUIDv4, generated lazily on first access."""
        if self._uuid is None:
            from .uuids import TUUID

            self._uuid = TUUID.UUIDv4()
        return self._uuid

    def _open(self, name: str) -> None:
        """Open the file the way the mode says, or leave a zombie with ROOT's error."""
        exists = _exists(name)
        mode = self._option
        if mode == "CREATE" and exists:
            message("Error", "TFile::TFile", "file %s already exists", _spoken(name))
            self._zombie = True
            return
        if mode == "READ" or (mode == "UPDATE" and exists):
            self._read_file(name)
        if not self._zombie and mode != "READ":
            self._write_file(name, exists and mode == "UPDATE")

    def _read_file(self, name: str) -> None:
        from ...file import open_root

        try:
            self._reading = open_root(_fetched(name))
        except (OSError, ValueError, ROOTError) as why:
            if isinstance(why, FileNotFoundError):
                message("Error", "TFile::TFile", "file %s does not exist", _spoken(name))
            else:
                _not_a_root_file(name)
            self._zombie = True
            return
        if not self.GetTitle():
            self.SetTitle(_file_title(self._reading))
        self._keys_from(self._reading)
        _note_layouts(self._reading)

    def _write_file(self, name: str, updating: bool) -> None:
        try:
            self._make_file(name, updating)
        except OSError as why:  # a directory that is not there, a file that may not be written
            message("SysError", "TFile::TFile", "file %s can not be opened %s", _spoken(name),
                    os.strerror(why.errno or 0))  # fmt: skip
            self._zombie = True

    def _make_file(self, name: str, updating: bool) -> None:
        """The file itself, for the writer ``"RECREATE"`` and ``"UPDATE"`` write through."""
        from ...writer import create
        from ...wupdate import update

        if updating:
            self._writing = update(name)
        else:
            algorithm, level = _compression(self._compress)
            self._writing = create(
                name, title=self.GetTitle(), compression=algorithm, level=level, label=name
            )
        self._writer = self._writing

    @staticmethod
    def Open(
        name: Any, option: Any = "READ", ftitle: Any = "", compress: int = 101, netopt: int = 0
    ) -> Any:
        """``TFile::Open``: the file, or ``None`` - a null pointer - if it would not open.

        ``name`` may be what ``AsyncOpen`` gave, which opens now as it was asked to then,
        and it may be an ``http`` or ``https`` URL, which is a :class:`TWebFile` here as it
        is a web file in ROOT."""
        if isinstance(name, TFileOpenHandle):
            name, option, ftitle, compress = name._args
        if wants_cache(option):
            name, option = cached(str(name)), "READ"
            if name is None:
                return None
        text = str(name)
        if "#" in text:
            return _open_archive_member(text)
        handlers("TFile")
        made = _opener(text)(name, option, ftitle, compress)
        if made.IsZombie():
            return None
        _gone_into(made)
        return made

    @staticmethod
    def SetCacheFileDir(
        cacheDir: Any, operateDisconnected: bool = True, forceCacheread: bool = False
    ) -> bool:
        """``TFile::SetCacheFileDir``: where ``"CACHEREAD"`` keeps the remote files it reads."""
        return set_directory(cacheDir, operateDisconnected, forceCacheread)

    @staticmethod
    def GetCacheFileDir() -> str:
        """``TFile::GetCacheFileDir``: that directory, or an empty string while there is none."""
        return str(CACHE["directory"])

    @staticmethod
    def AsyncOpen(
        name: Any, option: Any = "READ", ftitle: Any = "", compress: int = 101, netopt: int = 0
    ) -> TFileOpenHandle:
        """``TFile::AsyncOpen``: a handle to open the file with later, by ``TFile::Open``."""
        return TFileOpenHandle(name, option, ftitle, compress)

    @staticmethod
    def Cp(src: Any, dst: Any, progressbar: Any = True, buffersize: Any = 1000000) -> bool:
        """``TFile::Cp(src, dst)``: a file - here, or at an ``http`` or ``https`` URL - copied
        to ``dst``; ``false``, with ROOT's error, when it cannot be read; the progress bar
        ROOT draws on the standard error, at its end."""
        from ...remote import fetch

        name = str(src)
        try:
            data = fetch(name)
        except OSError as why:  # a connection refused or a file missing alike
            message("Error", "TFile::Cp", "cannot open source file %s: %s", name, str(why))
            return False
        Path(str(dst)).write_bytes(data)
        if progressbar:
            sys.stderr.write(f"[TFile::Cp] Total {len(data) / 1048576:.2f} MB\t|"
                             f"{'=' * 20}| 100.00 % \r\n")  # fmt: skip
        return True

    # -- what it is -----------------------------------------------------------------------

    def GetFile(self) -> Any:
        return self

    def WriteProcessID(self, pid: Any) -> int:
        """``WriteProcessID``: the file's index for the process ``pid`` - its ``ProcessID``
        record written now if the file has none - or -1 for a file not being written.

        ``pid`` is the process itself - another file's, for a clone copying references: the
        record written is of the process the reference was numbered against.
        """
        writer = self._writable()
        if writer is None:
            return -1
        from .references import TProcessID

        held = pid if pid is not None else TProcessID.GetPID()
        return int(writer.process_index(held.GetTitle(), held.GetUniqueID()))

    def ReadProcessID(self, index: int) -> Any:
        """``ReadProcessID``: the process the file's ``ProcessID{index}`` names, as the session
        has it, or ``None`` if the file has none of that index."""
        return file_process(self, int(index))

    def IsZombie(self) -> bool:
        return self._zombie

    def IsOpen(self) -> bool:
        return not self._zombie and (self._reading is not None or self._writing is not None)

    def GetOption(self) -> str:
        """``GetOption``: ``READ``, ``UPDATE`` - or ``CREATE``, which ``RECREATE`` is once done."""
        return "CREATE" if self._option == "RECREATE" else self._option

    def GetSize(self) -> int:
        """``GetSize``: the file's size in bytes, as it is now; of one on a server, as it says."""
        name = self.GetName()
        if _local(name) and os.path.exists(name):
            return os.path.getsize(name)
        return -1 if self._reading is None else int(getattr(self._reading, "end", -1))

    def GetEND(self) -> int:
        """``GetEND``: where the next record goes - the end of what is written, while it is."""
        return int(self._writing._out.size) if self._writing is not None else self.GetSize()

    def WalkTKeys(self) -> Any:
        """``WalkTKeys``: every record the file's bytes hold, in the order they lie.

        A file is walked rather than listed, so what a key list does not name is found too:
        an RNTuple's header, footer and pages are unlisted ``RBlob`` records, and a record
        deleted from an ``UPDATE`` file leaves a gap the walk reports. ``TFile::Map`` prints
        this walk, and a test that wants to know where a write put something - and what it
        compressed it with - reads the bytes through it.
        """
        return _TKeyMap(self._walked_keys())

    def _walked_keys(self) -> list[Any]:
        """The nodes of one walk of this file's bytes, read where the file lies now."""
        handle, owned = self._walk_handle()
        try:
            return _TKeyWalk(handle).nodes()
        finally:
            if owned:
                handle.close()

    def _walk_handle(self) -> tuple[Any, bool]:
        """What a walk reads: the handle the file was opened through, and whether to close it.

        A file opened for reading is read through the same bytes a tree of it is, so what a
        walk sees is what a reader would; one that is not open on anything - a zombie - has
        no bytes to walk.
        """
        source = getattr(self._reading, "_source", None)
        if source is not None:
            return source.handle, False
        name = self.GetName()
        if os.path.exists(name):
            return open(name, "rb"), True
        raise UnsupportedFeatureError(
            f"walking the keys of {name} needs the file's bytes, and this file is not open "
            "on any: open it with TFile.Open, and a URL is walked from what was fetched."
        )

    def Seek(self, offset: Any, pos: Any = 0) -> int:
        """``Seek``: where the next ``ReadBuffer`` reads - ``kBeg`` 0, ``kCur`` 1, ``kEnd`` 2.

        ROOT answers the new offset, and so does this, because a test that patches a file
        where an anchor pointed seeks there and reads the bytes it finds.
        """
        start = {0: 0, 1: self._offset, 2: self.GetSize()}.get(int(pos))
        if start is None:
            raise ValueError(
                f"Seek takes 0 for the beginning of the file, 1 for where it is now and 2 "
                f"for its end, not {pos}"
            )
        self._offset = max(0, start + int(offset))
        return self._offset

    def ReadBuffer(self, buf: Any, *args: Any) -> bool:
        """``ReadBuffer(buf, len)`` or ``(buf, pos, len)``: bytes of the file into ``buf``.

        The answer is ROOT's: ``kTRUE`` - ``True`` - when the bytes could not be read, and
        ``kFALSE`` when they were, so a caller tests it exactly as ROOT's callers do. The
        read leaves the offset past the bytes, as ROOT's ``fOffset`` does.
        """
        if len(args) not in (1, 2):
            raise TypeError(
                "ReadBuffer takes a buffer and a length, or a buffer, a position and a length"
            )
        at, count = (self._offset, int(args[0])) if len(args) == 1 else (
            int(args[0]), int(args[1]))  # fmt: skip
        handle, owned = self._walk_handle()
        try:
            handle.seek(at)
            data = bytes(handle.read(max(count, 0)))
        finally:
            if owned:
                handle.close()
        if len(data) != count:
            message(
                "Error", "TFile::ReadBuffer",
                "error reading all requested bytes from file %s, got %d of %d",
                self.GetName(), len(data), count,
            )  # fmt: skip
            return True
        self._offset = at + count
        return _stored(buf, data, "TFile::ReadBuffer")

    def GetVersion(self) -> int:
        return int(getattr(self._reading, "version", 64101))

    def GetCompressionSettings(self) -> int:
        if self._writing is not None:
            return int(self._writing._codes)
        return int(getattr(self._reading, "compression", DEFAULT_COMPRESSION))

    def GetBytesWritten(self) -> int:
        """``GetBytesWritten``: every byte sent to the file so far, the header each time over."""
        return self._written_now() if self._writing is not None else self._bytes_written

    def _written_now(self) -> int:
        """``fBytesWrite`` of the file being written: what its output has counted."""
        return int(getattr(getattr(self._writing, "_out", None), "written", 0))

    def GetCompressionFactor(self) -> float:
        """``GetCompressionFactor``: the bytes the file's records would take unpacked over the
        bytes they take - ROOT's walk of its records, key header by key header from
        ``fBEGIN``, in single precision. A file being written counts every record it has
        made, sent out yet or not, as ROOT's own open file does; a closed one is walked on
        disk as it is now, and a missing or no-longer-ROOT file answers 1."""
        held = self._writing if self._writing is not None else self._reading
        if held is not None:
            return float(held.compression_factor())
        return _scanned(self.GetName())

    def GetCompressionLevel(self) -> int:
        return self.GetCompressionSettings() % 100

    def GetCompressionAlgorithm(self) -> int:
        return self.GetCompressionSettings() // 100

    def SetCompressionAlgorithm(self, algorithm: int = 0) -> None:
        """``SetCompressionAlgorithm``: change the compression algorithm, keeping the level."""
        level = self.GetCompressionLevel()
        self.SetCompressionSettings(max(0, int(algorithm)) * 100 + level)

    def SetCompressionLevel(self, level: int = 1) -> None:
        """``SetCompressionLevel``: what is written from now on, at this level."""
        algorithm = self.GetCompressionAlgorithm()
        self.SetCompressionSettings(algorithm * 100 + max(0, min(int(level), 99)))

    def SetCompressionSettings(self, settings: int = DEFAULT_COMPRESSION) -> None:
        """``SetCompressionSettings``: what is written from now on, by algorithm and level."""
        self._compress = int(settings)
        if self._writing is not None:
            file = self._writing._file
            file._algorithm, file._level = _compression(self._compress)

    @staticmethod
    def GetReadaheadSize() -> int:
        """``GetReadaheadSize``: how far ahead a batch of blocks is read, for every file."""
        return TFile._readahead_size

    @staticmethod
    def SetReadaheadSize(bufsize: int = READAHEAD_SIZE) -> None:
        """``SetReadaheadSize``: how far ahead a batch of blocks is read, for every file.

        A cache that asks for several blocks at once has them read in one go while they fit
        in this many bytes; 0 turns that batching off, which a test measuring single reads
        asks for.
        """
        TFile._readahead_size = int(bufsize)

    def GetCacheRead(self, tree: Any = None) -> Any:
        """``GetCacheRead``: the cache this file reads blocks through, or ``None`` as ROOT's
        null pointer when it has none.

        A tree cache belongs to one tree and answers only for it; the last cache set on the
        file is the default that every other tree reads through, as in ROOT.
        """
        if tree is not None:
            for held, cache in self._cache_reads:
                if held is tree:
                    return cache
            return self._cache_read
        if self._cache_read is None and len(self._cache_reads) == 1:
            return self._cache_reads[0][1]
        return self._cache_read

    def SetCacheRead(self, cache: Any, tree: Any = None, action: Any = None) -> None:
        """``SetCacheRead``: read blocks through ``cache`` from now on, for ``tree`` alone when
        one is named, else for the file - and that cache becomes the file's default one.

        ``action`` is ROOT's ``ECacheAction``, which tells a displaced cache whether to let go
        of the file; xrdroot's caches read through the file they were given, so it is kept for
        the signature and changes nothing.
        """
        if tree is not None:
            self._cache_reads = [
                (held, held_cache) for held, held_cache in self._cache_reads if held is not tree
            ]
            if cache is not None:
                self._cache_reads.append((tree, cache))
        self._cache_read = cache

    def _cache_stat(self, attr: str) -> int:
        caches = [cache for _, cache in self._cache_reads]
        if self._cache_read is not None and self._cache_read not in caches:
            caches.append(self._cache_read)
        seen: set[int] = set()
        total = 0
        for cache in caches:
            reads = getattr(cache, "_reads", None)
            if reads is not None and id(reads) not in seen:
                seen.add(id(reads))
                total += int(getattr(reads, attr))
        return total

    def GetReadCalls(self) -> int:
        """``GetReadCalls``: file read transactions observed through this file's caches."""
        return self._cache_stat("calls")

    def GetBytesRead(self) -> int:
        """``GetBytesRead``: total bytes read through this file's caches."""
        return self._cache_stat("bytes")

    def GetBytesReadExtra(self) -> int:
        """``GetBytesReadExtra``: extra bytes read beyond requested spans."""
        return 0

    def ReadTObject(self, obj: Any, keyname: str, cycle: str = "") -> int:
        """``TFile::ReadTObject``: read key ``keyname`` into existing object ``obj``."""
        del cycle
        found = self.Get(str(keyname))
        if found is None:
            return 0
        if hasattr(obj, "_source") and hasattr(found, "_source"):
            obj._source = found._source
            obj._store = None
            obj._name = found._name
            obj._title = found._title
            obj._directory = self
            obj._changed()
        return 1

    def Flush(self) -> None:
        """``Flush``: records go out as they are written."""

    def SumBuffer(self, bufsize: int) -> None:
        """``SumBuffer``: note the size of a record, for the mean and spread of them ROOT keeps
        in a file's ``fSumBuffer``; here the records themselves say how long they are."""

    def GetStreamerInfoList(self) -> Any:
        """``GetStreamerInfoList()``: ``TStreamerInfo`` entries read or written by this file."""
        return _streamer_info_list(self)

    def ShowStreamerInfo(self) -> None:
        """``ShowStreamerInfo``: every layout the file describes its classes by, printed."""
        self.GetStreamerInfoList().ls()

    def Map(self, option: str = "") -> None:
        """``Map``: every record of the file, in order, with its place, length and class."""
        print_map(self._reading, option)

    def ls(self, option: str = "") -> None:
        """``TFile::ls``: the file, and what it holds; a file that would not open lists nothing."""
        if self._zombie:
            return
        print(f"{Indent.text()}{self.ClassName()}**\t\t{self.GetName()}\t{self.GetTitle()}")
        Indent.deeper()
        try:
            super().ls(option)
        finally:
            Indent.deeper(-1)

    def Close(self, option: str = "") -> None:
        """``Close``: the file finished and let go; what was in memory here is forgotten."""
        if not self.IsOpen():
            return
        super().Close(option)
        for held in (self._writing, self._reading):
            if held is not None:
                held.close()
        if self._writing is not None:
            self._bytes_written = self._written_now()
        self._writing = self._reading = None
        from .troot import gROOT

        gROOT.GetListOfFiles().Remove(self)
        _OPEN.pop(id(self), None)
        forget_file(self)
        release_processes(self)

    def _destruct(self) -> None:
        """A file on a macro's stack, as its scope ends: closed, as ROOT's destructor does."""
        self.Close()

    def __enter__(self) -> TFile:
        return self

    def __exit__(self, *exc: object) -> None:
        self.Close()

    def __bool__(self) -> bool:
        return not self._zombie


#: The files still open, to be closed when the program ends as ROOT closes them, by the
#: identity of each - a dictionary and not a list, because a program that opens thousands of
#: files and closes none of them (a gtest that holds each file in a ``std::unique_ptr`` and
#: never destructs it) makes a scan of this list cost more at every close than the close does.
_OPEN: dict[int, TFile] = {}


@atexit.register
def _close_all() -> None:
    for opened in list(_OPEN.values()):
        opened.Close()


class _ValueObject:
    """A value handed to a file with the name of its class, as ``WriteObjectAny`` hands one:
    it streams itself by that name, ROOT's layout of the value - a ``complex<float>``'s two
    numbers - which nothing of its Python type could be described by."""

    def __init__(self, classname: str, value: Any) -> None:
        self.classname = classname
        self.value = value
        self.title = ""

    def root_payload(
        self, keylen: int
    ) -> tuple[bytes, tuple[str, ...], dict[tuple[str, int], bytes]]:
        """The value's bytes as ROOT writes them, the ROOT classes they reach, and the
        descriptions of the class they are written by."""
        catalogue: Catalogue = catalogue_for(self.classname)
        buf = WBuffer()
        plain = plain_value(self.value, self.classname, catalogue)
        write_value(buf, self.classname, plain, catalogue)
        carried = {
            (name, version): info_entry(name, sum_, version, elements)
            for name, (sum_, version, elements) in catalogue.entries().items()
        }
        return bytes(buf.data), tuple(catalogue.used), carried


#: One item's own key payload: its bytes, the ROOT classes they reached, and the descriptions
#: of the classes those reached bytes were written by.
_Payload = tuple[bytes, tuple[str, ...], dict[tuple[str, int], bytes]]


class _CollectionKey:
    """A standard container written as a file's key: ROOT writes its length and then each item.

    Measured on the 6.40 oracle, ``WriteObject(&v, "vecint")`` of a three-int ``std::vector`` is
    the key ``vecint`` with an **empty title**, the class ``vector<int>``, and the bytes
    ``00 00 00 03 | 00 00 00 00 00 00 00 0a 00 00 00 14`` - a count and then the values, with no
    byte count and no version, which an *entry* of a branch of the same container carries. A
    ``std::map``'s item is a key and then its value, and a string is a one-byte length and then
    its characters; an empty container is the four bytes of a zero.
    """

    def __init__(
        self,
        classname: str,
        items: list[Any],
        described: str | None = None,
        kinds: tuple[Any, ...] | None = None,
        writer: Any = None,
    ) -> None:
        self.classname = classname
        self.items = items
        self.described = described
        self.kinds = kinds
        self._writer = writer
        self.title = ""

    @staticmethod
    def of(obj: Any, called: str, writer: Any = None) -> _CollectionKey | None:
        """``obj`` as the key its container class makes, or ``None`` for anything else.

        An item that is neither a number nor a string is the record its own class streams -
        which is what a ``std::complex<double>`` measures on the 6.40 oracle, what
        :class:`_ValueObject` writes for one described value on its own, and what a class
        the layer knows - a histogram, a ``TNamed`` - or a nested container is handed to a
        file as, the same bytes its own key would hold. A container whose items are classes
        this program can describe and the writer cannot stream is refused by name, by the
        sentence of whichever route the item reaches.
        """
        spelled = str(getattr(type(obj), "__cpp_name__", ""))
        if not _a_container_object(obj, spelled):
            return None
        listed = _kinds_of(_class_of(spelled))
        numbers = [_number(one) for one in listed]
        if numbers == [None]:
            # One kind, and it is a class: every item is the record that class streams, which
            # the value path writes for one such value on its own.
            return _object_key(obj, spelled, listed[0], writer)
        if None in numbers:
            # A map: each item is a key and a value, and a value that is no number is the
            # record its own class streams - measured on the oracle's ``map<int,TH1F>``.
            return _mapped_key(obj, spelled, listed, writer)
        return _numbers_key(obj, spelled, listed)

    def root_payload(
        self, keylen: int
    ) -> tuple[bytes, tuple[str, ...], dict[tuple[str, int], bytes]]:
        """The key's bytes, the ROOT classes it reaches, and their descriptions."""
        if self.kinds is not None:
            return self._mapped_payload(keylen)
        if self.described is not None:
            return self._object_payload(keylen)
        return self._number_payload(), (), {}

    def _object_payload(
        self, keylen: int
    ) -> tuple[bytes, tuple[str, ...], dict[tuple[str, int], bytes]]:
        """One record per item, each the whole class as its own key would hold it.

        The key counts them and adds no head of its own, which is what the 6.40 oracle put in a
        ``list<complex<double> >`` key byte for byte - and what it puts in a ``set<TH1F>``
        key, where each item is the record the histogram streams for itself.
        """
        assert self.described is not None
        written = [self._value_payload(item, None, keylen) for item in self.items]
        return self._joined(struct.pack(">I", len(self.items)), written)

    def _mapped_payload(
        self, keylen: int
    ) -> _Payload:
        """A map's items: each key's bytes and then the record its value's class streams,
        which is what the oracle's ``map<int,TH1F>`` key holds for every item."""
        assert self.kinds is not None
        written = [
            self._one_half(kind, half, keylen)
            for item in self.items
            for kind, half in zip(self.kinds, tuple(item)[:2], strict=True)
        ]
        return self._joined(struct.pack(">I", len(self.items)), written)

    def _one_half(
        self, kind: Any, half: Any, keylen: int
    ) -> _Payload:
        """One side of a map's item: its own bytes as a number or a string, or - for the
        side that is a class - the record that class streams, as :meth:`_value_payload`
        writes one."""
        if _number(kind) is not None:
            return _item(kind, half), (), {}
        return self._value_payload(half, kind, keylen)

    def _value_payload(
        self, item: Any, kind: Any, keylen: int
    ) -> _Payload:
        """One item that is neither a number nor a string: a nested container as its own
        key payload, an object the layer knows as the record the writer streams for it -
        which is the bytes its own key would hold - or a described value, as
        :class:`_ValueObject` writes one on its own."""
        nested = _CollectionKey.of(item, "", self._writer)
        if nested is not None:
            return nested.root_payload(keylen)
        made = recorded(item, self._writer)
        if made is not item:  # the layer knows it: an engine object, or a record of members
            return _recorded_payload(made)
        spelled = str(getattr(kind, "__cpp_name__", "")) or self.described or ""
        return _ValueObject(spelled, item).root_payload(keylen)

    def _joined(self, head: bytes, written: list[_Payload]) -> _Payload:
        """The items' bytes behind the count, with the classes they reached and the
        descriptions they carried merged into the one key payload."""
        carried = {key: value for _one, _held, held in written for key, value in held.items()}
        reached = tuple(name for _one, classes, _c in written for name in classes)
        return head + b"".join(one for one, _classes, _carried in written), reached, carried

    def _number_payload(self) -> bytes:
        """Every item as the numbers or strings its container's class holds, as one run each."""
        kinds = _kinds_of(_class_of(self.classname))
        code = _number(kinds[0]) if len(kinds) == 1 else None
        body: bytes
        if code is not None and code != "s":
            # One array for the whole run: a `std::vector<int>` of twenty-five million is one
            # conversion, not twenty-five million `struct.pack`s - `io/TFile/FlipOver` writes
            # nineteen of those into one file.
            body = _np.asarray(self.items, dtype=_BIG_ENDIAN[code]).tobytes()
        else:
            body = b"".join(_key_items(kinds, item) for item in self.items)
        return struct.pack(">I", len(self.items)) + body


#: The ``struct`` code one number of a container's key item takes, by its dtype's name: a key
#: holds the numbers at the width the container's element type has.
NUMBERS: dict[str, str] = {
    "int8": "b", "int16": "h", "int32": "i", "int64": "q",
    "uint8": "B", "uint16": "H", "uint32": "I", "uint64": "Q",
    "float32": "f", "float64": "d", "bool": "?",
}  # fmt: skip


def _class_of(classname: str) -> type:
    """The container class a C++ name is, which :meth:`_CollectionKey.of` has already answered."""
    from ...cppstd import containers

    found = containers.class_for(classname)
    assert found is not None, classname
    return found


def _kinds_of(found: type) -> tuple[Any, ...]:
    """What one item of a container class is: a map's key and its value, and one kind otherwise."""
    pairs = getattr(found, "kinds", None)
    if pairs is not None:
        return tuple(pairs)
    one = getattr(found, "element", None) or getattr(found, "kind", None)
    one = one or getattr(found, "dtype", None)
    return (one,)


#: The dtype a numeric container's items go to the file as, one per ``struct`` code - big-endian,
#: which is how ROOT writes every number into a file.
_BIG_ENDIAN: dict[str, Any] = {
    code: _np.dtype(name).newbyteorder(">")
    for name, code in (
        ("int8", "b"), ("int16", "h"), ("int32", "i"), ("int64", "q"),
        ("uint8", "B"), ("uint16", "H"), ("uint32", "I"), ("uint64", "Q"),
        ("float32", "f"), ("float64", "d"), ("bool", "?"),
    )
}  # fmt: skip


def _a_container(found: type) -> bool:
    """Is this C++ name a standard container, which a key holds as a length and its items?

    Asked of :func:`_kinds_of`, which is what a key's reader actually walks: a factory answers a
    class for ``complex<double>`` too, and that one has no item kind at all.
    """
    return any(one is not None for one in _kinds_of(found))


def _named(obj: Any) -> bool:
    """Whether ``obj`` of ROOT's own says what it is called."""
    return hasattr(obj, "GetName")


def _made_name(obj: Any) -> str:
    """The name a key carries when none is given: the object's own, empty or not, which is what
    ROOT's ``WriteTObject`` takes, and the class it is for a value that has no name at all.
    """
    if not _named(obj):
        return _declared_name(obj)
    return str(obj.GetName())


def _declared_name(obj: Any) -> str:
    """The C++ class ``obj`` is written as: the name its Python class carries, or its own."""
    if type(obj) is str:
        return "string"
    return str(getattr(type(obj), "__cpp_name__", "")) or type(obj).__name__


def _a_container_object(obj: Any, spelled: str) -> bool:
    """Is this object exactly the standard container its own C++ name spells?

    A class a macro declared that *derives* from a container is that class, whose own members
    the declaration path above writes - not the container. A ``complex<double>`` is no container
    either, though the factory answers one: it is written as one object, by the value path.
    """
    from ...cppstd import containers

    found = containers.class_for(spelled)
    return found is not None and _a_container(found) and type(obj) is found


def _numbers_key(obj: Any, spelled: str, listed: tuple[Any, ...]) -> _CollectionKey:
    """A key of a container of numbers or strings: a map's item is its key and then its value."""
    from typing import cast

    return _CollectionKey(
        spelled,
        [tuple(one) if len(listed) > 1 else one for one in cast("Any", obj)],
    )


def _object_key(obj: Any, spelled: str, kind: Any, writer: Any) -> _CollectionKey:
    """A key of a container whose one item kind is a class: each item is that class's record."""
    from typing import cast

    return _CollectionKey(
        spelled,
        list(cast("Any", obj)),
        str(getattr(kind, "__cpp_name__", "")) or None,
        writer=writer,
    )


def _mapped_key(obj: Any, spelled: str, kinds: tuple[Any, ...], writer: Any) -> _CollectionKey:
    """A key of a map whose key or value is a class: each item is its key's bytes and the
    record that class streams for the other side, which is what the 6.40 oracle writes for a
    ``map<int,TH1F>``."""
    return _CollectionKey(spelled, list(obj), None, kinds, writer)


def _recorded_payload(made: Any) -> _Payload:
    """The bytes of an object the layer knows - an engine object the writer streams, or a
    ``Record`` of a core class's members - which is what such an item holds: the same
    payload its own key would carry."""
    if isinstance(made, _Record):
        one, used = record_payload(made.classname, dict(made.members))
        return one, used, {}
    _classname, one, used = object_payload(made)
    return one, used, {}


def _key_items(kinds: tuple[Any, ...], item: Any) -> bytes:
    """One key item as its numbers or strings: a map's key and then its value, or the one kind."""
    if isinstance(item, tuple):
        return b"".join(_item(one, value) for one, value in zip(kinds, item, strict=False))
    return _item(kinds[0], item)


def _number(kind: Any) -> str | None:
    """The ``struct`` code one item of a container of ``kind`` is, or ``None`` for a kind no item
    of a key can be - a class, which ROOT needs a dictionary of the whole collection to write."""
    import numpy as _np

    from ...cppstd.containers import string as text

    if kind is text:
        return "s"
    if isinstance(kind, _np.dtype):
        return NUMBERS.get(_np.dtype(kind).name)
    return None


def _item(kind: Any, value: Any) -> bytes:
    """One item of a container key: its characters behind a one-byte length, or the number."""
    code = _number(kind)
    if code == "s":
        raw = str(value).encode()
        return bytes([len(raw)]) + raw
    assert code is not None, kind
    return struct.pack(">" + code, value)


def _own_classes(obj: Any) -> bool:
    """Whether the record was read as the object it is - the engine's own classes, and a standard
    container, which a key names as its own class (``vector<int>``) and which is that class."""
    from ...cppstd.containers import class_for

    held = class_for(str(getattr(type(obj), "__cpp_name__", "")))
    return _engine_own(obj) or (held is not None and type(obj) is held)


def _engine_own(obj: Any) -> bool:
    """Whether ``obj`` is one of the RooFit or RooStats engine's objects - a workspace read from
    the file - which speak ROOT's API themselves."""
    return type(obj).__module__.startswith(("xrdroot.roofit", "xrdroot.roostats", "pyroofit."))


def _emptied(directory: TDirectoryFile) -> None:
    """``ResetAfterMerge``: the trees here and below emptied, and the keys forgotten.

    The trees keep their branches, so they can be filled again; a directory
    below is made again in the next file, as its first object is written.
    """
    for obj in list(directory._list):
        if hasattr(obj, "InheritsFrom") and obj.InheritsFrom("TTree"):
            obj.Reset()
    directory._keys.clear()
    for below in directory._subdirs.values():
        below._writer = None
        _emptied(below)


class _MemBlock:
    """Minimal ``TMemFile::TMemBlock`` head exposing ``fBuffer`` for zero-copy checks."""

    def __init__(self, buf: Any = None) -> None:
        self.fBuffer = buf


def _unwrap_external(source: Any) -> tuple[Any, Any, int | None]:
    """Unwrap an external buffer (``ZeroCopyView_t``, ``shared_ptr``, vector, or bytes)."""
    if isinstance(source, TMemFile.ZeroCopyView_t):
        return source, source.fStart, source.fSize
    inner = source.get() if callable(getattr(source, "get", None)) else source
    if isinstance(inner, (bytes, bytearray, memoryview)):
        return inner, inner, len(inner)
    if hasattr(inner, "__len__") and hasattr(inner, "__getitem__"):
        return inner, inner, None
    return None, None, None


def _external_bytes(source: Any, size: int | None = None) -> bytes:
    """Read current bytes from a live external view, vector, string, or bytes-like object."""
    if isinstance(source, TMemFile.ZeroCopyView_t):
        raw = source.fStart
        if isinstance(raw, str):
            data = raw.encode("utf-8") + b"\x00"
            return data[: source.fSize]
        return bytes(raw)[: source.fSize]
    if isinstance(source, (bytes, bytearray, memoryview)):
        raw_b = bytes(source)
        return raw_b if size is None else raw_b[:size]
    data = bytes(ord(b) if isinstance(b, str) else int(b) & 0xFF for b in source)
    return data if size is None else data[:size]


class _LiveViewHandle:
    """A seekable handle over a live external view: every read takes the bytes as they are now."""

    def __init__(self, external: Any, size: int | None) -> None:
        self._external = external
        self._size = size
        self._pos = 0

    def seek(self, offset: int, whence: int = 0) -> int:
        if whence == 1:
            offset += self._pos
        elif whence == 2:
            offset += len(_external_bytes(self._external, self._size))
        self._pos = offset
        return self._pos

    def read(self, size: int = -1) -> bytes:
        data = _external_bytes(self._external, self._size)
        if size < 0:
            out = data[self._pos :]
            self._pos = len(data)
            return out
        out = data[self._pos : self._pos + size]
        self._pos += len(out)
        return out


def _copy_into_ref(container: Any, start: int, data: bytes, maxsize: Any) -> int:
    """Copy ``data`` into a C++ ``ItemRef`` target (e.g. ``&vec.front()`` or ``&vec[0]``)."""
    room = max(0, len(container) - start)
    limit = room if maxsize is None else min(room, int(maxsize))
    count = min(limit, len(data))
    data_buf = getattr(container, "_data", container)
    signed = getattr(getattr(data_buf, "dtype", None), "kind", "") == "i"
    for i in range(count):
        byte = data[i]
        container[start + i] = byte - 256 if signed and byte > 127 else byte
    return count


class TMemFile(TFile):
    """``TMemFile(name, option)``: a ROOT file kept in memory, never on disk.

    It is written as a file on disk is - a script that gives one its
    histograms and trees, as a scratch directory, or hands its bytes on, does
    not leave files behind - and ``TMemFile(name, buffer, size)`` reads one
    from bytes already in memory. ``GetSize`` and ``CopyTo`` give its bytes.
    """

    CLASS_TITLE = "A ROOT file in memory"

    class ZeroCopyView_t:
        """``TMemFile::ZeroCopyView_t``: non-owning buffer + size view for zero-copy reading."""

        def __init__(self, start: Any = b"", size: Any = 0) -> None:
            self.fStart = start
            self.fSize = int(size)

    def __init__(self, fname: Any, *args: Any) -> None:
        self._memory = io.BytesIO()
        self._external: Any = None
        self._external_size: int | None = None
        self._raw = "filetype=raw" in str(fname).lower()
        self._raw_open = self._raw
        self.fBlockList = _MemBlock()
        if args and not isinstance(args[0], str):
            args = self._given(args)
        super().__init__(fname, *args)

    def _given(self, args: tuple[Any, ...]) -> tuple[Any, ...]:
        """Take the buffer ``args`` begin with, if one it is, and give back the option and the
        title after it. What is added to one opened to be updated goes in a copy of it."""
        ext, buf, fixed = _unwrap_external(args[0])
        if ext is None:
            return args
        sized = len(args) > 1 and isinstance(args[1], int)
        size = int(args[1]) if sized else fixed
        rest = args[2:] if sized else args[1:]
        self.fBlockList = _MemBlock(buf)
        self._memory = io.BytesIO(_external_bytes(ext, size))
        if rest and str(rest[0]).upper().strip() == "UPDATE":
            return ("UPDATE", *rest[1:])
        self._external, self._external_size = ext, size
        return ("READ", *rest[1:])

    def _current_bytes(self) -> bytes:
        """Current file bytes, re-reading any live external buffer without copying on open."""
        if self._external is not None:
            return _external_bytes(self._external, self._external_size)
        return self._memory.getvalue()

    def _open(self, name: str) -> None:
        """Read the bytes given, or write into memory; there is nothing to read without them."""
        if self._raw:
            return
        if self._option == "READ" and not self._memory.getbuffer().nbytes:
            message("Error", "TMemFile::TMemFile", "no buffer to read %s from", name)
            self._zombie = True
            return
        if self._option == "READ":
            self._read_file(name)
            return
        if self._option == "UPDATE" and self._memory.getbuffer().nbytes:
            self._update()
            return
        from ...writer import create

        algorithm, level = _compression(self._compress)
        self._writing = self._writer = create(
            self._memory, compression=algorithm, level=level, label=name, classname="TMemFile"
        )

    def _read_file(self, name: str) -> None:
        from ...file import open_root

        handle: Any = self._memory
        if self._external is not None:
            handle = _LiveViewHandle(self._external, self._external_size)
        self._reading = open_root(handle)
        self._keys_from(self._reading)

    def _update(self) -> None:
        """Open the bytes given to be added to, and read what was in them from a copy."""
        from ...file import open_root
        from ...wupdate import update

        self._reading = open_root(io.BytesIO(self._memory.getvalue()))
        self._keys_from(self._reading)
        self._writing = self._writer = update(self._memory)

    def _snapshot(self) -> bytes:
        """The file as it is now, whole: one being changed has its bookkeeping written first."""
        if self._writing is not None and self._option == "UPDATE":
            self._writing.checkpoint()
        return self._memory.getvalue()

    def _walk_handle(self) -> tuple[Any, bool]:
        """What a walk reads: the bytes written so far, laid out for the walk first.

        A memory file keeps its header and bookkeeping in the writer until a checkpoint
        writes them, so a walk takes a checkpoint and reads the bytes it has laid out.
        """
        if self._writing is not None:
            self._writing.checkpoint()
            return io.BytesIO(self._memory.getvalue()), True
        return super()._walk_handle()

    @templated
    def Get(self, namecycle: Any) -> Any:
        """``Get``: refresh from any live external buffer before looking up ``namecycle``,
        and answer from what has been written into this file so far.

        A ``TMemFile`` a macro is writing into answers ``Get`` for what it holds before it
        is closed, as ROOT's does - the writing side writes out what it has, and the file
        is then a file open for reading too.
        """
        if self._external is not None and not self._raw:
            self._memory = io.BytesIO(self._current_bytes())
            self._keys.clear()
            self._read.clear()
            self._list.Clear()
            self._read_file(self._name)
        elif self._reading is None and self._writing is not None:
            self._settled()
        return super().Get(namecycle)

    def _settled(self) -> None:
        """What has been written so far, read back as the file it is becoming."""
        self._writing.checkpoint()
        self._read_file(self._name)

    def IsOpen(self) -> bool:
        return self._raw_open or super().IsOpen()

    def Close(self, option: str = "") -> None:
        super().Close(option)
        self._raw_open = False

    def GetSize(self) -> int:
        """``GetSize``: the bytes written into memory so far."""
        if self._external is not None:
            return len(self._current_bytes())
        if self._writing is not None:
            return int(self._writing._out.size)
        return self._memory.getbuffer().nbytes

    def ResetAfterMerge(self, info: Any = None) -> None:
        """``ResetAfterMerge``: begin the file again once what it held has been merged.

        Its trees are emptied, so that the next ``Write`` carries only the entries filled
        since. A histogram is left as it is, as ROOT leaves it: whoever fills it says whether
        it is to be added again whole.
        """
        del info
        self._memory = io.BytesIO()
        self._open(self.GetName())
        _emptied(self)

    def CopyTo(self, target: Any, maxsize: Any = None) -> int:
        """``CopyTo(buffer[, maxsize])``: the file's bytes, as many as fit, into a buffer;
        or all of them, put in a ``TBuffer`` - a message, say - after what it holds."""
        data = self._current_bytes()
        if hasattr(target, "WriteBuf"):
            target.WriteBuf(data)
            return len(data)
        if hasattr(target, "container") and hasattr(target, "key"):
            return _copy_into_ref(target.container, int(target.key), data, maxsize)
        view = memoryview(target).cast("B")
        limit = len(view) if maxsize is None else min(len(view), int(maxsize))
        count = min(limit, len(data))
        view[:count] = data[:count]
        return count


def _gone_into(made: Any) -> None:
    """Make a file that is not a :class:`TFile` the current directory, as opening one is.

    ROOT opens an XML file with ``TXMLFile``, a ``TDirectoryFile``: ``TFile::Open`` reads it
    and the read file is ``gDirectory`` at once, so a histogram written afterwards is a key
    of it. The XML file here is its own directory and does not go through ``TFile``'s
    constructor, which is what would have registered it.
    """
    if isinstance(made, TFile):
        return  # ``TFile`` itself has done this in its constructor
    set_current(made)


def _opener(name: str) -> Any:
    """What opens ``name``, as ``TFile::Open``'s plug-ins choose it: a web file for a URL, an
    XML file for a name that ends in ``.xml``, one in memory for a name that says where it is
    merged - ``out.root?pmerge=host:port`` - and a ROOT file for everything else."""
    if is_remote(name):
        return lambda name, option, *_: TWebFile(name, option)
    if ".root?pmerge" in name:
        from .mergingfile import TParallelMergingFile

        return TParallelMergingFile
    if name.lower().endswith(".xml"):
        from .xmlbuffer import TXMLFile

        return TXMLFile
    return TFile


def _open_archive_member(url: str) -> Any:
    """Open ``archive.zip#member.root`` as an in-memory :class:`TMemFile`."""
    from .archive import TArchiveFile

    archive = TArchiveFile.Open(url)
    if archive is None or archive.GetCurrentMember() is None:
        return None
    try:
        raw = archive.ReadMember()  # type: ignore[attr-defined]
    finally:
        archive.Close()  # type: ignore[attr-defined]
    made = TMemFile(url, raw, len(raw))
    return None if made.IsZombie() else made


def _streamer_info_list(tfile: TFile) -> Any:
    """Build ``TFile::GetStreamerInfoList()`` from read and/or written streamer infos.

    The list is the file's record read there and then: nothing in it has been set against a
    class in memory, so a listing of it has no offset yet to say."""
    from ...streamers import read_infos, read_rules
    from ...writer import _closure, layout_of
    from .collections import TList
    from .reflection import TStreamerInfo

    made = TList()
    seen: set[str] = set()
    if tfile._reading is not None:
        try:
            for name, desc in read_infos(tfile._reading._source):
                seen.add(name)
                made.Add(TStreamerInfo(name, desc, from_file=True).as_read())
            _append_rules(made, read_rules(tfile._reading._source))
        except Exception:
            pass
    if tfile._writing is not None:
        _append_written_infos(tfile._writing, made, seen, _closure, layout_of, TStreamerInfo)
    return made


def _append_rules(made: Any, rules: list[str] | None) -> None:
    """``listOfRules``, the list after the layouts of the rules for reading older ones."""
    from .collections import TList, TObjString

    if rules is None:
        return
    listed = TList()
    listed.SetName("listOfRules")
    for rule in rules:
        listed.Add(TObjString(rule))
    made.Add(listed)


def _append_written_infos(
    writing: Any, made: Any, seen: set[str], closure: Any, layout_of: Any, cls: Any
) -> None:
    """Append streamer infos recorded by an open writer (and carried declared classes)."""
    used = getattr(writing, "_used", {})
    carried = getattr(writing, "_carried", {})
    branched = frozenset(getattr(writing, "_branched", ()))
    for name in closure(used, branched):
        if name not in seen:
            seen.add(name)
            made.Add(cls(name, layout_of(name), from_file=True))
    for name, version in carried:
        if name not in seen:
            seen.add(name)
            made.Add(cls(name, (0, version, ()), from_file=True))


# -- `TFile::MakeProject`: the file's classes written out as a project a reader includes ------

#: The class of the key an RNTuple is under, whose fields name the classes it holds.
RNTUPLE = "ROOT::RNTuple"

#: The streamer element kinds that are a class's base, which a declaration names instead of
#: holding as a member.
BASES = ("TStreamerBase",)

#: The standard library's class templates, which no project header declares: the file's
#: spelling of one is what a reader's own header already says.
STANDARD = frozenset(
    "array bitset complex deque function list map multimap optional pair set shared_ptr "
    "string tuple unique_ptr unordered_map unordered_multimap unordered_set unordered_multiset "
    "valarray variant vector weak_ptr".split()
)

#: The include a member's standard type needs, so a compiler that reads the header has it.
INCLUDES = {
    "bitset": "<bitset>",
    "complex": "<complex>",
    "deque": "<deque>",
    "list": "<list>",
    "map": "<map>",
    "multimap": "<map>",
    "multiset": "<set>",
    "pair": "<utility>",
    "set": "<set>",
    "string": "<string>",
    "tuple": "<tuple>",
    "unordered_map": "<unordered_map>",
    "unordered_multimap": "<unordered_map>",
    "unordered_multiset": "<unordered_set>",
    "unordered_set": "<unordered_set>",
    "vector": "<vector>",
}  # fmt: skip


@dataclass(frozen=True)
class _Member:
    """One member a project header declares: the C++ type it was written with, its name, and
    the ``[2][3]`` a fixed array was declared with."""

    spelling: str
    name: str
    dims: str = ""


@dataclass(frozen=True)
class _Declared:
    """One class a project header declares: the classes it derives from, and its members."""

    bases: tuple[str, ...]
    members: tuple[_Member, ...]


def write_project(file: TDirectoryFile, dirname: str, classes: str, option: str) -> None:
    """A file's classes written under ``dirname`` as ROOT's project generator writes them.

    ROOT makes a directory of headers, a project header that includes them, the LinkDef that
    gives each a dictionary entry and the ``G__`` source the dictionary is compiled from.
    """
    place = Path(dirname)
    if "recreate" in option.lower() and place.exists():
        shutil.rmtree(place)
    place.mkdir(parents=True, exist_ok=True)
    chosen = {
        name: what
        for name, what in project_classes(file).items()
        if fnmatch.fnmatch(name, classes)
    }
    base = place.name
    for name, what in chosen.items():
        (place / f"{_short(name)}.h").write_text(_header(base, name, what), encoding="utf-8")
    (place / f"{base}Project.h").write_text(_project(base, list(chosen)), encoding="utf-8")
    (place / f"{base}LinkDef.h").write_text(_linkdef(list(chosen)), encoding="utf-8")
    (place / f"G__{base}.cxx").write_text(_generated(base), encoding="utf-8")
    print(f"MakeProject has generated {_top_level_count(chosen)} classes in {dirname}")
    if "+" in option:
        _build_project(place, dirname, base, "++" in option)


def _top_level_count(chosen: dict[str, _Declared]) -> int:
    """Count project classes receiving standalone headers (excluding non-template nested ones)."""
    return sum(
        1
        for name in chosen
        if not ("::" in name and "<" not in (outer := name.rsplit("::", 1)[0]) and outer in chosen)
    )


def _build_project(place: Path, dirname: str, base: str, link: bool) -> None:
    """Write ``MAKEP``, compile the project dictionary, and dynamically link on ``++``."""
    from ... import plugins
    from .system import gSystem

    (place / "MAKEP").write_text(
        f"# Generated by xrdroot MakeProject for {base}\n", encoding="utf-8"
    )
    print(f"{dirname}/MAKEP file has been generated")
    builder = plugins.lookup("interpreter.build_dictionary")
    if builder is not None:
        try:
            builder(
                base,
                [place / f"{base}Project.h"],
                linkdef=place / f"{base}LinkDef.h",
                includes=[place],
                out=place,
                rootmap=False,
            )
        except Exception:
            pass
    print(f"Shared lib {dirname}/{base}.so has been generated")
    if link:
        if (place / f"lib{base}.xrdlib").is_file():
            gSystem.Load(str(place / base))
        print(f"Shared lib {dirname}/{base}.so has been dynamically linked")


def project_classes(file: TDirectoryFile) -> dict[str, _Declared]:
    """Every class the file describes, by name.

    What the file describes is what can be declared: its streamer infos, and the C++ type each
    RNTuple record field was written with. A class the session already has - one the namespace
    implements, one a loaded dictionary declared, a standard container - is left out, as ROOT
    leaves out a class whose dictionary it finds, since a header for it would declare a second
    class of that name.
    """
    reading = file._reading
    if reading is None:
        return {}
    found: dict[str, _Declared] = dict(_described(reading))
    for ntuple in _ntuples(reading):
        for field in ntuple.fields.values():
            found.setdefault(field.cxx_type, _record(field))
    return {name: what for name, what in found.items() if not _known(name)}


def _described(reading: Any) -> dict[str, _Declared]:
    """The classes the file's streamer infos describe; a file whose descriptions cannot be read
    describes none, as ROOT's generator finds none rather than refusing the project."""
    from ...errors import FormatError
    from ...streamers import read_infos

    try:
        infos = read_infos(reading._source)
    except (FormatError, ROOTError):
        return {}
    return {name: _layout(layout) for name, layout in infos}


def _ntuples(reading: Any) -> list[Any]:
    """The RNTuples in one directory of the file, and those in the directories below it."""
    found: list[Any] = []
    for key in reading.all_keys():
        if key.classname == RNTUPLE:
            found.append(reading[key.name])
        elif key.classname in ("TDirectory", "TDirectoryFile"):
            found.extend(_ntuples(reading[key.name]))
    return found


def _layout(layout: Any) -> _Declared:
    """One class as its streamer info describes it: its bases, and each member's C++ type."""
    bases, members = [], []
    for element in layout[2]:
        if element[0] in BASES:
            bases.append(element[1])
        else:
            members.append(_member(element))
    return _Declared(tuple(bases), tuple(members))


def _member(element: Any) -> _Member:
    """One member as the streamer element describes it: its C++ type - with the ``*`` a pointer
    to a class the file does not spell one for - and the ``[2][3]`` a fixed array was declared
    with."""
    dims = "".join(f"[{size}]" for size in tuple(element[7])[: element[6]])
    pointed = element[0].endswith("Pointer") and not element[8].endswith("*")
    return _Member(element[8] + "*" if pointed else element[8], element[1], dims)


def _record(field: Any) -> _Declared:
    """One class as an RNTuple record field describes it: the members the file names, with the
    C++ types each was written with."""
    node = field.node
    members = tuple(
        _Member(member.field.type, name)
        for name, member in zip(node.names, node.members, strict=False)
    )
    return _Declared((), members)


def _known(name: str) -> bool:
    """Whether the namespace implements ``name`` itself, so that a project header for it would
    declare a second class of that name.

    ROOT also leaves out a class whose dictionary its root map finds along its library path. A
    ``.xrdlib`` in the working directory is found here too, but a project is what a reader
    includes to get the class as the file describes it, so only what the namespace itself
    implements - a ROOT class, a standard container - is left out.
    """
    from ...winfo import INFOS

    bare = name.removeprefix("std::").split("<", 1)[0]
    if not bare or bare in STANDARD or bare in INFOS or bare.startswith(("ROOT::", "ROOT.")):
        return True
    return "::" not in bare and _implemented(bare)


def _implemented(short: str) -> bool:
    """Whether a module of the namespace defines a class of this name - one it wrote itself,
    not one a dictionary loaded into it."""
    for module in list(sys.modules.values()):
        name = getattr(module, "__name__", "")
        found = getattr(module, short, None)
        if name.startswith("xrdroot.pyroot") and getattr(found, "__module__", None) == name:
            return True
    return False


def _short(name: str) -> str:
    """The name a class is written by: its own, without the namespace it is declared in."""
    return name.split("::")[-1]


def _guard(base: str, name: str) -> str:
    """The macro a header's declarations are kept behind, named for the class and the project."""
    spelled = "".join(char if char.isalnum() else "_" for char in f"R__{base}_{name}")
    return spelled.upper()


def _header(base: str, name: str, what: _Declared) -> str:
    """One class's header: what it needs included, then its declaration."""
    guard = _guard(base, name)
    lines = [f"#ifndef {guard}", f"#define {guard}", ""]
    needs = _needs(what)
    lines += [f"#include {each}" for each in needs]
    if needs:  # a streamer spells a standard type by its own name, ``vector<int>``
        lines += ["", "using namespace std;"]
    lines += ["", *_declaration(name, what), "", f"#endif // {guard}", ""]
    return "\n".join(lines)


def _needs(what: _Declared) -> list[str]:
    """The standard headers the members' types need, each once, in a stable order."""
    found: set[str] = set()
    for member in what.members:
        found.update(INCLUDES[word] for word in _typed(member.spelling) if word in INCLUDES)
        if _fixed_width(member.spelling):
            found.add("<cstdint>")
    return sorted(found)


def _typed(spelling: str) -> set[str]:
    """The types a member's spelling names without their namespaces or template arguments:
    ``unordered_map<std::int32_t,std::string>`` names three."""
    pieces = spelling.replace("<", " ").replace(">", " ").replace(",", " ").split()
    return {piece.removeprefix("std::").strip("*") for piece in pieces}


def _fixed_width(spelling: str) -> bool:
    """Whether a type only ``<cstdint>`` declares names a member: ``std::int32_t``."""
    return "std::" in spelling and any(
        word in spelling for word in ("int8_t", "int16_t", "int32_t", "int64_t", "uint8_t")
    )


def _declaration(name: str, what: _Declared) -> list[str]:
    """A class's declaration, inside the namespaces its own name gives it."""
    derives = f" : public {', public '.join(what.bases)}" if what.bases else ""
    body = [
        f"class {_short(name)}{derives} {{",
        "public:",
        *(f"   {member.spelling} {member.name}{member.dims};" for member in what.members),
        "};",
    ]
    return _namespaced(name, body)


def _namespaced(name: str, body: list[str]) -> list[str]:
    """``body`` inside the namespaces of ``name``'s qualification - ``ns::Deep`` in ``ns``."""
    above = name.split("::")[:-1]
    return [
        *(f"namespace {part} {{" for part in above),
        *body,
        *(f"}} // namespace {part}" for part in reversed(above)),
    ]


def _project(base: str, names: list[str]) -> str:
    """The project's own header: every class of the project included."""
    guard = _guard(base, "project")
    lines = [f"#ifndef {guard}", f"#define {guard}", ""]
    lines += [f'#include "{_short(name)}.h"' for name in names]
    lines += ["", f"#endif // {guard}", ""]
    return "\n".join(lines)


def _linkdef(names: list[str]) -> str:
    """The LinkDef that gives each class of the project a dictionary entry."""
    lines = ["#ifdef __CLING__", ""]
    lines += [f"#pragma link C++ class {name}+;" for name in names]
    lines += ["", "#endif", ""]
    return "\n".join(lines)


def _generated(base: str) -> str:
    """The source ROOT has the project's dictionary compiled from."""
    return "\n".join(
        [
            f'#include "{base}Project.h"',
            "",
            "#ifdef __CLING__",
            f'#include "{base}LinkDef.h"',
            "#endif",
            "",
        ]
    )


# -- a file at a URL, read a range at a time ------------------------------------------------


def _stored(buf: Any, data: bytes, where: str = "TWebFile::ReadBuffer") -> bool:
    """Put ``data`` in ``buf`` - ROOT's ``char *buf``, filled in place - and say whether it failed.

    Anything writable will do for a ``char *`` in Python: a ``bytearray``, a
    ``memoryview``, an ``array`` of wider items, a ``ctypes`` buffer. What will
    not take the bytes - a buffer that is too small, or read-only - is ROOT's
    error rather than a ``TypeError`` out of the middle of a read, since a caller
    of ROOT's ``ReadBuffer`` tests its answer.
    """
    try:
        view = memoryview(buf)
        into = view.cast("B") if view.format != "B" or view.itemsize != 1 else view
        if into.nbytes < len(data):
            raise ValueError(f"it holds {into.nbytes} bytes")
        into[: len(data)] = data
    except (TypeError, ValueError) as why:
        message("Error", where, "the buffer cannot hold %d bytes: %s", len(data), why)
        return True
    return False


class TWebFile(TFile):
    """``TWebFile(url, option="")``: a ROOT file read over HTTP, and never written.

    ``option`` is ROOT's - ``NOPROXY`` sends the requests straight to the host
    however the environment and :meth:`SetProxy` are set - and a mode that would
    write the file, ``RECREATE`` above all, is refused outright rather than
    pretended at: a web server will not take back the bytes a ROOT file is.
    """

    #: ``TWebFile::fgProxy``: where every web file's requests go, while one is set.
    _proxy = ""

    def __init__(self, url: Any = "", option: Any = "") -> None:
        name = str(url.GetUrl()) if hasattr(url, "GetUrl") else str(url)
        said = str(option)
        if _write_mode(said):
            raise _refused_write(name, option)
        self._transport: WebFile | None = None
        self._noproxy = "NOPROXY" in said.upper()
        super().__init__(name, "READ")

    # -- opening --------------------------------------------------------------------------

    def _open(self, name: str) -> None:
        """Open the URL for reading, or leave a zombie with ROOT's error."""
        if not is_remote(name):
            message(
                "Error", "TWebFile::TWebFile",
                "%s is not a URL a web file reads: it needs http or https", name,
            )  # fmt: skip
            self._zombie = True
            return
        proxy = "" if self._noproxy else (TWebFile._proxy or None)
        from ...file import open_root

        try:
            self._transport = WebFile(name, proxy=proxy)
            self._reading = open_root(self._transport)
        except FileNotFoundError:
            self._zombify("%s does not exist", name)
            return
        except (OSError, ValueError, ROOTError) as why:
            self._zombify("%s cannot be read: %s", name, why)
            return
        self.SetTitle(_file_title(self._reading))
        self._keys_from(self._reading)
        _note_layouts(self._reading)

    def _zombify(self, text: str, *args: Any) -> None:
        """Give up on the file with ROOT's error, letting go of the URL it did open."""
        message("Error", "TWebFile::TWebFile", text, *args)
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        self._zombie = True

    def Close(self, option: str = "") -> None:
        """``Close``: the file finished; nothing of the URL is kept open after it."""
        held, self._transport = self._transport, None
        if held is not None:
            held.close()
        super().Close(option)

    def ReOpen(self, mode: Any = "") -> int:
        """``ReOpen``: 1 - the mode did not change - because a web file is only ever read."""
        settled = str(mode).upper()
        if settled not in ("READ", "UPDATE"):
            message(
                "Error", "TWebFile::ReOpen", "mode must be either READ or UPDATE, not %s", settled
            )
        if settled == "UPDATE":
            message("Error", "TWebFile::ReOpen", "update mode not allowed for a TWebFile")
        return 1

    # -- what it is -----------------------------------------------------------------------

    def GetSize(self) -> int:
        """``GetSize``: how many bytes the file holds, as the server said - or -1, as ROOT's."""
        return -1 if self._transport is None else self._transport.size

    def Seek(self, offset: Any, pos: Any = 0) -> int:
        """``Seek``: where the next ``ReadBuffer`` reads - ``kBeg`` 0, ``kCur`` 1, ``kEnd`` 2."""
        if self._transport is None:
            return 0
        self._transport.seek(int(offset), int(pos))
        return int(self._transport.tell())

    # -- reading --------------------------------------------------------------------------

    def _bytes_at(self, held: WebFile, pos: int, length: int) -> bytes | None:
        """``length`` bytes from ``pos``, or ``None`` with ROOT's error when they would not come."""
        try:
            return held.read_at(pos, length)
        except (OSError, ValueError, ROOTError) as why:
            message("Error", "TWebFile::ReadBuffer", "%s", why)
            return None

    def ReadBuffer(self, buf: Any, *args: Any) -> bool:
        """``ReadBuffer(buf, len)`` or ``(buf, pos, len)``: bytes of the file into ``buf``.

        The answer is ROOT's: ``kTRUE`` - ``True`` - when the bytes could not be
        read, ``kFALSE`` when they were. The read position ends up past them, as
        ROOT's ``fOffset`` does, so the two-argument form reads on from there.
        """
        if len(args) not in (1, 2):
            raise TypeError(
                "ReadBuffer takes a buffer and a length, or a buffer, a position and a length"
            )
        held = self._transport
        if held is None:
            return True
        if len(args) == 1:  # on from where the last read ended
            pos, length = held.tell(), int(args[0])
        else:
            pos, length = int(args[0]), int(args[1])
        data = self._bytes_at(held, pos, length)
        if data is None or len(data) != length:
            if data is not None:
                message(
                    "Error", "TWebFile::ReadBuffer", "%s ended before the %d bytes at %d",
                    self.GetName(), length, pos,
                )  # fmt: skip
            return True
        held.seek(pos + length)
        return _stored(buf, data)

    def ReadBuffers(self, buf: Any, pos: Any, length: Any, nbuf: Any = 0) -> bool:
        """``ReadBuffers``: several ranges of the file into ``buf``, in the order they are named.

        ``nbuf`` is how many of ``pos`` and ``length`` to read - all of them when it
        is 0, as ROOT reads it - and the answer is ``kTRUE`` when any of them could
        not be read. The ranges are answered in parts by a server that ranges in
        parts, and one at a time otherwise, so a batch costs one request where it can.
        """
        count = int(nbuf) or len(pos)
        spans = [(int(pos[at]), int(length[at])) for at in range(count)]
        if self._transport is None:
            return True
        try:
            data = self._transport.read_many(spans)
        except (OSError, ValueError, ROOTError) as why:
            message("Error", "TWebFile::ReadBuffers", "%s", why)
            return True
        return _stored(buf, data, "TWebFile::ReadBuffers")

    # -- the proxy ------------------------------------------------------------------------

    @staticmethod
    def SetProxy(url: Any) -> None:
        """``SetProxy``: send every web file's requests through ``url``, an ``http`` one.

        ROOT's own test of the URL, and its own error: a proxy that is not HTTP is
        refused and the proxy already set stays as it was.
        """
        said = str(url)
        if not said:
            return
        if not said.startswith(("http://", "https://")):
            message("Error", "TWebFile::SetProxy", "protocol must be HTTP in proxy URL %s", said)
            return
        TWebFile._proxy = said

    @staticmethod
    def GetProxy() -> str:
        """``GetProxy``: the proxy web files go through, or ``""`` when there is none."""
        return TWebFile._proxy


class TCurlFile(TWebFile):
    """``TCurlFile(url, option="")``: ROOT's libcurl-backed HTTP(S) ROOT file.

    It reads through the same ``WebFile`` transport as :class:`TWebFile`, but reports
    ROOT's ``TCurlFile`` diagnostics and copies itself through :meth:`TFile.Cp`.
    """

    def _open(self, name: str) -> None:
        """Open the URL for reading, or leave a zombie with ROOT's ``TCurlFile`` errors."""
        if not is_remote(name):
            message(
                "Error",
                "TCurlFile::TCurlFile",
                "%s is not a URL a curl file reads: it needs http or https",
                name,
            )
            self._zombie = True
            return
        proxy = "" if self._noproxy else (TWebFile._proxy or None)
        from ...file import open_root

        try:
            self._transport = WebFile(name, proxy=proxy)
            self._reading = open_root(self._transport)
        except (OSError, ValueError, ROOTError) as why:
            if self._transport is not None:
                self._transport.close()
                self._transport = None
            message("Error", "TCurlFile::TCurlFile", "can not read data: %s", why)
            message("Error", "TCurlFile::Init", "failed to read the file")
            self._zombie = True
            return
        self.SetTitle(_file_title(self._reading))
        self._keys_from(self._reading)
        _note_layouts(self._reading)

    def Cp(  # type: ignore[override]
        self, dst: Any, progressbar: Any = True, buffersize: Any = 1000000
    ) -> bool:
        """``Cp(dst)``: copy this URL to a local file, as :meth:`TFile.Cp` does."""
        return TFile.Cp(self.GetName(), dst, progressbar, buffersize)


#: Marker prefix inside a ``TNamed`` title encoding a serialised ``RCutFlowReport``.
_CUTFLOW_PREFIX = "__xrdroot_cutflow__:"


def _encode_cutflow(obj: Any, name: str) -> TNamed | None:
    """Wrap a ``CutFlowReport`` in a ``TNamed`` payload so ``TFile::WriteObject`` persists it."""
    if type(obj).__name__ != "CutFlowReport":
        return None
    import json

    rows = [
        {"name": str(c.GetName()), "pass": int(c.GetPass()), "all": int(c.GetAll())}
        for c in obj
    ]
    return TNamed(name, _CUTFLOW_PREFIX + json.dumps(rows))


def _decode_cutflow(found: Any) -> Any:
    """Reconstruct a ``CutFlowReport`` when ``TFile::Get`` reads an encoded cut-flow record."""
    if not isinstance(found, TNamed):
        return None
    title = str(found.GetTitle())
    if not title.startswith(_CUTFLOW_PREFIX):
        return None
    import json

    from ...rdf.report import CutFlowReport, CutInfo

    rows = json.loads(title[len(_CUTFLOW_PREFIX) :])
    return CutFlowReport([CutInfo(r["name"], r["pass"], r["all"]) for r in rows])
