"""``TArchiveMember``, ``TArchiveFile`` and ``TZIPFile``: ZIP archive access for ROOT files.

ROOT opens ``archive.zip#member.root`` archives through ``TArchiveFile`` / ``TZIPFile`` and
inspects archive directories via ``TArchiveMember``. Python's standard :mod:`zipfile` provides
complete, pure-Python ZIP reading with zero external dependencies.
"""

from __future__ import annotations

import calendar
import zipfile
from typing import Any

from .collections import TObjArray
from .objects import TObject

__all__ = ["TArchiveFile", "TArchiveMember", "TZIPFile"]


class TArchiveMember(TObject):
    """``TArchiveMember``: metadata for one entry inside a :class:`TArchiveFile`."""

    CLASS_TITLE = "An archive member"

    def __init__(self, name: Any = "", comment: Any = "") -> None:
        super().__init__()
        self._name = str(name)
        self._comment = str(comment)
        self._position = 0
        self._file_position = 0
        self._csize = 0
        self._dsize = 0
        self._mod_time = 0
        self._is_dir = False

    def GetName(self) -> str:
        return self._name

    def GetComment(self) -> str:
        return self._comment

    def GetPosition(self) -> int:
        return self._position

    def GetFilePosition(self) -> int:
        return self._file_position

    def GetCompressedSize(self) -> int:
        return self._csize

    def GetDecompressedSize(self) -> int:
        return self._dsize

    def GetModTime(self) -> int:
        return self._mod_time

    def IsDirectory(self) -> bool:
        return self._is_dir


class TArchiveFile(TObject):
    """``TArchiveFile``: base interface for archive containers holding ROOT files."""

    CLASS_TITLE = "An archive file containing multiple sub-files (like a ZIP archive)"

    def __init__(self, archive: Any = "", member: Any = "", file: Any = None) -> None:
        super().__init__()
        self._archive_name = str(archive)
        self._member_name = str(member)
        self._file = file
        self._members: list[TArchiveMember] = []
        self._current: TArchiveMember | None = None

    def GetArchiveName(self) -> str:
        return self._archive_name

    def GetMemberName(self) -> str:
        return self._member_name

    def GetMembers(self) -> TObjArray:
        """``GetMembers()``: ``TObjArray`` of all :class:`TArchiveMember` entries."""
        arr = TObjArray()
        for member in self._members:
            arr.Add(member)
        return arr

    def GetNumberOfMembers(self) -> int:
        return len(self._members)

    def GetMemberIndex(self, name: Any) -> int:
        """``GetMemberIndex(name)``: zero-based index of ``name``, or ``-1`` if absent."""
        wanted = str(name)
        for idx, member in enumerate(self._members):
            if member.GetName() == wanted:
                return idx
        return -1

    def GetMember(self, name: Any) -> TArchiveMember | None:
        """``GetMember(name)``: member with ``name``, or ``None``."""
        idx = self.GetMemberIndex(name)
        return self._members[idx] if idx >= 0 else None

    def GetCurrentMember(self) -> TArchiveMember | None:
        return self._current

    def GetMemberPosition(self) -> int:
        return self._current.GetFilePosition() if self._current is not None else 0

    def GetMemberSize(self) -> int:
        return self._current.GetDecompressedSize() if self._current is not None else 0

    def SetCurrentMember(self, name: Any = None) -> int:
        """Select the member named ``name`` (or the constructor's member); 0 on success."""
        target = self._member_name if name is None else str(name)
        if target.isdigit():
            idx = int(target)
            if 0 <= idx < len(self._members):
                self._current = self._members[idx]
                self._member_name = self._current.GetName()
                return 0
        found = self.GetMember(target)
        if found is None:
            return -1
        self._current = found
        self._member_name = found.GetName()
        return 0

    @staticmethod
    def Open(url: Any, file: Any = None) -> TArchiveFile | None:
        """``TArchiveFile::Open(url[, file])``: open a ``path.zip#member`` ZIP archive."""
        archive, _, member = str(url).partition("#")
        if not archive or not zipfile.is_zipfile(archive):
            return None
        opened = TZIPFile(archive, member, file)
        opened.OpenArchive()
        return opened


def _member_from_zipinfo(info: zipfile.ZipInfo) -> TArchiveMember:
    """Populate a :class:`TArchiveMember` from a :class:`zipfile.ZipInfo` record."""
    member = TArchiveMember(info.filename, info.comment.decode("utf-8", errors="replace"))
    member._position = info.header_offset
    member._file_position = info.header_offset
    member._csize = info.compress_size
    member._dsize = info.file_size
    member._mod_time = int(calendar.timegm((*info.date_time, 0, 0, 0)))
    member._is_dir = info.is_dir()
    return member


class TZIPFile(TArchiveFile):
    """``TZIPFile``: ZIP-backed :class:`TArchiveFile` reading members via :mod:`zipfile`."""

    CLASS_TITLE = "A ZIP archive file"

    def __init__(self, archive: Any = "", member: Any = "", file: Any = None) -> None:
        super().__init__(archive, member, file)
        self._zip: zipfile.ZipFile | None = None

    def OpenArchive(self) -> int:
        """``OpenArchive()``: open the ZIP container and parse its directory."""
        if not self._archive_name or not zipfile.is_zipfile(self._archive_name):
            return -1
        self._zip = zipfile.ZipFile(self._archive_name, "r")
        return self.ParseDirectory()

    def ParseDirectory(self) -> int:
        """``ParseDirectory()``: load every ZIP central-directory entry."""
        if self._zip is None:
            return -1
        self._members = [_member_from_zipinfo(info) for info in self._zip.infolist()]
        if self._member_name:
            self.SetCurrentMember(self._member_name)
        elif self._members:
            self._current = self._members[0]
            self._member_name = self._current.GetName()
        return len(self._members)

    def ReadMember(self, name: Any = None) -> bytes:
        """Read and return the uncompressed bytes of ``name`` (or the current member)."""
        if self._zip is None:
            self.OpenArchive()
        if self._zip is None:
            return b""
        target = self._member_name if name is None else str(name)
        return self._zip.read(target)

    def Close(self) -> None:
        """``Close()``: close the underlying ZIP handle."""
        if self._zip is not None:
            self._zip.close()
            self._zip = None

    def __enter__(self) -> TZIPFile:
        if self._zip is None:
            self.OpenArchive()
        return self

    def __exit__(self, *why: Any) -> None:
        self.Close()
