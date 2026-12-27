"""``gROOT->ProcessLine`` of C++, run in the session's translation unit as cling runs it.

Cling has one translation unit for a session, and a line ``ProcessLine``
hands it is one more input to it: ``TFile *f = ...;`` declares ``f`` for every
line after it, and those lines - typed at the prompt, given to ``ProcessLine``
by a macro, or run by ``.x`` - see it. So a line here is run as the prompt
runs one (:mod:`.unit`), in the prompt's unit once a prompt is open
(:func:`adopt`) and in one of the process's own before that.

Two things differ from the prompt. A line run while an input of the unit is
itself running - ``gROOT->ProcessLine(...)`` typed at the prompt - cannot add
to the unit that input is not yet part of, so it runs by itself, its
declarations ending with it, as before. And what goes wrong is raised, not
said: the macro that called ``ProcessLine`` stops at it, with the line's own
words - a name xrdroot lacks is named as missing, not as undeclared.
"""

from __future__ import annotations

import re
import sys
from contextlib import nullcontext
from typing import Any

from ...pycxx import execute as _cxx
from ...pycxx.errors import MacroError, Refusal, Where
from ..dialect import ROOT as DIALECT
from ..execute import session_dialect
from .lexer import pieces
from .unit import Diagnostic, Unit
from .values import shown

__all__ = ["adopt", "session_unit", "run_line", "command", "FILE"]

#: What a line's errors are placed in, as ``ProcessLine``'s were before it had a unit.
FILE = "<ProcessLine>"

#: A statement whose body cling diagnoses an undeclared identifier inside.
_CONTROL = re.compile(r"\b(?:for|while|if|switch)\s*\(")


def _cling_undeclared(name: str, text: str) -> bool:
    """Does cling report this undeclared name as a diagnostic and carry on, rather than
    xrdroot's missing-ROOT-name failure? A qualified name is a missing library part; a
    control statement or an assignment makes it a name the source tried to introduce."""
    if f"{name}::" in text:
        return False
    return _CONTROL.search(text) is not None or re.search(
        rf"\b{re.escape(name)}\s*=", text) is not None  # fmt: skip


def _where_column(where: str) -> int:
    """The column of a diagnostic's ``ROOT_prompt_N:line:column`` where, or one."""
    parts = where.rsplit(":", 2)
    return int(parts[2]) if len(parts) == 3 and parts[2].isdigit() else 1


def _cling_diagnostic(name: str, text: str, column: int) -> str:
    """The text ROOT's cling handler gives for an undeclared name, source line and caret."""
    return f"error: use of undeclared identifier '{name}'\n {text}\n{' ' * column}^\n"

#: The unit ``ProcessLine`` runs lines in: the prompt's, or the process's own.
_UNITS: list[Unit] = []


def adopt(unit: Unit) -> None:
    """Run the lines ``ProcessLine`` is given in ``unit``: a prompt's, opened now."""
    _UNITS[:] = [unit]


def session_unit() -> Unit:
    """The unit lines run in: the prompt's if one is open, else the process's own."""
    if not _UNITS:
        _UNITS.append(Unit())
    return _UNITS[0]


def _recover(unit: Unit, parts: list[Any], text: str, root: Any, why: Diagnostic) -> Any:
    """What a checked line's diagnostic means for ``ProcessLine``: cling's own undeclared
    name is reported and zero answered; anything else is raised, or retried unchecked."""
    if why.translating:
        raise Refusal(why.why, Where(FILE, _line(why.where))) from None
    if why.undeclared is not None and _cling_undeclared(why.undeclared, text):
        from ...pyroot.core.messages import message

        message("Error", "cling", _cling_diagnostic(why.undeclared, text,
                                                    _where_column(why.where)))
        return 0
    if why.undeclared is None:
        raise MacroError(why.why, Where(FILE, _line(why.where))) from None
    binding = DIALECT.host_object.bind(root) if root is not None else nullcontext()
    try:
        with binding:
            return unit.outcome(0, parts, text, check=False)
    except Diagnostic as failed:
        raised = Refusal if failed.translating else MacroError
        raise raised(failed.why, Where(FILE, _line(failed.where))) from None


def run_line(text: str, root: Any = None, *, echo: bool = True) -> Any:
    """``ProcessLine(text)`` of C++: run in the session's unit, its value handed back - and
    printed, as cling prints it, when the last expression was given without its ``;`` and
    the caller asked for cling's echo, which the fast path through the interpreter does not."""
    unit = session_unit()
    if unit.busy:
        return _cxx.run_line(text, file=FILE, dialect=session_dialect(), namespace=root)
    parts = pieces(text)
    if not parts:
        return None
    binding = DIALECT.host_object.bind(root) if root is not None else nullcontext()
    try:
        with binding:
            outcome = unit.outcome(0, parts, text, check=True)
    except Diagnostic as why:
        outcome = _recover(unit, parts, text, root, why)
    if isinstance(outcome, int):
        return outcome
    return _print_outcome(outcome, echo)


def _print_outcome(outcome: Any, echo: bool) -> Any:
    """What a run leaves: its value printed as cling prints it, or only handed back."""
    line = shown(outcome.value, outcome.spelled, outcome.lvalue)
    if not outcome.printed or not echo:
        line = None
    if line:
        sys.stdout.write(line + "\n")
    return outcome.value


def _line(where: str) -> int:
    """The line of the input a diagnostic's ``ROOT_prompt_N:line:column`` is at."""
    parts = where.rsplit(":", 2)
    return int(parts[1]) if len(parts) == 3 and parts[1].isdigit() else 1


#: The prompt's commands ``ProcessLine`` does not run: leaving, and those of the terminal.
NOT_RUN = frozenset({"q", "qqq", "qqqqq", "qqqqqqq", "exit", "quit", "@"})


def command(text: str) -> int | None:
    """``ProcessLine(".undo 1")``, ``(".O 2")``, ``(".ls")``: the prompt's command, on the
    session's unit, what it says printed and what ``ProcessLine`` hands back for it
    handed back - or ``None`` if it is no command ``ProcessLine`` runs."""
    from .commands import COMMAND, COMMANDS, ONE

    found = COMMAND.match(text.strip())
    name = found["name"] if found is not None else ""
    if name not in COMMANDS or name in NOT_RUN or found is None:
        return None
    for said in COMMANDS[name](_holder(), found["rest"]):
        (sys.stderr if said.error else sys.stdout).write(said.text + "\n")
    return int(name in ONE)


#: The settings ``ProcessLine``'s commands keep, with the unit they are of.
_HOLDERS: list[Any] = []


def _holder() -> Any:
    """What the commands ``ProcessLine`` runs reach: kept for the session's unit."""
    unit = session_unit()
    if not _HOLDERS or _HOLDERS[0].unit is not unit:
        _HOLDERS[:] = [_Holder(unit)]
    return _HOLDERS[0]


class _Holder:
    """What a prompt command reaches of its interpreter: the unit, here the session's, and
    the settings a prompt keeps, here new."""

    def __init__(self, unit: Unit) -> None:
        self.unit = unit
        self.redirected: Any = None
        self.saved: Any = None
        self.level = 2
        self.raw = False
        self.loaded: dict[str, list[str]] = {}
        self.last_status = 0
        self.failed = False

    def restore(self) -> None:
        """Close any open ``.>`` redirect file and restore ``sys.stdout``."""
        if self.redirected is not None:
            sys.stdout = self.saved
            self.redirected.close()
            self.redirected = None
