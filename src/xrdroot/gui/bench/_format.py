"""How the workbench spells the things it shows: a count, a number, a cut, a cell, a step.

Every panel prints numbers, and a window whose table says ``4927`` while its status bar says
``4,927`` reads as two different facts. So the spellings live here, once each: counts are
grouped in threes, answers carry six significant figures, and a cut keeps the round-tripping
text of the number the drag stopped at. Nothing here knows what a file is.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping
from typing import Any

import numpy as np

#: How many items of a variable-length entry a row shows before it says there are more.
CELL_ITEMS = 4

#: The order a fit's table reads in: the three numbers a peak study exists to produce come
#: first, and the fit's own quality after them, because that is what a reader checks second.
NAMED = ("mean", "sigma", "yield")

#: How a fit's table writes the names it was answered with. ``yield`` is the peak's own name for
#: its area in the summary a caller reads, and "Entries in the peak" is what the note's result
#: card says it in, because a count of entries is what the number is.
LABELS = {"yield": "Entries in the peak"}

#: How many significant figures an error is written to: two, which is what a fit's covariance
#: supports and what the note's own sentence shows - "background 7,932 ± 59", not "± 59.3189".
ERROR_FIGURES = 2

#: A name a cut compares without parentheses round it: a branch, or a split object's member.
_PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")

#: The first parameter a numbered sum leaves to its second term: ``gaus(0)+expo(3)`` gives the
#: Gaussian p0..p2 and the background p3 onwards, which is why the table reads the background's
#: own numbering (“background p0”) rather than the model's offset one (“p3”).
BACKGROUND_FIRST = 3

#: What the second term of a numbered sum is called in the table: a reader of
#: ``gaus(0)+expo(3)`` is reading a peak on a background, and the background is the word for it.
BACKGROUND = "background"

#: What a fit says where the others say ``chi2/ndf`` when it has no degree of freedom left: a
#: spline with a knot per bin passes through every point, and a chi-square over nothing is not a
#: chi-square per degree of freedom. The knot count is the reader's own answer, so the tile and
#: the card say what the curve is rather than a ratio nothing was left to make.
THROUGH = "through the points"

#: The note a kept fit carries when it is a poor description of its bins: a ``chi2/ndf`` above
#: three is a number a reader has to be told how to read, so it travels with the figures in
#: ``PlotData.notes`` and a face writes it in the region colour, not in the ink of an answer.
POOR = "a poor description of these bins"

#: One of a numbered model's parameters, as the fit result names it.
_PARAMETER = re.compile(r"p([0-9]+)")

#: A number as this module prints one back into a cut: what ``repr`` gives a double.
_NUMBER = r"[-+]?[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?"


def count(value: Any) -> str:
    """A number of entries, grouped in threes: the one spelling of a count in the window."""
    return f"{int(value):,}"


def sized(value: Any, singular: str, plural: str) -> str:
    """A count with what it counts, in the singular when there is one of it: ``1 key``, and
    ``3 keys`` - a list that says ``1 keys`` reads as a machine's answer rather than a
    person's."""
    return f"{count(value)} {singular if int(value) == 1 else plural}"


def number(value: Any) -> str:
    """One answer as a table prints it: six significant figures, a whole number as a whole one.

    Six is what a fit's answer is worth: printing the last digits of a double would claim a
    precision the data behind it never had.
    """
    if isinstance(value, bool | np.bool_):
        return "yes" if value else "no"
    if isinstance(value, int | np.integer):
        return str(int(value))
    if isinstance(value, float | np.floating):
        return f"{float(value):.6g}"
    return str(value)


def trimmed(value: Any) -> str:
    """A number as a cut spells it: the shortest text that reads back as the same double.

    ``repr(float)`` is that text, and ``4.0`` is not how anyone writes four, so the trailing
    ``.0`` of a whole number goes and nothing else does - ``6.5`` and ``1e-05`` stay as they
    are, since dropping anything from them would change the number.
    """
    text = repr(float(value))
    return text[:-2] if text.endswith(".0") else text


def cut_text(expression: str, low: Any, high: Any) -> str:
    """The half-open range a drag over the plot stands for: ``4 <= m && m < 6.5``.

    The expression is parenthesised unless it is a plain name, because ``4 <= pt * 2 && pt * 2
    < 6.5`` would be read as ``(4 <= pt * 2 && pt * 2) < 6.5`` - a different cut, and a wrong one.
    """
    text = str(expression).strip()
    wanted = text if _PLAIN.match(text) else f"({text})"
    return f"{trimmed(low)} <= {wanted} && {wanted} < {trimmed(high)}"


def cell(value: Any) -> str:
    """One value of a row as the grid reads it: a number with six figures, an array cut short.

    A branch of a variable-length array holds anything, so a row shows its first few items and
    then an ellipsis rather than a line the table would have to scroll sideways through.
    """
    if value is None:
        return "—"
    if isinstance(value, bool | np.bool_):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if isinstance(value, int | np.integer):
        return str(int(value))
    if isinstance(value, float | np.floating):
        return f"{float(value):.6g}"
    return _short(value)


def _short(value: Any) -> str:
    """The first few items of an array, and an ellipsis when there are more of them."""
    held = list(value)
    shown = ", ".join(cell(one) for one in held[:CELL_ITEMS])
    return f"{shown}…" if len(held) > CELL_ITEMS else shown


def summary_rows(summary: Mapping[str, float],
                 errors: Mapping[str, float] | None = None,
                 ) -> tuple[tuple[str, str], ...]:  # fmt: skip
    """A fit's answer as a table's rows, the peak's own numbers first and the rest by name.

    A peak's area is written "Entries in the peak", which is what the note's result card calls
    it and what the number is; the other names are ROOT's own and are left as ROOT spelled them.
    ``errors`` is the error the fit put on each of those names, and a name it has none for - a
    count of entries is not a parameter - is written as the plain number it is.
    """
    slack = errors or {}
    first = [(LABELS.get(name, name), with_error(summary[name], slack.get(name)))
             for name in NAMED if name in summary]
    rest = [(name, with_error(value, slack.get(name)))
            for name, value in summary.items() if name not in NAMED]  # fmt: skip
    return tuple(first + rest)


def with_error(value: Any, error: Any) -> str:
    """A number and the error the fit put on it: ``5.00104 ± 0.00760469``, or the number alone.

    A reader deciding whether two studies agree needs the error beside the number, and a
    parameter without one is not a parameter of the fit - the peak's area is a count, so it is
    written as one.
    """
    return number(value) if error is None else f"{number(value)} ± {number(error)}"


def fit_rows(summary: Mapping[str, float], offset: int | None = None,
             errors: Mapping[str, float] | None = None) -> tuple[tuple[str, str], ...]:  # fmt: skip
    """A fit's answer as a table's rows, the background's parameters numbered from nought.

    The model's own numbering is what the macro spells and what an expert reads, but a newcomer
    reading ``gaus(0)+expo(3)`` meets ``p3`` for the background's first parameter and has no way
    to know why it starts at three. Renumbering the second term from its own nought says the same
    thing in the words the table is already using - and the macro, where the offset matters,
    keeps ROOT's numbering untouched. ``offset`` is where the second term starts, and ``None``
    for a function that has one term and therefore no second numbering to read by. The errors
    are renumbered with the names, so that a row and its error are one entry.
    """
    if offset is None:
        return summary_rows(summary, errors)
    return summary_rows(
        {_own_numbering(name, offset): value for name, value in summary.items()},
        {_own_numbering(name, offset): value for name, value in (errors or {}).items()},
    )


def _own_numbering(name: str, offset: int = BACKGROUND_FIRST) -> str:
    """One parameter's name as its own term numbers it: ``p3`` reads ``background p0``."""
    found = _PARAMETER.fullmatch(str(name))
    if found is None or int(found.group(1)) < offset:
        return str(name)
    return f"{BACKGROUND} p{int(found.group(1)) - offset}"


def between(low: Any, high: Any) -> str:
    """The gap between two regions as the result card names it: ``Between 5318 and 5424``."""
    return f"Between {trimmed(low)} and {trimmed(high)}"


def estimate(observed: Any, background: Any, background_error: Any, signal: Any,
             signal_error: Any) -> str:  # fmt: skip
    """A side-band estimate in the note's own words and to the note's own rounding.

    ``observed 36,224 · background 7,886 ± 59 · signal 28,338 ± 199``. One string and not five
    cells, because the three numbers are one sentence: what is in the gap, what the fitted
    background says is in it, and what is left. Split into columns, the background's error
    would read as a column about the observed count.

    The counts are rounded to whole entries and grouped in threes, and each error to two
    significant figures, because that is the precision a fit's covariance supports: a card
    reading ``background 7885.7 ± 59.3189`` claims three figures more than the fit knows.
    """
    return (f"observed {count(observed)} · background {as_count(background)} ± "
            f"{as_error(background_error)} · signal {as_count(signal)} ± "
            f"{as_error(signal_error)}")


def as_count(value: Any) -> str:
    """A number of entries as a card writes it: a whole count, grouped in threes.

    A number below ten keeps a figure after the point, since rounding the three entries a
    narrow gap holds to one would turn a measurement into a yes or a no.
    """
    held = float(value)
    if not np.isfinite(held):
        return "—"
    return f"{held:.2g}" if abs(held) < 10.0 else count(round(held))


def as_error(error: Any) -> str:
    """An error to two significant figures, written out and not in exponent form.

    ``59`` rather than ``59.3189``, ``200`` rather than ``199.4``; the digits become an
    exponent only where a reader could not otherwise count the noughts.
    """
    held = abs(float(error))
    if not np.isfinite(held):
        return "—"
    if held == 0.0:
        return "0"
    exponent = math.floor(math.log10(held))
    if exponent < -4 or exponent > 6:
        return f"{held:.{ERROR_FIGURES - 1}e}"
    places = ERROR_FIGURES - 1 - exponent
    rounded = round(held, places)
    if places <= 0:
        return count(rounded)
    text = f"{rounded:.{places}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def range_of(expression: str, text: str) -> tuple[float, float] | None:
    """The ends a kept cut keeps, when it is a half-open range of ``expression`` and not some
    other shape: what N-1 shades, so a reader sees where the one cut does its work.

    A cut typed by hand is usually a comparison and not a range, and then nothing is shaded -
    the sentence the cut is written as is not something to guess two ends out of.
    """
    halves = str(text).split("&&")
    if len(halves) != 2:
        return None
    below = re.fullmatch(rf"(?P<low>{_NUMBER})\s*<=\s*(?P<name>.+)", halves[0].strip())
    above = re.fullmatch(rf"(?P<name>.+?)\s*<\s*(?P<high>{_NUMBER})", halves[1].strip())
    if below is None or above is None:
        return None
    if below["name"].strip() != above["name"].strip():
        return None
    if _unwrapped(below["name"]) != _unwrapped(expression):
        return None
    return float(below["low"]), float(above["high"])


def _unwrapped(text: str) -> str:
    """``text`` without the parentheses a non-plain expression was written with."""
    trimmed_text = str(text).strip()
    while trimmed_text.startswith("(") and trimmed_text.endswith(")"):
        trimmed_text = trimmed_text[1:-1].strip()
    return trimmed_text


#: How each kind of recorded step reads in the Steps tab, in the words its button carries, so
#: that what the tab lists and what the macro replays are read as the same act.
_LINES: dict[str, Callable[[Any], str]] = {
    "plot": lambda step: f"plot {step.expression}{_drawn_as(step)}",
    "peak": lambda step: f"fit {step.model} to {step.expression}",
    "sideband": lambda step: (
        f"side band of {step.expression} in {trimmed(step.window[0])} to {trimmed(step.window[1])}"
    ),
    "subtract": lambda step: f"subtract {step.target} from {step.expression}",
    "save": lambda step: f"saved {step.path}",
    "spline": lambda step: (
        f"fit a {step.shape} spline of {len(step.knots)} knots to {step.expression}"
    ),
}


def step_line(step: Any) -> str:
    """One recorded step as the Steps tab lists it: the gesture, on what, and under what."""
    return _LINES[str(step.kind)](step)


def _drawn_as(step: Any) -> str:
    """The chart a plot step was made in, when it is not the default its expressions get.

    A step that reads ``plot pt:m drawn as LEGO2`` is one a reader can find again in the
    gallery, and a step that reads ``plot m`` is a distribution drawn the way a distribution is
    always drawn - so the default is left unsaid rather than repeated on every line.
    """
    return f" drawn as {step.chart}" if getattr(step, "chart", "") else ""
