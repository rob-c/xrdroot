"""``TRandom3``: ROOT's stream, by the published reference algorithm."""

import pickle

import numpy as np
import pytest

from pyfoam import TRandom3

from .reference_mt import stream


@pytest.mark.parametrize("seed", [4357, 1, 12345, 2**31 + 7])
@pytest.mark.parametrize("count", [10, 1000])
def test_the_stream_is_the_reference_mersenne_twister(seed: int, count: int) -> None:
    values = TRandom3(seed).rndm(count)
    assert list(values) == pytest.approx(stream(seed, count), rel=0.0, abs=0.0)


def test_single_draws_match_the_reference_one_at_a_time() -> None:
    generator = TRandom3(4357)
    assert [generator.rndm() for _ in range(50)] == pytest.approx(stream(4357, 50), abs=0.0)


def test_the_draws_are_never_zero_and_never_one() -> None:
    values = TRandom3(4357).rndm(500000)
    assert values.min() > 0.0
    assert values.max() < 1.0


def test_a_zero_seed_is_not_repeatable() -> None:
    first = TRandom3(0).rndm(100)
    second = TRandom3(0).rndm(100)
    assert not np.array_equal(first, second)


def test_set_seed_restarts_the_stream() -> None:
    generator = TRandom3(4357)
    first = generator.rndm(10)
    generator.SetSeed(4357)
    assert np.array_equal(generator.rndm(10), first)


def test_a_seed_out_of_range_is_refused() -> None:
    with pytest.raises(ValueError, match="unsigned 64-bit"):
        TRandom3(-1)
    with pytest.raises(ValueError, match="unsigned 64-bit"):
        TRandom3(2**64)


def test_the_state_round_trips_and_takes_the_stream_with_it() -> None:
    generator = TRandom3(4357)
    generator.rndm(37)
    state = generator.state
    rest = generator.rndm(1000)
    other = TRandom3(1)
    other.set_state(state)
    assert np.array_equal(other.rndm(1000), rest)


def test_the_state_pickle_round_trips() -> None:
    generator = TRandom3(4357)
    generator.rndm(37)
    restored = pickle.loads(pickle.dumps(generator))
    assert np.array_equal(restored.rndm(100), generator.rndm(100))


def test_get_seed_answers_the_next_word_of_state() -> None:
    generator = TRandom3(4357)
    assert generator.GetSeed() == 4357
    generator.rndm()
    assert generator.GetSeed() != 4357


def test_rndm_refuses_a_negative_count() -> None:
    with pytest.raises(ValueError, match="cannot be -3"):
        TRandom3(4357).rndm(-3)


def test_rndm_array_and_single_draws_are_the_same_stream() -> None:
    batched = TRandom3(999).RndmArray(20)
    generator = TRandom3(999)
    singles = [generator.Rndm() for _ in range(20)]
    assert list(batched) == singles
    assert singles[0] > 0.0
