"""Minuit2's value types: the storage, the states, the parabola, the transformations."""

from __future__ import annotations

import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT

M = ROOT.Minuit2


def test_a_vector_and_a_symmetric_matrix_store_their_numbers():
    vector = M.LAVector([1.0, 2.0, 3.0])
    assert (vector.size(), vector(1), vector[2], list(vector)) == (3, 2.0, 3.0, [1.0, 2.0, 3.0])
    assert M.vec([1.0]).Data() == [1.0]
    symmetric = M.sym([[1.0, 2.0], [2.0, 3.0]])
    assert (symmetric.Nrow(), symmetric.Ncol()) == (2, 2)
    assert (symmetric(0, 1), symmetric(1, 0), symmetric(1, 1)) == (2.0, 2.0, 3.0)
    symmetric[0, 1] = 5.0
    assert symmetric(1, 0) == 5.0
    assert symmetric.Data() == [1.0, 5.0, 3.0]
    assert M.sym(symmetric) is symmetric
    assert repr(vector).startswith("<ROOT::Minuit2::LAVector")


def test_the_storage_adds_subtracts_scales_and_compares():
    one = M.LAVector([1.0, 2.0])
    one += M.LAVector([1.0, 1.0])
    assert one.Data() == [2.0, 3.0]
    one -= M.LAVector([1.0, 1.0])
    one *= M.LAVector([2.0, 2.0])
    assert one.Data() == [2.0, 4.0]
    assert one == M.LAVector([2.0, 4.0])
    assert one != M.LAVector([2.0, 5.0])
    assert one._assign([9.0, 9.0]).Data() == [9.0, 9.0]
    assert one._destruct() is None
    assert M.LASymMatrix(3).size() == 6
    assert M.LASymMatrix().Nrow() == 0


def test_a_symmetric_matrix_inverts_and_refuses_a_singular_one():
    matrix = M.sym([[2.0, 0.0], [0.0, 4.0]])
    assert matrix.Invert() is True
    assert (matrix(0, 0), matrix(1, 1), matrix(0, 1)) == pytest.approx((0.5, 0.25, 0.0))
    singular = M.sym([[1.0, 1.0], [1.0, 1.0]])
    assert singular.Invert() is False
    assert M.LASymMatrix().Invert() is False
    assert np.allclose(matrix.Dense(), [[0.5, 0.0], [0.0, 0.25]])


def test_a_parabola_knows_its_minimum():
    parabola = M.MnParabola(1.0, -4.0, 4.0)
    assert (parabola.A(), parabola.B(), parabola.C()) == (1.0, -4.0, 4.0)
    assert parabola.Y(0.5) == pytest.approx(0.0)
    assert parabola(0.5) == pytest.approx(0.0)
    assert parabola.Min() == pytest.approx(0.5)
    assert parabola.YMin() == pytest.approx(0.0)
    assert M.MnParabola(1.0, 2.0, 0.0).Min() == 0.0
    assert parabola._assign(M.MnParabola()).A() == 0.0
    assert parabola._destruct() is None


def test_a_parabola_factory_fits_the_three_points_it_is_given():
    factory = M.MnParabolaFactory()
    made = factory(M.MnPoint(0.0, 1.0), M.MnPoint(1.0, 0.0), M.MnPoint(2.0, 1.0))
    assert made.Y(0.0) == pytest.approx(1.0)
    assert made.Y(1.0) == pytest.approx(0.0)
    assert made.Y(2.0) == pytest.approx(1.0)
    assert factory().Y(0.0) == 0.0
    assert factory(1.0, 2.0).Y(1.0) == 3.0
    assert factory._destruct() is None


def test_a_parabola_factory_refuses_three_points_on_one_abscissa():
    factory = M.MnParabolaFactory()
    degenerate = factory(M.MnPoint(0.0, 0.0), M.MnPoint(0.0, 1.0), M.MnPoint(0.0, 2.0))
    assert degenerate.Y(1.0) == 0.0
    point = M.MnPoint(1.0, 2.0)
    assert (point.X(), point.Y()) == (1.0, 2.0)
    assert point._assign(M.MnPoint()).X() == 0.0
    assert point._destruct() is None


def test_a_gradient_carries_its_curvature_and_compares():
    gradient = M.FunctionGradient([1.0, 2.0], 3.0)
    assert (gradient.Vec().Data(), gradient.Grad().Data()) == ([1.0, 2.0], [1.0, 2.0])
    assert gradient.G2() == 3.0 and gradient.HasG2() is True
    assert gradient.IsAnalytical() is True and gradient.IsValid() is True
    assert gradient.Gstep().Data() == []
    plain = M.FunctionGradient([1.0])
    assert plain.G2() is None and plain.HasG2() is False
    assert M.FunctionGradient().IsValid() is False
    assert gradient._assign(plain).HasG2() is False
    assert gradient._destruct() is None
    assert M.FunctionGradient.Data()._destruct() is None


def test_minimum_parameters_report_their_point():
    parameters = M.MinimumParameters([1.0, 2.0], 0.5, 0.01)
    assert (parameters.Vec().Data(), parameters.Fval(), parameters.Edm()) == ([1.0, 2.0], 0.5, 0.01)
    assert parameters.IsValid() is True and parameters.HasStepSize() is False
    assert parameters.Dirin().Data() == []


def test_a_minimum_error_inverts_and_reports_its_determinant():
    error = M.MinimumError(M.sym([[2.0, 0.0], [0.0, 4.0]]))
    assert error.IsAvailable() is True and error.IsPosDef() is True
    assert error.InvHessian().Nrow() == 2
    assert error.Matrix().Nrow() == 2
    assert error.Hessian()(0, 0) == pytest.approx(0.5)
    assert error.Dcovar() == pytest.approx(8.0)
    assert error.GetStatus() == 0
    negative = M.MinimumError(M.sym([[-1.0]]))
    assert (negative.IsPosDef(), negative.GetStatus()) == (False, 1)


def test_an_empty_minimum_error_has_no_matrix():
    assert M.MinimumError().IsAvailable() is False
    assert M.MinimumError().IsPosDef() is False
    assert M.MinimumError().Dcovar() == 0.0


def test_a_minimum_state_and_seed_carry_their_parts():
    parameters = M.MinimumParameters([1.0, 2.0], 0.5, 0.01)
    error = M.MinimumError(M.sym([[2.0, 0.0], [0.0, 4.0]]))
    state = M.MinimumState(parameters, error, 0.01, 7)
    assert (state.Fval(), state.Edm(), state.NFcn(), state.size()) == (0.5, 0.01, 7, 2)
    assert state.IsValid() and state.HasParameters() and state.HasCovariance()
    assert state.Gradient().IsValid() is False
    seed = M.MinimumSeed(state, "trafo")
    assert (seed.State(), seed.Trafo(), seed.IsValid()) == (state, "trafo", True)
    assert (seed.Fval(), seed.Edm(), seed.NFcn()) == (0.5, 0.01, 7)
    assert seed.Error().Nrow() == 2
    assert seed.Gradient().IsValid() is False
    assert seed.Precision() > 0
    assert seed.Parameters() is parameters


def test_an_empty_state_and_seed_are_invalid():
    assert M.MinimumSeed().IsValid() is False
    assert M.MinimumSeed(M.MinimumState(M.MinimumParameters([1.0]))).IsValid() is True
    assert M.MinimumState().IsValid() is False
    assert M.MinimumParameters().IsValid() is False


def test_the_states_and_seeds_are_assigned_and_destroyed():
    state = M.MinimumState(M.MinimumParameters([1.0], 1.0, 0.1))
    other = M.MinimumState()
    assert other._assign(state).size() == 1
    assert other._destruct() is None
    seed = M.MinimumSeed(state)
    assert seed._assign(M.MinimumSeed()).IsValid() is False
    assert seed._destruct() is None


def test_a_minimum_error_and_the_data_tags_are_assigned_and_destroyed():
    parameters = M.MinimumParameters([1.0])
    assert parameters._assign(M.MinimumParameters()).IsValid() is False
    assert parameters._destruct() is None
    error = M.MinimumError(M.sym([1.0]))
    assert error._assign(M.MinimumError()).IsAvailable() is False
    assert error._destruct() is None
    for nested in (M.MinimumState.Data(), M.MinimumSeed.Data(), M.MinimumParameters.Data(),
                   M.MinimumError.Data()):
        assert nested._destruct() is None and nested._assign(nested) is nested


def test_a_cross_reports_what_stopped_the_search():
    crossed = M.MnCross(1.5, "state", 0.25, True, False, 12)
    assert (crossed.Value(), crossed.State(), crossed.NFcn()) == (0.25, "state", 12)
    assert (crossed.IsValid(), crossed.AtLimit(), crossed.AtMaxFcn()) == (True, False, False)
    assert crossed() == 1.5
    assert M.MnCross(0.0, None, 0.0, False, True).AtLimit() is True
    assert M.MnCross(0.0, None, 0.0, False, False).AtMaxFcn() is True
    assert M.MnCross._assign(crossed, crossed) is crossed
    assert crossed._destruct() is None
    for nested in (M.MnCross.CrossFcnLimit(), M.MnCross.CrossNewMin(), M.MnCross.CrossParLimit()):
        assert nested._destruct() is None and nested._assign(nested) is nested


def test_the_sin_transformation_maps_both_ways():
    made = M.SinParameterTransformation()
    assert made.Int2ext(0.0, 0.0, 2.0) == pytest.approx(1.0)
    assert made.Ext2int(1.0, 0.0, 2.0) == pytest.approx(0.0)
    assert made.Ext2int(2.0, 0.0, 2.0) == pytest.approx(math.pi / 2)
    assert made.DInt2Ext(0.0, 0.0, 2.0) == pytest.approx(1.0)
    assert made.DExt2Int(1.0, 0.0, 2.0) == pytest.approx(1.0)
    assert made.D2Int2Ext(0.0, 0.0, 2.0) == pytest.approx(0.0)
    assert made._assign(made) is made
    assert made._destruct() is None


def test_the_square_root_transformations_cover_one_sided_limits():
    low = M.SqrtLowParameterTransformation()
    assert low.Int2ext(2.0, 1.0) == pytest.approx(5.0)
    assert low.Ext2int(5.0, 1.0) == pytest.approx(2.0)
    assert low.DInt2Ext(2.0, 1.0) == pytest.approx(4.0)
    assert low.DExt2Int(5.0, 1.0) == pytest.approx(0.25)
    assert low.D2Int2Ext(2.0, 1.0) == pytest.approx(2.0)
def test_the_upper_square_root_transformation_maps_both_ways():
    up = M.SqrtUpParameterTransformation()
    assert up.Int2ext(2.0, -math.inf, 5.0) == pytest.approx(1.0)
    assert up.Ext2int(1.0, -math.inf, 5.0) == pytest.approx(2.0)
    assert up.DInt2Ext(2.0, -math.inf, 5.0) == pytest.approx(-4.0)
    assert up.DExt2Int(1.0, -math.inf, 5.0) == pytest.approx(-0.25)
    assert up.D2Int2Ext(2.0, -math.inf, 5.0) == pytest.approx(-2.0)


def test_the_transformation_base_refuses_to_map():
    with pytest.raises(NotImplementedError):
        M.SinParameterTransformation.__mro__[1]().Int2ext(0.0, 0.0, 1.0)


def test_the_matrix_helpers_repair_squeeze_and_correlate():
    matrix = M.sym([[4.0, 2.0], [2.0, 9.0]])
    assert M.MnEigen()(matrix) == pytest.approx(list(np.linalg.eigvalsh(matrix.Dense())))
    repaired = M.MnPosDef()(M.sym([[1.0, 0.0], [0.0, -1.0]]))
    assert np.all(np.linalg.eigvalsh(repaired.Dense()) > 0)
    assert M.MnPosDef()(M.MinimumError(matrix)).Nrow() == 2
    assert M.MnPosDef()(M.LASymMatrix()).Nrow() == 0


def test_a_covariance_is_squeezed_and_its_correlations_computed():
    matrix = M.sym([[4.0, 2.0], [2.0, 9.0]])
    squeezed = M.MnCovarianceSqueeze()(matrix, 0)
    assert (squeezed.Nrow(), squeezed(0, 0)) == (1, 9.0)
    coefficients = M.MnGlobalCorrelationCoeff(matrix)
    assert coefficients.IsValid() is True
    assert coefficients.GlobalCC()[0] == pytest.approx(2.0 / (2.0 * 3.0))
    assert M.MnGlobalCorrelationCoeff(M.sym([[1.0]])).IsValid() is False
    assert M.MnGlobalCorrelationCoeff(M.sym([[0.0, 0.0], [0.0, 0.0]])).IsValid() is False
    assert coefficients._assign(coefficients) is coefficients
    assert coefficients._destruct() is None


def test_the_simplex_parameters_rank_their_corners():
    made = M.SimplexParameters([(0.0, [0.0]), (1.0, [1.0]), (2.0, [2.0])])
    assert made.Parameters() == [(0.0, [0.0]), (1.0, [1.0]), (2.0, [2.0])]
    assert (made.Jh(), made.Jl()) == (0, 2)
    assert made.Edm() == pytest.approx(2.0)
    assert made.Dirin().Data() == []
    assert made(1) == (1.0, [1.0])
    made.Update((3.0, [3.0]))
    assert made(2) == (3.0, [3.0])


def test_the_simplex_parameters_are_updated_and_assigned():
    made = M.SimplexParameters([(0.0, [0.0]), (1.0, [1.0])])
    assert M.SimplexParameters().Edm() == 0.0
    assert M.SimplexParameters().Update((1.0, [1.0])) is not None
    assert made._assign(made) is made
    assert made._destruct() is None


def test_the_stack_allocator_hands_out_offsets_and_refuses_to_overflow():
    stack = M.StackAllocator(4)
    assert stack.Allocate(2) == 0
    assert stack.Allocate(2) == 2
    assert stack.CheckConsistency() is True
    assert stack.CheckOverflow(1) is True
    assert stack.CheckOverflow(0) is False


def test_the_stack_allocator_stores_whole_numbers_and_refuses_to_overflow():
    stack = M.StackAllocator(4)
    stack.Allocate(2)
    stack.Allocate(2)
    stack.Deallocate(2)
    assert stack.Allocate(1) == 2
    assert stack.AlignedSize(3.7) == 3
    stack.WriteInt(0, 7)
    assert (stack.ReadInt(0), stack.ToInt(4.9)) == (7, 4)
    with pytest.raises(M.StackOverflow, match="stack is full"):
        stack.Allocate(5)
    holder = M.StackAllocatorHolder(stack)
    assert holder.Get() is stack
    assert holder._assign(M.StackAllocatorHolder()).Get().CheckConsistency() is True
    assert holder._destruct() is None
    assert stack._assign(stack) is stack
    assert stack._destruct() is None
    assert issubclass(M.StackOverflow, M.StackError)


def test_the_stack_and_minimiser_markers_are_tags():
    for marker in (M.StackError(), M.DeleteAssignment(), M.DerivatorElement(),
                   M.BFGSMinimizerType()):
        assert marker._destruct() is None and marker._assign(marker) is marker


def test_the_remaining_edges_of_the_value_types():

    assert M.StackError("broken").what() == "broken"
    assert M.StackError("broken")._assign(1) is not None
    copied = M.LASymMatrix(M.sym([[1.0, 2.0], [2.0, 3.0]]))
    assert (copied.Nrow(), copied.Data()) == (2, [1.0, 2.0, 3.0])
    state = M.MinimumState(M.MinimumParameters([1.0, 2.0]))
    assert state.Vec().Data() == [1.0, 2.0]


def test_the_transformation_base_and_the_matrix_helpers_are_assigned():
    from xrdroot.pyroot.minuit2_values import _Transformation

    base = _Transformation()
    assert (base.DInt2Ext(0.0, 0.0, 1.0), base.DExt2Int(0.0, 0.0, 1.0)) == (1.0, 1.0)
    assert base.D2Int2Ext(0.0, 0.0, 1.0) == 0.0
    assert base._destruct() is None and base._assign(base) is base
    for helper in (M.MnEigen(), M.MnPosDef(), M.MnCovarianceSqueeze()):
        assert helper._assign(helper) is helper
        assert helper._destruct() is None


def test_the_three_names_the_dictionary_lists_inside_a_class():
    assert M.MnPrint.Oneline is not None
    assert M.FunctionMinimum.Data is not None
    assert M.VariableMetricMinimizer.BFGSType is not None
