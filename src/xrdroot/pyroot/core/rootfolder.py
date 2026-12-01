"""``//root`` and the browsables: what a ``TBrowser`` shows first.

``TROOT`` builds a folder named ``root`` with a subfolder over each list it
keeps - ``Classes``, ``Canvases``, ``Functions``, ``ROOT Memory``, ``ROOT Files``
and the rest, in ROOT's order - and a list of *browsables*: that folder, the
working directory and the files. ``TROOT::Browse`` hands each browsable to the
browser under the name it was listed with.
"""

from __future__ import annotations

import os
from typing import Any

from .collections import TList
from .folders import LiveList, TFolder, TSystemDirectory

__all__ = ["browse", "browsables", "root_folder"]

#: ``//root``'s subfolders in ROOT's order: the name, the title, and the list each shows.
SUBFOLDERS = (
    ("Classes", "List of Active Classes", "GetListOfClasses"),
    ("Colors", "List of Active Colors", "GetListOfColors"),
    ("MapFiles", "List of MapFiles", "GetListOfMappedFiles"),
    ("Sockets", "List of Socket Connections", "GetListOfSockets"),
    ("Canvases", "List of Canvases", "GetListOfCanvases"),
    ("Styles", "List of Styles", "GetListOfStyles"),
    ("Functions", "List of Functions", "GetListOfFunctions"),
    ("Tasks", "List of Tasks", "GetListOfTasks"),
    ("Geometries", "List of Geometries", "GetListOfGeometries"),
    ("Browsers", "List of Browsers", "GetListOfBrowsers"),
    ("Specials", "List of Special Objects", "GetListOfSpecials"),
    ("Handlers", "List of Message Handlers", "GetListOfMessageHandlers"),
    ("Cleanups", "List of RecursiveRemove Collections", "GetListOfCleanups"),
    ("StreamerInfo", "List of Active StreamerInfo Classes", "GetListOfStreamerInfo"),
    ("SecContexts", "List of Security Contexts", "GetListOfSecContexts"),
    ("ROOT Memory", "List of Objects in the gROOT Directory", "GetList"),
    ("ROOT Files", "List of Connected ROOT Files", "GetListOfFiles"),
)


def root_folder(root: Any) -> TFolder:
    """``//root``, made once: each subfolder reads its list as it is when it is opened.

    The lists are read live because some of them - the canvases - are made afresh
    each time they are asked for, and a folder opened later must show what is there
    then.
    """
    made: TFolder | None = root.__dict__.get("_root_folder")
    if made is None:
        made = TFolder("root", "root of all folders")
        for name, title, getter in SUBFOLDERS:
            made.AddFolder(name, title, LiveList(getattr(root, getter)))
        root.__dict__["_root_folder"] = made
    return made


def browsables(root: Any) -> TList:
    """``GetListOfBrowsables``: ``//root``, the working directory, and the files.

    Each is kept with the name ``TROOT::Browse`` gives it in ``_browsed_as``; what a
    program adds afterwards is shown under its own name.
    """
    made: TList | None = root.__dict__.get("_browsables")
    if made is None:
        made = TList()
        workdir = TSystemDirectory("workdir", os.getcwd())
        for entry, name in ((root_folder(root), "root"), (workdir, os.getcwd()),
                            (root.GetListOfFiles(), "ROOT Files")):  # fmt: skip
            made.Add(entry)
            _named(root)[id(entry)] = name
        root.__dict__["_browsables"] = made
    return made


def _named(root: Any) -> dict[int, str]:
    return root.__dict__.setdefault("_browsed_as", {})  # type: ignore[no-any-return]


def browse(root: Any, b: Any) -> None:
    """``TROOT::Browse``: each browsable added, under the name it was listed with."""
    if b is None:
        return
    names = _named(root)
    for entry in browsables(root):
        b.Add(entry, names.get(id(entry)) or entry.GetName())
