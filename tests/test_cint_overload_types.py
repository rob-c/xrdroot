"""An overload set's declared types: what the emitter spells, and what a call is ranked by."""

from __future__ import annotations

import pytest

from xrdroot.pycint import translate


def overload_set(source: str) -> str:
    """The ``Overloaded(...)`` line the emitter writes for a program's overload set."""
    found = [line for line in translate(source, "t.C").splitlines() if "Overloaded('f'" in line]
    assert len(found) == 1, found
    return found[0].strip()


def test_a_template_argument_that_is_a_value_is_the_number_not_the_node_it_was_read_as() -> None:
    """``std::array<double,3>`` is one type with one *value* argument, and C++ allows that -
    so the declared type says ``array<double,3>`` and not the parser's own node for the 3."""
    line = overload_set(
        """
        void f(std::array<double, 3> &a) { a[0] = 2.0; }
        void f(std::vector<int> &v) { v.push_back(1); }
        """
    )

    assert "('array<double,3>',)" in line
    assert "('vector<int>',)" in line


def test_a_declared_type_is_spelled_without_std_and_without_spaces() -> None:
    """The container classes name themselves ``vector<Values>``, so the emitter's spelling
    has to be the same text or no value could ever equal its own parameter."""
    line = overload_set(
        """
        class Thing { public: int a; };
        void f(const std::map<std::string, Thing> &m) { (void)m; }
        void f(const Thing &t) { (void)t; }
        """
    )

    assert "('map<string,Thing>',)" in line
    assert "('Thing',)" in line


def test_a_method_s_own_overload_set_counts_self_and_declares_nothing_for_it() -> None:
    line = overload_set(
        """
        class Holder {
        public:
           int a;
           void f(int one) { a = one; }
           void f(const Holder &other) { a = other.a; }
        };
        """
    )

    assert ", 2, 2, (None, INTEGRAL), (None, None))" in line
    assert ", 2, 2, (None, AN_OBJECT), (None, 'Holder'))" in line


def test_a_spare_bare_trailing_parameter_is_no_part_of_a_declared_shape() -> None:
    """The runtime dispatcher matches a declared pattern's shape with its spare trailing
    parameters excepted: a real ``std::vector<T>`` is ``std::vector<T, std::allocator<T>>``,
    and a pattern that spells the allocator as a parameter of its own meets an argument
    one slot short - this kit's containers being built with one argument.  A parameter
    written out is a slot the argument must carry: only a bare name can be spare."""
    from xrdroot.cppstd.objects import _same_shape

    assert _same_shape("vector<pair<int,double>>", "vector<T,ALLOCATOR>")
    assert _same_shape("map<int,double>", "map<T,U>")
    assert not _same_shape("vector<int>", "vector<T,std::allocator<T>>")
    assert not _same_shape("map<int,double>", "vector<T,ALLOCATOR>")


def test_a_root_object_names_itself_by_the_class_it_answers() -> None:
    """A library object knows its own class - every ROOT object's ``ClassName()`` - and the
    dispatcher's exact rank reads it, so a ``TH1F`` specialisation of an overload set is
    reachable for a ``TH1F`` argument the translation could not type at its own call."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.objects import cpp_name_of

    assert cpp_name_of(ROOT.TH1F("h", "t", 10, 0.0, 1.0)) == "TH1F"


def test_the_more_specialized_of_two_templates_that_share_a_shape_is_called(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A call inside a template's own body cannot name its argument's type, so the runtime
    dispatcher ranks it, as C++'s partial ordering does: ``unordered_set<T>`` and
    ``unordered_set<vector<T>>`` both take a set of vectors, and the call goes to the one
    that pins the vector - while a set of integers, whose deduction the vector pattern
    refuses, goes to the bare one.  The real containers, for their names are what the
    dispatcher compares."""
    from xrdroot.pycint.execute import run_source

    run_source(
        """
        #include <unordered_set>
        #include <vector>
        template<class T> int which(const std::unordered_set<T>&) { return 1; }
        template<class T> int which(const std::unordered_set<std::vector<T>>&) { return 2; }
        template<class T> void report(const T& a) { printf("%d\\n", which(a)); }
        void t() {
           std::unordered_set<std::vector<int>> nested;
           report(nested);
           std::unordered_set<int> plain;
           report(plain);
        }
        """,
        "t.C",
    )
    assert capsys.readouterr().out == "2\n1\n"
