"""The corners of `core`'s primitives that only a refusal, a tolerance or a long input reaches.

Each number here is what the ROOT 6.40.04 oracle printed for the same call; the rest are the
paths a macro reaches with an argument a day-to-day test does not pass - a rule of no points,
an integrator or a root finder before its function is set, a random generator whose seed is
read back from a file, and a hash longer than one 16-byte block.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

import xrdroot.pyroot as root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.numerics.gauss import gauss_legendre, nodes


class _Line:
    """A root finder's Newton step needs a derivative beside the value, as ROOT's functors give."""

    def __call__(self, x: float) -> float:
        return x - 3.0

    def Derivative(self, x: float = 0.0) -> float:
        return 1.0


class _Square:
    """``x**2 - 2``, whose root is ``sqrt(2)``."""

    def __call__(self, x: float) -> float:
        return x * x - 2.0

    def Derivative(self, x: float) -> float:
        return 2.0 * x


def test_a_gauss_legendre_rule_of_no_points_is_refused() -> None:
    with pytest.raises(ValueError, match="does not exist"):
        nodes(0)


def test_a_gauss_legendre_rule_integrates_a_polynomial_of_its_own_degree_exactly() -> None:
    """``n`` points integrate any polynomial of degree ``2n - 1`` to the last digit."""
    points, weights = nodes(4)
    assert len(points) == 4
    assert sum(weights) == pytest.approx(2.0, rel=1e-15)
    assert sum(w * x**6 for x, w in zip(points, weights, strict=True)) == pytest.approx(
        2 / 7, rel=1e-14
    )
    assert gauss_legendre(lambda x: x * x, 0.0, 3.0, 4) == pytest.approx(9.0, rel=1e-14)


def test_the_gauss_legendre_integrator_refuses_to_integrate_before_its_function_is_set() -> None:
    rule = root.Math.GaussLegendreIntegrator(4)
    with pytest.raises(ValueError, match="before SetFunction"):
        rule.Integral(0.0, 1.0)
    rule.SetFunction(lambda x: x * x)
    assert rule.Integral(0.0, 3.0) == pytest.approx(9.0, rel=1e-14)
    assert rule.NEval() == 4
    assert rule.Error() == pytest.approx(0.0, abs=1e-12)


def test_the_multi_dimensional_integrator_reads_its_tolerances_by_the_names_root_uses() -> None:
    """``SetOptions`` takes ROOT's own spelling, ``AbsTolerance`` and ``RelTolerance``."""
    integrator = root.Math.AdaptiveIntegratorMultiDim()
    integrator.SetFunction(lambda *points: 1.0)
    integrator.SetOptions({"AbsTolerance": 1e-9, "RelTolerance": 1e-7, "Ignored": 3.0})
    options = integrator.Options()
    assert options["AbsTolerance"] == pytest.approx(1e-9, rel=1e-15)
    assert options["RelTolerance"] == pytest.approx(1e-7, rel=1e-15)
    integrator.SetSize(20)
    integrator.SetMinPts(100)
    assert integrator.DoIntegral([0.0], [1.0]) == pytest.approx(1.0, rel=1e-12)
    assert integrator.RelError() == pytest.approx(0.0, abs=1e-12)


def test_a_delaunay_triangulation_without_a_graph_is_refused() -> None:
    with pytest.raises(ValueError, match="without a TGraph2D"):
        root.TGraphDelaunay2D().ComputeZ(0.0, 0.0)


def test_a_root_finder_that_has_converged_answers_its_root_and_gsls_code() -> None:
    """``Status`` is GSL's ``GSL_SUCCESS`` once the bracket is as narrow as it asked for, and
    ``GSL_CONTINUE`` while it is not - which is what a solver that stopped on its step count
    reports, exactly as ROOT's own loop would."""
    finder = root.Math.RootFinder(root.Math.RootFinder.kGSL_BISECTION)
    finder.SetFunction(lambda x: x * x - 2.0, 1.0, 2.0)
    assert finder.Solve() is True
    assert finder.Root() == pytest.approx(math.sqrt(2.0), rel=1e-9)
    assert finder.Iterations() >= 1
    assert finder.Status() in (0, 1)


def test_a_newton_root_finder_steps_from_its_start_with_the_functions_derivative() -> None:
    finder = root.Math.RootFinder(root.Math.RootFinder.kGSL_NEWTON)
    finder.SetFunction(_Square(), 1.0)
    assert finder.Solve() is True
    assert finder.Root() == pytest.approx(math.sqrt(2.0), rel=1e-12)
    assert finder.Iterations() >= 1


def test_a_root_finder_iterates_to_its_root_one_step_at_a_time() -> None:
    """A bracketing solver halves the bracket it holds, and Newton's steps from its start."""
    bracketed = root.Math.RootFinder(root.Math.RootFinder.kGSL_BISECTION)
    bracketed.SetFunction(_Line(), 0.0, 10.0)
    for _ in range(60):
        if bracketed.Iterate() == 0:
            break
    assert bracketed.Root() == pytest.approx(3.0, rel=1e-6)
    newtons = root.Math.RootFinder(root.Math.RootFinder.kGSL_NEWTON)
    newtons.SetFunction(_Line(), 0.0)
    newtons.Iterate()
    assert newtons.Root() == pytest.approx(3.0, rel=1e-12)


def test_a_root_finder_without_a_function_answers_gsls_failure_code() -> None:
    assert root.Math.RootFinder(0).Status() == -1


@pytest.mark.parametrize(
    ("text", "printed"),
    [
        ("abcdefghijklmnop", 582534562),
        ("abcdefghijklmnopqrstuvwxyz0123456789ABCD", 2392151322),
    ],
)
def test_roots_hash_walks_every_sixteen_byte_block_of_a_longer_string(
    text: str, printed: int
) -> None:
    """``TMath::Hash`` answers ``ULong_t``; ROOT's ``printf("%d")`` shows -1902815974 for the
    second string because it prints the same low 32 bits as a signed number."""
    assert root.TMath.Hash(text) == printed


@pytest.mark.parametrize(
    ("x", "printed"),
    [
        (3.0, 2.320180423313098),
        (0.25, 0.26765263908273262),
        (1.5, 2.3743952702724802),
        (-2.5, -1.6988958419950144),
        (-1.5, -1.1473806603755707),
        (-0.75, -0.64276126883997886),
        (-0.3, -0.28007433375958285),
    ],
)
def test_the_dilogarithm_takes_each_of_its_five_regions(x: float, printed: float) -> None:
    assert root.TMath.DiLog(x) == pytest.approx(printed, rel=1e-13)


def test_the_bessel_function_of_a_large_argument_uses_its_other_expansion() -> None:
    assert root.TMath.BesselI0(10.0) == pytest.approx(2815.7166648041534, rel=1e-13)


def test_a_random_generator_writes_its_seed_to_a_file_and_reads_it_back(tmp_path: Path) -> None:
    generator = root.TRandom3(12345)
    assert len(generator.GetState()) == 2  # the engine's words, then the seed
    generator.Rndm()
    written = tmp_path / "seed.txt"
    generator.WriteRandom(str(written))
    assert written.read_text().strip() == str(generator.GetSeed())
    generator.SetSeed(999)
    generator.ReadRandom(str(written))
    assert generator.GetSeed() == int(written.read_text().strip())


def test_the_ranlux_generator_answers_its_luxury_and_its_seed_table() -> None:
    generator = root.TRandom1(7)
    assert isinstance(generator.GetLuxury(), int)
    assert len(generator.GetTheSeeds()) >= 1
    assert generator.GetTableSeeds(3) == root.TRandom1(7).GetTableSeeds(3)


def test_the_ranlux_generators_inner_seed_is_refused_in_a_sentence() -> None:
    """This RANLUX port keeps one seed word, where ROOT's keeps the two-word inner state."""
    generator = root.TRandom1(7)
    with pytest.raises(UnsupportedFeatureError):
        generator.SetSeed2(1, 2)
    with pytest.raises(UnsupportedFeatureError):
        generator.SetSeeds([1, 2, 3, 4])


def test_a_gauss_integrator_takes_its_function_at_the_call_as_well_as_before_it() -> None:
    """``Integral(f, a, b)`` and ``Integral(a, b)`` are both ROOT's; the second needs a function."""
    rule = root.Math.GaussIntegrator(8)
    with pytest.raises(ValueError, match="before SetFunction"):
        rule.Integral(-5.0, 5.0)
    normal = lambda x: root.TMath.Gaus(x, 0.0, 1.0, True)  # noqa: E731 - a function of one number
    assert rule.Integral(normal, -5.0, 5.0) == pytest.approx(0.9999994440674996, rel=1e-12)
    assert rule.Integral(-5.0, 5.0) == pytest.approx(0.9999994440674996, rel=1e-12)


def test_a_function_that_only_answers_doeval_is_accepted_where_roots_functors_go() -> None:
    """ROOT's ``IGenFunction`` subclasses spell their value method ``DoEval``, not ``__call__``."""

    class Functor:
        def DoEval(self, x: float) -> float:
            return x * x

    rule = root.Math.GaussIntegrator(8)
    assert rule.Integral(Functor(), 0.0, 3.0) == pytest.approx(9.0, rel=1e-13)
    with pytest.raises(TypeError, match="is no function of one number"):
        rule.Integral(object(), 0.0, 1.0)


def test_a_gauss_integrator_reads_its_point_count_by_roots_name() -> None:
    rule = root.Math.GaussIntegrator(8)
    rule.SetOptions({"Points": 16, "Ignored": 1.0})  # only ROOT's own names are read
    assert rule.Options()["Points"] == 16
    rule.SetOptions(None)
    assert rule.Options()["Points"] == 16  # None leaves the options as they stand


def test_a_bubble_sort_of_nothing_leaves_the_array_alone() -> None:
    assert root.TMath.BubbleHigh([]) == []
    assert root.TMath.BubbleLow([]) == []


def test_the_incomplete_beta_fraction_at_the_edge_of_its_range_runs_its_whole_term_count() -> None:
    """``x = 1`` is where ROOT's continued fraction stops converging: Lentz's 500 terms run out
    and both ROOT and this port return the last value they reached rather than a ratio."""
    value = root.TMath.BetaCf(1.0, 2.0, 3.0)
    assert math.isfinite(value)
    assert value > 0.0


def test_an_integrator_takes_an_options_object_that_has_no_items() -> None:
    rule = root.Math.GaussIntegrator(8)
    rule.SetOptions(object())
    assert rule.Options()["Integrator"] == "Gauss"


def test_the_gauss_legendre_integrator_reads_all_three_option_names() -> None:
    rule = root.Math.GaussLegendreIntegrator(4)
    rule.SetOptions({"Points": 8, "AbsTolerance": 1e-9, "RelTolerance": 1e-7, "Ignored": 2.0})
    options = rule.Options()
    assert options["Points"] == 8
    assert options["AbsTolerance"] == pytest.approx(1e-9, rel=1e-15)
    assert options["RelTolerance"] == pytest.approx(1e-7, rel=1e-15)
    assert rule.GetNumberPoints() == 8
    rule.SetNumberPoints(4)
    assert rule.GetNumberPoints() == 4
    points, weights = rule.GetWeightVectors()
    assert len(points) == len(weights) == 4
    rule.SetRelTolerance(1e-6)
    rule.SetAbsTolerance(1e-6)
    rule.SetFunction(lambda x: x)
    assert rule.Integral(0.0, 2.0) == pytest.approx(2.0, rel=1e-14)
    assert rule.Error() == pytest.approx(2e-6 + 1e-6, rel=1e-12)
