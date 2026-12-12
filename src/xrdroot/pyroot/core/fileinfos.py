"""``TFileInfo`` and ``TFileCollection``: files by the URLs they are at, and a named set of them.

A dataset handed about as one object: ``TTreeProcessorMP::Process`` reads the files of a
collection, which a macro fills one ``TFileInfo`` at a time or by a path with a wildcard.
"""

from __future__ import annotations

import glob
import os
from pathlib import Path
from typing import Any

from .collections import THashList, TList
from .objects import TNamed
from .urls import TUrl
from .uuids import TUUID

__all__ = ["TFileCollection", "TFileInfo"]


class TFileInfo(TNamed):
    """``TFileInfo(url, size, uuid, md5, meta)``: one file - where its copies are, its size and
    its checksum. It is named by its UUID, as ROOT names it."""

    CLASS_TITLE = "Describes generic file including meta information"
    #: Whether the file is at hand, not on tape say, and whether it was found broken.
    kStaged, kCorrupted = 1 << 15, 1 << 16

    def __init__(self, url: Any = "", size: int = -1, uuid: Any = None, md5: Any = None,
                 meta: Any = None) -> None:  # fmt: skip
        self._uuid = TUUID(uuid or None)
        super().__init__(self._uuid.AsString(), "TFileInfo")
        self._size, self._md5 = int(size), str(md5) if md5 else None
        self._urls: list[TUrl] = []
        self._at = 0
        self._meta = TList()
        for each in str(url).split():
            self.AddUrl(each)
        if meta is not None:
            self.AddMetaData(meta)

    def AddUrl(self, url: Any, infront: Any = False) -> bool:
        """``AddUrl(url, infront)``: another copy; whether it was not known already."""
        if self.FindByUrl(url) is not None:
            return False
        self._urls.insert(0 if infront else len(self._urls), TUrl(url, True))
        if infront and len(self._urls) > 1:
            self._at += 1  # the copy in use stays the one in use
        return True

    def RemoveUrl(self, url: Any) -> bool:
        found = self.FindByUrl(url)
        if found is None:
            return False
        self._urls.remove(found)
        self._at = 0
        return True

    def FindByUrl(self, url: Any, withDeflt: Any = False) -> Any:
        """``FindByUrl``: the copy at that very URL, or ``None``."""
        wanted = TUrl(url, True).GetUrl(withDeflt)
        return next((each for each in self._urls if each.GetUrl(withDeflt) == wanted), None)

    def GetNUrls(self) -> int:
        return len(self._urls)

    def GetFirstUrl(self) -> Any:
        return self._urls[0] if self._urls else None

    def GetCurrentUrl(self) -> Any:
        return self._urls[self._at] if self._at < len(self._urls) else None

    def NextUrl(self) -> Any:
        """``NextUrl``: the copy there is now, the one after it being the next."""
        found = self.GetCurrentUrl()
        self._at += found is not None
        return found

    def ResetUrl(self) -> None:
        self._at = 0

    def GetSize(self) -> int:
        return self._size

    def SetSize(self, size: int) -> None:
        self._size = int(size)

    def GetUUID(self) -> TUUID:
        return self._uuid

    def GetMD5(self) -> str | None:
        return self._md5

    def AddMetaData(self, obj: Any) -> bool:
        self._meta.Add(obj)
        return True

    def GetMetaDataList(self) -> Any:
        return self._meta if self._meta.GetSize() else None

    def Print(self, option: Any = "") -> None:
        """``Print``: its first URL and checksum on a line, or with ``L`` all there is."""
        if "L" not in str(option).upper():
            found = self.GetCurrentUrl()
            where = "undef" if found is None else found.GetUrl()
            print(f"{where} -|-|- {self._md5 or 'md5-undef'}")
            return
        print(f"UUID: {self.GetName()}\nMD5:  {self._md5 or 'undef'}\nSize: {self._size}\n"
              "Index: -1\n === URLs ===")  # fmt: skip
        for each in self._urls:
            print(f" URL:  {each.GetUrl()}")


class TFileCollection(TNamed):
    """``TFileCollection(name, title, textfile)``: files, from a list of them a line each."""

    CLASS_TITLE = "Named collection of files"

    def __init__(self, name: Any = "", title: Any = "", textfile: Any = None, *_: Any) -> None:
        super().__init__(str(name or ""), str(title or ""))
        self._list = THashList()
        self._default_tree: str | None = None
        if textfile:
            self.AddFromFile(textfile)

    def Add(self, given: Any) -> int:
        """``Add``: a ``TFileInfo``, every file of another collection, or the local files a
        path names, which are staged: whether there was anything to add."""
        if given is None:
            return 0
        if isinstance(given, TFileCollection):
            for each in given.GetList():
                self._list.Add(each)
            return 1
        if isinstance(given, TFileInfo):
            self._list.Add(given)
            return 1
        return self._add_files(str(given))

    def _add_files(self, path: str) -> int:
        """The files a path names; a ``*`` in it is the one wildcard ROOT looks for."""
        wild = "*" in path
        found = sorted(glob.glob(path)) if wild else [path] if os.path.exists(path) else []
        for each in found:
            made = TFileInfo(each if os.path.dirname(each) or not wild else f"./{each}")
            made.SetBit(TFileInfo.kStaged)
            self._list.Add(made)
        return len(found)

    def AddFromFile(self, name: Any, nfiles: int = -1, firstfile: int = 1) -> int:
        """``AddFromFile(text, nfiles, firstfile)``: a file a line, blank ones passed over."""
        lines = [line.strip() for line in Path(str(name)).read_text().split("\n")]
        named = [line for line in lines if line][max(int(firstfile) - 1, 0):]
        chosen = named if int(nfiles) < 0 else named[: int(nfiles)]
        for line in chosen:
            self._list.Add(TFileInfo(line))
        return len(chosen)

    def RemoveDuplicates(self) -> int:
        """``RemoveDuplicates``: each file kept once, told apart by UUID; how many went."""
        kept: dict[str, TFileInfo] = {}
        for each in self._list:
            kept.setdefault(each.GetName(), each)
        gone = self.GetNFiles() - len(kept)
        self._list = THashList()
        for each in kept.values():
            self._list.Add(each)
        return gone

    def GetList(self) -> THashList:
        return self._list

    def GetNFiles(self) -> int:
        return int(self._list.GetSize())

    def GetTotalSize(self) -> int:
        """``GetTotalSize``: the bytes of the files whose size is known."""
        return sum(max(each.GetSize(), 0) for each in self._list)

    def GetNStagedFiles(self) -> int:
        return sum(bool(each.TestBit(TFileInfo.kStaged)) for each in self._list)

    def GetStagedPercentage(self) -> float:
        return 100.0 * self.GetNStagedFiles() / self.GetNFiles() if self.GetNFiles() else 0.0

    def Update(self, avgsize: int = -1) -> int:
        """``Update``: nothing to bring up to date, the totals being counted as asked for."""
        return 1

    def SetDefaultTreeName(self, name: Any) -> None:
        """``SetDefaultTreeName``: the tree the files are read for when none is named."""
        self._default_tree = str(name)

    def GetDefaultTreeName(self) -> str | None:
        return self._default_tree

    def Print(self, option: Any = "") -> None:
        """``Print``: how many files there are and how large; with ``F`` each of them."""
        print(f"TFileCollection {self.GetName()} - {self.GetTitle()} contains: "
              f"{self.GetNFiles()} files with a size of {self.GetTotalSize()} bytes, "
              f"{self.GetStagedPercentage():.1f} % staged - "
              f"default tree name: '{self._default_tree or '(null)'}'")  # fmt: skip
        if "F" in str(option).upper():
            print("The collection contains the following files:")
            self._list.Print()
