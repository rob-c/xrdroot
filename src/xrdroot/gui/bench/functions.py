"""The function explorer's table, as data: what it offers, and what each one is called in ROOT.

The Fit panel is ROOT's own turned inside out: instead of choosing a function and then finding
out, every function is fitted and offered as a tile. A tile needs four things that must not be
invented at the call site - the words a newcomer reads ("Crystal Ball"), the name the macro
says (``crystalball``), whether it is a peak standing on a background or a shape of the whole
distribution, and the names of its parameters as ROOT's own ``TFormula`` writes them
(``Constant``, ``Mean``, ``Sigma``; ``MPV``; ``Slope``; ``p0``…). Those are here, once each.

Two more things are here because they belong to the table and to nowhere else. The first is
what a peak stands on: ROOT's numbered sum ``gaus(0)+pol1(3)``, so a peak on a background is
one function and not two fits one after the other. The second is ROOT's own text for each
shape, which is what lets the exported macro write a rejecting function in plain C++ for a fit
made over several regions: the text is TFormula's, and TFormula's expressions are C++ with
``[i]`` where a parameter goes, so ``[Constant]*exp(…)`` becomes ``p[0]*exp(…)`` exactly.

Nothing here fits anything and nothing here knows what a histogram is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "DEFAULT_STAND",
    "FUNCTIONS",
    "SPLINE",
    "STANDS",
    "Function",
    "Stand",
    "cpp_of",
    "formula",
    "offered",
    "shape_of",
    "stand_of",
    "terms_of",
]

#: Whether a shape is a peak to be found on top of something else, or a description of the
#: whole distribution. A peak is seeded, bounded and reported as a peak; a smooth function is
#: a background and is what a side-band study can be read off.
Kind = Literal["peak", "smooth"]


@dataclass(frozen=True)
class Function:
    """One function the explorer offers, as a tile is made of it."""

    #: The plain name a reader is shown above the tile.
    plain: str
    #: ROOT's own name for the shape, as ``TF1``'s formula spells it.
    root: str
    kind: Kind
    #: ROOT's names for its parameters, in ROOT's order: what the result card lists them under
    #: and what the macro sets them by.
    parameters: tuple[str, ...]
    #: ROOT's own ``TFormula`` text for the shape, in ROOT's variables: ``x`` and ``[Name]``.
    #: It is what a macro's rejecting function is written from, so it is data and not a name.
    text: str
    #: What the shape's parameters past its peak start at, where the bins say nothing about
    #: them: a Crystal Ball's tail slope and power are not readable off a histogram, and a fit
    #: of them started at nought is a fit of a shape that is not defined there.
    start: tuple[float, ...] = ()

    @property
    def npar(self) -> int:
        """How many parameters it has, which is what makes one fit cheaper than another."""
        return len(self.parameters)

    def beyond(self) -> tuple[float, ...]:
        """The starts of every parameter past the three a peak is seeded in, ``0`` for none."""
        return self.start + (0.0,) * (self.npar - 3 - len(self.start))


#: Every function, in the order the tile rows read: the peaks first - the four shapes a
#: resonance is read with - and then what a whole distribution is described by alone.
FUNCTIONS: tuple[Function, ...] = (
    Function("Gaussian", "gaus", "peak", ("Constant", "Mean", "Sigma"),
             "[Constant]*exp(-0.5*((x-[Mean])/[Sigma])*((x-[Mean])/[Sigma]))"),
    Function("Landau", "landau", "peak", ("Constant", "MPV", "Sigma"),
             "[Constant]*TMath::Landau(x,[MPV],[Sigma],false)"),
    Function("Crystal Ball", "crystalball", "peak", ("Constant", "Mean", "Sigma", "Alpha", "N"),
             "[Constant]*ROOT::Math::crystalball_function(x,[Alpha],[N],[Sigma],[Mean])",
             start=(1.5, 5.0)),
    # ROOT 6.40.04 numbers this one's parameters instead of naming them: ``TF1("f",
    # "breitwigner")->GetParName`` answers ``p0``, ``p1``, ``p2`` and ``GetExpFormula`` answers
    # ``[p0]*ROOT::Math::breitwigner_pdf(x,[p2],[p1])``, so p0 is the height, p1 the mass and p2
    # the width. The table says what ROOT says, because the card's names are ROOT's.
    Function("Breit-Wigner", "breitwigner", "peak", ("p0", "p1", "p2"),
             "[p0]*ROOT::Math::breitwigner_pdf(x,[p2],[p1])"),
    Function("Exponential", "expo", "smooth", ("Constant", "Slope"),
             "exp([Constant]+[Slope]*x)"),
    Function("Constant", "pol0", "smooth", ("p0",), "([p0])"),
    Function("Line", "pol1", "smooth", ("p0", "p1"), "([p0]+[p1]*x)"),
    Function("Parabola", "pol2", "smooth", ("p0", "p1", "p2"),
             "([p0]+[p1]*x+[p2]*TMath::Sq(x))"),
    Function("Cubic", "pol3", "smooth", ("p0", "p1", "p2", "p3"),
             "([p0]+[p1]*x+[p2]*TMath::Sq(x)+[p3]*TMath::Power(x,3))"),
)  # fmt: skip

#: The spline tile, which is a tile like the rest and is not in :data:`FUNCTIONS`: it is no
#: ``TFormula``. Its parameters are the heights at its knots, and how many of those there are is
#: the reader's answer and not the table's - so the names a tile is made of are here once, and
#: what fits it is :mod:`~xrdroot.gui.bench._splines`, which fits ROOT's own ``TSpline3``.
SPLINE = Function("Spline", "TSpline3", "smooth", (), "")


@dataclass(frozen=True)
class Stand:
    """What a peak stands on: nothing, a line, an exponential or a parabola.

    A peak is never fitted alone when a background is offered, because a resonance in a real
    distribution is always on top of something and a Gaussian asked to describe the background
    as well answers with a width that is the background's and not the peak's.
    """

    #: What the menu says: a line is the default, and "nothing" is a peak fitted on its own.
    plain: str
    #: ROOT's name for the background term, empty for nothing at all.
    root: str


#: The backgrounds a peak may stand on, in the menu's order.
STANDS: tuple[Stand, ...] = (
    Stand("nothing", ""),
    Stand("a line", "pol1"),
    Stand("an exponential", "expo"),
    Stand("a parabola", "pol2"),
)

#: What a peak stands on unless a reader says otherwise: a line, because a peak is usually
#: read where the background under it is falling slowly and a line is what will not run away.
DEFAULT_STAND = "a line"

#: One term of a numbered sum: ``gaus``, or ``gaus(0)`` with the parameter it starts at.
_TERM = re.compile(r"^(?P<name>[A-Za-z][A-Za-z0-9]*)(?:\((?P<at>[0-9]+)\))?$")
#: A parameter of ROOT's formula text, by its own name.
_PARAMETER = re.compile(r"\[([A-Za-z_][A-Za-z0-9_]*)\]")
#: A run of characters in ROOT's formula text that is not part of a name: the only places the
#: variable ``x`` can stand in.
_SPLIT_NAMES = re.compile(r"([A-Za-z_][A-Za-z0-9_:.]*)")


def shape_of(name: object) -> Function | None:
    """The shape ROOT calls ``name``, or ``None`` for one the table does not hold.

    A shape may be handed in as itself - a tile is a shape and a formula - or by either of the
    two names it has, so a caller never has to remember which of them this table keys on.
    """
    if isinstance(name, Function):
        return name
    text = str(name).strip()
    return next(
        (one for one in FUNCTIONS if text in (one.root, one.plain)),
        None,
    )


def stand_of(label: object) -> Stand | None:
    """What a peak stands on, by the menu's words or by ROOT's name for the term."""
    text = str(label).strip()
    if not text or text in ("nothing", "none"):
        return STANDS[0]
    return next((one for one in STANDS if text in (one.root, one.plain)), None)


def offered(stand: object = DEFAULT_STAND) -> tuple[tuple[Function, str], ...]:
    """Every function as the tiles offer it: the shape, and the formula that makes it.

    A peak is offered standing on ``stand``; a smooth function is offered alone, because there
    is nothing for it to stand on.
    """
    return tuple((one, formula(one, stand)) for one in FUNCTIONS)


def formula(peak: object, stand: object = DEFAULT_STAND) -> str:
    """The ROOT formula a tile fits, as ROOT writes it: ``gaus(0)+pol1(3)``.

    The peak is named first and its own parameters come first, so the background's term starts
    at the peak's parameter count - three for a Gaussian, which is why the default reads
    ``gaus(0)+pol1(3)`` and not ``gaus+pol1``. ROOT's unnumbered sum gives both terms the same
    p0..p2 and is therefore no peak on a background at all.
    """
    first = shape_of(peak)
    if first is None:
        return str(peak).strip()
    if first.kind == "smooth":
        return first.root
    about = stand_of(stand)
    if about is None or not about.root:
        return first.root
    return f"{first.root}(0)+{about.root}({first.npar})"


def _terms(text: str) -> list[tuple[str, int]]:
    """A numbered sum of ROOT's terms, split at its top-level ``+``: ``("gaus", 0)``, ….

    Empty when the formula holds anything the table cannot name - a term it does not know, or
    a coefficient in front of one - which is how a typed formula is told from a sum.
    """
    found: list[tuple[str, int]] = []
    for part in _split_sum(str(text).replace(" ", "")):
        matched = _TERM.match(part)
        if matched is None:
            return []
        found.append((matched["name"], int(matched["at"] or 0)))
    return found


def _split_sum(text: str) -> list[str]:
    """``text`` cut at every ``+`` that is not inside brackets."""
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for letter in text:
        depth += letter == "("
        depth -= letter == ")"
        if letter == "+" and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(letter)
    parts.append("".join(current))
    return parts


def terms_of(text: object) -> tuple[tuple[Function, int], ...] | None:
    """The table's shapes a formula is made of, each with the parameter it starts at.

    ``gaus(0)+pol1(3)`` is two shapes, the Gaussian from nought and the line from three, which is
    what says a background may be fitted to the bins alone before the peak is looked for in what
    stands above it. ``None`` for a formula the table cannot read term by term - one a reader
    typed, or a term it does not know - and the fit is then ROOT's own business.
    """
    found = []
    for name, at in _terms("".join(str(text).split())):
        shape = shape_of(name)
        if shape is None:
            return None
        found.append((shape, at))
    return tuple(found) or None


def cpp_of(text: object) -> str | None:
    """ROOT's own formula written as a C++ expression over ``x[0]`` and ``p[i]``, or ``None``.

    The exported macro has to hand ROOT a plain function when a fit is made over several
    regions, because ROOT's fit takes one range and the bins between two side bands have to be
    rejected by hand. Writing that function out needs the shape as code: ROOT's formula text
    already is code - ``TFormula``'s expressions are C++ with ``[Name]`` where a parameter
    goes - so a parameter becomes the slot of the same number and the variable becomes the
    first of the three coordinates a fitted function is called with.

    A term the table does not know is ``None``, and so is a formula whose text still holds a
    parameter of its own: the caller then fits the region bins as a graph instead, which ROOT
    runs the same way and which needs no translation.
    """
    source = "".join(str(text).split())
    pieces = [_renumbered(shape_of(name), at) for name, at in _terms(source)]
    if pieces and all(piece is not None for piece in pieces):
        return " + ".join(str(piece) for piece in pieces)
    return _typed_cpp(source)


def _renumbered(shape: Function | None, at: int) -> str | None:
    """A shape's own formula text as C++, its parameters numbered from where its term starts."""
    if shape is None:
        return None
    order = {name: at + index for index, name in enumerate(shape.parameters)}
    return _substituted(shape.text, order)


def _substituted(text: str, order: dict[str, int]) -> str | None:
    """``text`` with each ``[Name]`` a parameter slot and the variable written as ``x[0]``."""
    if any(name not in order for name in _PARAMETER.findall(text)):
        return None
    named = _PARAMETER.sub(lambda found: f"p[{order[found.group(1)]}]", text)
    return _as_variable(named)


def _typed_cpp(source: str) -> str | None:
    """A formula a reader typed, as C++: ``[i]`` becomes ``p[i]``, ``x`` becomes ``x[0]``.

    ROOT numbers a typed formula's parameters by their first appearance, so the slots are found
    in the order the text holds them - the same order ROOT hands them to the macro's
    ``SetParameter``.
    """
    order: dict[str, int] = {}
    for name in re.findall(r"\[([0-9]+)\]", source):
        order.setdefault(name, int(name))
    if not order:
        return None
    numbered = re.sub(r"\[([0-9]+)\]", lambda found: f"p[{found.group(1)}]", source)
    return _as_variable(numbered)


def _as_variable(text: str) -> str:
    """``text`` with ROOT's variable ``x`` written as the first coordinate ``x[0]``.

    Only a name that is exactly ``x`` is the variable: ``exp`` and ``TMath::Landau`` hold the
    letter and are functions, and a formula that lost them would not compile.
    """
    return _SPLIT_NAMES.sub(
        lambda found: "x[0]" if found.group(1) == "x" else found.group(1), text
    )
