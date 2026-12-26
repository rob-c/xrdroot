"""Local streams and local engines exercise generic state without ROOT fixtures."""

from __future__ import annotations

import copy
import sys

import pytest

from xrdroot.cppstd import contraction, random, streams


def test_stream_manipulators_keep_boolean_formatting_and_reset_width_after_one_field() -> None:
    output = streams.ostringstream()
    output << streams.boolalpha << True << " " << streams.noboolalpha << False
    output << " " << streams.setfill("0") << streams.setw(4) << 7 << " " << 8
    assert output.str() == "true 0 0007 8"


def test_formatter_registration_uses_the_nearest_registered_base() -> None:
    class Base:
        pass

    class Derived(Base):
        pass

    streams.stream_formatter(Base, lambda output, value: output << "base")
    output = streams.ostringstream()
    output << Derived()
    assert output.str() == "base"


def test_the_twister_keeps_the_standards_ten_thousandth_word_and_seed_sequence() -> None:
    engine = random.mt19937()
    engine.discard(9999)
    assert engine() == 4123659995
    seeded = random.mt19937(1)
    reseeded = random.mt19937(7)
    reseeded.seed(1)
    assert seeded() == reseeded()
    assert seeded() == 4282876139
    assert random.mt19937.min() == 0 and random.mt19937.max() == 4294967295


def test_normal_distribution_reuses_its_pair_then_reset_uses_the_current_engine_state() -> None:
    engine = random.mt19937(9)
    distribution = random.normal_distribution(5, 2)
    distribution(engine)
    before = engine._state.tobytes(), tuple(engine._words)
    distribution(engine)
    assert (engine._state.tobytes(), tuple(engine._words)) == before
    distribution(engine)
    clone = copy.deepcopy(engine)
    distribution.reset()
    fresh = random.normal_distribution(5, 2)
    assert distribution(engine) == fresh(clone)


def test_the_default_engine_is_libcxxs_minstd_rand_and_spans_its_modulus() -> None:
    engine = random.default_random_engine()
    assert engine() == 48271
    assert random.default_random_engine(0)() == 0
    reseeded = random.default_random_engine(7)
    reseeded.discard(2)
    stepped = random.default_random_engine(7)
    stepped()
    stepped()
    assert reseeded() == stepped()
    assert random.default_random_engine.min() == 1
    assert random.default_random_engine.max() == 2147483646


def test_width_is_the_member_cpp_declares_and_the_one_field_it_applies_to() -> None:
    output = streams.ostringstream()
    assert output.width() == 0
    assert output.width(6) == 0
    assert output.width() == 6
    output << "ab"
    assert output.str() == "    ab" and output.width() == 0


def test_distributions_draw_libcxxs_numbers_from_the_same_engine(monkeypatch) -> None:
    """Sums of long runs of draws from ``std::mt19937`` seeded 7, as ROOT 6.40.04's cling
    prints them on an arm64 Mac: libc++'s Poisson below and above a mean of ten and past
    an int's range, a float's uniform over a range, the normal with its fused steps, and
    the exponential - then the engine's next word, so every draw took the words C++'s did.
    The oracle's machine fuses its multiply-adds, so this one is made to as well."""
    monkeypatch.setattr(contraction, "CONTRACTS", True)
    engine = random.mt19937(7)
    small, large = random.poisson_distribution(10.5), random.poisson_distribution["int"](1234.5)
    counts = [small(engine) for _ in range(20000)], [large(engine) for _ in range(3000)]
    weighted = sum(x * (i % 7) for i, x in enumerate(counts[0]))
    weighted += sum(x * (i % 5) for i, x in enumerate(counts[1]))
    assert (sum(counts[0]), sum(counts[1]), weighted) == (209794, 3704884, 8045771)
    assert random.poisson_distribution(1e10)(engine) == 2**31 - 1
    draws = (random.uniform_real_distribution["float"](-2.5, 7.25),
             random.normal_distribution(400, 100), random.exponential_distribution["double"](2.0))
    sums = [11899.580461211503, 2000466.295015939, 2497.5484449432311]
    assert [_summed(draw, engine, 5000) for draw in draws] == _on_this_libm(sums)
    assert engine() == 2196738260


def _on_this_libm(expected: list[float]) -> object:
    """The oracle's sums to the bit on a Mac, whose libm ROOT's run called; another C library
    may round ``log`` and ``sqrt`` otherwise in the last place, which moves a sum of 5000
    draws by a few ulps of each - far inside 1e-12 of it."""
    return expected if sys.platform == "darwin" else pytest.approx(expected, rel=1e-12)


def _summed(draw, engine, count: int) -> float:
    """The sum of ``count`` draws, added one at a time as C++'s ``sum += d(g)`` adds them."""
    total = 0.0
    for _ in range(count):
        total += draw(engine)
    return total


def test_a_float_uniform_is_one_word_rounded_to_a_float() -> None:
    """``generate_canonical<float>`` takes one word, which near the top rounds to 1.0 in a
    float, as libc++'s does; a double's takes two."""

    class Top:
        drawn = 0

        def __call__(self) -> int:
            self.drawn += 1
            return 0xFFFFFFFF

        @staticmethod
        def min() -> int:
            return 0

        @staticmethod
        def max() -> int:
            return 0xFFFFFFFF

    engine = Top()
    assert random.uniform_real_distribution["float"]()(engine) == 1.0 and engine.drawn == 1
    random.uniform_real_distribution()(engine)
    assert engine.drawn == 3
    assert random.uniform_real_distribution["double"] is random.uniform_real_distribution


def test_a_poisson_distribution_keeps_its_mean_and_an_infinite_one_is_the_largest() -> None:
    drawn = random.poisson_distribution(4.0)
    assert drawn.mean() == 4.0 and random.poisson_distribution["int"] is random.poisson_distribution
    assert random.poisson_distribution(float("inf")).mean() == sys.float_info.max
    for distribution in (drawn, random.exponential_distribution()):
        distribution.reset()
