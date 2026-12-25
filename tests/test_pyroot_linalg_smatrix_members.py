"""The members ROOT declares on ``SMatrix``, ``SVector`` and their storage shapes."""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as ROOT

Math = ROOT.Math


def _matrix(**cells):
    made = Math.SMatrix["double", 3, 3]()
    for name, value in cells.items():
        row, column = name[1], name[2]
        made[int(row), int(column)] = value
    return made


def test_a_representation_stores_its_own_numbers():
    shape = Math.MatRepStd["double", 2, 3]
    assert (shape.kRows, shape.kCols, shape.kSize) == (2, 3, 6)
    assert shape.Array() == [0.0] * 6
    assert shape.apply(2) == 0
    with pytest.raises(IndexError, match=r"\(2, 0\) is outside a 2 by 3 matrix"):
        shape(2, 0)


def test_a_standard_and_a_symmetric_shape_differ_only_in_their_offsets():
    standard = Math.MatRepStd["double", 2, 2]
    standard[0] = 1.0
    standard[1] = 2.0
    assert standard.Array() == [1.0, 2.0, 0.0, 0.0]
    assert standard[1] == 2.0
    assert standard(0, 1) == 2.0
    symmetric = Math.MatRepSym["double", 4]
    # ROOT: MatRepSym<double,4>::off(0,1,2) is 0, 1, 3 and off2(2,1) is 4.
    assert (symmetric.off(0), symmetric.off(1), symmetric.off(2)) == (0, 1, 3)
    assert symmetric.off0(3) == 6


def test_a_symmetric_shape_answers_its_offsets():
    symmetric = Math.MatRepSym["double", 4]
    assert symmetric.off1(5) == 2
    assert symmetric.off2(2, 1) == 4
    assert symmetric.offset(2, 1) == 4
    assert symmetric.kSize == 10
    symmetric[0] = 5.0
    assert symmetric[0] == 5.0
    assert symmetric.apply(1) == 0


def test_a_representation_is_assigned_added_to_and_compared():
    one = Math.MatRepStd["double", 2, 2]
    other = Math.MatRepStd["double", 2, 2]
    other[0] = 3.0
    one._assign(other)
    assert one.Array() == [3.0, 0.0, 0.0, 0.0]
    one += other
    assert one.Array() == [6.0, 0.0, 0.0, 0.0]
    one -= other
    assert one.Array() == [3.0, 0.0, 0.0, 0.0]
    assert one == Math.MatRepStd["double", 2, 2]._assign(other)
    assert one != Math.MatRepStd["double", 2, 2]
    assert one._destruct() is None
    assert hash(one) != hash(other)
    with pytest.raises(TypeError, match="stores 4 numbers, not 2"):
        Math.MatRepStd(2, 2, [1.0, 2.0])


def test_a_vector_answers_the_members_root_declares():
    vector = Math.SVector["double", 3](1.0, 2.0, 2.0)
    assert (vector.Dim(), vector.kSize) == (3, 3)
    assert vector.At(1) == 2.0
    assert vector.Array() == [1.0, 2.0, 2.0]
    assert vector.apply(2) == 2.0
    assert (vector.IsInUse(2), vector.IsInUse(3), vector.IsInUse("no")) == (
        True, False, False)


def test_a_vector_prints_and_has_a_unit_version():
    vector = Math.SVector["double", 3](1.0, 2.0, 2.0)
    assert vector.Print() == "1, 2, 2"
    unit = vector.Unit()
    assert (unit[0], unit[1], unit[2]) == pytest.approx((1 / 3, 2 / 3, 2 / 3))
    assert Math.SVector["double", 3]().Unit()[0] == 0


def test_a_matrix_answers_the_members_root_declares():
    matrix = _matrix(i00=2.0, i01=1.0, i10=1.0, i11=4.0, i22=5.0)
    assert matrix.At(1, 1) == 4.0
    assert matrix.At(1) == 1.0
    assert matrix.Array() == [2.0, 1.0, 0.0, 1.0, 4.0, 0.0, 0.0, 0.0, 5.0]
    assert matrix.apply(4) == 4.0
    assert (matrix.IsInUse(8), matrix.IsInUse(9), matrix.IsInUse("no")) == (True, False, False)


def test_a_matrix_prints_and_its_determinant_has_three_spellings():
    matrix = _matrix(i00=2.0, i01=1.0, i10=1.0, i11=4.0, i22=5.0)
    assert "2" in matrix.Print()
    assert matrix.Det() == pytest.approx(35)
    assert matrix.Det2() == pytest.approx(35)
    assert matrix.Det() == pytest.approx(matrix.Determinant())


def test_a_positive_definite_matrix_inverts_by_cholesky():
    definite = Math.SMatrix["double", 3, 3, "ROOT::Math::MatRepSym<double,3>"]()
    definite[0, 0] = 4.0
    definite[1, 1] = 9.0
    definite[2, 2] = 16.0
    inverse = definite.InverseChol()
    assert inverse[0, 0] == pytest.approx(0.25)
    assert inverse[2, 2] == pytest.approx(1 / 16)
    in_place = Math.SMatrix["double", 3, 3, "ROOT::Math::MatRepSym<double,3>"]()
    in_place[0, 0] = 4.0
    in_place[1, 1] = 9.0
    in_place[2, 2] = 16.0
    assert in_place.InvertChol() is True
    assert in_place[0, 0] == pytest.approx(0.25)
    indefinite = Math.SMatrix["double", 2, 2, "ROOT::Math::MatRepSym<double,2>"]()
    indefinite[0, 0] = -1.0
    indefinite[1, 1] = 1.0
    assert indefinite.InvertChol() is False
    assert indefinite.InverseChol()[0, 0] == pytest.approx(-1)
    rectangular = Math.SMatrix["double", 2, 3]()
    assert rectangular.InvertChol() is False


def test_the_cholesky_inverse_is_the_one_root_gives_and_says_whether_it_worked():
    """ROOT 6.40.04's own numbers for ``SMatrix<double,3,3,MatRepSym<double,3>>`` of
    ``100, .15, .01`` / ``.15, 2.3, .01`` / ``.01, .01, 1``: an inverse whose off-diagonal
    elements are what tell the two orders of the Cholesky factors apart."""
    definite = Math.SMatrix["double", 3, 3, "ROOT::Math::MatRepSym<double,3>"]()
    for row, column, value in ((0, 0, 100.0), (0, 1, 0.15), (0, 2, 0.01),
                               (1, 1, 2.3), (1, 2, 0.01), (2, 2, 1.0)):  # fmt: skip
        definite[row, column] = value
    ifail = [None]
    inverse = definite.InverseChol(ifail)
    assert ifail[0] == 0
    # LAPACK's Cholesky against ROOT's own differs in the last bit of one element
    upper = [inverse[0, 0], inverse[0, 1], inverse[0, 2], inverse[1, 1], inverse[1, 2]]
    assert upper == pytest.approx(
        [0.010000987096861164, -0.00065183180391299104, -9.3491552929481732e-05,
         0.43484399738571528, -0.0043419216558180235], rel=1e-12)  # fmt: skip
    assert inverse[2, 2] == pytest.approx(1.0000443541320874, rel=1e-12)
    indefinite = Math.SMatrix["double", 2, 2, "ROOT::Math::MatRepSym<double,2>"]()
    indefinite[0, 0], indefinite[1, 1] = -1.0, 1.0
    failed = [None]
    assert indefinite.InverseChol(failed).Array() == [-1.0, 0.0, 0.0, 1.0]
    assert failed[0] == 1


def test_a_row_of_a_matrix_is_a_view_that_writes_through():
    matrix = _matrix(i00=1.0, i01=2.0, i02=3.0)
    row = Math.SMatrix["double", 3, 3]().SMatrixRow(matrix, 0)
    assert row[1] == 2.0
    row[1] = 20.0
    assert matrix[0, 1] == 20.0
    row._assign([7.0, 8.0, 9.0])
    assert [matrix[0, column] for column in range(3)] == [7.0, 8.0, 9.0]
    assert row._destruct() is None
    constant = Math.SMatrix["double", 3, 3]().SMatrixRow_const(matrix, 0)
    assert constant[0] == 7.0
    assert constant._assign([1.0]) is constant
    assert constant._destruct() is None


def test_the_row_offsets_of_a_symmetric_square_are_the_storage_indices():
    table = Math.RowOffsets["4"]()
    # ROOT: RowOffsets<4>()(1,2) is 4 and apply(5) is 2.
    assert table(1, 2) == 4
    assert table.apply(5) == 2
    assert table._assign(table) is table
    assert table._destruct() is None


def test_a_fixed_size_inverse_is_gauss_jordan_elimination():
    inverse = Math.Inverter["3"].Invert([[2.0, 0.0, 0.0], [0.0, 4.0, 0.0], [0.0, 0.0, 5.0]])
    assert (inverse[0, 0], inverse[1, 1], inverse[2, 2]) == pytest.approx((0.5, 0.25, 0.2))
    assert inverse.kRows == 3
    assert Math.Inverter["2"].Invert([[1.0, 2.0], [2.0, 4.0]]) is None


def test_a_fixed_size_inverse_pivots_and_refuses_a_bad_matrix():
    matrix = Math.SMatrix["double", 2, 2]()
    matrix[0, 0] = 2.0
    matrix[1, 1] = 4.0
    target = Math.SMatrix["double", 2, 2]()
    assert Math.Inverter["2"].Invert(matrix, target) is True
    assert target[0, 0] == pytest.approx(0.5)
    # A pivot that is zero has to be swapped in from below, or the matrix is singular.
    swapped = Math.Inverter["2"].Invert([[0.0, 1.0], [1.0, 0.0]])
    assert (swapped[0, 0], swapped[0, 1]) == pytest.approx((0, 1))


def test_the_fast_inverter_and_the_inverter_tags():
    fast = Math.FastInverter["4"].Invert([[1.0 if row == column else 0.0 for column in range(4)]
                                           for row in range(4)])  # fmt: skip
    assert fast[0, 0] == pytest.approx(1)
    inverter = Math.Inverter["2"]()
    assert inverter._assign(1) is inverter
    assert inverter._destruct() is None


def test_the_compile_time_dot_products_answer_as_their_formulas_say():
    vector = Math.SVector["double", 3](1.0, 2.0, 3.0)
    ones = Math.SVector["double", 3](1.0, 1.0, 1.0)
    assert Math.meta_dot["0"].f(vector, ones) == pytest.approx(6)
    assert Math.meta_mag["0"].f(vector) == pytest.approx(14)
    assert Math.meta_row_dot["0"].f(vector, vector, 0) == pytest.approx(14)
    run = _Flat([1.0, 2.0, 3.0])
    assert Math.meta_col_dot["0"].f(run, ones) == pytest.approx(6)
    square = _Flat([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0], columns=3)
    first_column = _Flat([1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], columns=3)
    # ROOT's own formula: the sum over I of lhs.apply(i) * rhs.apply(kCols * i + offset).
    expected = sum(square.apply(i) * first_column.apply(3 * i) for i in range(3))
    assert Math.meta_matrix_dot["0"].f(square, first_column, 0) == pytest.approx(expected)
    for kind in (Math.meta_dot, Math.meta_mag, Math.meta_row_dot, Math.meta_col_dot,
                 Math.meta_matrix_dot):  # fmt: skip
        made = kind["3"]()
        assert made._assign(1) is made
        assert made._destruct() is None


class _Flat:
    """A stored run of numbers, as ROOT's metafunctions read one."""

    def __init__(self, values, columns=1):
        self.values = list(values)
        self.kSize = len(self.values)
        self.kCols = columns

    def apply(self, index):
        return self.values[index]


def _flat(matrix):
    return _Flat(matrix.Array(), columns=matrix.kCols)


def test_the_no_initialisation_marker_and_the_identity_helper_are_tags():
    assert Math.SMatrixNoInit()._assign(1) is not None
    assert Math.SMatrixNoInit()._destruct() is None
    identity = Math.SMatrixIdentity(Math.SMatrix["double", 2, 2])
    assert (identity[0, 0], identity[1, 1], identity[0, 1]) == (1, 1, 0)
    assert Math.SMatrixIdentity._assign(Math.SMatrixIdentity, 1) is None
    assert Math.SMatrixIdentity._destruct(Math.SMatrixIdentity) is None
    with pytest.raises(TypeError, match="takes its shape from the variable"):
        Math.SMatrixIdentity()
    tag = Math.AssignSym()
    assert tag._assign(1) is tag
    assert tag._destruct() is None


def test_a_vector_of_genvector_types_resolves_through_the_root_namespace():
    made = ROOT.vector["ROOT::Math::Cartesian3D<double>"]
    assert made is not None
    with pytest.raises(TypeError, match="is not a type the std stand-ins know"):
        ROOT.vector["ROOT::Math::NoSuchThing<double>"]
    unterminated = "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double>"
    assert ROOT.vector[unterminated] is not None


def test_a_smatrix_is_a_fixed_size_matrix_of_numbers():
    matrix = Math.SMatrix["double", 2, 2]([1.0, 2.0, 3.0, 4.0])
    assert matrix.Det() == pytest.approx(-2)
    assert math.isclose(matrix.Trace(), 5)
    assert matrix.Transpose()[0, 1] == 3


def test_a_symmetric_shape_reads_by_its_triangle_and_a_matrix_scales_in_place():
    symmetric = Math.MatRepSym["double", 3]
    symmetric[0] = 1.0
    symmetric[2] = 2.0
    assert symmetric(0, 0) == pytest.approx(1)
    assert symmetric(1, 1) == pytest.approx(2)
    assert symmetric._offset(1, 0) == symmetric._offset(0, 1)
    matrix = _matrix(i00=1.0, i11=2.0, i22=3.0)
    matrix *= 2
    assert matrix.Array()[:9:4] == pytest.approx([2, 4, 6])
    assert Math.RowOffsets["4"] is Math.RowOffsets["4"]


def test_a_type_name_that_is_not_a_root_name_falls_through_to_the_declared_classes():
    from xrdroot.cppstd import containers

    resolve = containers._resolve_root_type
    assert resolve("ROOT::Math::NoSuchThing") is None
    # A template with no closing bracket, and one whose arguments the class refuses, name
    # nothing - the resolver answers None rather than raising.
    assert resolve("ROOT::Math::RotationZ<") is None
    assert resolve("ROOT::Math::RotationZ<bogus>") is None
    # ``RVec`` is the one template the ROOT adapter adds, and a vector of it is a vector.
    assert containers._templated("vector<RVec<int> >") is not None


def test_a_vector_is_assigned_and_scaled_in_place():
    vector = Math.SVector["double", 3](1.0, 2.0, 2.0)
    other = Math.SVector["double", 3](1.0, 1.0, 1.0)
    vector._assign(other)
    assert vector.Array() == [1.0, 1.0, 1.0]
    vector += other
    vector -= other
    vector *= 3
    assert vector.Array() == [3.0, 3.0, 3.0]
    vector /= 3
    assert vector.Array() == [1.0, 1.0, 1.0]
    assert vector._destruct() is None


def test_a_matrix_is_assigned_and_scaled_in_place():
    matrix = _matrix(i00=2.0, i10=1.0, i11=4.0, i22=5.0)
    other = _matrix(i00=1.0)
    matrix._assign(other)
    assert matrix.Det() == pytest.approx(0)
    matrix += other
    matrix -= other
    matrix *= 2
    assert matrix.Array()[0] == pytest.approx(2.0)
    matrix *= other
    matrix /= 2
    assert matrix.Array()[0] == pytest.approx(1.0)
    assert matrix._destruct() is None
