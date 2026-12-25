"""``TProfile::Approximate``: the error of a bin with no spread taken from the whole profile.

A bin filled with the same value over and over has no spread to give an error from, so a fit
drops it. ROOT's answer, with this flag on, is to put twice the spread of the whole profile
there instead - twice, as ``TProfileHelper::GetBinError`` has it, with a comment asking why.

The expectations are what ROOT 6.40.04 answers for the same fills: a profile of three fills of
1, three of 1, 2 and 3, and twenty of 1 to 20, then the same in two and three dimensions. All
of them are sums of small integers divided and square-rooted, which every platform rounds the
same way, so they are compared exactly.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as R


@pytest.fixture(autouse=True)
def _approximation_starts_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """ROOT keeps one flag per profile class and each starts off, so nothing here leaves it on."""
    for kind in (R.TProfile, R.TProfile2D, R.TProfile3D):
        monkeypatch.setattr(kind, "fgApproximate", False)


def _1d() -> R.TProfile:
    """The oracle's profile: a bin of one value, a bin of three, and a bin of twenty."""
    made = R.TProfile("p", "p", 10, 0, 10)
    for _ in range(3):
        made.Fill(1, 1)
    for value in (1, 2, 3):
        made.Fill(2, value)
    for value in range(1, 21):
        made.Fill(3, value)
    return made


def _2d() -> R.TProfile2D:
    """The same three bins of x and y, the third of them in the second row of y."""
    made = R.TProfile2D("p2", "p2", 2, 0, 2, 2, 0, 2)
    for _ in range(3):
        made.Fill(0.5, 0.5, 4)
    for value in (1, 2, 3):
        made.Fill(1.5, 0.5, value)
    for value in range(1, 21):
        made.Fill(0.5, 1.5, value)
    return made


def _3d() -> R.TProfile3D:
    """The same again in three axes, so that the profile has 26 entries and 64 cells."""
    made = R.TProfile3D("p3", "p3", 2, 0, 2, 2, 0, 2, 2, 0, 2)
    for _ in range(3):
        made.Fill(0.5, 0.5, 0.5, 4)
    for value in (1, 2, 3):
        made.Fill(1.5, 0.5, 0.5, value)
    for value in range(1, 21):
        made.Fill(0.5, 1.5, 0.5, value)
    return made


def test_a_bin_of_one_value_takes_the_error_of_the_whole_profile() -> None:
    """``Approximate(true)`` fills in the bin whose three values are all 1, and leaves the two
    bins that have a spread of their own exactly as they were."""
    made = _1d()
    plain = [made.GetBinError(bin) for bin in (2, 3, 4)]
    assert plain == [0.0, 0.47140452079103184, 1.2893796958227628]
    R.TProfile.Approximate(True)
    assert [made.GetBinError(bin) for bin in (2, 3, 4)] == [
        7.3112002376618968,
        0.47140452079103184,
        1.2893796958227628,
    ]
    R.TProfile.Approximate(False)
    assert [made.GetBinError(bin) for bin in (2, 3, 4)] == plain


def test_the_approximated_spread_is_twice_the_spread_of_the_whole_profile() -> None:
    """With ``SetErrorOption("s")`` the error is the spread itself, so the approximated one is
    ROOT's twice the profile's own 6.3317 - and that over the root of the three entries where
    the error is the mean's. The ``i`` and ``g`` modes return before ROOT reaches the flag."""
    made = _1d()
    made.SetErrorOption("s")
    R.TProfile.Approximate(True)
    assert [made.GetBinError(bin) for bin in (2, 3, 4)] == [
        12.663370275940055,
        0.81649658092772626,
        5.7662812973353983,
    ]
    made.SetErrorOption("i")
    assert [made.GetBinError(bin) for bin in (2, 3, 4)] == [
        0.16666666666666666,
        0.47140452079103184,
        1.2893796958227628,
    ]
    made.SetErrorOption("g")
    assert [made.GetBinError(bin) for bin in (2, 3, 4)] == [
        0.57735026918962584,
        0.57735026918962584,
        0.22360679774997896,
    ]


def test_a_bin_with_a_spread_of_its_own_keeps_it_whatever_the_flag_says() -> None:
    """ROOT substitutes the whole profile's spread only where the bin's own says nothing: five
    values of 1 to 5 have a spread, and three values of 1 to 3 have one above the ten-thousandth
    of their sums that ROOT calls no spread at all."""
    wide = R.TProfile("w", "w", 2, 0, 2)
    for value in range(1, 6):
        wide.Fill(0.5, value)
        wide.Fill(1.5, 10 * value)
    narrow = R.TProfile("n", "n", 2, 0, 2)
    for value in range(1, 4):
        narrow.Fill(0.5, value)
    R.TProfile.Approximate(True)
    assert [wide.GetBinError(bin) for bin in (1, 2)] == [0.6324555320336759, 6.324555320336758]
    assert narrow.GetBinError(1) == 0.47140452079103184


def test_the_approximation_is_kept_by_each_profile_class_on_its_own() -> None:
    """ROOT has a ``fgApproximate`` in ``TProfile``, one in ``TProfile2D`` and one in
    ``TProfile3D``: asking for the approximation on one leaves the other two as they were."""
    one, two = _1d(), _2d()
    R.TProfile.Approximate(True)
    assert one.GetBinError(2) == 7.3112002376618968
    assert (R.TProfile.fgApproximate, R.TProfile2D.fgApproximate) == (True, False)
    assert two.GetBinError(5) == 0.0


def test_a_two_and_a_three_dimensional_profile_are_approximated_too() -> None:
    """The whole-profile spread a ``TProfile2D`` or ``TProfile3D`` substitutes is the one of its
    own value axis: both answer 6.9157 in the bin whose three values are all 4."""
    plain = [0.0, 0.47140452079103184, 1.2893796958227628]
    approximated = [6.9156655486132443, 0.47140452079103184, 1.2893796958227628]
    two, three = _2d(), _3d()
    assert [two.GetBinError(bin) for bin in (5, 6, 9)] == plain
    assert [three.GetBinError(bin) for bin in (21, 22, 25)] == plain
    R.TProfile2D.Approximate(True)
    R.TProfile3D.Approximate(True)
    assert [two.GetBinError(bin) for bin in (5, 6, 9)] == approximated
    assert [three.GetBinError(bin) for bin in (21, 22, 25)] == approximated
