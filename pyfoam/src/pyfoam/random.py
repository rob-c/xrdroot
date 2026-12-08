"""``TRandom3``: ROOT's Mersenne Twister, standalone.

PyFoam's events are only reproducible — and only ROOT's, to the last bit —
if its random numbers are. ROOT's ``TFoam`` is driven by ``TRandom3``, which
is MT19937 exactly as Matsumoto and Nishimura published it: 624 words of
state twisted all at once every 624 draws, each word tempered on the way
out, and a non-zero seed spread over the state by the reference
``init_genrand``. ``Rndm()`` is the tempered word over 2**32, drawn again
when it comes out zero, so the result is never 0 and never 1.

NumPy carries the same generator, word for word, as
:class:`numpy.random.MT19937`, and its state is ROOT's state: the 624 words
after the last twist and the position of the next one to temper, which is
``fMt`` and ``fCount624``. The words here are made by NumPy's compiled
twist, from a state set to ROOT's and read back as ROOT's, and only the
seeding — which NumPy does its own way — and the zero rule are ROOT's code
written out. Ten million draws take a few tenths of a second.

A zero seed is ROOT's request for an unrepeatable stream: ROOT fills its
state from a ``TUUID`` and throws the first ten draws away, and so does
this, from a random UUID. A zero seed is not reproducible in ROOT either,
and cannot be expected to give ROOT's numbers.
"""

from __future__ import annotations

import uuid
from typing import Any

import numpy as np

__all__ = ["TRandom3"]

#: ``TRandom3::Rndm``'s scale: 1/2**32, written as ROOT writes it.
SCALE = 2.3283064365386963e-10
#: The words of state.
N = 624
#: The widest unsigned integer ROOT's ``UInt_t`` holds, plus one.
UINT = 1 << 32
#: ROOT's seeds are ``ULong_t``: sixty-four bits.
ULONG = 1 << 64


def init_genrand(seed: int) -> Any:
    """The state ``TRandom3::SetSeed`` makes of a non-zero seed, by Knuth's multiplier."""
    words = [seed % UINT]
    for i in range(1, N):
        last = words[-1]
        words.append((1812433253 * (last ^ (last >> 30)) + i) % UINT)
    return np.array(words, dtype=np.uint32)


def _nonzero(draw: Any, count: int) -> Any:
    """``count`` 32-bit words from ``draw`` with every zero thrown away and made up.

    ``TRandom3`` draws again when a word comes out zero, which is what keeps
    ``Rndm()`` off zero; the replacement is simply the next word.
    """
    words = draw(count)
    while not words.all():
        words = words[words != 0]
        words = np.concatenate([words, draw(count - len(words))])
    return words


class TRandom3:
    """ROOT's ``TRandom3``: the Mersenne Twister, 2**19937 - 1 draws before it repeats.

    It is ROOT's recommended generator and the one ``gRandom`` is, at ROOT's
    default seed of 4357. ``get_seed`` answers what ROOT's ``GetSeed`` does,
    which is the next word of state rather than the seed: 4357 only until
    the first draw.

        >>> from pyfoam import TRandom3
        >>> stream = TRandom3(4357)
        >>> stream.rndm(3)      # gRandom->Rndm() three times        # doctest: +SKIP
        >>> stream.RndmArray(5)                                     # doctest: +SKIP
    """

    #: The seed ROOT's constructor, and so ``gRandom``, starts from.
    DEFAULT_SEED = 4357

    def __init__(self, seed: int = DEFAULT_SEED) -> None:
        self._twister = np.random.MT19937(0)
        self.set_seed(seed)

    # -- the stream ---------------------------------------------------------------------

    def _draw(self, count: int) -> Any:
        """The next ``count`` values of ``Rndm()``; never zero, never one."""
        words = _nonzero(self._twister.random_raw, count)
        return words.astype(np.float64) * SCALE

    def _load(self, words: Any, position: int) -> None:
        """Set the twister to ROOT's ``fMt`` and ``fCount624``."""
        state = {"key": np.asarray(words, dtype=np.uint32), "pos": int(position)}
        self._twister.state = {"bit_generator": "MT19937", "state": state}

    def rndm(self, n: int | None = None) -> Any:
        """``Rndm()``: a number in ]0, 1[, the next in the stream; ``RndmArray`` with ``n``."""
        if n is None:
            return float(self._draw(1)[0])
        count = int(n)
        if count < 0:
            raise ValueError(f"n is how many numbers to draw, which cannot be {count}.")
        return self._draw(count)

    # -- ROOT's names -------------------------------------------------------------------

    def Rndm(self) -> float:
        """ROOT's own spelling of one draw."""
        return float(self.rndm())

    def RndmArray(self, n: int) -> Any:
        """ROOT's own spelling of ``n`` draws."""
        return self.rndm(n)

    def SetSeed(self, seed: int) -> None:
        """``SetSeed(seed)``: restart the stream. Zero asks for an unrepeatable seed, as in ROOT."""
        self.set_seed(seed)

    def GetSeed(self) -> int:
        """``GetSeed()``: the next word of state, which is what ROOT's answers."""
        return self.get_seed()

    # -- state ---------------------------------------------------------------------------

    def set_seed(self, seed: int) -> None:
        """Restart the stream: ROOT's state for a seed, entropy for zero."""
        try:
            value = int(seed)
        except TypeError:
            raise TypeError(f"A seed is a whole number, not {type(seed).__name__}.") from None
        if not 0 <= value < ULONG:
            raise ValueError(f"A seed is an unsigned 64-bit number, which {value} is not.")
        if value:
            self._load(init_genrand(value), N)
            return
        entropy = int.from_bytes(uuid.uuid4().bytes[:4], "little")
        self._load(init_genrand(entropy), N)
        self._draw(10)

    def get_seed(self) -> int:
        """The next word of state, as ROOT's ``GetSeed`` reports it."""
        state = self.state
        return int(state["fMt"][state["fCount624"] % N])

    @property
    def state(self) -> dict[str, Any]:
        """The generator's state, named as ROOT's data members are."""
        inner = self._twister.state["state"]
        return {"fMt": np.array(inner["key"], dtype=np.uint32), "fCount624": int(inner["pos"])}

    def set_state(self, state: dict[str, Any]) -> None:
        """Put the generator in a state :attr:`state` gave, from this object or another."""
        words = np.asarray(state.get("fMt", ()), dtype=np.uint32)
        if words.shape != (N,):
            raise ValueError("A TRandom3 state's fMt is 624 unsigned 32-bit words.")
        position = int(state.get("fCount624", 0))
        if not 0 <= position <= N:
            raise ValueError(f"fCount624 is a place in the state, 0 to {N}, not {position}.")
        self._load(words, position)

    def __getstate__(self) -> dict[str, Any]:
        return self.state

    def __setstate__(self, state: dict[str, Any]) -> None:
        self._twister = np.random.MT19937(0)
        self.set_state(state)
