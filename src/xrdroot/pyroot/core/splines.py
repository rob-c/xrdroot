"""``TSpline3`` and ``TSpline5``: ROOT's splines, and the C function ``SaveAs`` writes of them.

ROOT interpolates a table of knots with a polynomial on each interval, choosing the coefficients
so that neighbouring polynomials agree in value and in as many derivatives as the order leaves
room for - three for a cubic, five for a quintic. What the classes here add to
:mod:`xrdroot.spline` is ROOT's face: its constructors, the knots a graph, a histogram or a
function gives, ``GetCoeff`` into the cells a macro passes, and ``Draw``, which puts the curve on
a canvas as ROOT's ``Paint`` does. The arithmetic is that module's, so that the spline the
workbench fits through its knots is the same spline a macro builds.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...spline import CUBIC, QUINTIC, Spline, evenly_spread, save_text
from .graphs import TGraph
from .hists import TH1
from .hooks import draw_hook
from .objects import ATTRIBUTES, TAttFill, TAttLine, TAttMarker, TNamed, attribute_home
from .refs import store
from .wrapping import register_members

__all__ = ["TSpline3", "TSpline5"]

#: ``fNpx``: the points ``Draw`` puts between the knots.
_NPX = 100

#: The members a file keeps a knot's numbers in, in the order of its coefficients.
_KNOT_MEMBERS = ("fX", "fY", "fB", "fC", "fD", "fE", "fF")


def _copied(source: Any, target: Any, group: str) -> None:
    """Hand ``target`` the attribute group ``group`` of ``source``, as ROOT's ``Paint`` does.

    A mixin grows its ``CopyTAttLine`` and ``CopyTAttMarker`` when the module is imported, which
    a type checker cannot see, so the members are copied through the function that does it.
    """
    attribute_home(target, group).update(attribute_home(source, group))


def _is_source(value: Any) -> bool:
    """Whether ROOT would read this argument as the knots rather than as a title."""
    return isinstance(value, (TGraph, TH1))


class TSpline(TNamed, TAttLine, TAttFill, TAttMarker):
    """ROOT's spline: a table of knots, what it evaluates to and the C function it writes.

    It carries ROOT's line and marker attributes too, because ``TSpline`` inherits ``TAttLine``
    and ``TAttMarker`` and its ``Paint`` hands them to the graph it builds: that is how a spline
    drawn over a histogram tells its curve from the histogram's, and its knots from the curve.
    """

    #: The order of the polynomial between two knots: three for a cubic, five for a quintic.
    ORDER = CUBIC

    #: What ROOT names every spline of the class, whatever its title.
    NAME = "Spline3"

    def __init__(self, title: Any = "", *given: Any) -> None:
        """ROOT's constructor arguments, whichever of its constructors they are.

        ``(title, xmin, xmax, y, n, opt, ...)`` spreads ``n`` knots evenly over a range and
        ``(title, x, y, n, opt, ...)`` takes the abscissa of every knot; either may carry a
        ``TF1`` in place of the values. ``(title, graph)`` makes a knot of every one of its points
        and ``(histogram,)`` one of every bin's centre. The numbers after ``opt`` are what a
        ``b1``/``b2`` or ``e1``/``e2`` option prescribes at an end: two of them for a cubic, four
        for a quintic, in the order ROOT's own constructors take them.
        """
        self._named("" if _is_source(title) else str(title))
        self._spline = _made(self.ORDER, title, given)

    def _named(self, title: str) -> None:
        """What every spline starts with besides its knots: ROOT's name, and no fill."""
        TNamed.__init__(self, self.NAME, title)
        attribute_home(self, "TAttFill").update(fFillColor=0, fFillStyle=1)
        self._npx = _NPX

    @property
    def classname(self) -> str:
        """The class a file holding one names."""
        return f"TSpline{self.ORDER}"

    @property
    def members(self) -> dict[str, Any]:
        """What a file keeps of it: the knots with their coefficients, and the ends' conditions.

        ``fHistogram`` and ``fGraph`` are what ROOT's ``Paint`` made, and a spline that was
        drawn here made none.
        """
        spline = self._spline
        groups = (attribute_home(self, name) for name in ("TAttLine", "TAttFill", "TAttMarker"))
        flat = {member: value for group in groups for member, value in group.items()}
        begin, end = spline.conditions
        first, last = spline.ends
        return {
            **flat, "fName": self.GetName(), "fTitle": self.GetTitle(),
            "fDelta": spline.GetDelta(), "fXmin": spline.GetXmin(), "fXmax": spline.GetXmax(),
            "fNp": spline.GetNp(), "fKstep": spline.kstep, "fNpx": self._npx,
            "fPoly": [dict(zip(_KNOT_MEMBERS, spline.coefficients(i), strict=False))
                      for i in range(spline.GetNp())],
            "fValBeg": first, "fValEnd": last, "fBegCond": begin, "fEndCond": end,
        }  # fmt: skip

    @classmethod
    def read(cls, members: Any) -> Any:
        """The spline a file's record of one describes, its coefficients as they were."""
        base = members["TSpline"]
        made = cls.__new__(cls)
        made._named(str(base["TNamed"]["fTitle"]))
        made.SetName(str(base["TNamed"]["fName"]))
        for group in ("TAttLine", "TAttFill", "TAttMarker"):
            attribute_home(made, group).update({name: base[group][name]
                                                for name in ATTRIBUTES[group]})  # fmt: skip
        made._npx = int(base["fNpx"])
        flat = [{**knot["TSplinePoly"], **knot} for knot in members["fPoly"]]
        rows = [[float(knot[name]) for name in _KNOT_MEMBERS[: cls.ORDER + 2]] for knot in flat]
        made._spline = Spline.restored(
            cls.ORDER, rows, (base["fXmin"], base["fXmax"]),
            kstep=base["fKstep"], delta=base["fDelta"],
            conditions=(members.get("fBegCond", 0), members.get("fEndCond", 0)),
            ends=(members.get("fValBeg", 0.0), members.get("fValEnd", 0.0)),
        )  # fmt: skip
        return made

    def GetNp(self) -> int:
        """How many knots the spline has, the ones a boundary option added included."""
        return self._spline.GetNp()

    def GetDelta(self) -> float:
        """The distance between evenly spread knots, ``-1`` for a table of abscissas."""
        return self._spline.GetDelta()

    def GetXmin(self) -> float:
        """The first knot's abscissa."""
        return self._spline.GetXmin()

    def GetXmax(self) -> float:
        """The last knot's abscissa."""
        return self._spline.GetXmax()

    def GetNpx(self) -> int:
        """How many points ``Draw`` puts between the knots."""
        return int(self._npx)

    def SetNpx(self, n: int) -> None:
        """Set how many points ``Draw`` puts between the knots."""
        self._npx = int(n)

    def FindX(self, x: float) -> int:
        """``FindX``: the knot whose polynomial ``x`` falls in, or the end one outside the
        knots, which extrapolates that polynomial and may be badly wrong."""
        return self._spline.FindX(float(x))

    def Eval(self, x: Any) -> float:
        """The spline's value at ``x``, from the polynomial of the knot it falls in."""
        return self._spline.Eval(x)

    def Derivative(self, x: Any) -> float:
        """The spline's first derivative at ``x``."""
        return self._spline.Derivative(x)

    def GetKnot(self, i: int, x: Any = None, y: Any = None) -> None:
        """``GetKnot(i, x, y)``: into ``x`` and ``y``."""
        knot = self._spline.knot(i)
        store(x, knot.x)
        store(y, knot.y)

    def _given_coefficients(self, i: int, cells: Any) -> None:
        """Put knot ``i``'s coefficients into the cells ROOT's ``GetCoeff`` takes."""
        for target, value in zip(cells, self._spline.coefficients(i), strict=False):
            store(target, value)

    def SetPoint(self, i: int, x: float, y: float) -> None:
        """``SetPoint``: move knot ``i``, leaving the coefficients where ROOT leaves them."""
        if not 0 <= i < self._spline.np:
            return
        knot = self._spline.knot(i)
        knot.x = float(x)
        knot.y = float(y)

    def _set_coefficients(self, i: int, coefficients: Any) -> None:
        """``SetPointCoeff``: the coefficients of knot ``i``, set as they stand."""
        if not 0 <= i < self._spline.np:
            return
        knot = self._spline.knot(i)
        for name, value in zip(("b", "c", "d", "e", "f"), coefficients, strict=False):
            setattr(knot, name, float(value))

    def SaveAs(self, filename: str = "", option: Any = "") -> None:
        """Write the spline as a C function of ``x`` that needs no ROOT, as ``SaveAs`` does.

        The function's name is the file's up to its first dot, as ROOT takes it, so a macro can
        read the file back, append the name and run it.
        """
        Path(filename).write_text(save_text(self._spline, str(filename)), encoding="ascii")

    def Draw(self, option: str = "") -> None:
        """``TSpline::Draw``: the curve on the current pad, and with ``P`` a marker at each knot.

        ROOT paints a temporary ``TH1F`` of its sampled values and, for ``P``, a ``TGraph`` of the
        knots over it. Both are graphs here, which a pad already knows how to paint, so the curve
        is the line ROOT's histogram draws and the knots are the markers its ``P`` asks for.
        ``C`` smooths that line and ``SAME`` leaves what is on the pad; any other letter is
        ignored, since ROOT documents only these four for a spline.
        """
        text = str(option)
        lower = text.lower()
        curve = "C" if "c" in lower else "L"
        draw_hook(self._sampled(), curve + "SAME" if "same" in lower else "A" + curve)
        if "p" in lower:
            draw_hook(self._knots(), "PSAME")

    def _sampled(self) -> Any:
        """The spline at the centre of each of ``fNpx`` bins, as ROOT's ``Paint`` samples it."""
        count = max(int(self._npx), 1)
        spline = self._spline
        span = (spline.GetXmax() - spline.GetXmin()) / count
        xs = np.array([spline.GetXmin() + (i + 0.5) * span for i in range(count)])
        curve = TGraph(count, xs, spline.values(xs))
        _copied(self, curve, "TAttLine")
        return curve

    def _knots(self) -> Any:
        """A graph of the knots, which is the ``TGraph`` ROOT's ``P`` option marks."""
        knots = self._spline.knots
        marks = TGraph(len(knots), np.array([knot.x for knot in knots]),
                      np.array([knot.y for knot in knots]))  # fmt: skip
        _copied(self, marks, "TAttMarker")
        return marks


class TSpline3(TSpline):
    """ROOT's cubic spline: ``Eval``, ``Derivative``, ``GetCoeff`` and ``SaveAs``."""

    ORDER = CUBIC

    def GetCoeff(self, i: int, x: Any = None, y: Any = None, b: Any = None, c: Any = None,
                 d: Any = None) -> None:  # fmt: skip
        """``GetCoeff(i, x, y, b, c, d)``: the coefficients of knot ``i``, into each."""
        self._given_coefficients(i, (x, y, b, c, d))

    def SetPointCoeff(self, i: int, b: float, c: float, d: float) -> None:
        """``SetPointCoeff(i, b, c, d)``: the three coefficients of knot ``i``, set as given."""
        self._set_coefficients(i, (b, c, d))


class TSpline5(TSpline):
    """ROOT's quintic spline: ``Eval``, ``Derivative``, ``GetCoeff`` and ``SaveAs``."""

    ORDER = QUINTIC
    NAME = "Spline5"

    def GetCoeff(self, i: int, x: Any = None, y: Any = None, b: Any = None, c: Any = None,
                 d: Any = None, e: Any = None, f: Any = None) -> None:  # fmt: skip
        """``GetCoeff(i, x, y, b, c, d, e, f)``: the coefficients of knot ``i``, into each."""
        self._given_coefficients(i, (x, y, b, c, d, e, f))

    def SetPointCoeff(self, i: int, b: float, c: float, d: float, e: float, f: float) -> None:
        """``SetPointCoeff(i, b, c, d, e, f)``: the five coefficients of knot ``i``."""
        self._set_coefficients(i, (b, c, d, e, f))


def _made(order: int, title: Any, given: tuple[Any, ...]) -> Spline:
    """The spline ROOT's constructor arguments describe, whichever of them were given."""
    if _is_source(title):  # ROOT's (histogram) and (graph) constructors take no title
        return _from_source(order, title, given)
    if not given:
        raise UnsupportedFeatureError(
            "A spline is built from knots, and ROOT's empty constructor - the one a macro fills "
            "with SetPoint and SetPointCoeff afterwards - is not supported: give the abscissas "
            "and the values of the knots to the constructor."
        )
    if _is_source(given[0]):
        return _from_source(order, given[0], given[1:])
    return _from_arguments(order, given)


def _from_source(order: int, source: Any, given: tuple[Any, ...]) -> Spline:
    """``(graph)`` or ``(histogram)``: a knot at every point, or at every bin's centre."""
    option, ends = _prescribed(given)
    if isinstance(source, TH1):
        axis = source.GetXaxis()
        count = int(source.GetNbinsX())
        xs = [axis.GetBinCenter(i + 1) for i in range(count)]
        ys = [source.GetBinContent(i + 1) for i in range(count)]
    else:
        xs, ys = np.asarray(source.GetX(), float), np.asarray(source.GetY(), float)
    return Spline(order, xs, ys, option, ends)


def _from_arguments(order: int, given: tuple[Any, ...]) -> Spline:
    """``(xmin, xmax, y, n, ...)`` with evenly spread knots, or ``(x, y, n, ...)`` with a table."""
    even = len(given) >= 4 and np.ndim(given[0]) == 0 and np.ndim(given[1]) == 0
    if even:
        xmin, xmax, values, count = given[:4]
        xs, delta = evenly_spread(float(xmin), float(xmax), int(count))
        option, ends = _prescribed(given[4:])
        return Spline(order, xs, _valuations(values, xs), option, ends, kstep=True, delta=delta)
    xs, values, count = given[:3]
    abscissas = np.asarray(xs, float).ravel()[: int(count)]
    option, ends = _prescribed(given[3:])
    return Spline(order, abscissas, _valuations(values, abscissas), option, ends)


def _valuations(values: Any, xs: Any) -> list[float]:
    """The value at every knot: the array ROOT was given, or the function ROOT evaluates."""
    if values is None:
        raise UnsupportedFeatureError(
            "A spline's knots need values, and a null TF1 leaves ROOT with a table of zeros for "
            "SetPoint to fill afterwards, which is not supported: give the values themselves, or "
            "a function whose Eval answers them."
        )
    if hasattr(values, "Eval"):  # a TF1, which ROOT evaluates at every knot's abscissa
        return [float(values.Eval(float(x))) for x in xs]
    return [float(y) for y in list(np.asarray(values, float).ravel())[: len(xs)]]


def _prescribed(rest: tuple[Any, ...]) -> tuple[Any, list[float]]:
    """ROOT's ``opt`` and the numbers after it: the derivatives an option prescribes."""
    return (rest[0] if rest else None), [float(value) for value in rest[1:]]


register_members("TSpline3", TSpline3.read)
register_members("TSpline5", TSpline5.read)
