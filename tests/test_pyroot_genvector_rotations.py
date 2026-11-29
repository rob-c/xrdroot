"""``ROOT::Math``'s rotations, boosts and transforms, against ROOT's own numbers and identities."""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as ROOT

Math = ROOT.Math


def test_a_rotation_about_an_axis_keeps_its_angle_and_turns_a_vector():
    rotation = Math.RotationZ(0.5)
    # ROOT: RotationZ(0.5) prints Angle 0.5, CosAngle 0.87758256189037276
    # and SinAngle 0.47942553860420301.
    assert rotation.Angle() == 0.5
    assert rotation.GetAngle() == 0.5
    assert rotation.CosAngle() == pytest.approx(0.87758256189037276)
    assert rotation.SinAngle() == pytest.approx(0.47942553860420301)
    turned = rotation * Math.XYZVector(1.0, 0.0, 0.0)
    assert (turned.X(), turned.Y()) == pytest.approx((math.cos(0.5), math.sin(0.5)))
    with pytest.raises(TypeError):
        rotation * "not a vector"
    # A quarter turn about x sends z to -y, and about y sends z to +x, as ROOT's matrices do.
    for axis, turned in ((Math.RotationX, (0, -1, 0)), (Math.RotationY, (1, 0, 0))):
        made = axis(math.pi / 2) * Math.XYZVector(0.0, 0.0, 1.0)
        assert (made.X(), made.Y(), made.Z()) == pytest.approx(turned, abs=1e-12)


def test_two_rotations_about_one_axis_add_and_compose_in_place():
    one, other = Math.RotationZ(0.3), Math.RotationZ(0.4)
    assert (one * other).Angle() == pytest.approx(0.7)
    growing = Math.RotationZ(0.3)
    growing *= Math.RotationZ(0.4)
    assert growing.Angle() == pytest.approx(0.7)
    cross = Math.RotationZ(0.3)
    cross *= Math.RotationX(0.4)
    assert not isinstance(cross, Math.RotationZ) or (
        cross.GetComponents() != Math.RotationZ(0.3).GetComponents())


def test_two_rotations_about_one_axis_are_equal_when_their_angles_are():
    one, other = Math.RotationZ(0.3), Math.RotationZ(0.4)
    assert (one * other) == Math.RotationZ(0.7)
    assert one != other
    assert Math.RotationZ(0.3) == Math.RotationZ(0.3)
    assert one._assign(other) is one
    assert one.Angle() == 0.4
    assert Math.RotationZ(0.0)._destruct() is None
    assert repr(Math.RotationZ(0.5)).startswith("<ROOT.Math.RotationZ")


def test_a_euler_rotation_composes_z_then_y_then_x():
    euler = Math.RotationZYX(0.3, 0.4, 0.5)
    assert (euler.Phi(), euler.Theta(), euler.Psi()) == (0.3, 0.4, 0.5)
    composed = Math.RotationZ(0.3) * Math.RotationY(0.4) * Math.RotationX(0.5)
    assert euler.GetComponents() == pytest.approx(composed.GetComponents())
    assert Math.EulerAngles is Math.RotationZYX
    euler.SetPhi(0.1)
    euler.SetTheta(0.2)
    euler.SetPsi(0.3)
    assert (euler.Phi(), euler.Theta(), euler.Psi()) == (0.1, 0.2, 0.3)
    again = Math.RotationZYX()
    again.SetComponents(0.1, 0.2, 0.3)
    assert (again.Phi(), again.Theta(), again.Psi()) == pytest.approx((0.1, 0.2, 0.3))
    from_matrix = Math.RotationZYX()
    from_matrix.SetComponents(list(euler.GetComponents()))
    assert (from_matrix.Phi(), from_matrix.Theta(), from_matrix.Psi()) == pytest.approx(
        (0.1, 0.2, 0.3))


def test_an_axis_angle_rotation_normalises_its_axis_as_root_does():
    rotation = Math.AxisAngle(Math.XYZVector(1.0, 2.0, 3.0), 0.7)
    # ROOT: AxisAngle(XYZVector(1,2,3), 0.7) prints the axis as (1,2,3)/sqrt(14), angle 0.7.
    assert (rotation.Axis().X(), rotation.Axis().Y(), rotation.Axis().Z()) == pytest.approx(
        (0.2672612419124244, 0.53452248382484879, 0.80178372573727319))
    assert rotation.Angle() == pytest.approx(0.7)
    assert Math.AxisAngle().Axis().Z() == 1
    again = Math.AxisAngle()
    again.SetComponents(0.0, 0.0, 2.0, 0.5)
    assert again.Axis().Z() == pytest.approx(1)
    assert again.Angle() == 0.5
    rebuilt = Math.AxisAngle()
    rebuilt.SetComponents(rotation.GetComponents())
    assert rebuilt.GetComponents() == pytest.approx(rotation.GetComponents())
    assert Math.AxisAngle().Rectify().Axis().Z() == 1


def test_a_quaternion_multiplies_and_inverts_as_its_matrix_does():
    one = Math.Quaternion(0.5, 0.1, 0.2, 0.3)
    other = Math.Quaternion(0.9, 0.2, 0.1, 0.4)
    assert (one.U(), one.I(), one.J(), one.K()) == (0.5, 0.1, 0.2, 0.3)
    product = one * other
    assert _quaternion_matrix(product) == pytest.approx(_matrix_product(one, other))
    # q times its conjugate is ``|q|^2``, as ROOT's product gives it: 0.25+0.01+0.04+0.09.
    assert (one * one.Inverse()).GetComponents() == pytest.approx((0.39, 0, 0, 0), abs=1e-12)
    inverted = Math.Quaternion(0.5, 0.1, 0.2, 0.3)
    inverted.Invert()
    assert (inverted.U(), inverted.I(), inverted.J(), inverted.K()) == (0.5, -0.1, -0.2, -0.3)
    assert one.Distance(one) == pytest.approx(0)
    assert one.Distance(other) > 0


def test_a_quaternion_is_rebuilt_from_its_matrix():
    one = Math.Quaternion(0.5, 0.1, 0.2, 0.3)
    other = Math.Quaternion(0.9, 0.2, 0.1, 0.4)
    rebuilt = Math.Quaternion()
    rebuilt.SetComponents(0.5, 0.1, 0.2, 0.3)
    assert rebuilt.GetComponents() == pytest.approx((0.5, 0.1, 0.2, 0.3))
    # A rotation matrix names the *unit* quaternion, so the numbers come back normalised.
    norm = math.sqrt(0.25 + 0.01 + 0.04 + 0.09)
    unit = Math.Quaternion(0.5 / norm, 0.1 / norm, 0.2 / norm, 0.3 / norm)
    from_matrix = Math.Quaternion()
    from_matrix.SetComponents(_quaternion_matrix(unit))
    read = (abs(from_matrix.U()), abs(from_matrix.I()), abs(from_matrix.J()),
            abs(from_matrix.K()))  # fmt: skip
    assert read == pytest.approx((0.5 / norm, 0.1 / norm, 0.2 / norm, 0.3 / norm), abs=1e-12)
    assert Math.Quaternion().Rectify().U() == pytest.approx(1)
    assert one != other
    assert one == Math.Quaternion(0.5, 0.1, 0.2, 0.3)


def cosine_of(rotation):
    """The xx component of a rotation's matrix, which is where a turned x lands."""
    return rotation.GetComponents()[0]


def _product_of(left, right):
    """The 3x3 product of two rotations' component lists, row-major."""
    return tuple(sum(left[row * 3 + k] * right[k * 3 + column] for k in range(3))
                 for row in range(3) for column in range(3))


def _quaternion_matrix(quaternion):
    """ROOT's quaternion-to-matrix, with each product named once."""
    u, i, j, k = quaternion.GetComponents()
    uu, ii, jj, kk = u * u, i * i, j * j, k * k
    ui, uj, uk, ij, ik, jk = u * i, u * j, u * k, i * j, i * k, j * k
    return (uu + ii - jj - kk, 2 * (ij - uk), 2 * (ik + uj),
            2 * (ij + uk), uu - ii + jj - kk, 2 * (jk - ui),
            2 * (ik - uj), 2 * (jk + ui), uu - ii - jj + kk)  # fmt: skip


def _matrix_product(one, other):
    left, right = _quaternion_matrix(one), _quaternion_matrix(other)
    return tuple(sum(left[row * 3 + k] * right[k * 3 + column] for k in range(3))
                 for row in range(3) for column in range(3))


def test_a_boost_moves_a_four_vector_as_root_moves_it():
    vector = Math.PtEtaPhiMVector(10.0, 0.5, 1.0, 2.0)
    boost = Math.Boost(0.1, 0.2, 0.3)
    moved = boost * vector
    # ROOT: Boost(0.1,0.2,0.3) * PtEtaPhiMVector(10,0.5,1,2) prints 6.8498011736561519
    # 11.308266078028479 9.5512873998617422 16.432399362383705.
    assert (moved.Px(), moved.Py(), moved.Pz(), moved.E()) == pytest.approx(
        (6.8498011736561519, 11.308266078028479, 9.5512873998617422, 16.432399362383705))
    assert moved.M() == pytest.approx(2)
    assert boost.Beta() == pytest.approx(math.sqrt(0.14))
    assert boost.Gamma() == pytest.approx(1 / math.sqrt(0.86))
    beta = boost.BetaVector()
    assert (beta.X(), beta.Y(), beta.Z()) == pytest.approx((0.1, 0.2, 0.3))
    assert boost.GetComponents() == pytest.approx((0.1, 0.2, 0.3))
    back = boost.Inverse() * moved
    assert (back.Px(), back.Py(), back.Pz(), back.E()) == pytest.approx(
        (vector.Px(), vector.Py(), vector.Pz(), vector.E()))


def test_a_boost_inverts_and_assigns():
    boost = Math.Boost(0.1, 0.2, 0.3)
    still = Math.Boost(0.1, 0.2, 0.3)
    still.Invert()
    assert still.GetComponents() == pytest.approx((-0.1, -0.2, -0.3))
    assert boost == Math.Boost(0.1, 0.2, 0.3)
    assert boost != still
    assert boost._assign(Math.Boost()) is boost
    assert boost.GetComponents() == pytest.approx((0, 0, 0))
    assert boost._destruct() is None
    assert repr(Math.Boost(0.5)).startswith("<ROOT.Math.Boost beta=")


def test_an_axial_boost_keeps_the_transverse_momentum():
    vector = Math.PxPyPzEVector(1.0, 2.0, 3.0, 10.0)
    for axial, axis in ((Math.BoostX(0.5), "X"), (Math.BoostY(0.5), "Y"), (Math.BoostZ(0.5), "Z")):
        assert axial.Beta() == pytest.approx(0.5)
        assert axial.GetComponents()[("X", "Y", "Z").index(axis)] == pytest.approx(0.5)
        assert (axial * vector).M() == pytest.approx(vector.M())
    scaled = Math.BoostX()
    scaled.SetBeta(0.5)
    assert scaled.Beta() == pytest.approx(0.5)
    rectangular = Math.BoostX()
    rectangular.SetComponents(0.1, 0.2, 0.3)
    assert rectangular.GetComponents() == pytest.approx((0.1, 0.2, 0.3))
    assert Math.Boost(0.99).Rectify().Beta() == pytest.approx(0.99)
    assert Math.Boost(1.5).Rectify().Beta() == pytest.approx(1.0)
    assert (Math.BoostZ(0.5) * vector).E() > vector.E()


def test_an_axial_boost_has_gamma_for_half_the_speed_of_light():
    assert Math.BoostX(0.5).Gamma() == pytest.approx(1 / math.sqrt(0.75))


def test_an_axial_boost_reads_and_sets_its_components():
    assert (Math.BoostX(0.5) * Math.BoostY(0.5)).GetLorentzRotation() == (
        Math.BoostX(0.5).GetLorentzRotation() * Math.BoostY(0.5).GetLorentzRotation())
    with pytest.raises(TypeError, match="a boost cannot multiply"):
        Math.BoostX(0.5) * 3


def test_a_lorentz_rotation_is_sixteen_numbers_and_composes():
    rotation = Math.LorentzRotation()
    assert rotation.GetComponents() == pytest.approx(Math.LorentzRotation.IDENTITY)
    assert rotation.Rectify() is rotation
    boost = Math.BoostZ(0.5).GetLorentzRotation()
    vector = Math.PxPyPzEVector(1.0, 2.0, 3.0, 10.0)
    assert boost._turned(vector).E() == pytest.approx((Math.BoostZ(0.5) * vector).E())
    assert boost(vector).E() == pytest.approx((Math.BoostZ(0.5) * vector).E())
    assert boost(1.0, 2.0, 3.0, 10.0)[3] == pytest.approx((Math.BoostZ(0.5) * vector).E())
    assert (boost * boost.Inverse()).GetComponents() == pytest.approx(Math.LorentzRotation.IDENTITY)


def test_a_lorentz_rotation_compares_and_refuses_a_short_list():
    rotation = Math.LorentzRotation()
    boost = Math.BoostZ(0.5).GetLorentzRotation()
    assert boost == boost
    assert boost != rotation
    assert boost._assign(rotation) is boost
    assert boost._destruct() is None
    assert repr(rotation).startswith("<ROOT.Math.LorentzRotation")
    with pytest.raises(TypeError, match="cannot multiply"):
        rotation * 3
    with pytest.raises(TypeError, match="takes 16 components"):
        rotation.SetComponents(1, 2, 3)


def test_a_translation_moves_points_and_composes_with_rotations():
    translation = Math.Translation3D(1.0, 2.0, 3.0)
    assert translation.GetComponents() == pytest.approx((1, 2, 3))
    moved = translation * Math.XYZPoint(0.0, 0.0, 0.0)
    assert (moved.X(), moved.Y(), moved.Z()) == pytest.approx((1, 2, 3))
    assert translation(Math.XYZPoint(0.0, 0.0, 0.0)).X() == pytest.approx(1)
    assert translation(0.0, 0.0, 0.0).Z() == pytest.approx(3)
    twice = translation * Math.Translation3D(1.0, 1.0, 1.0)
    assert twice.GetComponents() == pytest.approx((2, 3, 4))
    assert translation.Inverse().GetComponents() == pytest.approx((-1, -2, -3))
    inverted = Math.Translation3D(1.0, 2.0, 3.0)
    inverted.Invert()
    assert inverted.GetComponents() == pytest.approx((-1, -2, -3))


def test_a_translation_inverts_and_reads_a_list():
    translation = Math.Translation3D(1.0, 2.0, 3.0)
    growing = Math.Translation3D(1.0, 2.0, 3.0)
    growing *= Math.Translation3D(1.0, 0.0, 0.0)
    assert growing.GetComponents() == pytest.approx((2, 2, 3))
    assert Math.Translation3D([4.0, 5.0, 6.0]).Vect().X() == 4
    assert Math.Translation3D().Vect().X() == 0
    assert Math.Translation3D(1.0, 2.0, 3.0) == Math.Translation3D(1.0, 2.0, 3.0)
    assert Math.Translation3D(1.0, 2.0, 3.0) != Math.Translation3D()
    assert repr(Math.Translation3D(1.0, 2.0, 3.0)).startswith("<ROOT.Math.Translation3D")
    four = translation * Math.PxPyPzEVector(0.0, 0.0, 0.0, 5.0)
    assert (four.Px(), four.Py(), four.Pz(), four.E()) == pytest.approx((1, 2, 3, 5))
    nine = Math.Translation3D()
    nine.SetComponents([1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 4.0, 5.0, 6.0])
    assert nine.GetComponents() == pytest.approx((4, 5, 6))


def test_a_plane_measures_distances_and_projects_onto_itself():
    plane = Math.Plane3D(1.0, 2.0, 3.0, 4.0)
    # ROOT normalises the four numbers: A 0.2672612419124244, D 1.0690449676496976, and the
    # distance of (1,1,1) is 2.6726124191242437.
    assert (plane.A(), plane.B(), plane.C()) == pytest.approx(
        (0.2672612419124244, 0.53452248382484879, 0.80178372573727319))
    assert plane.HesseDistance() == pytest.approx(1.0690449676496976)
    assert plane.Distance(Math.XYZPoint(1.0, 1.0, 1.0)) == pytest.approx(2.6726124191242437)
    projected = plane.ProjectOntoPlane(Math.XYZPoint(1.0, 1.0, 1.0))
    assert plane.Distance(projected) == pytest.approx(0)
    assert (plane.Normal().X(), plane.Normal().Y(), plane.Normal().Z()) == pytest.approx(
        (plane.A(), plane.B(), plane.C()))
    assert Math.Plane3D().C() == 1
    through = Math.Plane3D(Math.XYZVector(0.0, 0.0, 1.0), Math.XYZPoint(0.0, 0.0, 5.0))
    assert through.D() == pytest.approx(-5)


def test_a_plane_is_built_from_a_normal_a_point_or_three_points():
    plane = Math.Plane3D(1.0, 2.0, 3.0, 4.0)
    through = Math.Plane3D(Math.XYZVector(0.0, 0.0, 1.0), Math.XYZPoint(0.0, 0.0, 5.0))
    three = Math.Plane3D(Math.XYZPoint(0.0, 0.0, 0.0), Math.XYZPoint(1.0, 0.0, 0.0),
                         Math.XYZPoint(0.0, 1.0, 0.0))  # fmt: skip
    assert three.Distance(Math.XYZPoint(0.0, 0.0, 2.0)) == pytest.approx(2)
    assert plane == Math.Plane3D(1.0, 2.0, 3.0, 4.0)
    assert plane != through
    assert plane._assign(through) is plane
    assert plane.D() == pytest.approx(-5)
    assert plane._destruct() is None
    assert repr(three).startswith("<ROOT.Math.Plane3D")


def test_a_transform_applies_its_rotation_and_then_its_translation():
    transform = Math.Transform3D(Math.RotationZ(0.5), Math.XYZVector(1.0, 2.0, 3.0))
    assert transform.Translation().GetComponents() == pytest.approx((1, 2, 3))
    assert transform.GetDecomposition()[0].GetComponents() == pytest.approx(
        Math.RotationZ(0.5).GetComponents())
    point = Math.XYZPoint(1.0, 0.0, 0.0)
    moved = transform * point
    assert (moved.X(), moved.Y(), moved.Z()) == pytest.approx(
        (1 + math.cos(0.5), 2 + math.sin(0.5), 3))
    assert (transform * transform.Inverse() * point).X() == pytest.approx(point.X())
    assert transform(point).X() == pytest.approx(moved.X())
    assert transform(1.0, 0.0, 0.0).X() == pytest.approx(moved.X())
    assert transform.ApplyInverse(moved).X() == pytest.approx(point.X())


def test_a_transform_inverts_and_applies_its_inverse():
    transform = Math.Transform3D(Math.RotationZ(0.5), Math.XYZVector(1.0, 2.0, 3.0))
    point = Math.XYZPoint(1.0, 0.0, 0.0)
    moved = transform * point
    assert transform.ApplyInverse(moved).X() == pytest.approx(point.X())
    inverted = Math.Transform3D(Math.RotationZ(0.5), Math.XYZVector(1.0, 2.0, 3.0))
    inverted.Invert()
    assert inverted(moved).X() == pytest.approx(point.X())


def test_a_transform_composes_with_a_rotation_and_a_translation():
    transform = Math.Transform3D(Math.RotationZ(0.5), Math.XYZVector(1.0, 2.0, 3.0))
    point = Math.XYZPoint(1.0, 0.0, 0.0)
    growing = Math.Transform3D(Math.RotationZ(0.5), Math.XYZVector(1.0, 2.0, 3.0))
    growing *= Math.RotationZ(0.5)
    assert growing is not None
    assert growing(point).X() == pytest.approx(
        (Math.Transform3D(Math.RotationZ(1.0), Math.XYZVector(1.0, 2.0, 3.0)) * point).X())
    assert (transform * Math.PxPyPzEVector(1.0, 0.0, 0.0, 5.0)).E() == pytest.approx(5)
    composed = (transform * Math.Translation3D(1.0, 0.0, 0.0)).Translation()
    assert composed.GetComponents() == pytest.approx(
        (1 + math.cos(0.5), 2 + math.sin(0.5), 3))


def test_a_transform_reads_and_sets_twelve_components():
    twelve = Math.Transform3D()
    twelve.SetComponents([1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 4.0, 5.0, 6.0])
    assert twelve.GetComponents() == pytest.approx((1, 0, 0, 0, 1, 0, 0, 0, 1, 4, 5, 6))
    listed = Math.Transform3D([1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 2.0, 3.0])
    assert listed.Translation().Vect().X() == 1
    moved_only = Math.Transform3D(None, Math.XYZVector(1.0, 2.0, 3.0))
    assert moved_only.Translation().Vect().X() == pytest.approx(1)
    assert twelve == Math.Transform3D().SetComponents([1, 0, 0, 0, 1, 0, 0, 0, 1, 4, 5, 6])
    assert repr(twelve).startswith("<ROOT.Math.Transform3D")
    with pytest.raises(TypeError, match="takes 12 components"):
        twelve.SetComponents(1, 2, 3)


def test_rotation_components_are_read_set_and_rectified():
    rotation = Math.RotationZ(0.5)
    assert rotation.GetComponents() == pytest.approx(
        (math.cos(0.5), -math.sin(0.5), 0, math.sin(0.5), math.cos(0.5), 0, 0, 0, 1))
    filled = [0.0] * 9
    assert rotation.GetComponents(filled) == pytest.approx(rotation.GetComponents())
    assert filled == pytest.approx(list(rotation.GetComponents()))
    rebuilt = Math.Rotation3D()
    rebuilt.SetComponents(rotation.GetComponents())
    assert rebuilt == rotation
    assert rebuilt.Inverse() == Math.RotationZ(-0.5)


def test_a_rotation_is_rebuilt_inverted_and_rectified():
    rotation = Math.RotationZ(0.5)
    in_place = Math.Rotation3D()
    in_place.SetComponents(rotation.GetComponents())
    in_place.Invert()
    assert in_place == Math.RotationZ(-0.5)
    skewed = Math.Rotation3D()
    skewed.SetComponents(2.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    skewed.Rectify()
    assert skewed.GetComponents()[:3] == pytest.approx((1, 0, 0))
    assert Math.Rotation3D() == Math.Rotation3D()
    assert Math.Rotation3D() != Math.RotationZ(0.5)
    assert hash(Math.Rotation3D()) == hash(Math.Rotation3D())
    assert repr(Math.Rotation3D()).startswith("<ROOT.Math.Rotation3D")
    with pytest.raises(TypeError, match="9 components"):
        Math.Rotation3D(1.0, 2.0)
    turned = Math.RotationZ(0.5) * Math.PxPyPzEVector(1.0, 0.0, 0.0, 5.0)
    assert turned.E() == 5


def test_the_coordinate_system_tags_are_empty_markers():
    for tag in (Math.DefaultCoordinateSystemTag, Math.GlobalCoordinateSystemTag,
                Math.LocalCoordinateSystemTag):  # fmt: skip
        made = tag()
        assert made._assign(made) is made
        assert made._destruct() is None


def test_the_tags_the_namespaces_and_the_exceptions_are_there():
    assert Math.Impl.Translation3D is Math.Translation3D
    assert Math.Impl.Plane3D is Math.Plane3D
    assert Math.Impl.Transform3D is Math.Transform3D
    assert Math.GenVector_detail.BitReproducible is Math.BitReproducible
    assert Math.GenVector_detail.BitReproducibleException is Math.BitReproducibleException
    assert Math.gv_detail.ERROR_This_Rotation_Conversion_is_NOT_Supported()._assign(1) is not None
    failure = Math.GenVector_exception("a conversion failed")
    assert failure.what() == "a conversion failed"


def test_the_exceptions_carry_a_message_and_a_switch():
    failure = Math.GenVector_exception("a conversion failed")
    failure.EnableThrow()
    assert Math.GenVector_exception.ENABLED is True
    failure.DisableThrow()
    assert Math.GenVector_exception.ENABLED is False
    assert failure._assign(1) is failure
    assert failure._destruct() is None
    breakage = Math.BitReproducibleException("stored value differs")
    assert breakage.what() == "stored value differs"
    assert breakage._assign(1) is breakage
    assert breakage._destruct() is None


def test_a_double_is_stored_bit_for_bit_as_root_stores_it():
    assert Math.BitReproducible.D2x(1.0) == 4607182418800017408
    low, high = Math.BitReproducible.Dto2longs(1.0)
    assert (low, high) == (0, 1072693248)
    assert Math.BitReproducible.Longs2double((low, high)) == 1.0
    written = Math.BitReproducible.Output(-2.5)
    assert written[0] == 0
    assert Math.BitReproducible.Input(written) == -2.5
    filled: list[float] = []
    Math.BitReproducible.Output(2.5, filled)
    assert len(filled) == 3
    assert Math.BitReproducible()._destruct() is None


def test_a_vector_of_genvector_objects_is_the_std_vector_of_them():
    made = ROOT.vector["ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >"]
    vector = made()
    vector.push_back(Math.PxPyPzEVector(1.0, 2.0, 3.0, 4.0))
    assert vector.size() == 1
    assert vector[0].E() == 4


def test_every_form_of_a_call_and_every_way_of_setting_components():
    rotation = Math.RotationZ(0.5)
    assert rotation((1.0, 0.0, 0.0)).X() == pytest.approx(math.cos(0.5))
    assert rotation(Math.XYZVector(1.0, 0.0, 0.0)).Y() == pytest.approx(math.sin(0.5))
    assert rotation(1.0, 0.0, 0.0).X() == pytest.approx(math.cos(0.5))
    four = rotation(Math.PxPyPzEVector(1.0, 0.0, 0.0, 5.0))
    assert four.E() == 5
    plain = Math.Rotation3D()
    plain._assign(rotation)
    assert plain.GetComponents() == pytest.approx(rotation.GetComponents())


def test_reading_an_axis_rotation_back_out_of_another_axis_matrix():
    for axis, angle in ((Math.RotationX, 0.4), (Math.RotationY, 0.3), (Math.RotationZ, 0.2)):
        made = axis()
        made.SetComponents(axis(angle).GetComponents())
        assert made.Angle() == pytest.approx(angle)
    crossed = Math.RotationZ(0.2)
    crossed._assign(Math.RotationZ(0.9))
    assert crossed.Angle() == pytest.approx(0.9)
    crossed._assign(Math.RotationX(0.9))
    assert crossed.GetComponents() == pytest.approx(Math.RotationX(0.9).GetComponents())
    assert crossed != Math.RotationZ(0.9)


def test_a_euler_rotation_can_be_composed_and_read_at_its_singularity():
    one, other = Math.RotationZYX(0.1, 0.2, 0.3), Math.RotationZYX(0.4, 0.5, 0.6)
    composed = one * other
    assert composed.GetComponents() == pytest.approx(
        _product_of(one.GetComponents(), other.GetComponents()))
    assert one == Math.RotationZYX(0.1, 0.2, 0.3)
    assert one != other
    # Theta at a quarter turn is the singularity: ROOT reads phi from the other row and psi as 0.
    locked = Math.RotationZYX(0.5, math.pi / 2, 0.0)
    read = Math.RotationZYX()
    read.SetComponents(locked.GetComponents())
    assert read.Psi() == pytest.approx(0)
    assert read.Theta() == pytest.approx(math.pi / 2)


def test_a_quaternion_reads_into_a_destination_and_composes_with_a_vector():
    quaternion = Math.Quaternion(0.5, 0.1, 0.2, 0.3)
    filled = [0.0] * 4
    assert quaternion.GetComponents(filled) == pytest.approx((0.5, 0.1, 0.2, 0.3))
    assert filled == pytest.approx([0.5, 0.1, 0.2, 0.3])
    turned = quaternion * Math.XYZVector(1.0, 0.0, 0.0)
    assert turned.X() != 1
    assert quaternion != Math.RotationZ(0.5)
    # Every branch of ROOT's matrix-to-quaternion extraction: the biggest diagonal decides.
    for angle, axis in ((math.pi, "x"), (math.pi, "y"), (math.pi, "z")):
        made = {"x": Math.RotationX(angle), "y": Math.RotationY(angle), "z": Math.RotationZ(angle)}
        read = Math.Quaternion()
        read.SetComponents(made[axis].GetComponents())
        assert abs(read.U()) == pytest.approx(0, abs=1e-12)


def test_a_boost_in_every_form():
    boost = Math.Boost(0.1, 0.2, 0.3)
    filled = [0.0, 0.0, 0.0]
    assert boost.GetComponents(filled) == pytest.approx((0.1, 0.2, 0.3))
    assert filled == pytest.approx([0.1, 0.2, 0.3])
    listed = Math.BoostX()
    listed.SetComponents([0.2, 0.0, 0.0])
    assert listed.GetComponents() == pytest.approx((0.2, 0, 0))


def test_a_boost_takes_four_numbers_and_an_identity_boost_is_no_boost():
    boost = Math.Boost(0.1, 0.2, 0.3)
    assert Math.Boost().GetLorentzRotation().GetComponents() == pytest.approx(
        Math.LorentzRotation.IDENTITY)
    four = boost(Math.PxPyPzEVector(1.0, 2.0, 3.0, 10.0))
    assert four.E() > 10
    assert boost(1.0, 2.0, 3.0, 10.0)[3] == pytest.approx(four.E())
    assert hash(Math.Boost(0.1, 0.2, 0.3)) == hash(Math.Boost(0.1, 0.2, 0.3))
    assert Math.BoostX(0.5).Rectify().Beta() == pytest.approx(0.5)
    assert Math.Boost(0.99).Rectify().Beta() == pytest.approx(0.99)
    assert Math.Boost(1.5).Rectify().Beta() == pytest.approx(1.0)
    with pytest.raises(TypeError, match="a boost cannot multiply"):
        Math.BoostX(0.5) * 3


def test_a_lorentz_rotation_reads_writes_and_multiplies_in_every_form():
    rotation = Math.LorentzRotation()
    filled = [0.0] * 16
    assert rotation.GetComponents(filled) == pytest.approx(Math.LorentzRotation.IDENTITY)
    assert filled == pytest.approx(list(Math.LorentzRotation.IDENTITY))
    listed = Math.LorentzRotation()
    listed.SetComponents(list(Math.LorentzRotation.IDENTITY))
    assert listed.GetComponents() == pytest.approx(Math.LorentzRotation.IDENTITY)
    growing = Math.LorentzRotation()
    growing.Invert()
    assert growing.GetComponents() == pytest.approx(Math.LorentzRotation.IDENTITY)
    assert (rotation * Math.BoostZ(0.5)).GetComponents() == pytest.approx(
        Math.BoostZ(0.5).GetLorentzRotation().GetComponents())
    assert (rotation * Math.PxPyPzEVector(1.0, 2.0, 3.0, 4.0)).E() == pytest.approx(4)
    assert hash(Math.LorentzRotation()) == hash(Math.LorentzRotation())
    assert Math.LorentzRotation.IDENTITY[0] == 1


def test_a_translation_reads_into_a_destination_and_takes_nine_numbers():
    translation = Math.Translation3D(1.0, 2.0, 3.0)
    filled = [0.0, 0.0, 0.0]
    assert translation.GetComponents(filled) == pytest.approx((1, 2, 3))
    assert filled == pytest.approx([1, 2, 3])
    nine = Math.Translation3D()
    nine.SetComponents(1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 4.0, 5.0, 6.0)
    assert nine.GetComponents() == pytest.approx((4, 5, 6))
    assert nine == Math.Translation3D(4.0, 5.0, 6.0)
    assert nine != translation


def test_a_transform_reads_into_a_destination_and_takes_a_list_of_nine():
    transform = Math.Transform3D(Math.RotationZ(0.5), Math.XYZVector(1.0, 2.0, 3.0))
    filled = [0.0] * 12
    assert transform.GetComponents(filled) == pytest.approx(transform.GetComponents())
    assert filled == pytest.approx(list(transform.GetComponents()))
    rotated = Math.Transform3D([1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0])
    assert rotated.Translation().Vect().X() == 0
    assert rotated.Rotation().GetComponents() == pytest.approx((1, 0, 0, 0, 1, 0, 0, 0, 1))


def test_a_plane_with_no_normal_keeps_its_numbers_as_they_are():
    degenerate = Math.Plane3D(0.0, 0.0, 0.0, 3.0)
    assert (degenerate.A(), degenerate.HesseDistance()) == (0, 3)


def test_the_edges_of_the_templates_and_the_arithmetic_that_refuses():
    # A scalar subscript names the same class, and a rotation cannot multiply a number.
    assert Math.Transform3D["double"] is Math.Transform3D
    assert Math.Plane3D["double"] is Math.Plane3D
    assert Math.Translation3D["double"] is Math.Translation3D
    with pytest.raises(TypeError, match="cannot multiply int"):
        Math.RotationZ(0.5) * 3
    with pytest.raises(TypeError, match="turns three numbers"):
        Math.RotationZ(0.5) * (1.0, 2.0)
    # A Lorentz rotation can be built from its sixteen numbers, inverts in place, and composes
    # with a boost and a four-vector.
    from_numbers = Math.LorentzRotation(*Math.BoostZ(0.5).GetLorentzRotation().GetComponents())
    assert from_numbers == Math.BoostZ(0.5).GetLorentzRotation()
    # A translation's nine numbers and its three are the two ways of naming one.
    three = Math.Translation3D()
    three.SetComponents(1.0, 2.0, 3.0)
    assert three.GetComponents() == pytest.approx((1, 2, 3))
    assert Math.BitReproducible()._assign(1) is not None


def test_the_remaining_template_and_boost_forms():
    # An axis-angle rotation with no axis turns about z, and reading a matrix that is the
    # identity gives that axis back with an angle of zero.
    identity = Math.AxisAngle()
    identity.SetComponents([1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0])
    assert identity.Angle() == pytest.approx(0)
    assert identity.Axis().Z() == 1
    quarter = Math.AxisAngle(Math.XYZVector(0.0, 0.0, 1.0), 0.5)
    assert quarter.Angle() == 0.5
    assert quarter.GetAngle() == 0.5
    # Comparing across the rotation families falls back to the matrices.
    assert Math.RotationZ(0.5) != Math.Rotation3D()
    assert Math.RotationZYX(0.1, 0.2, 0.3) != Math.Rotation3D()
    euler = Math.RotationZYX(0.1, 0.2, 0.3)
    turned = euler * Math.XYZVector(1.0, 0.0, 0.0)
    assert turned.X() == pytest.approx(cosine_of(euler))
