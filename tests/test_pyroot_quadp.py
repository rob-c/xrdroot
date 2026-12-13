"""ROOT's quadratic programming, ``TQpProbDens`` and its solvers, against ROOT 6.40.04's own run
of ``tests/data/quadp.C``. The search itself is checked number by number in ``pymaths``."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pymaths.contraction import CONTRACTS

import xrdroot.pyroot as ROOT
from xrdroot import cint
from xrdroot.errors import UnsupportedFeatureError

DATA = Path(__file__).parent / "data"


def shares(high: float = 0.0) -> tuple[object, ...]:
    """Two shares that come to one, and the first no more than ``high`` if that is given."""
    c, b, none = ROOT.TVectorD(2), ROOT.TVectorD(1), ROOT.TVectorD(0)
    b[0] = 1.0
    q, a = ROOT.TMatrixDSym(2), ROOT.TMatrixD(1, 2)
    q[0][0], q[1][1] = 1.0, 3.0
    a[0][0] = a[0][1] = 1.0
    xlo, ixlo, xup, ixup = (ROOT.TVectorD(2) for _ in range(4))
    ixlo[0] = ixlo[1] = 1.0
    if high:
        xup[0], ixup[0] = high, 1.0
    return c, q, xlo, ixlo, xup, ixup, a, b, ROOT.TMatrixD(0, 2), none, none, none, none


def asked(high: float = 0.0) -> tuple[object, object, object, object]:
    """``shares`` as ``TQpProbDens`` makes its data, variables and residuals."""
    qp = ROOT.TQpProbDens(2, 1, 0)
    data = qp.MakeData(*shares(high))
    return qp, data, qp.MakeVariables(data), qp.MakeResiduals(data)


def test_a_macro_solves_a_programme_and_says_so_as_root_does(capsys: object) -> None:
    cint.run(DATA / "quadp.C", use_cache=False)
    printed = capsys.readouterr().out
    expected = (DATA / "quadp-6.40.txt").read_text()
    if CONTRACTS:
        assert printed == expected
    else:  # the residuals near nought are rounding errors, which are the machine's
        kept = ("Gondzio", "Mehrotra", "x =", "y =", "u =", "pairs", " *** S")
        assert [line for line in printed.splitlines() if line.startswith(kept)] == [
            line for line in expected.splitlines() if line.startswith(kept)
        ]


@pytest.mark.parametrize("solver", ["TGondzioSolver", "TMehrotraSolver"])
def test_the_answer_is_in_fx_and_a_quiet_solver_prints_nothing(solver: str, capsys: object) -> None:
    qp, data, variables, residuals = asked(0.5)
    made = getattr(ROOT, solver)(qp, data)
    assert made.Solve(data, variables, residuals) == 0
    assert list(variables.fX) == pytest.approx([0.5, 0.5])
    assert variables.fPhi[0] == pytest.approx(1.0)  # what it would be worth to go past the bound
    assert residuals.GetResidualNorm() < 1e-8
    assert abs(residuals.GetDualityGap()) < 1e-6
    assert made.DataNorm() == data.DataNorm() == 3.0
    assert capsys.readouterr().out == ""


def test_the_numbers_may_be_given_as_plain_arrays_read_row_by_row() -> None:
    qp = ROOT.TQpProbDens(2, 1, 0)
    nothing = np.zeros(2)
    data = qp.MakeData(nothing, np.array([1.0, 0.0, 0.0, 3.0]), nothing, np.array([True, True]),
                       nothing, np.array([False, False]), np.ones(2), np.ones(1),
                       None, None, None, None, None)  # fmt: skip
    variables = qp.MakeVariables(data)
    ROOT.TGondzioSolver(qp, data).Solve(data, variables, qp.MakeResiduals(data))
    assert list(variables.fX) == pytest.approx([0.75, 0.25])
    with pytest.raises(TypeError, match="takes 13 arguments, not 2"):
        qp.MakeData(nothing, nothing)


def test_the_data_are_held_in_vectors_that_the_next_solve_reads() -> None:
    qp, data, variables, residuals = asked()
    data.GetBa()[0] = 2.0
    ROOT.TMehrotraSolver(qp, data).Solve(data, variables, residuals)
    assert list(variables.fX) == pytest.approx([1.5, 0.5])
    assert data.ObjectiveValue(variables) == pytest.approx(1.5)
    names = ("G", "XlowerBound", "iXlowerBound", "XupperBound", "iXupperBound")
    assert [list(getattr(data, f"Get{name}")()) for name in names] == [
        [0, 0], [0, 0], [1, 1], [0, 0], [0, 0],
    ]  # fmt: skip
    rows = ("SlowerBound", "iSlowerBound", "SupperBound", "iSupperBound")
    assert [len(getattr(data, f"Get{name}")()) for name in rows] == [0, 0, 0, 0]
    empty = ROOT.TQpDataDens(3, 1, 1)
    assert (empty.fNx, empty.fMy, empty.fMz, empty.DataNorm()) == (3, 1, 1, 0.0)


def test_the_variables_can_be_moved_by_hand() -> None:
    variables = asked(0.5)[2]
    assert variables.fNComplementaryVariables == 3
    variables.InteriorPoint(2.0, 3.0)
    assert (variables.GetMu(), variables.IsInteriorPoint()) == (6.0, True)
    step = ROOT.TQpVar(variables)
    step.Negate()
    assert list(step.fV) == [-2.0, -2.0]
    assert variables.StepBound(step) == 1.0
    assert variables.MuStep(step, 0.5) == 1.5
    variables.Saxpy(step, 2.0)
    assert (variables.Violation(), variables.IsInteriorPoint()) == (3.0, False)
    variables.ShiftBoundVariables(4.0, 5.0)
    assert (list(variables.fW), list(variables.fGamma)) == ([2.0, 0.0], [2.0, 2.0])


def test_residuals_are_measured_at_variables_that_were_written_to() -> None:
    _, data, variables, residuals = asked(0.5)
    variables.InteriorPoint(2.0, 2.0)
    variables.fX = [0.25, 0.5]
    variables.fY = [1.0]
    residuals.CalcResids(data, variables)
    assert list(residuals.fRQ) == [0.25 - 1.0 - 2.0 + 2.0, 1.5 - 1.0 - 2.0]
    assert list(residuals.fRA) == [-0.25]
    assert (list(residuals.fRv), list(residuals.fRw)) == ([-1.75, -1.5], [1.75, 0.0])
    assert [len(held) for held in (residuals.fRgamma, residuals.fRt, variables.fT)] == [2, 0, 0]


def test_the_tolerances_are_the_solvers_own() -> None:
    qp, data, variables, residuals = asked()
    solver = ROOT.TGondzioSolver(qp, data)
    assert (solver.GetMuTol(), solver.GetArTol()) == (1e-8, 1e-8)
    solver.Solve(data, variables, residuals)
    careful = solver.fIter
    solver.SetMuTol(1.0)
    solver.SetArTol(0.5)
    assert (solver.GetMuTol(), solver.GetArTol()) == (1.0, 0.5)
    solver.Solve(data, variables, residuals)
    assert solver.fIter < careful


def test_what_is_not_supported_says_what_to_do_instead() -> None:
    qp, data, _, _ = asked()
    with pytest.raises(UnsupportedFeatureError, match="Call Solve of a TGondzioSolver"):
        qp.MakeLinSys(data)
    with pytest.raises(UnsupportedFeatureError, match="from a TRandom for instance"):
        qp.MakeRandomData(data, None, 1, 1, 1)
    with pytest.raises(ValueError, match="more unknowns than both together"):
        ROOT.TQpProbDens(2, 1, 1)
    assert ROOT.TQpProbDens().fNx == 0
