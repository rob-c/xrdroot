"""C++ expressions, as the Python each becomes: pointers, addresses, stores, casts."""

from __future__ import annotations

import pytest

from xrdroot.pycint import Refusal, translate


def body(source: str) -> str:
    text = translate("void t() {\n" + source + "\n}\n", "t.C")
    compile(text, "t.C", "exec")
    return text


def method(source: str) -> str:
    text = translate("struct S { int fN; S *fNext; S &Self() {\n" + source + "\n} };", "t.C")
    compile(text, "t.C", "exec")
    return text


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ("double a[3]; double *p = a + 1;", "p = pointer_moved(a, 1)"),
        ("int *q = nullptr; int *r = q + 2;", "r = pointer_moved(q, 2)"),
        ('std::string s = "a" + name;', "s = 'a' + cstr(ROOT.name)"),
        ("bool n = p == NULL;", "n = ROOT.p is None"),
        ("double r = x / y; int m = x % y;", "r = div(ROOT.x, ROOT.y)"),
        ("double f = 7.5; double g = f % 2;", "fmod(f, 2)"),
        ("auto v = *it;", "v = deref(ROOT.it)"),
        ("TTreeReaderValue<float> px(r, \"px\"); double s = *px + *px;",
         "s = f32(px.__deref__() + px.__deref__())"),
        ("ROOT::RVecD p{1., 2.}; auto g = p[p > 1 && abs(p) < 2];",
         "g = p[(p > 1) & (cabs(p) < 2)]"),
        ("RVecF p; auto g = p > 1 || p < 0;", "g = (p > 1) | (p < 0)"),
        ("ROOT::RVecD p; double h = 1; auto k = p * h; bool ok = h > 1 && h < 2;",
         "ok = bool(h > 1 and h < 2)"),
        ("ROOT::RVecD p; std::cout << p << std::endl;", "cout << p << endl"),
        ("struct P { int x; TH1F h; }; P o; int *px = &o.x; TH1F *ph = &o.h;", "ph = o.h"),
        ('int *p = nullptr; int *same = &*p; auto *s = &"abc";', "same = p"),
        ("TVirtualPad **pad = &gPad;", "pad = ROOT.gPad"),
        ("int *e = &v[0];", "e = ItemRef(ROOT.v, 0)"),
        ("int *f = &v.front();", "f = ItemRef(ROOT.v, 0)"),
        ("int *g = &v.at(2);", "g = ItemRef(ROOT.v, 2)"),
        (
            "int i = 0; int x = a[i]++; int y = o.n++; int *p = nullptr; int z = (*p)++;",
            "z = postinc(ItemRef(p, 0), 1)",
        ),
        ("int x = a[i]++;", "x = int(postinc(ItemRef(ROOT.a, ROOT.i), 1))"),
        ("int y = o.n--;", "y = int(postinc(AttrRef(ROOT.o, 'n'), -1))"),
        (
            "int *p = nullptr; int x = 0; x = p[0] = 1; x = *p = 3;",
            "x = set_attr(ItemRef(p, 0), 'value', 3)",
        ),
        ("int x = 0; x = a[0] = 2; x = o.n = 4;", "x = int(set_attr(ROOT.o, 'n', 4))"),
        ("w.import(x);", "getattr(ROOT.w, 'import')(ROOT.x)"),
        ('std::string s = "abc"; int c = s[0];', "c = char_at(s, 0)"),
        ("TH1F *h = dynamic_cast<TH1F *>(o);", "h = dynamic_cast(ROOT.TH1F, ROOT.o)"),
        ("const char *c = (const char *)ts;", "c = char_pointer(ROOT.ts)"),
        ("double d = Double_t{2};", "d = 2.0"),
        ("int x = y ? 1 : throw 2;", "throw(2)"),
        ('std::string *s = new std::string("x");', "s = heap_object(str('x'))"),
        ("bool b; float f; double d; char c; TH1F *h;", "b = False"),
        ("int k = 5; int m = -k + ~k + +k;", "m = -k + ~k + +k"),
        ("unsigned u = 3; unsigned v = u << 2; unsigned w = u >> 1;", "v = u << 2"),
        ("bool ok = !h; bool bad = !x;", "bad = not ROOT.x"),
        ("TH1F *h = nullptr; bool ok = !h; if (h && !h->IsZombie()) {}", "if h is not None and"),
        # 8 bytes into an object is no object here: refused as it runs unless the offset is 0
        ("TH1F *h = nullptr; h = (TH1F *)(((char *)h) - 8);", "h = byte_offset(h, -(8))"),
    ],
)
def test_expressions_become_the_python_that_does_the_same(source: str, fragment: str) -> None:
    assert fragment in body(source)


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ("return *this;", "return self"),
        ("S *me = this; return *me;", "me = self"),
        ("int *p = &fN; return *this;", "p = AttrRef(self, 'fN')"),
        ("int x = fN++; return *this;", "x = postinc(AttrRef(self, 'fN'), 1)"),
        ("int y = 0; y = fN = 2; return *this;", "y = set_attr(AttrRef(self, 'fN'), 'value', 2)"),
        ("fNext->fN = 1; return *fNext;", "self.fNext.fN = 1"),
    ],
)
def test_a_methods_members_are_its_objects(source: str, fragment: str) -> None:
    assert fragment in method(source)


@pytest.mark.parametrize(
    ("source", "why"),
    [
        ("int x = a.*p;", r"t.C:2: the operator \.\*"),
        ("int x = a <=> b;", "the operator <=>"),
        ('const char *s = "abc"; const char *t = s - 1;', r"pointer arithmetic on a char\*"),
        ("double a[3]; double *p = a - 1;", r"pointer arithmetic on a double\[\]"),
        ("TH1F *hs[2]; TH1F **p = hs + 1;", r"pointer arithmetic on a TH1F\* is"),
        # the bytes of numbers, unlike an object's, are not one Python object to stand on
        ("double *d = nullptr; char *c = ((char *)d) - 8;", r"pointer arithmetic on a char\*"),
        ("std::ifstream in[2]; if (in[0] >> x) {}", "from a stream that is not a variable"),
        ("int x = f()++;", "changing this in the middle of an expression"),
        ("int x = gCount++;", "changing this in the middle of an expression"),
        ("int n = sizeof(TUnlaidOut);", "sizeof of a type whose size"),
        ("int a = (delete p, 0);", "delete inside an expression"),
        ("char *p = text(); p[0] *= 2;", r"changing a character through a char\* with \*="),
        ("char *p = text(); char c = *p--;", r"moving a char\* back with --"),
        ("char *p = text(); p = p - 1;", r"pointer arithmetic on a char\*"),
    ],
)
def test_what_has_no_python_that_does_the_same_is_refused(source: str, why: str) -> None:
    with pytest.raises(Refusal, match=why):
        body(source)


def test_an_explicit_destructor_call_on_a_library_object_deletes_it() -> None:
    assert "delete(ROOT.h)" in body("h->~TH1F();")


def test_a_character_of_a_string_passed_by_value_is_refused() -> None:
    with pytest.raises(Refusal, match="changing one character of a string in place"):
        translate("void f(std::string s) { s[0] = 'x'; }", "t.C")


def test_address_of_compound_assignment_borrows_the_cell() -> None:
    import xrdroot.pyroot as ROOT
    from xrdroot.pycint.execute import run_source

    cpp = """
    int f() {
        int a = 1;
        int* r = &a;
        int* p = &(a += 2);
        return *r + *p + a;
    }
    """
    assert run_source(cpp, "f.C", (), root=ROOT) == 9


def test_address_of_prefix_increment_borrows_the_cell() -> None:
    import xrdroot.pyroot as ROOT
    from xrdroot.pycint.execute import run_source

    cpp = """
    int f() {
        int a = 1;
        int* r = &a;
        int* q = &(++a);
        return *r + *q + a;
    }
    """
    assert run_source(cpp, "f.C", (), root=ROOT) == 6


def test_address_of_an_unaddressable_update_is_refused() -> None:
    with pytest.raises(Refusal, match="destination is addressable"):
        body("int a = 1; int* p = &(a += 2); return *p;")


def test_address_of_dereference_compound_assignment_borrows_the_pointer() -> None:
    import xrdroot.pyroot as ROOT
    from xrdroot.pycint.execute import run_source

    cpp = """
    int f() {
        int b = 1;
        int* p = &b;
        int* q = &(*p += 2);
        return *q + *p;
    }
    """
    assert run_source(cpp, "f.C", (), root=ROOT) == 6


def test_address_of_an_unaddressable_prefix_increment_is_refused() -> None:
    with pytest.raises(Refusal, match="destination is addressable"):
        body("int a = 1; int* q = &(++a); return *q;")


def test_address_of_class_pointer_compound_assignment_is_refused() -> None:
    cpp = (
        "struct S { int v; S& operator+=(int o) { v += o; return *this; } };\n"
        "void f() { S s; s.v = 1; S* p = &s; S* q = &(*p += 5); }\n"
    )
    with pytest.raises(Refusal, match="destination is addressable"):
        translate(cpp, "t.C")


def test_a_standard_typedef_written_as_a_call_is_the_scalar_cast_it_is():
    """``std::size_t(3.7)`` is C++'s conversion to the type the typedef names - 3, and not a
    call of a name the runtime has no ``size_t`` for - and ``uint8_t(300)`` is 44."""
    assert "= u64(3.7)" in body("double d = std::size_t(3.7);")
    assert "= 44" in body("double b = uint8_t(300);")


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        # Two arguments is no cast, so the name stays the runtime's namespace's.
        ("std::size_t a = std::size_t(1, 2);", "ROOT.std.size_t(1, 2)"),
        # A template argument list is no cast either.
        ("std::size_t<int> a = std::size_t<int>(1);", "ROOT.std.size_t['int'](1)"),
        # And a name that is no typedef of the standard's is the runtime's own call.
        ("double a = std::sqrt(4.0);", "sqrt(4.0)"),
    ],
)
def test_a_call_of_something_that_is_no_standard_typedef_stays_a_call(
    source: str, fragment: str
) -> None:
    assert fragment in body(source)


def test_a_members_bytes_are_written_through_the_offset_it_starts_at() -> None:
    """``*(int *)(((char *)obj) + off) = v`` writes the member that starts at ``off`` - ROOT's
    ``datamodelevolution`` fills a class that way, a member at a time - and reading the same bytes
    gives it back. An offset no member starts at is refused rather than written into the middle of
    the object."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.cells import ObjectBytes, byte_offset
    from xrdroot.pycint.execute import run_source

    run_source("struct OffsetsWrite { int n; double x; };", "t.C", root=ROOT)
    made = ROOT.OffsetsWrite()
    byte_offset(made, 0)[0] = 7
    byte_offset(made, 8)[0] = 2.5
    assert (made.n, made.x) == (7, 2.5)
    assert byte_offset(made, 0)[0] == 7 and byte_offset(made, 8)[0] == 2.5
    with pytest.raises(ValueError, match="is not the start of a member"):
        ObjectBytes(made, 4)
    with pytest.raises(TypeError, match="read at the member that starts there"):
        byte_offset(made, 0)[1]
    with pytest.raises(TypeError, match="written at the member that starts there"):
        byte_offset(made, 0)[1] = 3
    assert byte_offset(made, 0).n == 7  # another name is the object's own
    assert "ObjectBytes(" in repr(byte_offset(made, 0))
    # an array member and a ``TString`` member are laid out too - ROOT's ``Plain`` puts ``int
    # arr[3]`` at 72 and its ``TString`` at 128 - so their bytes at 0 are theirs, not the object's
    run_source("struct BytesProbe { int n[2]; };", "t.C", root=ROOT)
    run_source("struct TextProbe { TString s; };", "t.C", root=ROOT)
    assert isinstance(byte_offset(ROOT.BytesProbe(), 0), ObjectBytes)
    assert isinstance(byte_offset(ROOT.TextProbe(), 0), ObjectBytes)
    # an offset of 0 that names no member is the object: a base class at its start, which is what
    # ``TObject`` is in a class of a macro's - its own members begin after the base
    run_source("class BaseProbe : public TObject { public: int k; };", "t.C", root=ROOT)
    assert isinstance(byte_offset(ROOT.BaseProbe(), 0), ROOT.BaseProbe)


def test_a_pointer_to_an_objects_bytes_is_the_object_stepped_to_its_member() -> None:
    """``(char *)&obj + off`` is the object's bytes at ``off``, and ``(char *)`` of a ``void *`` is
    the same address - ROOT's ``datamodelevolution`` fills a class through both - while a ``char *``
    of its own is a C string and stays one."""
    from xrdroot.pycint import translate

    source = """
    struct Bytes { int n; double x; };
    void t(Bytes *p, void *v) {
      int off = 8;
      *(int *)(((char *)p) + 0) = 1;
      *(double *)(((char *)v) + off) = 2.0;
      const char *s = (const char *)p;
      char *q = (char *)s + 1;
      (void)q;
    }
    """
    text = translate(source, "t.C")
    assert "byte_offset(p, (0))[0] = 1" in text
    assert "byte_offset(v, (off))[0] = 2.0" in text


def test_a_members_offset_type_is_declared_so_the_sum_is_no_string() -> None:
    """``*(int *)(((char *)obj) + member->GetOffset()) = v`` is how a macro fills a class a member
    at a time, and the offset's type is what keeps that sum an address: with no type the emitter
    reads ``+`` as a string concatenation and wraps the offset in ``cstr``."""
    from xrdroot.pycint import translate

    source = """
    void fill(void *obj, TDataMember *m) {
      *(int *)(((char *)obj) + m->GetOffset()) = 7;
      Int_t kind = m->GetDataType()->GetType();
      const char *name = m->GetTrueTypeName();
    }
    """
    text = translate(source, "t.C")
    assert "byte_offset(obj, (m.GetOffset()))[0] = 7" in text
    assert "cstr(m.GetOffset())" not in text


def test_a_members_true_type_name_is_text_to_print(capsys) -> None:
    """``out << member->GetTrueTypeName()`` writes the name whether or not there is one: ROOT's
    is a ``const char *``, and of text that may be changed no more than of any other."""
    from xrdroot.pycint.execute import run_source
    from xrdroot.pycxx.runtime.namespace import DECLARED

    run_source(
        """
    struct TrueNamed { int m_a; ClassDef(TrueNamed, 1) };
    void true_names(std::ostream &out) {
      TIter next(TClass::GetClass("TrueNamed")->GetListOfDataMembers());
      TDataMember *member = (TDataMember *)next();
      out << member->GetTrueTypeName() << " " << member->GetName() << endl;
    }
    void true_names_told() { true_names(cout); }
    """,
        "t.C",
    )
    DECLARED["true_names_told"]()
    assert capsys.readouterr().out == "int m_a\n"


def test_an_address_stepped_twice_names_the_members_member() -> None:
    """``(char *)&obj.nest + 8`` is ``&obj.nest.y``: a macro walks into a class-typed member's own
    layout, which is how roottest's generator fills ``ClassAIns m_d`` inside ``ClassA``."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.cells import byte_offset
    from xrdroot.pycint.execute import run_source

    run_source(
        "struct StepInner { int x; double y; }; struct StepOuter { int k; StepInner nest; };",
        "t.C",
        root=ROOT,
    )
    outer = ROOT.StepOuter()
    inside = byte_offset(outer, 8)  # ``nest``, after ``k``
    byte_offset(inside, 8)[0] = 2.5  # ``nest.y``, after ``nest.x``
    assert outer.nest.y == 2.5
    assert byte_offset(inside, 0)[0] == 0  # ``nest.x`` is still its own


def test_a_union_puts_every_member_at_its_start() -> None:
    """A union's members all begin where the union does, so every one of them starts at 0 - which
    is ROOT's offset for them too, and what ``(char *)&u + 0`` names."""
    import xrdroot.pyroot as ROOT
    from xrdroot.pycint.execute import run_source

    run_source("union Choice { int i; double d; char c; };", "t.C", root=ROOT)
    offsets = {
        one.GetName(): one.GetOffset()
        for one in ROOT.TClass.GetClass("Choice").GetListOfDataMembers()
    }
    assert offsets == {"i": 0, "d": 0, "c": 0}


def test_an_address_stepped_past_a_member_of_no_known_class_is_the_object_s_own_bytes() -> None:
    """``(char *)&obj.a + 4`` where ``a`` is an ``int`` is ``(char *)obj + 4``: the sum is the
    object's own bytes, and a member of the object's class starting there is what it names."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.cells import byte_offset
    from xrdroot.pycint.execute import run_source

    run_source("struct Flat { int a; int b; int c; };", "t.C", root=ROOT)
    flat = ROOT.Flat()
    byte_offset(byte_offset(flat, 0), 4)[0] = 9  # ``(char *)&flat.a + 4`` is ``flat.b``
    assert flat.b == 9


def test_only_a_char_pointer_holding_an_address_is_moved_by_bytes() -> None:
    """C++ keeps an address and a string in one type; what tells them apart is the initialiser.

    ``char *ele = (char *)obj`` and ``char *ele = *(char **)cell`` hold an object's address, so
    ``ele -= n`` is byte arithmetic - roottest's ``Dumper.h`` steps one back to the base class's
    part before it dumps the object there - while ``char *p = text()`` holds the characters, which
    have nothing behind them and stay refused.
    """
    import pytest

    from xrdroot.pycint import translate

    of_object = translate(
        "void f(void *obj) { char *ele = (char *)obj; ele -= 8; }", "t.C"
    )
    assert "byte_offset(ele, -(8))" in of_object
    of_cell = translate(
        "void f(TIter *it) { char *ele = *(char **)it; ele -= 8; }", "t.C"
    )
    assert "byte_offset(ele, -(8))" in of_cell
    without_a_cast = translate(
        "void f(char **pp) { char *ele = *pp; ele -= 8; }", "t.C"
    )
    assert "byte_offset(ele, -(8))" in without_a_cast
    unsigned = translate("void f(unsigned char *b) { char *c = (unsigned char *)b; }", "t.C")
    assert "byte_offset" not in unsigned  # bytes are not text and not an object's address
    with pytest.raises(Exception, match="pointer arithmetic on a char"):
        translate("void f(TString *s) { char *p = s->Data(); p -= 1; }", "t.C")


def test_the_rest_of_a_stream_is_read_the_same_way_wherever_it_is_written() -> None:
    """``std::string(std::istreambuf_iterator<char>(f), ...)`` is the rest of ``f``, and C++ lets
    it be written in a declaration or an assignment - roottest's ``Dumper.h`` does the second.
    """
    from xrdroot.pycint import translate

    source = (
        "void f(const char *name) { std::ifstream in(name); std::string s;"
        " s = std::string(std::istreambuf_iterator<char>(in),"
        " std::istreambuf_iterator<char>()); }"
    )
    text = translate(source, "t.C")
    assert "stream_rest(in_)" in text
    assert "istreambuf_iterator" not in text


def test_an_objects_address_is_stepped_as_the_object() -> None:
    """``char_pointer(obj)`` is ``(char *)obj``: stepping it by a member's offset steps the object,
    which is what a walker that hands an address on expects."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.cells import ObjectAddress, byte_offset
    from xrdroot.pycint.execute import run_source

    run_source("struct StepMe { int a; double b; };", "t.C", root=ROOT)
    made = ROOT.StepMe()
    byte_offset(ObjectAddress(made), 8)[0] = 2.5
    assert made.b == 2.5



#: A weight worked out from an integer of the macro's own, and again from what a histogram
#: answers - whose type the translation is not told.
LIBRARY_SUM = r"""
void library_sum() {
   TH1D h("h_library_sum", "", 20, 0, 20);
   int agree = 0;
   for (int i = 0; i < 20; i++) {
      h.SetBinContent(i + 1, i);
      double typed = 0.1 + i * 0.03;
      if (typed == 0.1 + h.GetBinContent(i + 1) * 0.03) agree++;
   }
   printf("%d\n", agree);
   h.SetDirectory(0);
}
"""


@pytest.mark.parametrize("fuses", [True, False])
def test_a_librarys_call_in_a_multiply_add_is_fused_as_a_number_of_the_macros_own(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], fuses: bool
) -> None:
    """Compiled, both sums are one fused multiply-add on arm64 and neither is on x86-64, so
    they agree on each; the translation does not know what ``GetBinContent`` returns, and
    fused the one it could type alone - 0.43 one way and 0.42999999999999994 the other."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd import contraction
    from xrdroot.pycint.execute import run_source

    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    assert 'fmuladd_any(h.GetBinContent(i + 1), 0.03, 0.1, "c+a*b")' in translate(
        LIBRARY_SUM, "library_sum.C"
    )
    run_source(LIBRARY_SUM, "library_sum.C", root=ROOT)
    assert capsys.readouterr().out == "20\n"
