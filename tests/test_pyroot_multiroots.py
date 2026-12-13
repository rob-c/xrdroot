"""``GSLMultiRootFinder``: ROOT 6.40.04's loop, its printing and the codes it answers with."""

from __future__ import annotations

import numpy as np
import pytest
from pymaths.multiroots import NoProgress, Singular

from xrdroot import pyroot as ROOT
from xrdroot.pyroot.core.multiroots import GSLMultiRootFinder

WHERE = "<ROOT::Math::GSLMultiRootFinder::Solve>"
SOLVER = "<ROOT::Math::GSLMultiRootSolver"


class Slope:
    """A function of two variables that knows its derivatives."""

    def __init__(self, value, slopes):
        self._value, self._slopes = value, slopes

    def __call__(self, x):
        return self._value(x)

    def NDim(self):
        return 2

    def HasGradient(self):
        return True

    def Derivative(self, x, at):
        return self._slopes(x)[at]


def valley(algorithm=""):
    finder = GSLMultiRootFinder(algorithm)
    finder.AddFunction(Slope(lambda x: 1 - x[0], lambda _x: (-1.0, 0.0)))
    finder.AddFunction(
        Slope(lambda x: 10 * (x[1] - x[0] * x[0]), lambda x: (-20.0 * x[0], 10.0)))
    return finder


@pytest.mark.usefixtures("fused")
def test_the_solution_is_printed_as_root_prints_it(capsys):
    finder = valley("hybrids")
    finder.SetPrintLevel(1)
    assert finder.Solve([-1.0, -1.0]) is True
    said = capsys.readouterr()
    assert said.out.splitlines() == [
        "GSLMultiRootFinder::Solve:hybrids max iterations 100 and  tolerance 1e-06",
        "GSL Algorithm used is :  hybrids",
        "Number of iterations  =  19",
        "Root values     = x[0] =            1   x[1] =            1   ",
        "Function values = f[0] =            0   f[1] =  2.61797e-10   ",
    ]
    assert said.err == f"Info in {WHERE}: The iteration converged\n"
    assert (finder.Dim(), finder.Status(), finder.Iterations()) == (2, 0, 19)
    assert np.abs(finder.Dx()).max() < 1e-2


def test_level_two_prints_every_step_and_too_few_of_them_are_said_to_be(capsys):
    finder = valley()
    finder.SetPrintLevel(2)
    assert finder.Solve([-1.0, -1.0], 2) is False
    said = capsys.readouterr()
    assert said.out.splitlines()[-3:] == [
        "GSLMultiRootFinder::Solve - iteration # 2 status = 0",
        "Root values     = x[0] =   -0.0430821   x[1] =     0.156752   ",
        "Function values = f[0] =      1.04308   f[1] =      1.54896   ",
    ]
    assert "exceeded max iterations, reached tolerance is not sufficient" in said.err
    assert said.err.endswith("; absTol = 1e-06\n")
    assert finder.Status() == -2


@pytest.mark.parametrize(
    ("name", "steps"), [("HybridSJ", 12), ("hybridj", 7), ("newton", 2), ("gNewton", 10)])
def test_a_method_that_asks_for_derivatives_is_given_the_functions_own(name, steps):
    finder = valley(name)
    assert finder.Solve([-1.0, 2.0], 0, 1e-9)
    assert (finder.Iterations(), finder.Name()) == (steps, name.lower())


def test_a_method_that_asks_for_derivatives_refuses_functions_without(capsys):
    finder = ROOT.Math.MultiRootFinder("newton")
    for _ in range(2):
        finder.AddFunction(lambda x: x[0] - x[1])
    assert finder.Solve([1.0, 2.0]) is False
    assert capsys.readouterr().err.splitlines() == [
        f"Error in {SOLVER}::SetSolver>: Function does not provide gradient interface",
        f"Error in {WHERE}: Error initializing the solver",
    ]
    assert (finder.Status(), list(finder.X()), list(finder.FVal())) == (-2, [0, 0], [0, 0])
    finder.SetType("broyden")
    assert finder.Name() == "broyden"


def test_a_name_gsl_has_no_method_for_is_its_default_with_a_message(capsys):
    assert GSLMultiRootFinder("Brent").Name() == "hybrids"
    assert "Unknow algorithm - use default one" in capsys.readouterr().err


def test_no_functions_or_the_wrong_number_of_them_are_refused(capsys):
    finder = GSLMultiRootFinder()
    assert finder.Solve([1.0]) is False
    assert finder.Status() == -1
    finder.AddFunction(Slope(lambda x: x[0], lambda _x: (1.0, 0.0)))
    assert finder.Solve([1.0, 1.0]) is False
    assert capsys.readouterr().err.splitlines() == [
        f"Error in {WHERE}: Function list is empty",
        f"Error in {SOLVER}::InitSolver>: Wrong function dimension; ndim = 2",
        f"Error in {SOLVER}::InitSolver>: Number of functions; n = 1",
        f"Error in {WHERE}: Error initializing the solver",
    ]
    finder.Clear()
    assert finder.Dim() == 0


def test_functions_with_no_root_stop_with_gsls_code_for_it(capsys):
    finder = GSLMultiRootFinder()
    finder.AddFunction(lambda x: 1 + x[0] * x[0])
    finder.AddFunction(lambda x: 1 + x[1] * x[1])
    assert finder.Solve([0.3, 0.4]) is False
    assert (finder.Iterations(), finder.Status()) == (18, 27)
    assert "The iteration is not making any progress" in capsys.readouterr().err


@pytest.mark.parametrize(("raised", "slow", "code"), [(Singular, 0, 21), (NoProgress, 5, 28)])
def test_gsls_other_failures_are_errors_root_has_no_name_for(capsys, raised, slow, code):
    finder = valley()
    finder.Solve([-1.0, 2.0], 1)

    def lost():
        raise raised("no")

    finder._solver.iterate, finder._solver.slow_slopes = lost, slow
    assert finder._stepped() == code
    assert "Unknown iteration error - exit" in capsys.readouterr().err


def test_functions_that_depend_on_nothing_cannot_be_started(capsys):
    finder = GSLMultiRootFinder()
    for _ in range(2):
        finder.AddFunction(lambda _x: 1.0)
    assert finder.Solve([0.0, 0.0]) is False
    assert finder.Status() == -2
    assert "Error initializing the solver" in capsys.readouterr().err


def test_a_finder_of_one_function_is_the_one_variable_finder_too():
    finder = GSLMultiRootFinder()
    finder.SetFunction(lambda x: x - 2.0, 0.0, 4.0)
    assert finder.Solve() is True
    assert finder.Root() == pytest.approx(2.0, abs=1e-6)


def test_a_last_step_too_small_to_matter_is_said_to_have_converged(capsys):
    finder = GSLMultiRootFinder("broyden")
    finder.AddFunction(lambda x: x[0] * x[0] + x[1] * x[1] - 4)
    finder.AddFunction(lambda x: np.exp(x[0]) + x[1] - 1)
    assert finder.Solve([1.0, -1.7], 0, 1e-9) is True  # and no more is printed at level 0
    assert finder.Iterations() == 4
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", f"Info in {WHERE}: The iteration converged\n")
