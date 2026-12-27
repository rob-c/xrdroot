"""A local whose scope end C++ acts on, where the same is reached by other spellings.

``TFile f("x.root", "RECREATE")`` in a block closes the file as the block ends; so does
``auto p = T::Make()`` when ``T::Make`` is a *qualified static* call and the dialect says what
it gives back - which is how ``RNTupleWriter::Recreate``'s writer writes its file where the
macro's block ends. ``tests/test_pyroot_ntuple_destruct.py`` checks what that does.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source


def body(source: str) -> str:
    text = translate("void t() {\n" + source + "\n}\n", "t.C")
    compile(text, "t.C", "exec")
    return text


def test_a_block_scoped_file_is_closed_as_the_block_ends():
    text = body('{\nTFile f("x.root", "RECREATE");\n}\nprintf("after\\n");')
    expect(
        ("try:" in text, True),
        ("finally:" in text, True),
        ("f._destruct()" in text, True),
    )


@pytest.mark.parametrize(
    "kind, axis",
    [
        ("TProfile", "2, 0, 2"),
        ("TProfile2D", "2, 0, 2, 2, 0, 2"),
        ("TProfile3D", "2, 0, 2, 2, 0, 2, 2, 0, 2"),
    ],
)
def test_a_profile_local_leaves_the_directory_as_its_block_ends(
    kind: str, axis: str, capfd: pytest.CaptureFixture[str]
) -> None:
    source = (
        f"void t() {{\n{{\n{kind} p(\"p\", \"\", {axis});\n"
        'printf("%s\\n", gDirectory->FindObject("p") ? "kept" : "gone");\n}\n'
        'printf("%s\\n", gDirectory->FindObject("p") ? "kept" : "gone");\n}\n'
    )
    run_source(source, "t.C", root=ROOT)
    assert capfd.readouterr().out == "kept\ngone\n"


def test_a_writer_a_qualified_static_call_gives_back_is_let_go_as_its_block_ends():
    text = body(
        '{\nauto w = RNTupleWriter::Recreate(RNTupleModel::Create(), "rs", "x.root");\n'
        "w->Fill();\n}\n"
    )
    expect(
        ("w._destruct()" in text, True),
        # the call is still made once, and the writer is not a value the translator copies
        (text.count("RNTupleWriter.Recreate"), 1),
    )


def test_the_translation_of_that_block_runs_and_closes_the_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = (
        "void t() {\n{\n"
        "auto model = RNTupleModel::Create();\n"
        'model->MakeField<std::int32_t>("value");\n'
        'auto w = RNTupleWriter::Recreate(std::move(model), "rs", "held.root");\n'
        "w->Fill();\n}\n}\n"
    )
    text = translate(source, "t.C")
    namespace: dict[str, object] = {}
    exec(compile(text, "t.C", "exec"), namespace)
    namespace["t"]()
    expect(((tmp_path / "held.root").stat().st_size > 0, True))


def test_calc_reads_a_value_out_without_printing_it(capsys):
    """ROOT's ``Calc`` is silent where ``ProcessLine`` echoes the value it comes to."""
    ROOT.gInterpreter.Calc("1+2")
    expect((capsys.readouterr().out, ""))
    ROOT.gInterpreter.ProcessLine("2+3")
    expect((capsys.readouterr().out, "(int) 5\n"))


@pytest.mark.parametrize("expression", ["1+2", "(Double_t) 3 / 2"])
def test_calc_gives_the_value_back(expression):
    expect((ROOT.gInterpreter.Calc(expression), eval(expression.replace("(Double_t) ", ""))))


def test_an_array_of_objects_is_destroyed_as_its_scope_ends(tmp_path, monkeypatch):
    """``A a[3]`` in a block destroys three times at the closing brace, as C++ does."""
    source = (
        "struct A { static int n; A(){n++;} ~A(){n--;} };\n"
        "int A::n = 0;\n"
        "int count() {\n{\nA a[3];\n}\nreturn A::n;\n}\n"
    )
    text = translate(source, "a.C")
    namespace: dict[str, object] = {}
    exec(compile(text, "a.C", "exec"), namespace)
    expect((namespace["count"](), 0), ("a._destruct()" in text, True))


def test_a_pointer_owning_an_array_of_objects_destroys_them_as_its_scope_ends():
    """``std::make_unique<A[]>(n)`` builds n of them and the pointer destroys them."""
    text = body(
        '{\nstd::make_unique<A[]>(3);\n}\n'
    ) if False else translate(
        "struct A { static int n; A(){n++;} ~A(){n--;} };\n"
        "int A::n = 0;\n"
        "int count() {\n{\nauto a = std::make_unique<A[]>(3u);\n}\nreturn A::n;\n}\n",
        "b.C",
    )
    namespace: dict[str, object] = {}
    exec(compile(text, "b.C", "exec"), namespace)
    expect((namespace["count"](), 0), ("make=A" in text, True))


def test_an_array_of_numbers_has_no_destructor_to_run():
    text = body("{\nint a[3];\na[0] = 1;\n}\nprintf(\"after\\n\");")
    expect(("_destruct()" in text, False))


def test_an_array_of_arrays_is_destroyed_row_by_row():
    """``A a[2][2]`` destroys four times: each row is an array of objects in its own right."""
    text = translate(
        "struct A { static int n; A(){n++;} ~A(){n--;} };\n"
        "int A::n = 0;\n"
        "int count() {\n{\nA a[2][2];\n}\nreturn A::n;\n}\n",
        "c.C",
    )
    namespace: dict[str, object] = {}
    exec(compile(text, "c.C", "exec"), namespace)
    expect((namespace["count"](), 0), (text.count("a._destruct()"), 1))


def test_letting_an_array_of_objects_go_twice_leaves_it_empty():
    from xrdroot.cppstd.objects import ObjectArray

    made: list = []

    class Held:
        def _destruct(self) -> None:
            made.append(1)

    held = ObjectArray([Held(), Held()])
    held._destruct()
    held._destruct()
    # an element that says nothing of a destructor - a number, or one never built - is left
    # alone, and an array already emptied has nothing to walk
    ObjectArray([None, 7])._destruct()
    ObjectArray()._destruct()
    expect((len(made), 2), (len(held), 0))


def test_a_pointer_owning_an_array_of_numbers_is_an_array_of_zeros():
    """``std::make_unique<int[]>(2)`` is two ints, which the caller writes into."""
    text = translate(
        "int total() {\nauto a = std::make_unique<int[]>(2u);\na[0] = 42;\na[1] = 7;\n"
        "return a[0] + a[1];\n}\n",
        "d.C",
    )
    namespace: dict[str, object] = {}
    exec(compile(text, "d.C", "exec"), namespace)
    expect((namespace["total"](), 49), ("array('int', 2)" in text, True))


def test_a_smart_pointer_holding_a_file_closes_it_as_the_scope_ends():
    """``std::unique_ptr<TFile> f{TFile::Open(...)}`` is the ``TFile`` itself here, so the file
    is written where the scope ends - not when the process does, which would leave a program
    that reads the file back in the same run reading a file that is not there yet."""
    for declaration in (
        'std::unique_ptr<TFile> f{TFile::Open("x.root", "RECREATE")};',
        'std::unique_ptr<TFile> f(TFile::Open("x.root", "RECREATE"));',
        'auto f = std::unique_ptr<TFile>(TFile::Open("x.root", "RECREATE"));',
        'std::shared_ptr<TFile> f{TFile::Open("x.root", "RECREATE")};',
    ):
        text = body("{\n" + declaration + "\n}\nprintf(\"after\\n\");")
        assert "finally:" in text, declaration
        assert "f._destruct()" in text, declaration


def test_a_run_of_destructible_locals_shares_one_guard_whatever_its_length():
    """A run of declarations shares one ``try``/``finally``: C++ runs all their destructors
    at the same scope end, in reverse construction order, and nesting one guard per
    declaration is deeper than that meaning - a run of twenty-six ``ofstream`` locals nests
    past the number of blocks Python's own compiler accepts in a function, and ROOT's own
    data-model-evolution test declares that many (``test2.cxx``'s control files)."""
    declared = "\n".join(f'std::ofstream o{i:02}("l{i:02}.txt");' for i in range(30))
    text = body(declared + '\nprintf("in\\n");')
    compile(text, "t.C", "exec")
    expect((text.count("finally:"), 1), (text.count("try:"), 1))
    first, last = text.index("o00._destruct()"), text.index("o29._destruct()")
    expect((first > last, True))  # reverse construction order, as C++ destroys them


OWNING = """
void fill(bool own, bool array) {
   TList l; TObjArray a;
   l.SetOwner(own); a.SetOwner(own);
   TH1F *h = new TH1F("owned_h", "h", 10, 0, 1);
   if (array) a.Add(h); else l.Add(h);
   if (own) return;
   printf("%d %d ", l.GetSize(), a.GetEntries());
}
void t() {
   for (int i = 0; i < 4; i++) {
      fill(i % 2 == 0, i / 2);
      printf("%d %s\\n", i, gDirectory->FindObject("owned_h") ? "kept" : "gone");
      delete gDirectory->FindObject("owned_h");
   }
   TList *l = new TList; l->SetOwner(); l->Add(new TH1F("owned_k", "k", 1, 0, 1)); delete l;
   printf("%s\\n", gDirectory->FindObject("owned_k") ? "kept" : "gone");
}
"""


def test_a_collection_that_owns_its_objects_takes_them_with_it(capfd):
    """Where a local one's scope ends, however it ends, and where one is deleted - as ROOT
    6.40.04 printed: a histogram a collection does not own is still in its directory."""
    run_source(OWNING, "t.C", root=ROOT)
    lines = capfd.readouterr().out.splitlines()
    assert lines == ["0 gone", "1 0 1 kept", "2 gone", "0 1 3 kept", "gone"]


PAGE_REF = """
void t() {
   ROOT::Internal::RPageAllocatorHeap allocator;
   ROOT::Internal::RPagePool pool;
   auto page = allocator.NewPage(2, 2);
   page.GrowUnchecked(2);
   ROOT::Internal::RPage::RClusterInfo clusterInfo(1, 2);
   page.SetWindow(0, clusterInfo);
   {
      auto pageRef = pool.RegisterPage(page,
         ROOT::Internal::RPagePool::RKey{1, std::type_index(typeid(float))});
      printf("%d ", pageRef.Get().IsNull());
   }
   printf("%d\\n", pool.GetPage(
      ROOT::Internal::RPagePool::RKey{1, std::type_index(typeid(float))}, 1).Get().IsNull());
}
"""


LOCAL_INDEX = """
void t() {
   ROOT::Internal::RPageAllocatorHeap allocator;
   ROOT::Internal::RPagePool pool;
   auto page = allocator.NewPage(1, 10);
   page.GrowUnchecked(10);
   ROOT::Internal::RPage::RClusterInfo clusterInfo(2, 40);
   page.SetWindow(50, clusterInfo);
   auto registered =
      pool.RegisterPage(page, ROOT::Internal::RPagePool::RKey{1, std::type_index(typeid(void))});
   printf("%d %d %d\\n",
      pool.GetPage(ROOT::Internal::RPagePool::RKey{1, std::type_index(typeid(void))},
         ROOT::RNTupleLocalIndex(2, 15)).Get().IsNull(),
      pool.GetPage(ROOT::Internal::RPagePool::RKey{1, std::type_index(typeid(void))},
         ROOT::RNTupleLocalIndex(0, 15)).Get().IsNull(),
      pool.GetPage(ROOT::Internal::RPagePool::RKey{1, std::type_index(typeid(void))},
         55).Get().GetGlobalRangeFirst());
}
"""


def test_a_page_reference_a_pool_gives_out_is_released_as_its_scope_ends(capfd):
    """roottest's ``ntuple_pages.cxx``: ``auto pageRef = pool.RegisterPage(...)`` is a C++ local,
    and ROOT's ``~RPageRef`` gives the page back - so the second look-up finds no page while the
    block held one, which is what makes the reference's going out of scope visible at all."""
    text = translate(PAGE_REF, "t.C")
    expect(("pageRef._destruct()" in text, True))
    run_source(PAGE_REF, "t.C", root=ROOT)
    expect((capfd.readouterr().out, "0 1\n"))


def test_a_page_is_found_by_the_cluster_and_the_place_inside_it(capfd):
    """``RPagePool::GetPage``'s ``RNTupleLocalIndex`` overload, as ``ntuple_pages.cxx`` uses it: a
    page of ten elements whose window starts at global 50 in a cluster starting at 40 holds local
    elements 10 to 19, so index 15 of cluster 2 is in it, index 15 of cluster 0 is not, and a
    global index still finds it too."""
    run_source(LOCAL_INDEX, "t.C", root=ROOT)
    expect((capfd.readouterr().out, "0 1 50\n"))


def test_a_page_reference_without_its_destructor_is_refused_by_name(monkeypatch):
    """The page reference is a class of the reader's storage, so a translator that reaches a
    scope's end has to find ``_destruct`` on it - as roottest's ``Pages.Pool`` says when it is
    missing: ``'RPageRef' object has no attribute '_destruct'``."""
    from pycxx.errors import MacroError
    from pyrootfile.rntuple.pages import RPageRef

    monkeypatch.delattr(RPageRef, "_destruct")
    with pytest.raises(MacroError, match="'RPageRef' object has no attribute '_destruct'"):
        run_source(PAGE_REF, "t.C", root=ROOT)


def test_a_raw_file_reader_is_destroyed_as_its_scope_ends():
    """Both a stack ``RRawFileCurl`` and a ``unique_ptr<RRawFileNetXNG>`` close at the brace."""
    direct = body('{\nRRawFileCurl f("http://example.org/a.root");\n}\n')
    expect(("finally:" in direct, True), ("f._destruct()" in direct, True))
    smart = translate(
        "using ROOT::Internal::RRawFileNetXNG;\n"
        "void t() {\n{\nauto f = std::make_unique<RRawFileNetXNG>("
        '"root://example.org//a.root");\n}\n}\n',
        "t.C",
    )
    expect(("finally:" in smart, True), ("f._destruct()" in smart, True))
