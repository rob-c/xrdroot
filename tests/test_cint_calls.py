"""Calls into the standard library, ROOT and the macro itself, as the Python they become."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from cintfake import fake
from xrdroot.pycint import Refusal, translate
from xrdroot.pycint.execute import run_source


def printed(capsys: pytest.CaptureFixture[str], source: str) -> str:
    run_source(source, "t.C", root=fake())
    return capsys.readouterr().out


def body(source: str) -> str:
    text = translate("void t() {\n" + source + "\n}\n", "t.C")
    compile(text, "t.C", "exec")
    return text


def test_std_size_and_equal_are_written_as_the_helpers_that_do_them() -> None:
    """``std::size`` and ``std::equal`` have no Python of their own, so they are rewritten."""
    assert "size_of(a)" in body("double a[3] = {1, 2, 3}; int n = (int)std::size(a);")
    written = body(
        "double a[3] = {1, 2, 3}; double b[3] = {1, 2, 4};"
        " bool e = std::equal(a, a + 3, b);"
    )
    assert "equal_ranges(a, 0, 3, b, 0)" in written


def test_the_standard_headers_limits_are_their_numbers(capsys: pytest.CaptureFixture[str]) -> None:
    """``<climits>`` and ``<cstdint>``'s macros, as LP64 has them."""
    written = (
        'printf("%lu %ld %d %d %d %d\\n", UINT64_MAX, LONG_MAX, INT32_MIN, INT_MAX, CHAR_BIT,'
        " UCHAR_MAX);"
    )
    assert printed(capsys, "void t() {\n" + written + "\n}\n") == (
        "18446744073709551615 9223372036854775807 -2147483648 2147483647 8 255\n"
    )


@pytest.mark.parametrize(
    ("source", "text"),
    [
        (
            'auto h = std::make_unique<TH1F>("h", "h", 2, 0, 1); printf("%s\\n", h->GetName());',
            "h\n",
        ),
        (
            'std::shared_ptr<TH1F> s = std::make_shared<TH1F>("s", "s", 1, 0, 1);'
            'TH1F *raw = s.get(); printf("%s\\n", raw->GetName());',
            "s\n",
        ),
        (
            'std::unique_ptr<TH1F> e = std::unique_ptr<TH1F>(); printf("%d\\n", e == nullptr);',
            "1\n",
        ),
        (
            'std::unique_ptr<TH1F> r(new TH1F("r", "r", 1, 0, 1)); TH1F *x = r.release();'
            'printf("%s\\n", x->GetName());',
            "r\n",
        ),
        (
            'printf("%g %d %g\\n", std::numeric_limits<double>::max(),'
            " std::numeric_limits<int>::min(), std::numeric_limits<float>::epsilon());",
            "1.79769e+308 -2147483648 1.19209e-07\n",
        ),
        (
            'double a[4] = {3, 1, 2, 0}; std::sort(a, a + 3); printf("%g %g\\n", a[0], a[3]);',
            "1 0\n",
        ),
        (
            "std::vector<int> v; v.push_back(3); v.push_back(1); v.push_back(2);"
            'std::sort(v.begin() + 1, v.end()); printf("%d %d %d\\n", v[0], v[1], v[2]);',
            "3 1 2\n",
        ),
        (
            "std::vector<int> v; v.push_back(1); v.push_back(2); std::reverse(v.begin(), v.end());"
            'printf("%d\\n", v[0]);',
            "2\n",
        ),
        (
            "std::vector<double> v; v.push_back(1.5); v.push_back(2);"
            'printf("%g\\n", std::accumulate(v.begin(), v.end(), 0.0));',
            "3.5\n",
        ),
        (
            "std::vector<int> v{1, 2, 3};"
            'printf("%d\\n", std::accumulate(v.begin(), v.end(), 0,'
            " [](int a, int b) { return a + 2 * b; }));",
            "12\n",
        ),
        (
            'std::string s = "a b"; std::replace(s.begin(), s.end(), \' \', \'_\');'
            'printf("%s\\n", s.c_str());',
            "a_b\n",
        ),
        (
            "std::vector<int> v{1, 2, 1}; std::replace(v.begin(), v.end(), 1, 9);"
            'printf("%d %d %d\\n", v[0], v[1], v[2]);',
            "9 2 9\n",
        ),
        (
            "double a[3] = {1, 2, 1}; std::replace(a, a + 3, 1.0, 2.0);"
            'printf("%g %g %g\\n", a[0], a[1], a[2]);',
            "2 2 2\n",
        ),
        (
            "std::unique_ptr<char[]> buf(new char[4]); buf[2] = 7;"
            'char *p = buf.get() + 2; printf("%d\\n", p[0]);',
            "7\n",
        ),
        (
            "std::vector<int> v{0, 0, 0}; std::iota(v.begin(), v.end(), 5);"
            'printf("%d %d %d\\n", v[0], v[1], v[2]);',
            "5 6 7\n",
        ),
        (
            "std::vector<int> v{0, 0, 0};"
            "std::generate(v.begin(), v.end(), [n = 0]() mutable { n++; return n * 10; });"
            'printf("%d %d %d\\n", v[0], v[1], v[2]);',
            "10 20 30\n",
        ),
        (
            'std::string s = "abc:"; s.pop_back(); printf("%s\\n", s.c_str());',
            "abc\n",
        ),
        (
            'std::string s = "abcdef"; s.erase(1, 2); s.erase(2);'
            'printf("%s\\n", s.c_str());',
            "ad\n",
        ),
        (
            'std::string s = "ac"; s.insert(1, "b"); s.replace(1, 1, "xy");'
            'printf("%s\\n", s.c_str());',
            "axyc\n",
        ),
        (
            'std::string s = "abc"; s.erase(); printf("[%s]\\n", s.c_str());',
            "[]\n",
        ),
        (
            'std::string s = "abcdef"; int i = 2; s.erase(i + 1, 2);'
            'printf("%s\\n", s.c_str());',
            "abcf\n",
        ),
        (
            'std::string s; s.assign(3, \'x\'); s.assign("yz");'
            'printf("%s\\n", s.c_str());',
            "yz\n",
        ),
        ('double w[3] = {1, 2, 3}; printf("%g\\n", std::accumulate(w, w + 2, 10.0));', "13\n"),
        (
            'double a[4] = {3, 1, 2, 0}; std::sort(&a[0], &a[0] + 3);'
            'printf("%g %g\\n", a[0], a[3]);',
            "1 0\n",
        ),
        (
            "std::vector<int> v; v.push_back(3); v.push_back(1); v.push_back(2);"
            'std::sort(&v[0], &v[0] + 2); printf("%d %d %d\\n", v[0], v[1], v[2]);',
            "1 3 2\n",
        ),
        (
            "std::vector<int> v; v.push_back(3); v.push_back(1); v.push_back(2);"
            'std::sort(&v.front(), &v.front() + 2); printf("%d %d %d\\n", v[0], v[1], v[2]);',
            "1 3 2\n",
        ),
        (
            "std::vector<int> v; v.push_back(3); v.push_back(1); v.push_back(2);"
            'int *p = &v[0]; std::reverse(p, p + 3); printf("%d %d %d\\n", v[0], v[1], v[2]);',
            "2 1 3\n",
        ),
        (
            'double a[3] = {1, 2, 3}; double b[3] = {0, 0, 0};'
            'std::copy(&a[0], &a[3], &b[0]); printf("%g %g %g\\n", b[0], b[1], b[2]);',
            "1 2 3\n",
        ),
        ('printf("%d %d %d\\n", abs(-3), std::max(2, 5), std::min(1.5, 0.5) < 1);', "3 5 1\n"),
        ('long big = 5; unsigned char c = 260; printf("%ld %d\\n", big, c);', "5 4\n"),
        ('int x; x = {3}; printf("%d\\n", x);', "3\n"),
        ('std::string s = "a,b"; printf("%d\\n", s.find(",") != std::string::npos);', "1\n"),
        ('printf("%d %d\\n", kTRUE, kFALSE);', "1 0\n"),
        ('assert(1 + 1 == 2); printf("ok\\n");', "ok\n"),
    ],
)
def test_library_calls_do_what_the_library_does(
    capsys: pytest.CaptureFixture[str], source: str, text: str
) -> None:
    assert printed(capsys, "void t() {\n" + source + "\n}\n") == text


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ('auto f = Format("x");', "f = ROOT.Format('x')"),
        ("auto g = std::make_unique(3);", "g = ROOT.std.make_unique(3)"),
        ("auto a = (*fp)(2); auto b = f()();", "b = ROOT.f()()"),
        ("std::vector<std::array<int, 3>> v;", "ROOT.std.vector['std::array<int,3>']()"),
        ('fprintf(stderr, "x");', "fprintf('stderr', 'x')"),
    ],
)
def test_calls_are_written_as_their_python(source: str, fragment: str) -> None:
    assert fragment in body(source)


@pytest.mark.parametrize(
    ("source", "why"),
    [
        ("auto x = std::numeric_limits<std::string>::max();", r"numeric_limits<std::string>::max"),
        ("std::sort(v.begin());", "std::sort without a range"),
        ("auto s = std::accumulate(v.begin());", "std::accumulate with 1 arguments"),
        ("std::sort(v.begin(), w.end());", "a range whose two ends are in different containers"),
        ("std::sort(it, other);", "an iterator this translator cannot follow back"),
    ],
)
def test_calls_with_no_python_that_does_the_same_are_refused(source: str, why: str) -> None:
    with pytest.raises(Refusal, match=why):
        body(source)


def test_a_method_calls_its_classs_other_members_through_self(
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = """
    class Pair { public: static int count; static int Count() { return count; }
      int Twice() { return 2 * One(); } int One() { return 1; } };
    int Pair::count = 7;
    void t() { Pair p; printf("%d %d %d\\n", p.Twice(), Pair::Count(), Pair::count); }
    """
    assert printed(capsys, source) == "2 7 7\n"


def test_a_name_written_from_the_global_scope_is_the_files_own(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``::Report(3)`` in a class's method is the file's free function, never the member of that
    name: a leading ``::`` is C++'s global namespace. Without that, a method calling the free
    function of its own name calls itself - roottest's ``Holder::Print`` did."""
    source = """
    void Report(int n) { printf("free %d\\n", n); }
    class Holder { public: void Report() { printf("member\\n"); }
      void Go() { ::Report(3); Report(); } };
    void t() { Holder h; h.Go(); }
    """
    assert printed(capsys, source) == "free 3\nmember\n"


def test_a_base_class_offset_is_bytes_a_char_pointer_moves_by() -> None:
    """A dialect's table entry is a declaration, typedefs and all: ``GetBaseClassOffset`` is an
    ``Int_t``, which is the ``int`` pointer arithmetic is written against - read as a bare name it
    is no arithmetic type, and ``((char *)obj) + off`` became a string concatenation."""
    text = translate(
        "void t() { TClass *cl = 0; TBaseClass *b = 0; void *obj = 0;"
        " void *p = ((char *)obj) + cl->GetBaseClassOffset(b); }",
        "t.C",
    )
    assert "byte_offset(obj, (cl.GetBaseClassOffset(b)))" in text


def test_a_class_deriving_from_roots_reaches_roots_members_through_self() -> None:
    source = """
    class MySelector : public TSelector { public:
      Bool_t Process(Long64_t entry) { fChain->GetEntry(entry); return kTRUE; } };
    class Deeper : public MySelector { public: void Go() { fInput->Print(); } };
    class Plain { public: int fN; void Go() { fN = 1; fOther = 2; } };
    """
    text = translate(source, "t.C")
    assert "self.fChain.GetEntry(entry)" in text
    assert "self.fInput.Print()" in text
    assert "ROOT.fOther = 2" in text


def test_an_element_taken_by_at_is_a_pointer_into_the_container(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``&v.at(i)`` handed to something other than a range - an initialiser here - is a pointer
    into the vector's own buffer: what it points at is that element."""
    source = (
        "std::vector<double> v; v.push_back(1.5); v.push_back(2.5);"
        "double *q = &v.at(1);"
        'printf("%g\\n", *q);'
    )
    assert printed(capsys, "void t() {" + source + "}") == "2.5\n"


def test_an_element_taken_by_front_is_a_pointer_into_the_container(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``&v.front()`` likewise: element zero of the vector, reached through a pointer."""
    source = (
        "std::vector<double> v; v.push_back(2.5); v.push_back(3.5);"
        "double *r = &v.front();"
        'printf("%g\\n", *r);'
    )
    assert printed(capsys, "void t() {" + source + "}") == "2.5\n"


def test_the_address_of_a_call_that_names_no_element_is_not_a_pointer_into_it() -> None:
    """``&v.size()`` is a call whose name is neither ``front`` nor ``at``, so it names no
    element: the address taken is the member's own, not a pointer into the vector."""
    assert "ItemRef" not in body("std::vector<int> v; auto *p = &v.size(); (void)p;")


def test_a_range_whose_ends_are_elements_taken_by_at_sorts_those_elements(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::sort(&v.at(0), &v.at(2))``: a range end taken by ``at`` is the same vector and
    index a range end taken by ``[i]`` is, so the algorithm sorts inside the vector."""
    source = (
        "std::vector<int> v; v.push_back(3); v.push_back(1); v.push_back(2);"
        "std::sort(&v.at(0), &v.at(2));"
        'printf("%d %d %d\\n", v[0], v[1], v[2]);'
    )
    assert printed(capsys, "void t() {" + source + "}") == "1 3 2\n"


def test_the_address_of_a_member_call_or_a_plain_name_is_not_an_element_of_a_vector() -> None:
    """``&v.size()`` names no element and ``&d`` of a plain ``double`` is no vector at all:
    neither becomes the vector-and-offset a range end is."""
    source = (
        "std::vector<int> v; int *p = &v.size(); (void)p;"
        "double d = 1.; double *q = &d; (void)q;"
    )
    text = body(source)
    assert "ItemRef(v" not in text


def test_a_range_end_that_names_no_element_is_refused_by_name() -> None:
    """``std::sort(&v.size(), …)``: a call whose name is neither ``front`` nor ``at``, and a
    plain name's address, are no vector element, so the iterator form is refused - not guessed."""
    with pytest.raises(Refusal, match="an iterator this translator cannot follow back"):
        body("std::vector<int> v; std::sort(&v.size(), &v.size() + 1);")
    # A plain name's address is no vector element either, but it *is* a pointer this
    # translator can follow: the array form takes it, which is what the check is for.
    assert "sort_range(d, 0, 1)" in body("double d = 1.; std::sort(&d, &d + 1);")


def test_a_qualified_static_call_fills_the_local_handed_to_it_by_reference() -> None:
    """``TBufferJSON::FromJSON(obj, json)`` takes ``T*&``: the local is a cell the callee writes
    through, exactly as ``obj.FromJSON(...)`` does - the table is keyed by the name either way."""
    text = body("int x; TBufferJSON::FromJSON(x, s);")
    assert "x = Cell(" in text
    assert "ROOT.TBufferJSON.FromJSON(x," in text


def test_a_cell_holding_an_object_pointer_carries_the_class_it_was_declared_with() -> None:
    """``TArrayI *a2 = nullptr; FromJSON(a2, json)`` makes an object of the class the
    *declaration* names - ROOT's template argument - and a cell holding ``None`` has no
    value that could say which class that is, so the cell carries the type's name."""
    text = body("TArrayI *a2 = nullptr; TBufferJSON::FromJSON(a2, s);")
    assert "a2 = Cell(None, 'TArrayI')" in text
    assert "ROOT.TBufferJSON.FromJSON(a2," in text


def test_strftime_gives_its_character_array_the_time_it_formatted(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``strftime(buf, size, fmt, tt)``: a ``char[]`` is text here, which no write reaches in
    place, so the call returns what it formatted and the variable keeps it - as ``sprintf``'s.
    A ``struct tm``'s fields are C's: the year counts from 1900."""
    text = body('time_t t = 0; struct tm* tt = gmtime(&t); char buf[64];'
                "strftime(buf, sizeof(buf), \"%Y-%m-%d\", tt);")
    assert "buf = text_into(buf, formatted_time(" in text
    source = r"""time_t t = 0; struct tm* tt = gmtime(&t); char buf[64];
    strftime(buf, sizeof(buf), "%Y-%m-%d %H:%M:%S", tt);
    printf("%s %d\n", buf, tt->tm_year + 1900);"""
    assert printed(capsys, "void t() {" + source + "}") == "1970-01-01 00:00:00 1970\n"


def test_a_container_base_s_member_is_the_object_s_own_not_the_library_s() -> None:
    """C++ looks in the class and its bases before the namespace, so ``size()`` in a method of a
    class derived from ``std::vector`` is the object's own - not ``std::size(x)``, which takes an
    argument, and not a refusal. roottest's ``io/json`` classes derive from it and call it.
    """
    from xrdroot.pycint import translate

    text = translate(
        "class Ex : public std::vector<int> { public: void show() { cout << size() << endl; } };",
        "t.C",
    )
    assert "getattr(self, 'size')()" in text
    assert "std::size" not in text
    # outside a class there is no object to ask, and a name no container gives is left alone
    plain = translate("void f(TVectorD *v) { int n = v->GetNoElements(); }", "t.C")
    assert "getattr(self" not in plain
    free = translate("void g() { bool e = empty(); }", "t.C")
    assert "getattr(self" not in free
    other = translate(
        "class Own : public TObject { public: void show() { cout << GetUniqueID() << endl; } };",
        "t.C",
    )
    assert "getattr(self" not in other



def test_deref_hands_the_element_a_container_iterator_points_at(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``*it`` over a container's iterator is the element at the position, and a call handed
    it - a compare loop over the items - must see the element and not the iterator, which
    no overload is declared for and whose equality is not the elements'.  The real
    containers' iterators, not a stand-in's, because the read-through is theirs."""
    source = (
        "#include <vector>\n"
        "void t() { std::vector<int> v {7, 8}; auto it = v.cbegin();"
        ' printf("%d %d\\n", *it, *v.begin()); }'
    )
    run_source(source, "t.C")
    assert capsys.readouterr().out == "7 7\n"


def test_sizeof_inside_a_generic_lambda_is_answered_from_the_value_at_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A generic lambda's parameter has no one type at the place the lambda is written -
    its size is each call's own, as the closure's ``operator()`` is a template - so the
    byte copy the bitwise-equal idiom makes is answered at run, from the value."""
    source = (
        "void t() { const auto bits = [](auto x, auto y) { unsigned long long lx, ly;"
        " memcpy(&lx, &x, sizeof(x)); memcpy(&ly, &y, sizeof(y)); return lx == ly; };"
        ' printf("%d %d\\n", (int)bits(0.5, 0.5), (int)bits(0.5, -0.5)); }'
    )
    run_source(source, "t.C")
    assert capsys.readouterr().out == "1 0\n"


def test_a_call_one_argument_of_which_cannot_be_typed_prefers_the_ordinary_function(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``*it`` has no type the translator can name at the call - the element a container's
    iterator points at is known only at run - so a template it would deduce and an
    ordinary function that takes the arguments at all cannot be ranked against each
    other, and the ordinary one is preferred, as the run's own dispatcher prefers it by
    kind.  The call keeps the dispatcher, and no instance is made whose body would
    assume a type the call does not have."""
    source = """
    #include <vector>
    template <class T> const char *kind(T x) { return "template"; }
    const char *kind(const std::string &x) { return "ordinary"; }
    void t() {
        std::vector<std::string> v {"a"};
        auto it = v.begin();
        printf("%s\\n", kind(*it));
    }
    """
    assert "kind(deref(it))" in translate(source, "t.C")
    assert "kind__" not in translate(source, "t.C").split("def t")[1]


def test_sizeof_of_a_call_inside_a_generic_lambda_is_refused_still() -> None:
    """Only a parameter's own size is answered at run; the size of a call's result is no
    value's, and the refusal keeps its sentence."""
    source = (
        "void t() { const auto f = [](auto x) { return sizeof(h(x)); };"
        ' printf("%d\\n", (int)f(1.5)); }'
    )
    with pytest.raises(Refusal, match="sizeof of a type whose size"):
        translate(source, "t.C")


def test_a_call_inside_a_generic_lambda_keeps_the_run_s_dispatcher() -> None:
    """An argument that is the lambda's own ``auto`` parameter has no kind the fit rules
    can rank, so the call keeps the dispatcher: the run sees the value the call passes."""
    source = """
    #include <vector>
    const char *kind(int x) { return "int"; }
    template <class T> const char *kind(T x) { return "template"; }
    void t() {
        const auto tell = [](auto x) { return kind(x); };
        printf("%s %s\\n", tell(1), tell("one"));
    }
    """
    python = translate(source, "t.C")
    assert "kind(x)" in python
    assert "kind__" not in python.split("def t")[1]


def test_a_tstring_argument_is_dispatched_by_the_dialect_a_program_runs_in(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A dialect's string class fits a ``const char *`` parameter by the dialect's own
    promise, and the promise has to hold when the program runs, not only while it is
    translated: the session runs in its dialect.  ``StandardHypoTestInvDemo.C`` hands
    ``SetParameter`` a ``TString`` against four overloads, and the one ROOT picks by the
    class's own conversion was refused before the run kept the dialect."""
    source = """
    struct Tool {
       void SetParameter(const char *name, const char *value);
       void SetParameter(const char *name, int value);
    };
    void Tool::SetParameter(const char *name, const char *value) {
       printf("%s=%s\\n", name, value);
    }
    void Tool::SetParameter(const char *name, int value) {
       printf("%s=%d\\n", name, value);
    }
    void t() {
       Tool tool;
       TString where("res.root");
       tool.SetParameter("file", where);
       tool.SetParameter("count", 3);
    }
    """
    run_source(source, "t.C")
    assert "file=res.root\ncount=3" in capsys.readouterr().out


def test_a_kinematic_call_marks_its_float_arguments_as_single_precision(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Two float arguments fold against a float pi, as ROOT's Common_t does, while a call
    with no float argument keeps Python's doubles and its unmarked arguments."""
    source = """
    #include <cmath>
    using namespace ROOT::VecOps;
    void t() {
        const float c = M_PI;
        printf("%.17g %.17g %.17g\\n", (double)DeltaPhi(0.f, 2.f * c - 1.f),
               (double)DeltaPhi(0.f, 2.0), DeltaPhi(0.0, 1.0));
    }
    """
    run_source(source, "t.C", root=ROOT)
    assert capsys.readouterr().out == "-1 2 1\n"


def test_a_kinematic_call_hook_declines_qualified_and_explicit_template_calls() -> None:
    """The dialect's hook is for an unqualified call with no explicit template arguments;
    a qualified or explicit call is written as the library's own function is."""
    qualified = body("double x = std::DeltaPhi(0.f, 1.f);")
    assert "ROOT.std.DeltaPhi(f32(0.0), f32(1.0))" in qualified
    templated = body("double x = DeltaPhi<float>(0.f, 1.f);")
    assert "ROOT.DeltaPhi['float'](f32(0.0), f32(1.0))" in templated


def test_a_kinematic_call_in_a_derived_method_asks_the_object_first() -> None:
    """A method of a class deriving from a ROOT class looks the call up on the object through
    ``inherited`` before the library's own namespace."""
    python = translate(
        "class Derived : public TObject { void m() { double x = DeltaPhi(0.f, 1.f); } };",
        "t.C",
    )
    assert "inherited(self, 'DeltaPhi', ROOT)(float32(f32(0.0)), float32(f32(1.0)))" in python


def test_randomize_writes_the_seed_back_through_its_reference(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``Randomize(alpha, beta, seed)`` takes the seed by reference: the translated local is a
    cell so the Park-Miller state advances in the macro's own variable, as ROOT's does."""
    source = """
    #include <TMatrixD.h>
    #include <TVectorD.h>
    void t() {
        double seed = 12345;
        TMatrixD A(2, 2);
        A.Randomize(-100., 100., seed);
        TVectorD v(3);
        v.Randomize(-3.14159, 3.14159, seed);
        printf("%.17g %.17g %.17g %.17g %.17g\\n", A(0,0), A(1,1), v[0], v[2], seed);
    }
    """
    run_source(source, "t.C", root=ROOT)
    assert capsys.readouterr().out == (
        "-80.676694299498138 -92.824281004088789 -3.0690453259122643 "
        "1.669988616919819 1644515420\n"
    )


def test_a_default_capture_holds_a_loop_variables_value(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``[=]`` copies a loop variable when each lambda is made, as C++ does; without the
    copy every lambda reads the loop's last value, and TBufferMerger's parallel tree fill
    sums the wrong entries."""
    source = """
    #include <functional>
    #include <vector>
    void t() {
        std::vector<std::function<int()>> fs;
        for (int i = 0; i < 3; ++i) { fs.push_back([=]() { return i; }); }
        printf("%d %d %d\\n", fs[0](), fs[1](), fs[2]());
    }
    """
    assert printed(capsys, source) == "0 1 2\n"
