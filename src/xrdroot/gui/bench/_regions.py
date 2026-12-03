"""The regions a reader marks on one expression: named ranges that write their own cut.

A region is the workbench's unit of side-band study. It is a name and two ends on one
expression, and everything else follows from that: two of them are a pair of side bands, the
cut they stand for is what *Keep only these* keeps, the gaps between them are what a signal
window is, and the bins inside them are what a fit is made to. Keeping the arithmetic here -
merging, naming, and the three cuts - means the workbench does one thing per gesture and a
test can ask for a cut without a workbench at all.

The one rule worth stating is the merge. A drag that lands on a region already marked joins it
rather than making a second one that overlaps it: two overlapping bands are one band drawn
twice, and a cut of them joined with ``||`` says the same as the union, so a reader who drags
a fourth band over the third meant three bands and should see three.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from ...viewsession import MarkedRegion
from ._format import cut_text

__all__ = [
    "Cut",
    "added",
    "between",
    "cut_of",
    "fitted",
    "inside",
    "next_name",
    "outside",
    "renamed",
    "without",
]


class Cut(str):
    """A cut that is also how it is asked for: ``workbench.region_cut`` or ``region_cut()``.

    A cut is a line of ROOT and a string of characters, and the same thing reads two ways: a
    face shows it beside the regions as a value, and the note names the verb that produces it.
    One type answers both, so no caller has to know which spelling this window chose, and a
    check compares the text without unwrapping anything.
    """

    def __call__(self) -> str:
        """The same cut, so that a value and a call are one thing to a caller."""
        return str(self)

#: What a dragged region is called before a reader renames it: ``band 1``, ``band 2`` …
BAND = "band"

#: What a region marked from a clicked peak is called: the one region whose name says what it
#: is for, because a peak's own window is a region a fit is made in and nothing else.
PEAK = "peak"


def next_name(regions: Sequence[MarkedRegion]) -> str:
    """The first ``band`` number no marked region has taken.

    Counting from the regions rather than from a counter of its own means a rename frees the
    number it left: a reader who calls ``band 1`` "low side" and drags another region gets
    ``band 1`` again, which is the number they would say.
    """
    taken = {one.name for one in regions}
    found = 1
    while f"{BAND} {found}" in taken:
        found += 1
    return f"{BAND} {found}"


def added(regions: Sequence[MarkedRegion], low: float, high: float,
          name: str | None = None) -> tuple[MarkedRegion, ...]:
    """``regions`` with ``[low, high)`` marked, joined to anything it lands on.

    The new region takes the name of the first region it meets, so a drag that widens a band
    widens the band and not a band that happens to overlap it; a drag on nothing at all is a
    new region named ``name``, ``band 2`` when the caller named nothing.
    """
    kept = list(regions)
    return _regrown(kept, _ends(low, high),
                    lambda met: met[0].name if met else str(name or "") or next_name(kept))


def moved(regions: Sequence[MarkedRegion], name: str, low: float, high: float
          ) -> tuple[MarkedRegion, ...]:
    """The region called ``name`` dragged to ``[low, high)``, joined to whatever it now covers.

    A region that has been moved is the one the reader is holding, so it keeps its name even
    when it swallows a neighbour: a name that changed under the mouse would be a different
    region from the one being dragged.
    """
    held = _found(regions, name)
    kept = [one for one in regions if one is not held]
    return _regrown(kept, _ends(low, high), lambda met: held.name)


def _regrown(kept: list[MarkedRegion], ends: tuple[float, float],
             named: Callable[[list[MarkedRegion]], str]) -> tuple[MarkedRegion, ...]:
    """``kept`` with one region over ``ends``, joined to every region it lands on."""
    met = [one for one in kept if _joins(one, ends)]
    grown = MarkedRegion(named(met), min([one.low for one in met] + [ends[0]]),
                         max([one.high for one in met] + [ends[1]]))
    return _sorted([*[one for one in kept if one not in met], grown])


def _ends(low: float, high: float) -> tuple[float, float]:
    """A drag's two ends, low first: a drag right to left covers the same range as any other."""
    return min(float(low), float(high)), max(float(low), float(high))


def renamed(regions: Sequence[MarkedRegion], name: str,
            new_name: str) -> tuple[MarkedRegion, ...]:
    """The region called ``name`` called ``new_name``: a label is a label, not an identity."""
    held = _found(regions, name)
    wanted = str(new_name).strip() or held.name
    if any(one.name == wanted and one is not held for one in regions):
        raise ValueError(
            f"a region called {wanted!r} is already marked, so renaming {name!r} to it would "
            "make two regions of one name · choose another name"
        )
    return tuple(MarkedRegion(wanted, one.low, one.high) if one is held else one for one in regions)


def without(regions: Sequence[MarkedRegion], name: str) -> tuple[MarkedRegion, ...]:
    """``regions`` with the region called ``name`` taken off."""
    held = _found(regions, name)
    return tuple(one for one in regions if one is not held)


def cut_of(expression: str, regions: Sequence[MarkedRegion]) -> Cut:
    """The cut the regions stand for, character for character as the region line shows it.

    Each region is one half-open range, written the way a dragged range is already written, and
    the regions are joined with ``||``: nothing is selected in the window that cannot be read as
    a line of ROOT.
    """
    return Cut(" || ".join(
        f"({cut_text(expression, one.low, one.high)})" for one in regions
    ))


def outside(expression: str, regions: Sequence[MarkedRegion]) -> Cut:
    """The negation of :func:`cut_of`: everything the regions do not hold."""
    return Cut(f"!({cut_of(expression, regions)})")


def between(expression: str, regions: Sequence[MarkedRegion]) -> Cut:
    """The gaps between the regions: the signal window of two side bands.

    Refused in a sentence for one region, because one region bounds one gap and that gap is
    everything else - which is what *Cut these out* already keeps.
    """
    if len(regions) < 2:
        raise ValueError(
            "what lies between the regions needs two of them: one region has one gap and it is "
            "everything else · mark a second region, or use 'Cut these out'"
        )
    gaps = [
        f"({cut_text(expression, first.high, second.low)})"
        for first, second in itertools.pairwise(regions)
        if first.high < second.low
    ]
    if not gaps:
        raise ValueError(
            "the regions touch, so nothing lies between them · leave a gap between two of them "
            "to select what is in it"
        )
    return Cut(" || ".join(gaps))


def fitted(regions: Sequence[MarkedRegion]) -> tuple[tuple[float, float], ...]:
    """The regions as the pairs a fit takes: the bins inside any of them are the fit's own."""
    return tuple((one.low, one.high) for one in regions)


def inside(regions: Sequence[MarkedRegion], edges: Any, values: Any) -> int:
    """How many of the entries bars already drawn hold are inside ``regions``.

    Counted off the bars and not off the column, because the number the region line shows has to
    follow an edge as it is dragged: a drag is a stream of gestures, and a pass over the file per
    movement of the mouse is the one thing the window cannot afford at the moment it must answer
    at once. A bin is counted when its centre lies inside a region - the centre is where a bin's
    entries are taken to be, since the bar is drawn there and a bin is one bin wide - so the
    count and the picture beside it are made of the same entries.
    """
    ends = np.asarray(edges, dtype=float)
    heights = np.asarray(values, dtype=float)
    if ends.size < 2 or not len(regions):
        return 0
    centres = (ends[:-1] + ends[1:]) / 2
    taken = np.zeros(heights.shape, dtype=bool)
    for one in regions:
        taken |= (centres >= float(one.low)) & (centres < float(one.high))
    return round(float(heights[taken].sum()))


def _found(regions: Sequence[MarkedRegion], name: str) -> MarkedRegion:
    """The region called ``name``, refused in a sentence naming the ones that are marked."""
    for one in regions:
        if one.name == str(name):
            return one
    raise ValueError(
        f"no region called {name!r} is marked; the regions marked are "
        f"{', '.join(repr(one.name) for one in regions) or 'none yet'}"
    )


def _joins(region: MarkedRegion, ends: tuple[float, float]) -> bool:
    """Whether a range lands on ``region``: overlapping it, or touching it end to end."""
    return region.low <= ends[1] and ends[0] <= region.high


def _sorted(regions: Sequence[MarkedRegion]) -> tuple[MarkedRegion, ...]:
    """Regions in the order they lie along the axis, which is the order their cut reads in."""
    return tuple(sorted(regions, key=lambda one: (one.low, one.high)))

