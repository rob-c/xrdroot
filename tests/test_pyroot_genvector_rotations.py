"""GenVector's rotations, boosts, motions and planes, against what ROOT 6.40.04 does with them.

``data/genvector_classes.C`` makes one of each, converts every one to every other, multiplies
every pair ROOT multiplies, and inverts, applies, rectifies and prints them;
``data/genvector-classes-6.40.txt`` is what ROOT printed of it. The arithmetic is
``pymaths.rotations``, tested there to the last bit; what is tested here is which of it each
class does, and every form in which numbers are given and handed out.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.cppstd.streams import cout
from xrdroot.pycint.execute import run

Math = ROOT.Math
DATA = Path(__file__).parent / "data"
#: A number as a stream writes one.
NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:e[-+]\d+)?")
#: Fifteen digits were printed. Off the arm64 Mac that printed them products are not fused
#: into sums, which moves the last of a number and more of one that is a difference.
DIGITS = {"rel": 1e-12, "abs": 1e-13}


@pytest.fixture(autouse=True)
def _the_stream_as_it_was():
    """``cout``'s precision is the process's, and the macro sets it."""
    before = cout.precision()
    yield
    cout.precision(before)


def test_every_class_is_converted_multiplied_inverted_and_printed_as_root_does_it(capsys):
    run(DATA / "genvector_classes.C", use_cache=False)
    ours = capsys.readouterr().out
    roots = (DATA / "genvector-classes-6.40.txt").read_text()
    assert NUMBER.sub("#", ours) == NUMBER.sub("#", roots)
    assert list(map(float, NUMBER.findall(ours))) == pytest.approx(
        list(map(float, NUMBER.findall(roots))), **DIGITS
    )


def test_a_printed_object_says_what_it_is_and_is_streamed_at_six_digits():
    assert str(Math.RotationX(1 / 3)) == " RotationX(0.333333) "
    assert repr(Math.EulerAngles(0.1, 0.2, 0.3)) == "<ROOT.Math.EulerAngles (0.1,0.2,0.3)>"


def test_each_angle_is_set_on_its_own():
    euler = Math.EulerAngles(0.1, 0.2, 0.3)
    euler.SetPhi(1.0)
    euler.SetTheta(1.5)
    euler.SetPsi(0.5)
    assert (euler.Phi(), euler.Theta(), euler.Psi()) == (1.0, 1.5, 0.5)
    euler.Rectify()
    assert euler == Math.EulerAngles(1.0, 1.5, 0.5)


def test_an_axial_turn_tells_its_angle_and_its_sine_and_cosine():
    turn = Math.RotationY()
    turn.SetAngle(0.5)
    turn.Rectify()
    assert (turn.SinAngle(), turn.CosAngle()) == pytest.approx((math.sin(0.5), math.cos(0.5)))
    angle = Cell(0.0, "double")
    assert turn.GetAngle(angle) is None
    assert angle.value == turn.GetAngle() == turn.Angle() == pytest.approx(0.5)


def test_a_quaternion_names_its_four_numbers():
    q = Math.Quaternion(0.1, 0.2, 0.3, 0.4)
    assert (q.U(), q.I(), q.J(), q.K()) == q.GetComponents() == (0.1, 0.2, 0.3, 0.4)


def test_an_axis_angle_is_kept_about_an_axis_of_unit_length():
    given = Math.AxisAngle(Math.XYZVector(0.0, 3.0, 4.0), 0.5)
    assert given.GetComponents() == pytest.approx((0.0, 0.6, 0.8, 0.5))
    assert given == Math.AxisAngle([0.0, 3.0, 4.0, 0.5])
    assert given.Distance(given) == 0.0
    assert (given.Angle(), Math.AxisAngle(given)) == (0.5, given)


def test_every_form_of_one_rotation_turns_a_vector_to_the_same_place():
    euler = Math.EulerAngles(0.1, 0.2, 0.3)
    for kind in (Math.Rotation3D, Math.Quaternion, Math.AxisAngle, Math.RotationZYX):
        form = kind(euler)
        assert kind(form) == form
        assert Math.Quaternion(euler).Distance(Math.Quaternion(form)) == pytest.approx(0, abs=1e-7)
        turned, wanted = form * Math.XYZVector(1, 2, 3), euler * Math.XYZVector(1, 2, 3)
        assert tuple(turned) == pytest.approx(tuple(wanted))


def test_a_turn_about_an_axis_is_made_of_no_other_rotation():
    assert Math.RotationX(Math.RotationX(0.5)).Angle() == pytest.approx(0.5)
    with pytest.raises(TypeError, match="cannot be made of a RotationY"):
        Math.RotationX(Math.RotationY(0.5))


def test_equal_turns_have_equal_hashes_and_are_not_those_of_another_class():
    assert hash(Math.RotationX(0.1)) == hash(Math.RotationX(0.1))
    assert hash(Math.Boost(0.1, 0.2, 0.3)) == hash(Math.Boost(0.1, 0.2, 0.3))
    assert Math.RotationX(0.1) != Math.RotationY(0.1)
    assert Math.RotationX(0.1)._destruct() is None


def test_what_is_multiplied_in_place_stays_the_object_it_is():
    turn = same = Math.Quaternion(Math.RotationX(0.2))
    turn *= Math.RotationX(0.3)
    assert turn is same
    assert Math.Distance(turn, Math.RotationX(0.5)) == pytest.approx(0.0, abs=1e-7)


def test_numbers_are_given_and_taken_in_every_form():
    matrix = Math.Rotation3D(range(9))
    assert matrix.GetComponents() == tuple(range(9))
    row = np.zeros(9)
    assert matrix.GetComponents(row) is None
    assert list(row) == list(range(9))
    held = ROOT.std.vector["double"](11)
    matrix.GetComponents(held.begin() + 2, held.end())
    assert list(held) == [0, 0, *range(9)]
    assert Math.Rotation3D(held.begin() + 2, held.end()) == matrix
    by_reference = Cell(np.zeros(9), "double")
    matrix.GetComponents(by_reference)
    assert Math.Rotation3D(by_reference) == matrix


def test_numbers_that_are_not_as_many_as_there_must_be_are_refused():
    with pytest.raises(TypeError, match="a rotation takes 9 components, not 2"):
        Math.Rotation3D(1.0, 2.0)
    with pytest.raises(TypeError, match="a rotation takes 4 components, not 2"):
        Math.Quaternion([1.0, 2.0])
    with pytest.raises(TypeError, match="the 3 components are written to"):
        Math.EulerAngles().GetComponents(1.0, 2.0, 3.0)


def test_a_rotation_turns_vectors_of_any_kind_and_nothing_else():
    quarter = Math.RotationZ(math.pi / 2)
    turned = quarter * ROOT.TVector3(1.0, 0.0, 5.0)
    assert isinstance(turned, ROOT.TVector3)
    assert (turned.X(), turned.Y(), turned.Z()) == pytest.approx((0.0, 1.0, 5.0))
    with pytest.raises(TypeError, match="int is not a vector"):
        quarter * 3
    with pytest.raises(TypeError, match="does not turn a XYVector"):
        quarter * Math.XYVector(1.0, 2.0)

    class ForeignVector:
        def __init__(self, x, y, z):
            self._p = x, y, z

        def x(self):
            return self._p[0]

        def y(self):
            return self._p[1]

        def z(self):
            return self._p[2]

    turned = quarter * ForeignVector(1.0, 0.0, 5.0)
    assert isinstance(turned, ForeignVector)
    assert (turned.x(), turned.y(), turned.z()) == pytest.approx((0.0, 1.0, 5.0))


def test_what_is_not_a_rotation_is_no_rotation():
    with pytest.raises(TypeError, match="cannot be made of a Boost"):
        Math.EulerAngles()._assign(Math.Boost())
    with pytest.raises(TypeError, match="cannot be made of a Plane3D"):
        Math.LorentzRotation(Math.Plane3D())
    with pytest.raises(TypeError):
        Math.RotationX(0.1) * Math.Plane3D()


def test_a_matrix_is_read_into_a_rotation_and_filled_from_one():
    turn = Math.Rotation3D(Math.RotationZ(0.5))
    matrix = ROOT.TMatrixD(3, 3)
    turn.GetRotationMatrix(matrix)
    assert Math.Rotation3D(matrix) == turn
    moved = Math.LorentzRotation(Math.Boost(0.1, 0.2, 0.3))
    matrix4 = ROOT.TMatrixD(4, 4)
    moved.GetRotationMatrix(matrix4)
    assert Math.LorentzRotation(matrix4) == moved
    shifted = Math.Transform3D(turn, Math.XYZVector(1.0, 2.0, 3.0))
    shifted.GetTransformMatrix(matrix4)
    assert Math.Transform3D(matrix4) == shifted


def test_a_boost_is_made_of_a_velocity_and_gives_it_back():
    boost = Math.Boost(Math.XYZVector(0.1, 0.2, 0.3))
    boost.Rectify()
    assert boost.GetComponents() == pytest.approx((0.1, 0.2, 0.3))
    assert Math.Boost(boost) == boost != Math.BoostX(0.1)
    assert Math.BoostX(Math.BoostX(0.5)).Gamma() == pytest.approx(1 / math.sqrt(0.75))
    along = Math.BoostZ(0.25)
    along.Rectify()
    assert along.GetComponents() == (0.25,)
    sixteen = np.zeros(16)
    along.GetLorentzRotation(sixteen)
    assert tuple(sixteen) == Math.LorentzRotation(along).GetComponents()


def test_a_boost_that_has_drifted_to_no_energy_is_left_as_it_is():
    boost = Math.Boost()
    boost._b = (*boost._b[:9], -1.0)
    boost.Rectify()
    assert boost._b[9] == -1.0


def test_a_boost_moves_four_vectors_and_nothing_else():
    moved = Math.BoostX(0.6) * ROOT.TLorentzVector(0.0, 0.0, 0.0, 4.0)
    assert (moved.X(), moved.T()) == pytest.approx((3.0, 5.0))
    with pytest.raises(TypeError, match="a four-vector, which a XYZVector is not"):
        Math.Boost() * Math.XYZVector(1.0, 2.0, 3.0)
    with pytest.raises(TypeError):
        Math.Boost() * Math.Boost()


def test_a_lorentz_rotation_is_made_of_the_four_axes_it_moves():
    moved = Math.LorentzRotation(Math.Boost(0.1, 0.2, 0.3))
    axes = [Math.PxPyPzEVector() for _ in range(4)]
    moved.GetComponents(*axes)
    assert axes[3].E() == moved.GetComponents()[15]
    assert Math.LorentzRotation(*axes) == moved


@pytest.mark.parametrize(
    ("diagonal", "fault"),
    [((1, 1, 1, 1), ""), ((1, 1, 1, -1), "Non-positive TT"), ((0, 1, 1, 1), "Non-spacelike X"),
     ((1, 0, 1, 1), "Non-spacelike Y"), ((1, 1, 0, 1), "Non-spacelike Z")],
)  # fmt: skip
def test_what_is_no_lorentz_rotation_is_found_out_when_it_is_rectified(diagonal, fault):
    numbers = np.diag(np.array(diagonal, dtype=float)).ravel()
    kept = Math.LorentzRotation(numbers)
    kept.Rectify()  # says nothing, and ROOT changes nothing either
    assert kept.GetComponents() == tuple(numbers)
    Math.GenVector_exception.EnableThrow()
    try:
        if fault:
            with pytest.raises(Math.GenVector_exception, match=f"{fault}.* - cannot rectify"):
                kept.Rectify()
        else:
            kept.Rectify()
    finally:
        Math.GenVector_exception.DisableThrow()


def test_a_time_row_longer_in_space_than_in_time_is_no_lorentz_rotations():
    numbers = list(Math.LorentzRotation().GetComponents())
    numbers[12] = 2.0
    Math.GenVector_exception.EnableThrow()
    try:
        with pytest.raises(Math.GenVector_exception, match="Non-timelike time row"):
            Math.LorentzRotation(numbers).Rectify()
    finally:
        Math.GenVector_exception.DisableThrow()


def test_a_translation_is_given_its_shift_in_every_form():
    shift = Math.Translation3D(1.0, 2.0, 3.0)
    assert Math.Translation3D([1.0, 2.0, 3.0]) == Math.Translation3D(shift) == shift
    again = Math.Translation3D()
    again.SetXYZ(1, 2, 3)
    assert again == shift
    assert (again.Vect().X(), again.Vect().Z()) == (1.0, 3.0)


def test_a_point_is_moved_into_another_and_a_vector_is_left_where_it_is():
    point = Math.XYZPoint()
    Math.Translation3D(1.0, 2.0, 3.0).Transform(Math.XYZPoint(1.0, 1.0, 1.0), point)
    assert (point.X(), point.Y(), point.Z()) == (2.0, 3.0, 4.0)
    Math.Transform3D(Math.XYZVector(1.0, 0.0, 0.0)).Transform(point, point)
    assert point.X() == 3.0
    vector = Math.XYZVector(1.0, 1.0, 1.0)
    assert Math.Translation3D(1.0, 2.0, 3.0) * vector == vector
    moved = Math.Translation3D(0.0, 0.0, 1.0) * Math.Plane3D(0.0, 0.0, 1.0, 0.0)
    assert moved.HesseDistance() == -1.0


def test_a_motion_moves_what_has_a_place_and_nothing_else():
    for motion in (Math.Translation3D(), Math.Transform3D()):
        with pytest.raises(TypeError, match="does not move a int"):
            motion * 3


def test_a_transform_is_copied_and_set_from_its_twelve_numbers():
    numbers = [1.0, 0.0, 0.0, 1.0, 0.0, 1.0, 0.0, 2.0, 0.0, 0.0, 1.0, 3.0]
    made = Math.Transform3D(numbers)
    assert Math.Transform3D(made) == made
    assert made.Translation() == Math.Translation3D(1.0, 2.0, 3.0)
    assert made.GetComponents() == tuple(numbers)


def test_a_transform_that_flattens_space_is_not_inverted_and_says_so(capsys):
    flat = Math.Transform3D([0.0] * 12)
    flat.Invert()
    assert flat.GetComponents() == (0.0,) * 12
    assert capsys.readouterr().err == "Transform3D::inverse error: zero determinant\n"


def test_points_on_one_line_or_not_as_far_apart_after_are_complained_of(capsys):
    origin, x, y = Math.XYZPoint(), Math.XYZPoint(1, 0, 0), Math.XYZPoint(0, 1, 0)
    Math.Transform3D(origin, x, Math.XYZPoint(2, 0, 0), origin, x, y)
    assert "Transform3D: Error : zero angle between axes\n" in capsys.readouterr().err
    Math.Transform3D(origin, x, y, origin, x, Math.XYZPoint(1, 1, 0))
    assert capsys.readouterr().err == "Transform3D: Warning: angles between axes are not equal\n"


def test_a_plane_names_its_numbers_and_projects_a_point_onto_itself():
    plane = Math.Plane3D(0.0, 0.0, 2.0, -6.0)
    assert (plane.A(), plane.B(), plane.C(), plane.D()) == (0.0, 0.0, 1.0, -3.0)
    assert Math.Plane3D(plane) == plane
    below = plane.ProjectOntoPlane(Math.XYZPoint(1.0, 2.0, 5.0))
    assert (below.X(), below.Y(), below.Z()) == (1.0, 2.0, 3.0)


def test_a_template_of_a_number_is_the_class_itself():
    assert Math.Transform3D["double"] is Math.Transform3D
    assert Math.Plane3D["double"] is Math.Plane3D
    assert Math.Translation3D["double"] is Math.Translation3D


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


def test_nothing_is_thrown_until_it_is_asked_for_and_the_switch_says_what_it_was():
    assert Math.GenVector_exception.EnableThrow() is False
    try:
        assert Math.GenVector_exception.EnableThrow() is True
        with pytest.raises(Math.GenVector_exception, match="speed >= c"):
            Math.Boost(1.0, 1.0, 1.0)
        with pytest.raises(Math.GenVector_exception, match="BoostY represents speed >= c"):
            Math.BoostY(1.0)
        with pytest.raises(Math.GenVector_exception, match="indices i and j"):
            Math.Rotation3D()(3, 0)
    finally:
        assert Math.GenVector_exception.DisableThrow() is True
    assert Math.Boost(1.0, 1.0, 1.0) == Math.Boost()
    assert Math.Rotation3D()(3, 0) == 0.0


def test_the_exceptions_carry_a_message():
    failure = Math.GenVector_exception("a conversion failed")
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
    assert Math.BitReproducible()._assign(1) is not None


def test_a_vector_of_genvector_objects_is_the_std_vector_of_them():
    made = ROOT.vector["ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >"]
    vector = made()
    vector.push_back(Math.PxPyPzEVector(1.0, 2.0, 3.0, 4.0))
    assert vector.size() == 1
    assert vector[0].E() == 4


def test_a_transform_returns_its_rotation_as_the_named_template_kind():
    source = Math.RotationZYX(0.1, 0.2, 0.3)
    transform = Math.Transform3D(source)
    converted = transform.Rotation["RotationZYX"]()
    qualified = transform.Rotation["ROOT::Math::RotationZYX"]()
    assert converted.Phi() == pytest.approx(source.Phi())
    assert converted.Theta() == pytest.approx(source.Theta())
    assert converted.Psi() == pytest.approx(source.Psi())
    assert qualified.Phi() == pytest.approx(source.Phi())
    with pytest.raises(TypeError, match="does not know the rotation"):
        transform.Rotation["NotARotation"]()
    with pytest.raises(TypeError, match="takes a rotation class"):
        transform.Rotation[3]()
