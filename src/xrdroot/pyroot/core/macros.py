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

    A name with a dot in its last part is a file's, as ``TMacro``'s constructor
    has it: the macro is named for the file, up to that first dot, titled with
    the whole name unless given a title, and the file is read - or ROOT's error
    printed if it will not open. Any other name is only a name.
    """

    CLASS_TITLE = "Class supporting a collection of lines with C++ code."

    def __init__(self, name: Any = "", title: str = "") -> None:
        given = str(name)
        super().__init__(given, str(title))
        self._params = ""
        self._lines: list[str] = []
        stem, dot, _ = os.path.basename(given).partition(".")
        if dot:
            self.SetName(stem)
            if not str(title):
                self.SetTitle(given)
            self.ReadFile(given)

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
        """``ReadFile``: the file's lines added after those held, and how many there were.

        ROOT reads with ``getline`` until the stream is no longer good, so each
        line's newline is dropped and a last line with none is not read at all.
        The macro keeps its name and title.
        """
        try:
            with open(str(filename), encoding="utf-8", errors="replace", newline="\n") as held:
                read = [line[:-1] for line in held if line.endswith("\n")]
        except OSError:
            self.Error("ReadFile", f"Cannot open file: {filename}")
            return 0
        self._lines.extend(read)
        return len(read)

    def SaveSource(self, target: Any) -> None:
        """``SaveSource``: the lines written into a file, named or open - which is then closed.

        A line added with newlines in it is written with them, so a whole script can be one.
        """
        text = "".join(f"{line}\n" for line in self._lines)
        if hasattr(target, "write"):
            target.write(text)
            getattr(target, "stream", target).close()  # a C ``FILE`` holds the file it is of
            return
        try:
            with open(str(target), "w", encoding="utf-8") as out:
                out.write(text)
        except OSError:
            self.Error("SaveSource", f"cannot open file: {target}")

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
