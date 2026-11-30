"""The reference MT19937, written out, that PyFoam's TRandom3 must match.

Matsumoto and Nishimura's ``mt19937ar`` reference, tempering and all, in
plain Python; only the zero-redraw rule and the scale are ROOT's, because
those are what ``TRandom3::Rndm`` adds.
"""



class ReferenceMT:
    """``init_genrand`` and ``genrand_int32`` exactly as published."""

    def __init__(self, seed: int) -> None:
        self.mt = [0] * 624
        self.mt[0] = seed & 0xFFFFFFFF
        for i in range(1, 624):
            self.mt[i] = (1812433253 * (self.mt[i - 1] ^ (self.mt[i - 1] >> 30)) + i) & 0xFFFFFFFF
        self.index = 624

    def _twist(self) -> None:
        mt = self.mt
        for i in range(624):
            y = (mt[i] & 0x80000000) + (mt[(i + 1) % 624] & 0x7FFFFFFF)
            mt[i] = mt[(i + 397) % 624] ^ (y >> 1)
            if y % 2:
                mt[i] ^= 0x9908B0DF
        self.index = 0

    def word(self) -> int:
        """The next tempered word, as ``genrand_int32`` hands it back."""
        if self.index >= 624:
            self._twist()
        y = self.mt[self.index]
        self.index += 1
        y ^= y >> 11
        y ^= (y << 7) & 0x9D2C5680
        y ^= (y << 15) & 0xEFC60000
        y ^= y >> 18
        return y

    def rndm(self) -> float:
        """The next ``Rndm()``: the word over 2**32, drawn again when it is zero."""
        value = self.word()
        while value == 0:
            value = self.word()
        return value * 2.3283064365386963e-10


def stream(seed: int, count: int) -> list[float]:
    """The first ``count`` values of ``Rndm()``, by the reference algorithm."""
    generator = ReferenceMT(seed)
    return [generator.rndm() for _ in range(count)]
