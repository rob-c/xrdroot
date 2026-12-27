"""``ROOT::v5::TFormula``: legacy string comparisons and its numeric delegation."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError


def test_a_version_five_formula_is_reachable_under_roofs_v5_namespace() -> None:
    formula = ROOT.v5.TFormula("f", '"abc" == "def"')
    assert formula.GetName() == "f"
    assert formula.GetTitle() == '"abc" == "def"'
    assert formula.ClassName() == "TFormula"
    assert formula.GetNdim() == 1
    assert formula.Eval(0) == 0.0


def test_string_equality_and_inequality_return_one_or_zero() -> None:
    assert ROOT.v5.TFormula("f", '"abc" == "def"').Eval(0, 0, 3, 4) == 0.0
    assert ROOT.v5.TFormula("f", '"abc" != "def"').Eval(0) == 1.0
    assert ROOT.v5.TFormula("f", '"abc" == "abc"').Eval(0) == 1.0
    assert ROOT.v5.TFormula("f", '"abc" != "abc"').Eval(0) == 0.0


def test_a_bare_string_formula_evaluates_to_zero() -> None:
    formula = ROOT.v5.TFormula("f", '"a+b"', True)
    assert formula.GetNdim() == 1
    assert formula.Eval(0) == 0.0


def test_strstr_tests_whether_the_second_string_is_contained() -> None:
    found = ROOT.v5.TFormula("f", 'strstr("a+b","a+b")')
    missing = ROOT.v5.TFormula("f", 'strstr("a","a+b")')
    spaced = ROOT.v5.TFormula("f", 'strstr("a + b","a + b")')
    assert (found.GetNdim(), found.Eval(0)) == (1, 1.0)
    assert (missing.GetNdim(), missing.Eval(0)) == (1, 0.0)
    assert (spaced.GetNdim(), spaced.Eval(0)) == (1, 1.0)
    assert ROOT.v5.TFormula("f", 'strstr("abc","def") != 0').Eval(0) == 0.0


def test_strstr_combines_with_arithmetic() -> None:
    formula = ROOT.v5.TFormula("f", '(strstr("a","a+b")+8)')
    assert formula.Eval(0) == 8.0


def test_a_string_added_to_a_number_reports_the_compile_error_and_keeps_the_number(
    capsys: pytest.CaptureFixture[str],
) -> None:
    formula = ROOT.v5.TFormula("f", '"af(d+gd"+2')
    assert formula.GetNdim() == 0
    assert formula.Eval(0) == 2.0
    assert "Error in <ROOT::v5::TFormula::Compile>: \"+\" requires two numerical operands." in (
        capsys.readouterr().err
    )


def test_a_number_added_to_a_string_keeps_the_number(
    capsys: pytest.CaptureFixture[str],
) -> None:
    formula = ROOT.v5.TFormula("f", '1+"a"')
    assert (formula.GetNdim(), formula.Eval(0)) == (0, 1.0)
    assert "requires two numerical operands" in capsys.readouterr().err


def test_two_strings_added_report_the_error_and_evaluate_to_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    formula = ROOT.v5.TFormula("f", '"a"+"b"')
    assert (formula.GetNdim(), formula.Eval(0)) == (0, 0.0)
    assert "requires two numerical operands" in capsys.readouterr().err


def test_a_string_multiplied_by_a_number_reports_the_multiplication_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    formula = ROOT.v5.TFormula("f", '"a"*2')
    assert (formula.GetNdim(), formula.Eval(0)) == (0, 0.0)
    assert '"*" requires two numerical operands.' in capsys.readouterr().err


def test_a_plain_number_literal_leaves_the_non_constant_operand_at_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    formula = ROOT.v5.TFormula("f", '(1+2)+"a"')
    assert (formula.GetNdim(), formula.Eval(0)) == (0, 0.0)
    assert "requires two numerical operands" in capsys.readouterr().err


def test_variables_count_towards_the_legacy_dimension() -> None:
    x_formula = ROOT.v5.TFormula("f", 'x == "a"')
    y_formula = ROOT.v5.TFormula("f", 'y == "a"')
    z_formula = ROOT.v5.TFormula("f", 'z == "a"')
    t_formula = ROOT.v5.TFormula("f", 't == "a"')
    assert (x_formula.GetNdim(), y_formula.GetNdim()) == (1, 2)
    assert (z_formula.GetNdim(), t_formula.GetNdim()) == (3, 4)


def test_unary_operators_keep_the_operand_kind() -> None:
    numeric = ROOT.v5.TFormula("f", '"a" == -1')
    other = ROOT.v5.TFormula("f", '"a" == -"b"')
    assert numeric.GetNdim() == 1
    assert other.GetNdim() == 1


def test_a_numeric_formula_is_delegated_to_the_modern_tformula() -> None:
    formula = ROOT.v5.TFormula("f", "x+1")
    assert formula.GetNdim() == 1
    assert formula.Eval(3) == 4.0
    assert ROOT.v5.TFormula("f", "2+3").Eval(0) == 5.0


def test_a_syntax_error_in_a_string_formula_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="cannot parse"):
        ROOT.v5.TFormula("f", '"a" +')


def test_an_unsupported_expression_in_a_string_formula_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="literals, variables, strstr"):
        ROOT.v5.TFormula("f", '"a"[0]')


def test_a_string_function_other_than_strstr_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="only strstr"):
        ROOT.v5.TFormula("f", 'upper("a")')
    with pytest.raises(UnsupportedFeatureError, match="only strstr"):
        ROOT.v5.TFormula("f", '"a".upper()')


def test_strstr_with_the_wrong_arguments_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="two string arguments"):
        ROOT.v5.TFormula("f", 'strstr("a")')
    with pytest.raises(UnsupportedFeatureError, match="two string arguments"):
        ROOT.v5.TFormula("f", 'strstr("a", "b", extra=1)')
