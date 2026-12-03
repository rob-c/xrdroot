"""What the generators and distributions are held to, with no ROOT anywhere.

Three things vouch for a stream. The Mersenne Twister is the reference MT19937,
so its first words are pinned for three seeds - numbers NumPy's own legacy
generator and go-hep's ``rrand`` agree on - and a stream that produces them is
MT19937 and nothing else. Every draw made ``n`` at a time is the draws ``n``
one-number calls would make, in every mixture, which is what says the
vectorised paths are the same generator and not a similar one. And the state -
``state``, ``set_state``, ``get_seed``, pickling - reports the generator where
the draws handed out left it, never where the ones made ahead did.
"""

from __future__ import annotations

import math
import pickle

import numpy as np
import pytest

from pyrandom import MersenneTwister, Random, Ranlux, Tausworthe, histogram, landau, libm

#: go-hep's ``TestMT19937Golden``: the first five words for three seeds.
GOLDEN_WORDS = {
    1: [1791095845, 4282876139, 3093770124, 4005303368, 491263],
    12345: [3992670690, 3823185381, 1358822685, 561383553, 789925284],
    4357: [4293858116, 699692587, 1213834231, 4068197670, 994957275],
}

SEEDS = [1, 42, 4357, 12345, 987654321, 2**31 + 5, 2**32 - 1]


def test_the_mersenne_twister_is_the_reference_one():
    for seed, words in GOLDEN_WORDS.items():
        drawn = (MersenneTwister(seed).random(5) * 2**32).astype(np.int64).tolist()
        assert drawn == words


@pytest.mark.parametrize("made", [Random, Ranlux, Tausworthe, MersenneTwister])
def test_a_stream_is_repeatable_from_its_seed(made):
    assert np.array_equal(made(11).random(50), made(11).random(50))


def mixed(generator, count):
    """The next ``count`` draws, taken in every mixture of one at a time and n at a time."""
    parts = [generator.random(7), np.array([generator.random() for _ in range(40)])]
    parts += [generator.random(0), generator.random(3000), generator.random(1)]
    made = sum(len(part) for part in parts)
    return np.concatenate([*parts, generator.random(count - made)])


@pytest.mark.parametrize("made", [Random, Ranlux, Tausworthe, MersenneTwister])
@pytest.mark.parametrize("seed", SEEDS[:4])
def test_n_at_a_time_is_n_one_at_a_time(made, seed):
    assert np.array_equal(mixed(made(seed), 4000), made(seed).random(4000))


@pytest.mark.parametrize("made", [Random, Ranlux, Tausworthe, MersenneTwister])
def test_every_draw_is_inside_the_open_unit_interval(made):
    drawn = made(2024).random(20_000)
    assert np.all((drawn > 0) & (drawn < 1)) and len(np.unique(drawn)) > 19_000


def test_the_numbers_look_like_their_names():
    r = MersenneTwister(1)
    g = r.gaus(10.0, 2.0, n=200_000)
    assert abs(g.mean() - 10) < 0.02 and abs(g.std() - 2) < 0.02
    assert abs(r.exp(3.0, n=100_000).mean() - 3.0) < 0.05
    assert abs(r.uniform(0.0, 2.0, n=100_000).mean() - 1.0) < 0.02
    counts = r.poisson(9.0, n=50_000)
    assert abs(counts.mean() - 9.0) < 0.05 and abs(counts.var() - 9.0) < 0.1


def test_the_gaussian_pair_is_two_independent_normals():
    first, second = MersenneTwister(7).normal_pair(50_000)
    assert abs(first.mean()) < 0.02 and abs(second.mean()) < 0.02
    assert abs(np.corrcoef(first, second)[0, 1]) < 0.02


def test_a_landau_number_is_the_tables_median_often_enough():
    assert len(landau.TABLE) == 982
    drawn = MersenneTwister(3).landau(n=100_000)
    assert abs(np.median(drawn) - landau.TABLE[499]) < 0.06


def test_a_sphere_is_a_sphere():
    x, y, z = MersenneTwister(5).sphere(2.0, n=20_000)
    assert np.allclose(x * x + y * y + z * z, 4.0)
    assert abs(np.mean(z)) < 0.05


def test_a_binomial_count_is_the_trials_that_came_out_at_or_below_the_probability():
    counts = MersenneTwister(9).binomial(20, 0.25, n=20_000)
    assert abs(counts.mean() - 5.0) < 0.1


@pytest.mark.parametrize("made", [Random, Ranlux, Tausworthe, MersenneTwister])
def test_the_state_round_trip_reports_where_the_handed_out_draws_left_it(made):
    r = made(31)
    r.random(10)
    state = r.state
    first = r.random(5)
    r.set_state(state)
    assert np.array_equal(r.random(5), first)
    r.set_state(state)
    assert pickle.loads(pickle.dumps(r)).random(5).tolist() == first.tolist()


@pytest.mark.parametrize("made", [Random, Ranlux, Tausworthe, MersenneTwister])
def test_a_seed_of_zero_is_unrepeatable(made):
    assert not np.array_equal(made(0).random(50), made(0).random(50))


def test_a_histograms_bins_are_sampled_in_proportion():
    drawn = MersenneTwister(13).from_distribution([1.0, 3.0, 0.0, 4.0], (0.0, 4.0), n=40_000)
    counts, _ = np.histogram(drawn, bins=4, range=(0.0, 4.0))
    assert counts.tolist() == pytest.approx([5000, 15000, 0, 20000], rel=0.06)
    lows, widths = histogram.bins((0.0, 4.0), 4)
    assert lows.tolist() == [0.0, 1.0, 2.0, 3.0] and widths.tolist() == [1.0] * 4


def test_libm_is_the_c_library_to_the_last_bit():
    values = np.linspace(-20.0, 2.0, 5001)
    assert np.array_equal(libm.exp(values), np.array([math.exp(v) for v in values]))
    assert libm.log(np.array([1.0, 2.0, 10.0])).tolist() == [
        math.log(1.0),
        math.log(2.0),
        math.log(10.0),
    ]


def test_a_parameter_of_the_wrong_shape_is_refused_by_name():
    with pytest.raises(ValueError, match="one number"):
        MersenneTwister(1).poisson([1.0, 2.0])
    with pytest.raises(TypeError, match="whole number"):
        MersenneTwister(1).random(2.5)
    with pytest.raises(ValueError, match="NaN"):
        MersenneTwister(1).poisson(float("nan"))


@pytest.mark.parametrize("top", [10, -1, 2**32 + 7])
def test_a_whole_number_drawn_alone_is_the_one_an_array_would_hold(top):
    """One ``integer`` is worked out in plain Python, many in NumPy: the same product of
    the draw and the top taken modulo 2^32, cut to a whole number, either way."""
    many, ones = MersenneTwister(11), MersenneTwister(11)
    assert many.integer(top, n=500).tolist() == [ones.integer(top) for _ in range(500)]
