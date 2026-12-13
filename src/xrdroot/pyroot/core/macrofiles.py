"""Where a macro's file is: what ``gROOT->Macro``, ``LoadMacro``, ``.x`` and ``.L`` look for,
in each directory of the macro path in turn."""

from __future__ import annotations

import re

__all__ = ["found", "placed"]

#: A macro as it is named: its file, ACLiC's ``+`` and options, and its arguments.
SPEC = re.compile(r"\s*(?P<file>.*?\.(?:C|cc|cpp|cxx|c|h|hh|hpp|hxx))(?P<rest>(?:\+.*|\(.*)?)\s*$",
                  re.DOTALL)  # fmt: skip
#: The prompt's two commands that take a file.
COMMANDS = (".x", ".X", ".L")


def found(spec: str, path: str) -> str | None:
    """``spec`` with the file it names where it is on the macro ``path``; ``None`` if it is not
    on it. What names no source file - a library - is given back as it was: it is looked for
    elsewhere."""
    from .system import gSystem

    named = SPEC.match(spec)
    if named is None:
        return spec
    where = gSystem.Which(path, named["file"])
    if not where:
        return None
    inside = named["file"] if where == f"./{named['file']}" else where
    return inside + named["rest"]


def placed(line: str, path: str) -> str:
    """A line for the prompt, the macro it runs or loads named where it is on the ``path``; or
    as it was, for a line that names none and for a macro that is nowhere on it."""
    text = line.strip()
    if text[:2] not in COMMANDS:
        return line
    where = found(text[2:].strip(), path)
    return line if where is None else f"{text[:2]} {where}"
