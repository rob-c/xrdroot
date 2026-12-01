"""``TMacro``: a text macro, a name, a title and a list of lines.

ROOT keeps a macro's lines in a ``TList`` of ``TObjString``s - one per line,
its trailing newline gone - read whole from a file by ``ReadFile``, built a
line at a time by ``AddLine``, and written into a file by ``Write``, which is
how ``importCode.C`` files a whole directory tree of source away and
``readCode.C`` counts what comes back.
"""

from __future__ import annotations

import os
from typing import Any

from .collections import TList, TObjString
from .objects import TNamed

__all__ = ["TMacro"]


class TMacro(TNamed):
    """``TMacro``: a collection of lines with C++ code, read from a file or built up.

    A name that is a file reads it - the macro takes the file's own name, less
    its extension, as ``TMacro``'s constructor has it - and a name that is no
    file is only a name, with no lines to hold.
    """

    CLASS_TITLE = "Class supporting a collection of lines with C++ code."

    def __init__(self, name: Any = "", title: str = "") -> None:
        super().__init__("", str(title))
        self._params = ""
        self._lines: list[str] = []
        given = str(name)
        if given and os.path.isfile(given):
            self.ReadFile(given)
        else:
            self.SetName(given)

    def AddLine(self, text: str = "") -> TObjString:
        """``AddLine``: a line at the end, the ``TObjString`` that holds it."""
        made = TObjString(str(text))
        self._lines.append(str(text))
        return made

    def GetListOfLines(self) -> TList:
        """``GetListOfLines``: the lines, each a ``TObjString``, in their order."""
        made = TList()
        for line in self._lines:
            made.Add(TObjString(line))
        return made

    def GetLineWith(self, text: str) -> Any:
        """``GetLineWith``: the first line holding ``text``, or nothing."""
        for line in self._lines:
            if str(text) in line:
                return TObjString(line)
        return None

    def SetParams(self, params: Any = "") -> None:
        """``SetParams``: the default string of parameters ``Exec`` would hand it."""
        self._params = str(params) if params is not None else ""

    def ReadFile(self, filename: str) -> int:
        """``ReadFile``: the file read into lines, the macro named after its file.

        The trailing newline of each line is dropped, as ROOT's reader drops it;
        the macro's name becomes the file's own, less its extension, and what
        was held before is emptied first.
        """
        self._lines = []
        with open(str(filename), encoding="utf-8", errors="replace") as held:
            for line in held:
                self._lines.append(line.rstrip("\n"))
        base = os.path.basename(str(filename))
        self.SetName(base[: base.rfind(".")] if "." in base else base)
        return 0

    def Print(self, option: Any = "") -> None:
        """``Print``: the lines, one to a line, as ROOT prints a macro's source."""
        for line in self._lines:
            print(line)

    @classmethod
    def _from_members(cls, members: dict[str, Any]) -> TMacro:
        """A ``TMacro`` read back: its name, its title and each of its lines."""
        made = cls("")
        named = members.get("TNamed", members)
        made._name = str(named.get("fName", ""))
        made._title = str(named.get("fTitle", ""))
        made._params = str(members.get("fParams", ""))
        made._lines = [
            str(each.get("fString", "")) if isinstance(each, dict) else str(each)
            for each in members.get("fLines", [])
        ]
        return made
