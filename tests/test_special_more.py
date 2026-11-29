"""ROOT's remaining ``TMath`` primitives, against values the ROOT 6.40.04 oracle printed.

Each table is an ``(arguments, printed value)`` pair: the numbers are what
``printf("%.17g", TMath::X(...))`` wrote under ROOT, so a change in this project's port of
Humlicek's Voigt, CERNLIB's Struve, Landau or Vavilov forms shows up here.

The comparisons allow a relative ``1e-12`` to ``1e-14``, not bit equality: ROOT's own build
contracts ``a - b*c`` into a fused multiply-add, which rounds once where the expression below
rounds twice, so the last digit or two of some values differ by a few machine epsilons.
"""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as root


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((-8.0, 0.5, 0.0, 4), 2.0523261435186691e-56),
        ((-8.0, 1.0, 1.0, 4), 0.0026021515790758576),
        ((-2.5, 0.5, 0.25, 4), 0.0073304219073482531),
        ((-0.5, 2.0, 3.0, 5), 0.11767935891950143),
        ((0.0, 0.5, 0.25, 2), 0.66069741256249104),
        ((0.0, 1.0, 0.5, 4), 0.33034870628124552),
        ((0.3, 1.0, 1.0, 4), 0.27057163564230091),
        ((1.0, 2.0, 3.0, 5), 0.1116500708730901),
        ((2.5, 1.0, 0.25, 2), 0.026961939548788165),
        ((6.0, 2.0, 1.0, 5), 0.0087818313771184757),
        ((20.0, 1.0, 3.0, 4), 0.0011958079580128664),
        ((120.0, 0.5, 0.25, 4), 2.7631039334609621e-06),
    ],
)
def test_the_voigt_profile_matches_roots_humlicek_and_wells_forms(
    arguments: tuple[float, float, float, int], printed: float
) -> None:
    assert root.TMath.Voigt(*arguments) == pytest.approx(printed, rel=1e-13)


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((-200.0, 1.0, 0.2, 4), 7.958342829097529e-07),
        ((-50.0, 4.0, 0.2, 4), 1.2984993840987672e-05),
        ((-7.0, 4.0, 8.0, 4), 0.027001175221683268),
        ((-200.0, 1.0, 1e-07, 4), 3.9791725504135787e-13),
        ((5.0, 1.0, 1e-06, 4), 1.4940771566365192e-06),
        ((3.0, 1.0, 0.2, 4), 0.0099647128682500662),
    ],
)
def test_the_voigt_profile_takes_a_different_region_of_humliceks_form_far_out(
    arguments: tuple[float, float, float, int], printed: float
) -> None:
    """The far tail, the W4 regions around the peak, and Wells' form on both sides of its break."""
    assert root.TMath.Voigt(*arguments) == pytest.approx(printed, rel=1e-13)


def test_the_voigt_profile_answers_its_degenerate_widths_without_an_approximation() -> None:
    """A negative width, both widths zero, and the pure Lorentzian and Gaussian forms."""
    assert root.TMath.Voigt(1.0, -1.0, 1.0) == 0.0
    assert root.TMath.Voigt(1.0, 0.0, 0.0) == 0.0
    assert root.TMath.Voigt(0.0, 0.0, 0.5) == pytest.approx(1.273239544, rel=1e-12)
    assert root.TMath.Voigt(0.0, 1.0, 0.0) == pytest.approx(0.39894228, rel=1e-9)
    assert root.TMath.Voigt(0.0, 2.0, 0.5, r=99) == root.TMath.Voigt(0.0, 2.0, 0.5, r=5)
    assert root.TMath.Voigt(0.0, 2.0, 0.5, r=0) == root.TMath.Voigt(0.0, 2.0, 0.5, r=2)


@pytest.mark.parametrize(
    ("x", "printed"),
    [
        (0.0, (0, 0, 0, 0)),
        (
            0.1,
            (
                0.06359126999493353,
                0.0021206516014255546,
                0.063732741067008339,
                0.0021234810227643949,
            ),
        ),
        (
            0.3,
            (0.18908293527227693, 0.018984295855444054, 0.1929026791634183, 0.019213479815394032),
        ),
        (1.0, (0.5686566270482879, 0.19845733620194436, 0.71024318593789049, 0.22676438105580865)),
        (7.9, (0.28595491087566222, 0.46469018114288957, 389.32413051554363, 363.22818705409969)),
        (8.0, (0.30198811157225253, 0.48811604601752262, 427.48303471309458, 399.2470913872516)),
        (
            30.0,
            (-0.096098421485490762, 0.72175037840252976, 781672297823.92627, 768532038938.35376),
        ),
        (-3.0, (-0.57430614881439856, 1.0201095691864503, -4.6486857317537016, 3.3966129474747748)),
    ],
)
def test_the_struve_functions_match_roots_cernlib_port(
    x: float, printed: tuple[float, float, float, float]
) -> None:
    """``H_0``, ``H_1``, ``L_0`` and ``L_1`` at one argument, and the odd ``H_0`` of ``-x``."""
    found = (
        root.TMath.StruveH0(x),
        root.TMath.StruveH1(x),
        root.TMath.StruveL0(x),
        root.TMath.StruveL1(x),
    )
    for value, expected in zip(found, printed, strict=True):
        assert value == pytest.approx(expected, rel=1e-14)


@pytest.mark.parametrize(
    ("x", "printed"),
    [
        (-30.0, 0),
        (-12.0, 0),
        (-5.6, 2.4806567775688961e-45),
        (-3.0, 8.5921263492946422e-05),
        (-1.5, 0.049824277145484479),
        (-0.5, 0.19694220592960029),
        (0.0, 0.2868328584),
        (0.5, 0.37328058188096785),
        (3.9, 0.72185844910206831),
        (4.0, 0.72727184870072625),
        (11.9, 0.90219157691887175),
        (12.0, 0.90304069258004394),
        (49.9, 0.97851193234562484),
        (300.0, 0.99660724277920099),
        (400.0, 0.99746483673048392),
        (10000.0, 0.99989991205860451),
    ],
)
def test_the_landau_integral_matches_roots_dislan(x: float, printed: float) -> None:
    assert root.TMath.LandauI(x) == pytest.approx(printed, rel=1e-13, abs=1e-300)


@pytest.mark.parametrize(
    ("x", "printed"),
    [
        (-30.0, 0),
        (-5.6, 2.4801562772894064e-43),
        (-3.0, 0.00067372861569505165),
        (-1.5, 0.10055075165541248),
        (0.0, 0.1788541609),
        (2.5, 0.088224200916148118),
        (5.0, 0.039163419579247474),
        (12.0, 0.0084217890541534203),
        (49.9, 0.00045151921567745544),
        (300.0, 1.1471525661173316e-05),
    ],
)
def test_the_landau_density_matches_roots_denlan(x: float, printed: float) -> None:
    assert root.TMath.Landau(x, 0.0, 1.0, False) == pytest.approx(printed, rel=1e-13, abs=1e-300)


def test_the_landau_density_underflows_to_nothing_where_root_returns_zero() -> None:
    """``u = exp(v + 1)`` under 1e-10 is the point ROOT gives up on the far left."""
    assert root.TMath.Landau(-100.0, 0.0, 1.0, False) == 0.0
    assert root.TMath.Landau(299.9, 0.0, 1.0, False) == pytest.approx(
        1.1479278412954014e-05, rel=1e-12
    )


def test_the_landau_density_scales_by_its_width_and_shifts_by_its_most_probable_value() -> None:
    assert root.TMath.Landau(2.5, 0.5, 2.0, False) == pytest.approx(0.14520663713086199, rel=1e-13)
    assert root.TMath.Landau(-2.5, 1.0, 0.5, False) == pytest.approx(
        4.9766770113902236e-175, rel=1e-13
    )


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((0.0, 0.29, 0.05), 0.2381859036584448),
        ((-2.0, 0.29, 0.05), 0.079496954707399023),
        ((3.0, 0.29, 0.05), 0.078087941677732725),
        ((10.5, 0.29, 0.05), 0.00014431467965514002),
        ((0.0, 0.05, 0.9), 0.21115234814571232),
        ((0.0, 0.119, 1.0), 0.24272420455015192),
        ((0.5, 0.12, 0.05), 0.18501462016342254),
        ((0.0, 0.28, 0.3), 0.2526882881532454),
        ((0.7, 0.02, 0.9), 0.16800133351170571),
        ((10.5, 0.01, 0.05), 0.011062546382223851),
        ((-0.5, 2.0, 1.0), 0.010587104973569437),
        ((0.5, 0.25, 0.5), 0.22235320819662224),
        ((-3.0, 0.29, 0.05), 0),
    ],
)
def test_the_vavilov_density_matches_roots_fast_rotondi_and_montagna_form(
    arguments: tuple[float, float, float], printed: float
) -> None:
    """One point from every region of ROOT's fit: the Landau edge, U, V and the W table."""
    assert root.TMath.Vavilov(*arguments) == pytest.approx(printed, rel=1e-12)


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((-3.0, 0.29, 0.05), 1.9509036159267623e-05),
        ((0.0, 0.29, 0.05), 0.40018003556331483),
        ((3.0, 0.29, 0.05), 0.88862174630595558),
        ((0.0, 0.05, 0.9), 0.35474936269993634),
        ((0.0, 0.119, 1.0), 0.48833327524127068),
        ((10.5, 0.01, 0.05), 0.90077413521828309),
        ((-20.0, 2.0, 1.0), 0),
        ((20.0, 2.0, 1.0), 1),
    ],
)
def test_the_vavilov_integral_matches_roots_trapezoid_table(
    arguments: tuple[float, float, float], printed: float
) -> None:
    assert root.TMath.VavilovI(*arguments) == pytest.approx(printed, rel=1e-9, abs=1e-12)


def test_the_density_the_vavilov_fit_falls_back_on_is_roots_own_landau_pdf() -> None:
    """The Landau region of the Vavilov fit multiplies this density by ``AC[13]``."""
    from xrdroot.special_vavilov import landau_pdf

    assert landau_pdf(1.0, 0.0, 0.0) == 0.0
    assert landau_pdf(-100.0) == 0.0
    assert landau_pdf(-5.6) == pytest.approx(2.4801562772894064e-43, rel=1e-13)
    assert landau_pdf(400.0) == pytest.approx(6.4106901609358318e-06, rel=1e-13)
    assert landau_pdf(10000.0) == pytest.approx(1.0016593207054192e-08, rel=1e-13)
    # ``landau_pdf(x, xi, x0)`` is the density of width ``xi``: ROOT divides by it, so this is
    # not the number ``TMath::Landau(x, mpv, sigma)`` prints for the same three arguments.
    assert landau_pdf(2.5, 2.0, 0.5) == pytest.approx(0.072603318565430994, rel=1e-13)


def test_the_vavilov_forms_refuse_a_kappa_root_leaves_uninitialised() -> None:
    """ROOT prints an Error and reads uninitialised tables outside ``0.01 <= kappa <= 12``."""
    for kappa in (0.001, 0.009, 13.0):
        with pytest.raises(ValueError, match=r"0\.01 <= kappa <= 12"):
            root.TMath.Vavilov(0.0, kappa, 0.9)
        with pytest.raises(ValueError, match=r"0\.01 <= kappa <= 12"):
            root.TMath.VavilovI(0.0, kappa, 0.9)
    assert root.TMath.Vavilov(0.0, 0.01, 0.9) > 0.0  # the edge of what ROOT's fits cover


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((0.5, 0.5, [0.0, 1.0, 1.0, 0.0], [0.0, 0.0, 1.0, 1.0]), True),
        ((1.5, 0.5, [0.0, 1.0, 1.0, 0.0], [0.0, 0.0, 1.0, 1.0]), False),
        ((0.5, 1.5, [0.0, 1.0, 1.0, 0.0], [0.0, 0.0, 1.0, 1.0]), False),
        ((1.0, 1.0, [0.5, 1.5, 1.5, 0.5], [0.5, 0.5, 1.5, 1.5]), True),
        ((0.9, 0.9, [0.0, 2.0, 1.0], [0.0, 0.0, 2.0]), True),
        ((0.5, 1.5, [0.0, 2.0, 1.0], [0.0, 0.0, 2.0]), False),
    ],
)
def test_is_inside_counts_the_crossings_of_a_ray_thrown_to_the_left(
    arguments: tuple[float, float, list[float], list[float]], printed: bool
) -> None:
    assert root.TMath.IsInside(*arguments) is printed


def test_is_inside_reads_the_polygon_root_takes_when_the_point_count_is_given() -> None:
    """ROOT's own five-argument call shape, ``IsInside(xp, yp, np, x, y)``."""
    square = ([0.0, 1.0, 1.0, 0.0], [0.0, 0.0, 1.0, 1.0])
    assert root.TMath.IsInside(0.5, 0.5, 4, *square) is True
    assert root.TMath.IsInside(0.5, 0.5, 3, *square) is False


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        (([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 20.0],), 1.5),
        ((8, [1.0, 1.0, 1.0, 2.0, 2.0, 3.0, 4.0, 20.0], [1.0] * 8), 1.0),
        (([5.0, 1.0, 9.0, 2.0, 8.0],), 1.5),
        ((4, [1.0, 3.0, 4.0, 2.0], [2.0, 1.0, 1.0, 3.0]), 3.2),
        (([7.0, 7.0, 7.0, 1.0, 2.0],), 7.0),
        ((list(map(float, range(1, 13))),), 2.0),
        (([3.0, 1.0],), 2.0),
        (([3.0],), 3.0),
        (([1.0, 2.0, 3.0, 4.0],), 1.5),
    ],
)
def test_the_half_sample_mode_matches_roots_weighted_recursion(
    arguments: tuple, printed: float
) -> None:
    assert root.TMath.ModeHalfSample(*arguments) == pytest.approx(printed, rel=1e-15)


def test_the_half_sample_mode_of_nothing_is_not_a_number() -> None:
    assert math.isnan(root.TMath.ModeHalfSample([]))


def test_the_half_sample_mode_halves_its_window_until_three_points_remain() -> None:
    """ROOT keeps the narrower half each pass, then answers the mean of the closest pair."""
    assert root.TMath.ModeHalfSample([1.0, 2.0, 10.0, 11.0]) == 1.5
    assert root.TMath.ModeHalfSample([1.0, 2.0, 3.0, 30.0, 31.0]) == 2.0
    assert root.TMath.ModeHalfSample([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]) == 2.0


# -- the ``TMath`` names this project answers from ``xrdroot.special`` ---------------------------
#
# Each of these is a one-line hand-over to the port those tests pin, so what is checked here is
# that the name ROOT spells is wired to it - the arithmetic itself is covered by test_special.py.


def test_the_tmath_names_for_roots_ported_routines_hand_over_to_the_port() -> None:
    t = root.TMath
    assert t.Ldexp(0.5, 4) == 8.0
    assert t.Hash("abc") == 1938420220
    assert t.DiLog(0.5) == pytest.approx(0.58224052646501223, rel=1e-14)
    assert t.BetaCf(2.0, 1.0, 2.0) == pytest.approx(1.3333333333333337e-30, rel=1e-12)


def test_the_tmath_bubble_sort_names_fill_the_array_root_hands_them() -> None:
    """ROOT's ``BubbleHigh(n, arr1, arr2)`` sorts into ``arr2``; the places are also returned."""
    assert root.TMath.BubbleHigh([3.0, 1.0, 2.0]) == [0, 2, 1]
    assert root.TMath.BubbleLow([3.0, 1.0, 2.0]) == [1, 2, 0]
    into = [0, 0, 0]
    root.TMath.BubbleHigh([3.0, 1.0, 2.0], into)
    assert into == [0, 2, 1]
    root.TMath.BubbleLow([3.0, 1.0, 2.0], into)
    assert into == [1, 2, 0]


def test_the_tmath_plane_and_cubic_names_hand_over_to_the_port() -> None:
    t = root.TMath
    assert t.NormCross([1.0, 0.0, 0.0], [0.0, 1.0, 0.0]) == pytest.approx(1.0, rel=1e-15)
    assert t.Normal2Plane([0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]) == pytest.approx(
        [0.0, 0.0, 1.0], rel=1e-15
    )
    assert t.RootsCubic([0.0, -1.0, 0.0, 1.0])[0] is False


def test_the_tmath_bessel_names_hand_over_to_the_cernlib_forms() -> None:
    """The four modified and four ordinary Bessel functions, at ``x = 2``, as ROOT prints them."""
    t = root.TMath
    found = (
        t.BesselI0(2.0),
        t.BesselI1(2.0),
        t.BesselK0(2.0),
        t.BesselK1(2.0),
        t.BesselJ0(2.0),
        t.BesselJ1(2.0),
        t.BesselY0(2.0),
        t.BesselY1(2.0),
    )
    printed = (
        2.2795853072960255,
        1.5906368572633083,
        0.11389388,
        0.13986588,
        0.2238907819085722,
        0.57672480789629377,
        0.51037566673701307,
        -0.10703243164803811,
    )
    for value, expected in zip(found, printed, strict=True):
        assert value == pytest.approx(expected, rel=1e-14)
    assert t.BesselI(2, 0.5) == pytest.approx(0.031906148375295325, rel=1e-13)
    assert t.BesselK(1, 6.0) == pytest.approx(0.0013439197167432592, rel=1e-13)


def test_the_half_sample_mode_of_one_point_and_of_a_weighted_spike() -> None:
    assert root.TMath.ModeHalfSample([2.5]) == 2.5
    weighted = root.TMath.ModeHalfSample(4, [1.0, 2.0, 3.0, 4.0], [1.0, 9.0, 1.0, 1.0])
    assert weighted == 2.0
    # Two points weighted apart: the closest pair's own mean, which is the weighted one ROOT takes.
    assert root.TMath.ModeHalfSample(2, [1.0, 5.0], [3.0, 1.0]) == 2.0


def test_the_vavilov_table_is_built_once_per_pair_of_parameters_and_answers_the_same() -> None:
    """ROOT rebuilds the table on every call; this keeps the last few, and the numbers agree."""
    from xrdroot.special_vavilov import _vavilov_setup

    _vavilov_setup.cache_clear()
    assert root.TMath.VavilovI(0.0, 0.29, 0.05) == pytest.approx(0.40018003556331483, rel=1e-12)
    first = _vavilov_setup.cache_info()
    assert root.TMath.VavilovI(0.5, 0.29, 0.05) == pytest.approx(0.51612739412456521, rel=1e-12)
    second = _vavilov_setup.cache_info()
    assert second.misses == first.misses  # the second call reused the table it had built
    assert second.hits == first.hits + 1
    assert _vavilov_setup.cache_parameters()["maxsize"] == 32


# -- the Landau family, branch by branch --------------------------------------------------------
#
# ``landau_cdf`` is CERNLIB's ``dislan``, the quantile is ``ranlan`` with its 982-slot table and
# two closed forms at the ends, and the moments are ``XM1LAN`` and ``XM2LAN``, whose rational
# forms ROOT switches by argument range. One point per branch, as the ROOT 6.40.04 oracle printed
# them, so a table entry or a switch point that drifts shows up here.


@pytest.mark.parametrize(("x", "lower", "upper"), [
    (-30.0, 0.0, 1.0),
    (-5.6, 2.480656777568896e-45, 1.0),
    (-3.0, 8.592126349294642e-05, 0.9999140787365071),
    (-1.5, 0.04982427714548448, 0.9501757228545156),
    (0.0, 0.2868328584, 0.7131671416),
    (1.0, 0.45101809166026235, 0.5489819083397376),
    (4.0, 0.7272718487007263, 0.27272815129927375),
    (12.0, 0.9030406925800439, 0.09695930741995606),
    (50.0, 0.9785569910984427, 0.02144300890155726),
    (299.9, 0.9966060964685429, 0.0033939035314570765),
    (300.0, 0.996607242779201, 0.003392757220799014),
    (400.0, 0.9974648367304839, 0.002535163269516083),
    (10000.0, 0.9998999120586045, 0.00010008794139548804),
])
def test_the_landau_tails_take_every_range_roots_dislan_has(
    x: float, lower: float, upper: float
) -> None:
    assert root.Math.landau_cdf(x) == pytest.approx(lower, rel=1e-13, abs=1e-300)
    assert root.Math.landau_cdf_c(x) == pytest.approx(upper, rel=1e-13, abs=1e-300)


@pytest.mark.parametrize(("z", "lower", "upper"), [
    (1e-06, -3.453906932323889, 1000025.2888191812),
    (0.002, -2.4960783673814912, 505.78420982478343),
    (0.005, -2.290645638936385, 204.8632846841808),
    (0.009, -2.135219, 115.37460309733756),
    (0.02, -1.881879, 53.437996),
    (0.1, -1.092255, 11.649285),
    (0.5, 1.35578, 1.35578),
    (0.9, 11.649285, -1.0922550000000002),
    (0.999, 1006.4895103968428, -2.629165846283107),
    (0.9995, 2007.174269426179, -2.747588853307063),
    (0.999999999, 1000015418.2110658, -3.908846284785085),
])
def test_the_landau_quantile_reads_its_table_and_both_closed_forms(
    z: float, lower: float, upper: float
) -> None:
    assert root.Math.landau_quantile(z) == pytest.approx(lower, rel=1e-12)
    assert root.Math.landau_quantile_c(z) == pytest.approx(upper, rel=1e-12)


@pytest.mark.parametrize(("v", "first", "second"), [
    (-6.0, -6.006671101573816, 36.08014164558933),
    (-4.5, -4.528933747164783, 20.512031106627695),
    (-3.0, -3.1148733818683385, 9.713399711893892),
    (-2.0, -2.2582854400415644, 5.146863992307035),
    (0.0, -0.8933384046, 1.157939823),
    (2.0, 0.011049721891048745, 1.1542869842095644),
    (9.0, 1.4883471819005987, 8.42652966526855),
    (10.0, 1.6080961100856344, 9.6486106492692),
    (30.0, 2.844469888349731, 33.71447631112081),
    (40.0, 3.158089624770906, 45.2552439019938),
    (100.0, 4.129988258478765, 111.31550293540319),
    (200.0, 4.8459324534380706, 217.00907271093257),
    (500.0, 5.778184768857681, 525.9709593921084),
    (5000.0, 8.092588782065349, 5055.753129403703),
])
def test_the_landau_moments_take_every_range_their_rational_forms_switch_at(
    v: float, first: float, second: float
) -> None:
    assert root.Math.landau_xm1(v) == pytest.approx(first, rel=1e-12)
    assert root.Math.landau_xm2(v) == pytest.approx(second, rel=1e-12)


def test_the_landau_family_honours_its_width_and_offset_on_every_name() -> None:
    """``xi`` scales and ``x0`` shifts, as ROOT's own ``(x - x0) / xi`` and back again."""
    cdf_lower, cdf_upper = 0.3309197670615302, 0.6690802329384697
    assert root.Math.landau_cdf(1.0, 2.0, 0.5) == pytest.approx(cdf_lower, rel=1e-13)
    assert root.Math.landau_cdf_c(1.0, 2.0, 0.5) == pytest.approx(cdf_upper, rel=1e-13)
    assert root.Math.landau_quantile(0.3, 2.5) == pytest.approx(0.18469249999999998,
                                                                rel=1e-12)
    assert root.Math.landau_quantile_c(0.3, 2.5) == pytest.approx(8.815925,
                                                                  rel=1e-12)
    assert root.Math.landau_xm1(3.0, 2.0, 1.0) == pytest.approx(0.21497732692402194, rel=1e-12)
    assert root.Math.landau_xm2(3.0, 2.0, 1.0) == pytest.approx(2.8347802532972395, rel=1e-12)


def test_the_landau_quantile_answers_its_ends_and_a_vanishing_width() -> None:
    assert root.Math.landau_quantile(0.0) == -math.inf
    assert root.Math.landau_quantile(1.0) == math.inf
    assert root.Math.landau_quantile(0.5, 0.0) == 0.0
    assert root.Math.landau_quantile_c(0.5, 0.0) == 0.0
