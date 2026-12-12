"""The methods by UNU.RAN's names: which engine makes the numbers of which distribution."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ... import unuran as engines
from ...errors import UnsupportedFeatureError
from ...unuran import SetupError
from .distributions import (
    TUnuranContDist,
    TUnuranDiscrDist,
    TUnuranEmpDist,
    TUnuranMultiContDist,
)
from .strings import Described, Method

__all__ = ["continuous", "discrete", "empirical", "multivariate", "standard"]

Uniform = Callable[[], float]
Engine = Callable[[], Any]

#: UNU.RAN's methods that are not here, each of which makes the numbers of a distribution that
#: one that is here makes too.
ELSEWHERE = frozenset((
    "ars cstd dext dsrou dss dsti gibbs itdr mcorr mixt mvstd mvtdr norta ssr pinv srou tabl "
    "unif utdr").split())  # fmt: skip

#: The settings that choose between ways to the same numbers, or how they are checked: there
#: is nothing for them to change.
ALIKE = frozenset((
    "usedars usecenter usemode variant_gw variant_ps variant_ia verify pedantic "
    "variant_coordinate variant_random_direction adaptiveline boundingrectangle "
    "use_adaptiveline use_boundingrectangle adaptiverectangle use_adaptiverectangle "
    "squeeze tablesize guidefactor urnfactor order u_resolution x_resolution").split())  # fmt: skip

#: Each method's settings that do change something, by what the engine calls them.
SETTINGS: dict[str, dict[str, tuple[str, Any]]] = {
    "tdr": {"c": ("c", float), "max_sqhratio": ("ratio", float), "max_intervals": ("most", int)},
    "arou": {"max_sqhratio": ("ratio", float), "max_segments": ("most", int)},
    "hitro": {"thinning": ("thinning", int), "burnin": ("burnin", int)},
    "empk": {"smoothing": ("smoothing", float), "varcor": ("corrected", lambda on: on != "off")},
}


def _settings(method: Method) -> dict[str, Any]:
    """A method's settings as the engine's arguments."""
    known, given = SETTINGS.get(method.name, {}), {}
    for key, value in method.settings.items():
        if key in known:
            name, read = known[key]
            given[name] = _read(read, key, value)
        elif key not in ALIKE:
            raise UnsupportedFeatureError(
                f"UNU.RAN's setting {key!r} of the method {method.name!r} is not one that xrdroot "
                f"has; leave it out, or use one of {', '.join(sorted(known)) or 'none'}."
            )
    return given


def _read(read: Any, key: str, value: str) -> Any:
    try:
        return read(value)
    except ValueError:
        raise SetupError(f"invalid data '{value}' for parameter '{key}'") from None


def _refused(method: Method, kind: str, here: str) -> Exception:
    """Why there is no such method: it is one of UNU.RAN's that is not here, or none at all."""
    if method.name in ELSEWHERE:
        return UnsupportedFeatureError(
            f"UNU.RAN's method {method.name!r} is not one that xrdroot has for a {kind} "
            f"distribution; use one of {here}, which make numbers of the same distribution."
        )
    return SetupError(f"invalid method '{method.name}' for a {kind} distribution")


def continuous(dist: TUnuranContDist, method: Method, uniform: Uniform) -> Engine:
    """The generator of a distribution of one variable: by ``tdr`` where ``auto`` chooses."""
    name = "tdr" if method.name == "auto" else method.name
    settings, domain = _settings(method._replace(name=name)), dist._span()
    if name in ("hinv", "ninv"):
        if not dist.HasCdf():
            raise SetupError("incomplete distribution object, entry missing: CDF")
        return engines.Inverse(dist.Cdf, uniform, domain=domain)
    if name not in ("tdr", "arou", "nrou"):
        raise _refused(method, "continuous", "tdr, arou, nrou, hinv and ninv")
    if dist._pdf is None:
        raise SetupError("incomplete distribution object, entry missing: PDF")
    if name == "nrou":
        return _nrou(dist._density, uniform, domain, dist._center())
    engine = engines.Tangents if name == "tdr" else engines.Polygon
    return engine(dist._density, uniform, domain=domain, center=dist._center(),
                  slope=dist._slope(), **settings)  # fmt: skip


def _nrou(
    density: Callable[[float], float], uniform: Uniform, domain: tuple[float, float], center: float
) -> Engine:
    """The rectangle of one variable, which gives a number and not a point of one."""
    made = engines.Rectangle(lambda x: density(x[0]), uniform, domain=[domain], center=[center])
    return lambda: made()[0]


def multivariate(dist: TUnuranMultiContDist, method: Method, uniform: Uniform) -> Engine:
    """The generator of a distribution of several variables."""
    if method.name not in ("vnrou", "hitro"):
        raise _refused(method, "multivariate", "vnrou and hitro")
    engine: Any = engines.Rectangle if method.name == "vnrou" else engines.HitAndRun
    made: Engine = engine(dist._density(), uniform, domain=dist._span(), center=dist._center(),
                          **_settings(method))  # fmt: skip
    return made


def discrete(dist: TUnuranDiscrDist, method: Method, uniform: Uniform) -> Engine:
    """The generator of a distribution of integers: ``auto`` is a guide table where there is a
    vector of the probabilities, and ``dari`` where there is a function."""
    chosen = "dgt" if dist.ProbVec() else "dari"
    name = chosen if method.name == "auto" else method.name
    _settings(method._replace(name=name))
    if name == "dari":
        return _dari(dist, uniform)
    if name not in ("dau", "dgt"):
        raise _refused(method, "discrete", "dgt, dau and dari")
    first, last = dist._span()
    if math.isinf(last):
        raise SetupError("incomplete distribution object, entry missing: PV")
    values = dist.ProbVec() or [dist.Pmf(i) for i in range(first, int(last) + 1)]
    return _table(name)(values, uniform, first)


def _dari(dist: TUnuranDiscrDist, uniform: Uniform) -> Engine:
    """A hat over a function of the integers, round its mode, which is looked for if need be."""
    if dist.ProbVec():
        raise SetupError("incomplete distribution object, entry missing: PMF")
    span = dist._span()
    mode = dist.Mode() if dist.HasMode() else _highest(dist.Pmf, *span)
    return engines.RejectionInversion(dist.Pmf, uniform, mode, span, dist.ProbSum() or 1.0)


def _table(name: str) -> type[engines.AliasTable] | type[engines.GuideTable]:
    return engines.AliasTable if name == "dau" else engines.GuideTable


def _highest(mass: Callable[[int], float], first: int, last: float) -> int:
    """The mode of a probability function that rises to it and then falls: out from the first
    integer in steps that double, and back in ones that halve."""
    at, step = first, 1
    while at + step <= last and mass(at + step) >= mass(at) and step < 2**40:
        at, step = at + step, 2 * step
    while step:
        near = [k for k in (at - step, at + step) if first <= k <= last]
        best = max(near, key=mass, default=at)
        if mass(best) > mass(at):
            at = best
        else:
            step //= 2
    return at


def empirical(dist: TUnuranEmpDist, method: Method, uniform: Uniform) -> Engine:
    """The generator of what a sample is distributed as, by the way the sample is held."""
    if dist.IsBinned():
        if dist.NDim() > 1:
            raise SetupError("invalid distribution object")
        return engines.Binned(dist.Data(), *dist._bins, uniform)
    if dist.NDim() > 1:
        return engines.SmoothedRows(dist._rows(), uniform)
    if method.name == "empl":
        return engines.Interpolated(dist.Data(), uniform)
    if method.name != "empk":
        raise _refused(method, "empirical", "empk and empl")
    return engines.Smoothed(dist.Data(), uniform, **_settings(method))


def standard(dist: Described, method: Method, uniform: Uniform) -> Engine:
    """The generator of one of the distributions that have a name."""
    low, high = dist.domain
    if not dist.discrete:
        made = TUnuranContDist(dist.density)
        made.SetDomain(low, high)
        made.SetMode(dist.mode)
        return continuous(made, method, uniform)
    first, values = engines.probabilities(dist.density, int(dist.mode), (int(low), high))
    if method.name in ("dau", "dgt", "dstd", "auto"):
        return _table(method.name)(values, uniform, first)
    counted = TUnuranDiscrDist(dist.density)
    counted.SetDomain(first, first + len(values) - 1)
    counted.SetMode(int(dist.mode))
    return discrete(counted, method, uniform)
