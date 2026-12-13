"""The generators behind TUnuran, each against the distribution it is to make numbers of.

A seeded generator makes the numbers, so a test gives the same answer every time; the limits are
those of a Kolmogorov or a chi-square test that a right generator passes but once in thousands.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable, Sequence
from itertools import pairwise
from typing import Any

import pytest

from xrdroot.unuran import (
    AliasTable,
    Binned,
    GuideTable,
    HitAndRun,
    Interpolated,
    Inverse,
    Polygon,
    Rectangle,
    RejectionInversion,
    SetupError,
    Smoothed,
    SmoothedRows,
    Tangents,
    probabilities,
)
from xrdroot.unuran.setup import derivative_of

EVERYWHERE = (-math.inf, math.inf)


def uniform(seed: int = 4) -> Callable[[], float]:
    return random.Random(seed).random


def normal(mean: float = 0.0, sigma: float = 1.0) -> Callable[[float], float]:
    return lambda x: math.exp(-0.5 * ((x - mean) / sigma) ** 2)


def normal_cdf(mean: float = 0.0, sigma: float = 1.0) -> Callable[[float], float]:
    return lambda x: 0.5 * math.erfc((mean - x) / sigma / math.sqrt(2.0))


def distance(make: Callable[[], float], cdf: Callable[[float], float], count: int = 4000) -> float:
    """Kolmogorov's distance, times the root of how many: over 2 but once in three thousand."""
    found = sorted(make() for _ in range(count))
    far = max(max(cdf(x) - i / count, (i + 1) / count - cdf(x)) for i, x in enumerate(found))
    return far * math.sqrt(count)


def excess(make: Callable[[], int], mass: Callable[[int], float], count: int = 4000) -> float:
    """The chi-square a degree of freedom, of the integers expected five times or more."""
    found = Counter(make() for _ in range(count))
    tested = [k for k in range(-20, 400) if mass(k) * count > 5.0]
    off = sum((found[k] - count * mass(k)) ** 2 / (count * mass(k)) for k in tested)
    return off / len(tested)


HATS: list[tuple[str, Callable[..., Any]]] = [
    ("tdr", Tangents), ("tdr, c = 0", lambda *a, **k: Tangents(*a, c=0.0, **k)), ("arou", Polygon),
]  # fmt: skip
hats = pytest.mark.parametrize("hat", [made for _, made in HATS], ids=[name for name, _ in HATS])


@hats
@pytest.mark.parametrize("center", [0.0, 1.0, 10.0])
def test_a_hat_makes_normal_numbers_from_wherever_it_is_begun(hat: Any, center: float) -> None:
    made = hat(normal(1.0, 2.0), uniform(), domain=EVERYWHERE, center=center)
    assert distance(made, normal_cdf(1.0, 2.0)) < 2.0
    assert made.squeeze >= 0.99 * made.area


@hats
def test_a_hat_over_part_of_a_density_stays_in_its_domain(hat: Any) -> None:
    made = hat(lambda x: math.exp(-x), uniform(), domain=(0.0, 3.0))
    assert distance(made, lambda x: math.expm1(-x) / math.expm1(-3.0)) < 2.0


@hats
def test_a_hat_over_a_density_with_one_endless_tail(hat: Any) -> None:
    made = hat(lambda x: math.exp(-x), uniform(), domain=(0.0, math.inf), center=0.0)
    assert distance(made, lambda x: -math.expm1(-x)) < 2.0


@hats
def test_a_hat_over_a_density_that_is_flat(hat: Any) -> None:
    made = hat(lambda x: 2.0, uniform(), domain=(1.0, 5.0))
    assert distance(made, lambda x: (x - 1.0) / 4.0) < 2.0


@hats
def test_a_hat_stops_where_the_domain_goes_on_past_the_density(hat: Any) -> None:
    made = hat(lambda x: float(0.0 <= x <= 1.0), uniform(), domain=(-1.0, 2.0), center=0.5)
    assert distance(made, lambda x: x) < 2.0


@hats
def test_a_hat_finds_a_narrow_peak(hat: Any) -> None:
    made = hat(normal(0.3, 0.01), uniform(), domain=EVERYWHERE, center=0.0)
    assert distance(made, normal_cdf(0.3, 0.01)) < 2.0


@pytest.mark.parametrize("hat", [Tangents, Polygon])
def test_a_cauchy_density_is_concave_under_the_root(hat: Any) -> None:
    made = hat(lambda x: 1.0 / (1.0 + x * x), uniform(), domain=EVERYWHERE)
    assert distance(made, lambda x: 0.5 + math.atan(x) / math.pi) < 2.0


@hats
def test_a_hat_refuses_two_peaks_and_a_density_of_nothing(hat: Any) -> None:
    two = lambda x: normal()(x) + normal(9.0)(x)  # noqa: E731
    with pytest.raises(SetupError, match=r"concave|convex"):
        hat(two, uniform(), domain=EVERYWHERE)
    with pytest.raises(SetupError, match="zero wherever"):
        hat(lambda x: 0.0, uniform(), domain=EVERYWHERE)


@hats
def test_a_hat_refuses_a_density_of_no_finite_area(hat: Any) -> None:
    with pytest.raises(SetupError, match=r"no finite (area|polygon)"):
        hat(lambda x: 1.0, uniform(), domain=EVERYWHERE)


def test_the_tangents_are_only_under_two_transformations_and_stop_at_so_many() -> None:
    with pytest.raises(SetupError, match="not c = 1"):
        Tangents(normal(), uniform(), domain=EVERYWHERE, c=1.0)
    assert Tangents(normal(), uniform(), domain=EVERYWHERE, most=5).intervals < 40
    assert Polygon(normal(), uniform(), domain=EVERYWHERE, most=5).segments < 40


def test_a_hat_makes_the_numbers_with_a_slope_it_is_given() -> None:
    slope = lambda x: -x * normal()(x)  # noqa: E731
    for hat in (Tangents, Polygon):
        assert distance(hat(normal(), uniform(), domain=EVERYWHERE, slope=slope),
                        normal_cdf()) < 2.0  # fmt: skip
    assert derivative_of(normal())(0.5) == pytest.approx(slope(0.5), rel=1e-9)


def test_an_inverse_is_exact_wherever_the_domain_ends() -> None:
    cdf = normal_cdf(40.0)
    assert distance(Inverse(cdf, uniform(), domain=EVERYWHERE), cdf, 1000) < 2.0
    below = normal_cdf(-40.0)
    assert distance(Inverse(below, uniform(), domain=EVERYWHERE), below, 1000) < 2.0
    middle = Inverse(normal_cdf(), lambda: 0.5, domain=(-1.0, 1.0))
    assert middle() == pytest.approx(0.0, abs=1e-15)
    with pytest.raises(SetupError, match="does not rise"):
        Inverse(lambda x: 0.5, uniform(), domain=(0.0, 1.0))


BOTH = [EVERYWHERE, EVERYWHERE]


def turned(x: Sequence[float]) -> float:
    return math.exp(-0.5 * x[0] ** 2 - 0.5 * ((x[1] - 1.0) / 2.0) ** 2)


def test_a_rectangle_round_the_ratios_makes_points_of_two_variables() -> None:
    made = Rectangle(turned, uniform(), domain=BOTH, center=[0.0, 0.0])
    points = [made() for _ in range(4000)]
    for axis, cdf in enumerate((normal_cdf(), normal_cdf(1.0, 2.0))):
        assert distance(iter([point[axis] for point in points]).__next__, cdf) < 2.0
    # the region's own volume is the density's integral over d + 1
    assert made.volume > 2.0 * math.pi * 2.0 / 3.0


def test_a_rectangle_keeps_to_the_domain() -> None:
    made = Rectangle(lambda x: normal()(x[0]), uniform(), domain=[(0.5, 1.0)], center=[0.75])
    first, last = normal_cdf()(0.5), normal_cdf()(1.0)
    assert distance(lambda: made()[0], lambda x: (normal_cdf()(x) - first) / (last - first)) < 2.0


def test_a_walk_in_the_ratios_has_the_density_in_the_long_run() -> None:
    made = HitAndRun(turned, uniform(), domain=BOTH, center=[0.0, 0.0], thinning=3, burnin=50)
    points = [made() for _ in range(8000)]
    means = [sum(point[axis] for point in points) / len(points) for axis in (0, 1)]
    squares = [sum(point[axis] ** 2 for point in points) / len(points) for axis in (0, 1)]
    # points that depend on one another tell less than as many that do not: a twentieth is
    # some four standard deviations of the first's mean
    assert means == pytest.approx([0.0, 1.0], abs=0.1)
    assert squares == pytest.approx([1.0, 5.0], rel=0.1)


def test_a_walk_widens_a_rectangle_that_the_region_turns_out_to_reach_past() -> None:
    made = HitAndRun(turned, uniform(), domain=BOTH, center=[0.0, 0.0])
    whole = made.top, [*made.sides]
    made.top, made.sides = 0.6 * made.top, [(0.1 * low, 0.1 * high) for low, high in made.sides]
    for _ in range(200):
        made()
    assert made.top > 0.9 * whole[0]
    for (low, high), (first, last) in zip(made.sides, whole[1], strict=True):
        assert low < 0.5 * first and high > 0.5 * last


def test_a_walk_goes_between_two_peaks_as_often_as_it_should() -> None:
    """The search for the rectangle's sides finds one peak's; a try along a whole side of the
    domain still finds the other. Half the points belong to each, within 0.018 for ROOT's walk
    of as many (the spread over forty seeds), and the same for this one."""

    def peaks(x: Sequence[float]) -> float:
        return sum(math.exp(-sum((each - at) ** 2 for each in x) / 0.01) for at in (1 / 3, 2 / 3))

    made = HitAndRun(peaks, uniform(), domain=[(0.0, 1.0)] * 2, center=[0.0, 0.0])
    points = [made() for _ in range(100000)]
    assert sum(x + y < 1.0 for x, y in points) / 100000 == pytest.approx(0.5, abs=0.06)
    crossed = sum((a[0] + a[1] < 1.0) != (b[0] + b[1] < 1.0) for a, b in pairwise(points))
    assert crossed > 1000


@pytest.mark.parametrize("engine", [Rectangle, HitAndRun])
def test_the_ratios_of_a_density_that_is_zero_at_the_center(engine: Any) -> None:
    made = engine(lambda x: normal()(x[0]) * max(0.0, x[1]), uniform(),
                  domain=[(-2.0, 2.0), (0.0, 1.0)], center=[0.0, 0.0])  # fmt: skip
    points = [made() for _ in range(4000)]
    assert sum(abs(x) for x, _ in points) / 4000 == pytest.approx(0.7228, abs=0.05)
    assert sum(y for _, y in points) / 4000 == pytest.approx(2.0 / 3.0, abs=0.03)


def test_the_ratios_need_a_center_in_the_density_and_a_region_with_edges() -> None:
    with pytest.raises(SetupError, match="zero wherever"):
        Rectangle(lambda x: 0.0, uniform(), domain=BOTH, center=[0.0, 0.0])
    with pytest.raises(SetupError, match="no bounding rectangle"):
        Rectangle(lambda x: 1.0, uniform(), domain=[EVERYWHERE], center=[0.0])


def poisson(mu: float) -> Callable[[int], float]:
    return lambda k: math.exp(k * math.log(mu) - mu - math.lgamma(k + 1)) if k >= 0 else 0.0


@pytest.mark.parametrize("mu", [0.3, 5.0, 80.0])
def test_the_three_ways_to_integers_make_poisson_ones(mu: float) -> None:
    mass = poisson(mu)
    first, values = probabilities(mass, int(mu), (0, math.inf))
    assert math.fsum(values) == pytest.approx(1.0, abs=1e-12)
    for made in (
        GuideTable(values, uniform(), first), AliasTable(values, uniform(), first),
        RejectionInversion(mass, uniform(), int(mu), (0, math.inf)),
    ):  # fmt: skip
        assert excess(made, mass) < 2.0


def test_integers_of_a_flat_and_of_a_falling_probability() -> None:
    flat = lambda k: 0.1 if 3 <= k <= 12 else 0.0  # noqa: E731
    assert excess(RejectionInversion(flat, uniform(), 5, (3, 12)), flat) < 2.0
    falling = lambda k: 0.2 * 0.8**k if k >= 0 else 0.0  # noqa: E731
    assert excess(RejectionInversion(falling, uniform(), 0, (0, math.inf)), falling) < 2.0
    broad = lambda k: max(0.0, 1.0 - max(0, abs(k) - 8) / 8.0) / 25.0  # noqa: E731
    assert excess(RejectionInversion(broad, uniform(), 0, (-20, 20)), broad) < 2.0


def test_integers_that_end_at_once_where_the_domain_goes_on() -> None:
    cliff = lambda k: 0.04 if abs(k) <= 12 else 0.0  # noqa: E731
    for domain in ((-20, 100), (-20, math.inf), (-12, 13)):
        assert excess(RejectionInversion(cliff, uniform(), 0, domain), cliff) < 2.0
    alone = RejectionInversion(lambda k: float(k == 3), uniform(), 3, (0, 9))
    assert {alone() for _ in range(20)} == {3}


def test_integers_there_are_none_of_are_refused() -> None:
    for values in ([], [0.0, 0.0], [0.5, -0.5, 1.0]):
        with pytest.raises(SetupError, match="non-negative"):
            GuideTable(values, uniform())
        with pytest.raises(SetupError, match="non-negative"):
            AliasTable(values, uniform())
    with pytest.raises(SetupError, match="mode is zero"):
        RejectionInversion(lambda k: 0.0, uniform(), 0, (0, 9))
    with pytest.raises(SetupError, match="do not fall off"):
        RejectionInversion(lambda k: 1.0, uniform(), 0, (0, math.inf))


def test_a_sample_is_smoothed_to_what_it_may_be_of() -> None:
    draw = uniform(9)
    sample = [draw() + draw() + draw() - 1.5 for _ in range(200)]
    mean = sum(sample) / len(sample)
    spread = math.sqrt(sum((x - mean) ** 2 for x in sample) / (len(sample) - 1))
    made = Smoothed(sample, uniform())
    assert distance(made, normal_cdf(mean, math.hypot(spread, made.window))) < 4.0
    narrow = Smoothed(sample, uniform(), smoothing=0.0)
    assert {round(narrow(), 9) for _ in range(50)} <= {round(x, 9) for x in sample}


def test_a_smoothed_sample_keeps_its_variance_if_asked() -> None:
    sample = [0.0, 1.0, 2.0, 4.0, 7.0, 11.0]
    mean = sum(sample) / 6.0
    made = Smoothed(sample, uniform(), corrected=True)
    found = [made() for _ in range(8000)]
    middle = sum(found) / len(found)
    variance = sum((x - mean) ** 2 for x in sample) / 5.0
    assert middle == pytest.approx(mean, abs=0.2)
    assert sum((x - middle) ** 2 for x in found) / len(found) == pytest.approx(variance, rel=0.2)


def test_a_sample_of_one_value_but_for_one_is_smoothed_by_its_deviation() -> None:
    sample = [1.0] * 9 + [2.0]
    assert Smoothed(sample, uniform()).window > 0.0


def test_rows_are_smoothed_along_the_way_they_lie() -> None:
    draw = random.Random(3)
    rows = [[x := draw.gauss(0.0, 1.0), 2.0 * x + draw.gauss(0.0, 0.1)] for _ in range(300)]
    made = SmoothedRows(rows, uniform())
    found = [made() for _ in range(4000)]
    off = [y - 2.0 * x for x, y in found]
    assert made.window > 0.0
    assert math.sqrt(sum(x * x for x in off) / len(off)) < 0.2


def test_a_sample_is_joined_by_lines() -> None:
    made = Interpolated([4.0, 0.0, 1.0], uniform())
    cdf = lambda x: 0.5 * x if x < 1.0 else 0.5 + (x - 1.0) / 6.0  # noqa: E731
    assert distance(made, cdf) < 2.0


def test_a_histogram_gives_its_bins_by_their_contents() -> None:
    made = Binned([1.0, 0.0, 3.0], 0.0, 3.0, uniform())
    cdf = lambda x: 0.25 * min(x, 1.0) + 0.75 * max(x - 2.0, 0.0)  # noqa: E731
    assert distance(made, cdf) < 2.0


def test_samples_of_too_little_are_refused() -> None:
    with pytest.raises(SetupError, match="two values or more"):
        Interpolated([1.0], uniform())
    with pytest.raises(SetupError, match="not positive definite"):
        SmoothedRows([[1.0, 1.0], [2.0, 2.0], [3.0, 3.0]], uniform())
    for contents in ([], [0.0], [1.0, -1.0, 5.0]):
        with pytest.raises(SetupError, match="none negative"):
            Binned(contents, 0.0, 1.0, uniform())
    for sample in ([], [1.0]):
        with pytest.raises(SetupError):
            Smoothed(sample, uniform())
        with pytest.raises(SetupError):
            SmoothedRows([sample], uniform())
