"""``TFolder``, ``TSystemDirectory`` and ``TSystemFile``: the folders a browser opens.

ROOT keeps a tree of folders at ``//root`` - one per list it keeps, the files,
the canvases, the functions - and the browser's first entry is that tree. The
other two are the file system as ROOT sees it: a directory is a name and the
path it lives at, listed on demand, and a file is a name and the directory it
is in. All three are what a ``TBrowser`` descends into, so each answers
``IsFolder`` and ``Browse`` as ROOT's does: ``Browse`` hands each thing inside
to the browser with ``Add``.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from .collections import TList
from .objects import TNamed

__all__ = ["TFolder", "TSystemDirectory", "TSystemFile"]


class TFolder(TNamed):
    """``TFolder``: a named list of folders and objects, found by name or by path."""

    classname = "TFolder"
    CLASS_TITLE = "Describe a folder: a list of objects and folders"

    def __init__(self, name: Any = "", title: Any = "") -> None:
        super().__init__(str(name), str(title))
        self._folders: Any = TList()
        self._owner = False

    def AddFolder(self, name: Any, title: Any, collection: Any = None) -> TFolder:
        """``AddFolder(name, title, collection)``: a folder inside this one, over ``collection``.

        A folder made over a collection shows that collection - ``//root/ROOT Files``
        is the list of files - so what is added to the list is in the folder.
        """
        made = TFolder(name, title)
        if collection is not None:
            made._folders = collection
        self._folders.Add(made)
        return made

    def Add(self, obj: Any) -> None:
        self._folders.Add(obj)

    def Remove(self, obj: Any) -> None:
        self._folders.Remove(obj)

    def Clear(self, option: str = "") -> None:
        self._folders.Clear()

    def GetListOfFolders(self) -> Any:
        return self._folders

    def SetOwner(self, owner: bool = True) -> None:
        self._owner = bool(owner)

    def IsOwner(self) -> bool:
        return self._owner

    def IsFolder(self) -> bool:
        return True

    def Browse(self, b: Any = None) -> None:
        """``Browse``: what the folder holds, handed to the browser."""
        self._folders.Browse(b)

    def FindObject(self, name: Any) -> Any:
        """``FindObject``: by name, or by a path of names - ``"Files/hsimple.root"``."""
        wanted = str(name).lstrip("/")
        if wanted.startswith("root/") and self.GetName() == "root":
            wanted = wanted[len("root/"):]
        first, _slash, rest = wanted.partition("/")
        found = next((obj for obj in self._folders if _name(obj) == first), None)
        if not rest or found is None:
            return found
        return found.FindObject(rest) if isinstance(found, TFolder) else None

    def FindObjectAny(self, name: Any) -> Any:
        """``FindObjectAny``: by name here, or anywhere in the folders beneath."""
        found = self.FindObject(name)
        if found is not None:
            return found
        for inside in self._folders:
            if isinstance(inside, TFolder):
                found = inside.FindObjectAny(name)
                if found is not None:
                    return found
        return None

    def FindFullPathName(self, name: Any) -> str | None:
        """``FindFullPathName``: the ``//root/...`` path of the object named ``name``."""
        if self.FindObject(name) is not None:
            return f"//{self.GetName()}/{name}"
        for inside in self._folders:
            if isinstance(inside, TFolder):
                below = inside.FindFullPathName(name)
                if below is not None:
                    return f"//{self.GetName()}/{below[2:]}"
        return None

    def Occurence(self, obj: Any) -> int:
        """``Occurence``: how many times ``obj`` is in this folder, by identity."""
        return sum(1 for inside in self._folders if inside is obj)

    def ls(self, option: str = "") -> None:
        print(f"OBJ: {self.classname}\t{self.GetName()}\t{self.GetTitle()}")
        for inside in self._folders:
            print(f" {_class(inside)}\t{_name(inside)}")

    def __iter__(self) -> Iterator[Any]:
        items: Iterable[Any] = self._folders
        return iter(items)


class LiveList(TList):
    """A list read afresh each time it is walked: the canvases, which the graphics keep."""

    def __init__(self, read: Callable[[], Any]) -> None:
        super().__init__()
        self._read = read

    def __iter__(self) -> Iterator[Any]:
        return iter(list(self._read()))

    def __len__(self) -> int:
        return len(list(self._read()))

    def GetSize(self) -> int:
        return len(self)

    GetEntries = GetSize


class TSystemFile(TNamed):
    """``TSystemFile``: a file's name, and the directory it is in as the title."""

    classname = "TSystemFile"
    CLASS_TITLE = "A system file"

    def __init__(self, filename: Any = "", dirname: Any = "") -> None:
        super().__init__(str(filename), str(dirname))

    def path(self) -> str:
        """The file's full path: the directory and the name."""
        return os.path.join(self.GetTitle(), self.GetName())

    def IsDirectory(self, dir: Any = None) -> bool:
        """``IsDirectory(dir)``: whether ``dir`` - or this file, when none is given - is one."""
        return os.path.isdir(str(dir) if dir else self.path())

    def IsFolder(self) -> bool:
        return self.IsDirectory()

    def Browse(self, b: Any = None) -> None:
        """``Browse``: a file is looked at by its default action, which the browser knows."""
        if b is not None:
            b.ExecuteDefaultAction(self)

    def Copy(self, to: Any) -> None:
        """``Copy(to)``: the file copied, beside it when ``to`` is only a name."""
        shutil.copy(self.path(), self._target(to))

    def Move(self, to: Any) -> None:
        """``Move(to)``: the file moved, and this object following it."""
        target = self._target(to)
        shutil.move(self.path(), target)
        self.SetName(os.path.basename(target))
        self.SetTitle(os.path.dirname(target))

    def Rename(self, name: Any) -> None:
        self.Move(name)

    def Delete(self, option: str = "") -> None:
        """``Delete``: the file removed from the disk."""
        os.remove(self.path())

    def _target(self, to: Any) -> str:
        target = str(to)
        return target if os.path.dirname(target) else os.path.join(self.GetTitle(), target)


class TSystemDirectory(TSystemFile):
    """``TSystemDirectory``: a directory's name, and its path as the title, listed on demand."""

    classname = "TSystemDirectory"
    CLASS_TITLE = "A system directory"

    def __init__(self, dirname: Any = "", path: Any = "") -> None:
        super().__init__(dirname, path)

    def path(self) -> str:
        return self.GetTitle()

    def SetDirectory(self, path: Any) -> None:
        self.SetName(str(path))
        self.SetTitle(str(path))

    def IsDirectory(self, dir: Any = None) -> bool:
        return True if dir is None else os.path.isdir(str(dir))

    def GetListOfFiles(self) -> Any:
        """``GetListOfFiles``: a list of what the directory holds, ``.`` and ``..`` among them.

        Directories are ``TSystemDirectory`` objects with their own path, files are
        ``TSystemFile`` objects named in this directory; ``None`` when it cannot be read.
        """
        try:
            names = [".", "..", *os.listdir(self.GetTitle())]
        except OSError:
            return None
        made = TList()
        for name in names:
            made.Add(self._entry(name))
        return made

    def _entry(self, name: str) -> TSystemFile:
        here = self.GetTitle()
        full = {".": here, "..": os.path.dirname(here.rstrip("/")) or "/"}.get(name)
        full = full if full is not None else os.path.join(here, name)
        return TSystemDirectory(name, full) if os.path.isdir(full) else TSystemFile(name, here)

    def Browse(self, b: Any = None) -> None:
        """``Browse``: the working directory moved here, and each entry handed to the browser."""
        if b is None:
            return
        os.chdir(self.GetTitle())
        for entry in self.GetListOfFiles() or ():
            b.Add(entry, entry.GetName())


def _name(obj: Any) -> str:
    getter = getattr(obj, "GetName", None)
    return str(getter()) if callable(getter) else str(obj)


def _class(obj: Any) -> str:
    named = getattr(obj, "ClassName", None)
    return str(named()) if callable(named) else type(obj).__name__
