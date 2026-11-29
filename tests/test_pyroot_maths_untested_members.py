"""The GenVector and Transform3D members ``dacb9c93`` added without a test.

Every number here was measured on the ROOT 6.40.04 oracle first: ``XYZVector(3,4,12)`` is 169 long
squared and 25 across squared, ``Unit()`` of it is ``0.230769 0.307692 0.923077`` with squared
length 1, a vector with no length at all is returned unchanged rather than divided by a zero, and
two default ``Transform3D``s compare equal and not unequal.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT


def test_a_vectors_squared_length_is_its_three_components_added_up() -> None:
    made = ROOT.Math.XYZVector(3.0, 4.0, 12.0)

    assert made.Mag2() == pytest.approx(169.0)
    assert made.Perp2() == pytest.approx(25.0)  # across only: 3*3 + 4*4


def test_a_vector_of_unit_length_keeps_its_direction_and_drops_its_length() -> None:
    made = ROOT.Math.XYZVector(3.0, 4.0, 12.0).Unit()

    assert (made.X(), made.Y(), made.Z()) == pytest.approx((0.230769, 0.307692, 0.923077), abs=1e-6)
    assert made.Mag2() == pytest.approx(1.0)


def test_a_vector_with_no_length_is_its_own_unit_vector() -> None:
    """ROOT returns the vector rather than dividing its zeros by a zero length."""
    made = ROOT.Math.XYZVector(0.0, 0.0, 0.0).Unit()

    assert (made.X(), made.Y(), made.Z()) == (0.0, 0.0, 0.0)


def test_two_transforms_that_hold_the_same_numbers_are_equal_and_not_unequal() -> None:
    assert ROOT.Math.Transform3D() == ROOT.Math.Transform3D()
    assert not ROOT.Math.Transform3D() != ROOT.Math.Transform3D()
    assert ROOT.Math.Transform3D() != ROOT.Math.Translation3D(1.0, 0.0, 0.0).Inverse()
    assert repr(ROOT.Math.Transform3D()).startswith("<ROOT.Math.Transform3D")


def test_the_mixin_squared_length_agrees_with_every_vector_that_overrides_it() -> None:
    """``_Vector.Mag2`` is the mixin's own answer, and each class overrides it with the same sum."""
    from xrdroot.pyroot.core import genvector

    for made in (
        ROOT.Math.XYZVector(3.0, 4.0, 12.0),
        ROOT.Math.PxPyPzEVector(3.0, 4.0, 0.0, 12.0),
        ROOT.Math.RhoZPhiVector(5.0, 12.0, 0.0),
    ):
        assert genvector._Vector.Mag2(made) == pytest.approx(made.Mag2())
