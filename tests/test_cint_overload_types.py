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


def test_a_class_keeps_every_constructor_it_declares_including_a_defaulted_one() -> None:
    """A macro's class may declare a constructor ``= default`` beside one with a body.

    ``vo001_AdoptOrOwnMemory.C``'s ``UponCopyPrinter`` has three - defaulted, a
    defaulted move, and a copy constructor that prints. C++ writes the defaulted
    one itself, so a class that also declares one with a body keeps both: the
    no-argument construction runs the members' initialisation and nothing else,
    and one argument runs the copy constructor. Emitting only the copy one made
    ``UponCopyPrinter()`` raise, and the tutorial with it.
    """
    text = translate(
        """
        class Loud {
        public:
           Loud() = default;
           Loud(Loud &&) = default;
           Loud(const Loud &) { std::cout << "copied" << std::endl; }
        };
        """,
        "t.C",
    )
    assert "Overloaded('__init__'" in text
    # The defaulted no-argument constructor is a candidate; the defaulted move
    # constructor is not - it has a written constructor's arity.
    assert "def __init____1(self):" in text
    assert text.count("def __init____") == 2
