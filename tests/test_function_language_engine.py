"""``TFormula``'s own text language, ``xrdroot.function.language``, word by word.

A ``TFormula`` is not the expression compiler in ``xrdroot.formula``: its text is C++ arithmetic
over
``x``, ``y`` and ``z`` with parameters in square brackets, and ``Function`` normalises the text -
expanding the predefined shapes, renaming parameters and rewriting ``x[0]``/``x[1]``/``x[2]`` as
``x``/``y``/``z`` - before the grammar sees it. So the spacing rules, which the normalisation hides
from ``Function``, are measured on ``parse`` itself, and each message was read off this engine
first rather than guessed: ``'x & y'`` is reported as ``'x&y'`` with the ``&`` at character **1**,
because the normalised text has no spaces left to count.
"""

from __future__ import annotations

import math

import pytest

from xrdroot import FormulaError, Function, UnsupportedFeatureError
from xrdroot.cppstd.contraction import CONTRACTS
from xrdroot.function.language import parse
from xrdroot.function.nodes import Node


def shape(node: Node) -> str:
    """The tree as one line: ``Binary(op='+', Var(index=0), Var(index=1))`` and so on."""
    named = [
        f"{slot}={getattr(node, slot)!r}"
        for slot in ("op", "value", "index", "name")
        if hasattr(node, slot)
    ]
    inner = ", ".join(shape(child) for child in node.children())
    head = ", ".join(part for part in (*named, inner) if part)
    return f"{type(node).__name__}({head})"


def test_a_space_between_the_words_is_dropped_whole():
    """``tokenize`` keeps no whitespace token, so ``x  +   y`` is exactly the tree ``x+y`` is, and
    ``Function`` reads the same text as a function of both variables."""
    assert (
        shape(parse("x  +   y", {}))
        == shape(parse("x+y", {}))
        == "Binary(op='+', Var(index=0), Var(index=1))"
    )
    spaced = Function("f", "x + y")
    assert spaced.dimensions == 2
    assert spaced(0.5, 0.25) == 0.75


def test_a_character_no_formula_reads_is_refused_at_its_place_in_the_text():
    """A lone ``&`` is half of ``&&`` and nothing else. The text is reported as the normaliser left
    it - ``'x&y'``, spaces gone - so the ``&`` stands at character 1, not where it was typed."""
    with pytest.raises(FormulaError, match=r"'x&y' has '&' at character 1"):
        Function("f", "x & y")


def test_a_missing_colon_is_reported_at_the_end_of_the_text():
    """``?:`` needs both halves: the parser asks for the ``:`` at the character after the text and
    says there is the end there."""
    with pytest.raises(
        FormulaError, match=r"a ':' was expected at character 3, where there is the end"
    ):
        Function("f", "x ? 1")


def test_an_empty_formula_has_nothing_to_evaluate():
    """No words at all is its own refusal, not a parse of nothing."""
    with pytest.raises(FormulaError, match="an empty formula has nothing to evaluate"):
        Function("f", "")


def test_two_numbers_with_no_operator_between_them_are_refused_unless_the_normaliser_joins_them():
    """``parse`` stops at the second number and names it; ``Function`` has already taken the space
    out, so the very same text is the number twelve. Both are measured, not assumed."""
    with pytest.raises(
        FormulaError,
        match=r"an operator or the end was expected at character 2, where there is '2'",
    ):
        parse("1 2", {})
    assert Function("f", "1 2")(0.0) == 12.0


def test_a_word_the_parser_cannot_start_with_is_refused_where_it_stands():
    """A closing bracket where a value belongs, and one left open: the two ways a value is asked
    for, each naming the character it gave up at."""
    with pytest.raises(
        FormulaError, match=r"a number, a parameter, a name or '\(' was expected at character 0"
    ):
        parse(")", {})
    with pytest.raises(
        FormulaError, match=r"a '\)' was expected at character 2, where there is the end"
    ):
        parse("(x", {})


def test_a_parameter_is_a_number_in_brackets_or_the_name_the_formula_was_given():
    """``[0]`` and ``[1]`` are the parameters by number; ``[mean]`` is the same parameter by the
    name ``Function`` was handed, resolved to its index before the tree is built."""
    product = "Param(index=0), Var(index=0)"
    assert shape(parse("[0]*x + [1]", {})) == (
        f"Fused({product}, Param(index=1))"
        if CONTRACTS  # the processor rounds the product and the sum at once
        else f"Binary(op='+', Binary(op='*', {product}), Param(index=1))"
    )
    assert Function("f", "[0]*x + [1]", range=(0, 1), parameters=[2.0, 3.0])(0.5) == 4.0
    named = Function("f", "[mean]*x", range=(0, 1), parameters=[2.0], parameter_names=["mean"])
    assert named.parameter_names == ("mean",)
    assert named(0.5) == 1.0


def test_a_physical_constant_is_refused_because_root_has_changed_their_values():
    """``g``, ``h``, ``k``, ``sigma`` and ``r`` are TFormula's physical constants, and what ROOT
    means by them has changed between releases; the refusal asks for the number instead."""
    with pytest.raises(
        UnsupportedFeatureError, match=r"'g' in 'g\*x' is one of TFormula's physical constants"
    ):
        Function("f", "g*x")


def test_t_is_refused_because_there_is_no_fourth_variable_to_hold_it():
    """``t`` is a variable of ROOT's older formulas, and this kit has no ``TF4`` for it."""
    with pytest.raises(UnsupportedFeatureError, match="there is no TF4 to hold it"):
        Function("f", "t")


def test_a_name_that_is_no_variable_constant_or_function_says_so():
    """``foo`` is a name the language has never heard of, which is a different refusal from a
    character it cannot read at all."""
    with pytest.raises(
        FormulaError, match=r"'foo' in 'foo' is not a variable, a constant or a function"
    ):
        Function("f", "foo")


def test_a_coordinate_in_brackets_is_x_y_or_z_and_a_fourth_is_refused():
    """``x[0]``, ``x[1]`` and ``x[2]`` are ``x``, ``y`` and ``z``, which the normaliser rewrites
    before the grammar sees them - the function reads the coordinate asked for. ``x[3]`` it leaves
    alone, for the grammar to refuse in the same words."""
    for text, dimensions in (("x[0]", 1), ("x[1]", 2), ("x[2]", 3)):
        made = Function("f", text, range=(0, 1))
        assert made.dimensions == dimensions
        assert made(*((0.5, 0.25, 0.125)[:dimensions])) == (0.5, 0.25, 0.125)[dimensions - 1]
    with pytest.raises(FormulaError, match=r"x\[3\] in 'x\[3\]' is not a variable"):
        Function("f", "x[3]")


def test_a_constant_written_as_a_call_with_no_arguments_is_still_the_constant():
    """``pi()`` is how older formulas write the constant, so a call may take no argument at all and
    still be a number."""
    assert shape(parse("pi()", {})) == f"Const(value={math.pi!r})"
    assert shape(parse("e()", {})) == f"Const(value={math.e!r})"


def test_a_call_is_refused_when_it_is_given_the_wrong_number_of_arguments():
    """A call of one arity names the number it takes - in ROOT's own words, ``1 arguments`` - while
    ``TMath::Gaus`` takes one to four and names the range; both count what the text gave."""
    with pytest.raises(
        FormulaError, match=r"TMath::Sq takes 1 arguments, and 'TMath::Sq\(1,2\)' gives it 2"
    ):
        parse("TMath::Sq(1,2)", {})
    with pytest.raises(
        FormulaError,
        match=r"TMath::Gaus takes 1 to 4 arguments, and 'TMath::Gaus\(1,2,3,4,5\)' gives it 5",
    ):
        parse("TMath::Gaus(1,2,3,4,5)", {})
    assert (
        shape(parse("TMath::Gaus(1)", {})) == "Apply(name='TMath::Gaus', Const(value=1.0))"
    )


def test_a_power_of_the_digit_two_is_roots_square():
    """``TFormula::HandleExponentiation`` replaces a literal ``2`` with ``TMath::Sq``, and the
    grammar does the same before any node is built - while ``x^y`` stays a power."""
    assert shape(parse("x^2", {})) == "Apply(name='TMath::Sq', Var(index=0))"
    assert shape(parse("x^y", {})) == "Binary(op='^', Var(index=0), Var(index=1))"


def test_the_tree_of_a_conditional_a_unary_and_a_call_is_the_one_written():
    """The other node kinds, so that a rewrite which changed a tree's shape would be caught:
    ``?:``, a unary minus and a call of two arguments."""
    assert shape(parse("x ? 1 : 2", {})) == (
        "Cond(Var(index=0), Const(value=1.0), Const(value=2.0))"
    )
    assert shape(parse("-x", {})) == "Unary(op='-', Var(index=0))"
    assert (
        shape(parse("TMath::Gaus(x, 0)", {}))
        == "Apply(name='TMath::Gaus', Var(index=0), Const(value=0.0))"
    )


def test_a_parenthesised_value_is_the_value_it_holds():
    """A bracket's only effect is the grouping, so ``(x)`` is ``x`` and the sum inside it adds up
    before the multiplication outside does."""
    assert shape(parse("(x)", {})) == "Var(index=0)"
    assert shape(parse("(x+1)*2", {})) == (
        "Binary(op='*', Binary(op='+', Var(index=0), Const(value=1.0)), Const(value=2.0))"
    )


def test_a_parameter_name_the_formula_does_not_carry_is_refused_with_the_names_it_has():
    """``[nope]`` where the parameters are named ``mean``: the refusal lists what it does have, and
    says ``none by name`` when the formula has no names at all."""
    with pytest.raises(
        FormulaError,
        match=r"\[nope\] in '\[nope\]\*x' is not a parameter of this formula; it has \[mean\]",
    ):
        parse("[nope]*x", {"mean": 0})
    with pytest.raises(FormulaError, match="it has none by name"):
        parse("[nope]*x", {})


def test_a_constant_is_a_word_with_no_brackets_around_it_as_well():
    """``pi`` alone is the constant, and so is ``ln10``; only a constant *called* is the older
    spelling."""
    assert parse("pi", {}).value == math.pi
    assert parse("ln10", {}).value == math.log(10.0)


def test_a_bracket_past_the_third_coordinate_is_refused_by_the_grammar_too():
    """``Function`` refuses ``x[3]`` in the normaliser's words before the grammar runs, and the
    grammar refuses the same text in the same words, so a reader who reached it another way is
    told the same thing."""
    with pytest.raises(FormulaError, match=r"x\[3\] in 'x\[3\]' is not a variable"):
        parse("x[3]", {})


def test_a_call_of_a_name_no_library_here_holds_is_refused_naming_what_it_knows():
    """``nope`` is a name and a name followed by brackets is a call, so the refusal is about the
    function - and it says which three libraries are searched."""
    with pytest.raises(
        FormulaError, match=r"'nope' in 'nope\(1\)' is not a function TFormula knows here"
    ):
        parse("nope(1)", {})
