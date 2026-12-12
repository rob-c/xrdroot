"""Where a macro's file is: what ``gROOT->Macro``, ``LoadMacro`` and ``.x`` look for, and say
when it is not there. ROOT goes on after that message, so a macro that runs several others -
a benchmark, a demonstration - does every one that it finds."""

from __future__ import annotations

import re
from typing import Any

from .messages import message

__all__ = ["command", "found"]

#: A macro as it is named: its file, ACLiC's ``+`` and options, and its arguments.
SPEC = re.compile(r"\s*(?P<file>.*?\.(?:C|cc|cpp|cxx|c|h|hh|hpp|hxx))(?P<rest>(?:\+.*|\(.*)?)\s*$",
                  re.DOTALL)  # fmt: skip

#: The prompt's two commands that take a file, by the method ROOT's message names and the
#: error a caller is handed: one that could not be run is an error, one not loaded is not.
COMMANDS = {".x": ("TApplication::ExecuteFile", 1), ".L": ("TRint::ProcessLine", None)}


def found(spec: Any, path: str, location: str) -> str | None:
    """``spec`` with the file it names where it is on the macro ``path`` - or, with ROOT's
    message from ``location`` and ``None``, not on it. What names no source file - a library -
    is given back as it was: it is looked for elsewhere."""
    from .system import gSystem

    named = SPEC.match(str(spec))
    if named is None:
        return str(spec)
    where = gSystem.Which(path, named["file"])
    if not where:
        if location:
            message("Error", location, f"macro {named['file']} not found in path {path}")
        return None
    inside = where if where != f"./{named['file']}" else named["file"]
    return inside + named["rest"]


def command(line: str, path: str) -> tuple[str | None, int | None]:
    """A line for the prompt with the macro it runs or loads found, and no error; or ``None``
    and the error to hand back, where there is no such macro. Other lines are as they were."""
    text = line.strip()
    kind = COMMANDS.get(".L" if text.startswith(".L") else text[:2].lower())
    if kind is None:
        return line, None
    location, error = kind
    spec = found(text[2:], path, location)
    return (None, error) if spec is None else (f"{text[:2]} {spec.strip()}", None)
