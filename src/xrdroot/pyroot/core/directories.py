"""``TDirectory`` and ``gDirectory``: where objects made in a script are kept.

ROOT puts every histogram it makes in the current directory - memory, when
no file is open, and otherwise the file opened last - and ``TFile::Write``
writes what that directory holds. A script depends on this without saying
so: ``TFile("out.root", "RECREATE")``, book, fill, ``Write()``, and the
histograms are in the file. So here too: a directory holds a list of the
objects in memory, :func:`current_directory` is the one ``gDirectory`` means,
and ``cd`` changes it.

``gDirectory`` is a stand-in that is always the current directory, so a
script that took it with ``from ROOT import gDirectory`` before opening a
file still sees the file after. ``gFile`` is the same for the current file:
the file of the directory last gone into that was in one, until that file
closes - going back to memory leaves it be, as in ROOT.
"""

from __future__ import annotations

import threading
from typing import Any

from .collections import MUTEX, TList
from .messages import message
from .objects import Indent, TNamed, templated

__all__ = ["TDirectory", "gDirectory", "gFile", "current_directory"]

#: The current directory, once one has been gone into; memory until then.
_CURRENT: list[Any] = []

#: The current file: the file of the last directory gone into that was in one.
_FILE: list[Any] = []

#: Whether ROOT::EnableThreadSafety has been called. ROOT's current directory is then one per
#: thread, so that a thread working in its own file cannot be moved by another's cd - before
#: that it is the one directory of the process, which is what most programs see.
_THREADED: list[bool] = []

#: Each thread's own current directory and file, made on first use once the above is set.
_LOCAL = threading.local()


def enable_thread_local_directories() -> None:
    """``ROOT::EnableThreadSafety``'s effect on the current directory: from now, one per thread.

    The thread that asks for it stays where it is; any other starts in ``gROOT``.
    """
    if not _THREADED:
        _LOCAL.current, _LOCAL.file = list(_CURRENT), list(_FILE)
        _THREADED[:] = [True]


def _held(name: str, of_process: list[Any]) -> list[Any]:
    """The list holding ``name`` now: this thread's, or the process's before thread safety."""
    if not _THREADED:
        return of_process
    mine = getattr(_LOCAL, name, None)
    if mine is None:
        mine = []
        setattr(_LOCAL, name, mine)
    return mine


def current_directory() -> Any:
    """What ``gDirectory`` is now: the directory last gone into, or ``gROOT``."""
    here = _held("current", _CURRENT)
    if here:
        return here[0]
    from .troot import gROOT

    return gROOT


def set_current(directory: Any) -> None:
    """Go into ``directory``: what ``cd`` does, without the checks."""
    _held("current", _CURRENT)[:] = [directory]
    found = getattr(directory, "GetFile", None)
    held = found() if callable(found) else None
    if held is not None:
        _held("file", _FILE)[:] = [held]


def current_file() -> Any:
    """What ``gFile`` is now: the current file, or ``None`` when there is none."""
    here = _held("file", _FILE)
    return here[0] if here else None


def forget_file(file: Any) -> None:
    """A file closed is no longer ``gFile``, which ROOT leaves null."""
    here = _held("file", _FILE)
    if here and here[0] is file:
        here.clear()


def forget(obj: Any) -> None:
    """Take ``obj`` out of the directory it is kept in, if it is kept in one."""
    home = getattr(obj, "_directory", None)
    if home is not None:
        home.Remove(obj)



def _booked_as(obj: Any) -> str:
    """The class name ROOT's message gives an object booked into a directory.

    A histogram is appended from ``TH1::Build``, which ``TH1``'s own constructor calls,
    so its dynamic type is still ``TH1`` at that moment: ROOT says ``TH1`` for a
    ``TH2D`` or a ``TProfile`` too, and the name of the class a script wrote only
    afterwards.
    """
    return "TH1" if obj.InheritsFrom("TH1") else obj.ClassName()


class TDirectory(TNamed):
    """``TDirectory``: a named list of objects, and the directories below it."""

    def __init__(self, name: Any = "", title: Any = "", classname: str = "", mother: Any = None):
        super().__init__(name, title)
        self._list = TList()
        self._mother = mother

    # -- what it holds ----------------------------------------------------------

    def _destruct(self) -> None:
        """``~TDirectory``: let go of what it holds, and stop being the current directory."""
        self.Clear()
        if self._mother is not None:
            self._mother.Remove(self)
        if current_directory() is self:
            from .troot import gROOT

            set_current(self._mother if self._mother is not None else gROOT)

    def IsFolder(self) -> bool:
        """``IsFolder``: a directory is opened in a browser."""
        return True

    def Browse(self, b: Any = None) -> None:
        """``Browse``: the directory made current, and what it holds in memory handed over."""
        if b is not None:
            self.cd()
            for obj in list(self.GetList()):
                b.Add(obj, obj.GetName())

    def GetList(self) -> TList:
        """``GetList``: the objects in memory in this directory."""
        return self._list

    def GetListOfKeys(self) -> TList:
        """``GetListOfKeys``: the keys on file - none, for a directory in memory."""
        return TList()

    def Append(self, obj: Any, replace: bool = False) -> None:
        """``Append``: keep ``obj`` here - replacing, with ROOT's warning, one of its name.

        Finding the old one, taking it out and adding the new are one step to any other
        thread, as they are under the lock ``TROOT::Append`` takes: two threads booking a
        name at once would else both find, and both warn of, the one object.
        """
        with MUTEX:
            if replace and obj.GetName():
                self._replace(obj)
            self._list.Add(obj)
            if "_directory" in getattr(obj, "__dict__", {}):
                obj._directory = self

    def _replace(self, obj: Any) -> None:
        old = self._list.FindObject(obj.GetName())
        while old is not None:
            if old is not obj:
                message(
                    "Warning",
                    f"{self.ClassName()}::Append",
                    "Replacing existing %s: %s (Potential memory leak).",
                    _booked_as(obj),
                    obj.GetName(),
                )
            self.Remove(old)
            old = self._list.FindObject(obj.GetName())

    def Add(self, obj: Any, replace: bool = False) -> None:
        self.Append(obj, replace)

    def Remove(self, obj: Any) -> Any:
        """``Remove``: stop keeping ``obj`` here, and hand it back."""
        with MUTEX:
            found = self._list.Remove(obj)
            if found is not None and getattr(found, "_directory", None) is self:
                found._directory = None
            return found

    def Clear(self, option: str = "") -> None:
        with MUTEX:
            for obj in list(self._list):
                self.Remove(obj)

    def FindObject(self, name: Any) -> Any:
        """``FindObject``: an object in memory here, by name or by being it."""
        return self._list.FindObject(name)

    def FindObjectAny(self, name: Any) -> Any:
        """``FindObjectAny``: here, on the file, then in every directory below.

        ROOT answers this one "in memory or on file", unlike ``FindObject``, which sees only
        what this directory already holds: a key a file has not been asked for yet is still
        found, and reading it is what ``Get`` does. A directory that stands alone - no file
        behind it - has nothing to read, and ``Get`` answers nothing there.
        """
        found = self.FindObject(name)
        if found is None and isinstance(name, str):
            found = self.Get(name)
        for sub in self._subdirectories():
            found = found if found is not None else sub.FindObjectAny(name)
        return found

    def _subdirectories(self) -> list[Any]:
        return [obj for obj in self._list if isinstance(obj, TDirectory)]

    @templated
    def Get(self, namecycle: Any) -> Any:
        """``Get``: an object by name - ``dir/name`` walks down, ``;cycle`` is ignored here."""
        name = str(namecycle).split(";")[0]
        head, _, rest = name.partition("/")
        if rest:
            below = self.GetDirectory(head)
            return None if below is None else below.Get(rest)
        return self._list.FindObject(name)

    def __getitem__(self, name: str) -> Any:
        """``d["hpx"]``: an object by name, as PyROOT's directories give them - kept in
        ``_cached_items`` once found, as PyROOT keeps it; ``KeyError`` if there is none."""
        cached = self.__dict__.setdefault("_cached_items", {})
        if name not in cached:
            found = self.Get(name)
            if found is None:
                raise KeyError(f"{self.ClassName()} {self.GetName()!r} has no object {name!r}")
            cached[name] = found
        return cached[name]

    @staticmethod
    def DecodeNameCycle(
        namecycle: Any, name: Any, cycle: Any, namesize: int = 0
    ) -> None:
        """``TDirectory::DecodeNameCycle``: split ``name;cycle`` into buffer and 16-bit cycle."""
        base, sep, raw = str(namecycle).partition(";")
        limit = int(namesize) - 1 if int(namesize) > 0 else len(base)
        encoded = base.encode("utf-8")[:limit]
        if hasattr(name, "__setitem__"):
            for i, byte in enumerate(encoded):
                name[i] = byte
            if len(encoded) < len(name):
                name[len(encoded)] = 0
        cyc = _parse_cycle(raw) if sep else 9999
        if hasattr(cycle, "value"):
            cycle.value = cyc

    def GetObject(self, namecycle: Any, holder: Any = None) -> Any:
        """``GetObject(name, ptr)``: what ``Get`` finds, read *as the class the pointer names*,
        into ``ptr`` - and handed back.

        C++ passes the pointer by reference to be set, ``nullptr`` if nothing is
        found; the translator hands over a cell (anything with a ``.value``),
        which is set the same way. Anything else given is left alone. The cell
        carries the C++ type the pointer was declared with, and ROOT reads the
        key as that class - an older model's record filling the class the session
        declares now, members by name, where the two differ.
        """
        found = self.Get(namecycle)
        if hasattr(holder, "value"):
            from .declared import requested_object

            ctype = str(getattr(holder, "ctype", "") or "")
            found = requested_object(found, ctype)
            if found is not None and not _matches_requested(found, ctype):
                found = None
            holder.value = found
        return found

    def GetObjectChecked(self, namecycle: Any, classname: Any) -> Any:
        """``GetObjectChecked(name, cl)``: ``Get(name)`` only when the object matches ``cl``."""
        found = self.Get(namecycle)
        if found is None:
            return None
        wanted = classname.GetName() if hasattr(classname, "GetName") else str(classname)
        return found if _matches_requested(found, wanted) else None

    def GetDirectory(self, path: Any, printError: bool = False, funcname: str = "") -> Any:
        """``GetDirectory``: the directory at ``path`` below this one, or ``None``."""
        here: Any = self
        for part in str(path).strip("/").split("/"):
            if part in ("", "."):
                continue
            here = here._mother if part == ".." else here._child(part)
            if here is None:
                return None
        return here

    def _child(self, name: str) -> Any:
        found = self.Get(name)
        return found if isinstance(found, TDirectory) else None

    # -- where it is ---------------------------------------------------------------

    def GetMother(self) -> Any:
        return self._mother

    def GetMotherDir(self) -> Any:
        return self._mother

    def GetFile(self) -> Any:
        """``GetFile``: the file this directory is in, or ``None`` in memory."""
        return None if self._mother is None else self._mother.GetFile()

    def GetPath(self) -> str:
        """``GetPath``: ``file.root:/dir/sub``, or ``PyROOT:/`` for memory."""
        if self._mother is None:
            return f"{self.GetName()}:/"
        above = self._mother.GetPath().rstrip("/")
        return f"{above}/{self.GetName()}"

    def pwd(self) -> None:
        """``pwd``: print where this directory is."""
        print(self.GetPath())

    @staticmethod
    def CurrentDirectory() -> Any:
        """``TDirectory::CurrentDirectory``: the directory a file's objects are made in now."""
        return current_directory()

    @staticmethod
    def Cd(path: Any) -> bool:
        """``TDirectory::Cd``: go to ``path`` - ``file.root:/dir``, or a path from the
        directory current now."""
        return bool(current_directory().cd(path))

    def cd(self, path: Any = None) -> bool:
        """``cd``: make this directory - or the one ``path`` names below it - the current one."""
        target = self if not path else self.GetDirectory(path)
        if target is None and path and ":" in str(path):
            target = _in_open_file(str(path))
        if target is None:
            self._unknown(str(path))
            return False
        set_current(target)
        return True

    def _unknown(self, path: str) -> None:
        """ROOT's error for a path that leads nowhere: from the directory the walk reached, of
        the part of the path missing there - and none above the top of a file, which ROOT
        reaches quietly."""
        here: Any = self
        parts = [path] if ":" in path else [p for p in path.strip("/").split("/") if p != "."]
        for part in parts:
            below = here._mother if part == ".." else here._child(part)
            if below is None:
                if part != "..":
                    message("Error", f"{here.ClassName()}::cd", "Unknown directory %s", part)
                return
            here = below

    def mkdir(self, name: Any, title: Any = "", returnExistingDirectory: bool = False) -> Any:
        """``mkdir``: a directory below this one, in memory; ``a/b`` makes both."""
        head, _, rest = str(name).strip("/").partition("/")
        found = self._child(head)
        if found is None:
            found = self._made_directory(head, str(title) if not rest else "")
        elif not rest and not returnExistingDirectory:
            message(
                "Error", f"{self.ClassName()}::mkdir", "An object with name %s exists already", head
            )
            return None
        return found.mkdir(rest, title, returnExistingDirectory) if rest else found

    def _made_directory(self, name: str, title: str) -> Any:
        made = TDirectory(name, title, mother=self)
        self.Append(made)
        return made

    def rmdir(self, name: Any) -> None:
        """``rmdir``: the key ``name`` dropped, a directory with everything below it.

        ROOT looks ``name`` up in this directory's own list, so ``a/b`` and ``..``
        find nothing, and it drops whatever key answers to it - a histogram as
        readily as a directory, which is why a name that is not a directory is
        not an error. A directory that was current leaves this one current;
        ROOT leaves ``gDirectory`` null there, which a Python script cannot be
        given.
        """
        if not str(name):
            return
        found = self.FindObject(str(name))
        if found is None:
            return
        if isinstance(found, TDirectory) and current_directory() is found:
            set_current(self)
        self.Remove(found)
        if isinstance(found, TDirectory):
            found.Clear()

    def IsWritable(self) -> bool:
        return False

    # -- writing -------------------------------------------------------------------------

    def WriteTObject(self, obj: Any, name: Any = None, option: Any = "", bufsize: int = 0) -> int:
        """``WriteTObject``: refused, with ROOT's error, for a directory not in a file."""
        called = str(name) if name else obj.GetName()
        message(
            "Error",
            f"{self.ClassName()}::WriteTObject",
            "The current directory (%s) is not associated with a file. "
            "The object (%s) has not been written.",
            self.GetName(),
            called,
        )
        return 0

    def WriteObject(self, obj: Any, name: Any = None, option: Any = "", bufsize: int = 0) -> int:
        """``WriteObject(obj, name)`` - or, as PyROOT has it, ``WriteObject(obj)`` under the
        object's own name."""
        return self.WriteTObject(obj, obj.GetName() if name is None else name, option)

    def Write(self, name: Any = None, option: int = 0, bufsize: int = 0) -> int:
        """``Write``: every object in memory here writes itself, each directory its own."""
        total = 0
        previous = current_directory()
        set_current(self)
        try:
            for obj in list(self._list):
                total += obj.Write()
        finally:
            set_current(previous)
        return total

    def SaveSelf(self, force: bool = False) -> None:
        """``SaveSelf``: write this directory's own record, which closing the file does."""

    def ls(self, option: str = "") -> None:
        """``ls``: what is in memory here, one level in."""
        self._ls_memory(option)

    def _ls_memory(self, option: str) -> None:
        Indent.deeper()
        try:
            for obj in _chosen(self._list, option):
                obj.ls(option)
        finally:
            Indent.deeper(-1)

    def Close(self, option: str = "") -> None:
        self.Clear()

    def DeleteAll(self, option: str = "") -> None:
        self.Clear()

    def Delete(self, namecycle: Any = "") -> None:
        """``Delete(name)``: forget the object called ``name``; ``"*"`` forgets them all."""
        text = str(namecycle).split(";")[0]
        for obj in list(self._list):
            if text in ("*", "") or obj.GetName() == text:
                self.Remove(obj)

    def ReadAll(self, option: str = "") -> None:
        """``ReadAll``: bring every object on file into memory, which a memory one has done."""

    class TContext:
        """``TDirectory::TContext``: go back to the directory it was made in - or the one
        given first of two - when left.

        >>> with ROOT.TDirectory.TContext():            # doctest: +SKIP
        ...     f = ROOT.TFile("out.root", "RECREATE")
        """

        def __init__(self, *directories: Any) -> None:
            # ``TContext(previous, new)``: it is ``previous`` that is gone back to, and
            # ``new`` - ``nullptr`` included, which leaves no directory current - that is
            # gone into; ``TContext()`` only remembers where it was.
            self._previous = directories[0] if len(directories) == 2 else current_directory()
            if not directories:
                return
            chosen = directories[-1]  # ``TDirectory::TContext::CdNull`` for a null one
            set_current(chosen.__real__() if hasattr(chosen, "__real__") else chosen)

        def __enter__(self) -> Any:
            return self

        def __exit__(self, *exc: object) -> None:
            set_current(self._previous)


def _chosen(held: Any, option: str) -> list[Any]:
    """What an ``ls`` with ``option`` lists: all, or the names the wildcard matches."""
    import fnmatch

    text = str(option).strip()
    if text.startswith("-m") or text.startswith("-d"):
        text = text[2:]
    if not text:
        return list(held)
    return [obj for obj in held if fnmatch.fnmatchcase(obj.GetName(), text)]


class _CurrentDirectory:
    """``gDirectory``: whichever directory is current now, answering as that one."""

    def __getattr__(self, name: str) -> Any:
        return getattr(current_directory(), name)

    def __eq__(self, other: object) -> bool:
        return current_directory() is (
            other.__real__() if isinstance(other, _CurrentDirectory) else other
        )

    def __hash__(self) -> int:
        return id(self)

    def __real__(self) -> Any:
        """The directory this stands for right now."""
        return current_directory()

    def __assign__(self, directory: Any) -> None:
        """``gDirectory = dir``: the current directory is ``dir`` from now on."""
        set_current(directory.__real__() if hasattr(directory, "__real__") else directory)

    def __repr__(self) -> str:
        return repr(current_directory())


#: ``gDirectory``, always the current directory.
gDirectory: Any = _CurrentDirectory()


class _CurrentFile:
    """``gFile``: whichever file is current now, answering as that one - and false, as a
    null pointer is, when there is none."""

    def __getattr__(self, name: str) -> Any:
        held = current_file()
        if held is None:
            raise AttributeError(f"gFile is null, so it has no {name}: no file is open")
        return getattr(held, name)

    def __bool__(self) -> bool:
        return current_file() is not None

    def __eq__(self, other: object) -> bool:
        return current_file() is (other.__real__() if isinstance(other, _CurrentFile) else other)

    def __hash__(self) -> int:
        return id(self)

    def __real__(self) -> Any:
        """The file this stands for right now, or ``None``."""
        return current_file()

    def __assign__(self, file: Any) -> None:
        """``gFile = f``: the current file is ``f`` - or none - from now on."""
        _FILE[:] = [] if file is None or file == 0 else [file]

    def __repr__(self) -> str:
        return repr(current_file())


#: ``gFile``, always the current file.
gFile: Any = _CurrentFile()


def _parse_cycle(raw: str) -> int:
    """Parse ``name;cycle`` suffix as signed 16-bit ``short`` (overflow or bad text -> 0)."""
    try:
        parsed = int(raw)
    except ValueError:
        return 0
    return parsed if -32768 <= parsed <= 32767 else 0


def _matches_requested(found: Any, spelled: str) -> bool:
    """Whether ``found`` satisfies ``GetObject``'s requested C++ pointer class."""
    name = spelled.replace("const ", "").replace("*", "").strip()
    if not name or name in ("void", "TObject") or not hasattr(found, "InheritsFrom"):
        return True
    from .reflection import TClass

    cls = TClass.GetClass(name)
    if cls is None or not cls.HasDictionary():
        return True
    return bool(found.InheritsFrom(name))


def _in_open_file(path: str) -> Any:
    """``file.root:/dir``: the directory ``dir`` of the open file called ``file.root``, if any."""
    from .troot import gROOT

    name, _, inside = path.partition(":")
    for opened in gROOT.GetListOfFiles():
        if opened.GetName() == name:
            return opened.GetDirectory(inside) if inside.strip("/") else opened
    return None
