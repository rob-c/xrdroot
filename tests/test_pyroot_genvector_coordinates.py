"""``ROOT::Math``'s coordinate systems, against the numbers ROOT's own run prints."""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as ROOT

Math = ROOT.Math


def test_a_cartesian_three_space_answers_every_projection():
    point = Math.Cartesian3D["double"](1.0, 2.0, 2.0)
    assert (point.X(), point.Y(), point.Z(), point.x(), point.y(), point.z()) == (1, 2, 2, 1, 2, 2)
    # ROOT: Cartesian3D(1,2,2) prints R 3, Rho 2.2360679774997898, Theta 0.84106867056793033.
    assert (point.R(), point.Rho(), point.r(), point.rho()) == pytest.approx(
        (3, 2.2360679774997898, 3, 2.2360679774997898))
    assert point.Theta() == pytest.approx(0.84106867056793033)
    assert point.Eta() == pytest.approx(0.80471895621705025)
    assert point.Phi() == pytest.approx(math.atan2(2, 1))
    assert point.Mag2() == 9
    assert point.Perp2() == 5


def test_a_polar_and_a_cylindrical_space_agree_with_the_cartesian_one():
    polar = Math.Polar3D["double"](3.0, 0.5, 1.0)
    # ROOT: Polar3D(3, 0.5, 1) prints 0.77710417199977722 1.2102680403340047 2.6327476856711183.
    assert (polar.X(), polar.Y(), polar.Z()) == pytest.approx(
        (0.77710417199977722, 1.2102680403340047, 2.6327476856711183))
    cylinder = Math.Cylindrical3D["double"](2.0, 3.0, 0.5)
    assert (cylinder.X(), cylinder.Y(), cylinder.Z()) == pytest.approx(
        (1.7551651237807455, 0.95885107720840601, 3))
    eta = Math.CylindricalEta3D["double"](2.0, 0.5, 1.0)
    assert (eta.X(), eta.Y(), eta.Z()) == pytest.approx(
        (1.0806046117362795, 1.682941969615793, 1.0421906109874948))
    for one in (polar, cylinder, eta):
        assert one.R() == pytest.approx(math.sqrt(one.X() ** 2 + one.Y() ** 2 + one.Z() ** 2))


def test_a_coordinates_object_converts_to_and_from_cartesian():
    polar = Math.Polar3D["double"](3.0, 0.5, 1.0)
    cartesian = Math.Cartesian3D["double"](polar.X(), polar.Y(), polar.Z())
    assert cartesian.R() == pytest.approx(3)
    assert cartesian.Theta() == pytest.approx(0.5)
    assert cartesian.Phi() == pytest.approx(1.0)
    cartesian.SetXYZ(0.0, 3.0, 0.0)
    assert (cartesian.R(), cartesian.Theta(), cartesian.Phi()) == pytest.approx(
        (3, math.pi / 2, math.pi / 2))
    polar.SetCoordinates(1.0, 0.0, 0.0)
    assert (polar.X(), polar.Y(), polar.Z()) == pytest.approx((0, 0, 1))


def test_a_projection_can_be_set_and_the_system_keeps_its_own_numbers():
    cylinder = Math.Cylindrical3D["double"](2.0, 3.0, 0.5)
    # Setting eta keeps rho and phi, so z moves to ``rho * sinh(eta)`` - ROOT's own conversion.
    cylinder.SetEta(0.0)
    assert cylinder.Eta() == pytest.approx(0)
    assert cylinder.Z() == pytest.approx(0)
    assert cylinder.Rho() == pytest.approx(2)
    cylinder.SetRho(4.0)
    assert cylinder.Rho() == pytest.approx(4)
    cylinder.SetTheta(math.pi / 2)
    assert cylinder.Theta() == pytest.approx(math.pi / 2)
    cylinder.SetPhi(0.0)
    assert cylinder.Y() == pytest.approx(0)
    cylinder.SetR(5.0)
    assert cylinder.R() == pytest.approx(5)


def test_a_planar_system_rotates_scales_and_negates_in_place():
    plane = Math.Cartesian2D["double"](3.0, 4.0)
    assert Math.Polar2D["double"](5.0, math.atan2(4, 3)).Y() == pytest.approx(4)
    turned = Math.Cartesian2D["double"](3.0, 4.0).Rotate(math.pi / 2)
    assert (turned.X(), turned.Y()) == pytest.approx((-4, 3))
    plane.Scale(2.0)
    assert (plane.X(), plane.Y()) == (6, 8)
    plane.Negate()
    assert (plane.X(), plane.Y()) == (-6, -8)
    plane.SetXY(1.0, 2.0)
    assert (plane.X(), plane.Y(), plane.R(), plane.Phi()) == pytest.approx(
        (1, 2, math.sqrt(5), math.atan2(2, 1)))
    plane.SetR(2.0)
    assert plane.R() == pytest.approx(2)
    plane.SetPhi(0.0)
    assert plane.Y() == pytest.approx(0)


def test_a_four_vector_system_answers_its_own_momenta():
    four = Math.PtEtaPhiE4D["double"](10.0, 0.5, 1.0, 40.0)
    # ROOT: PtEtaPhiE4D(10,0.5,1,40) prints Px 5.4030230586813977, Py 8.4147098480789655
    # and M 38.377675388945043.
    assert (four.Px(), four.Py(), four.Pz()) == pytest.approx(
        (5.4030230586813977, 8.4147098480789655, 5.2109530549374741))
    assert four.M() == pytest.approx(38.377675388945043)
    assert four.Mt() == pytest.approx(39.659122131726996)
    assert (four.Pt(), four.Perp(), four.Rho()) == pytest.approx((10, 10, 10))
    assert four.E() == 40
    assert four.T() == four.t() == 40
    assert four.P2() == pytest.approx(100 + 5.2109530549374741 ** 2)
    # ROOT's four-vector systems call the mass ``Mag()``; ``P()`` is the momentum's length.
    assert four.Mag() == four.M() == pytest.approx(38.377675388945043)
    assert four.P() == pytest.approx(math.sqrt(100 + four.Pz() ** 2))


def test_a_four_vector_system_answers_the_transverse_quantities():
    four = Math.PtEtaPhiE4D["double"](10.0, 0.5, 1.0, 40.0)
    assert four.Mag2() == four.M2()
    assert four.Pt2() == 100
    assert four.Perp2() == 100
    assert four.Theta() == pytest.approx(math.atan2(10, four.Pz()))
    assert four.Eta() == pytest.approx(0.5)
    assert four.Phi() == pytest.approx(1.0)
    assert four.R() == pytest.approx(math.sqrt(100 + four.Pz() ** 2))
    assert four.Et() == pytest.approx(40 * 10 / math.sqrt(100 + four.Pz() ** 2))
    assert four.x() == four.X() == pytest.approx(four.Px())


def test_a_transverse_energy_and_its_square_agree():
    four = Math.PtEtaPhiE4D["double"](10.0, 0.5, 1.0, 40.0)
    assert four.Et2() == pytest.approx(four.Et() ** 2)


def test_a_mass_system_works_its_energy_out_and_back():
    four = Math.PxPyPzM4D["double"](3.0, 4.0, 0.0, 2.0)
    assert four.E() == pytest.approx(math.sqrt(25 + 4))
    assert four.M() == pytest.approx(2)
    assert four.E2() == pytest.approx(four.E() ** 2)
    assert four.Mt2() == pytest.approx(four.E() ** 2 - four.Pz() ** 2)
    cartesian = Math.PxPyPzE4D["double"](3.0, 4.0, 0.0, math.sqrt(29))
    assert cartesian.M() == pytest.approx(2)
    assert cartesian.SetPxPyPzE(0.0, 0.0, 0.0, 5.0) is cartesian
    assert cartesian.M() == 5


def test_a_mass_system_sets_every_component_by_name():
    cartesian = Math.PxPyPzE4D["double"](3.0, 4.0, 0.0, math.sqrt(29))
    cartesian.SetE(6.0)
    assert cartesian.E() == 6
    for name, value in (("Px", 1.0), ("Py", 2.0), ("Pz", 3.0), ("Pt", 2.0), ("M", 1.0)):
        getattr(cartesian, f"Set{name}")(value)
        assert getattr(cartesian, name)() == pytest.approx(value)
    for name, value in (("T", 7.0), ("X", 2.0), ("Y", 3.0), ("Z", 4.0), ("Eta", 0.5), ("Phi", 1.0)):
        getattr(cartesian, f"Set{name}")(value)
        assert getattr(cartesian, name)() == pytest.approx(value)
    polar = Math.PtEtaPhiM4D["double"](10.0, 0.5, 1.0, 2.0)
    assert polar.M() == pytest.approx(2)
    polar.SetPt(20.0)
    assert polar.Pt() == 20


def test_a_coordinates_object_compares_prints_and_copies():
    one = Math.Cartesian3D["double"](1.0, 2.0, 3.0)
    two = Math.Cartesian3D["double"](1.0, 2.0, 3.0)
    assert one == two
    assert not one != two
    assert one != Math.Cartesian3D["double"](1.0, 2.0, 4.0)
    assert str(one) == "(1,2,3)"
    assert repr(one) == "<ROOT.Math.Cartesian3D (1,2,3)>"
    assert hash(one) == hash(two)
    assert list(one) == [1, 2, 3]
    assert Math.Cartesian3D["double"](one) == one
    assert one.GetCoordinates() == (1.0, 2.0, 3.0)


def test_a_coordinates_object_is_assigned_and_hashed():
    one = Math.Cartesian3D["double"](1.0, 2.0, 3.0)
    filled = [0.0, 0.0, 0.0]
    assert one.GetCoordinates(filled) == (1.0, 2.0, 3.0)
    assert filled == [1.0, 2.0, 3.0]
    assert one.Coordinates() is one
    other = Math.Polar3D["double"](1.0, 1.0, 1.0)
    other._assign(one)
    assert (other.X(), other.Y(), other.Z()) == pytest.approx((1, 2, 3))
    assert one._destruct() is None


def test_a_coordinates_object_refuses_a_wrong_number_of_components():
    with pytest.raises(TypeError, match="takes 3 numbers, not 2"):
        Math.Cartesian3D["double"](1.0, 2.0)
    with pytest.raises(TypeError, match="takes 2 numbers, not 1"):
        Math.Cartesian2D["double"]([1.0])
    with pytest.raises(TypeError, match="takes 4 numbers, not 2"):
        Math.PxPyPzE4D["double"](1.0, 2.0)


def test_the_vector_classes_answer_the_members_the_coordinates_share():
    vector = Math.XYZVector(3.0, 4.0, 0.0)
    assert vector.Dimension() == 3
    assert Math.XYZVector(1.0, 2.0, 2.0).Mag2() == 9
    assert Math.XYZVector(3.0, 4.0, 0.0).Perp2() == 25
    assert (vector.eta(), vector.phi(), vector.theta()) == pytest.approx(
        (vector.Eta(), vector.Phi(), vector.Theta()))
    assert (vector.mag2(), vector.perp2()) == pytest.approx((vector.Mag2(), vector.Perp2()))
    unit = Math.XYZVector(1.0, 2.0, 2.0).Unit()
    assert (unit.X(), unit.Y(), unit.Z()) == pytest.approx((1 / 3, 2 / 3, 2 / 3))
    assert Math.XYZVector(1.0, 2.0, 2.0).unit() == unit


def test_a_planar_vector_has_two_dimensions():
    assert Math.XYZVector().Unit() == Math.XYZVector()
    turned = Math.XYZVector(1.0, 0.0, 0.0).Rotate(math.pi / 2)
    assert (turned.X(), turned.Y()) == pytest.approx((0, 1))
    two = Math.XYVector(3.0, 4.0)
    assert two.Dimension() == 2
    two.SetXY(1.0, 0.0)
    assert (two.X(), two.Y()) == (1, 0)
    assert two.Rotate(math.pi).X() == pytest.approx(-1)
    four = Math.PxPyPzEVector(1.0, 2.0, 3.0, 4.0)
    assert four.Dimension() == 4
    for name, value in (("T", 5.0), ("X", 0.0), ("Y", 0.0), ("Z", 0.0)):
        assert getattr(four, f"Set{name}")(value) is four


def test_a_vector_is_assigned_and_divided_in_place():
    one = Math.XYZVector(1.0, 2.0, 3.0)
    other = Math.Polar3DVector(2.0, 0.5, 1.0)
    one._assign(other)
    assert (one.X(), one.Y(), one.Z()) == pytest.approx((other.X(), other.Y(), other.Z()))
    one._destruct()
    one /= 2.0
    assert (one.X(), one.Y(), one.Z()) == pytest.approx(
        (other.X() / 2, other.Y() / 2, other.Z() / 2))
    assert Math.LorentzVector is Math.PxPyPzEVector.__mro__[1]


def test_a_two_vector_template_names_the_planar_classes():
    cartesian = Math.DisplacementVector2D[
        "ROOT::Math::Cartesian2D<double>,ROOT::Math::DefaultCoordinateSystemTag"]
    polar = Math.PositionVector2D[
        "ROOT::Math::Polar2D<float>,ROOT::Math::DefaultCoordinateSystemTag"]
    assert cartesian is Math.XYVector
    assert polar is Math.Polar2DVector
    with pytest.raises(TypeError, match="no two-vector coordinates"):
        Math.DisplacementVector2D["ROOT::Math::Polar3D<double>"][0]
    with pytest.raises(TypeError, match="no point coordinates"):
        Math.PositionVector2D["ROOT::Math::Polar3D<double>"][0]


def test_a_name_that_is_no_coordinate_is_refused_in_a_sentence():
    with pytest.raises(TypeError, match="has no coordinate 'Nope'"):
        Math.Cartesian3D["double"](1.0, 2.0, 3.0)._set("Nope", 1.0)


def test_the_whole_coordinates_can_be_set_from_a_sequence():
    point = Math.Cartesian3D["double"](1.0, 2.0, 3.0)
    point.SetCoordinates([4.0, 5.0, 6.0])
    assert (point.X(), point.Y(), point.Z()) == (4, 5, 6)
    point.SetXYZ([7.0, 8.0, 9.0])
    assert (point.X(), point.Y(), point.Z()) == (7, 8, 9)


def test_a_projection_already_on_a_class_is_not_replaced():
    from xrdroot.pyroot.core import coordinates

    class Given(coordinates.Cartesian3D):
        """A class that answers ``X`` and ``SetX`` itself, so the dressing leaves them alone."""

        def X(self) -> float:
            return 42.0

        def SetX(self, value: float) -> None:
            self.kept = value

    made = Given(1.0, 2.0, 3.0)
    coordinates._dress(Given)
    assert made.X() == 42
    made.SetX(7.0)
    assert made.kept == 7.0


def test_a_cylindrical_eta_vector_answers_root_s_beam_formulas():
    along = Math.RhoEtaPhiVector(0.0, 1.0, 0.0)
    assert (along.Z(), along.R(), along.Mag2(), along.Theta()) == (
        1.0 - 22756.0, 0.0, 0.0, 0.0,
    )  # fmt: skip
    down = Math.RhoEtaPhiVector(0.0, -1.0, 0.0)
    assert (down.Z(), down.R(), down.Mag2(), down.Theta()) == (
        -1.0 + 22756.0, 0.0, 0.0, math.pi,
    )  # fmt: skip
    assert Math.RhoEtaPhiVector(0.0, 0.0, 0.0).z() == 0.0
    beyond = Math.RhoEtaPhiVector(0.0, 22758.0, 0.0)
    assert (beyond.Z(), beyond.R(), beyond.Mag2()) == (2.0, 2.0, 4.0)
    below = Math.RhoEtaPhiVector(0.0, -22759.0, 0.0)
    assert (below.Z(), below.R()) == (-3.0, 3.0)


def test_a_cylindrical_eta_vector_projects_every_coordinate_name():
    vector = Math.RhoEtaPhiVector(2.0, 0.5, 1.0)
    assert (vector.X(), vector.x(), vector.Y(), vector.y()) == pytest.approx((
        2.0 * math.cos(1.0), 2.0 * math.cos(1.0),
        2.0 * math.sin(1.0), 2.0 * math.sin(1.0),
    ))
    assert (vector.Z(), vector.z(), vector.R(), vector.r(), vector.Mag()) == pytest.approx((
        2.0 * math.sinh(0.5), 2.0 * math.sinh(0.5), 2.0 * math.cosh(0.5),
        2.0 * math.cosh(0.5), 2.0 * math.cosh(0.5),
    ))
    assert (vector.Mag2(), vector.mag2(), vector.Perp2(), vector.perp2()) == pytest.approx(
        (4.0 * math.cosh(0.5) ** 2, 4.0 * math.cosh(0.5) ** 2, 4.0, 4.0)
    )
    assert (vector.Theta(), vector.theta()) == pytest.approx((
        2.0 * math.atan(math.exp(-0.5)), 2.0 * math.atan(math.exp(-0.5)),
    ))
    assert (vector.rho(), vector.eta(), vector.phi()) == pytest.approx((2.0, 0.5, 1.0))


def test_a_cylindrical_eta_vector_turns_overflows_into_infinities_and_pi():
    huge = Math.RhoEtaPhiVector(1.0, 1000.0, 0.0)
    assert (huge.Z(), huge.R()) == (math.inf, math.inf)
    assert Math.RhoEtaPhiVector(1.0, -1000.0, 0.0).Theta() == math.pi
    near = Math.RhoEtaPhiVector(Math.XYZVector(1e-10, 0.0, 1.0))
    assert near.Z() == pytest.approx(1.0, abs=1e-6)
    normal = Math.RhoEtaPhiVector(Math.XYZVector(1.0, 2.0, 3.0))
    assert (normal.Rho(), normal.Eta()) == pytest.approx(
        (math.sqrt(5.0), math.asinh(3.0 / math.sqrt(5.0)))
    )


def test_eta_max_is_roots_constant_for_either_spelling():
    assert Math.etaMax() == 22756.0
    assert Math.etaMax["long double"]() == 22756.0
    assert Math.etaMax["double"] is Math.etaMax
