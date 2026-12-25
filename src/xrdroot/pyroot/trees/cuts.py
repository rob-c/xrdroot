"""``gROOT``'s graphical cuts, as names a ``TTree`` selection may write.

ROOT keeps a ``TCutG`` by name among ``gROOT``'s specials, and
``TTreeFormula`` asks that list when a name turns out to be no leaf of the
tree: the name then stands for the cut itself. With ``SetVarX`` and
``SetVarY`` both given, ROOT makes a tree formula of each and asks
``TCutG::IsInside`` of the pair for every entry; with only ``SetVarX`` given it
takes the polygon's own extent instead, ``min(x) <= VarX && VarX <= max(x)``;
with no ``VarX`` at all - neither variable, or ``VarY`` alone - there is no leaf
to read the cut by, and ROOT's formula does not compile.

This is how that reaches an expression here: a selection is compiled with the
cut's name bound to an expression in the formula language's own words -
:data:`INSIDE` called on the two variables and the polygon's corners - so the
whole batch of entries is tested against the polygon at once, and nothing
below this layer has to know what a ``TCutG`` is. A cut whose variables are
expressions rather than branch names needs nothing more - an alias of
``SetAlias`` among them, which the language expands as it does anywhere - and
neither does one read off a collection: the variables are parsed as expressions
like any other.

A name the tree already has is left alone, as ROOT leaves it: its formula reads
the leaf, and then the tree's aliases, before it asks the list of specials.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...formula.functions import Function
from ..graphics.cutg import is_inside

__all__ = [
    "INSIDE",
    "WITHOUT_VARIABLES",
    "cut_function",
    "selection_aliases",
    "selection_text",
]

#: What a selection calls the polygon test by: ``INSIDE(mass, time, x0, y0, x1, y1, ...)``.
INSIDE = "xrdroot_inside"
#: What a selection calls for a cut that has no variables to be read by, which refuses.
WITHOUT_VARIABLES = "xrdroot_cut_without_variables"


def _corners(values: Sequence[Any]) -> np.ndarray[Any, Any]:
    """The polygon's corners as numbers, which a name binds to plain literals."""
    return np.array([float(np.asarray(value).reshape(-1)[0]) for value in values], dtype=np.float64)


def _inside(x: Any, y: Any, *corners: Any) -> Any:
    """``TCutG::IsInside`` over a batch: the polygon's corners two at a time, then the points."""
    points = _corners(corners)
    return is_inside(points[0::2], points[1::2], x, y)


def _named(named: list[str]) -> str:
    """The cuts a refusal is about, as one name or several: none of the session's among them."""
    if not named:
        return "a graphical cut"
    return named[0] if len(named) == 1 else f"{' and '.join(named)}"


def _without_variables() -> Any:
    """Refuse a cut ROOT's formula cannot compile, naming the cuts of the session that are one.

    ROOT reads a cut by its ``VarX`` and ``VarY``; a cut with no ``VarX`` has no leaf
    to be read by at all, and one with ``VarY`` alone is no better off - ROOT says
    ``Found a TCutG without leaf information`` of both, and its formula compiles to
    nothing. The cuts named here are those of the session lacking ``VarX``, which is
    every cut this refusal can have been reached through.
    """
    from ..core.troot import gROOT
    from ..graphics.cutg import TCutG

    named = [
        repr(item.GetName())
        for item in gROOT.GetListOfSpecials()
        if isinstance(item, TCutG) and not item.GetVarX()
    ]
    raise UnsupportedFeatureError(
        f"{_named(named)} {'has' if len(named) <= 1 else 'have'} no SetVarX, which is the "
        f"variable ROOT's TTreeFormula reads a graphical cut by: it reports 'Found a TCutG "
        f"without leaf information' and the selection does not compile. Set VarX - and VarY "
        f"too, to make the cut a region of a plane rather than a band of one variable - and "
        f"the selection will read it"
    )


#: The function a cut's name calls: the point, then the polygon's corners, two numbers each.
#: Four arguments are the point and one corner at least; the ceiling is past any polygon a
#: person draws - two thousand corners - because an arity here is a number and no sentinel.
POLYGON = Function(4, 4098, _inside)
#: The function a cut with no variables calls, which refuses with the cut's name.
WITHOUT = Function(0, 0, _without_variables)

#: The functions a selection may call by name for a graphical cut, whichever cut it is.
CUT_FUNCTIONS = {INSIDE: POLYGON, WITHOUT_VARIABLES: WITHOUT}


def cut_function(name: str) -> Function | None:
    """The function ``name`` calls when it is one a graphical cut is read by, if it is."""
    return CUT_FUNCTIONS.get(name)


def _written(cut: Any) -> str:
    """What a cut's name stands for, in the terms ``TTreeFormula::DefinedVariable`` reads it.

    Both variables given, the cut is its polygon; only ``VarX``, it is the band
    between the polygon's smallest and largest x, which is ROOT's 1-D cut; and
    with no ``VarX`` at all, ROOT has no leaf to read the cut by and its formula
    does not compile, which is refused here rather than answered with nothing.
    """
    varx, vary = cut.GetVarX(), cut.GetVarY()
    xs, ys = _numbers(cut.GetX()), _numbers(cut.GetY())
    if not xs:
        return "0"  # a polygon of no corners holds nothing, as ROOT's crossing count finds it
    if varx and vary:
        return _polygon(varx, vary, xs, ys)
    if varx:
        return f"(({min(xs)!r} <= ({varx})) && (({varx}) <= {max(xs)!r}))"
    return f"{WITHOUT_VARIABLES}()"


def _numbers(values: Any) -> list[float]:
    """One coordinate of a cut's corners as plain numbers, as the selection writes them."""
    return [float(value) for value in values]


def _polygon(varx: str, vary: str, xs: list[float], ys: list[float]) -> str:
    """The call a two-variable cut stands for: the point, then each corner's x and y."""
    pairs = [number for point in zip(xs, ys, strict=False) for number in point]
    return f"{INSIDE}({varx}, {vary}, {', '.join(repr(number) for number in pairs)})"


def selection_text(selection: Any) -> str:
    """A selection as the ``const char *`` a tree's method takes holds it.

    A ``TCut`` builds one by conversion, its title being the selection it stands for, and
    ``GetEntries(cut)`` of ROOT's reads the text - a bare ``TCut`` here would reach the
    expression compiler as an object, which has no length to lex.
    """
    return selection if isinstance(selection, str) else str(selection)


def selection_aliases(tree: Any, aliases: Mapping[str, str] | None = None) -> dict[str, str] | None:
    """ROOT's aliases, and every graphical cut of the session, as names a selection may write.

    ``None`` when there is nothing to add, which is the usual answer: no cut in
    the session, or only names the tree has as leaves of its own - ROOT reads a
    leaf before it asks the list of specials, so a branch keeps its name. A cut
    that is replaced is read afresh on the next selection compiled, since the
    name is bound to the polygon the cut holds now.
    """
    from ..core.troot import gROOT
    from ..graphics.cutg import TCutG

    found = dict(aliases or {})
    known = set(tree.keys()) if tree is not None else set()
    for item in gROOT.GetListOfSpecials():
        name = item.GetName()
        if not isinstance(item, TCutG) or not name or name in found or name in known:
            continue
        found[name] = _written(item)
    return found or None
