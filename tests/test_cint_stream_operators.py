"""A macro's own ``ostream &operator<<(ostream &, const T &)``: what ``cout << t`` writes."""

from __future__ import annotations

import pytest

from cintfake import fake
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import cout, stream_formatter


def output(capsys: pytest.CaptureFixture[str], source: str) -> str:
    run_source(source, "t.C", root=fake())
    return capsys.readouterr().out


def test_an_enums_writer_is_called_where_the_type_says_it_is_that_enum(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    enum class EMode { kNaive, kInformed };
    std::ostream &operator<<(std::ostream &os, const EMode &e) {
      switch (e) { case EMode::kNaive: os << "naive"; break; default: os << "informed"; }
      return os;
    }
    void show(EMode m) { std::cout << "mode " << m << "!" << std::endl; }
    void t() { show(EMode::kNaive); show(EMode::kInformed); }
    """
    assert "def ostream_EMode(os, e):" in translate(source, "t.C")
    assert output(capsys, source) == "mode naive!\nmode informed!\n"


def test_a_classs_writer_is_called_even_where_the_type_is_not_known(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    struct Task { unsigned long id = 7; };
    ostream &operator<<(ostream &s, const Task &t) { s << "task " << t.id; return s; }
    void t() { Task one; cout << one << endl; }
    """
    assert "stream_formatter(Task, ostream_Task)" in translate(source, "t.C")
    assert output(capsys, source) == "task 7\n"
    namespace = run_source(source, "t.C", root=fake(), call=False)
    cout << namespace["Task"]() << "\n"
    assert capsys.readouterr().out == "task 7\n"


def test_a_writer_of_a_pointer_or_another_operator_is_a_function_of_its_own(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    struct T { int n = 4; };
    ostream &operator<<(ostream &o, T *t) { o << "T at " << t->n; return o; }
    int operator<<(int a, const T &t) { return a + t.n; }
    void t() { T one; cout << &one << " " << (3 << one) << " " << (3 << 1) << endl; }
    """
    text = translate(source, "t.C")
    assert "def operator_lshift__1(o, t):" in text
    assert "def operator_lshift__2(a, t):" in text
    assert output(capsys, source) == "T at 4 7 6\n"


def test_a_free_prefix_increment_can_be_called_as_an_expression() -> None:
    original = "struct T {}; T &operator++(T &t) { return t; }"
    assert "def operator_preinc(t):" in translate(original, "t.C")


def test_a_free_postfix_increment_with_a_non_integer_dummy_is_refused() -> None:
    from xrdroot.pycint import Refusal

    with pytest.raises(Refusal, match="the operator \\+\\+ defined outside a class"):
        translate("struct T {}; T &operator++(T &t, double) { return t; }", "t.C")


def test_a_free_pointer_to_member_operator_is_refused() -> None:
    from xrdroot.pycint import Refusal

    with pytest.raises(Refusal, match="the operator ->\\* defined outside a class"):
        translate("struct T {}; int operator->*(const T &t, int n) { return n; }", "t.C")


def test_an_increment_defined_outside_a_class_changes_the_object_before_or_after(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = r"""
    struct T { int n = 0; };
    T &operator++(T &t) { ++t.n; return t; }
    T operator++(T &t, int) { T was = t; ++t.n; return was; }
    void t() { T a; T after = a++; T before = ++a; printf("%d %d %d\n", a.n, after.n, before.n); }
    """
    assert output(capsys, source) == "2 0 2\n"


def test_the_runtime_writer_is_found_through_the_class_a_value_derives_from(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class Base:
        pass

    class Derived(Base):
        pass

    stream_formatter(Base, lambda os, value: os << "a base")
    cout << Derived() << "\n"
    assert capsys.readouterr().out == "a base\n"


def test_this_streamed_is_the_address_of_an_object_with_no_operator_of_its_own(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``cout << this``: a class with no ``operator<<`` cannot be streamed by value, so what
    reaches the stream is a pointer, which C++ writes as its address."""
    source = """
    class Hits { public: Hits() { std::cout << "ctor Hits " << this << std::endl; } };
    void t() { Hits h; }
    """
    printed = output(capsys, source + "\nvoid run() { t(); }")
    assert printed.startswith("ctor Hits 0x") and "object at" not in printed
