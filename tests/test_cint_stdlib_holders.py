"""``std::optional`` and ``std::variant`` assignments store in place, as C++ does."""

from __future__ import annotations

from xrdroot.pycint.execute import run_source


def test_an_optional_assignment_stores_the_value_in_place(capsys) -> None:
    """``o = 9`` writes into the one optional every read of the name goes on using, and
    ``*o`` converts to the number it holds - which is what the declared type's read is."""
    source = r"""
    #include <optional>
    #include <iostream>
    void p() {
       std::optional<int> o = 7;
       std::cout << *o << std::endl;
       o = 9;
       std::cout << *o << std::endl;
    }
    """
    run_source(source, "p.C")
    assert capsys.readouterr().out == "7\n9\n"


def test_a_variant_assignment_stores_the_alternative(capsys) -> None:
    """``v = 2.5`` switches the variant to its double alternative in place, and
    ``std::get`` reads the one it holds."""
    source = r"""
    #include <variant>
    #include <iostream>
    void p() {
       std::variant<int, double> v = 2;
       std::cout << std::get<int>(v) << std::endl;
       v = 2.5;
       std::cout << std::get<double>(v) << std::endl;
    }
    """
    run_source(source, "p.C")
    assert capsys.readouterr().out == "2\n2.5\n"


def test_the_regex_iterators_walk_the_text_they_are_given(capsys) -> None:
    """``std::sregex_iterator(text.begin(), text.end(), re)`` - and the template-spelled
    ``std::regex_iterator<std::string::iterator>`` - are given the text and its two ends,
    which is the rewrite the range algorithms get, and each step is one match."""
    for declared in ("std::sregex_iterator",
                     "std::regex_iterator<std::string::iterator>"):
        source = f"""
        #include <regex>
        #include <string>
        #include <iostream>
        void p() {{
           std::string text("a1b2c3");
           std::regex re("\\\\w\\\\d");
           int n = 0;
           for ({declared} it(text.begin(), text.end(), re); it != {declared}(); ++it)
               ++n;
           std::cout << n << std::endl;
        }}
        """
        run_source(source, "p.C")
        assert capsys.readouterr().out == "3\n"
