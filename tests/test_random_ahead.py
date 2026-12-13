"""What a generator's draws would make, worked out for a whole run before they are asked for.

The numbers have to be those ROOT's loop makes of the same draws, and the stream has to be
left where that loop leaves it: a table only saves the working out. So everything here is
done twice, once as the loop written out and once by the table, and compared bit by bit.
"""

from __future__ import annotations

import pickle

import pytest

from xrdroot.random import TRandom, TRandom1, TRandom2, TRandom3, gauss, trandom
from xrdroot.random.ahead import Ahead

GENERATORS = (TRandom, TRandom1, TRandom2, TRandom3)


def by_the_loop(generator, steps, make, again) -> float:
    """``do { x = ... } while (...)``, one draw at a time."""
    while True:
        made = make(*[getattr(generator, name.lower())(*given) for name, given in steps])
        if not again(made):
            return made


@pytest.mark.parametrize("kind", GENERATORS)
def test_normal_numbers_looked_up_are_those_made_one_by_one(kind) -> None:
    looked_up, made = kind(5), kind(5)
    for at in range(6 * trandom.SPARE):
        assert looked_up.gaus(1.0, 2.0) == float(
            gauss.fmuladd(2.0, gauss.one(made._next), 1.0)
        ), at
    assert looked_up.rndm() == made.rndm()


def test_normal_numbers_among_other_draws_come_from_the_draws_they_find() -> None:
    mixed, plain = TRandom3(9), TRandom3(9)
    for _ in range(2000):
        assert mixed.gaus() == gauss.one(plain._next)
        assert mixed.rndm() == plain.rndm()
        assert mixed.exp(2.0) == plain.exp(2.0)


def test_a_state_taken_between_two_looked_up_numbers_goes_on_from_there() -> None:
    generator = TRandom3(4)
    for _ in range(1000):
        generator.gaus()
    again = pickle.loads(pickle.dumps(generator))
    assert [again.gaus() for _ in range(3000)] == [generator.gaus() for _ in range(3000)]


def test_a_stream_begun_again_is_made_ahead_a_little_at_a_time_again() -> None:
    generator = TRandom3(4)
    first = [generator.gaus() for _ in range(5000)]
    assert generator._spare == trandom.MOST_SPARE
    generator.set_seed(4)
    assert (generator._spare, generator._normals) == (trandom.SPARE, 0)
    assert [generator.gaus() for _ in range(5000)] == first


LOOPS = {
    "two draws, seldom kept": (
        (("Exp", (0.02,)), ("Gaus", (0.0, 0.01))),
        lambda a, b: a + b,
        lambda x: (x <= 0.09) | (x >= 1.0),
    ),
    "a normal number in its tail": (
        (("Gaus", ()),), lambda a: a, lambda x: x < 3.2,
    ),
    "a normal number about a mean": (
        (("Gaus", (1.5,)),), lambda a: a * a, lambda x: (x > 0.001) & (x < 20.0),
    ),
    "uniform numbers of each kind": (
        (("Rndm", ()), ("Uniform", (3.0,)), ("Uniform", (-1.0, 2.0)), ("Uniform", ())),
        lambda a, b, c, d: a * b * c * d,
        lambda x: x < 4.0,
    ),
    "kept nearly always": (
        (("Gaus", (5.0, 1.0)),), lambda a: a, lambda x: x <= 0.0,
    ),
}  # fmt: skip


@pytest.mark.parametrize("name", LOOPS)
def test_a_rejection_loop_searched_for_ends_where_the_loop_does(name: str) -> None:
    steps, make, again = LOOPS[name]
    searched, looped = TRandom3(21), TRandom3(21)
    for at in range(150):
        assert searched.rejected(steps, make, again) == by_the_loop(looped, steps, make, again), at
        assert searched.rndm() == looped.rndm()


def test_a_search_goes_on_into_the_next_run_of_draws(monkeypatch) -> None:
    """Runs of a few draws each, so that tries lie across the ends of most of them."""
    monkeypatch.setattr(trandom, "SPARE", 7)
    monkeypatch.setattr(trandom, "MOST_SPARE", 7)
    steps, make, again = LOOPS["two draws, seldom kept"]
    searched, looped = TRandom3(2), TRandom3(2)
    for at in range(60):
        assert searched.rejected(steps, make, again) == by_the_loop(looped, steps, make, again), at
    assert searched.rndm() == looped.rndm()


def test_tries_left_at_the_end_of_a_run_are_made_where_they_start() -> None:
    """A try none of whose places is kept is followed to the run's end, and the place it
    would go on from is where the next has to start."""
    ahead = Ahead(TRandom3(1).rndm(500))
    steps = (("Rndm", ()),)
    assert ahead.search(0, steps, lambda a: a, lambda x: x < 2.0) == (None, 500)
    pair = (("Rndm", ()), ("Rndm", ()))
    assert ahead.search(1, pair, lambda a, b: a + b, lambda x: x < 3.0) == (None, 499)
    assert ahead.search(500, steps, lambda a: a, lambda x: x < 2.0) == (None, 500)
