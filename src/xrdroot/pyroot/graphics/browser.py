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

__all__ = ["TBrowser"]


class _BrowserImp:
    """``TBrowserImp``: the window's stand-in, which a batch run leaves inert.

    The methods are the ones ``TRootBrowserImp`` answers; each records what was
    asked so a macro that drives its browser can be read back, and ``Close`` is
    the one with a consequence - the browser stops refreshing.
    """

    def __init__(self) -> None:
        self.shown = False
        self.iconified = False

    def Show(self) -> None:
        self.shown, self.iconified = True, False

    def Iconify(self) -> None:
        self.iconified = True

    def Close(self) -> None:
        self.shown = False


class TBrowser(TObjectBase):
    """``TBrowser``: browse what is there, and draw what a click would draw.

    The constructor takes its arguments in any of the forms the C++ overloads
    do: nothing; a name; a name and a title; an object to add at once; a name,
    an object and a title.
    """

    classname = "TBrowser"

    def __init__(self, *args: Any) -> None:
        # The warning is ROOT's own batch behaviour, printed however functional the
        # rest is, and ``roottest``'s ``execBrowseNonAccessibleType.ref`` pins it.
        Warning("TBrowser::TBrowser", "The ROOT browser cannot run in batch mode")
        self._name, self._title, opened = "Browser", "BROWSE", None
        for given in args:
            if isinstance(given, str):
                if self._name == "Browser":
                    self._name = given
                else:
                    self._title = given
            elif given is not None:
                opened = given
        self._items: list[tuple[Any, str]] = []
        self._boxes: dict[int, int] = {}
        self._selected: Any = None
        self._draw_option = ""
        self._status = ""
        self._refresh = True
        self._embedding = False
        self._imp = _BrowserImp()
        self._pad: Any = None
        if opened is not None:
            self.Add(opened)

    # -- the model ------------------------------------------------------------------

    def _entries(self) -> list[tuple[str, str, Any]]:
        """One ``(name, class, object)`` per thing there is to browse.

        The order is the left panel's: what was added to the browser itself
        first, then ``gROOT``'s canvases, files and functions, then the
        directory in memory with its keys.
        """
        from ...pyroot import gDirectory, gROOT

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
        zero puts a checkbox on the entry, set to it.
        """
        self._items.append((obj, str(name) if name else ""))
        if check >= 0:
            self._boxes[id(obj)] = int(bool(check))

    def AddCheckBox(self, obj: Any, checked: bool = False) -> None:
        """``AddCheckBox(obj, checked)``: a checkbox on an entry."""
        self._boxes[id(obj)] = int(bool(checked))

    def RemoveCheckBox(self, obj: Any) -> None:
        """``RemoveCheckBox(obj)``: the checkbox off an entry."""
        self._boxes.pop(id(obj), None)

    def CheckObjectItem(self, obj: Any, check: bool = False) -> None:
        """``CheckObjectItem(obj, check)``: the checkbox set to ``check``."""
        self._boxes[id(obj)] = int(bool(check))

    def Browse(self, obj: Any, oneLevel: bool = False) -> None:  # type: ignore[override]
        """``Browse(obj, oneLevel)``: look at one thing, as a double-click does.

        A folder - a directory, a file - is descended into: the selection
        becomes it and the panel would show what it holds. Anything else is
        given its default action, which for something drawable is to draw it.
        """
        del oneLevel  # one level or many, a batch run shows the same tree
        self._selected = obj
        if _class_of(obj) and not _is_folder(obj):
            self.ExecuteDefaultAction(obj)

    def BrowseObject(self, obj: Any) -> None:
        """``BrowseObject(obj)``: the ``TObject::Browse`` entry point, the same look."""
        self.Browse(obj)

    def ExecuteDefaultAction(self, obj: Any) -> None:
        """``ExecuteDefaultAction(obj)``: what a double-click does with a thing.

        Something with a ``Draw`` is drawn onto the browser's own pad, with the
        draw option ``SetDrawOption`` set - the browser's right-hand pane, which
        the renderers embed as a canvas. Something without one is shown in the
        status line: looked at, and nothing more claimed.
        """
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
        """``Show``: the window rendered, offscreen, as the page a browser opens.

        The window is a tree of what there is to browse and, when something has
        been drawn, the pad it was drawn onto. The HTML is the window a batch
        run can actually open; a PNG needs the Qt backend, and is written when
        the path asks for it.
        """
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
        self._imp.Iconify()

    def Refresh(self) -> None:
        """``Refresh``: the model read again, which the next ``Show`` reflects."""
        self._entries()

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
        del col  # one line, one column: the whole status bar a batch run needs
        self._status = str(text)

    def GetDrawOption(self) -> str:
        """``GetDrawOption``: what browsed drawings draw with."""
        return self._draw_option

    def SetDrawOption(self, option: str) -> None:
        """``SetDrawOption(option)``: what browsed drawings draw with - ``same``, a style."""
        self._draw_option = str(option)

    def GetSelected(self) -> Any:
        """``GetSelected``: the last thing looked at."""
        return self._selected

    def SetSelected(self, obj: Any) -> None:
        self._selected = obj

    def GetContextMenu(self) -> None:
        """``GetContextMenu``: the right-click menu, which a batch run has none of."""
        return None

    def GetBrowserImp(self) -> _BrowserImp:
        """``GetBrowserImp``: the window's stand-in."""
        return self._imp

    def SetBrowserImp(self, imp: Any) -> None:
        """``SetBrowserImp``: the window's stand-in, as the C++ hands one in."""
        self._imp = imp

    def ExecPlugin(self, name: Any = "macro.C", *rest: Any) -> Any:
        """``ExecPlugin(name)``: run a macro, as the browser's plugin slot does."""
        del rest
        from ...pyroot import gROOT

        return gROOT.Macro(str(name))

    def StartEmbedding(self, where: Any = -1, how: Any = 0) -> None:
        """``StartEmbedding``: canvases drawn next are embedded as the browser's pane."""
        del where, how  # where and how the C++ places the pane, which a batch run keeps
        self._embedding = True

    def StopEmbedding(self, name: Any = "") -> None:
        """``StopEmbedding``: the pane is whatever was embedded, named as given."""
        del name  # the embedded pane's tab name, which no window here carries
        self._embedding = False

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
    from ...pyroot import gROOT

    return gROOT.MakeDefCanvas()


def _html_path(name: str) -> str:
    """The page's path in the current directory, named as the browser is."""
    import os

    return os.path.join(os.getcwd(), f"{name}.html")

