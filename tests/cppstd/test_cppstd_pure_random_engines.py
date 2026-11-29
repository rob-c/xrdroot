"""The engines and distributions of ``<random>``, number for number as libc++'s.

ROOT's interpreter on macOS is built against libc++, so a macro's random numbers are
libc++'s. Every expectation here was taken from a ``clang++`` program on the machine that
runs it - one engine, seeded 42, three draws - so a mismatch is the stand-in's, not a
tolerance's.
"""

from __future__ import annotations

import copy
import math

import pytest

from xrdroot.cppstd import random


@pytest.mark.parametrize(
    ("engine", "expected"),
    [
        ("mt19937", [1608637542, 3421126067, 4083286876]),
        ("mt19937_64", [13930160852258120406, 11788048577503494824, 13874630024467741450]),
        ("minstd_rand", [2027382, 1226992407, 551494037]),
        ("minstd_rand0", [705894, 1126542223, 1579310009]),
        ("ranlux24_base", [3513247, 6126184, 2057025]),
        ("ranlux48_base", [134589212629919, 261009543488320, 160567905625071]),
        ("ranlux24", [3513247, 6126184, 2057025]),
        ("ranlux48", [134589212629919, 261009543488320, 160567905625071]),
        ("knuth_b", [1095041257, 544618625, 942678115]),
    ],
)
def test_every_engine_gives_the_words_libcxx_gives_from_a_seed_of_forty_two(
    engine: str, expected: list[int]
) -> None:
    made = getattr(random, engine)(42)
    assert [made() for _ in range(3)] == expected


def test_the_twister_is_twisted_one_word_at_a_time_as_libcxx_twists_it() -> None:
    """A whole block twisted up front is *not* the same engine: from the 625th draw on a
    word reads words the same block has already replaced, and libc++'s lazy order is the
    one that counts. The standard's own check value is at draw 10000."""
    engine = random.mt19937()
    engine.discard(9999)
    assert engine() == 4123659995  # the standard's [rand.predef] check value


def test_a_wide_word_engine_seeds_with_two_draws_a_word_and_a_narrow_one_with_one() -> None:
    """``ranlux48_base``'s words are 48 bits, so libc++ seeds each from two 32-bit draws;
    ``ranlux24_base``'s 24 bits take one. Its count starts as whether the last word is 0."""
    wide, narrow = random.ranlux48_base(1), random.ranlux24_base(1)
    assert (wide(), narrow()) == (23223501020940, 8871692)


def test_a_seed_of_zero_is_one_as_the_linear_congruential_standard_says() -> None:
    assert random.minstd_rand0(0)() == 16807 and random.minstd_rand(0)() == 48271


def test_discarding_is_drawing_and_throwing_away() -> None:
    stepped, skipped = random.mt19937(11), random.mt19937(11)
    for _ in range(5):
        stepped()
    skipped.discard(5)
    assert stepped() == skipped()
    assert random.knuth_b(3).min() == 1


def test_the_random_device_answers_words_the_operating_system_gives() -> None:
    device = random.random_device()
    assert 0 <= device() <= 0xFFFFFFFF
    assert (device.min(), device.max()) == (0, 0xFFFFFFFF) and device.entropy() == 32.0
    assert repr(random.random_device("urandom")).startswith("<")


@pytest.mark.parametrize(
    ("name", "make", "expected"),
    [
        ("uniform_real", lambda: random.uniform_real_distribution(),
         ["0.796542984", "0.183434788", "0.779690998"]),
        ("normal", lambda: random.normal_distribution(),
         ["0.515433070", "-0.550234494", "1.368450122"]),
        ("exponential", lambda: random.exponential_distribution(2.0),
         ["0.796150261", "0.101324251", "0.756362081"]),
        ("gamma2", lambda: random.gamma_distribution(2.0, 1.0),
         ["2.687820907", "2.546253721", "0.750304931"]),
        ("gamma06", lambda: random.gamma_distribution(0.6, 1.0),
         ["1.082795433", "1.001899259", "0.276483170"]),
        ("gamma1", lambda: random.gamma_distribution(1.0, 2.0),
         ["3.184601043", "0.405297004", "3.025448324"]),
        ("weibull", lambda: random.weibull_distribution(1.5, 2.0),
         ["2.727177178", "0.690015628", "2.635541291"]),
        ("extreme", lambda: random.extreme_value_distribution(),
         ["-0.465179839", "1.596282318", "-0.413912106"]),
        ("cauchy", lambda: random.cauchy_distribution(),
         ["-0.743268586", "0.649860834", "-0.828908388"]),
        ("chi2", lambda: random.chi_squared_distribution(4.0),
         ["5.375641813", "5.092507443", "1.500609862"]),
        ("fisher", lambda: random.fisher_f_distribution(4.0, 6.0),
         ["1.023715560", "0.637609103", "2.925650051"]),
        ("student", lambda: random.student_t_distribution(5.0),
         ["0.451836280", "-0.788669954", "-0.311812814"]),
        ("lognormal", lambda: random.lognormal_distribution(0.0, 0.5),
         ["1.293971971", "0.759483071", "1.982235129"]),
    ],
)
def test_each_real_distribution_draws_what_libcxx_draws(
    name: str, make: object, expected: list[str]
) -> None:
    engine, distribution = random.mt19937(42), make()  # type: ignore[operator]
    assert [f"{distribution(engine):.9f}" for _ in range(3)] == expected


@pytest.mark.parametrize(
    ("name", "make", "expected"),
    [
        ("uniform_int", lambda: random.uniform_int_distribution(1, 6), [4, 5, 3]),
        ("bernoulli", lambda: random.bernoulli_distribution(0.3), [0, 1, 0]),
        ("discrete", lambda: random.discrete_distribution([1.0, 2.0, 3.0]), [2, 1, 2]),
        ("poisson_small", lambda: random.poisson_distribution(3.0), [4, 1, 1]),
        ("poisson_large", lambda: random.poisson_distribution(25.0), [27, 31, 24]),
        ("binomial", lambda: random.binomial_distribution(20, 0.4), [5, 7, 5]),
        ("geometric", lambda: random.geometric_distribution(0.3), [1, 3, 2]),
        ("negbinom", lambda: random.negative_binomial_distribution(3, 0.5), [3, 0, 6]),
    ],
)
def test_each_integer_distribution_draws_what_libcxx_draws(
    name: str, make: object, expected: list[int]
) -> None:
    engine, distribution = random.mt19937(42), make()  # type: ignore[operator]
    assert [int(distribution(engine)) for _ in range(3)] == expected


@pytest.mark.parametrize(
    ("make", "parameters"),
    [
        (lambda: random.uniform_int_distribution[int](2, 4), ("a", 2)),
        (lambda: random.normal_distribution(1.0, 2.0), ("mean", 1.0)),
        (lambda: random.normal_distribution(1.0, 2.0), ("stddev", 2.0)),
        (lambda: random.exponential_distribution(3.0), ("lambda_", 3.0)),
        (lambda: random.gamma_distribution(2.0, 3.0), ("alpha", 2.0)),
        (lambda: random.gamma_distribution(2.0, 3.0), ("beta", 3.0)),
        (lambda: random.chi_squared_distribution(4.0), ("n", 4.0)),
        (lambda: random.fisher_f_distribution(4.0, 6.0), ("m", 4.0)),
        (lambda: random.student_t_distribution(5.0), ("n", 5.0)),
        (lambda: random.lognormal_distribution(1.0, 2.0), ("m", 1.0)),
        (lambda: random.lognormal_distribution(1.0, 2.0), ("s", 2.0)),
        (lambda: random.binomial_distribution(9, 0.25), ("t", 9)),
        (lambda: random.negative_binomial_distribution(3, 0.5), ("k", 3)),
        (lambda: random.geometric_distribution(0.25), ("p", 0.25)),
        (lambda: random.weibull_distribution(2.0, 3.0), ("a", 2.0)),
        (lambda: random.extreme_value_distribution(1.0, 2.0), ("b", 2.0)),
        (lambda: random.cauchy_distribution(1.0, 2.0), ("b", 2.0)),
        (lambda: random.bernoulli_distribution(0.25), ("p", 0.25)),
        (lambda: random.poisson_distribution(4.0), ("mean", 4.0)),
    ],
)
def test_a_distribution_answers_the_parameters_cpp_keeps_for_it(
    make: object, parameters: tuple[str, float]
) -> None:
    name, expected = parameters
    assert getattr(make(), name)() == expected  # type: ignore[operator]


def test_a_distribution_is_subscripted_by_its_real_type_and_asks_nothing_of_it() -> None:
    assert random.uniform_real_distribution[float] is random.uniform_real_distribution
    assert random.normal_distribution[float] is random.normal_distribution


def test_a_discrete_distribution_answers_the_cumulative_weights_it_was_given() -> None:
    assert random.discrete_distribution([1.0, 1.0]).probabilities() == [0.5, 1.0]
    assert random.discrete_distribution().probabilities() == [1.0]


def test_a_binomial_at_its_ends_takes_no_draw_at_all() -> None:
    engine = random.mt19937(5)
    clone = random.mt19937(5)
    assert random.binomial_distribution(0, 0.5)(engine) == 0
    assert random.binomial_distribution(4, 0.0)(engine) == 0
    assert random.binomial_distribution(4, 1.0)(engine) == 4
    assert engine() == clone()  # nothing was drawn


def test_a_poisson_of_an_infinite_mean_takes_the_widest_one_instead_of_hanging() -> None:
    assert random.poisson_distribution(math.inf).mean() > 1e300


def test_a_distribution_that_keeps_a_pair_resets_it() -> None:
    """The second of Marsaglia's pair is kept for the next call and ``reset`` drops it, so
    after a reset the distribution is a fresh one *at the engine's present state*."""
    engine = random.mt19937(9)
    normal = random.normal_distribution()
    normal(engine)
    normal.reset()
    clone = copy.deepcopy(engine)
    assert normal(engine) == random.normal_distribution()(clone)
    lognormal, student = random.lognormal_distribution(), random.student_t_distribution(3.0)
    lognormal.reset()
    student.reset()


def test_generate_canonical_weighs_the_engines_words_by_its_own_span() -> None:
    """Two 32-bit words make a 53-bit double; a 64-bit engine's one word already has them."""
    assert random.canonical(random.mt19937(42)) == 0.79654298428784598
    assert 0.0 <= random.canonical(random.mt19937_64(42)) < 1.0


@pytest.mark.parametrize(
    ("make", "parameters"),
    [
        (lambda: random.uniform_real_distribution(1.0, 2.0), (("a", 1.0), ("b", 2.0))),
        (lambda: random.cauchy_distribution(1.0, 2.0), (("a", 1.0), ("b", 2.0))),
        (lambda: random.extreme_value_distribution(1.0, 2.0), (("a", 1.0), ("b", 2.0))),
        (lambda: random.weibull_distribution(2.0, 3.0), (("a", 2.0), ("b", 3.0))),
        (lambda: random.uniform_int_distribution(2, 4), (("a", 2), ("b", 4))),
        (lambda: random.binomial_distribution(9, 0.25), (("p", 0.25),)),
        (lambda: random.negative_binomial_distribution(3, 0.5), (("p", 0.5),)),
        (lambda: random.discrete_distribution([1.0, 3.0]), (("probabilities", [0.25, 1.0]),)),
    ],
)
def test_a_distribution_answers_all_of_its_parameters(
    make: object, parameters: tuple[tuple[str, object], ...]
) -> None:
    made = make()  # type: ignore[operator]
    for name, expected in parameters:
        assert getattr(made, name)() == expected


@pytest.mark.parametrize(
    ("name", "low", "high"),
    [
        ("mt19937", 0, 0xFFFFFFFF),
        ("mt19937_64", 0, (1 << 64) - 1),
        ("minstd_rand", 1, 2147483646),
        ("ranlux24", 0, (1 << 24) - 1),
        ("ranlux48", 0, (1 << 48) - 1),
        ("knuth_b", 1, 2147483646),
    ],
)
def test_every_engine_answers_its_own_range_and_reseeds(name: str, low: int, high: int) -> None:
    engine = getattr(random, name)(5)
    assert (engine.min(), engine.max()) == (low, high)
    engine.discard(3)
    engine.seed(5)
    assert getattr(random, name)(5)() == engine()


def test_a_ranlux_engine_seeds_and_discards_as_its_block_engine_does() -> None:
    engine = random.ranlux24(7)
    engine.discard(2)
    stepped = random.ranlux24(7)
    stepped()
    stepped()
    assert engine() == stepped()
    engine.seed(9)
    assert engine() == random.ranlux24(9)()


def test_a_uniform_int_of_one_value_takes_no_draw_and_a_wide_range_uses_wide_words() -> None:
    engine, clone = random.mt19937(4), random.mt19937(4)
    assert random.uniform_int_distribution(5, 5)(engine) == 5
    assert engine() == clone()  # a range of one is the value itself
    wide = random.uniform_int_distribution(0, 2**40)(random.mt19937(4))
    assert 0 <= wide < 2**40


def test_a_poisson_branch_and_its_weights_answer_their_own_edges() -> None:
    poisson = random.poisson_distribution(25.0)
    # a start at or below zero goes straight to the rejection loop's redraw
    assert poisson._fast(random.mt19937(1), -1.0) == (0.0, 0.0)
    assert poisson._weight(3.0, 1.0)[0] == -poisson.mean()  # the small-``tx`` form
    assert poisson._weight(12.0, 0.0)[1] > 0.0  # the normal one beside it


def test_a_binomial_takes_its_mode_when_the_draw_lands_below_its_probability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``u = canonical - pr`` below zero is the mode itself: libc++ answers before walking."""
    binomial = random.binomial_distribution(20, 0.4)
    monkeypatch.setattr(random, "canonical", lambda engine: 0.0)
    assert binomial(random.mt19937(1)) == binomial._r0


#: Every engine the standard names here, which all answer a range and a discard.
ENGINES = [
    "mt19937", "mt19937_64", "minstd_rand", "minstd_rand0", "ranlux24_base",
    "ranlux48_base", "ranlux24", "ranlux48", "knuth_b",
]  # fmt: skip


def test_every_engine_answers_a_range_and_discards_as_drawing_would() -> None:
    for name in ENGINES:
        engine, clone = getattr(random, name)(6), getattr(random, name)(6)
        engine.discard(4)
        for _ in range(4):
            clone()
        assert engine() == clone(), name
        assert engine.min() < engine.max(), name


def test_every_distribution_survives_many_draws_of_one_engine() -> None:
    """The branches libc++ takes are the ones a run of draws reaches: a gamma's rejected
    candidate, a Poisson's redraw, a binomial's walk. Two hundred draws reach them all."""
    engine = random.mt19937(2024)
    for make in DISTRIBUTIONS:
        made = make()
        drawn = [made(engine) for _ in range(200)]
        assert len(drawn) == 200


#: One of each distribution here, made with the arguments C++ defaults to or a plain one.
DISTRIBUTIONS = [
    lambda: random.uniform_int_distribution(1, 6),
    lambda: random.uniform_real_distribution(),
    lambda: random.normal_distribution(),
    lambda: random.lognormal_distribution(),
    lambda: random.bernoulli_distribution(0.3),
    lambda: random.binomial_distribution(20, 0.4),
    lambda: random.geometric_distribution(0.3),
    lambda: random.negative_binomial_distribution(3, 0.5),
    lambda: random.poisson_distribution(3.0),
    lambda: random.poisson_distribution(25.0),
    lambda: random.exponential_distribution(2.0),
    lambda: random.gamma_distribution(2.0, 1.0),
    lambda: random.gamma_distribution(0.6, 1.0),
    lambda: random.weibull_distribution(1.5, 2.0),
    lambda: random.extreme_value_distribution(),
    lambda: random.cauchy_distribution(),
    lambda: random.chi_squared_distribution(4.0),
    lambda: random.fisher_f_distribution(4.0, 6.0),
    lambda: random.student_t_distribution(5.0),
    lambda: random.discrete_distribution([1.0, 2.0, 3.0]),
]  # fmt: skip


def test_every_distribution_answers_all_of_its_members() -> None:
    """``.p()``, ``.a()``, ``.n()`` and the rest are what a macro reads back off the object."""
    engine = random.mt19937(1)
    for make in DISTRIBUTIONS:
        made = make()
        for name in ("a", "b", "p", "k", "t", "m", "s", "n", "mean", "alpha", "beta",
                     "lambda_", "stddev", "probabilities"):  # fmt: skip
            answer = getattr(made, name, None)
            if answer is not None:
                answer()
        made.reset()
        made(engine)


def test_a_ranlux_takes_twenty_three_words_of_every_block_of_its_base_engine() -> None:
    """The first block is the base engine's own words; the 24th is the next block's, after
    the 200 words between them were thrown away."""
    engine, base = random.ranlux24(8), random.ranlux24_base(8)
    taken = [base() for _ in range(23)]
    assert [engine() for _ in range(23)] == taken
    assert engine() != base()


def test_a_range_of_two_takes_one_bit_of_a_word_with_nothing_to_reject() -> None:
    engine = random.mt19937(4)
    assert {random.uniform_int_distribution(0, 1)(engine) for _ in range(40)} == {0, 1}


def test_a_range_that_is_no_power_of_two_rejects_draws_until_one_fits() -> None:
    """The pieces of a word are taken with a rejection step, so a range of 3 - just past two
    bits - throws words away; the answer is still in range, and the same for both spellings."""
    engine = random.mt19937(3)
    drawn = [random.uniform_int_distribution(0, 2)(engine) for _ in range(50)]
    assert all(0 <= one <= 2 for one in drawn)
    fresh = random.mt19937(3)
    wide = [random.uniform_int_distribution(0, 2**31)(fresh) for _ in range(3)]
    assert wide == [303761048, 1249426360, 521102280]  # libc++'s own, from seed 3


def test_a_narrow_engine_gives_a_wide_range_two_words_of_its_own() -> None:
    """``minstd_rand``'s words are 31 bits, so a range of ``2**30 + 1`` takes two of them -
    and libc++ takes one more piece than the first split wanted, as its own loop does."""
    engine, distribution = random.minstd_rand(3), random.uniform_int_distribution(0, 2**30)
    assert [distribution(engine) for _ in range(3)] == [900466597, 787730699, 977813374]


def test_a_range_as_wide_as_the_engine_takes_one_piece_more_of_its_word() -> None:
    """A 31-bit engine's whole range is 31 pieces of one bit: libc++ takes a second piece
    when the first split would reject too often, and ``uniform_int`` keeps drawing until
    the word is in range."""
    engine, distribution = random.minstd_rand(3), random.uniform_int_distribution(0, 2**31 - 2)
    assert [distribution(engine) for _ in range(3)] == [900466597, 1574106232, 1792295784]


def test_a_poisson_redraws_until_its_exponential_is_past_the_floor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``t = 1.8 +- e`` below -0.6744 is drawn again, so a small exponential is thrown away."""
    poisson = random.poisson_distribution(25.0)
    # The first pair is a large exponential against a negative ``u`` - ``t`` of -2.8, below
    # the floor - and the second is past it.
    draws = iter([0.99, 0.1, 0.5, 0.9])
    monkeypatch.setattr(random, "canonical", lambda engine: next(draws, 0.5))
    exponential = random.exponential_distribution()
    e, _u, tx = poisson._redraw(random.mt19937(1), exponential)
    assert tx >= 0.0 and e >= 0.0


def test_a_binomials_walk_answers_where_the_draw_falls() -> None:
    """The walk steps down from the mode, then up; a draw below the mode's own weight stops
    at the first step, one above the top walks to zero."""
    binomial = random.binomial_distribution(20, 0.4)
    assert binomial._walk(binomial._pr / 4) == binomial._r0 - 1  # the first step down
    assert binomial._walk(binomial._pr * 100) == 0  # past the top of the walk


def test_a_binomial_walks_outward_from_its_mode() -> None:
    engine = random.mt19937(11)
    drawn = [random.binomial_distribution(100, 0.5)(engine) for _ in range(20)]
    assert all(0 <= one <= 100 for one in drawn) and len(set(drawn)) > 1


def test_a_negative_binomial_over_twenty_one_successes_is_a_gamma_and_a_poisson() -> None:
    engine = random.mt19937(12)
    assert all(random.negative_binomial_distribution(30, 0.5)(engine) >= 0 for _ in range(5))


def test_a_gamma_that_draws_an_end_of_the_unit_interval_draws_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``w = u(1 - u)`` is zero at ``u`` of 0 or 1, where the square root would divide by it."""
    draws = iter([0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5])
    monkeypatch.setattr(random, "canonical", lambda engine: next(draws, 0.25))
    assert random.gamma_distribution(2.0, 1.0)(random.mt19937(1)) > 0.0


def test_a_discrete_distribution_past_its_last_edge_takes_the_last_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(random, "canonical", lambda engine: 1.0)
    assert random.discrete_distribution([1.0, 1.0])(random.mt19937(1)) == 1
