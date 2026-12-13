"""``TRandomGen<Engine>``, and the names ROOT gives the ones it builds.

``TRandomMixMax`` and its kin are typedefs of ``TRandomGen``, so ``ClassName()`` answers with
the template, spelt out as ROOT's dictionary spells it. A script names the engine by its C++
name, ``ROOT.TRandomGen["ROOT::Math::MixMaxEngine<256,0>"]``, which is what a macro's
``TRandomGen<ROOT::Math::MixMaxEngine<256,0>>`` becomes too.
"""

from __future__ import annotations

from typing import Any

from ... import random as xrandom
from ...errors import UnsupportedFeatureError
from .randoms import TRandom

__all__ = [
    "TRandomGen",
    "TRandomMixMax",
    "TRandomMixMax17",
    "TRandomMixMax256",
    "TRandomMT64",
    "TRandomRanlux48",
]

#: What ROOT's dictionary calls the standard library's two generators, typedefs undone.
_MT64 = (
    "mersenne_twister_engine<ULong64_t,64,312,156,31,13043109905998158313ull,29,"
    "6148914691236517205,17,8202884508482404352,37,18444473444759240704ull,43,"
    "6364136223846793005>"
)
_RANLUX48 = "discard_block_engine<subtract_with_carry_engine<ULong64_t,48,5,12>,389,11>"


class TRandomGen(TRandom):
    """``TRandomGen<Engine>``: ``TRandom``'s distributions over one of ROOT's engines."""

    #: The engine's own ``Name()``, and what its class is called between the brackets.
    KIND = ("", "")

    def __init__(self, seed: int = 1) -> None:
        kind, _ = self.KIND
        if not kind:
            raise UnsupportedFeatureError(
                "TRandomGen is a template, and an engine has to be named to make one: "
                'ROOT.TRandomGen["ROOT::Math::MixMaxEngine<240,0>"]()'
            )
        self.NAME = (f"Random_{kind}", f"Random number generator: {kind}")
        super().__init__(engine=xrandom.EngineRandom(kind, int(seed)))

    def __class_getitem__(cls, engine: Any) -> type[TRandomGen]:
        spelling = "".join(str(engine).replace("std::", "").split())
        found = _KINDS.get(spelling.removeprefix("ROOT::Math::"))
        if found is None:
            raise UnsupportedFeatureError(
                f"TRandomGen<{engine}> has an engine xrdroot does not have: ROOT::Math's "
                f"{', '.join(sorted(_KINDS))} are the ones there are"
            )
        return found

    def ClassName(self) -> str:
        return f"TRandomGen<ROOT::Math::{self.KIND[1]} >"


class TRandomMixMax(TRandomGen):
    """``TRandomMixMax``: MIXMAX of 240 numbers, the one its authors recommend."""

    KIND = ("MixMax240", "MixMaxEngine<240,0>")


class TRandomMixMax17(TRandomGen):
    """``TRandomMixMax17``: MIXMAX of 17 numbers, the quickest to seed."""

    KIND = ("MixMax17", "MixMaxEngine<17,0>")


class TRandomMixMax256(TRandomGen):
    """``TRandomMixMax256``: the first MIXMAX, of 256 numbers, giving out every third step."""

    KIND = ("MixMax256_2", "MixMaxEngine<256,2>")


class _MixMax17Skip1(TRandomGen):
    KIND = ("MixMax17_1", "MixMaxEngine<17,1>")


class _MixMax17Skip2(TRandomGen):
    KIND = ("MixMax17_2", "MixMaxEngine<17,2>")


class _MixMax256(TRandomGen):
    KIND = ("MixMax256", "MixMaxEngine<256,0>")


class _MixMax256Skip4(TRandomGen):
    KIND = ("MixMax256_4", "MixMaxEngine<256,4>")


class TRandomMT64(TRandomGen):
    """``TRandomMT64``: the standard library's Mersenne Twister of 64-bit words."""

    KIND = ("std_mt19937_64", f"StdEngine<{_MT64} >")


class TRandomRanlux48(TRandomGen):
    """``TRandomRanlux48``: the standard library's RANLUX of 48-bit words."""

    KIND = ("std_ranlux48", f"StdEngine<{_RANLUX48} >")


#: Each generator by its engine's name, less ``ROOT::Math::``, ``std::`` and blanks.
_KINDS: dict[str, type[TRandomGen]] = {
    **{
        kind.KIND[1]: kind
        for kind in (
            TRandomMixMax,
            TRandomMixMax17,
            TRandomMixMax256,
            _MixMax17Skip1,
            _MixMax17Skip2,
            _MixMax256,
            _MixMax256Skip4,
        )
    },
    "StdEngine<mt19937_64>": TRandomMT64,
    "StdEngine<ranlux48>": TRandomRanlux48,
}
