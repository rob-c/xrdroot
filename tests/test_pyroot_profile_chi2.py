"""``TProfile::Chi2Test``: the profile's means weighed by the error of each mean.

ROOT's profile test forces the weighted comparison on two profiles of one kind,
refuses a profile whose error is not the error of the mean, and hands a plain
histogram through only when the option asks for ``WW``. The numbers below are
ROOT 6.40.04's for the deterministic profiles these tests fill.
"""

from __future__ import annotations

from itertools import product
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect


def _profile1d(name: str, scale: float, offset: float) -> Any:
    """A six-bin profile whose bin ``i`` holds three values around ``scale*i + offset``."""
    made = ROOT.TProfile(name, name, 6, 0, 6)
    for i in range(6):
        mean = scale * i + offset
        for step in (-0.5, 0.0, 0.5):
            made.Fill(i + 0.5, mean + step)
    return made


def _profile2d(name: str, scale: float, offset: float) -> Any:
    """A 3-by-2 profile of three values around ``scale*(i+j) + offset`` in each cell."""
    made = ROOT.TProfile2D(name, name, 3, 0, 3, 2, 0, 2)
    for i, j in product(range(3), range(2)):
        mean = scale * (i + j) + offset
        for step in (-0.5, 0.0, 0.5):
            made.Fill(i + 0.5, j + 0.5, mean + step)
    return made


def _profile3d(name: str, scale: float, offset: float) -> Any:
    """A 2-by-2-by-2 profile of three values around ``scale*(i+j+k) + offset`` in each cell."""
    made = ROOT.TProfile3D(name, name, 2, 0, 2, 2, 0, 2, 2, 0, 2)
    for i, j, k in product(range(2), range(2), range(2)):
        mean = scale * (i + j + k) + offset
        for step in (-0.5, 0.0, 0.5):
            made.Fill(i + 0.5, j + 0.5, k + 0.5, mean + step)
    return made


def test_two_profiles_of_one_kind_force_the_weighted_comparison() -> None:
    reference = _profile1d("ref", 1.0, 1.0)
    far = _profile1d("far", -1.0, 6.0)
    probability = reference.Chi2Test(far)
    expect(
        (probability, pytest.approx(6.654788445715463e-134, rel=1e-12)),
        (reference.Chi2Test(far, "WW"), probability),
        (reference.Chi2Test(far, "UW"), probability),
        (reference.Chi2Test(far, "UU"), probability),
        (reference.Chi2Test(far, "P WW UW"), probability),
        (reference.Chi2Test(far, "P UU"), probability),
        (reference.Chi2Test(far, "WW CHI2"), pytest.approx(630.00000000000227, rel=1e-12)),
        (reference.Chi2Test(far, "WW CHI2/NDF"), pytest.approx(126.00000000000045, rel=1e-12)),
    )


def test_the_residuals_of_a_profile_test_are_filled() -> None:
    reference = _profile1d("ref", 1.0, 1.0)
    far = _profile1d("far", -1.0, 6.0)
    residuals = np.zeros(6)
    probability = reference.Chi2Test(far, "WW", residuals)
    expect(
        (probability, pytest.approx(6.654788445715463e-134, rel=1e-12)),
        (
            residuals.tolist(),
            pytest.approx(
                [-15.000000000000048, -9.0, -3.0, 3.0, 9.0, 15.000000000000053], rel=1e-12
            ),
        ),
    )


@pytest.mark.parametrize("option", ["s", "i", "g"])
def test_a_profile_not_in_error_of_mean_mode_is_refused(option: str, capsys: Any) -> None:
    reference = ROOT.TProfile("reference", "reference", 10, 0, 10)
    reference.Fill(1, 2)
    reference.Fill(1, 3)
    bad = ROOT.TProfile(f"bad_{option}", f"bad_{option}", 10, 0, 10, option)
    bad.Fill(1, 2)
    bad.Fill(1, 3)
    expect((reference.Chi2Test(bad), 0.0), (bad.Chi2Test(reference), 0.0))
    said = capsys.readouterr().err
    message = "Error in <TProfile::Chi2Test>: Chi2 tests need TProfiles in 'error of mean' mode."
    assert said.count(message) == 2


def test_a_plain_histogram_is_tested_only_with_a_weighted_option(capsys: Any) -> None:
    profile = ROOT.TProfile("plain", "plain", 6, 0, 6)
    plain = ROOT.TH1D("h", "h", 6, 0, 6)
    for i in range(6):
        plain.Fill(i + 0.5)
        profile.Fill(i + 0.5, 1.0)
        profile.Fill(i + 0.5, 2.0)
    expect(
        (profile.Chi2Test(plain), 1.0),
        (profile.Chi2Test(plain, "WW"), 1.0),
        (profile.Chi2Test(plain, "UU"), 0.0),
    )
    said = capsys.readouterr().err
    expected = (
        "Error in <TProfile::Chi2Test>: TProfiles need to be tested with the 'W' option. "
        "Either use option 'WW' or use histogram.Chi2Test(<profile>, 'UW')\n"
    )
    assert said == expected


def test_a_profile_of_another_kind_is_not_compared_as_the_same_profile(capsys: Any) -> None:
    profile = ROOT.TProfile("one", "one", 2, 0, 2)
    other = ROOT.TProfile2D("two", "two", 2, 0, 2, 2, 0, 2)
    assert profile.Chi2Test(other, "") == 0.0
    assert "TProfiles need to be tested with the 'W' option" in capsys.readouterr().err


def test_two_and_three_dimensional_profiles_are_compared_on_their_means() -> None:
    reference2d = _profile2d("ref2", 1.0, 1.0)
    far2d = _profile2d("far2", 2.0, 5.0)
    reference3d = _profile3d("ref3", 1.0, 1.0)
    far3d = _profile3d("far3", 2.0, 5.0)
    expect(
        (reference2d.Chi2Test(far2d), pytest.approx(0.026534695661122116, rel=1e-12)),
        (reference2d.Chi2Test(far2d, "WW CHI2"), pytest.approx(12.683274021352258, rel=1e-12)),
        (reference3d.Chi2Test(far3d), pytest.approx(0.054170724409278032, rel=1e-12)),
        (reference3d.Chi2Test(far3d, "WW CHI2"), pytest.approx(13.836298932384286, rel=1e-12)),
    )
