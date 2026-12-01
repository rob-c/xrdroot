"""What the language, the layouts and the seams a host fills in are held to.

The expression engine is checked the way any compiler is: the text is cut into
the words it should be, a name nothing has is refused at compile time rather
than at evaluation, an expression made ``n`` rows at a time gives what the same
expression gives row by row, and the implicit loop pairs a collection's elements
the way the language documents. The seams are checked too, because they are the
contract with a host: a refusal becomes the host's type, a registered name is
callable, and a conversion the host installed is what ``to_awkward`` reaches.
"""

from __future__ import annotations

from types import MappingProxyType

import numpy as np
import pytest

import pyformula
from pyformula import FormulaError, Jagged, Unsupported, functions, jagged
from pyformula.errors import use_refusal


def test_the_text_is_cut_into_the_words_a_cxx_compiler_makes():
    words = [(t.kind, t.text) for t in pyformula.tokenize("a.TMath::Sin(2)**2 >= 3.5f")]
    assert words[:4] == [
        ("name", "a.TMath::Sin"),
        ("op", "("),
        ("number", "2"),
        ("op", ")"),
    ]
    assert ("op", "^") in words  # ``**`` is the language's other spelling of a power


def test_a_name_nothing_has_is_refused_when_the_expression_is_compiled():
    with pytest.raises(FormulaError, match="is not a branch"):
        pyformula.compile_formula("sqrt(px + pz)", ["px", "py"])


def test_the_branches_an_expression_reads_are_known_before_it_is_evaluated():
    f = pyformula.compile_formula("sqrt(px*px + py*py)", ["px", "py"])
    assert f.branches == ("px", "py")
    assert f.evaluate({"px": [3.0, 5.0], "py": [4.0, 12.0]}).tolist() == [5.0, 13.0]


def test_an_expression_over_one_row_gives_the_value_of_that_row():
    f = pyformula.compile_formula("2 * x + 1", ["x"])
    assert f.evaluate({"x": [1.0, 2.0, 3.0]}).tolist() == [3.0, 5.0, 7.0]
    assert f.evaluate({"x": np.array([4.0])}).tolist() == [9.0]


@pytest.mark.parametrize("text", ["3/2", "double(3)/2", "(3)/2"])
def test_a_division_is_the_doubles_it_looks_like(text):
    assert pyformula.compile_formula(text, []).evaluate({}, rows=1) == pytest.approx(1.5)


def test_the_implicit_loop_pairs_elements_and_repeats_a_scalar_along_them():
    f = pyformula.compile_formula("pt + met", {"pt": 1, "met": 0})
    drawn = f.evaluate({"pt": [[1.0, 2.0], [3.0]], "met": [10.0, 20.0]})
    assert drawn.tolist() == [[11.0, 12.0], [23.0]]


def test_a_reducer_gives_one_value_per_row():
    f = pyformula.compile_formula("Sum$(pt > 30)", {"pt": 1})
    assert f.evaluate({"pt": [[10.0, 40.0, 50.0], [5.0]]}).tolist() == [2.0, 0.0]


def test_an_index_past_the_end_of_a_row_is_left_out_not_invented():
    f = pyformula.compile_formula("m[1]", {"m": 2})
    _, valid = f.evaluate_masked({"m": [[1.0, 2.0], [3.0]]})
    assert valid.tolist() == [True, False]


def test_a_cast_is_the_cxx_type_conversion():
    f = pyformula.compile_formula("(int)2.9 + int(2.9)", [])
    assert f.evaluate({}, rows=1) == 4.0


def test_the_jagged_rows_keep_their_offsets_through_a_take():
    rows = Jagged([1.0, 2.0, 3.0, 4.0], [0, 2, 2, 4])
    taken = rows.take([2, 0])
    assert taken.tolist() == [[3.0, 4.0], [1.0, 2.0]]


def test_a_registered_name_is_callable_in_an_expression():
    functions.register({"twice": functions.Function(1, 1, lambda x: x * 2)})
    try:
        assert pyformula.compile_formula("twice(x)", ["x"]).evaluate({"x": [2.0]}) == [4.0]
    finally:
        del functions.FUNCTIONS["twice"]


def test_a_missing_conversion_says_to_install_the_package_that_has_it():
    with pytest.raises(Unsupported, match="No awkwardish converter is installed"):
        jagged._converted("awkwardish", Jagged([1.0], [0, 1]))


def test_a_conversion_the_host_installed_is_the_one_to_awkward_reaches():
    jagged.convert_with("awkward", lambda rows: rows.tolist())
    try:
        assert Jagged([1.0, 2.0], [0, 1, 2]).to_awkward() == [[1.0], [2.0]]
    finally:
        del jagged.CONVERTERS["awkward"]


def test_a_host_can_turn_the_engine_s_refusals_into_its_own_type():
    class Mine(Unsupported):
        pass

    use_refusal(Mine)
    try:
        with pytest.raises(Mine):
            pyformula.compile_formula("@x + 1", ["x"])
    finally:
        use_refusal(Unsupported)


def test_a_refusal_type_that_is_not_a_refusal_is_refused():
    with pytest.raises(TypeError, match="is not an Unsupported"):
        use_refusal(ValueError)


def test_a_whole_object_answers_for_the_members_an_expression_names():
    class Held:
        dims = MappingProxyType({"fN": 0})

        def member(self, parts):
            return "fN" if list(parts) == ["GetN"] else None

        def owner(self, parts):
            return "event" if list(parts) == ["event"] else None

        def tested(self, parts):
            return None

    names = pyformula.Names(["fN"], Held())
    assert names.member(["GetN"]) == "fN" and names.holds(["event"]) == "event"
