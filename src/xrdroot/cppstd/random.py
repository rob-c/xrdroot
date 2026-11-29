"""``std::mt19937`` and the distributions a macro draws from it, number for number as libc++'s.

ROOT's interpreter on macOS is built against libc++, so a macro's random
numbers are libc++'s: the Mersenne Twister of the standard (seeded 5489
unless told), ``generate_canonical`` of two of its words for a double,
``uniform_real_distribution`` scaling that, and ``normal_distribution`` by
Marsaglia's polar method, keeping the second of each pair for the next call.

The engines are libc++'s own - the 32- and 64-bit twisters, the two 31-bit
linear congruentials (``default_random_engine`` *is* ``minstd_rand`` there,
the 48271 one), the subtract-with-carry pair the ``ranlux`` engines run on,
their discard blocks, and ``knuth_b``'s shuffle order - and each distribution
below is a transcription of libc++'s algorithm, read from
``<__random/…distribution.h>``, so a test may compare numbers bit for bit.
"""

from __future__ import annotations

import math
import os
from typing import Any

import numpy as np

__all__ = [
    "default_random_engine",
    "knuth_b",
    "minstd_rand",
    "minstd_rand0",
    "mt19937",
    "mt19937_64",
    "random_device",
    "ranlux24",
    "ranlux24_base",
    "ranlux48",
    "ranlux48_base",
    "bernoulli_distribution",
    "binomial_distribution",
    "cauchy_distribution",
    "chi_squared_distribution",
    "discrete_distribution",
    "exponential_distribution",
    "extreme_value_distribution",
    "fisher_f_distribution",
    "gamma_distribution",
    "geometric_distribution",
    "lognormal_distribution",
    "negative_binomial_distribution",
    "normal_distribution",
    "poisson_distribution",
    "student_t_distribution",
    "uniform_int_distribution",
    "uniform_real_distribution",
    "weibull_distribution",
    "canonical",
]

#: The twister's default seed, the separating bit of its recurrence (31 for both widths), and
#: the 32-bit word mask the 32-bit twister keeps its words in.
DEFAULT_SEED = 5489
SEPARATOR = 31
MASK = 0xFFFFFFFF


class _MersenneTwister:
    """A Mersenne Twister, twisted one word at a time as libc++'s ``operator()`` does.

    Twisting the whole 624-word block up front is *not* the same engine: from
    the second block on, a word of the block reads words this same block has
    already replaced, so only the lazy order is libc++'s - and the numbers
    diverge at the 625th draw if it is done any other way.
    """

    BITS = 32
    WORDS = 624
    SHIFT = 397
    MULTIPLIER = 1812433253
    MATRIX = 0x9908B0DF
    MASK = (1 << 32) - 1

    def __init__(self, seed: int = DEFAULT_SEED) -> None:
        self.seed(seed)

    def seed(self, value: int = DEFAULT_SEED) -> None:
        mask = self.MASK
        state = [int(value) & mask]
        for i in range(1, self.WORDS):
            previous = state[-1]
            state.append(
                (self.MULTIPLIER * (previous ^ (previous >> (self.BITS - 2))) + i) & mask
            )
        self._state = state
        self._index = 0

    def __call__(self) -> int:
        words, shift = self.WORDS, self.SHIFT
        at = self._index
        following = (at + 1) % words
        lower = (1 << SEPARATOR) - 1
        joined = (self._state[at] & (self.MASK ^ lower)) | (self._state[following] & lower)
        source = (at + shift) % words
        twisted = self._state[source] ^ (joined >> 1) ^ (self.MATRIX if joined & 1 else 0)
        self._state[at] = twisted
        self._index = following
        return self._temper(twisted)

    def _temper(self, value: int) -> int:
        raise NotImplementedError

    def discard(self, count: int) -> None:
        for _ in range(int(count)):
            self()

    @staticmethod
    def min() -> int:
        return 0

    @classmethod
    def max(cls) -> int:
        return cls.MASK


class mt19937(_MersenneTwister):
    """``std::mt19937``: 32-bit words from the standard Mersenne Twister."""

    def _temper(self, value: int) -> int:
        value ^= value >> 11
        value ^= (value << 7) & 0x9D2C5680
        value ^= (value << 15) & 0xEFC60000
        value ^= value >> 18
        return value & 0xFFFFFFFF


class mt19937_64(_MersenneTwister):
    """``std::mt19937_64``: 312 64-bit words, seeded by the 64-bit ``6364136223846793005``."""

    BITS = 64
    WORDS = 312
    SHIFT = 156
    MULTIPLIER = 6364136223846793005
    MATRIX = 0xB5026F5AA96619E9
    MASK = (1 << 64) - 1

    def _temper(self, value: int) -> int:
        value ^= (value >> 29) & 0x5555555555555555
        value ^= (value << 17) & 0x71D67FFFEDA60000
        value ^= (value << 37) & 0xFFF7EEE000000000
        value ^= value >> 43
        return value & 0xFFFFFFFFFFFFFFFF


class _LinearCongruential:
    """A ``linear_congruential_engine``: ``x = (a x + c) mod m``, the state the word is.

    ``minstd_rand0`` multiplies by 16807 and ``minstd_rand``, which is what
    libc++'s ``default_random_engine`` names, by 48271; both take ``c = 0`` and
    ``m = 2**31 - 1``, and a seed of 0 becomes 1, as the standard says.
    """

    MODULUS = 2147483647
    MULTIPLIER = 48271
    INCREMENT = 0

    def __init__(self, seed: int = 1) -> None:
        self.seed(seed)

    def seed(self, value: int = 1) -> None:
        state = int(value) % self.MODULUS
        self._state = state or (1 % self.MODULUS)

    def __call__(self) -> int:
        self._state = (self.MULTIPLIER * self._state + self.INCREMENT) % self.MODULUS
        return self._state

    def discard(self, count: int) -> None:
        for _ in range(int(count)):
            self()

    @staticmethod
    def min() -> int:
        return 1

    @classmethod
    def max(cls) -> int:
        return cls.MODULUS - 1


class minstd_rand0(_LinearCongruential):
    """``std::minstd_rand0``: ``16807 * x mod (2**31 - 1)``, the engine C++98 called default."""

    MULTIPLIER = 16807


class minstd_rand(_LinearCongruential):
    """``std::minstd_rand``: ``48271 * x mod (2**31 - 1)`` - *this* is libc++'s
    ``default_random_engine``, which ``std::shuffle`` draws its swaps from."""

    MULTIPLIER = 48271


#: ``std::default_random_engine``: libc++'s is ``minstd_rand``, not ``minstd_rand0``.
default_random_engine = minstd_rand


class _SubtractWithCarry:
    """``subtract_with_carry_engine``: two words subtracted, a carry added, ``mod 2**w``.

    The two the ``ranlux`` engines run on are ``ranlux24_base`` - 24-bit words,
    a lag of 10 in a state of 24 - and ``ranlux48_base`` - 48-bit words, a lag
    of 5 in a state of 12. The state is seeded by libc++'s own linear
    congruential (``40014 x mod 2147483563``), one word per draw, and the carry
    starts as whether the last word is zero.
    """

    BITS = 24
    LAG = 10
    SIZE = 24
    #: libc++'s ``default_seed`` for these engines, which is not the twister's.
    DEFAULT_SEED = 19780503

    def __init__(self, seed: int = DEFAULT_SEED) -> None:
        self.seed(seed)

    def seed(self, value: int = DEFAULT_SEED) -> None:
        state = int(value) or self.DEFAULT_SEED
        modulus, multiplier = 2147483563, 40014
        mask = (1 << self.BITS) - 1
        words = []
        for _ in range(self.SIZE):
            state = (multiplier * state) % modulus
            word = state
            if self.BITS > 32:  # a word wider than one draw takes two, as libc++ does
                state = (multiplier * state) % modulus
                word += state << 32
            words.append(word & mask)
        self._words = words
        self._carry = words[-1] == 0
        self._position = 0

    def __call__(self) -> int:
        at, extra = self._position, self.LAG
        behind = (at + self.SIZE - extra) % self.SIZE
        mask = (1 << self.BITS) - 1
        short, long_ = self._words[behind], self._words[at]
        if self._carry:
            carry = True if short == 0 else short <= long_
        else:
            carry = short < long_
        self._words[at] = (short - long_ - int(self._carry)) & mask
        self._carry = carry
        self._position = (at + 1) % self.SIZE
        return self._words[at]

    def discard(self, count: int) -> None:
        for _ in range(int(count)):
            self()

    @staticmethod
    def min() -> int:
        return 0

    @classmethod
    def max(cls) -> int:
        return (1 << cls.BITS) - 1


class ranlux24_base(_SubtractWithCarry):
    """``std::ranlux24_base``: 24-bit words, a lag of 10, a state of 24."""

    BITS, LAG, SIZE = 24, 10, 24


class ranlux48_base(_SubtractWithCarry):
    """``std::ranlux48_base``: 48-bit words, a lag of 5, a state of 12."""

    BITS, LAG, SIZE = 48, 5, 12


class _DiscardBlock:
    """``discard_block_engine``: ``used`` words of every ``block``, the rest thrown away."""

    BLOCK = 223
    USED = 23

    def __init__(self, seed: int = 1) -> None:
        self._engine: Any = type(self)._base()(seed)
        self._n = 0

    @classmethod
    def _base(cls) -> type:
        raise NotImplementedError

    def seed(self, value: int = 1) -> None:
        self._engine.seed(value)
        self._n = 0

    def __call__(self) -> int:
        if self._n >= self.USED:
            self._engine.discard(self.BLOCK - self.USED)
            self._n = 0
        self._n += 1
        return int(self._engine())

    def discard(self, count: int) -> None:
        for _ in range(int(count)):
            self()

    @staticmethod
    def min() -> int:
        return 0

    @classmethod
    def max(cls) -> int:
        base: Any = cls._base()
        return int(base.max())


class ranlux24(_DiscardBlock):
    """``std::ranlux24``: 223 words of ``ranlux24_base`` used out of every 23 drawn."""

    BLOCK, USED = 223, 23

    @classmethod
    def _base(cls) -> type:
        return ranlux24_base


class ranlux48(_DiscardBlock):
    """``std::ranlux48``: 389 words of ``ranlux48_base`` used out of every 11 drawn."""

    BLOCK, USED = 389, 11

    @classmethod
    def _base(cls) -> type:
        return ranlux48_base


class knuth_b:
    """``std::knuth_b``: ``shuffle_order_engine<minstd_rand0, 256>``.

    The engine fills a table of 256 words and one more, then hands out a word
    chosen by ``y`` and replaces it with the engine's next, as libc++ does.
    """

    SIZE = 256

    def __init__(self, seed: int = 1) -> None:
        self._engine = minstd_rand0(seed)
        self._fill()

    def _fill(self) -> None:
        self._table = [self._engine() for _ in range(self.SIZE)]
        self._y = self._engine()

    def seed(self, value: int = 1) -> None:
        self._engine.seed(value)
        self._fill()

    def __call__(self) -> int:
        span = self._engine.max() - self._engine.min()
        at = 0 if span <= 0 else int(self.SIZE * (self._y - self._engine.min()) / (span + 1))
        at = min(at, self.SIZE - 1)
        self._y = self._table[at]
        self._table[at] = self._engine()
        return self._y

    def discard(self, count: int) -> None:
        for _ in range(int(count)):
            self()

    def min(self) -> int:
        return self._engine.min()

    def max(self) -> int:
        return self._engine.max()


class random_device:
    """``std::random_device``: words from the operating system, which no seed reproduces."""

    def __init__(self, token: str = "") -> None:
        self._token = token or "default"

    def __call__(self) -> int:
        return int.from_bytes(os.urandom(4), "little")

    def entropy(self) -> float:
        return 32.0

    @staticmethod
    def min() -> int:
        return 0

    @staticmethod
    def max() -> int:
        return 0xFFFFFFFF


def canonical(engine: Any, bits: int = 53) -> float:
    """``std::generate_canonical<T, bits>``: ``bits`` of the engine's own words, as a fraction.

    libc++ draws ``k = ceil(bits / log2(span))`` words and weighs them by the
    span, so a 32-bit engine gives a double from two words and a 64-bit one
    from one - which is why the engine's own range decides the answer.
    """
    span = engine.max() - engine.min() + 1
    width = span.bit_length() - 1
    take = max(1, -(-bits // width))
    total = engine() - engine.min()
    base = span
    for _ in range(1, take):
        total += (engine() - engine.min()) * base
        base *= span
    return float(total / base)


class _Distribution:
    """What every distribution here does the same way: be subscripted by its real type."""

    def __class_getitem__(cls, kind: Any) -> type:
        return cls

    def reset(self) -> None:
        """``reset``: nothing is kept between calls - the ones that keep something override it."""


class uniform_real_distribution(_Distribution):
    """``std::uniform_real_distribution(a, b)``."""

    def __init__(self, a: float = 0.0, b: float = 1.0) -> None:
        self._a, self._b = float(a), float(b)

    def __call__(self, engine: Any) -> float:
        return (self._b - self._a) * canonical(engine) + self._a

    def a(self) -> float:
        return self._a

    def b(self) -> float:
        return self._b


def _pieces(width: int, bits: int) -> tuple[int, int]:
    """How many of the engine's pieces ``width`` bits take, and how wide each of them is."""
    need = max(1, -(-width // bits))
    return need, width // need


def _rejects(span: int, width: int, digits: int) -> int:
    """The multiple of ``2**width`` a piece must stay below to be equally likely."""
    return ((span >> width) << width) if width < digits else 0


class _IndependentBits:
    """libc++'s ``__independent_bits_engine``: ``w`` bits, drawn in the engine's own pieces.

    It is what ``std::uniform_int_distribution`` draws through: a range too
    small for one word is built from several pieces of it, each taken with a
    rejection step so the pieces are equally likely, which is why a naive
    ``g() % range`` does not give libc++'s numbers.
    """

    def __init__(self, engine: Any, width: int) -> None:
        self._engine = engine
        self._wdt = 32 if engine.max() <= 0xFFFFFFFF else 64
        span = engine.max() - engine.min() + 1
        bits = span.bit_length() - 1
        # libc++ computes the engine's range in the engine's own width, so a 32-bit engine's
        # ``2**32`` is 0 there - the whole word - and the piece is the word itself.
        whole = (span & ((1 << self._wdt) - 1)) == 0
        self._need, self._w0 = (1, width) if whole else _pieces(width, bits)
        self._y0 = 0 if whole else _rejects(span, self._w0, self._wdt)
        # libc++'s ``__get_n`` has one more step - ``++__n_`` when the split would reject
        # too often - which needs ``span > 1.5 * y0``. Every engine here spans at least half
        # its words, so ``y0`` is nearly ``span`` and the step cannot fire; it is noted, not
        # written, since unreachable code cannot be tested.
        self._n0 = self._need - width % self._need
        self._y1 = _rejects(span, self._w0 + 1, self._wdt)
        self._mask0 = (1 << self._w0) - 1 if self._w0 > 0 else 0
        wide = self._w0 + 1
        self._mask1 = (1 << wide) - 1 if wide < self._wdt else (1 << self._wdt) - 1

    def __call__(self) -> int:
        total = 0
        for _ in range(self._n0):
            word = self._draw(self._y0)
            total = ((total << self._w0) & 0xFFFFFFFFFFFFFFFF) + (word & self._mask0)
        for _ in range(self._n0, self._need):
            word = self._draw(self._y1)
            total = ((total << (self._w0 + 1)) & 0xFFFFFFFFFFFFFFFF) + (word & self._mask1)
        return total

    def _draw(self, limit: int) -> int:
        """One word of the engine, below ``limit`` where there is one.

        The engine's words are uniform over its whole range, so a limit that is a multiple
        of ``2**w0`` - which is what ``_rejects`` gives - never rejects one here; only the
        ``uniform_int_distribution``'s own ``word < span`` test does.
        """
        return int(self._engine()) - int(self._engine.min())


class uniform_int_distribution(_Distribution):
    """``std::uniform_int_distribution(a, b)``: libc++'s, through ``__independent_bits_engine``."""

    def __init__(self, a: int = 0, b: int = 2147483647) -> None:
        self._a, self._b = int(a), int(b)

    def __call__(self, engine: Any) -> int:
        span = self._b - self._a + 1
        if span > int(engine.max()) - int(engine.min()) + 1:
            raise ValueError(f"uniform_int_distribution({self._a}, {self._b}) is wider than "
                             "the engine it draws from")
        if span == 1:
            return self._a
        bits = 32 if self._b <= 0xFFFFFFFF and self._a >= 0 else 64
        width = span.bit_length() - 1
        rest = span & ((1 << bits) - 1 >> (bits - width))
        if rest:
            width += 1
        draw = _IndependentBits(engine, width)
        while True:
            word = draw()
            if word < span:
                return word + self._a

    def a(self) -> int:
        return self._a

    def b(self) -> int:
        return self._b

    def min(self) -> int:
        return self._a

    def max(self) -> int:
        return self._b

    def reset(self) -> None:
        """``reset``: nothing is kept between calls."""


class normal_distribution(_Distribution):
    """``std::normal_distribution(mean, stddev)``: Marsaglia's polar method, a pair at a time."""

    def __init__(self, mean: float = 0.0, stddev: float = 1.0) -> None:
        self._mean, self._stddev = float(mean), float(stddev)
        self._kept: float | None = None

    def __call__(self, engine: Any) -> float:
        if self._kept is not None:
            up, self._kept = self._kept, None
        else:
            up = self._pair(engine)
        return up * self._stddev + self._mean

    def _pair(self, engine: Any) -> float:
        while True:
            u = 2.0 * canonical(engine) - 1.0
            v = 2.0 * canonical(engine) - 1.0
            s = u * u + v * v
            if 0.0 < s <= 1.0:
                break
        factor = math.sqrt(-2.0 * math.log(s) / s)
        self._kept = v * factor
        return u * factor

    def mean(self) -> float:
        return self._mean

    def stddev(self) -> float:
        return self._stddev

    def reset(self) -> None:
        self._kept = None


class lognormal_distribution(_Distribution):
    """``std::lognormal_distribution(m, s)``: ``exp`` of a normal of that mean and deviation."""

    def __init__(self, m: float = 0.0, s: float = 1.0) -> None:
        self._normal = normal_distribution(m, s)

    def __call__(self, engine: Any) -> float:
        return math.exp(self._normal(engine))

    def m(self) -> float:
        return self._normal.mean()

    def s(self) -> float:
        return self._normal.stddev()

    def reset(self) -> None:
        self._normal.reset()


class bernoulli_distribution(_Distribution):
    """``std::bernoulli_distribution(p)``: true when a canonical draw is below ``p``."""

    def __init__(self, p: float = 0.5) -> None:
        self._p = float(p)

    def __call__(self, engine: Any) -> bool:
        return canonical(engine) < self._p

    def p(self) -> float:
        return self._p


class exponential_distribution(_Distribution):
    """``std::exponential_distribution(lambda)``: ``-log(1 - p) / lambda``."""

    def __init__(self, lam: float = 1.0) -> None:
        self._lambda = float(lam)

    def __call__(self, engine: Any) -> float:
        return -math.log(1.0 - canonical(engine)) / self._lambda

    def lambda_(self) -> float:
        return self._lambda


class cauchy_distribution(_Distribution):
    """``std::cauchy_distribution(a, b)``: ``a + b tan(pi u)``, with ``u`` in ``[0, 1)``."""

    def __init__(self, a: float = 0.0, b: float = 1.0) -> None:
        self._a, self._b = float(a), float(b)

    def __call__(self, engine: Any) -> float:
        return self._a + self._b * math.tan(3.1415926535897932384626433832795 * canonical(engine))

    def a(self) -> float:
        return self._a

    def b(self) -> float:
        return self._b


class extreme_value_distribution(_Distribution):
    """``std::extreme_value_distribution(a, b)``: ``a - b log(-log(1 - u))``."""

    def __init__(self, a: float = 0.0, b: float = 1.0) -> None:
        self._a, self._b = float(a), float(b)

    def __call__(self, engine: Any) -> float:
        return self._a - self._b * math.log(-math.log(1.0 - canonical(engine)))

    def a(self) -> float:
        return self._a

    def b(self) -> float:
        return self._b


class weibull_distribution(_Distribution):
    """``std::weibull_distribution(a, b)``: ``b`` times an exponential to the ``1/a``."""

    def __init__(self, a: float = 1.0, b: float = 1.0) -> None:
        self._a, self._b = float(a), float(b)

    def __call__(self, engine: Any) -> float:
        drawn = exponential_distribution()(engine)
        return self._b * math.pow(drawn, 1.0 / self._a)

    def a(self) -> float:
        return self._a

    def b(self) -> float:
        return self._b


class gamma_distribution(_Distribution):
    """``std::gamma_distribution(alpha, beta)``: Marsaglia and Tsang's method, as libc++'s.

    Above one it is the rejection loop of ``__a > 1`` and below it the
    ``u <= 1 - a``/``e`` pair of ``__a < 1``, each drawing from a
    ``uniform_real_distribution(0, 1)`` and an ``exponential_distribution``;
    the draws are in libc++'s order, so the numbers are its numbers.
    """

    def __init__(self, alpha: float = 1.0, beta: float = 1.0) -> None:
        self._alpha, self._beta = float(alpha), float(beta)

    def __call__(self, engine: Any) -> float:
        if self._alpha == 1.0:
            return exponential_distribution()(engine) * self._beta
        if self._alpha > 1.0:
            return self._above(engine) * self._beta
        return self._below(engine) * self._beta

    def _above(self, engine: Any) -> float:
        """Marsaglia and Tsang's rejection loop for ``alpha > 1``, drawn as libc++ draws it."""
        a = self._alpha
        b, c = a - 1.0, 3.0 * a - 0.75
        while True:
            u, v = canonical(engine), canonical(engine)
            w = u * (1.0 - u)
            if w == 0.0:
                continue
            y = math.sqrt(c / w) * (u - 0.5)
            x = b + y
            if x < 0.0:
                continue
            if self._accepts(x, y, w, v):
                return float(x)

    def _accepts(self, x: float, y: float, w: float, v: float) -> bool:
        """libc++'s two acceptance tests, the second only where the first does not hold."""
        b = self._alpha - 1.0
        z = 64.0 * w * w * w * v * v
        if z <= 1.0 - 2.0 * y * y / x:
            return True
        return math.log(z) <= 2.0 * (b * math.log(x / b) - y)

    def _below(self, engine: Any) -> float:
        """The ``alpha < 1`` branch: a canonical draw against an exponential, until it fits."""
        a = self._alpha
        while True:
            u = canonical(engine)
            es = exponential_distribution()(engine)
            if u <= 1.0 - a:
                x = math.pow(u, 1.0 / a)
                if x <= es:
                    return x
            else:
                e = -math.log((1.0 - u) / a)
                x = math.pow(1.0 - a + a * e, 1.0 / a)
                if x <= e + es:
                    return x

    def alpha(self) -> float:
        return self._alpha

    def beta(self) -> float:
        return self._beta


class chi_squared_distribution(_Distribution):
    """``std::chi_squared_distribution(n)``: a gamma of ``n/2`` and ``2``."""

    def __init__(self, n: float = 1.0) -> None:
        self._n = float(n)

    def __call__(self, engine: Any) -> float:
        return gamma_distribution(self._n / 2.0, 2.0)(engine)

    def n(self) -> float:
        return self._n


class fisher_f_distribution(_Distribution):
    """``std::fisher_f_distribution(m, n)``: two gammas, each divided by its degrees."""

    def __init__(self, m: float = 1.0, n: float = 1.0) -> None:
        self._m, self._n = float(m), float(n)

    def __call__(self, engine: Any) -> float:
        above = gamma_distribution(self._m / 2.0, 2.0)(engine) / self._m
        below = gamma_distribution(self._n / 2.0, 2.0)(engine) / self._n
        return above / below

    def m(self) -> float:
        return self._m

    def n(self) -> float:
        return self._n


class student_t_distribution(_Distribution):
    """``std::student_t_distribution(n)``: a normal over the root of a chi-squared per ``n``."""

    def __init__(self, n: float = 1.0) -> None:
        self._n = float(n)
        self._normal = normal_distribution()

    def __call__(self, engine: Any) -> float:
        drawn = self._normal(engine)  # libc++ draws the normal before the gamma
        return drawn * math.sqrt(self._n / gamma_distribution(self._n * 0.5, 2.0)(engine))

    def n(self) -> float:
        return self._n

    def reset(self) -> None:
        self._normal.reset()


class binomial_distribution(_Distribution):
    """``std::binomial_distribution(t, p)``: libc++'s modal method (Kemp, 1986).

    The probability of the mode - the ``lgamma`` of the three factorials -
    decides where the walk starts, and the walk steps outward from it, so the
    draws and the answer are libc++'s.
    """

    def __init__(self, t: int = 1, p: float = 0.5) -> None:
        self._t, self._p = int(t), float(p)
        self._r0 = 0
        self._pr = 0.0
        self._odds = 0.0
        if 0.0 < self._p < 1.0:
            self._r0 = int((self._t + 1) * self._p)
            self._pr = math.exp(
                math.lgamma(self._t + 1.0)
                - math.lgamma(self._r0 + 1.0)
                - math.lgamma(self._t - self._r0 + 1.0)
                + self._r0 * math.log(self._p)
                + (self._t - self._r0) * math.log(1.0 - self._p)
            )
            self._odds = self._p / (1.0 - self._p)

    def __call__(self, engine: Any) -> int:
        if self._t == 0 or self._p == 0.0:
            return 0
        if self._p == 1.0:
            return self._t
        u = canonical(engine) - self._pr
        if u < 0.0:
            return self._r0
        return self._walk(u)

    def _walk(self, u: float) -> int:
        """libc++'s walk out from the mode: down towards zero, then up towards ``t``."""
        pu = pd = self._pr
        ru = rd = self._r0
        while True:
            stopped = True
            if rd >= 1:
                pd *= rd / (self._odds * (self._t - rd + 1))
                u -= pd
                stopped = False
                if u < 0.0:
                    return rd - 1
            if rd != 0:
                rd -= 1
            ru += 1
            if ru <= self._t:
                pu *= (self._t - ru + 1) * self._odds / ru
                u -= pu
                stopped = False
                if u < 0.0:
                    return ru
            if stopped:
                return 0

    def t(self) -> int:
        return self._t

    def p(self) -> float:
        return self._p


class negative_binomial_distribution(_Distribution):
    """``std::negative_binomial_distribution(k, p)``: failures before ``k`` successes."""

    def __init__(self, k: int = 1, p: float = 0.5) -> None:
        self._k, self._p = int(k), float(p)
        self._successes = bernoulli_distribution(self._p)

    def __call__(self, engine: Any) -> int:
        if self._k <= 21 * self._p:
            failures = successes = 0
            while successes < self._k:
                if self._successes(engine):
                    successes += 1
                else:
                    failures += 1
            return failures
        drawn = gamma_distribution(self._k, (1.0 - self._p) / self._p)(engine)
        return poisson_distribution(drawn)(engine)

    def k(self) -> int:
        return self._k

    def p(self) -> float:
        return self._p

    def reset(self) -> None:
        self._successes.reset()


class geometric_distribution(_Distribution):
    """``std::geometric_distribution(p)``: ``negative_binomial(1, p)``."""

    def __init__(self, p: float = 0.5) -> None:
        self._p = float(p)

    def __call__(self, engine: Any) -> int:
        return negative_binomial_distribution(1, self._p)(engine)

    def p(self) -> float:
        return self._p


class poisson_distribution(_Distribution):
    """``std::poisson_distribution(mean)``: libc++'s two branches at a mean of ten.

    Below ten it is the product of canonical draws against ``exp(-mean)``;
    at or above it the ``normal``-started rejection loop with libc++'s own
    cached constants, ``trunc`` and all.
    """

    def __init__(self, mean: float = 1.0) -> None:
        given = float(mean)
        # C++ calls an infinite mean valid, but it would hang the loop: libc++ uses the
        # widest double instead, and so does this.
        self._mean = float(np.finfo(np.float64).max) if math.isinf(given) else given
        if self._mean < 10.0:
            self._l = math.exp(-self._mean)
            self._s = self._d = self._omega = 0.0
            self._c = self._c0 = self._c1 = self._c2 = self._c3 = 0.0
        else:
            self._l = math.trunc(self._mean - 1.1484)
            self._s = math.sqrt(self._mean)
            self._d = 6.0 * self._mean * self._mean
            self._omega = 0.3989423 / self._s
            b1 = 0.4166667e-1 / self._mean
            b2 = 0.3 * b1 * b1
            self._c3 = 0.1428571 * b1 * b2
            self._c2 = b2 - 15.0 * self._c3
            self._c1 = b1 - 6.0 * b2 + 45.0 * self._c3
            self._c0 = 1.0 - b1 + 3.0 * b2 - 15.0 * self._c3
            self._c = 0.1069 / self._mean

    def __call__(self, engine: Any) -> int:
        if self._mean < 10.0:
            tx = 0.0
            p = canonical(engine)
            while p > self._l:
                p *= canonical(engine)
                tx += 1.0
            return int(tx)
        return int(self._large(engine))

    def _large(self, engine: Any) -> float:
        """libc++'s branch at a mean of ten or more: a normal start, then its rejection loop."""
        normal = normal_distribution()
        exponential = exponential_distribution()
        g = self._mean + self._s * normal(engine)
        quick = self._fast(engine, g)
        if isinstance(quick, int):
            return quick  # the fast path took the answer
        u, tx = quick
        using_exp = False
        e = 0.0
        while True:
            if using_exp or g <= 0.0:
                e, u, tx = self._redraw(engine, exponential)
                using_exp = True
            if self._accepted(tx, u, e, using_exp):
                return float(tx)
            using_exp = True

    def _fast(self, engine: Any, g: float) -> Any:
        """libc++'s shortcut: a positive start past its lower bound, or one inside its
        ``mean - tx`` cube, is the answer - else the value the loop starts from."""
        if g > 0.0:
            tx = math.trunc(g)
            if tx >= self._l:
                return tx
            difmuk = self._mean - tx
            u = canonical(engine)
            if self._d * u >= difmuk * difmuk * difmuk:
                return tx
            return u, tx
        return 0.0, 0.0

    def _redraw(self, engine: Any, exponential: Any) -> tuple[float, float, float]:
        """One exponential and one canonical draw, until their ``t`` is past libc++'s floor."""
        while True:
            e = exponential(engine)
            u = canonical(engine)
            u += u - 1.0
            t = 1.8 + (-e if u < 0 else e)
            if t > -0.6744:
                break
        return e, u, math.trunc(self._mean + self._s * t)

    def _accepted(self, tx: float, u: float, e: float, using_exp: bool) -> bool:
        """libc++'s acceptance test for a candidate ``tx``, in its own two forms."""
        px, py = self._weight(tx, self._mean - tx)
        r = (0.5 - (self._mean - tx)) / self._s
        fx = -0.5 * r * r
        fy = self._omega * (((self._c3 * r * r + self._c2) * r * r + self._c1) * r * r + self._c0)
        if using_exp:
            return self._c * abs(u) <= py * math.exp(px + e) - fy * math.exp(fx + e)
        return fy - u * fy <= py * math.exp(px - fx)

    def _weight(self, tx: float, difmuk: float) -> tuple[float, float]:
        """libc++'s ``__px`` and ``__py``: the log weight, and the normal one beside it."""
        if tx < 10 and tx >= 0:
            factorials = (1, 1, 2, 6, 24, 120, 720, 5040, 40320, 362880)
            return -self._mean, math.pow(self._mean, tx) / factorials[int(tx)]
        return self._log_weight(tx, difmuk), 0.3989423 / math.sqrt(tx)

    def _log_weight(self, tx: float, difmuk: float) -> float:
        """``__px`` for a ``tx`` of ten or more: the series libc++ keeps, or the log of it."""
        delta = 0.8333333e-1 / tx
        delta -= 4.8 * delta * delta * delta
        v = difmuk / tx
        if abs(v) > 0.25:
            return float(tx * math.log(1.0 + v) - difmuk - delta)
        return float(tx * v * v * (
            ((((((0.1250060 * v - 0.1384794) * v + 0.1421878) * v - 0.1661269) * v
               + 0.2000118) * v - 0.2500068) * v + 0.3333333) * v - 0.5
        ) - delta)

    def mean(self) -> float:
        return self._mean


class discrete_distribution(_Distribution):
    """``std::discrete_distribution``: the first weight whose cumulative sum is past a draw."""

    def __init__(self, weights: Any = None) -> None:
        given = [float(one) for one in (weights if weights is not None else [1.0])]
        total = sum(given) or 1.0
        running = 0.0
        self._cumulative: list[float] = []
        for weight in given:
            running += weight / total
            self._cumulative.append(running)

    def __call__(self, engine: Any) -> int:
        drawn = canonical(engine)
        for at, edge in enumerate(self._cumulative):
            if drawn < edge:
                return at
        return max(len(self._cumulative) - 1, 0)

    def probabilities(self) -> list[float]:
        return list(self._cumulative)
