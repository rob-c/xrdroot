"""The holders store in place, and valarray answers its element-wise arithmetic."""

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


def test_a_valarray_answers_element_wise_arithmetic_and_apply(capsys) -> None:
    """``std::valarray<int>`` holds its values, adds and multiplies element-wise with
    another array or one value, and ``apply`` answers a new array."""
    source = r"""
    #include <valarray>
    #include <cstdio>
    void p() {
       std::valarray<int> a{1, 2, 3};
       std::valarray<int> b{4, 5, 6};
       std::valarray<int> c = a + b;
       std::valarray<int> d = a * b;
       std::valarray<int> w = a.apply([](int x) { return x * x; });
       std::valarray<double> z(4);
       printf("%d %d %d %d %d %d %g %d\n", c[0], c[2], d[0], d[2], w[1],
              (int)a.sum(), z[3], (int)b.size());
    }
    """
    run_source(source, "p.C")
    assert capsys.readouterr().out == "5 9 4 18 4 6 0 3\n"


def test_a_stored_forward_as_tuple_writes_back_through_std_get(capsys) -> None:
    """``auto t = std::forward_as_tuple(x, d); std::get<0>(t) = 9;`` writes into the
    names the tuple was made of - the reference tuple C++ keeps."""
    source = r"""
    #include <tuple>
    #include <cstdio>
    void p() {
       int x = 5;
       double d = 2.5;
       auto t = std::forward_as_tuple(x, d);
       std::get<0>(t) = 9;
       printf("%d %g %g\n", x, std::get<1>(t), d);
    }
    """
    run_source(source, "p.C")
    assert capsys.readouterr().out == "9 2.5 2.5\n"
