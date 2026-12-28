"""``ROOT::Math::Random<Engine>``: the MathCore generator front over an engine.

ROOT's ``Math/Random.h`` wraps an engine in the same distributions ``TRandom`` offers,
plus ``operator()`` as the next uniform draw. The engines named by the math tests are
those :mod:`xrdroot.random` already carries; the front keeps their seeds and delegates
every draw to them, so a macro's sequence is the engine's own.
"""

from __future__ import annotations

import math
from typing import Any

from ... import random as xrandom
from ...errors import UnsupportedFeatureError
from .randoms import TRandom

__all__ = ["Random"]

#: The engine spellings ``ROOT::Math::Random`` is asked for, by the kind xrdroot runs.
_ENGINES: dict[str, str] = {
    "MersenneTwisterEngine": "MersenneTwisterEngine",
    "MixMaxEngine240": "MixMax240",
    "MixMaxEngine<240,0>": "MixMax240",
    "MixMaxEngine256": "MixMax256",
    "MixMaxEngine<256,0>": "MixMax256",
    "MixMaxEngine<256,2>": "MixMax256_2",
    "MixMaxEngine<17,0>": "MixMax17",
    "MixMaxEngine<17,1>": "MixMax17_1",
    "MixMaxEngine<17,2>": "MixMax17_2",
    "MixMaxEngine<256,4>": "MixMax256_4",
    "GSLRngMT": "GSLRngMT",
}


def _spelling(engine: Any) -> str:
    """The engine name a translation spells, less its namespaces and blanks."""
    text = str(engine).replace("std::", "").replace("ROOT::Math::", "")
    return "".join(text.split())


class Random:
    """``ROOT::Math::Random<Engine>``: ``Random["Engine"]`` names the concrete one."""

    def __init__(self, seed: int | None = None) -> None:
        raise UnsupportedFeatureError(
            "ROOT::Math::Random is a template; name its engine, for example "
            'ROOT.Math.Random["MersenneTwisterEngine"]()'
        )

    def __class_getitem__(cls, engine: Any) -> type[_EngineRandom]:
        kind = _ENGINES.get(_spelling(engine))
        if kind is None:
            raise UnsupportedFeatureError(
                f"ROOT::Math::Random<{engine}> has an engine xrdroot does not have: "
                f"{', '.join(sorted(_ENGINES))} are the ones there are"
            )
        return _made(kind)


class _EngineRandom(Random, TRandom):
    """One engine behind ``ROOT::Math::Random``'s distributions."""

    KIND = ""

    def __init__(self, seed: int | None = None) -> None:
        kind = self.KIND
        if kind in ("MersenneTwisterEngine", "GSLRngMT"):
            engine: Any = xrandom.TRandom3(4357 if seed is None else int(seed))
        else:
            engine = xrandom.EngineRandom(kind, 1 if seed is None else int(seed))
        TRandom.__init__(self, engine=engine)

    def __call__(self) -> float:
        """``operator()``: the next uniform draw in ``(0, 1]``."""
        return float(self.Rndm())

    def LogNormal(self, zeta: float, sigma: float) -> float:
        """``LogNormal(zeta, sigma)``: ``exp(Gaus(zeta, sigma))``."""
        return math.exp(self.Gaus(float(zeta), float(sigma)))


#: One concrete ``Random`` class for each engine kind already asked for.
_MADE: dict[str, type[_EngineRandom]] = {}


def _made(kind: str) -> type[_EngineRandom]:
    """The concrete class for ``kind``, made once."""
    found = _MADE.get(kind)
    if found is None:
        found = type(
            f"Random_{kind}",
            (_EngineRandom,),
            {"KIND": kind, "__module__": __name__},
        )
        _MADE[kind] = found
    return found
