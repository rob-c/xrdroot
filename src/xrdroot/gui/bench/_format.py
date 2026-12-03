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

#: The row a peak's area is written as: it is the integral of a formula and not one of its
#: parameters, and a count of entries is what the number is, so it is said in words.
ENTRIES = "Entries in the peak"

#: How many significant figures an error is written to: two, which is what a fit's covariance
#: supports and what the note's own sentence shows - "background 7,932 ± 59", not "± 59.3189".
ERROR_FIGURES = 2

#: A name a cut compares without parentheses round it: a branch, or a split object's member.
_PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")

#: What a fit says where the others say ``chi2/ndf`` when it has no degree of freedom left: a
#: spline with a knot per bin passes through every point, and a chi-square over nothing is not a
#: chi-square per degree of freedom. The knot count is the reader's own answer, so the tile and
#: the card say what the curve is rather than a ratio nothing was left to make.
THROUGH = "through the points"

#: The note a kept fit carries when it is a poor description of its bins: a ``chi2/ndf`` above
#: three is a number a reader has to be told how to read, so it travels with the figures in
#: ``PlotData.notes`` and a face writes it in the region colour, not in the ink of an answer.
POOR = "a poor description of these bins"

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


def row_name(name: str, index: int, summed: bool) -> str:
    """One parameter's name as the result card says it: the shape's own word for it and, in a
    sum, ROOT's number beside it.

    ROOT *names* a single shape's parameters - ``Constant``, ``Mean``, ``Sigma`` - and
    *numbers* the parameters of a sum, ``p0``…, because a sum is one formula and its terms
    share one numbering. So ``Mean`` on its own is the mean of a Gaussian fitted alone, and
    ``Mean (p1)`` is the same number in a formula whose printout and whose macro will call it
    ``p1``. ``index`` is where ROOT keeps the number, which is the slot the term was written
    at and not the row's place: ``gaus(0)+pol2(5)`` numbers its parabola ``p0 (p5)``. A shape
    alone carries no bracket, because ROOT's own printout already says ``Mean`` there and a
    bracketed ``p1`` beside it would be a second number for one thing.
    """
    return f"{name} (p{index})" if summed else str(name)


def with_error(value: Any, error: Any) -> str:
    """A number and the error the fit put on it: ``5.00104 ± 0.00760469``, or the number alone.

    A reader deciding whether two studies agree needs the error beside the number, and a
    parameter without one is not a parameter of the fit - the peak's area is a count, so it is
    written as one.
    """
    return number(value) if error is None else f"{number(value)} ± {number(error)}"


def fit_rows(summary: Mapping[str, float],
             errors: Mapping[str, float] | None = None,
             names: Mapping[str, str] | None = None,
             ) -> tuple[tuple[str, str], ...]:  # fmt: skip
    """A fit's answer as a table's rows, in the order the fit answers it.

    Every number the fit produced is a row, in the order ROOT's own printout reads in - the
    parameters first, p0 before p1, then the figures of merit and then the entries a peak is
    made of - because a card that reordered them would be a second account of the same fit.
    ``errors`` is the error the fit put on each of those names, and a name it has none for - a
    count of entries is not one of a formula's parameters - is written as the plain number it
    is. ``names`` is what a row is called where ROOT's own name for a number is not the word a
    reader is looking for: ``Mean (p1)`` for ``p1``, since a sum numbers its parameters and the
    shape has a name for each of them.
    """
    slack, shown = errors or {}, names or {}
    return tuple((shown.get(name, name), with_error(value, slack.get(name)))
                 for name, value in summary.items())  # fmt: skip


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



def _surface_line(step: Any) -> str:
    """A two-variable fit in the Steps tab: the function, and the box it was fitted over.

    The box is written out because a fit of two axes is a fit of a rectangle inside the picture,
    and "fitted to pt:m" alone would not say which part of it - a reader who compares two fits of
    the same picture is comparing two boxes.
    """
    box = step.fit_box
    if box is None:
        return f"fit {step.model} to {step.expression}"
    ends = " and ".join(f"{trimmed(one[0])} to {trimmed(one[1])}"
                        for one in (box[:2], box[2:]))  # fmt: skip
    return f"fit {step.model} to {step.expression} over {ends}"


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
    "surface": _surface_line,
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
