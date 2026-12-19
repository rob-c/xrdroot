"""``TBrowser``: the browser window, complete for a run with no window system.

ROOT's browser is the tree of what there is to look at - the canvases, the open
files, the functions, the directory in memory - and the action of looking: a
double-click on a histogram draws it, on a directory descends into it. A batch
run cannot open the window, and ROOT says so and leaves the rest working, which
is what ``roottest``'s ``.ref`` files pin: the warning is printed and the
browser behind it still browses. This is that browser: the model is real - it
reads ``gROOT``'s lists and the current directory, and ``Browse`` draws what is
drawable onto a canvas of its own - and the window it cannot show is rendered
offscreen instead: a Qt ``QTreeWidget`` as a PNG, or a self-contained HTML page.
"""

from __future__ import annotations

from typing import Any

from ...rootobject import TObjectBase
from ..core.messages import Warning

__all__ = ["TBrowser", "TBrowserImp"]


class TBrowserImp:
    """``TBrowserImp``: the window behind a browser, which a program may implement itself.

    ROOT's browser does nothing on its own: every entry it shows is handed to an implementation
    - ``TBrowserImp::Add`` - and a program derives one to hear of each, calling
    ``TBrowser(name, title, imp)``. This base does nothing with what it is told, which is what
    makes it derivable: a program overrides ``Add`` and the browser calls that instead.

    A batch run leaves the entries in the model: the browser's own window cannot open, and what
    a click would draw is drawn offscreen instead.
    """

    classname = "TBrowserImp"

    def __init__(self) -> None:
        self.shown = False
        self.iconified = False
        self._status = ""

    def Add(self, obj: Any = None, name: Any = "", check: int = 0) -> None:
        """``Add(obj, name, check)``: one entry of the browser, which its base does nothing with."""
        return None

    def Show(self) -> None:
        self.shown, self.iconified = True, False

    def Iconify(self) -> None:
        self.iconified = True

    def Close(self) -> None:
        self.shown = False

    def GetStatusText(self) -> str:
        return self._status

    def SetStatusText(self, text: Any, col: int = 0) -> None:
        """``SetStatusText(text, col)``: the text the window's status bar would show."""
        del col
        self._status = str(text)

    def GetName(self) -> str:
        """``GetName()``: the class's name, as an interface of ROOT names itself."""
        return self.classname

    def InheritsFrom(self, classname: Any) -> bool:
        """``InheritsFrom``: whether this is a ``TBrowserImp``, by ROOT's own name for it."""
        wanted = classname.GetName() if hasattr(classname, "GetName") else str(classname)
        return wanted == self.classname


class _BrowserImp(TBrowserImp):
    """The implementation a batch run makes for itself: it keeps the browser's state."""


def _unpacked(args: tuple[Any, ...]) -> tuple[str, str, Any, list[int], Any]:
    """``TBrowser``'s arguments read as ROOT's overloads take them.

    A name, a title, a window's size or its place and size, an object to browse at once, and the
    ``TBrowserImp`` a program brings its own window implementation in - told apart by what each
    one is, which is what the C++ overloads do by their signatures.
    """
    name, title = "Browser", "ROOT Object Browser"
    opened, numbers, implementation = None, [], None
    for given in args:
        if isinstance(given, str):
            if name == "Browser":
                name = given
            else:
                title = given
        elif isinstance(given, (int, float)) and not isinstance(given, bool):
            numbers.append(int(given))
        elif _is_implementation(given):
            implementation = given
        elif given is not None:
            opened = given
    return name, title, opened, numbers, implementation


def _is_implementation(given: Any) -> bool:
    """Whether one of ``TBrowser``'s arguments is a ``TBrowserImp``: the window's implementation.

    A program derives one to be handed every entry the browser adds - ``TBrowser("", "", imp)``
    - and the one thing asked of it is ``Add``. The object a browser is opened on is browsable
    rather than an implementation, and it names itself, which an implementation does not.
    """
    return isinstance(given, TBrowserImp)


class TBrowser(TObjectBase):
    """``TBrowser``: browse what is there, and draw what a click would draw.

    The constructor takes its arguments in any of the forms the C++ overloads
    do: nothing; a name; a name and a title; a size, or a place and a size; an
    object to add at once; a name, an object and a title. Outside batch mode a
    ``TRootBrowser`` window opens on ``gROOT`` - or on the object given - and
    every method answers through it, as ROOT's ``fImp`` does.
    """

    classname = "TBrowser"

    #: ``TBrowser::EStatusBits``: no hidden files and directories shown.
    kNoHidden = 1 << 9

    def __init__(self, *args: Any) -> None:
        self._name, self._title, opened, numbers, implementation = _unpacked(args)
        self._window: Any = None
        self._items: list[tuple[Any, str]] = []
        self._boxes: dict[int, int] = {}
        self._selected: Any = None
        self._draw_option = ""
        self._status = ""
        self._refresh = True
        self._embedding = False
        self._imp: Any = implementation if implementation is not None else _BrowserImp()
        self._pad: Any = None
        if not self.InitGraphics():
            if opened is not None:
                self.Add(opened)
            return
        from .rootbrowser import TRootBrowser

        size = numbers if len(numbers) in (2, 4) else [800, 500]
        self._window = TRootBrowser(self, self._title, *size)
        self.Create(opened)

    def InitGraphics(self) -> bool:
        """``InitGraphics``: whether a window can open - else ROOT's batch warning.

        The warning is ROOT's own batch behaviour, printed however functional the
        rest is, and ``roottest``'s ``execBrowseNonAccessibleType.ref`` pins it.
        """
        from .rootbrowser import _live

        if _live():
            return True
        Warning("TBrowser::TBrowser", "The ROOT browser cannot run in batch mode")
        return False

    def Create(self, obj: Any = None) -> None:
        """``Create``: the browser listed in ``gROOT``'s browsers, and its first look taken -
        at ``obj``, added at the top, or at ``gROOT``'s browsables and the file system."""
        from ..core.troot import gROOT

        self._refresh = False
        gROOT.GetListOfBrowsers().Add(self)
        if obj is not None:
            self.Add(obj)
            self._window.BrowseObj(obj)
        else:
            self._window.BrowseObj(gROOT)

    def Destructor(self) -> None:
        """``Destructor``: the window's tabs closed, and the browser taken off ``gROOT``'s list."""
        from ..core.troot import gROOT

        if self._window is not None:
            self._window.CloseWindow()
        gROOT.GetListOfBrowsers().Remove(self)

    def Draw(self, option: str = "") -> None:
        """``Draw``: the window shown again - or opened on ``gROOT`` when it was closed."""
        del option
        if self._window is not None:
            self._window.Show()
        elif self.InitGraphics():
            from ..core.troot import gROOT
            from .rootbrowser import TRootBrowser

            self._window = TRootBrowser(self, "ROOT Object Browser", 800, 500)
            self._window.BrowseObj(gROOT)

    # -- the model ------------------------------------------------------------------

    def _entries(self) -> list[tuple[str, str, Any]]:
        """One ``(name, class, object)`` per thing there is to browse.

        The order is the left panel's: what was added to the browser itself
        first, then ``gROOT``'s canvases, files and functions, then the
        directory in memory with its keys.
        """
        from ..core.directories import gDirectory
        from ..core.troot import gROOT

        found: list[tuple[str, str, Any]] = []
        for entry, given in self._items:
            found.append((given or _name_of(entry), _class_of(entry), entry))
        for holder in (gROOT.GetListOfCanvases(), gROOT.GetListOfFiles(),
                       gROOT.GetListOfFunctions(), gDirectory.GetList(),
                       gDirectory.GetListOfKeys()):
            for one in holder:
                found.append((_name_of(one), _class_of(one), one))
        return found

    def tree(self) -> Any:
        """The browser's window as the gui engine's neutral tree.

        The root is the browser; one child per entry, its text what the panel
        shows; and the pad a browsed object was drawn onto rides along as the
        canvas the backends know how to embed.
        """
        from ...gui.tree import Node

        children = [Node(_class_of(entry), text=text)
                    for text, _kind, entry in self._entries()]  # fmt: skip
        children += [Node("TBrowserCheckBox", text=box) for box in self._checkboxes()]
        return Node("TBrowser", text=self._name, children=children,
                    canvas=self._pad, width=760, height=500)  # fmt: skip

    def _checkboxes(self) -> list[str]:
        """The checkmarked entries, as the panel shows them: a mark and the name."""
        marks = []
        for entry, _ in self._items:
            checked = self._boxes.get(id(entry), -1)
            if checked >= 0:
                marks.append(f"[{'x' if checked else ' '}] {_name_of(entry)}")
        return marks

    # -- what is browsed -------------------------------------------------------------

    def Add(self, obj: Any, name: Any = "", check: int = -1) -> None:
        """``Add(obj, name, check)``: one more thing to browse, named as given.

        A name replaces the object's own in the panel; ``check`` at or above
        zero puts a checkbox on the entry, set to it. ROOT's browser hands
        every entry to its ``TBrowserImp``, which is where a window learns of
        it - and where a program's own implementation, ``TBrowser(name, title,
        imp)``'s, hears of it too.
        """
        told = str(name) if name else ""
        if self._window is not None:
            if obj is not None:
                self._window.Add(obj, told or None, int(check))
        else:
            self._items.append((obj, told))
            if check >= 0:
                self._boxes[id(obj)] = int(bool(check))
        ask = getattr(self._imp, "Add", None)
        if callable(ask) and not isinstance(self._imp, _BrowserImp):
            ask(obj, told, int(check))

    def AddCheckBox(self, obj: Any, checked: bool = False) -> None:
        """``AddCheckBox(obj, checked)``: a checkbox on an entry."""
        self._boxes[id(obj)] = int(bool(checked))
        self._tick(obj, checked)

    def RemoveCheckBox(self, obj: Any) -> None:
        """``RemoveCheckBox(obj)``: the checkbox off an entry."""
        self._boxes.pop(id(obj), None)
        for item in self._items_of(obj):
            item._tree.RemoveCheckBox(item)

    def CheckObjectItem(self, obj: Any, check: bool = False) -> None:
        """``CheckObjectItem(obj, check)``: the checkbox set to ``check``."""
        self._boxes[id(obj)] = int(bool(check))
        self._tick(obj, check)

    def _tick(self, obj: Any, check: bool) -> None:
        for item in self._items_of(obj):
            item._tree.CheckItem(item, bool(check))

    def _items_of(self, obj: Any) -> list[Any]:
        """The window's entries standing for ``obj``, wherever they are in its tree."""
        tree = getattr(self._window.GetActBrowser(), "fListTree", None) if self._window else None
        if tree is None:
            return []
        item = tree.FindItemByObj(tree.GetFirstItem(), obj)
        return [] if item is None else [item]

    def Browse(self, obj: Any, oneLevel: bool = False) -> None:  # type: ignore[override]
        """``Browse(obj, oneLevel)``: look at one thing, as a double-click does.

        A folder - a directory, a file - is descended into: the selection
        becomes it and the panel would show what it holds. Anything else is
        given its default action, which for something drawable is to draw it.
        """
        del oneLevel  # one level or many, a batch run shows the same tree
        if self._window is not None:
            self.BrowseObject(obj)
            return
        self._selected = obj
        if _class_of(obj) and not _is_folder(obj):
            self.ExecuteDefaultAction(obj)

    def BrowseObject(self, obj: Any) -> None:
        """``BrowseObject(obj)``: the ``TObject::Browse`` entry point, the same look."""
        if self._window is not None:
            self._window.BrowseObj(obj)
            return
        self.Browse(obj)

    def ExecuteDefaultAction(self, obj: Any) -> None:
        """``ExecuteDefaultAction(obj)``: what a double-click does with a thing.

        Something with a ``Draw`` is drawn onto the browser's own pad, with the
        draw option ``SetDrawOption`` set - the browser's right-hand pane, which
        the renderers embed as a canvas. Something without one is shown in the
        status line: looked at, and nothing more claimed.
        """
        if self._window is not None:
            self._window.ExecuteDefaultAction(obj)
            return
        drawing = getattr(obj, "Draw", None)
        if drawing is None:
            self.SetStatusText(f"{_name_of(obj)} ({_class_of(obj)})")
            return
        if self._pad is None:
            self._pad = _canvas_of()
        drawing(self._draw_option)
        updating = getattr(self._pad, "Update", None)
        if updating is not None:
            updating()

    # -- the window, as far as a batch run has one -----------------------------------

    def Show(self) -> str:
        """``Show``: the window shown - or, with none open, rendered as the page a browser opens.

        In batch mode the window is a tree of what there is to browse and, when
        something has been drawn, the pad it was drawn onto, written as HTML; its
        path is returned. With a window, it is mapped and raised, and ``""`` returned.
        """
        if self._window is not None:
            self._window.Show()
            return ""
        self._imp.Show()
        from ...gui import html

        if not html.available():
            from ...errors import UnsupportedFeatureError

            raise UnsupportedFeatureError(
                "TBrowser::Show renders the browser window as a web page, which needs "
                "plotly: pip install plotly"
            )
        return self.Render(_html_path(self._name), "html")

    def Render(self, path: str, backend: str | None = None) -> str:
        """``Render(path, backend)``: the window written to ``path``, as a PNG or a page."""
        from ...gui.layout import render

        return render(self.tree(), path, backend)

    def Iconify(self) -> None:
        """``Iconify``: the window to its icon, which a batch run keeps as a state."""
        self.GetBrowserImp().Iconify()

    def Refresh(self) -> None:
        """``Refresh``: the tree read again - the window's, or the model the next ``Show`` shows."""
        if self._window is not None:
            self._refresh = True
            self._window.Refresh()
            self._refresh = False
            return
        self._entries()

    def RecursiveRemove(self, obj: Any) -> None:
        """``RecursiveRemove``: every entry for ``obj`` taken out of the window's tree."""
        if self._window is not None and obj is not None:
            self._window.RecursiveRemove(obj)
            self._refresh = True

    def IsWeb(self) -> bool:
        """``IsWeb``: whether this is a web browser, which a batch run's never is."""
        return False

    def GetRefreshFlag(self) -> bool:
        """``GetRefreshFlag``: whether the browser refreshes while things change."""
        return self._refresh

    def SetRefreshFlag(self, refresh: bool) -> None:
        self._refresh = bool(refresh)

    def SetStatusText(self, text: Any, col: int = 0) -> None:
        """``SetStatusText(text, col)``: the line under the panel, its column as given."""
        self._status = str(text)
        if self._window is not None:
            self._window.SetStatusText(text, col)

    def GetDrawOption(self) -> str:
        """``GetDrawOption``: what browsed drawings draw with - the window's *Draw Option*."""
        if self._window is not None:
            return str(self._window.GetDrawOption())
        return self._draw_option

    def SetDrawOption(self, option: str = "") -> None:
        """``SetDrawOption(option)``: what browsed drawings draw with - ``same``, a style."""
        self._draw_option = str(option)
        if self._window is not None:
            self._window.SetDrawOption(option)

    def GetSelected(self) -> Any:
        """``GetSelected``: the last thing looked at."""
        return self._selected

    def SetSelected(self, obj: Any) -> None:
        self._selected = obj

    def GetContextMenu(self) -> Any:
        """``GetContextMenu``: the window's right-click menu; a batch run has none."""
        return getattr(self._window, "context_menu", None)

    def GetBrowserImp(self) -> Any:
        """``GetBrowserImp``: the window - its ``TRootBrowser`` - or the batch stand-in."""
        return self._window if self._window is not None else self._imp

    def SetBrowserImp(self, imp: Any) -> None:
        """``SetBrowserImp``: the window's implementation, as the C++ hands one in - ``None``
        when the window has gone, as ``TRootBrowser::ReallyDelete`` says."""
        from .rootbrowser import TRootBrowser

        if imp is None or isinstance(imp, TRootBrowser):
            self._window = imp
        self._imp = imp

    def ExecPlugin(self, name: Any = "macro.C", fname: Any = None, cmd: Any = None,
                   pos: int = 1, subpos: int = -1) -> Any:  # fmt: skip
        """``ExecPlugin(name, fname, cmd, pos, subpos)``: a plugin started in a tab of the
        window; in a batch run, the macro named run, as the plugin slot would run it."""
        if self._window is not None:
            return self._window.ExecPlugin(name, fname, cmd, pos, subpos)
        from ..core.troot import gROOT

        return gROOT.Macro(str(fname or name))

    def StartEmbedding(self, pos: Any = 1, subpos: Any = -1) -> None:
        """``StartEmbedding(pos, subpos)``: a canvas made next is embedded in that tab."""
        self._embedding = True
        if self._window is not None:
            self._window.StartEmbedding(int(pos), int(subpos))

    def StopEmbedding(self, name: Any = "") -> None:
        """``StopEmbedding``: the pane is whatever was embedded, named as given."""
        self._embedding = False
        if self._window is not None:
            self._window.StopEmbedding(name)

    # -- naming -----------------------------------------------------------------------

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def IconName(self) -> str:
        """``IconName``: the icon's name, which is the window's."""
        return self._name

    def IsFolder(self) -> bool:
        """``IsFolder``: a browser is a folder of what it browses."""
        return True

    def __repr__(self) -> str:
        return f"<TBrowser {self._name!r}: {len(self._entries())} entries>"


def _name_of(entry: Any) -> str:
    """An entry's name: what it calls itself, or its class, or its text."""
    for what in ("GetName", "name", "_name"):
        found = getattr(entry, what, None)
        if callable(found):
            return str(found())
        if isinstance(found, str):
            return found
    return str(getattr(entry, "classname", entry.__class__.__name__))


def _class_of(entry: Any) -> str:
    """An entry's ROOT class: what it reports, or its Python one."""
    named = getattr(entry, "ClassName", None) or getattr(entry, "classname", None)
    if callable(named):
        return str(named())
    return str(named or entry.__class__.__name__)


def _is_folder(entry: Any) -> bool:
    """Whether the browser descends into it rather than drawing it."""
    return bool(getattr(entry, "IsFolder", lambda: False)())


def _canvas_of() -> Any:
    """The browser's own pad, made by the graphics' canvas maker as ``c1`` is."""
    from ..core.troot import gROOT

    return gROOT.MakeDefCanvas()


def _html_path(name: str) -> str:
    """The page's path in the current directory, named as the browser is."""
    import os

    return os.path.join(os.getcwd(), f"{name}.html")

