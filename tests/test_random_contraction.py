"""ROOT's draws rounded as the machine's build of ROOT rounds them: fused on arm64.

ROOT 6.40.04's ``TRandom3(4357)`` on an arm64 Mac gives the first numbers below; its
``Gaus`` and ``Uniform`` end in a multiply-add that clang fuses there, and ``Gaus``'s
acceptance tests have three more. Where nothing is fused the same draws round twice,
and the last place moves - which is what an x86-64 build of ROOT gives.
"""

from __future__ import annotations

import pytest

from xrdroot.cppstd import contraction
from xrdroot.random import TRandom3

#: ``Gaus(0, 1)``, six times, as ROOT prints it on arm64.
GAUS_FUSED = [
    0.9989327176093982, -0.43476438941434026, 0.7817962561955081, -0.03005277132615447,
    0.8242636850129273, -0.05671732547903142,
]  # fmt: skip
#: The same draws with each multiply and add rounded apart.
GAUS_SEPARATE = [
    0.9989327176093981, -0.43476438941434026, 0.7817962561955079, -0.03005277132615447,
    0.8242636850129275, -0.05671732547903163,
]  # fmt: skip
#: ``Uniform(-3.14159, 3.14159)``'s fourth number, fused as ROOT's arm64 build gives it,
#: and rounded twice.
UNIFORM_FOURTH = {True: 2.8098448945092875, False: 2.809844894509287}


@pytest.mark.parametrize(("fuses", "expected"), [(True, GAUS_FUSED), (False, GAUS_SEPARATE)])
def test_gaus_is_fused_where_the_machine_fuses(monkeypatch, fuses, expected) -> None:
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    one_at_a_time = TRandom3(4357)
    assert [one_at_a_time.gaus(0, 1) for _ in range(6)] == expected
    assert TRandom3(4357).gaus(0, 1, n=6).tolist() == expected
    assert TRandom3(4357).gaus(0, 1, n=4000)[:6].tolist() == expected


@pytest.mark.parametrize("fuses", [True, False])
def test_uniform_is_fused_where_the_machine_fuses(monkeypatch, fuses) -> None:
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    one_at_a_time = TRandom3(4357)
    drawn = [one_at_a_time.uniform(-3.14159, 3.14159) for _ in range(4)]
    assert drawn[3] == UNIFORM_FOURTH[fuses]
    assert TRandom3(4357).uniform(-3.14159, 3.14159, n=4).tolist() == drawn


def test_gaus_with_a_mean_and_a_width_is_rounded_once_on_arm64(monkeypatch) -> None:
    """``mean + sigma * result`` as ROOT's arm64 build returns it."""
    monkeypatch.setattr(contraction, "CONTRACTS", True)
    drawn = TRandom3(4357)
    assert [drawn.gaus(100, 10) for _ in range(2)] == [109.98932717609398, 95.6523561058566]
