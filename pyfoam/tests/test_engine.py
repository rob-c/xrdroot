"""The engine: a foam follows its density, and refuses what it cannot build."""

import numpy as np
import pytest

from pyfoam import Foam, TRandom3
from pyfoam.densities import GaussianMixture

#: The mixture the whole suite samples: two bumps in the unit square.
MIX = GaussianMixture([[0.3, 0.4], [0.7, 0.6]], [0.08, 0.12])

#: How far the Monte-Carlo answers may sit from the analytic ones, in
#: standard errors of the estimate: a foam that samples as well as FOAM
#: should stays inside a few of them.
SIGMAS = 4.0


def test_root_s_defaults_are_the_construction_defaults() -> None:
    foam = Foam(MIX, 2, TRandom3(4357))
    assert foam.n_cells == 1000
    assert foam.n_sampl == 200
    assert foam.n_bin == 8
    assert foam.ev_per_bin == 25
    assert foam.opt_drive == 2
    assert foam.opt_rej == 1
    assert foam.max_wt_rej == pytest.approx(1.1)


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"dim": 0}, "at least one dimension"),
        ({"n_sampl": 0}, "one exploration point"),
        ({"n_bin": 0}, "one histogram bin"),
        ({"opt_drive": 3}, "driver is 1"),
    ],
)
def test_settings_root_cannot_build_with_are_refused(kwargs: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Foam(MIX, kwargs.pop("dim", 2), TRandom3(4357), **kwargs)


def test_a_density_that_is_nowhere_positive_is_refused() -> None:
    flat = Foam(lambda points: np.zeros(len(points)), 2, TRandom3(4357))
    with pytest.raises(ValueError, match="nothing to generate from"):
        flat.initialize()


def test_a_parallel_density_that_cannot_be_sent_to_a_worker_is_refused() -> None:
    with pytest.raises(ValueError, match="picklable"):
        Foam(lambda points: points[:, 0], 1, TRandom3(4357), workers=2, executor="processes")


def test_a_worker_count_below_zero_is_refused() -> None:
    with pytest.raises(ValueError, match="at once"):
        Foam(MIX, 2, TRandom3(4357), workers=-1)


def test_an_executor_that_is_not_one_of_the_two_is_refused() -> None:
    with pytest.raises(ValueError, match="threads"):
        Foam(MIX, 2, TRandom3(4357), workers=2, executor="greenlets")


def test_the_built_foam_estimate_the_integral_of_its_density() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=500)
    foam.initialize()
    # the root cell's estimate is a stratified MC estimate refined by every cut;
    # a 500-cell foam in two dimensions sits within a few per mille of the truth
    assert foam.build_integral() == pytest.approx(MIX.integral(), rel=0.02)


def test_events_follow_the_density_by_its_marginal() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=500)
    foam.initialize()
    points, weights = foam.make_events(200000)
    # almost every event weighs one; the few whose density passed their
    # cell's primary estimate carry the overflow weight ROOT gives them too
    assert np.all(weights >= 1.0)
    assert np.mean(weights == 1.0) > 0.99
    for axis in (0, 1):
        ordered = np.sort(points[:, axis])
        cdf = MIX.marginal_cdf(axis, ordered)
        below = np.arange(0, len(ordered)) / len(ordered)
        above = np.arange(1, len(ordered) + 1) / len(ordered)
        distance = max(np.max(np.abs(cdf - below)), np.max(np.abs(cdf - above)))
        assert distance < 1.95 / np.sqrt(len(ordered))


def test_weighted_events_follow_the_density_by_their_moments() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=500, opt_rej=0)
    foam.initialize()
    points, weights = foam.make_events(200000)
    for axis in (0, 1):
        mean = float(points[:, axis] @ weights) / float(np.sum(weights))
        spread = np.sqrt(
            float(((points[:, axis] - mean) ** 2) @ weights) / float(np.sum(weights)))
        error = spread / np.sqrt(len(points))
        assert abs(mean - MIX.expected_x(axis)) < SIGMAS * error


def test_the_monte_carlo_integral_agrees_with_the_analytic_one() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=500)
    foam.initialize()
    foam.make_events(100000)
    result, error = foam.get_integ_mc()
    assert abs(result - MIX.integral()) < SIGMAS * error


def test_one_event_at_a_time_and_a_batch_have_the_same_distribution() -> None:
    slow = Foam(MIX, 2, TRandom3(123), n_cells=300)
    slow.initialize()
    singles = np.array([slow.make_event() for _ in range(60000)])
    batched = Foam(MIX, 2, TRandom3(456), n_cells=300)
    batched.initialize()
    points, _ = batched.make_events(60000)
    for axis in (0, 1):
        assert abs(singles[:, axis].mean() - points[:, axis].mean()) < 0.004
        assert abs(singles[:, axis].std() - points[:, axis].std()) < 0.004


def test_exact_batches_are_the_root_stream_event_for_event() -> None:
    serial = Foam(MIX, 2, TRandom3(777), n_cells=300)
    serial.initialize()
    one_by_one = np.array([serial.make_event() for _ in range(50)])
    same = Foam(MIX, 2, TRandom3(777), n_cells=300)
    same.initialize()
    batched, _ = same.make_events(50, exact=True)
    assert np.array_equal(batched, one_by_one)


def test_a_batch_spills_its_surplus_into_the_next_call() -> None:
    foam = Foam(MIX, 2, TRandom3(777), n_cells=200)
    foam.initialize()
    first, _ = foam.make_events(3)
    spent = foam.n_calls
    assert foam._spare is not None and len(foam._spare[0]) >= 3
    second, _ = foam.make_events(3)
    # every event of the second call came out of the first call's surplus,
    # so not one more density evaluation was spent on them
    assert foam.n_calls == spent
    assert first.shape == (3, 2)
    assert second.shape == (3, 2)


def test_the_weight_and_event_accessors_agree_after_generation() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=300)
    foam.initialize()
    assert foam.get_integ_mc() == (0.0, 0.0)
    assert foam.get_wt_params() == (0.0, 0.0, 0.0, 0.0)
    points, weights = foam.make_events(10000)
    count, mean, largest, spread = foam.get_wt_params()
    assert count >= 10000.0  # the rejected candidates count too
    assert largest >= mean
    assert spread >= 0.0
    assert np.array_equal(foam.mc_vect, points[-1])
    assert foam.mc_wt == weights[-1]


def test_a_zero_count_batch_is_empty() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=100)
    foam.initialize()
    points, weights = foam.make_events(0)
    assert points.shape == (0, 2)
    assert weights.shape == (0,)


def test_a_negative_count_is_refused() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=100)
    foam.initialize()
    with pytest.raises(ValueError, match="cannot be -5"):
        foam.make_events(-5)


def test_the_foam_reports_how_often_the_density_was_called() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=200)
    foam.initialize()
    calls = foam.n_calls
    assert calls > 0
    before = foam.n_calls
    foam.make_event()  # one event, however many candidates the rejection needed
    assert foam.n_calls > before


def test_high_dimensions_still_build() -> None:
    tall = GaussianMixture(
        [[0.2, 0.8, 0.5, 0.5, 0.5], [0.8, 0.2, 0.5, 0.5, 0.5]], 0.1)
    foam = Foam(tall, 5, TRandom3(4357), n_cells=400)
    foam.initialize()
    points, _weights = foam.make_events(20000)
    assert np.all(points >= 0.0) and np.all(points <= 1.0)
    assert abs(foam.get_integ_mc()[0] - tall.integral()) < 4 * foam.get_integ_mc()[1]


def test_events_stay_inside_the_unit_hypercube() -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=300)
    foam.initialize()
    points, _ = foam.make_events(50000)
    assert points.min() >= 0.0 and points.max() <= 1.0
