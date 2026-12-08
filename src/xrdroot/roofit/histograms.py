"""``createHistogram``: a dataset, or a function, as a ROOT histogram of one, two or three
variables.

``data.createHistogram("h", x, Binning(20), YVar(y, Binning(10)))`` - or
``data.createHistogram("x,y", Binning(20), Binning(20))`` - fills an
:class:`xrdroot.Histogram` with the events' weights; ``pdf.createHistogram``
fills one with the density normalised over the histogram's variables,
times each bin's volume, as ``RooAbsReal::fillHistogram`` scales it. What
the histogram is handed back as is the kit's: :func:`set_wrapper` installs
the pyroot ``TH1`` that stands for it.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from typing import Any

import numpy as np

from ..hist import Histogram
from .cmdargs import RooCmdArg, commands
from .collections import as_list

__all__ = ["data_histogram", "function_histogram", "set_wrapper"]

#: What a made histogram is handed back as: the pyroot ``TH1`` when the kit has one.
WRAP: list[Callable[[Any], Any]] = [lambda made: made]


def set_wrapper(fn: Callable[[Any], Any]) -> None:
    WRAP[0] = fn


def _binning(var: Any, command: Any) -> np.ndarray[Any, Any]:
    """The edges a ``Binning(...)`` - or the variable's own binning - gives."""
    if command is None:
        return var.getBinning().array()
    first = command.value(0)
    if hasattr(first, "array"):
        return first.array()
    if isinstance(first, str):
        return var.getBinning(first).array()
    low, high = (
        (command.value(1), command.value(2))
        if command.value(2) is not None
        else (var.getMin(), var.getMax())
    )
    return np.linspace(float(low), float(high), int(first) + 1)


def _axes(
    first: Any, args: tuple[Any, ...], kwargs: dict[str, Any], known: Any
) -> list[tuple[Any, Any]]:
    """Each variable and its binning command: ``x, Binning, YVar(y, Binning)``, or ``"x,y"`` and
    bins."""
    options = commands([a for a in args if isinstance(a, RooCmdArg)], kwargs)
    binnings = _binnings(options)
    if isinstance(first, str):
        names = [one for one in first.split(",") if one]
        padded = binnings + [None] * len(names)
        return [(known(name), padded[i]) for i, name in enumerate(names)]
    return [(first, binnings[0] if binnings else None), *_extra_axes(options)]


#: The commands that say how an axis is binned, by the name they carry: a bin count, or a range
#: taken from the data.
BINNINGS = ("Binning", "AutoBinning", "AutoSymBinning")


def _binnings(options: Any) -> list[Any]:
    """The binning commands given, one per axis - ``Binning`` or an automatic range's."""
    for name in BINNINGS:
        found: list[Any] = options.every(name)
        if found:
            return found
    return []


#: The commands whose range is the data's: its bars, and whether they are drawn about the mean.
AUTOMATIC = {"AutoBinning": False, "AutoSymBinning": True}

#: ``AutoBinning``'s margin, from ``RooGlobalFunc.h``: a tenth of the values' extent.
MARGIN = 0.1


def _automatic(values: Any, var: Any, command: Any) -> Any:
    """``RooAbsData::createHistogram``'s swap of ``Auto(Sym)Binning`` for a ``Binning``.

    The bins are those asked for; the range is the values' own extent, widened by
    ``margin`` of it - a tenth unless the command names one - and held within the
    variable's range. Only a histogram of a dataset knows its values, so a command that
    asks for neither range is left as it is.
    """
    if command is None or command.name not in AUTOMATIC:
        return command
    margin = command.value(1, MARGIN)
    low, high = auto_range(values, var, float(margin), AUTOMATIC[command.name])
    return RooCmdArg("Binning", int(command.value(0)), low, high)


def auto_range(
    values: Any, var: Any, margin: float, symmetric: bool
) -> tuple[float, float]:
    """``RooAbsData::getRange``: the values' extent and a margin, symmetric about the mean if
    asked, within the variable's own range."""
    low, high = float(np.min(values)), float(np.max(values))
    if symmetric:
        mean = float(np.mean(values))
        delta = max(high - mean, mean - low) * (1 + margin)
        low, high = mean - delta, mean + delta
    else:
        delta = margin * (high - low)
        low, high = low - delta, high + delta
    return max(low, var.getMin()), min(high, var.getMax())


def _extra_axes(options: Any) -> list[tuple[Any, Any]]:
    """``YVar(y, Binning(...))`` and ``ZVar(z, ...)``: the further variables and their binnings."""
    found = []
    for axis in ("YVar", "ZVar"):
        if axis in options:
            extra = options.get(axis, 1)
            found.append((options.get(axis), extra if isinstance(extra, RooCmdArg) else None))
    return found


def _book(name: str, axes: list[tuple[Any, Any]]) -> Histogram:
    """``RooAbsRealLValue::createHistogram``'s histogram: ``h__x_y``, "Histogram of h__x_y"."""
    edges = [_binning(var, command) for var, command in axes]
    full = name + "_" + "".join("_" + var.GetName() for var, _ in axes)
    made = Histogram.book(full, *[list(e) for e in edges], title=f"Histogram of {full}")
    titles = [_titled(var) for var, _ in axes]
    if len(axes) < 3:
        widths = " x ".join(_width(var, e) for (var, _), e in zip(axes, edges, strict=False))
        titles.append(f"{EVENTS} / ( {widths} )")
    for letter, title in zip("xyz", titles, strict=False):
        made._core[f"f{letter.upper()}axis"]["TNamed"]["fTitle"] = title
    return made


#: ``createHistogram``'s label for the contents' axis, before the bins' widths.
EVENTS = "Events"


def _titled(var: Any) -> str:
    """``getTitle(true)``: the variable's title, and its unit in brackets if it has one."""
    unit = str(var.getUnit() or "")
    return f"{var.GetTitle()} ({unit})" if unit else str(var.GetTitle())


def _width(var: Any, edges: Any) -> str:
    """One bin's average width, as ``%g`` writes it, and the variable's unit."""
    unit = str(var.getUnit() or "")
    width = f"{(float(edges[-1]) - float(edges[0])) / (len(edges) - 1):g}"
    return f"{width} {unit}" if unit else width


def _grid(edges: list[Any]) -> tuple[Any, Any]:
    """Every bin's centre, the first variable slowest, and every bin's volume."""
    centres = [0.5 * (e[1:] + e[:-1]) for e in edges]
    grid = np.array(list(itertools.product(*centres)))
    volumes = np.prod(np.array(list(itertools.product(*[np.diff(e) for e in edges]))), axis=1)
    return grid, volumes


def _named_first(first: Any, args: tuple[Any, ...]) -> tuple[Any, Any, tuple[Any, ...]]:
    """The histogram's own name, if the call gave one, its first variable and the rest.

    ``createHistogram("x,y", x, ...)`` is the overload that takes a name and
    then a variable - ROOT's ``x,y__x_y`` - where ``createHistogram("x")`` and
    ``createHistogram("x,y")`` are the one that takes the variables' names and
    leaves the histogram's name to the data - ROOT's ``ds__x``.
    """
    if isinstance(first, str) and args and hasattr(args[0], "getMin"):
        return first, args[0], args[1:]
    return None, first, args


def data_histogram(data: Any, first: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
    """``RooAbsData::createHistogram``."""
    name, first, args = _named_first(first, args)
    axes = _axes(first, tuple(a for a in args if not isinstance(a, str)), kwargs, data.variable)
    options = commands([a for a in args if isinstance(a, RooCmdArg)], kwargs)
    keep = data.mask(options.get("Cut"), options.get("CutRange"))
    axes = [
        (var, _automatic(data.column(var.GetName())[keep], var, command)) for var, command in axes
    ]
    made = _book(name or data.GetName(), axes)
    made._ensure_sumw2()  # RooAbsData::fillHistogram keeps the squares of the weights
    columns = [data.column(var.GetName())[keep] for var, _ in axes]
    made.fill(*columns, weight=data.weights()[keep])
    return WRAP[0](made)


def _by_names(func: Any, names: str, counts: tuple[Any, ...]) -> tuple[str, Any, tuple[Any, ...]]:
    """``createHistogram("x,y", nx, ny)``: the function's name, ``x``, and ``Binning(nx)``,
    ``YVar(y, Binning(ny))`` - ROOT's own translation."""
    variables = [func.variable(one) for one in re.split("[,:]", names) if one]
    bins = [int(one) for one in counts if one is not None] + [0, 0, 0]
    made: list[Any] = [RooCmdArg("Binning", bins[0])] if bins[0] > 0 else []
    for axis, var, count in zip(("YVar", "ZVar"), variables[1:], bins[1:], strict=False):
        made.append(RooCmdArg(axis, var, *([RooCmdArg("Binning", count)] if count > 0 else [])))
    return func.GetName(), variables[0], tuple(made)


def function_histogram(
    func: Any, name: str, first: Any, args: tuple[Any, ...], kwargs: dict[str, Any]
) -> Any:
    """``RooAbsReal::createHistogram``: the function at each bin's centre - a density normalised -
    times the bin's volume, unless ``Scaling(false)`` asks for the values alone."""
    if not hasattr(first, "GetName"):  # createHistogram("x,y", 50, 50): names and bin counts
        name, first, args = _by_names(func, str(name), (first, *args))
    axes = _axes(first, args, kwargs, func.variable)
    made = _book(str(name), axes)
    edges = [_binning(var, command) for var, command in axes]
    grid, volumes = _grid(edges)
    ctx = {var.GetName(): grid[:, i] for i, (var, _) in enumerate(axes)}
    nset = frozenset(ctx)
    values = _values(func, ctx, nset, volumes if _scaling(args, kwargs) else 1.0)
    made.fill(*[grid[:, i] for i in range(len(axes))], weight=values)
    return WRAP[0](made)


def _normalised_parts(func: Any, nset: frozenset[str]) -> list[tuple[Any, frozenset[str]]]:
    """What is normalised: a product of independent factors factor by factor, else the whole."""
    if hasattr(func, "factor_nset") and not func._conditional:
        return [(one, func.factor_nset(one, nset)) for one in func.pdfs]
    return [(func, nset)]


def _scaling(args: tuple[Any, ...], kwargs: dict[str, Any]) -> bool:
    """``Scaling(bool)``: whether each bin's value is times its volume - by default, it is."""
    options = commands([a for a in args if isinstance(a, RooCmdArg)], kwargs)
    return bool(options.get("Scaling", 0, True))


def _values(func: Any, ctx: dict[str, Any], nset: frozenset[str], volumes: Any) -> Any:
    """Each bin's content: the function's value - a density's normalised over the histogram's
    variables - times ``volumes``, each bin's (``fillHistogram``'s scaling) or one."""
    bins = len(next(iter(ctx.values())))
    if not hasattr(func, "canBeExtended"):
        values = np.asarray(func.compute(ctx), dtype=np.float64)
        return np.broadcast_to(values, (bins,)) * volumes
    from .integration import announce

    for part, own in _normalised_parts(func, nset):  # the projection's normalisation
        announce(part, own)
    values = np.asarray(func.value(ctx, nset), dtype=np.float64)
    return np.broadcast_to(values, (bins,)) * volumes


def names_of(items: Any) -> list[str]:
    return [one.GetName() for one in as_list(items)]
