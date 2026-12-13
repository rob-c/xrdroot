"""What ``TUnuran::GetInfo`` says of a generator, as UNU.RAN lays it out."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ... import unuran as engines
from .distributions import TUnuranDiscrDist, TUnuranEmpDist, TUnuranMultiContDist
from .strings import Described

__all__ = ["information"]


#: The methods' names in full, by the names their generators' identifiers begin with.
TITLES = {
    "TDR": "TDR (Transformed Density Rejection)",
    "AROU": "AROU (Automatic Ratio-Of-Uniforms)",
    "NROU": "NROU (Naive Ratio-Of-Uniforms)",
    "HINV": "HINV (Hermite approximation of INVerse CDF)",
    "NINV": "NINV (Numerical INVersion)",
    "VNROU": "VNROU (Naive Ratio-Of-Uniforms)",
    "HITRO": "HITRO (HIT-and-run sampler with Ratio-Of-uniforms [MCMC])",
    "DGT": "DGT (Guide Table)",
    "DAU": "DAU (Alias-Urn)",
    "DARI": "DARI (Discrete Automatic Rejection Inversion)",
    "DSTD": "DSTD (special generator for Discrete STandarD distribution)",
    "EMPK": "EMPK (EMPirical distribution with Kernel smoothing)",
    "VEMPK": "VEMPK (EMPirical distribution with Kernel smoothing)",
    "EMPL": "EMPL (EMPirical distribution with Linear interpolation)",
    "HIST": "HIST (HISTogram of empirical distribution)",
}


def information(identifier: str, dist: Any, engine: Callable[[], Any]) -> str:
    """The generator's identifier, its distribution, its method and how well that does."""
    name, kind = _named(dist)
    lines = [
        f"generator ID: {identifier}", "", "distribution:", f"   name      = {name}",
        f"   type      = {kind}", "", f"method: {TITLES[identifier.partition('.')[0]]}",
    ]  # fmt: skip
    performance = _performance(engine)
    if performance:
        lines += ["", "performance characteristics:", *performance]
    return "\n".join([*lines, ""])


def _named(dist: Any) -> tuple[str, str]:
    """A distribution's name and its type, in UNU.RAN's words."""
    if isinstance(dist, Described):
        kind = "discrete" if dist.discrete else "continuous"
        return f"{dist.name}  [UNU.RAN standard distribution]", f"{kind} univariate distribution"
    if isinstance(dist, TUnuranEmpDist):
        many = "multivariate" if dist.NDim() > 1 else "univariate"
        return "(empirical)", f"continuous empirical {many} distribution"
    if isinstance(dist, TUnuranDiscrDist):
        return "unknown", "discrete univariate distribution"
    many = "multivariate" if isinstance(dist, TUnuranMultiContDist) else "univariate"
    return "unknown", f"continuous {many} distribution"


def _performance(engine: Any) -> list[str]:
    """What an engine knows of itself: areas and parts, its rectangle, or its window."""
    if isinstance(engine, (engines.Tangents, engines.Polygon)):
        parts = (f"intervals = {engine.intervals}" if isinstance(engine, engines.Tangents)
                 else f"segments = {engine.segments}")  # fmt: skip
        return [f"   area(hat) = {engine.area:g}",
                f"   rejection constant <= {engine.area / engine.squeeze:g}",
                f"   area ratio squeeze/hat = {engine.squeeze / engine.area:g}",
                f"   # {parts}"]  # fmt: skip
    if isinstance(engine, (engines.Rectangle, engines.HitAndRun)):
        sides = "x".join(f"({low:g},{high:g})" for low, high in engine.sides)
        return [f"   bounding rectangle = {sides} x (0,{engine.top:g})"]
    if isinstance(engine, (engines.Smoothed, engines.SmoothedRows)):
        return [f"   window width = {engine.window:g}"]
    return []
