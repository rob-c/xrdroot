"""Declared variables: what each starts as, and the declarations refused by name."""

from __future__ import annotations

import pytest

from cintfake import fake
from xrdroot.pycint import Refusal, translate
from xrdroot.pycint.execute import run_source


def body(source: str) -> str:
    text = translate("void t() {\n" + source + "\n}\n", "t.C")
    compile(text, "t.C", "exec")
    return text


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ('std::string name = "n"; auto *s = name;', "s = name"),
        ("int &r = unknown; r = 2;", "ROOT.unknown = 2"),
        ("std::vector<double> v; double &e = v[f()];", "e = v[ROOT.f()]"),
        ("std::function<double(double)> f;", "f = None"),
        ("std::string s{};", "s = ''"),
        ("std::vector<int> v{1, 2};", "v = ROOT.std.vector['int']([1, 2])"),
        ("std::string s(3, 'x');", "s = chr(ord('x')) * 3"),
        ("int x = {}; double d = {2};", "x = 0"),
        ("double d = {2};", "d = 2.0"),
        ("std::vector<int> v = {1, 2};", "v = ROOT.std.vector['int']([1, 2])"),
        # MakeProject writes its header with `using namespace std`, so the hashed multi-
        # containers and the forward list reach the translator unqualified; they are as much
        # the standard's as `vector` is (roottest's ntuple/makeproject/ttree says so).
        (
            'unordered_multimap<string, vector<float>> m = {{"one", {1, 2}}};',
            "m = ROOT.std.unordered_multimap['std::string', 'std::vector<float>']"
            "([['one', [1, 2]]])",
        ),
        (
            "unordered_multiset<int> s = {1, 2, 2};",
            "s = ROOT.std.unordered_multiset['int']([1, 2, 2])",
        ),
        ("forward_list<double> f = {1.5, 2.5};", "f = ROOT.std.forward_list['double']([1.5, 2.5])"),
        ("bitset<16> b = 0xfa2;", "b = ROOT.std.bitset[16](4002)"),
        ("ROOT::RVecF v{1., 2.};", "v = ROOT.RVecF([1.0, 2.0])"),
        ("RVecD v = {1., 2.};", "v = ROOT.RVecD([1.0, 2.0])"),
        ("TLorentzVector v[2];", "v = array('TLorentzVector', 2, make=ROOT.TLorentzVector)"),
        (
            'char names[2][8] = {"a", "b"}; char more[3][4];',
            "names = char_array((2, 8), ['a', 'b'])",
        ),
        ("char more[3][4];", "more = char_array((3, 4))"),
        ('char s[] = "abc"; int n = sizeof(s);', "s = c_text('abc', 4)"),
        ("double a[3]; void *p = &a;", "a = array('double', 3)"),
        ("Point p = {1, 2};", "p = ROOT.Point(1, 2)"),
    ],
)
def test_a_declaration_starts_its_variable_as_cpp_does(source: str, fragment: str) -> None:
    assert fragment in body(source)


@pytest.mark.parametrize(
    ("source", "why"),
    [
        ("auto [a, b];", "a structured binding with nothing to unpack"),
        ("auto x;", "auto x with nothing to take its type from"),
        ("int a[];", r"the array a\[\] with no size to give it"),
        ("char c = 'x'; char s[4] = {c, 'b'};", "the character array s initialised one char"),
    ],
)
def test_declarations_with_no_python_that_does_the_same_are_refused(source: str, why: str) -> None:
    with pytest.raises(Refusal, match=why):
        body(source)


def test_a_template_parameter_type_cannot_be_built_from_nothing() -> None:
    text = translate("template <typename T> T zero() { T x; return x; }", "t.C")
    assert "uninstantiated('the function template zero', " in text
    assert "a variable of the template parameter type T" in text


def test_a_static_local_keeps_its_value_between_calls(capsys: pytest.CaptureFixture[str]) -> None:
    source = """
    int next() { static int n = 10; return n++; }
    void t() { next(); next(); printf("%d\\n", next()); }
    """
    run_source(source, "t.C", root=fake())
    assert capsys.readouterr().out == "12\n"
