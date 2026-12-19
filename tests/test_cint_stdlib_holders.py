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



def test_the_string_overloads_and_std_ref_and_conditional_t(capsys) -> None:
    """The closing rows: ``append(n, c)``, the iterator erase, ``insert(at, n, c)``,
    ``compare(at, n, t)``, ``std::ref``'s write-back, and the type the constant
    condition declares - each against the pycint translation."""
    source = r"""
    #include <string>
    #include <functional>
    #include <type_traits>
    #include <cstdio>
    void bump(int& x) { x += 1; }
    void p() {
       std::string s("ab");
       s.append(3, 'x');
       printf("%s %d\n", s.c_str(), (int)s.size());
       std::string t("abcd");
       std::string::iterator it = t.begin();
       t.erase(it);
       printf("%s\n", t.c_str());
       std::string u("ad");
       u.insert(1, 2, 'b');
       printf("%s\n", u.c_str());
       std::string v("hello");
       printf("%d\n", v.compare(1, 2, "el") == 0);
       int a = 1;
       bump(std::ref(a));
       printf("%d\n", a);
       std::conditional_t<true, int, double> x = 5;
       printf("%d\n", x);
    }
    """
    run_source(source, "p.C")
    assert capsys.readouterr().out == "abxxx 5\nbcd\nabbd\n1\n2\n5\n"


def test_type_index_keys_a_map_and_the_valarray_slices(capsys) -> None:
    """``std::type_index`` in a map, and the slices selecting and assigning - read out
    into a new valarray and written through."""
    source = r"""
    #include <typeindex>
    #include <map>
    #include <typeinfo>
    #include <valarray>
    #include <cstdio>
    void p() {
       std::map<std::type_index, int> m;
       m[std::type_index(typeid(int))] = 7;
       printf("%d\n", m[std::type_index(typeid(int))]);
       std::valarray<int> v{0, 1, 2, 3, 4, 5, 6, 7, 8};
       std::valarray<int> even = v[std::slice(0, 3, 2)];
       printf("%d %d %d\n", even[0], even[1], even[2]);
       v[std::slice(0, 3, 2)] = 9;
       printf("%d %d %d\n", v[0], v[2], v[4]);
    }
    """
    run_source(source, "p.C")
    assert capsys.readouterr().out == "7\n0 2 4\n9 9 9\n"
