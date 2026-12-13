"""The event loop's round: what is done when a program says it has a moment.

ROOT's loop runs between the lines typed at its prompt and whenever a macro calls
``gSystem->ProcessEvents()``: timers that are due fire, and what came over a connection is
dealt with, in the program's own thread. Here the second is the only one, so what waits for
such a moment - a ``TTimer``, a web window with a message for its callback - joins the round,
and every ``ProcessEvents`` goes round once.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

__all__ = ["go_round", "join", "leave"]

#: What each who joined does in its turn, in the order they joined, by who it is.
ROUND: dict[int, Callable[[], Any]] = {}


def join(who: Any, turn: Callable[[], Any]) -> None:
    """Have ``turn`` called in every round until ``who`` leaves, which ``turn`` keeps alive:
    ROOT's ``new TTimer`` with no name of its own goes on firing too."""
    ROUND.setdefault(id(who), turn)


def leave(who: Any) -> None:
    """Take ``who`` out of the round, if it is in it."""
    ROUND.pop(id(who), None)


def go_round() -> None:
    """Give each its turn, but for one that an earlier one's turn took out."""
    for who, turn in list(ROUND.items()):
        if ROUND.get(who) is turn:
            turn()
