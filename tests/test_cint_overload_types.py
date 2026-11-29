"""An overload set's declared types: what the emitter spells, and what a call is ranked by."""

from __future__ import annotations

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
