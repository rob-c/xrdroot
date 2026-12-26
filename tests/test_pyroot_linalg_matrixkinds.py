"""``TMatrixTBase``, the views, the sparse matrices, the eigen-solvers and the two extra
decompositions, member by member."""

from __future__ import annotations

import ctypes

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect


def test_the_base_class_answers_the_norms_and_the_element_actions():
    matrix = ROOT.TMatrixD(2, 2)
    matrix[0][0], matrix[0][1], matrix[1][0], matrix[1][1] = 1.0, -2.0, 3.0, -4.0
    base = ROOT.TMatrixTBase(matrix.values)
    assert base.ColNorm() == pytest.approx(6)
    assert base.RowNorm() == pytest.approx(7)
    assert base.Norm1() == pytest.approx(6)
    assert base.NormInf() == pytest.approx(7)
    assert base.E2Norm() == pytest.approx(30)
    assert base.NonZeros() == 4
    assert base.Sum() == pytest.approx(-2)
    assert (base.Max(), base.Min()) == pytest.approx((3, -4))
    assert base.Determinant() == pytest.approx(2)


def test_the_base_class_rewrites_its_elements_in_place():
    matrix = ROOT.TMatrixTBase(np.array([[1.0, -2.0], [3.0, -4.0]]))
    matrix.Abs()
    assert matrix.values.tolist() == [[1.0, 2.0], [3.0, 4.0]]
    matrix.Sqr()
    assert matrix.values.tolist() == [[1.0, 4.0], [9.0, 16.0]]
    matrix.Sqrt()
    assert matrix.values.tolist() == [[1.0, 2.0], [3.0, 4.0]]
    matrix.Apply(lambda value: value * 2)
    assert matrix.values.tolist() == [[2.0, 4.0], [6.0, 8.0]]
    matrix.UnitMatrix()
    assert matrix.values.tolist() == [[1.0, 0.0], [0.0, 1.0]]
    matrix.Zero()
    assert matrix.NonZeros() == 0
    seed = ctypes.c_double(12345)
    assert matrix.Randomize(-100.0, 100.0, seed) is matrix
    expect = [[-80.67669429949814, 66.7989254686477],
              [89.54049952703313, -92.82428100408879]]
    assert matrix.values.tolist() == expect
    assert seed.value == 77048696.0


def test_the_base_class_reads_and_writes_the_array_it_hands_out():
    matrix = ROOT.TMatrixTBase(np.array([[1.0, 2.0], [3.0, 4.0]]))
    assert matrix.GetNoElements() == 4
    assert (matrix.GetRowUpb(), matrix.GetColUpb()) == (1, 1)
    assert list(matrix.GetMatrixArray()) == [1.0, 2.0, 3.0, 4.0]
    filled = [0.0] * 4
    assert list(matrix.GetMatrix2Array(filled)) == [1.0, 2.0, 3.0, 4.0]
    assert filled == [1.0, 2.0, 3.0, 4.0]
    matrix.SetMatrixArray([5.0, 6.0, 7.0, 8.0])
    assert matrix.values.tolist() == [[5.0, 6.0], [7.0, 8.0]]


def test_the_base_class_reads_and_writes_a_window_of_itself():
    matrix = ROOT.TMatrixTBase(np.array([[5.0, 6.0], [7.0, 8.0]]))
    window = ROOT.TMatrixD(1, 1)
    assert matrix.GetSub(0, 0, 0, 0, window).values.tolist() == [[5.0]]
    assert window.values.tolist() == [[5.0]]
    assert matrix.GetSub(0, 0, 0, 0).values.tolist() == [[5.0]]
    matrix.SetSub(1, 1, np.array([[9.0]]))
    assert matrix[1][1] == pytest.approx(9)
    assert matrix.IsSymmetric() is False
    before = matrix.values.copy()
    matrix.Shift(0, 1)
    assert matrix.values.tolist() == np.roll(before, 1, axis=1).tolist()
    assert matrix.ResizeTo(3, 3).values.shape == (3, 3)
    assert matrix.MakeValid() is matrix and matrix.IsValid() is True
    assert matrix.Invalidate() is matrix and matrix.IsOwner() is True


def test_randomize_draws_roots_drand_in_storage_order():
    matrix = ROOT.TMatrixD(2, 2)
    seed = ctypes.c_double(12345)
    assert matrix.Randomize(-100.0, 100.0, seed) is matrix
    expect(
        (matrix.values.tolist(), [[-80.67669429949814, 66.7989254686477],
                                  [89.54049952703313, -92.82428100408879]]),
        (seed.value, 77048696.0),
    )
    single = ROOT.TMatrixF(2, 2)
    fseed = ctypes.c_double(12345)
    single.Randomize(-100.0, 100.0, fseed)
    expect(
        (single.values.tolist(), [[-80.67669677734375, 66.798927307128906],
                                  [89.540496826171875, -92.82427978515625]]),
        (fseed.value, 77048696.0),
    )
    zero = ROOT.TMatrixD(1, 1)
    zseed = ctypes.c_double(0)
    zero.Randomize(-100.0, 100.0, zseed)
    negative = ROOT.TMatrixD(1, 1)
    nseed = ctypes.c_double(-12345)
    negative.Randomize(-100.0, 100.0, nseed)
    expect((zero.values.tolist(), [[-100.0]]), (zseed.value, 0.0),
           (negative.values.tolist(), [[-119.32330570050186]]),
           (nseed.value, -207482415.0))


def test_a_symmetric_matrix_randomize_fills_only_its_packed_lower_triangle():
    matrix = ROOT.TMatrixDSym(3)
    seed = ctypes.c_double(12345)
    matrix.Randomize(-100.0, 100.0, seed)
    expect(
        (matrix.values.tolist(), [
            [-80.67669429949814, 66.7989254686477, -92.82428100408879],
            [66.7989254686477, 89.54049952703313, -97.69082935431626],
            [-92.82428100408879, -97.69082935431626, -89.76895594546976],
        ]),
        (seed.value, 109854999.0),
    )


def test_a_vector_randomize_draws_in_storage_order_and_answers_nothing():
    vector = ROOT.TVectorD(3)
    seed = ctypes.c_double(12345)
    assert vector.Randomize(-3.14159, 3.14159, seed) is None
    expect((vector.GetMatrixArray().tolist(),
            [-2.534530960443603, 2.0985483626304893, 2.81299537909132]),
           (seed.value, 2035175616.0))


def test_a_flat_view_reads_and_writes_the_matrix_it_belongs_to():
    matrix = ROOT.TMatrixD(2, 2)
    flat = ROOT.TMatrixTFlat(matrix)
    flat._assign([1.0, 2.0, 3.0, 4.0])
    assert matrix[0][1] == pytest.approx(2)
    assert flat[2] == pytest.approx(3)
    assert len(flat) == 4
    assert flat.GetMatrix() is matrix
    assert list(flat.GetPtr()) == [1.0, 2.0, 3.0, 4.0]
    flat[2] = 30.0
    assert matrix[1][0] == pytest.approx(30)
    flat *= 2
    assert matrix[0][0] == pytest.approx(2)
    flat += 1
    assert matrix[0][0] == pytest.approx(3)
    assert flat._destruct() is None


def test_a_constant_flat_view_cannot_be_written():
    matrix = ROOT.TMatrixD(2, 2)
    matrix[0][0] = 3.0
    constant = ROOT.TMatrixTFlat_const(matrix)
    constant[0] = 99.0
    assert matrix[0][0] == pytest.approx(3)


def test_a_sub_matrix_view_takes_the_update_root_takes():
    matrix = ROOT.TMatrixD(3, 3)
    sub = ROOT.TMatrixTSub(matrix, 0, 1, 0, 1)
    assert (sub.GetNrows(), sub.GetNcols(), sub.GetRowOff(), sub.GetColOff()) == (2, 2, 0, 0)
    assert sub.GetMatrix() is matrix
    sub._assign([[1.0, 2.0], [3.0, 4.0]])
    assert matrix[1][1] == pytest.approx(4)
    assert sub(0, 1) == pytest.approx(2)
    assert sub[0] == pytest.approx([1, 2])
    sub[0, 1] = 20.0
    assert matrix[0][1] == pytest.approx(20)
    sub *= 2
    sub += 1
    assert matrix[0][0] == pytest.approx(3)
    sub.Rank1Update([1.0, 1.0], 0.5)
    assert matrix[0][0] == pytest.approx(3.5)
    assert sub._destruct() is None


def test_a_constant_sub_matrix_cannot_be_written():
    matrix = ROOT.TMatrixD(3, 3)
    matrix[0][0] = 3.5
    constant = ROOT.TMatrixTSub_const(matrix, 0, 1, 0, 1)
    constant[0, 0] = 99.0
    assert matrix[0][0] == pytest.approx(3.5)


def test_a_sparse_matrix_keeps_only_what_is_not_zero():
    sparse = ROOT.TMatrixTSparse(3, 3)
    sparse[0, 0] = 1.0
    sparse[1, 2] = 2.0
    sparse[0, 0] = 0.0
    assert sparse.NonZeros() == 1
    assert sparse(1, 2) == pytest.approx(2)
    assert sparse(2, 2) == 0
    assert sparse.GetNoElements() == 9
    sparse.Print()
    assert sparse._destruct() is None


def test_a_sparse_matrix_counts_its_shape_and_its_indices():
    sparse = ROOT.TMatrixTSparse(3, 3)
    sparse[1, 2] = 2.0
    assert (sparse.GetNrows(), sparse.GetNcols()) == (3, 3)
    assert (sparse.GetRowLwb(), sparse.GetColLwb()) == (0, 0)
    assert sparse.GetRowIndexArray() == [1]
    assert sparse.GetColIndexArray() == [2]
    assert sparse.Sum() == pytest.approx(2)


def test_a_sparse_matrix_rewrites_its_entries():
    sparse = ROOT.TMatrixTSparse(3, 3)
    sparse[0, 0] = -2.0
    assert sparse.Abs().Sum() == pytest.approx(2)
    assert sparse.Sqr().Sum() == pytest.approx(4)
    assert sparse.Sqrt().Sum() == pytest.approx(2)
    assert sparse.Apply(lambda value: value * 10).Sum() == pytest.approx(20)


def _sparse_and_dense():
    """A two by two sparse matrix with two entries, and the diagonal dense one it multiplies."""
    sparse = ROOT.TMatrixTSparse(2, 2)
    sparse[0, 0] = 1.0
    sparse[0, 1] = 2.0
    other = ROOT.TMatrixD(2, 2)
    other[0][0] = 3.0
    other[1][1] = 4.0
    return sparse, other


def test_a_sparse_matrix_multiplies_and_transposes():
    sparse, other = _sparse_and_dense()
    assert sparse.Mult(other)(0, 1) == pytest.approx(8)
    assert sparse.Transpose()(1, 0) == pytest.approx(2)
    assert sparse.T()(1, 0) == pytest.approx(2)


def test_a_sparse_matrix_takes_a_shape_and_a_copy():
    sparse, other = _sparse_and_dense()
    assert sparse.Use(4, 4).GetNrows() == 4
    assert sparse.SetSparseIndex(5, 5).GetNcols() == 5
    assert sparse.SetSparseIndexAB(ROOT.TMatrixD(2, 2), other).GetNrows() == 2
    assert ROOT.TMatrixTSparse(sparse).NonZeros() == sparse.NonZeros()
    assert ROOT.TMatrixTSparse(2, 2).SetSparseIndex().GetNrows() == 2


def test_a_sparse_matrix_is_copied_and_cleared():
    sparse = ROOT.TMatrixTSparse(2, 2)
    sparse[0, 0] = 1.0
    assert sparse.SetRowIndexArray([0]) is sparse
    assert sparse.SetColIndexArray([1]) is sparse
    copy = ROOT.TMatrixTSparse(2, 2)
    copy._assign(sparse)
    assert copy.NonZeros() == sparse.NonZeros()
    assert sparse.Clear().NonZeros() == 0
    assert sparse.Zero().NonZeros() == 0


def test_a_sparse_row_is_a_view_that_writes_through():
    sparse = ROOT.TMatrixTSparse(3, 3)
    sparse[0, 1] = 2.0
    row = ROOT.TMatrixTSparseRow(sparse, 0)
    assert row.GetMatrix() is sparse
    assert row.GetRowIndex() == 0
    assert row.GetNindex() == 3
    assert list(row.GetDataPtr()) == [0, 2, 0]
    assert row.GetColPtr() == [0, 1, 2]
    assert row[1] == pytest.approx(2)
    row[1] = 5.0
    assert sparse(0, 1) == pytest.approx(5)
    row._assign([1.0, 1.0, 1.0])
    assert sparse(0, 0) == pytest.approx(1)
    assert row._destruct() is None


def test_a_constant_sparse_row_cannot_be_written():
    sparse = ROOT.TMatrixTSparse(3, 3)
    sparse[0, 0] = 1.0
    constant = ROOT.TMatrixTSparseRow_const(sparse, 0)
    constant[0] = 99.0
    assert sparse(0, 0) == pytest.approx(1)


def test_a_sparse_diagonal_is_a_view_that_writes_through():
    sparse = ROOT.TMatrixTSparse(3, 3)
    diagonal = ROOT.TMatrixTSparseDiag(sparse)
    sparse[0, 0] = 3.0
    assert diagonal.GetNdiags() == 3
    assert diagonal.GetMatrix() is sparse
    assert list(diagonal.GetDataPtr()) == [3, 0, 0]
    diagonal[1] = 4.0
    assert sparse(1, 1) == pytest.approx(4)
    diagonal._assign([7.0, 8.0, 9.0])
    assert sparse(2, 2) == pytest.approx(9)
    assert diagonal[2] == pytest.approx(9)
    assert diagonal._destruct() is None
    fixed = ROOT.TMatrixTSparseDiag(sparse, 2)
    assert fixed.GetNdiags() == 2
    constant_diagonal = ROOT.TMatrixTSparseDiag_const(sparse)
    constant_diagonal[0] = 99.0
    assert sparse(0, 0) == pytest.approx(7)


def test_a_sparse_row_and_diagonal_scale_in_place():
    sparse = ROOT.TMatrixTSparse(3, 3)
    sparse[0, 0] = 1.0
    row = ROOT.TMatrixTSparseRow(sparse, 0)
    row *= 2
    assert sparse(0, 0) == pytest.approx(2)
    row += 1
    assert sparse(0, 0) == pytest.approx(3)
    diagonal = ROOT.TMatrixTSparseDiag(sparse)
    diagonal *= 2
    assert sparse(0, 0) == pytest.approx(6)
    diagonal += 1
    assert sparse(0, 0) == pytest.approx(7)


def test_the_eigen_solvers_give_lapacks_numbers():
    matrix = ROOT.TMatrixD(2, 2)
    matrix[0][0], matrix[0][1], matrix[1][0], matrix[1][1] = 2.0, 0.0, 0.0, 3.0
    eigen = ROOT.TMatrixDEigen(matrix)
    assert sorted(eigen.GetEigenValuesRe()) == pytest.approx([2, 3])
    assert list(eigen.GetEigenValuesIm()) == pytest.approx([0, 0])
    assert list(eigen.GetEigenValuesRe()) == [3, 2]  # the largest first, as ROOT has them
    assert eigen.GetEigenValuesIm().Norm2Sqr() == 0  # a TVectorD, as ROOT's is
    vectors = eigen.GetEigenVectors()  # and a TMatrixD
    assert list(map(abs, (vectors(0, 0), vectors(0, 1)))) == [0, 1]
    assert list(map(abs, (vectors(1, 0), vectors(1, 1)))) == [1, 0]
    other = ROOT.TMatrixDEigen()
    other._assign(eigen)
    assert sorted(other.GetEigenValuesRe()) == pytest.approx([2, 3])
    assert eigen._destruct() is None


def test_the_eigenvalues_are_a_block_diagonal_matrix():
    """``GetEigenValues()`` answers a ``TMatrixD``, ROOT's block form, not a vector."""
    matrix = ROOT.TMatrixD(2, 2)
    matrix[0][0], matrix[1][1] = 2.0, 3.0
    values = ROOT.TMatrixDEigen(matrix).GetEigenValues()
    assert (values.GetNrows(), values.GetNcols()) == (2, 2)
    assert [values(0, 0), values(0, 1), values(1, 0), values(1, 1)] == [3, 0, 0, 2]


def test_a_complex_eigenpair_is_ordered_by_modulus_and_packed_as_a_two_by_two_block():
    """ROOT orders eigenvalues by descending magnitude and puts a conjugate pair into a
    2x2 real block, its positive imaginary part first; the oracle's 4x4 fixture gives these
    numbers."""
    matrix = ROOT.TMatrixD(4, 4)
    entries = (
        0.9901, -0.04032, -0.0669, -0.1163,
        0.02073, 0.9891, -0.0546, -0.1351,
        0.05771, 0.04076, 0.9931, -0.09409,
        0.1259, 0.1355, 0.07992, 0.9795,
    )  # fmt: skip
    for at, value in enumerate(entries):
        matrix.SetElement(at // 4, at % 4, value)
    eigen = ROOT.TMatrixDEigen(matrix)
    assert list(eigen.GetEigenValuesRe()) == pytest.approx(
        [1.0000211760782873, 0.97590527754486578, 0.97590527754486578, 0.99996826883198076]
    )
    assert list(eigen.GetEigenValuesIm()) == pytest.approx(
        [0, 0.21823894651926037, -0.21823894651926037, 0]
    )
    values = eigen.GetEigenValues()
    assert [values(i, j) for i in range(4) for j in range(4)] == pytest.approx(
        [
            1.0000211760782873, 0, 0, 0,
            0, 0.97590527754486578, 0.21823894651926037, 0,
            0, -0.21823894651926037, 0.97590527754486578, 0,
            0, 0, 0, 0.99996826883198076,
        ]
    )  # fmt: skip


def test_the_symmetric_eigen_solver_gives_its_values_and_vectors_largest_first():
    matrix = ROOT.TMatrixD(2, 2)
    matrix[0][0], matrix[0][1], matrix[1][0], matrix[1][1] = 2.0, 0.0, 0.0, 3.0
    symmetric = ROOT.TMatrixDSymEigen(matrix)
    assert sorted(symmetric.GetEigenValuesRe()) == pytest.approx([2, 3])
    assert [symmetric.GetEigenValues()(at) for at in range(2)] == [3, 2]  # the largest first
    vectors = symmetric.GetEigenVectors()  # a TMatrixD, as ROOT's is
    assert [vectors(i, j) for i in range(2) for j in range(2)] == [0, 1, 1, 0]


def test_the_symmetric_eigen_solver_gives_as_many_directions_as_rows():
    matrix = ROOT.TMatrixD(2, 2)
    matrix[0][0], matrix[1][1] = 2.0, 3.0
    symmetric = ROOT.TMatrixDSymEigen(matrix)
    assert sorted(symmetric.GetEigenValuesRe()) == pytest.approx([2, 3])
    directions = symmetric.GetEigenVectors()
    assert (directions.GetNrows(), directions.GetNcols()) == (2, 2)


def test_a_decomposition_reports_its_condition_and_its_determinant():
    matrix = ROOT.TMatrixD(2, 2)
    matrix[0][0], matrix[1][1] = 2.0, 4.0
    base = ROOT.TDecompBase(matrix)
    assert base.Decompose() is True
    assert base.GetCondition() == pytest.approx(2)
    assert base.GetDet1() == pytest.approx(8)
    assert base.GetDet2() == 0
    assert base.Condition() == pytest.approx(2)
    assert base.GetTol() == pytest.approx(2.2e-16)
    base.SetTol(1e-9)
    assert base.GetTol() == pytest.approx(1e-9)


def test_the_sparse_decomposition_counts_its_entries_and_keeps_its_verbosity():
    sparse = ROOT.TMatrixTSparse(2, 2)
    sparse[0, 0] = 2.0
    sparse[1, 1] = 4.0
    decomposition = ROOT.TDecompSparse(sparse)
    assert decomposition.NonZeros() == 2
    assert decomposition.GetVerbose() is False
    decomposition.SetVerbose()
    assert decomposition.GetVerbose() is True
    decomposition.SetVerbose(False)
    assert decomposition.GetVerbose() is False
    decomposition.SetMatrix(ROOT.TMatrixD(2, 2))
    assert decomposition.NonZeros() == 0


def test_an_empty_sparse_decomposition_has_nothing_in_it():
    empty = ROOT.TDecompSparse()
    assert empty.NonZeros() == 0


def test_every_template_name_is_the_class_that_answers_it():
    for name in ("TMatrixTBase", "TMatrixTFlat", "TMatrixTFlat_const", "TMatrixTSub",
                 "TMatrixTSub_const", "TMatrixTSparse", "TMatrixTSparseRow",
                 "TMatrixTSparseRow_const", "TMatrixTSparseDiag", "TMatrixTSparseDiag_const",
                 "TMatrixDEigen", "TMatrixDSymEigen", "TDecompBase", "TDecompSparse",
                 "TMatrixTLazy", "TMatrixTSymLazy", "THaarMatrixT", "THilbertMatrixT",
                 "THilbertMatrixTSym", "TMatrixTRow", "TMatrixTRow_const",
                 "TMatrixTColumn", "TMatrixTColumn_const", "TMatrixTDiag",
                 "TMatrixTDiag_const"):  # fmt: skip
        made = getattr(ROOT, name)
        assert made["double"] is made


def test_the_matrix_array_reads_out_with_and_without_a_destination() -> None:
    """``GetMatrix2Array`` hands the elements back row by row, and copies them into the
    destination when one is given - the ``dest=None`` default is this kit's, ROOT's own
    overload takes the destination as its argument."""
    matrix = ROOT.TMatrixTBase(np.array([[1.0, 2.0], [3.0, 4.0]]))

    assert list(matrix.GetMatrix2Array()) == [1.0, 2.0, 3.0, 4.0]

    dest = [0.0, 0.0, 0.0, 0.0]
    assert list(matrix.GetMatrix2Array(dest)) == [1.0, 2.0, 3.0, 4.0]
    assert dest == [1.0, 2.0, 3.0, 4.0]
