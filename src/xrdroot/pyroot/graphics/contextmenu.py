"""``TContextMenu``: the right-click menu of an object - its class's ``*MENU*`` methods.

ROOT builds an object's context menu from the methods its class marks
``*MENU*`` in a comment: a histogram offers ``Rebin`` and ``Scale``, a pad
``SetLogy`` and ``SetGridx``, a file on disk ``Copy`` and ``Delete``. A method
that takes arguments opens a dialog asking for them, with the defaults filled
in. This is that menu, from a table of ROOT's marked methods for the classes a
browser and a canvas meet, offering only those the object really has.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from typing import Any

from ..core.messages import Error

__all__ = ["MENUS", "TContextMenu", "menu_entries", "parse_arguments"]

#: ``*MENU*`` methods by class, with each argument's name and default; the first class
#: an object inherits from is listed first in its menu.
MENUS: tuple[tuple[str, tuple[tuple[str, tuple[tuple[str, Any], ...]], ...]], ...] = (
    ("TH1", (("Draw", (("option", ""),)), ("DrawPanel", ()), ("FitPanel", ()),
             ("Rebin", (("ngroup", 2),)), ("Reset", (("option", ""),)),
             ("Scale", (("c1", 1.0),)), ("SetMaximum", (("maximum", -1111.0),)),
             ("SetMinimum", (("minimum", -1111.0),)), ("Smooth", (("ntimes", 1),))),),
    ("TPad", (("SetLogx", (("value", 1),)), ("SetLogy", (("value", 1),)),
              ("SetLogz", (("value", 1),)), ("SetGridx", (("value", 1),)),
              ("SetGridy", (("value", 1),)), ("SetTickx", (("value", 1),)),
              ("SetTicky", (("value", 1),)), ("Divide", (("nx", 1), ("ny", 1))),
              ("Clear", (("option", ""),)), ("SaveAs", (("filename", ""),)))),
    ("TTree", (("Draw", (("varexp", ""), ("selection", ""), ("option", ""))),
               ("Scan", (("varexp", ""), ("selection", ""))), ("Show", (("entry", -1),)),
               ("Print", (("option", ""),)))),
    ("TF1", (("Draw", (("option", ""),)), ("SetRange", (("xmin", 0.0), ("xmax", 1.0))),
             ("SetNpx", (("npx", 100),)))),
    ("TGraph", (("Draw", (("option", "AP"),)), ("Fit", (("formula", "pol1"),)),
                ("Sort", ()))),
    ("TDirectory", (("cd", ()), ("ls", (("option", ""),)), ("Print", (("option", ""),)))),
    # the geometry's, as TGeoVolume.h, TGeoNode.h and TGeoManager.h mark them; "ogl" as the
    # option draws in the OpenGL viewer
    ("TGeoVolume", (("Draw", (("option", ""),)), ("DrawOnly", (("option", ""),)),
                    ("Print", (("option", ""),)), ("InspectMaterial", ()), ("InspectShape", ()),
                    ("SetTransparency", (("transparency", 0),)),
                    ("SetVisibility", (("vis", 1),)), ("VisibleDaughters", (("vis", 1),)),
                    ("InvisibleAll", (("flag", 1),)), ("SetLineColor", (("lcolor", 1),)),
                    ("Weight", (("precision", 0.01), ("option", "va"))))),
    ("TGeoNode", (("InspectNode", ()), ("SetVisibility", (("vis", 1),)), ("SetInvisible", ()),
                  ("SetAllInvisible", ()), ("VisibleDaughters", (("vis", 1),)))),
    ("TGeoManager", (("DefaultColors", ()), ("SetVisLevel", (("level", 3),)),
                     ("ClearAttributes", ()), ("SetExplodedView", (("iopt", 0),)),
                     ("SetMaxVisNodes", (("maxnodes", 10000),)))),
    ("TSystemDirectory", ()),
    ("TSystemFile", (("Copy", (("to", ""),)), ("Move", (("to", ""),)),
                     ("Rename", (("name", ""),)), ("Delete", ()))),
    ("TNamed", (("SetName", (("name", ""),)), ("SetTitle", (("title", ""),)))),
    ("TObject", (("DrawClone", (("option", ""),)), ("Dump", ()),
                 ("SetDrawOption", (("option", ""),)))),
)  # fmt: skip


def _inherits(obj: Any, classname: str) -> bool:
    asked = getattr(obj, "InheritsFrom", None)
    if callable(asked):
        return bool(asked(classname))
    return any(kind.__name__ == classname for kind in type(obj).__mro__)


def menu_entries(obj: Any) -> list[tuple[str, tuple[tuple[str, Any], ...]]]:
    """The menu of ``obj``: every marked method of every class it is, that it really has."""
    seen: set[str] = set()
    found = []
    for classname, methods in MENUS:
        if not _inherits(obj, classname):
            continue
        for method, arguments in methods:
            if method not in seen and callable(getattr(obj, method, None)):
                seen.add(method)
                found.append((method, arguments))
    return found


def parse_arguments(text: str, arguments: tuple[tuple[str, Any], ...]) -> list[Any]:
    """The values typed in the dialog, one per argument, each read as its default's kind.

    The text is read as Python literals separated by commas - so a tuple keeps its
    own commas - or, when it is not that, split at its commas into plain words.
    """
    parts = _literals(text) if text.strip() else []
    values = []
    for at, (_name, default) in enumerate(arguments):
        given = parts[at] if at < len(parts) else None
        values.append(default if given is None or given == "" else _value(given, default))
    return values


def _literals(text: str) -> list[Any]:
    """Each comma-separated value as written: a literal's text kept whole, else a word."""
    try:
        read = ast.literal_eval(f"({text},)")
    except (ValueError, SyntaxError):
        return [part.strip() for part in text.split(",")]
    return [repr(value) for value in read]


def _value(given: str, default: Any) -> Any:
    if isinstance(default, str):
        return given.strip("\"'")
    try:
        read = ast.literal_eval(given)
    except (ValueError, SyntaxError):
        return given
    return type(default)(read) if isinstance(read, (int, float)) else read


class TContextMenu:
    """``TContextMenu``: an object's menu popped up where the mouse was."""

    classname = "TContextMenu"

    def __init__(self, name: Any = "ContextMenu", title: Any = "") -> None:
        self._name, self._title = str(name), str(title)
        self._selected: Any = None
        #: Asks for the arguments of a method: ``(title, question, default)``, ``None`` cancels.
        self.ask_text: Callable[[str, str, str], str | None] = _ask_text
        #: Called after a method ran, so the window can redraw what it changed.
        self.after: list[Callable[[Any], None]] = []
        self.menu: Any = None

    def ClassName(self) -> str:
        return self.classname

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def GetSelectedObject(self) -> Any:
        return self._selected

    def Popup(self, x: int, y: int, obj: Any, *_where: Any) -> Any:
        """``Popup``: the menu of ``obj`` shown at screen position ``(x, y)``."""
        self._selected = obj
        self.menu = self.build(obj)
        from ...gui.window import qt_modules

        core = qt_modules()[0]
        self.menu.popup(core.QPoint(int(x), int(y)))
        return self.menu

    def build(self, obj: Any) -> Any:
        """The Qt menu of ``obj``: its class and name as the title, then its methods."""
        from ...gui.window import qt_modules

        widgets = qt_modules()[2]
        menu = widgets.QMenu()
        title = menu.addAction(f"{_class(obj)}::{_name(obj)}")
        title.setEnabled(False)
        menu.addSeparator()
        for method, arguments in menu_entries(obj):
            label = f"{method}..." if arguments else method
            menu.addAction(label).triggered.connect(self._slot(obj, method, arguments))
        return menu

    def _slot(self, obj: Any, method: str, arguments: Any) -> Callable[..., None]:
        def chosen(*_given: Any) -> None:
            self.Execute(obj, method, arguments)

        return chosen

    def Execute(self, obj: Any, method: str, arguments: tuple[tuple[str, Any], ...] = ()) -> Any:
        """Run ``method`` on ``obj``, asking for its arguments first when it takes any.

        A failure is reported as ROOT reports one, and the menu's window told to
        redraw either way.
        """
        values: list[Any] = []
        if arguments:
            default = ", ".join(str(value) for _name, value in arguments)
            question = ", ".join(name for name, _value in arguments)
            typed = self.ask_text(f"{_class(obj)}::{method}", question, default)
            if typed is None:
                return None
            values = parse_arguments(typed, arguments)
        try:
            result = getattr(obj, method)(*values)
        except Exception as failure:  # a menu runs whatever the person picked; say why it failed
            Error(f"TContextMenu::{method}", "%s", str(failure))
            result = None
        for listener in list(self.after):
            listener(obj)
        return result


def _name(obj: Any) -> str:
    getter = getattr(obj, "GetName", None)
    return str(getter()) if callable(getter) else str(obj)


def _class(obj: Any) -> str:
    named = getattr(obj, "ClassName", None)
    return str(named()) if callable(named) else type(obj).__name__


def _ask_text(title: str, question: str, default: str) -> str | None:
    """The arguments asked for in a dialog, as ROOT's method dialog asks; ``None`` if cancelled."""
    from ...gui.window import qt_modules

    widgets = qt_modules()[2]
    text, taken = widgets.QInputDialog.getText(None, title, question, text=default)
    return str(text) if taken else None
