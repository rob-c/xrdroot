"""The C++ the translator refuses by name, and the corners of the grammar it still reads."""

from __future__ import annotations

import pytest

from xrdroot.pycint import Refusal, translate


def body(source: str) -> str:
    text = translate("void t() {\n" + source + "\n}\n", "t.C")
    compile(text, "t.C", "exec")
    return text


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ("int *m = new int[3][4];", "m = array('int', (3, 4))"),
        ("int a = 1; ROOT::Internal::AtomicInc(&a);", "ROOT.Internal.AtomicInc(a)"),
        ('TH1F *h = new TH1F{"h"};', "h = heap_object(ROOT.TH1F('h'))"),
        ('::printf("x"); double r = ::gRandom->Rndm();', "r = ROOT.gRandom.Rndm()"),
        ("int v = obj.operator()(1);", "ROOT.obj.__call__(1)"),
        ("auto s = X::operator+(a, b);", "ROOT.X.__add__(ROOT.a, ROOT.b)"),
        ("int q = a < TH1F > +1;", "q = int((ROOT.a < ROOT.TH1F) > +1)"),
        ("double y = (TString) - x;", "y = ROOT.TString - ROOT.x"),
        ("auto z = (MyType) w;", "z = ROOT.w"),
        ("if (x = f(); x > 0) {}", "ROOT.x = ROOT.f()"),
        ("struct Foo *p = nullptr;", "p = None"),
        ("if (pass) pass = 0;", "if getattr(ROOT, 'pass'):\n        setattr(ROOT, 'pass', 0)"),
    ],
)
def test_the_corners_of_the_grammar_are_read(source: str, fragment: str) -> None:
    text = translate("void t() {\n" + source + "\n}\n", "t.C")
    assert fragment in text


@pytest.mark.parametrize(
    ("source", "why"),
    [
        ("goto end; end: ;", "a goto forward to a label, or across a loop's edge"),
        ("auto a = alignof(TNone);", "alignof of a type whose size this translator does not know"),
        ("bool b = noexcept(f());", "noexcept is not something"),
        ("Point p = {.x = 1};", r"a designated initialiser, \.name = value"),
        ("int x = );", "an expression was expected"),
        ("unknown x y;", "';' was expected"),
        ("switch (x) case 1: break;", "a switch whose body is not a block"),
        ("switch (x) { case 1 ... 3: break; }", "a case range"),
        ('asm("nop");', "inline assembly"),
        ("struct { int a; };", "an unnamed struct, which has no name"),
        ("int x = 10_km;", "10_km is a user-defined literal"),
        (
            'std::string s = "ab"; std::replace(s.begin() + 1, s.end(), \'a\', \'b\');',
            "a range of a std::string that is not the whole of it",
        ),
        ('std::string s; std::replace(s.begin(), s.end(), 1);', r"std::replace with 3 arguments"),
        ('int v[2] = {1, 2}; std::iota(v, v + 1);', r"std::iota with 2 arguments"),
        (
            'int v[2] = {1, 2}; std::generate(v, v + 1, f, g);',
            r"std::generate with 4 arguments",
        ),
        ("double a[2]; auto n = std::size(a, a + 1);", r"std::size with 2 arguments"),
        (
            "double a[2], b[2]; auto e = std::equal(a, a + 1);",
            r"std::equal with 2 arguments",
        ),
        ("std::string s; s.erase(1, 2, 3);", r"std::string::erase\(\) over a range of iterators"),
        (
            "std::string s; s.insert(1, 2, 3);",
            r"std::string::insert\(\) over a range of iterators",
        ),
        (
            'std::string s; s.replace(1, 2, "x", "y");',
            r"std::string::replace\(\) over a range of iterators",
        ),
        ('std::string s; s.assign(1, 2, 3);', r"std::string::assign\(\) with 3 arguments"),
    ],
)
def test_constructs_with_no_python_are_refused_by_name_at_their_line(source: str, why: str) -> None:
    with pytest.raises(Refusal, match=why) as refused:
        body(source)
    assert refused.value.where is not None and refused.value.where.line == 2


def test_placement_new_constructs_into_its_buffer() -> None:
    assert "construct_into(buf, ROOT.TH1F())" in body("char buf[8]; TH1F *h = new (buf) TH1F();")


@pytest.mark.parametrize(
    ("source", "why"),
    [
        ("template <template <typename> int C> void f() {}",
         "a template template parameter that names a value"),
        ("struct A { int bits : 3; };", "the bit-field bits"),
        (
            "struct V { int x; };\nV operator&&(V a, V b) { return a; }",
            "the operator && defined outside a class",
        ),
        ("int main() { return 0; } }", "C\\+\\+ this translator cannot read"),
    ],
)
def test_declarations_with_no_python_are_refused_by_name(source: str, why: str) -> None:
    with pytest.raises(Refusal, match=why):
        translate(source, "t.C")


@pytest.mark.parametrize(
    "source",
    [
        "void t() { typedef enum { kA } E; }",
        "void t() { int n = sizeof...(args); }",
        "struct A { void *operator new(size_t n); };",
        "template <typename... Args> void f(Args... args) {}",
        "auto f = [](auto... xs) { return 0; };",
        "int f() try { return 1; } catch (...) { return 0; }",
        "template void f<int>(int);\nstruct B { B operator,(B o) { return *this; } };",
    ],
)
def test_newly_supported_cpp_constructs_translate_cleanly(source: str) -> None:
    text = translate(source, "t.C")
    compile(text, "t.C", "exec")
