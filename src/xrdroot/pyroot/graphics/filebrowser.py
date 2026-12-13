"""``TGFileBrowser``: the *Files* panel's behaviour - ROOT's browsing, method for method.

``TGFileBrowser`` is, in ROOT's own words, the real core of the browser. It
fills the list tree as objects ``Browse`` themselves into it, and it decides
what a click and a double click do: a key is read, a directory listed, a
histogram drawn with the draw option, a leaf drawn from its tree, a ``.root``
file opened, a macro run, a text file loaded into the editor. This is that
class, its methods named and ordered as ROOT's, over the Qt panel of
:mod:`xrdroot.gui.browser`. What ROOT does through the interpreter - opening a
file, running an action from ``root.mimes`` - goes through ``gROOT.ProcessLine``
here too, so the same lines run.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from typing import Any

from ...errors import ROOTError
from ...gui.browser.filepanel import FILE_TYPES, FilePanel
from ...gui.browser.icons import icon
from ...gui.browser.listtree import ListTreeItem, kButton3
from ..core import programs
from ..core.collections import TObjString
from ..core.directories import current_directory
from ..core.environ import gEnv
from ..core.folders import TSystemDirectory, TSystemFile
from ..core.messages import Error
from ..core.troot import gROOT
from . import mimes

__all__ = ["TGFileBrowser"]

#: How many keys a directory shows before they are grouped, from ``Browser.GroupView``.
GROUP_VIEW = 10000

#: The filter dialog's question, as ``RequestFilter`` asks it.
FILTER_QUESTION = 'Enter filter expression:\n(empty string "" or "*" to remove filter)'


class TGFileBrowser:
    """The *Files* panel: the list tree, what fills it, and what its clicks do."""

    classname = "TGFileBrowser"

    def __init__(self, browser: Any = None, new_browser: Any = None) -> None:
        self.panel = FilePanel()
        self.fListTree = self.panel.tree
        self.fBrowser = browser
        self.fNewBrowser = new_browser
        self.fListLevel: ListTreeItem | None = None
        self.fRootDir: ListTreeItem | None = None
        self.fCurrentDir: ListTreeItem | None = None
        self.fFilter: str | None = None
        self.fFilterStr = "*"
        self.fFilteredItems: dict[int, str] = {}
        self.fSortedItems: list[ListTreeItem] = []
        self.fShowHidden = str(gEnv.GetValue("Browser.ShowHidden", "no")).lower() in ("1", "yes")
        self.fGroupSize = max(_int(gEnv.GetValue("Browser.GroupView", str(GROUP_VIEW))), 11)
        self.fNKeys = self.fCnt = 0
        self.fDblClick = False
        #: Asks for a line of text: ``(title, question, default)``, ``None`` when cancelled.
        self.ask_text: Callable[[str, str, str], str | None] = _ask_text
        self.fListTree.on_clicked.append(self.Clicked)
        self.fListTree.on_double_clicked.append(self.DoubleClicked)
        self.fListTree.on_checked.append(self.Checked)
        self.panel.on_sort.append(self.ToggleSort)
        self.panel.on_filter.append(self.RequestFilter)
        self.panel.on_refresh.append(self.Refresh)
        self.panel.on_file_type.append(self.ApplyFilter)
        if new_browser is not None:
            new_browser.SetActBrowser(self)

    def ClassName(self) -> str:
        return self.classname

    def GetListTree(self) -> Any:
        return self.fListTree

    def GetDrawOption(self) -> str:
        """``GetDrawOption``: what the *Draw Option* box says."""
        return self.panel.GetDrawOption()

    # -- TBrowserImp: filling the tree ---------------------------------------------------

    def Add(self, obj: Any, name: Any = None, check: int = -1) -> None:
        """``Add``: one entry under the level being filled, its picture by its class.

        A directory of the file system is left to the file system's own tree; a key
        is added by ``AddKey``, which groups a directory's thousands; anything else
        once under its name, with a checkbox when ``check`` asks for one.
        """
        if obj is None or _inherits(obj, "TSystemDirectory"):
            return
        text = str(name) if name else _name(obj)
        if not self._passes_filter(text):
            return
        if _inherits(obj, "TKey"):
            self.AddKey(self.fListLevel, obj, text)
            return
        if self.fListTree.FindChildByName(self.fListLevel, text) is not None:
            return
        made = self.fListTree.AddItem(self.fListLevel, text, obj, checkbox=check > -1,
                                      **_pictures(obj))  # fmt: skip
        if check > -1:
            self.fListTree.CheckItem(made, bool(check))
        made.SetDNDSource(True)
        made.SetTipText(_tool_tip(obj))

    def _passes_filter(self, text: str) -> bool:
        """Whether ``text`` matches the filter set on the level being filled, if any."""
        pattern = self.fFilteredItems.get(id(self.fListLevel))
        return pattern is None or _wildcard(pattern).search(text) is not None

    def AddKey(self, item: ListTreeItem | None, obj: Any, name: Any = None) -> None:
        """``AddKey``: a key under ``item``, in groups of ``Browser.GroupView`` when many.

        A directory of more keys than the group size shows them in groups named by
        their first and last keys, so the tree stays quick to open.
        """
        if item is None:
            return
        text = str(name) if name else _name(obj)
        home = self._key_group(item, text)
        if self.fListTree.FindChildByName(home, text) is None:
            made = self.fListTree.AddItem(home, text, obj, **_pictures(obj))
            made.SetDNDSource(True)
            made.SetTipText(_tool_tip(obj))
        self.fCnt += 1

    def _key_group(self, item: ListTreeItem, text: str) -> ListTreeItem:
        """The item a key goes under: ``item`` itself, or the group of keys it falls in."""
        if self.fNKeys <= self.fGroupSize:
            return item
        groups = item._children
        if self.fCnt % self.fGroupSize == 0 or not groups:
            if groups:
                groups[-1].Rename(f"{groups[-1].GetText()}-{text}")
            self.fListTree.AddItem(item, text, None, icon("folder"))
        last = item._children[-1]
        if self.fCnt >= self.fNKeys - 1 and "-" not in last.GetText():
            last.Rename(f"{last.GetText()}-{text}")
        return last

    def BrowseObj(self, obj: Any) -> None:
        """``BrowseObj``: ``obj`` added at the top and browsed; for ``gROOT``, the whole start.

        ``gROOT`` browses its browsables - ``root`` and ``ROOT Files`` - and then the
        file system's root is added and opened down to the working directory, as
        ROOT's browser opens.
        """
        if self.fNewBrowser is not None:
            self.fNewBrowser.SetActBrowser(self)
        if obj is not gROOT and self._top_item(obj) is None:
            self.fListLevel = None
            self.Add(obj)
            self.fListLevel = self._top_item(obj)
            self.fListTree.HighlightItem(self.fListLevel)
            if self.fListLevel is not None and obj.IsFolder():
                self.fListTree.OpenItem(self.fListLevel)
        if self.fBrowser is not None:
            obj.Browse(self.fBrowser)
        if obj is gROOT:
            self.AddFSDirectory("/")
            self.GotoDir(os.getcwd())
            if len(gROOT.GetListOfFiles()):
                self.Selected()

    def _top_item(self, obj: Any) -> ListTreeItem | None:
        return self.fListTree.FindItemByObj(self.fListTree.GetFirstItem(), obj)

    def AddFSDirectory(self, entry: str, path: str | None = None, opt: str = "") -> None:
        """``AddFSDirectory``: the file system's root at the top of the tree, once."""
        del path, opt  # the volumes of a Windows machine, which this file system has none of
        if self.fRootDir is None and self.fListTree.FindChildByName(None, entry) is None:
            self.fRootDir = self.fListTree.AddItem(None, entry, None, icon("ofolder"),
                                                   closed=icon("folder"))  # fmt: skip

    def GotoDir(self, path: str) -> None:
        """``GotoDir``: every directory from the root down to ``path`` opened and listed.

        ``Browser.ExpandDirectories: no`` keeps the parents unlisted, as on a slow
        network disk; the last directory is always listed.
        """
        item = self.fRootDir
        if item is None:
            return
        self.fListTree.OpenItem(item)
        expand = str(gEnv.GetValue("Browser.ExpandDirectories", "yes")).lower() == "yes"
        for token in [part for part in path.split("/") if part]:
            found = self.fListTree.FindChildByName(item, token)
            item = found if found is not None else self._directory_item(item, token)
            self.fListTree.OpenItem(item)
            if expand:
                self.DoubleClicked(item, 1)
        self.fListTree.HighlightItem(item)
        self.DoubleClicked(item, 1)
        self.fListTree.AdjustPosition(item)

    def _directory_item(self, parent: ListTreeItem, name: str) -> ListTreeItem:
        return self.fListTree.AddItem(parent, name, None, icon("ofolder"), closed=icon("folder"))

    def Selected(self, *_given: Any) -> None:
        """``Selected``: the *ROOT Files* entry opened and browsed again, as after an Open."""
        files = gROOT.GetListOfFiles()
        item = self.fListTree.FindChildByData(None, files)
        if item is None:
            return
        self.fListTree.ClearHighlighted()
        self.fListLevel = item
        self.fListTree.HighlightItem(item)
        self.fListTree.OpenItem(item)
        self.BrowseObj(files)
        self.fListTree.widget.scrollToTop()  # ROOT Files is second: root shows above it

    # -- clicks ----------------------------------------------------------------------------

    def Clicked(self, item: ListTreeItem, btn: int, x: int, y: int) -> None:
        """``Clicked``: the entry made the level to fill; its object read, or its menu shown.

        A key's object is read, a leaf's or a branch's directory made current, and a
        right click (``btn`` 3) opens the object's context menu - or, on the file
        system, the directory's or the file's.
        """
        self.fListLevel = item
        self.CheckSorted(item, True)
        self.CheckFiltered(item, True)
        obj = item.GetUserData()
        if obj is not None and (not _inherits(obj, "TObjString") or not self._exists(item)):
            obj = self._clicked_key(item, obj)
            if _inherits(obj, "TLeaf") or _inherits(obj, "TBranch"):
                self.Chdir(item)
            if btn == kButton3:
                self._context(x, y, obj)
            return
        self._clicked_path(item, btn, x, y)

    def _clicked_path(self, item: ListTreeItem, btn: int, x: int, y: int) -> None:
        """A click on the file system: the current directory set, and its menu on a right one."""
        full = self.FullPathName(item)
        if not os.path.exists(full):
            return
        directory = os.path.isdir(full)
        self.fCurrentDir = item if directory else item.GetParent()
        if btn == kButton3:
            shown = (TSystemDirectory(item.GetText(), full) if directory
                     else TSystemFile(item.GetText(), os.path.dirname(full)))  # fmt: skip
            self._context(x, y, shown)

    def _context(self, x: int, y: int, obj: Any) -> None:
        if self.fNewBrowser is not None:
            self.fNewBrowser.ContextMenu(x, y, obj)

    def _clicked_key(self, item: ListTreeItem, obj: Any) -> Any:
        """A key clicked once: read - except a geometry's, which ROOT leaves for a double click,
        as reading one builds the whole detector."""
        if _inherits(obj, "TKey") and str(obj.GetClassName()) == "TGeoManager":
            self.Chdir(item)
            return obj
        return self._read_key(item, obj)

    def _read_key(self, item: ListTreeItem, obj: Any) -> Any:
        """A key's object, read with its directory current, kept on the entry when a folder."""
        if not _inherits(obj, "TKey"):
            return obj
        self.Chdir(item)
        read = obj.ReadObj()
        if read is None:
            return obj
        if _inherits(read, "TDirectory") or _inherits(read, "TList"):
            item.SetUserData(read)
        return read

    def Chdir(self, item: ListTreeItem | None) -> None:
        """``Chdir``: the nearest directory above the entry made ``gDirectory``."""
        while item is not None:
            obj = item.GetUserData()
            if obj is not None and _inherits(obj, "TDirectory"):
                obj.cd()
                return
            item = item.GetParent()

    def DoubleClicked(self, item: ListTreeItem, btn: int = 1) -> None:
        """``DoubleClicked``: the entry's object given its action, or its path opened.

        The level being filled becomes the entry, so what the object's ``Browse``
        adds goes beneath it.
        """
        del btn
        if self.fNewBrowser is not None:
            self.fNewBrowser.SetActBrowser(self)
        self.fListLevel = item
        self.CheckSorted(item, True)
        self.CheckFiltered(item, True)
        obj = item.GetUserData()
        if obj is not None and not _inherits(obj, "TSystemFile"):
            if not _inherits(obj, "TObjString") or not self._exists(item):
                self._double_clicked_object(item, obj)
                return
        self._double_clicked_path(item)

    def _double_clicked_object(self, item: ListTreeItem, obj: Any) -> None:
        """An object's action: ``->Browse()``, ``->Draw()``, a line of C++, or ``Browse``."""
        if _inherits(obj, "TDirectory"):
            self.fNKeys = len(obj.GetListOfKeys() or ())
        elif _inherits(obj, "TLeaf") or _inherits(obj, "TBranch"):
            self.Chdir(item)
        obj = self._read_key(item, obj)
        if self.fBrowser is not None:
            self.fBrowser.SetDrawOption(self.GetDrawOption())
        self.fDblClick = True
        try:
            self._act(obj)
        except ROOTError as why:
            self._report_error(why)
            return
        finally:
            self.fDblClick = False
            self.fNKeys = self.fCnt = 0
        if self.fNewBrowser is not None:
            self.fNewBrowser.PadModified()

    def _report_error(self, why: ROOTError) -> None:
        """Report an unbrowsable object cleanly instead of raising out of the Qt click slot."""
        Error("TGFileBrowser::DoubleClicked", "%s", str(why))
        if self.fNewBrowser is not None:
            self.fNewBrowser.SetStatusText(str(why), 0)

    def _act(self, obj: Any) -> None:
        act = mimes.action(mimes.icon_name(obj) if _inherits(obj, "TKey") else _class(obj))
        if act is None or act == "->Browse()":
            if self.fBrowser is not None and not _inherits(obj, "TFormula"):
                obj.Browse(self.fBrowser)
        elif act == "->Draw()":
            obj.Draw(self.GetDrawOption())
            _update_pad()
        else:
            gROOT.ProcessLine(act.replace("%s", _name(obj)) if "%s" in act else _name(obj) + act)

    def _double_clicked_path(self, item: ListTreeItem) -> None:
        """A file-system entry: a directory listed, or a file opened by its type."""
        full = self.FullPathName(item)
        if os.path.isdir(full):
            self.fCurrentDir = item
            self._list_directory(item, full)
        elif os.path.exists(full):
            self.fCurrentDir = item.GetParent()
            self._open_file(item, full)

    def _list_directory(self, item: ListTreeItem, full: str) -> None:
        """``DoubleClicked`` on a directory: its directories, then its files, sorted.

        Hidden entries are left out unless ``Browser.ShowHidden`` says otherwise, and
        files are filtered by the *Filter* box's pattern.
        """
        listed = TSystemDirectory(item.GetText(), full).GetListOfFiles()
        entries = sorted(listed or (), key=lambda entry: entry.GetName())
        folders = [isinstance(entry, TSystemDirectory) for entry in entries]
        for entry, folder in zip(entries, folders, strict=True):
            if folder and self._shown(entry.GetName()):
                self._add_directory(item, entry.GetName())
        for entry, folder in zip(entries, folders, strict=True):
            if not folder and self._shown(entry.GetName()) and self._filtered(entry):
                self._add_file(item, full, entry.GetName())

    def _shown(self, name: str) -> bool:
        return name not in (".", "..") and (self.fShowHidden or not name.startswith("."))

    def _filtered(self, entry: Any) -> bool:
        return self.fFilter is None or _wildcard(self.fFilter).search(entry.GetName()) is not None

    def _add_directory(self, item: ListTreeItem, name: str) -> None:
        if self.fListTree.FindChildByName(item, name) is None:
            self._directory_item(item, name)

    def _add_file(self, item: ListTreeItem, directory: str, name: str) -> None:
        if self.fListTree.FindChildByName(item, name) is not None:
            return
        full = os.path.join(directory, name)
        try:
            tip = _file_info(name, full)
        except OSError:  # gone since the directory was listed - another program's file
            return
        picture = mimes.file_icon(name, os.access(full, os.X_OK))
        made = self.fListTree.AddItem(item, name, TObjString(f"file://{full}\r\n"), icon(picture))
        made.SetDNDSource(True)
        made.SetTipText(tip)

    def _open_file(self, item: ListTreeItem, full: str) -> None:
        """A file's double click: a ROOT file opened and browsed, a text file into the editor,
        anything else its ``root.mimes`` action."""
        name = os.path.basename(full)
        if name.endswith(".root"):
            self._open_root_file(item, full)
        elif _is_text(full) and not name.endswith(".C") and self._load_in_editor(full):
            return
        else:
            self.XXExecuteDefaultAction(TSystemFile(name, os.path.dirname(full)))

    def _open_root_file(self, item: ListTreeItem, full: str) -> None:
        opened = _open_file_named(full)
        if opened is None:
            return
        item.SetUserData(opened)
        self.fNKeys = len(opened.GetListOfKeys() or ())
        self.fCnt = 0
        self.fListLevel = item
        if self.fBrowser is not None:
            opened.Browse(self.fBrowser)
        self.fNKeys = self.fCnt = 0
        self.fListTree.OpenItem(item)

    def _load_in_editor(self, full: str) -> bool:
        """Load a text file into the editor in front, as ROOT does; whether there was one."""
        editor = self.fNewBrowser.current_editor() if self.fNewBrowser is not None else None
        return bool(editor is not None and editor.LoadFile(full))

    def XXExecuteDefaultAction(self, obj: Any) -> int:
        """The ``root.mimes`` action of a file: ``!`` runs a shell command, the rest the
        interpreter, ``%s`` standing for the file's name, run in the file's directory."""
        act = mimes.action(obj.GetName())
        if self.fBrowser is not None:
            self.fBrowser.SetDrawOption(self.GetDrawOption())
        if act is None:
            return 0
        line = act.replace("%s", obj.GetName())
        here = os.getcwd()
        os.chdir(obj.GetTitle() or here)
        try:
            if line.startswith("!"):
                return programs.execute(line[1:])
            return _int(gROOT.ProcessLine(line))
        finally:
            os.chdir(here)

    def Checked(self, obj: Any, checked: bool) -> None:
        """``Checked``: an entry's checkbox turned, passed on to the browser's signal."""
        if self.fNewBrowser is not None:
            self.fNewBrowser.Checked(obj, checked)

    # -- paths -----------------------------------------------------------------------------

    def FullPathName(self, item: ListTreeItem) -> str:
        """``FullPathName``: the entry's text below each of its parents', as a path."""
        parts: list[str] = []
        walked: ListTreeItem | None = item
        while walked is not None:
            parts.append(walked.GetText())
            walked = walked.GetParent()
        return os.path.expanduser(os.path.join(*reversed(parts)))

    def DirName(self, item: ListTreeItem) -> str:
        return os.path.dirname(self.FullPathName(item))

    def _exists(self, item: ListTreeItem) -> bool:
        return os.path.exists(self.FullPathName(item))

    # -- filtering, sorting, refreshing ----------------------------------------------------

    def ApplyFilter(self, index: int) -> None:
        """``ApplyFilter``: the file-type box's pattern applied to the directory showing.

        The box's entries are 0 for every file and 1 to 3 for ROOT's three patterns;
        ``-1`` is a pattern typed into it.
        """
        typed = self.panel.file_type_text()
        if 1 <= index < len(FILE_TYPES):
            self.fFilter = FILE_TYPES[index][1]
        elif index < 0 and typed and not typed.startswith("All Files"):
            self.fFilter = typed
        else:
            self.fFilter = None
        item = self.fCurrentDir or self.fRootDir
        if item is None:
            return
        self.fListTree.DeleteChildren(item)
        self.DoubleClicked(item, 1)

    def RequestFilter(self) -> None:
        """``RequestFilter``: a pattern asked for, and the entry showing only what matches.

        Cancelling leaves things as they were; ``*`` or nothing takes the filter off.
        """
        item = self.fListLevel
        if item is None:
            self.CheckFiltered(None, True)
            return
        answer = self.ask_text("Filter", FILTER_QUESTION, self.fFilterStr)
        if answer is None:
            self.CheckFiltered(item, True)
            return
        if answer.strip() in ("", "*"):
            self.fFilteredItems.pop(id(item), None)
        else:
            self.fFilterStr = answer
            self.fFilteredItems[id(item)] = answer
        self.fListTree.DeleteChildren(item)
        self.DoubleClicked(item, 1)
        self.CheckFiltered(item, True)

    def CheckFiltered(self, item: ListTreeItem | None, but: bool = False) -> bool:
        """Whether the entry has a filter; with ``but``, the filter button shown so."""
        pattern = self.fFilteredItems.get(id(item)) if item is not None else None
        if pattern is not None:
            self.fFilterStr = pattern
        if but:
            tip = f"Showing only '{pattern}'" if pattern is not None else "Filter Content..."
            self.panel.set_engaged(self.panel.filter_button, pattern is not None, tip)
        return pattern is not None

    def CheckSorted(self, item: ListTreeItem, but: bool = False) -> bool:
        """Whether the entry's level is sorted; with ``but``, the sort button shown so."""
        level = item if item.GetFirstChild() is not None else item.GetParent()
        found = any(level is sorted_item for sorted_item in self.fSortedItems)
        if but:
            self.panel.set_engaged(self.panel.sort_button, found)
        return found

    def ToggleSort(self) -> None:
        """``ToggleSort``: the level's entries sorted alphabetically, or put back as listed."""
        if self.fListLevel is None:
            self.panel.set_engaged(self.panel.sort_button, False)
            return
        item = self.fListLevel
        if item.GetFirstChild() is None:
            item = item.GetParent() or item
        if not self.CheckSorted(item):
            self.fListTree.SortChildren(item)
            self.fSortedItems.append(item)
            self.panel.set_engaged(self.panel.sort_button, True)
            return
        self.fSortedItems = [kept for kept in self.fSortedItems if kept is not item]
        self.fListTree.DeleteChildren(item)
        self.DoubleClicked(item, 1)
        self.panel.set_engaged(self.panel.sort_button, False)

    def Refresh(self, force: bool = False) -> None:
        """``Refresh``: ``Update`` soon after, as ROOT's timer does it."""
        del force
        from ...gui.browser.qt import single_shot

        single_shot(200, self._updated)

    def _updated(self) -> None:
        """``Update`` from the timer: a failure said as ROOT says one, never raised into the
        loop that serves every window."""
        try:
            self.Update()
        except Exception as failure:  # whatever went wrong on disk is reported, not raised
            Error("TGFileBrowser::Update", "%s", str(failure))

    def Update(self) -> None:
        """``Update``: closed files dropped, open ones listed, the directory showing re-read."""
        self._forget_closed_files()
        if len(gROOT.GetListOfFiles()):
            saved = self.fListLevel
            self.Selected()
            self.fListLevel = saved
        item = self.fCurrentDir or self.fRootDir
        if item is None:
            return
        for child in list(item._children):
            if child.GetUserData() is None or _inherits(child.GetUserData(), "TObjString"):
                if not self._exists(child):
                    self.fListTree.DeleteItem(child)
        saved = self.fListLevel
        self.DoubleClicked(item, 1)
        self.fListLevel = saved

    def _forget_closed_files(self) -> None:
        files = gROOT.GetListOfFiles()
        holder = self.fListTree.FindChildByData(None, files)
        open_now = {id(opened) for opened in files}
        for child in list(holder._children if holder is not None else ()):
            if id(child.GetUserData()) not in open_now:
                self.fListTree.DeleteItem(child)

    def RecursiveRemove(self, obj: Any) -> None:
        """``RecursiveRemove``: every entry standing for ``obj`` taken out of the tree."""
        for top in self.fListTree.top_items():
            if top.GetUserData() is obj:
                self.fListTree.DeleteItem(top)
            else:
                self.fListTree.RecursiveDeleteItem(top, obj)


def _inherits(obj: Any, classname: str) -> bool:
    asked = getattr(obj, "InheritsFrom", None)
    if callable(asked):
        return bool(asked(classname))
    return any(kind.__name__ == classname for kind in type(obj).__mro__)


def _name(obj: Any) -> str:
    getter = getattr(obj, "GetName", None)
    return str(getter()) if callable(getter) else str(obj)


def _class(obj: Any) -> str:
    named = getattr(obj, "ClassName", None)
    return str(named()) if callable(named) else type(obj).__name__


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _pictures(obj: Any) -> dict[str, Any]:
    """``GetObjPicture``: the class's picture from ``root.mimes``; a folder without one
    is an open and a shut folder, and anything else a plain page."""
    kind = mimes.class_icon(mimes.icon_name(obj))
    if kind is not None:
        return {"picture": icon(kind)}
    if obj.IsFolder():
        return {"picture": icon("ofolder"), "closed": icon("folder")}
    return {"picture": icon("doc")}


def _tool_tip(obj: Any) -> str:
    """``FormatToolTip``: the name, and the title beneath it when there is one."""
    title = getattr(obj, "GetTitle", lambda: "")()
    return f"{_name(obj)}\n{title}" if title else _name(obj)


def _file_info(name: str, full: str) -> str:
    """``FormatFileInfo``: the name, the size as ROOT words it, and when it was changed."""
    import time

    stat = os.stat(full)
    size = stat.st_size
    if size > 1024 * 1024:
        kib = size // 1024
        words = f"Size: {kib // 1024}.{(kib % 1024) // 103}M"
    elif size > 1024:
        words = f"Size: {size // 1024}.{(size % 1024) // 103}K"
    else:
        words = f"Size: {size}"
    return f"{name}\n{words}\n{time.strftime('%Y-%m-%d %H:%M', time.localtime(stat.st_mtime))}"


def _wildcard(pattern: str) -> re.Pattern[str]:
    """ROOT's wildcard ``TRegexp``: ``*`` and ``?`` and ``[...]``, found anywhere in a name."""
    translated = "".join(
        ".*" if char == "*" else "." if char == "?" else char if char in "[]|" else re.escape(char)
        for char in pattern
    )  # fmt: skip
    return re.compile(translated)


def _is_text(path: str) -> bool:
    """``IsTextFile``: no NUL in the first block, and under 30% of it with the high bit set."""
    try:
        with open(path, "rb") as handle:
            block = handle.read(512)
    except OSError:
        return False
    if b"\0" in block:
        return False
    return not block or sum(byte > 127 for byte in block) * 100 // len(block) <= 30


def _open_file_named(full: str) -> Any:
    """The file of that path, the open one if it is open, else opened as the interpreter
    opens it - ``new TFile("name")`` in its directory, which is ROOT's line."""
    for opened in gROOT.GetListOfFiles():
        if os.path.abspath(opened.GetName()) == os.path.abspath(full):
            return opened
    here = os.getcwd()
    os.chdir(os.path.dirname(full))
    try:
        gROOT.ProcessLine(f'new TFile("{os.path.basename(full)}")')
    finally:
        os.chdir(here)
    found = [opened for opened in gROOT.GetListOfFiles()
             if os.path.basename(opened.GetName()) == os.path.basename(full)]  # fmt: skip
    if not found:
        Error("TGFileBrowser::DoubleClicked", "cannot open %s", full)
        return None
    current_directory()
    return found[-1]


def _update_pad() -> None:
    from ..core.hooks import update_pad

    update_pad()


def _ask_text(title: str, question: str, default: str) -> str | None:
    """A line asked for in a dialog, as ``TGInputDialog`` asks; ``None`` if cancelled."""
    from ...gui.window import qt_modules

    widgets = qt_modules()[2]
    text, taken = widgets.QInputDialog.getText(None, title, question, text=default)
    return str(text) if taken else None

