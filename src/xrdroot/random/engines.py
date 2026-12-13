"""ROOT's newer generators: MIXMAX, ``std::mt19937_64`` and ``std::ranlux48`` under ``TRandom``.

ROOT's ``TRandomGen<Engine>`` is ``TRandom``'s distributions over an engine that only makes
uniforms. The engines are :mod:`pyrandom`'s, whole numbers throughout and so ROOT's to the bit;
:class:`EngineRandom` is the ``TRandomGen`` about one of them.

A seed goes to the engine as it is, all 64 bits of it and a zero too: these engines have no
unrepeatable seed, so there is none for ``--seed`` to pin.
"""

from __future__ import annotations

from typing import Any

import pyrandom

from .trandom import TRandom, seed_value

__all__ = ["ENGINES", "EngineRandom"]

#: The engines ROOT builds, by the name their ``Name()`` gives, which is in the generator's own.
ENGINES: dict[str, type[pyrandom.Random]] = {
    "MixMax240": pyrandom.MixMax240,
    "MixMax17": pyrandom.MixMax17,
    "MixMax17_1": pyrandom.MixMax17Skip1,
    "MixMax17_2": pyrandom.MixMax17Skip2,
    "MixMax256": pyrandom.MixMax256,
    "MixMax256_2": pyrandom.MixMax256Skip2,
    "MixMax256_4": pyrandom.MixMax256Skip4,
    "std_mt19937_64": pyrandom.MersenneTwister64,
    "std_ranlux48": pyrandom.Ranlux48,
}


class EngineRandom(TRandom):
    """``TRandomGen<Engine>``, for the engine of one of :data:`ENGINES`' names."""

    #: The seed ROOT's constructor starts from.
    DEFAULT_SEED = 1

    def __init__(self, engine: str, seed: int = DEFAULT_SEED) -> None:
        self._kind = engine
        super().__init__(0)
        self.set_seed(seed)

    def set_seed(self, seed: int) -> None:
        self.set_state({"engine": self._kind, **ENGINES[self._kind](seed_value(seed)).state})

    def _engine_fill(self, count: int) -> Any:
        return self._beneath.random(count)

    def _engine_export(self) -> dict[str, Any]:
        return {"engine": self._kind, **self._beneath.state}

    def _engine_import(self, state: dict[str, Any]) -> None:
        self._kind = state["engine"]
        self._beneath = ENGINES[self._kind](0)
        self._beneath.set_state(state)

    def _engine_get_seed(self) -> int:
        """``TRandom``'s own ``fSeed``, which a ``TRandomGen``'s ``SetSeed`` never changes."""
        return TRandom.DEFAULT_SEED
