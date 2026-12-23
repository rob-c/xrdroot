"""Function templates with value parameters: ``template <unsigned N>``, given or deduced."""

from __future__ import annotations

import pytest

from cintfake import fake
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source


def output(capsys: pytest.CaptureFixture[str], source: str) -> str:
    run_source(source, "t.C", root=fake())
    return capsys.readouterr().out


def test_a_value_parameter_is_a_keyword_the_explicit_template_argument_gives(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    template <typename T, int N> T times(T x) { return N * x; }
    void t() { printf("%d %g\\n", times<int, 3>(2), times<double, 2>(1.25)); }
    """
    assert "def times(x, *, N=None):" in translate(source, "t.C")
    assert "times__int_3(2)" in translate(source, "t.C")
    assert "def times__int_3(x):\n    return 3 * x" in translate(source, "t.C")
    assert output(capsys, source) == "6 2.5\n"


def test_a_template_parameter_stands_for_the_class_template_the_call_gives(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``template <template <class T> class Cont>`` gives ``Cont`` a template and not a type, so
    ``Cont<double>`` in the body is that template written with ``double`` - ROOT's own
    ``roottest/root/io/cpp11Containers/commonUtils.h`` writes exactly this and passes
    ``std::forward_list``, ``std::list`` and the rest."""
    source = """
    #include <vector>
    template <template <typename T> class Cont>
    void fill(const char* name) {
       Cont<double> c {1., 2.};
       printf("%s %d\\n", name, (int)c.size());
    }
    void t() { fill<std::vector>("vec"); }
    """
    assert "std.vector['double']" in translate(source, "t.C")
    assert output(capsys, source) == "vec 2\n"
    two = """
    #include <vector>
    #include <list>
    template <template <typename T> class Cont>
    void fill(const char* name) {
      Cont<double> c {1., 2.}; printf("%s %d\\n", name, (int)c.size());
    }
    void t() { fill<std::vector>("vec"); fill<std::list>("list"); }
    """
    translated = translate(two, "t.C")
    first, second = translated.split("def fill__std_list")
    assert "std.vector['double']" in first and "std.list['double']" in second


def test_a_defaulted_template_template_head_still_takes_the_sequences_a_call_names(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The head ROOT's own ``check`` templates use - ``template <template <typename T,
    typename V = allocator<T>> class Cont>`` - is no reason for the call to stop being a
    call: ``check<std::forward_list>("forward_list")`` instantiates the template and is
    not read as a comparison of the wrapped template with a ``<``. A sequence the
    standard spells with a leading word - ``forward_list`` - has to sit in the tables
    the parser guesses a type from, as ``list`` and ``deque`` already did, or the call's
    template argument fails to parse as a type and the whole call falls apart.
    """
    source = """
    #include <forward_list>
    #include <deque>
    template <template <typename T, typename V=allocator<T>> class Cont>
    void fill(const char* name) {
       Cont<double> c {1., 2.};
       printf("%s %d\\n", name, (int)c.size());
    }
    void t() { fill<std::forward_list>("fwd"); fill<std::deque>("deq"); }
    """
    translated = translate(source, "t.C")
    assert "def fill__std_forward_list" in translated
    assert "fill__std_forward_list('fwd')" in translated
    assert "fill < " not in translated and "(fill <" not in translated
    assert output(capsys, source) == "fwd 2\ndeq 2\n"


def test_a_template_parameter_written_as_an_expression_is_the_template_it_stands_for() -> None:
    """``C<int> make() { return C<int>(); }`` with ``C`` a template parameter: the return type and
    the expression both name the template the call gave, so the instance answers ``Box<int>``."""
    source = """
    template <class T> struct Box { int v = 1; };
    template <template <class T> class C> C<int> make() { return C<int>(); }
    void t() { Box<int> b = make<Box>(); (void)b; }
    """
    translated = translate(source, "t.C")
    instance = translated[translated.index("def make__Box") :]
    assert instance.startswith("def make__Box():\n    return Box__int()")


def test_a_template_argument_naming_a_constexpr_is_the_number_it_stands_for() -> None:
    """``constexpr int N = 5;`` then ``SMatrix<double, N, N>``: C++ folds an integral constant into
    the argument, so the matrix is named by 5 and 5 - and a plain ``int N = 5`` is no constant
    expression, so a value the translator does not work out stays the name it was written as."""
    fold = "constexpr int N = 5;\nvoid t(){ SMatrix<double, N, N> m; (void)m; }"
    const = "const int N = 5;\nvoid t(){ SMatrix<double, N, N> m; (void)m; }"
    plain = "int N = 5;\nvoid t(){ SMatrix<double, N, N> m; (void)m; }"
    assert "SMatrix['double', 5, 5]" in translate(fold, "t.C")
    assert "SMatrix['double', 5, 5]" in translate(const, "t.C")
    assert "SMatrix['double', N, N]" in translate(plain, "t.C")


def test_a_template_argument_naming_an_enumerator_is_its_number() -> None:
    """An enumerator is a constant too: one written as a number is that number, and one without is
    the one before it plus one - the first is zero."""
    written = "enum { kA = 3, kB };\nvoid t(){ SMatrix<double, kA, kB> m; (void)m; }"
    counted = "enum Color { kRed, kGreen };\nvoid t(){ SMatrix<double, kRed, kGreen> m; (void)m; }"
    assert "SMatrix['double', 3, 4]" in translate(written, "t.C")
    assert "SMatrix['double', 0, 1]" in translate(counted, "t.C")


def test_a_value_parameter_naming_a_template_argument_is_the_value_it_was_given() -> None:
    """``SMatrix<double, Rows, Cols>`` inside ``template <unsigned Rows, unsigned Cols>``: a value
    parameter is a value in its own body, so the argument is the number the call gives and not a
    name a library is asked about."""
    source = """
    template <unsigned int Rows, unsigned int Cols>
    void fill() { SMatrix<double, Rows, Cols> m; (void)m; }
    void t() { fill<3, 5>(); }
    """
    assert "SMatrix['double', 3, 5]" in translate(source, "t.C")


def test_a_value_parameter_is_deduced_from_the_size_of_an_array_passed_by_reference(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    template <unsigned N> unsigned fill(short (&out)[N]) {
      short tmp[N] = {};
      for (unsigned i = 0; i < N; ++i) tmp[i] = 10 + i;
      std::copy(tmp, tmp + N, out);
      return N;
    }
    void t() { short a[3]; unsigned n = fill(a); printf("%u %d %d\\n", n, a[0], a[2]); }
    """
    assert output(capsys, source) == "3 10 12\n"


def test_a_value_parameter_keeps_its_default_after_a_variadic_function() -> None:
    text = translate("template <int N = 4> int f(int a, ...) { return N; }", "t.C")
    assert "def f(a, *varargs, N=4):" in text
    typed = translate("template <typename T> T same(T x) { return x; } int n = same<int>(2);", "")
    assert "n = same__int(2)" in typed
    built = translate("template <typename T> struct Box { T v; }; auto b = Box<int>();", "")
    assert "b = Box__int()" in built


def test_std_copy_into_an_array_roots_method_gives_writes_it_from_its_start() -> None:
    source = "void t() { std::vector<int> r; std::copy(r.begin(), r.end(), gd.GetData()); }"
    assert "    transformed(r, 0, None, ROOT.gd.GetData(), 0, None)\n" in translate(source, "t.C")
    offset = source.replace("gd.GetData()", "gd.GetData() + n")
    assert "    transformed(r, 0, None, ROOT.gd.GetData(), ROOT.n, None)\n" in translate(offset, "")
    begun = source.replace("gd.GetData()", "v.begin() + 1 + k")
    assert "v = transformed(r, 0, None, ROOT.v, 1 + ROOT.k, None)" in translate(begun, "")
    member = source.replace("gd.GetData()", "box.items.begin()")
    assert "box.items = transformed(r, 0, None, ROOT.box.items, 0, None)" in translate(member, "")


def test_std_copy_without_a_destination_is_refused() -> None:
    from xrdroot.pycint import Refusal

    with pytest.raises(Refusal, match="std::copy without a range and a place to copy it to"):
        translate("void t() { int a[2]; std::copy(a, a + 2); }", "t.C")


def test_a_static_member_of_a_class_template_is_reached_through_its_instance() -> None:
    """``T::size`` of ``T`` an instance the translator made: the instance's own class member."""
    source = """
    template <typename T> struct Box { static int size; int v; };
    template <typename T> int size_of() { return T::size; }
    int f() { return size_of<Box<int>>(); }
    """
    python = translate(source, "t.C")
    assert "def size_of__Box_int():\n    return Box__int.size" in python


def test_a_reference_parameter_of_an_instance_takes_what_writes_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A variable the caller keeps by value goes into a cell of its own, given back after."""
    bumped = """
    template <typename T> void bump(T &e) { e += 1; }
    void t() { double x = 1.5; bump(x); printf("%d\\n", (int) x); }
    """
    python = translate(bumped, "t.C")
    assert "def bump__double(e):\n    e.value += 1" in python
    assert "written_after(bump__double(ref_1 := Cell(x)), x := ref_1.value)" in python
    assert output(capsys, bumped) == "2\n"
    element = """
    template <typename T> void bump(T &e) { e += 1; }
    void t() { double a[2] = {1.0, 2.0}; bump(a[0]); printf("%d %d\\n", (int) a[0], (int) a[1]); }
    """
    assert "bump__double(ItemRef(a, 0))" in translate(element, "t.C")
    assert output(capsys, element) == "2 2\n"


def test_among_template_overloads_the_arguments_deduce_which_one_a_call_names(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """C++ refuses a template overload its deduction cannot run, so among several templates of
    one name the arguments themselves say which the call is - ROOT's own
    ``roottest/root/io/cpp11Containers/commonUtils.h`` writes exactly this pair, and a call
    with a map used to reach the vector overload because only the run could choose."""
    source = """
    #include <vector>
    #include <map>
    template <class Nested> void say(std::vector<Nested> &c) {
        printf("vector %d\\n", (int)c.size());
    }
    template <class Nested> void say(Nested &c) { printf("nested %d\\n", (int)c.size()); }
    void t() {
       std::vector<int> v {1, 2, 3};
       std::map<int, int> m; m[1] = 1;
       say(v);
       say(m);
    }
    """
    python = translate(source, "t.C")
    assert "def say_std_vector__Nested_int(c):\n    printf('vector" in python
    assert "def say_Nested__std_map_int_int(c):\n    printf('nested" in python
    assert "say_std_vector__Nested_int(v)" in python and "say_Nested__std_map_int_int(m)" in python
    assert output(capsys, source) == "vector 3\nnested 1\n"


def test_a_vector_names_the_more_specialized_of_two_overloads_that_deduce(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A ``vector<Nested>`` argument deduces against both ``vector<Nested>&`` and the bare
    ``Nested&``, and C++'s partial ordering takes the one that fixes more of its argument."""
    source = """
    #include <vector>
    template <class Nested> void tell(std::vector<Nested> &c) {
        printf("special %d\\n", (int)c.size());
    }
    template <class Nested> void tell(Nested &c) { printf("generic %d\\n", (int)c.size()); }
    void t() { std::vector<int> v {1}; tell(v); }
    """
    assert "tell_std_vector__Nested_int(v)" in translate(source, "t.C")
    assert output(capsys, source) == "special 1\n"


def test_a_call_no_template_overload_deduces_keeps_the_run_s_choice() -> None:
    """Nothing deduces - a string against a vector's and a map's pattern - so no instance is
    made and the call keeps the dispatcher the run chooses with, whose kind rules alone then
    pick a candidate where C++ would refuse the call: the gap the queue's ``W0-293`` row
    records for arguments the translator cannot type."""
    source = """
    #include <vector>
    #include <map>
    #include <string>
    template <class Nested> void only(std::vector<Nested> &c) { printf("v\\n"); }
    template <class Nested> void only(std::map<Nested, int> &c) { printf("m\\n"); }
    void t() { std::string s = "x"; only(s); }
    """
    python = translate(source, "t.C")
    assert "only(s)" in python and "only__" not in python.split("def t")[1]


def test_a_spare_trailing_template_parameter_still_deduces_the_container_overload(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A real ``std::vector<T>`` is a ``std::vector<T, std::allocator<T>>``, and ROOT's
    own ``roottest/root/io/cpp11Containers/commonUtils.h`` writes its container overloads
    with that second parameter spelled as a template parameter of their own. A deduction
    that insists every parameter be deduced by the argument refuses the call - this kit's
    containers being built with one argument - so a spare trailing parameter that no
    argument mentions is settled rather than refused, and partial ordering still takes
    the container overload over the generic one."""
    source = """
    #include <vector>
    template <class T> bool same(const T &a, const T &b) { return false; }
    template <class T, class ALLOCATOR>
    bool same(const std::vector<T, ALLOCATOR> &a, const std::vector<T, ALLOCATOR> &b) {
        return a.size() == b.size();
    }
    void t() {
        std::vector<int> v {1, 2};
        std::vector<int> w {1, 2, 3};
        printf("%d %d\\n", (int)same(v, v), (int)same(v, w));
    }
    """
    assert output(capsys, source) == "1 0\n"


def test_a_full_specialisations_arguments_are_deduced_from_its_own_parameters(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``template <> same<>(const double&, ...)`` writes none of its arguments: they are
    carried in its own parameters, as C++ deduces them, and each is keyed by those - so
    the instance the primary makes for a double finds the double one, not the primary's
    own body, and no two of them overwrite each other on one empty argument list."""
    source = """
    template <class T> const char *same(const T &a, const T &b) { return "any"; }
    template <> const char *same<>(const int &a, const int &b) { return "int"; }
    template <> const char *same<>(const double &a, const double &b) { return "double"; }
    void t() { printf("%s %s\\n", same(1, 1), same(2.0, 2.0)); }
    """
    assert output(capsys, source) == "int double\n"


def test_two_templates_of_one_name_keep_their_specialisations_apart(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``same<double>(const unordered_set<double>&, ...)`` specialises the unordered_set
    overload and not the primary a plain ``same<double>`` of doubles would, so a key of
    the arguments alone cannot tell them apart: the template's own parameter patterns are
    in its instances' keys, as C++'s mangling has them, and each call finds its own
    specialisation's body."""
    source = """
    #include <vector>
    template <class T> const char *same(const T &a, const T &b) { return "any"; }
    template <class T>
    const char *same(const std::vector<T> &a, const std::vector<T> &b) { return "vector"; }
    template <> const char *same<double>(const double &a, const double &b) { return "double"; }
    void t() {
        printf("%s %s %s\\n", same(1, 1), same(2.0, 2.0),
               same(std::vector<int>{1}, std::vector<int>{1}));
    }
    """
    assert output(capsys, source) == "any double vector\n"


def test_a_call_the_specialisation_of_another_overload_would_convert_is_the_templates(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """C++ prefers an ordinary function to a template only where it takes the arguments
    as they stand: ``name(1)`` of a ``name(double)`` specialisation beside ``name(T)``
    converts the int, the template deduces it exactly, and the template is the call's."""
    source = """
    template <typename T> const char *name(T x) { return "any"; }
    template <> const char *name<double>(double x) { return "double"; }
    void t() { printf("%s %s\\n", name(1), name(2.0)); }
    """
    assert output(capsys, source) == "any double\n"


def test_a_spare_parameter_written_out_is_still_a_slot_the_argument_carries(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A spare trailing parameter written as a custom type - ``CustomAlloc<T>``, not a bare
    ``ALLOCATOR`` and not ``std::allocator<T>`` - is a slot the argument must carry, and a
    plain ``std::vector<int>`` does not: the overload is refused and the call is the
    generic's.  Writing the standard ``std::allocator<T>`` names the same type as
    ``std::vector<T>`` in C++, so that overload does match."""
    custom = """
    #include <vector>
    template <class U> struct CustomAlloc {};
    template <class T> bool same(const T &a, const T &b) { return a.size() == b.size(); }
    template <class T>
    bool same(const std::vector<T, CustomAlloc<T>> &a,
              const std::vector<T, CustomAlloc<T>> &b) { return false; }
    void t() { std::vector<int> v {1, 2}; printf("%d\\n", (int)same(v, v)); }
    """
    assert output(capsys, custom) == "1\n"
    standard = """
    #include <vector>
    template <class T> bool same(const T &a, const T &b) { return a.size() == b.size(); }
    template <class T>
    bool same(const std::vector<T, std::allocator<T>> &a,
              const std::vector<T, std::allocator<T>> &b) { return false; }
    void t() { std::vector<int> v {1, 2}; printf("%d\\n", (int)same(v, v)); }
    """
    assert output(capsys, standard) == "0\n"


def test_a_spare_parameter_the_body_names_is_not_spare(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A trailing parameter the function's own body reads - ``sizeof(ALLOCATOR)`` - is not
    one to settle quietly: no value this kit can work out is one the body could rightly
    use, so the overload stays refused and the call is the generic's."""
    source = """
    #include <vector>
    template <class T> bool same(const T &a, const T &b) { return a.size() == b.size(); }
    template <class T, class ALLOCATOR>
    bool same(const std::vector<T, ALLOCATOR> &a, const std::vector<T, ALLOCATOR> &b) {
        return sizeof(ALLOCATOR) > 0 && a.size() == b.size();
    }
    void t() { std::vector<int> v {1, 2}; printf("%d\\n", (int)same(v, v)); }
    """
    assert output(capsys, source) == "1\n"


def test_a_specialisation_no_template_of_its_name_takes_is_keyed_by_what_it_wrote(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A specialisation whose parameters deduce against no template of its name - an arity
    no template has - is keyed by the arguments it wrote, which no instance answers to:
    the call is the primary's, as C++ would refuse the program that needed the
    specialisation's body."""
    source = """
    template <class A, class B> const char *h(A a, B b) { return "two"; }
    template <> const char *h<>(int a) { return "one"; }
    void t() { printf("%s\\n", h(1, 2)); }
    """
    assert output(capsys, source) == "two\n"


def test_a_specialisation_is_deduced_past_the_ordinary_functions_of_its_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The templates of the name are asked in their order, and the ordinary functions
    filed before them - an ``f(int)`` beside ``template <class T> f(T)`` - are stepped
    over, not asked: the specialisation is of the template its parameters deduce
    against."""
    source = """
    void f(int x) { printf("ordinary %d\\n", x); }
    template <class T> void f(T x) { printf("template %d\\n", (int)x); }
    template <> void f<>(double x) { printf("double %d\\n", (int)x); }
    void t() { f(2); f(3.0); }
    """
    assert output(capsys, source) == "ordinary 2\ndouble 3\n"


def test_a_spare_trailing_parameter_saves_only_the_container_it_shapes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The spare-allocator rule does not reach a container the pattern does not name: a
    map argument against a ``vector<T,ALLOCATOR>`` pattern is a shape mismatch whatever
    the spare, and a count parameter of an array pattern is a name and no allocator."""
    source = """
    #include <vector>
    #include <map>
    #include <array>
    template <class T> int same(const T &a, const T &b) { return 1; }
    template <class T, class ALLOCATOR>
    int same(const std::vector<T, ALLOCATOR> &a, const std::vector<T, ALLOCATOR> &b) { return 2; }
    template <class T, int N>
    int same(const std::array<T, N> &a, const std::array<T, N> &b) { return 3; }
    void t() {
        std::map<int, double> m;
        printf("%d %d\\n", same(m, m), same(std::vector<int>{1}, std::vector<int>{1}));
    }
    """
    assert output(capsys, source) == "1 2\n"


def test_a_spare_parameter_a_declaration_of_the_body_names_is_not_spare(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A trailing parameter the body names - even only in a declaration's type, not in a
    ``sizeof`` - is one the body could read, and no value this kit can work out is one it
    could rightly use: the overload stays refused and the call is the generic's."""
    source = """
    #include <cstddef>
    #include <vector>
    template <class T> int same(const T &a, const T &b) { return 1; }
    template <class T, class ALLOCATOR>
    int same(const std::vector<T, ALLOCATOR> &a, const std::vector<T, ALLOCATOR> &b) {
        ALLOCATOR *p = nullptr;
        return p == nullptr ? 2 : 3;
    }
    void t() { printf("%d\\n", same(std::vector<int>{1}, std::vector<int>{1})); }
    """
    assert output(capsys, source) == "1\n"


def test_a_call_whose_fitting_templates_deduces_none_of_keeps_the_run_s_choice() -> None:
    """An untypeable argument binds a bare parameter to ``auto`` when the body never asks
    for its type, and keeps the run's dispatcher when the body names the parameter inside
    a type such as ``sizeof(A)``."""
    auto_source = """
    #include <vector>
    template <class A, class B> const char *g(A a, B b) { return "template"; }
    void t() {
        std::vector<int> v {1};
        auto it = v.begin();
        printf("%s\\n", g(*it, 1));
    }
    """
    assert "g__auto_int(deref(it), 1)" in translate(auto_source, "t.C")
    typed_source = """
    #include <vector>
    template <class A, class B> int g(A a, B b) { return sizeof(A); }
    void t() {
        std::vector<int> v {1};
        auto it = v.begin();
        printf("%d\\n", g(*it, 1));
    }
    """
    python = translate(typed_source, "t.C")
    assert "g(deref(it), 1)" in python
    assert "g__" not in python.split("def t")[1]


def test_a_specialisations_body_reaches_its_own_call_through_the_template_it_specialises(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A call the translator can type makes the instance of the template it deduces
    against, and that instance carries the specialisation's body where one is keyed for
    its arguments - so the unordered_set compare answers the set's own, not the
    primary's."""
    source = """
    #include <vector>
    #include <unordered_set>
    template <class T> const char *same(const T &a, const T &b) { return "any"; }
    template <class T>
    const char *same(const std::unordered_set<T> &a, const std::unordered_set<T> &b) {
        return "set";
    }
    template <>
    const char *same<double>(const std::unordered_set<double> &a,
                             const std::unordered_set<double> &b) { return "set-double"; }
    void t() {
        std::unordered_set<double> s {1.0};
        printf("%s %s\\n", same(1, 1), same(s, s));
    }
    """
    python = translate(source, "t.C")
    assert "same_std_unordered_set__T_std_unordered_set_T_double(s, s)" in python
    run_source(source, "t.C")
    assert capsys.readouterr().out == "any set-double\n"


def test_a_pointer_argument_of_no_kind_and_a_template_none_deduces_keep_the_dispatch() -> None:
    """An ``int *`` is no object the fit rules can rank and no number either - its kind is
    none - so it passes for any parameter, and a container template it fits by that
    nothing-rule is still one no deduction finishes: no instance is made, and the call
    keeps the dispatcher the run chooses with."""
    source = """
    #include <vector>
    template <class Nested> void only(std::vector<Nested> &c) { printf("vector\\n"); }
    template <class Nested> void only(std::map<Nested, int> &c) { printf("map\\n"); }
    void t() { int n = 1; only(&n); }
    """
    python = translate(source, "t.C")
    assert "only(n)" in python
    assert "only__" not in python.split("def t")[1]


def test_a_spare_slot_settled_once_refuses_a_conflicting_second_argument(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The spare allocator settles and the slot's own parameter deduces; a second argument
    that deduces it differently is the contradiction C++ refuses the call for, and the
    call is the generic's."""
    source = """
    #include <vector>
    template <class T> int same(const T &a, const T &b) { return 1; }
    template <class T, class ALLOCATOR>
    int same(const std::vector<T, ALLOCATOR> &a, const std::vector<T, ALLOCATOR> &b) {
        return 2;
    }
    void t() {
        printf("%d\\n", same(std::vector<int>{1}, std::vector<double>{1.0}));
    }
    """
    assert output(capsys, source) == "1\n"


def test_a_spare_parameter_the_body_reads_as_a_value_is_not_spare(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A trailing parameter the body reads as a value of its own - a static member of it,
    named as an expression - is one the body could read, and the overload stays refused."""
    source = """
    #include <vector>
    template <class T> int same(const T &a, const T &b) { return 1; }
    template <class T, class ALLOCATOR>
    int same(const std::vector<T, ALLOCATOR> &a, const std::vector<T, ALLOCATOR> &b) {
        return ALLOCATOR::value != 0 && a.size() == b.size();
    }
    void t() { printf("%d\\n", same(std::vector<int>{1}, std::vector<int>{1})); }
    """
    assert output(capsys, source) == "1\n"


def test_a_function_specialisation_for_arguments_it_cannot_work_out_is_refused() -> None:
    """``f<sizeof(int)>`` names an instance by a value this translator does not compute, so it
    cannot say which instance the specialisation replaces: refused, as a class specialisation
    for such arguments is, rather than taken for the template itself."""
    source = """
    template <int N> int f() { return N; }
    template <> int f<sizeof(int)>() { return 0; }
    void t() { printf("%d\\n", f<2>()); }
    """
    from xrdroot.pycint import Refusal

    with pytest.raises(Refusal, match="a specialisation of f for arguments this translator "
                                      "cannot work out"):
        translate(source, "t.C")


def test_a_specialisation_keyed_by_one_of_root_s_enumerators_is_that_enumerator(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """ROOT's ``RColumnElement<bool, ENTupleColumnType::kUnknown>`` keys a specialisation by an
    enumerator of an enumeration ``<ROOT/RNTupleTypes.hxx>`` declares and a macro includes by
    angle bracket, which a translation reads not at all: the name is one the program never
    declares, and the runtime's own enumeration is what says which number it stands for, so
    the instance and its specialisation are the one class.

    This is ntuple_endian's and ntuple_packing's first refusal: ``RColumnElement<bool>`` with
    the parameter defaulted to that enumerator was "a specialisation for arguments this
    translator cannot work out".
    """
    source = """
    template <typename CppT, ENTupleColumnType ColumnT = ENTupleColumnType::kUnknown>
    class RColumnElement { public: int whole() { return sizeof(CppT); } };
    template <> class RColumnElement<bool, ENTupleColumnType::kUnknown> {
       public: int whole() { return 7; } };
    void t() { RColumnElement<bool> b; RColumnElement<float> f;
               printf("%d %d\\n", b.whole(), f.whole()); }
    """
    assert "class RColumnElement__bool_0" in translate(source, "t.C")
    assert output(capsys, source) == "7 4\n"


def test_a_specialisation_of_root_s_own_future_column_translates_whole() -> None:
    """ROOT's ``RColumnElement<ROOT::Internal::RTestFutureColumn,
    ROOT::Internal::kTestFutureColumnType>`` is keyed by an ``inline constexpr`` variable of
    <ROOT/RNTupleTypes.hxx> and sized by a struct <ROOT/RColumnElementBase.hxx> declares,
    and a translation reads neither: the constant's number is ROOT's own - the largest an
    ``ENTupleColumnType`` can be, less one - and the stand-in struct is one ``uint32_t``.

    Both are the data points ntuple_endian and ntuple_packing reach once the whole of
    ``RColumnElement.hxx`` parses; the rest of what they need is pyroot's.
    """
    source = """
    template <typename CppT, ENTupleColumnType ColumnT = ENTupleColumnType::kUnknown>
    class RColumnElement : public RColumnElementBase {
    public:
       RColumnElement() : RColumnElementBase(sizeof(CppT)) {} };
    template <>
    class RColumnElement<ROOT::Internal::RTestFutureColumn,
                         ROOT::Internal::kTestFutureColumnType> final : public RColumnElementBase {
    public:
       static constexpr std::size_t kSize = sizeof(ROOT::Internal::RTestFutureColumn);
       RColumnElement() : RColumnElementBase(kSize) {} };
    """
    made = translate(source, "t.C")
    assert "class RColumnElement__ROOT_Internal_RTestFutureColumn_2147483646" in made
    assert "kSize = 4" in made


def test_the_column_payloads_root_declares_in_an_angle_bracket_header_are_sized() -> None:
    """<ROOT/RNTupleTypes.hxx>'s ``RColumnIndex`` and ``RColumnSwitch`` are what a column of
    indices and a switch column hold in memory, and ``RColumnElement.hxx`` asks their size to
    size the element that copies them. Eight bytes and sixteen, as ROOT 6.40.04 lays them out
    on this platform, with twelve for the derived class the switch's tag leaves."""
    source = """
    void t() {
       printf("%lu %lu %lu\\n", (unsigned long)sizeof(ROOT::Internal::RColumnIndex),
              (unsigned long)sizeof(ROOT::Internal::RColumnSwitch),
              (unsigned long)alignof(ROOT::Internal::RColumnSwitch));
    }
    """
    made = translate(source, "t.C")
    assert "printf('%lu %lu %lu\\n', 8, 16, 8)" in made
