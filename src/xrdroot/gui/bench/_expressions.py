"""The ``TTree::Draw`` spelling of an expression, taken apart into its axes.

ROOT spells a picture of several expressions as one string with the *last* axis first:
``"z:y:x"`` draws ``x`` across, ``y`` up and ``z`` into the page. Everything in the workbench
that has to know which expression is which - the axis labels, a cut on a dragged rectangle,
the per-axis statistics - needs that string read the way ROOT reads it, and a colon means
three different things there: the axis separator, the ``::`` of a scope (``TMath::Sqrt``), and
the second half of a ternary (``x > 0 ? 1 : 0``). Only the first separates axes, so this reads
the string a character at a time - one pass, no evaluation, and nothing to import.
"""

from __future__ import annotations

from typing import Any

__all__ = ["axes_of", "spelling"]

#: The brackets a separator may be inside of: a colon inside any of them belongs to whatever is
#: bracketed, which is how ``TMath::Max(a, b)`` stays one expression.
OPENERS = "([{"
CLOSERS = ")]}"

#: The two characters a scope is written with, taken together so that neither is a separator.
SCOPE = "::"


def axes_of(expression: Any) -> tuple[str, ...]:
    """The expressions ``expression`` draws, x first: ``"pt:m"`` is ``("m", "pt")``.

    The spelling is written the way ROOT writes it - the last axis first - and every reader of
    a picture wants the axes the other way round, across before up. A ``::`` and a ternary's
    colon are left inside the expression they belong to, and so is a colon inside brackets:
    ``"TMath::Max(a, b) ? c : d"`` is one expression and not three. Nothing drawn is no axes
    at all, which is what a face asks about before anything is on the plot.
    """
    return tuple(reversed(_split(str(expression).strip()))) if str(expression).strip() else ()


def spelling(x: Any, y: Any = "", z: Any = "") -> str:
    """The three axis wells as the one expression ``TTree::Draw`` takes: ``"z:y:x"``.

    Empty wells are dropped, exactly as the boxes beside the plot drop them, so that an x on
    its own is ``"m"`` and not ``":m"``. A third well with no second one is refused rather
    than quietly moved onto the y axis, because an expression drawn somewhere the reader did
    not put it is a picture of something else.
    """
    across, up, into = (str(one).strip() for one in (x, y, z))
    if not across:
        raise ValueError(
            "a picture is drawn across the x axis and no expression is there · choose one for "
            "x, and y or z after it if the picture needs them"
        )
    if into and not up:
        raise ValueError(
            f"{into!r} is drawn into the page and needs an expression up the y axis between it "
            "and x · fill in y, or leave z empty"
        )
    return ":".join(one for one in (into, up, across) if one)


def _split(text: str) -> list[str]:
    """``text`` cut at each top-level axis separator, in the order ROOT writes them."""
    parts: list[str] = []
    current: list[str] = []
    depth = ternaries = 0
    at = 0
    while at < len(text):
        letter = text[at]
        if text.startswith(SCOPE, at):
            current.append(SCOPE)
            at += len(SCOPE)
            continue
        if letter in OPENERS:
            depth += 1
        elif letter in CLOSERS:
            depth = max(depth - 1, 0)
        elif letter == "?" and depth == 0:
            ternaries += 1
        elif letter == ":" and depth == 0:
            if not ternaries:
                parts.append("".join(current).strip())
                current = []
                at += 1
                continue
            ternaries -= 1
        current.append(letter)
        at += 1
    parts.append("".join(current).strip())
    return parts
