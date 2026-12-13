"""ROOT's dense matrices by ROOT's names: made, indexed, changed in place, multiplied, printed."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.references import assign_into
from xrdroot.pycint.runtime import Cell


def test_a_matrix_is_made_by_size_bounds_elements_copy_or_rows() -> None:
    assert ROOT.TMatrixD().GetNrows() == 0
    wide = ROOT.TMatrixD(2, 3)
    assert (wide.GetNrows(), wide.GetNcols(), wide.GetNoElements()) == (2, 3, 6)
    bounded = ROOT.TMatrixD(1, 2, 1, 3)
    assert (bounded.GetRowLwb(), bounded.GetRowUpb(), bounded.GetColLwb(), bounded.GetColUpb()) == (
        1, 2, 1, 3)  # fmt: skip
    bounded.__setcall__(2, 3, 5.0)
    assert bounded(2, 3) == 5.0 and bounded[2][2] == 5.0 and bounded[2, 3] == 5.0
    rows = ROOT.TMatrixT["double"](2, 2, np.array([1.0, 2.0, 3.0, 4.0]))
    by_column = ROOT.TMatrixD(2, 2, [1.0, 2.0, 3.0, 4.0], "F")
    assert rows(0, 1) == 2.0 and by_column(0, 1) == 3.0
    assert ROOT.TMatrixD(1, 2, 0, 1, [7.0, 8.0, 9.0, 10.0])(2, 1) == 10.0
    copied = ROOT.TMatrixD(rows)
    copied[0, 0] = 9.0
    assert rows(0, 0) == 1.0 and ROOT.TMatrixD([[1, 2]]).GetNcols() == 2
    assert "TMatrixT<double> 2x2" in repr(rows) and rows.ClassName() == "TMatrixT<double>"


def test_a_matrix_is_made_by_an_operation_on_two_others() -> None:
    a = ROOT.TMatrixD(2, 2, [1.0, 2.0, 3.0, 4.0])
    b = ROOT.TMatrixD(2, 2, [0.0, 1.0, 1.0, 0.0])
    expected = [a.values @ b.values, a.values.T @ b.values, np.linalg.inv(a.values) @ b.values,
                a.values @ b.values.T, a.values + b.values, a.values - b.values]  # fmt: skip
    for op, wanted in enumerate(expected):
        assert np.allclose(ROOT.TMatrixD(a, op, b).values, wanted)
    assert ROOT.TMatrixD.kMult == 0 and ROOT.TMatrixD.kMinus == 5


def test_a_matrix_is_made_by_an_operation_on_one_other() -> None:
    a = ROOT.TMatrixD(2, 2, [1.0, 2.0, 3.0, 4.0])
    expected = [np.zeros((2, 2)), np.eye(2), a.values.T, np.linalg.inv(a.values),
                a.values.T @ a.values]  # fmt: skip
    for op, wanted in enumerate(expected):
        assert np.allclose(ROOT.TMatrixD(op, a).values, wanted)
    sym = ROOT.TMatrixDSym(ROOT.TMatrixDSym.kAtA, a)
    assert sym.ClassName() == "TMatrixTSym<double>" and sym.IsSymmetric()


def test_a_matrix_changes_in_place_and_gives_itself_back() -> None:
    a = ROOT.TMatrixD(2, 2, [4.0, 7.0, 2.0, 6.0])
    det = Cell(0.0)
    assert a.Invert(det) is a and det.value == pytest.approx(10.0)
    assert np.allclose(a.values, np.linalg.inv([[4.0, 7.0], [2.0, 6.0]]))
    back = ROOT.TMatrixD(2, 2, [1.0, -2.0, 3.0, -4.0])
    assert back.T()(0, 1) == 3.0 and back.Transpose(ROOT.TMatrixD(2, 2, [1.0] * 4))(1, 1) == 1.0
    signed = ROOT.TMatrixD(1, 2, [-4.0, 9.0])
    assert signed.Abs().Sqrt().Sqr().Max() == pytest.approx(9.0)
    assert signed.Zero().Sum() == 0.0 and signed.ResizeTo(2, 2).GetNrows() == 2
    assert ROOT.TMatrixD(2, 2).UnitMatrix().IsSymmetric()
    assert ROOT.TMatrixD(1, 1).ResizeTo(ROOT.TMatrixD(1, 3)).GetNcols() == 3
    assert not ROOT.TMatrixD(1, 2).IsSymmetric() and ROOT.TMatrixD(1, 1).InvertFast is not None


def test_a_matrix_says_what_it_is() -> None:
    a = ROOT.TMatrixD(2, 2, [1.0, -2.0, 3.0, 4.0])
    d1, d2 = Cell(0.0), Cell(0.0)
    assert a.Determinant(d1, d2) == pytest.approx(10.0)
    assert d1.value * 2**d2.value == pytest.approx(10.0)
    assert (a.Min(), a.E2Norm(), a.NormInf(), a.Norm1()) == (-2.0, 30.0, 7.0, 6.0)
    assert len(a) == 2 and list(a.GetMatrixArray()) == [1.0, -2.0, 3.0, 4.0]


def test_a_matrix_does_arithmetic_with_numbers_vectors_and_matrices() -> None:
    a = ROOT.TMatrixD(2, 2, [1.0, -2.0, 3.0, 4.0])
    v = a * ROOT.TVectorD([1.0, 1.0])
    assert isinstance(v, ROOT.TVectorD) and list(v) == [-1.0, 7.0]
    assert (2 * a)(1, 1) == 8.0 and (a * 2)(0, 0) == 2.0 and (a + a - a)(0, 1) == -2.0
    assert (-a)(0, 0) == -1.0 and (a * a).ClassName() == "TMatrixT<double>"
    sym = ROOT.TMatrixDSym(2, [2.0, 1.0, 1.0, 2.0])
    assert type(sym + sym) is ROOT.TMatrixDSym and ROOT.TMatrixT["float"] is ROOT.TMatrixF


def test_a_matrix_changes_by_arithmetic_in_place() -> None:
    a = ROOT.TMatrixD(2, 2, [1.0, -2.0, 3.0, 4.0])
    a *= 2
    a += ROOT.TMatrixD(2, 2)
    a -= ROOT.TMatrixD(2, 2)
    a /= 2
    a *= ROOT.TMatrixD(2, 2).UnitMatrix()
    assert a == ROOT.TMatrixD(2, 2, [1.0, -2.0, 3.0, 4.0]) and a != "a"


def test_a_matrix_is_set_whole_printed_and_given_to_numpy(capsys) -> None:
    a = ROOT.TMatrixD(2, 2)
    a._assign(3.0)
    assert a.Sum() == 12.0
    a._assign(ROOT.THilbertMatrixD(2, 2))
    assert a(1, 1) == pytest.approx(1 / 3)
    assert ROOT.THilbertMatrixDSym(3)(2, 2) == pytest.approx(0.2)
    a[1] = [5.0, 6.0]
    assert list(a[1]) == [5.0, 6.0] and np.asarray(a, dtype=np.float32).dtype == np.float32
    assert np.array(a) is not a.values and a.matrix() is a.values
    a.Print()
    a.Print("f=%5.1f ")
    out = capsys.readouterr().out
    assert "2x2 matrix is as follows" in out and "  5.0" in out


def test_a_matrix_assigned_a_number_or_another_is_written_through_in_place() -> None:
    """``m = 1.0`` fills it and ``m = other`` copies the elements - the object stays ``m``."""
    matrix = ROOT.TMatrixD(2, 2)
    assert assign_into(matrix, 1.0) == 1.0
    assert matrix.GetMatrixArray().tolist() == [1.0, 1.0, 1.0, 1.0]
    other = ROOT.TMatrixD(2, 2)
    other.__setcall__(0, 1, 4.0)
    assign_into(matrix, other)
    assert matrix(0, 1) == 4.0 and other(0, 1) == 4.0
    matrix[0, 1] = 0.0
    assert other(0, 1) == 4.0  # a copy of the elements, not the same array
    grown = ROOT.TMatrixD(3, 1)
    assign_into(matrix, grown)
    assert (matrix.GetNrows(), matrix.GetNcols()) == (3, 1)


@pytest.mark.parametrize("declared", ["TVectorD v(3)", "TVectorF v(3)", "TMatrixDSym v(3)"])
def test_a_macro_fills_a_vector_or_a_symmetric_matrix_with_a_number(declared: str) -> None:
    """``v = 1`` is the class's ``operator=``: the object is filled, not its name rebound."""
    from xrdroot.pycint import translate

    assert "assign_into(v, 1)" in translate(f"void f() {{ {declared}; v = 1; }}")


def _square(*rows: list[float]) -> object:
    return ROOT.TMatrixD(np.array(rows))


@pytest.mark.parametrize("size", [2, 3, 4])
def test_a_small_singular_matrix_is_left_as_it_was_by_cramers_rule(size: int, capsys) -> None:
    """ROOT's three by three hands no determinant back, so the caller's own is still there."""
    matrix, det = _square(*[[1.0] * size] * size), Cell(7.0)
    assert matrix.InvertFast(det) is matrix
    assert (matrix(1, 1), det.value) == (1.0, 7.0 if size == 3 else 0.0)
    said = f"Error in <Inv{size}x{size}>: matrix is singular\n"
    assert capsys.readouterr().err == said


def test_one_by_one_is_inverted_by_a_division(capsys) -> None:
    det = Cell(7.0)
    assert (_square([4.0]).InvertFast(det)(0, 0), det.value) == (0.25, 4.0)
    assert (_square([0.0]).InvertFast(det)(0, 0), det.value) == (0.0, 0.0)
    assert capsys.readouterr().err == "Error in <InvertFast>: matrix is singular\n"


def test_more_than_six_rows_are_inverted_by_decomposition_either_way() -> None:
    rows = np.add.outer(np.arange(7.0), np.arange(7.0)) % 5 + np.eye(7)
    fast, slow, one, other = ROOT.TMatrixD(rows), ROOT.TMatrixD(rows), Cell(0.0), Cell(0.0)
    assert fast.InvertFast(one) == slow.Invert(other)
    assert one.value == other.value == pytest.approx(np.linalg.det(rows))
    assert np.allclose(fast.values @ rows, np.eye(7))


@pytest.mark.parametrize(("beside", "last", "small", "first"), [
    (2.0, 4.0, 0, "Error in <TDecompLU::DecomposeLUCrout>: matrix is singular\n"),
    (0.0, 1e-17, 1, ""),
])  # fmt: skip
def test_a_singular_matrix_is_said_to_be_and_left(beside, last, small, first, capsys) -> None:
    matrix, det = _square([1.0, beside], [beside, last]), Cell(7.0)
    matrix.Invert(det)
    assert (matrix(1, 1), det.value) == (last, 0.0)
    assert capsys.readouterr().err == (
        f"{first}Error in <TDecompLU::InvertLU>: matrix is singular, {small} diag elements < "
        "tolerance of 2.2204e-16\n"
    )


def test_a_singular_matrix_has_no_determinant_and_solves_nothing(capsys) -> None:
    matrix = _square([1.0, 2.0], [2.0, 4.0])
    assert matrix.Determinant() == 0.0
    assert not ROOT.TDecompLU(matrix).Decompose()
    nearly = ROOT.TDecompLU(_square([1.0, 0.0], [0.0, 1e-17]))
    assert nearly.Decompose() and not nearly.Solve(ROOT.TVectorD([1.0, 0.0]))
    assert capsys.readouterr().err.count("DecomposeLUCrout>: matrix is singular") == 2


def test_products_of_floats_and_of_shapes_that_do_not_fit_are_numpys() -> None:
    """Doubles are summed in ROOT's order; a ``TMatrixF`` keeps the product it had."""
    floats = ROOT.TMatrixF(2, 2)
    floats[0, 0], floats[1, 1] = 2.0, 3.0
    assert [(floats * floats)(i, i) for i in range(2)] == [4.0, 9.0]
    with pytest.raises(ValueError):
        _square([1.0, 2.0]) * _square([1.0, 2.0])


def test_a_small_matrix_is_inverted_in_place_by_cramers_rule() -> None:
    matrix, det = _square([1.0, 2.0], [3.0, 4.0]), Cell(0.0)
    assert matrix.InvertFast(det) is matrix
    assert (matrix.values.tolist(), det.value) == ([[-2.0, 1.0], [1.5, -0.5]], -2.0)
