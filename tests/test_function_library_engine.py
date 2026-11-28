"""The TMath names a formula calls that no in-scope test had reached, answered as ROOT answers them.

``TMath::Sign`` and ``TMath::Binomial`` both have a corner this engine had guessed at, and the
6.40 oracle settles each in one line: ``Sign`` is a **copysign**, so ``TMath::Sign(-3, -0.0)`` is
-3 where ``TMath::Sign(3, 0.0)`` is 3 (a comparison against zero would call both positive), and
``Binomial`` answers ROOT's signaling **NaN** where there is no such choice - ``Binomial(5, 7)`` and
``Binomial(-1, 0)`` both print ``nan`` - rather than the zero this engine used to return. Both are
ROOT's rule now.

The rest of the file is the one-argument ``Sign`` older formulas write, ``TMath::Student`` and
``TMath::StudentI`` against the oracle's own numbers, and a ROOT number type written as a function
(``UInt_t(-1)`` is 4294967295), which is ``TFormula``'s cast and converts a whole column at once.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from xrdroot import FormulaError, Function

#: ROOT prints these with ``%.17g``; a density that goes through ``lgamma`` differs in the last
#: place between the oracle's libm and this machine's, so the comparison is by a relative tolerance.
REL = 1e-15


def value(text: str, x: float | np.ndarray = 0.5) -> float | np.ndarray:
    """The formula ``text`` evaluated at ``x``, as ``TF1::Eval`` gives it."""
    return Function("f", text, range=(0, 1))(x)


def test_root_s_sign_takes_the_sign_of_the_second_number_including_a_negative_zero():
    """``TMath::Sign(a, b)`` is ``copysign(a, b)``: the oracle answers -3, 3 and 3 for the three
    signs of ``b``, and its fourth - a **negative zero** - is the one a comparison gets wrong."""
    assert value("TMath::Sign(3,-2)") == -3.0
    assert value("TMath::Sign(-3,2)") == 3.0
    assert value("TMath::Sign(3,0)") == 3.0
    assert value("TMath::Sign(-3,-0.0)") == -3.0
    assert value("TMath::Sign(-3,0.0)") == 3.0


def test_a_sign_of_one_number_is_the_sign_alone():
    """Older formulas write ``TMath::Sign(x)`` for the sign itself, which is -1, 0 or 1."""
    assert value("TMath::Sign(x)", 0.5) == 1.0
    assert value("TMath::Sign(-x)", 0.5) == -1.0
    assert value("TMath::Sign(x-x)", 0.5) == 0.0


def test_binomial_counts_the_choices_and_answers_nan_where_there_is_none():
    """``TMath::Binomial(5, 2)`` is the ten ways to choose two of five; a choice of more than were
    offered, or of a negative number, is no choice at all and the oracle answers nan."""
    assert value("TMath::Binomial(5,2)") == 10.0
    assert value("TMath::Binomial(5,0)") == 1.0
    assert math.isnan(value("TMath::Binomial(5,7)"))
    assert math.isnan(value("TMath::Binomial(-1,0)"))


def test_binomial_is_taken_a_choice_at_a_time_over_a_whole_column():
    """A formula is evaluated over arrays as one expression, so the count is vectorised: the guard
    is per element, and one impossible choice does not disturb its neighbours."""
    column = np.asarray(value("TMath::Binomial(6,x)", np.array([0.0, 2.0, 6.0, 9.0])))
    assert column.tolist()[:3] == [1.0, 15.0, 1.0]
    assert math.isnan(float(column[3]))


def test_student_s_density_and_its_integral_are_the_oracle_s_numbers():
    """``TMath::Student`` is the density - ``1/pi`` at zero for one degree, 0.36755259694786141 for
    three - and ``TMath::StudentI`` its integral: a half at zero, and 0.80449889052211443 at one for
    three degrees. ROOT's, to the last place its libm and this one agree on."""
    assert value("TMath::Student(0,1)") == pytest.approx(0.31830988618379075, rel=REL)
    assert value("TMath::Student(0,1)") == pytest.approx(1.0 / math.pi, rel=REL)
    assert value("TMath::Student(0,3)") == pytest.approx(0.36755259694786141, rel=REL)
    assert value("TMath::StudentI(0,1)") == pytest.approx(0.5, rel=REL)
    assert value("TMath::StudentI(1,3)") == pytest.approx(0.80449889052211443, rel=REL)


def test_a_number_type_written_as_a_function_is_the_c_cast_over_a_whole_column():
    """``UInt_t(-1)`` is 4294967295 and ``int(-2.7)`` is -2 - truncated toward zero and wrapped at
    the type's width, which is what ``TFormula`` compiles. A column is converted in one pass, so
    the cast answers an array rather than refusing it."""
    assert value("UInt_t(-1)") == 4294967295.0
    assert value("int(-2.7)") == -2.0
    column = np.asarray(value("UInt_t(x)", np.array([0.5, 1.5, -1.0])))
    assert column.tolist() == [0.0, 1.0, 4294967295.0]


def test_a_number_type_is_no_variable_of_a_formula_until_it_is_called():
    """The type names are answered as *calls*, so a bare ``Double_t`` in a sum is not a variable of
    the language, and the refusal names the three things a word can be."""
    with pytest.raises(FormulaError, match="'Double_t' in 'Double_t\\+1' is not a variable"):
        Function("f", "Double_t + 1", range=(0, 1))
