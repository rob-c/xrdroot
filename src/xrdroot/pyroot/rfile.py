"""``ROOT::Experimental::RFile``: ROOT 7's file, objects put and got by their path.

An ``RFile`` is opened to read (``Open``), to add to (``Update``) or made
anew (``Recreate``). ``Put("a/b/name", obj)`` writes an object at a path,
making the directories on the way, and refuses to write over what is
there unless told to (``Overwrite``); ``Get<T>(path)`` reads one back,
owned by the caller and attached to no directory, or hands back nothing
when there is none of that class; ``ListKeys()`` walks the file's keys,
directory by directory, as ``RKeyInfo``\\ s that carry the path. It is
written over a :class:`~.core.files.TFile`, which holds the format.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from ..errors import RException, ROOTError
from .core.files import TDirectoryFile, TFile, TKey
from .core.objects import typed

__all__: list[str] = []  # ROOT keeps the class under ``ROOT::Experimental``, not the namespace


class RFileError(ROOTError, RException):
    """``ROOT::RException`` as ``RFile`` throws it: a file that would not open, a bad path, or
    an object that would be written over.

    Also a :class:`ROOTError`, since it is this library refusing too: a script catches it
    either way, as it would in ROOT.
    """


class RKeyInfo:
    """``RKeyInfo``: what ``ListKeys`` hands out - a key's path, class, title and cycle."""

    #: ``RKeyInfo::ECategory``: what the key labels.
    kInvalid, kObject, kDirectory = range(3)

    def __init__(self, path: str, key: TKey) -> None:
        self._path, self._key = path, key

    def GetPath(self) -> str:
        """The path from the top of the file, without a leading slash: ``a/b/hist``."""
        return self._path

    def GetClassName(self) -> str:
        return self._key.GetClassName()

    def GetTitle(self) -> str:
        return self._key.GetTitle()

    def GetCycle(self) -> int:
        return self._key.GetCycle()

    def GetCategory(self) -> int:
        return RKeyInfo.kDirectory if self._key._is_directory() else RKeyInfo.kObject

    def __repr__(self) -> str:
        return f"<RKeyInfo {self._path};{self.GetCycle()} of {self.GetClassName()}>"


def _parts(path: Any) -> list[str]:
    """A path's directories and name: ``/a//b/c`` is ``a``, ``b`` and ``c``."""
    parts = [part for part in str(path).split("/") if part]
    if not parts or any(part in (".", "..") for part in parts):
        raise RFileError(f"the RFile path {str(path)!r} names no object: a path is directories "
                         f"and a name, separated by '/', with no '.' or '..' in it")  # fmt: skip
    return parts


def _written(directory: TDirectoryFile, name: str, obj: Any, kind: str) -> None:
    """``obj`` written under ``name``: as the class it is when it says what that is - a ROOT
    object, whose own name the record carries - and otherwise as the ``kind`` it was put with,
    which is what a list of ints named ``std::vector<int>`` becomes."""
    if hasattr(obj, "GetTitle"):
        directory.WriteTObject(obj, name)
    else:
        directory.WriteObjectAny(obj, kind, name)


class _Put:
    """``Put``, in the two forms ROOT's PyROOT pythonization gives it.

    ``Put(path, obj)`` writes ``obj`` as the class it is - a ``str`` as a ``std::string``, a
    ROOT object as its own class - and refuses with a ``TypeError`` a Python value no ROOT
    dictionary describes, as ROOT does. ``Put["std::vector<int>"](path, obj)`` names the
    class instead, which is what a list of ints needs to become a C++ vector.
    """

    def __init__(self, rfile: RFile) -> None:
        self._rfile = rfile

    def __call__(self, path: Any, obj: Any, flags: int = 0) -> None:
        kind = "std::string" if isinstance(obj, str) else self._classname_of(obj)
        self._rfile._put(path, obj, flags, kind)

    @staticmethod
    def _classname_of(obj: Any) -> str:
        """The class ``obj`` is written as, or a ``TypeError`` - as ROOT's own ``Put`` refuses
        a Python value no dictionary describes."""
        said: Any = getattr(type(obj), "__cpp_name__", None) or getattr(obj, "ClassName", None)
        if said is None:
            raise TypeError(f"type {type(obj)} is not supported by ROOT I/O")
        return str(said() if callable(said) else said)

    def __getitem__(self, template_arg: Any) -> Callable[..., None]:
        def put(path: Any, obj: Any, flags: int = 0) -> None:
            self._rfile._put(path, obj, flags, str(template_arg))

        return put


class RFile:
    """``RFile``: a ROOT file, its objects put and got by path."""

    #: ``RFile::PutFlags``: whether ``Put`` may write over an object, and keep its old cycle.
    kPutAllowOverwrite, kPutOverwriteKeepCycle = 0x1, 0x2
    #: ``RFile::EListKeyFlags``: what ``ListKeys`` lists, and whether below the path given.
    kListObjects, kListDirs, kListRecursive = 1 << 0, 1 << 1, 1 << 2

    #: ``Put``, in the two forms ROOT's PyROOT pythonization gives it: shared by every file.
    Put: _Put

    def __init__(self, path: Any, option: str) -> None:
        made = TFile.Open(str(path), option)
        if made is None:
            raise RFileError(f"failed to open the file {str(path)!r} as an RFile ({option})")
        self._file: TFile = made
        self.Put = _Put(self)

    @staticmethod
    def Open(path: Any) -> RFile:
        """``Open(path)``: the file, to read; it throws when the file will not open."""
        return RFile(path, "READ")

    @staticmethod
    def Update(path: Any) -> RFile:
        """``Update(path)``: the file, to add to - made if it is not there."""
        return RFile(path, "UPDATE")

    @staticmethod
    def Recreate(path: Any) -> RFile:
        """``Recreate(path)``: the file made anew, to write."""
        return RFile(path, "RECREATE")

    # -- writing ------------------------------------------------------------------------------

    def _put(self, path: Any, obj: Any, flags: int, kind: str) -> None:
        """``obj`` written at ``path`` as a ``kind``, which must not hold one already."""
        *above, name = _parts(path)
        if not self._file.IsWritable():
            raise RFileError(f"the RFile {self._file.GetName()!r} was opened to read, so "
                             f"nothing can be put at {str(path)!r}")  # fmt: skip
        directory = self._file
        for part in above:
            key = directory.GetKey(part)
            if key is not None and not key._is_directory():
                raise RFileError(f"the RFile path {str(path)!r} goes through {part!r}, which "
                                 f"is an object, not a directory")  # fmt: skip
            directory = directory.mkdir(part, "", True)
        self._write(directory, name, obj, flags, str(path), kind)

    def _write(self, directory: TDirectoryFile, name: str, obj: Any, flags: int,
               path: str, kind: str) -> None:  # fmt: skip
        older = self._writable_slot(directory, name, path, flags)
        _written(directory, name, obj, kind)
        if older is not None and not flags & RFile.kPutOverwriteKeepCycle:
            directory._writable().delete(name, older.GetCycle())
            directory._keys = [key for key in directory._keys if key is not older]

    @staticmethod
    def _writable_slot(directory: TDirectoryFile, name: str, path: str, flags: int) -> TKey | None:
        """The key already at ``path``, which this write may go over - or a refusal when it may
        not, since the path names a directory or an object no ``Overwrite`` allowed."""
        older: TKey | None = directory.GetKey(name)
        if older is not None and older._is_directory():
            raise RFileError(f"the RFile path {path!r} is a directory, which no object may "
                             f"be written over")  # fmt: skip
        if older is not None and not flags & RFile.kPutAllowOverwrite:
            raise RFileError(f"trying to overwrite the object at {path!r}, of class "
                             f"{older.GetClassName()}: Overwrite() writes over one")  # fmt: skip
        return older

    def Overwrite(self, path: Any, obj: Any, backupPrevious: bool = True) -> None:
        """``Overwrite(path, obj)``: ``obj`` written at ``path`` over what is there - kept as
        the older cycle, or with ``backupPrevious`` false, gone."""
        keep = RFile.kPutOverwriteKeepCycle if backupPrevious else 0
        self.Put(path, obj, RFile.kPutAllowOverwrite | keep)

    def Flush(self) -> None:
        """``Flush()``: what has been put is a file on disk another reader can open now."""
        if self._file.IsWritable():
            self._file._writing.checkpoint()

    def Close(self) -> None:
        """``Close()``: the file written out and let go."""
        self._file.Close()

    def _destruct(self) -> None:
        """An ``RFile`` whose scope ends writes itself out, as ROOT's destructor does."""
        self.Close()

    def __enter__(self) -> RFile:
        return self

    def __exit__(self, *exc: object) -> None:
        self.Close()

    # -- reading ------------------------------------------------------------------------------

    @typed
    def Get(self, kind: Any, path: Any) -> Any:
        """``Get<T>(path)``: the object at ``path``, the caller's own - or nothing, when there
        is none there or it is not a ``T``."""
        *above, name = _parts(path)
        directory = self._file.GetDirectory("/".join(above)) if above else self._file
        found = directory.Get(name) if isinstance(directory, TDirectoryFile) else None
        if found is None or not _of_kind(found, kind):
            return None
        if hasattr(found, "SetDirectory"):
            found.SetDirectory(None)
        return found

    def GetKeyInfo(self, path: Any) -> RKeyInfo | None:
        """``GetKeyInfo(path)``: the key at ``path``, or nothing."""
        *above, name = _parts(path)
        directory = self._file.GetDirectory("/".join(above)) if above else self._file
        key = directory.GetKey(name) if isinstance(directory, TDirectoryFile) else None
        return None if key is None else RKeyInfo("/".join([*above, name]), key)

    def ListKeys(
        self,
        basePath: Any = "",
        listObjects: bool = True,
        listDirs: bool = False,
        listRecursive: bool = True,
    ) -> list[RKeyInfo]:
        """``ListKeys(basePath, listObjects, listDirs, listRecursive)``: ROOT's PyROOT
        pythonization of ``RFile::ListKeys``, which takes three booleans rather than the flags
        they spell - the objects below ``basePath`` and no directories, all the way down, unless
        told otherwise."""
        flags = (
            (RFile.kListObjects if listObjects else 0)
            | (RFile.kListDirs if listDirs else 0)
            | (RFile.kListRecursive if listRecursive else 0)
        )
        base = "/".join(part for part in str(basePath).split("/") if part)
        directory = self._file.GetDirectory(base) if base else self._file
        if not isinstance(directory, TDirectoryFile):
            return []
        return list(_walk(directory, base, int(flags)))

    def Print(self) -> None:
        """``Print()``: every object's key, one a line, as ``path;cycle class``."""
        for info in self.ListKeys():
            print(f"{info.GetPath()};{info.GetCycle()} {info.GetClassName()}")


def _walk(directory: TDirectoryFile, base: str, flags: int) -> Iterator[RKeyInfo]:
    """The keys of ``directory``, and with ``kListRecursive`` those of every one below it."""
    for key in directory._keys:
        path = f"{base}/{key.GetName()}" if base else key.GetName()
        folder = key._is_directory()
        if flags & (RFile.kListDirs if folder else RFile.kListObjects):
            yield RKeyInfo(path, key)
        if folder and flags & RFile.kListRecursive:
            yield from _walk(directory.GetDirectory(key.GetName()), path, flags)


def _of_kind(found: Any, kind: Any) -> bool:
    """Whether what was read is of the class ``Get<T>`` asked for - any, when none was named."""
    if kind is None:
        return True
    if isinstance(kind, type):
        return isinstance(found, kind)
    inherits = getattr(found, "InheritsFrom", None)
    return inherits is None or bool(inherits(str(kind)))


#: The names ``ROOT::Experimental`` has from here.
EXPERIMENTAL: dict[str, Any] = {"RFile": RFile, "RKeyInfo": RKeyInfo}
