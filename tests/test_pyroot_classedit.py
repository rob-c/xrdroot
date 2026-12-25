"""``TClassEdit``: how a type name is spelled - ``ResolveTypedef``, which writes each typedef in
a name as the type it stands for.

The cases are roottest's own. ``meta/naming/execCheckNaming.C`` prints
``@name@ --> @TClassEdit::ResolveTypedef(name)@`` for a typedef of the standard namespace, and
``meta/naming/execResolveTypedef.cxx`` walks the same name with its ``const``, its pointers and
its references in every order, holding the answer to changing nothing else about the spelling.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.cppstd.cells import Cell
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core import interpmeta, reflection
from xrdroot.pyroot.core.classedit import FunctionSplitInfo, TClassEdit, TSplitType
from xrdroot.pyroot.core.strings import TString


@pytest.fixture(autouse=True)
def _restored_typedefs() -> Iterator[None]:
    """A test may add the typedef a roottest header declares, and leaves the tables as they were."""
    kept = dict(reflection.TYPEDEFS)
    held = dict(interpmeta.REGISTERED_TYPEDEFS)
    yield
    reflection.TYPEDEFS.clear()
    reflection.TYPEDEFS.update(kept)
    interpmeta.REGISTERED_TYPEDEFS.clear()
    interpmeta.REGISTERED_TYPEDEFS.update(held)


def test_a_typedef_is_written_as_the_type_it_stands_for():
    """``execCheckNaming``: ``Something_t``, a typedef the standard namespace declared, resolves
    to ``std::Something`` when it is written without that namespace, and a name that is already
    the type - or that is no typedef at all - comes back as it was written."""
    reflection.TYPEDEFS["std::Something_t"] = "std::Something"
    expect(
        (TClassEdit.ResolveTypedef("const Something_t&"), "const std::Something&"),
        (TClassEdit.ResolveTypedef("const std::Something&"), "const std::Something&"),
        (TClassEdit.ResolveTypedef("const string&"), "const string&"),
        (TClassEdit.ResolveTypedef("A<B>[2]"), "A<B>[2]"),
        (TClassEdit.ResolveTypedef("X<A<B>[2]>"), "X<A<B>[2]>"),
    )


def test_a_resolution_changes_the_names_and_nothing_else_about_the_spelling():
    """``execResolveTypedef``: the ``const``, the pointers and the references keep the places
    they were written in, and the spaces between them, while ROOT's 64-bit integers come back as
    ROOT's own names for them whichever keyword stood for them.

    A template's arguments are resolved too, unless the caller's second form says they are not -
    ROOT leaves them as written when ``resolveTemplateArgs`` is false.
    """
    expect(
        (TClassEdit.ResolveTypedef("const Int_t&"), "const int&"),
        (TClassEdit.ResolveTypedef("const Int_t*"), "const int*"),
        (TClassEdit.ResolveTypedef("const Int_t *&"), "const int *&"),
        (TClassEdit.ResolveTypedef("const Int_t*const&"), "const int*const&"),
        (TClassEdit.ResolveTypedef("const Int_t* const &"), "const int* const &"),
        (TClassEdit.ResolveTypedef("const long long&"), "const Long64_t&"),
        (TClassEdit.ResolveTypedef("const Long64_t* const  &"), "const Long64_t* const  &"),
        (TClassEdit.ResolveTypedef("unsigned long long"), "ULong64_t"),
        (TClassEdit.ResolveTypedef("vector<Int_t>"), "vector<int>"),
        (TClassEdit.ResolveTypedef("vector<Int_t>", False), "vector<Int_t>"),
    )


def test_a_resolution_can_be_written_into_a_string_as_well_as_handed_back():
    """ROOT's other form takes the ``std::string`` to write through - here a ``TString``, or the
    cell a translated local is - and answers the name it wrote there as well."""
    written = TString("")
    expect(
        (TClassEdit.ResolveTypedef("const Int_t&", written), "const int&"),
        (str(written), "const int&"),
    )
    cell = Cell("")
    TClassEdit.ResolveTypedef("Int_t", cell)
    assert cell.value == "int"


def _split(decl: str) -> tuple[str, str, str, list[str], list[str]]:
    """``SplitFunction``'s answer as the five parts ROOT's ``FunctionSplitInfo`` holds."""
    info = FunctionSplitInfo()
    assert TClassEdit.SplitFunction(decl, info) is True
    return (
        info.fReturnType,
        info.fScopeName,
        info.fFunctionName,
        info.fFunctionTemplateArguments,
        info.fFunctionParameters,
    )


def test_a_function_declaration_is_split_into_the_parts_root_names() -> None:
    """``SplitFunction`` on ``gtest/core/foundation/testClassEdit``'s ``SplitFunc`` and
    ``SplitFuncErrors``: the return type and the scope are what is left of the name before the
    function's own, a template's arguments go in their own list, and a declaration C++ would
    refuse - ``:::``, ``(foo``, ``a:b:c:d`` - is still split rather than failed."""
    expect(
        (_split(""), ("", "", "", [], [])),
        (_split("bar"), ("", "", "bar", [], [])),
        (_split("bar()"), ("", "", "bar", [], [])),
        (_split("foo bar"), ("foo", "", "bar", [], [])),
        (_split("foo bar baz()"), ("foo bar", "", "baz", [], [])),
        (_split("foo:"), ("", "", "foo:", [], [])),
        (_split(":foo"), ("", "", ":foo", [], [])),
        (_split(":::"), ("", "", ":", [], [])),
        (_split("a:::b"), ("", "a", ":b", [], [])),
        (_split("a:b:c:d"), ("", "", "a:b:c:d", [], [])),
        (_split("foo("), ("", "", "foo", [], [])),
        (_split("(foo"), ("", "", "", [], [])),
        (_split("foo)"), ("", "", "foo)", [], [])),
        (
            _split("unsigned int f(int,std::string)"),
            ("unsigned int", "", "f", [], ["int", "std::string"]),
        ),
        (
            _split("std::vector<int> f<T>(T, T)"),
            ("std::vector<int>", "", "f", ["T"], ["T", "T"]),
        ),
        (_split("void Template1<int>::func(int)"), ("void", "Template1<int>", "func", [], ["int"])),
        (
            _split("void Template1<int>::func<int>(int)"),
            ("void", "Template1<int>", "func", ["int"], ["int"]),
        ),
        (_split("cls::memfun"), ("", "cls", "memfun", [], [])),
        (_split("void cls::memfun()"), ("void", "cls", "memfun", [], [])),
        (_split("function<>()"), ("", "", "function", [""], [])),
        (_split("foo(int)x"), ("", "", "foo", [], ["int"])),
        (_split("void f(int) const"), ("void", "", "f", [], ["int"])),
        (_split("a<"), ("", "", "a", [], [])),
        (_split("f<int>x"), ("", "", "f", ["int"], [])),
    )


def test_a_declaration_is_split_the_way_root_s_own_test_reads_it() -> None:
    """``SplitFunc``'s harder rows: the scope ends at the last ``::`` outside every bracket, so
    ``foo`` is ``fgh``'s member in ``cde``, and a ``>`` written inside a template argument's
    comparison closes none of them - ``(i > 2 ? 3 : 4)`` is one argument, whole."""
    expect(
        (
            _split("abc<xyz>::bar<foo> cde::fgh<ijk>::foo<bar>"),
            ("abc<xyz>::bar<foo>", "cde::fgh<ijk>", "foo", ["bar"], []),
        ),
        (_split("ret fgh<(i > 2 ? 3 : 4)>()"), ("ret", "", "fgh", ["(i > 2 ? 3 : 4)"], [])),
        # An array's own brackets are brackets like any other: the space in ``int a[3]``
        # separates nothing, and the ``[2]`` of a parameter keeps its comma whole.
        (_split("void f(int a[3])"), ("void", "", "f", [], ["int a[3]"])),
        (_split("void f(int[2], char)"), ("void", "", "f", [], ["int[2]", "char"])),
        (
            _split("ret foo<a, b, c<d>, e = f<g>, h, ...>()"),
            ("ret", "", "foo", ["a", "b", "c<d>", "e = f<g>", "h", "..."], []),
        ),
        (
            _split(
                "bar< foo(x::y), long long>                 "
                "cde::fgh<ijk<x(y)>::bar>::foo<bar(a<b(c)>)>"
                "(a::b<c::d<e::f(g::h)>*>::i j = k(l,m<n,p::o<q(r)>>))"
            ),
            (
                "bar< foo(x::y), long long>",
                "cde::fgh<ijk<x(y)>::bar>",
                "foo",
                ["bar(a<b(c)>)"],
                ["a::b<c::d<e::f(g::h)>*>::i j = k(l,m<n,p::o<q(r)>>)"],
            ),
        ),
        (
            _split(
                "someNamespace::someClass< std::function<void (sometype&)> >::FunctionName"
                "(std::function<void (someothertype&)>)"
            ),
            (
                "",
                "someNamespace::someClass< std::function<void (sometype&)> >",
                "FunctionName",
                [],
                ["std::function<void (someothertype&)>"],
            ),
        ),
    )


def test_a_names_arguments_are_split_where_root_s_own_brackets_close() -> None:
    """``TSplitType``: the arguments of ``std::conditional<(1 < 32), int, float>`` are split at the
    commas outside its parentheses - a ``>`` written inside them closes nothing - and the
    ``Foo`` of ``Foo<int[3]>`` is one argument, brackets and all, as the oracle answers."""
    conditional = TClassEdit.TSplitType("std::conditional<(1 < 32), int, float>", 0)
    assert conditional.fElements == ["std::conditional", "(1<32)", "int", "float", ""]
    array = TClassEdit.TSplitType("Foo<int[3]>", 0)
    assert array.fElements == ["Foo", "int[3]", ""]


def test_a_name_written_over_several_lines_is_shortened_as_root_shortens_it() -> None:
    """``ShortType`` on the spelling ``gtest``'s ``MultiLineName`` hands it: the newlines and the
    tab are white space like any other, every ``std`` is dropped, and two closing brackets are
    never written together - ROOT answers ``Bar::Ref<vector<int> > >`` for the outermost pair."""
    written = (
        "Foo<\n  std::vector<int>, std::vector<float>,\n\tunsigned int,\n"
        "  Bar ::Ref<std::vector<int>>>"
    )
    assert TClassEdit.ShortType(written, TClassEdit.kLong64 | TClassEdit.kDropStd) == (
        "Foo<vector<int>,vector<float>,unsigned int,Bar::Ref<vector<int> > >"
    )


def test_a_member_handed_to_root_reads_as_a_pointer_and_is_written_the_same_way() -> None:
    """``GetNameForIO``: a ``unique_ptr<T>`` member is read as a ``T*``, whatever its own
    ``const``, pointers and references were, and so is one inside a standard container - but
    not one written with its ``std``, and not one a pointer is taken of."""
    for written, read in [
        ("unique_ptr<const T>", "T*"), ("unique_ptr<const T*>", "T*"),
        ("unique_ptr<const T* const*>", "T*"), ("unique_ptr<T * const>", "T*"),
        ("unique_ptr<T * const**const**&* const>", "T*"),
        ("vector<unique_ptr<T> >", "vector<T*>"),
        ("vector<unique_ptr<const T> >", "vector<const T*>"),
        ("unique_ptr<T>", "T*"), ("unique_ptr<int>", "int*"), ("unique_ptr<int*>", "int*"),
        ("unique_ptr<T**>", "T*"), ("unique_ptr<const int*>", "int*"),
        ("unique_ptr<int const* const>", "int*"), ("unique_ptr<T&>", "T*"),
        ("map<int,unique_ptr<T> >", "map<int,T*>"),
        ("unique_ptr<unique_ptr<T> >", "unique_ptr<T>*"),
        ("const unique_ptr<T>", "T*"),
        ("unique_ptr<T>*", "unique_ptr<T>*"),
        ("vector<unique_ptr<T>*>", "vector<unique_ptr<T>*>"),
        ("vector<T*>", "vector<T*>"), ("vector<const T*> ", "vector<const T*> "),
        ("std::vector<std::unique_ptr<int> >", "std::vector<std::unique_ptr<int> >"),
        # The layout name is asked for from the normalised spelling, which has dropped the
        # `std::`; this one still sees it, so it answers what was written.
        ("std::unique_ptr<TH1>", "std::unique_ptr<TH1>"),
        ("A<unique_ptr<T>>", "A<unique_ptr<T> >"),
    ]:  # fmt: skip
        assert TClassEdit.GetNameForIO(written) == read


def test_root_is_told_whether_the_name_it_reads_did_change() -> None:
    """``GetNameForIO(name, mode, hasChanged)``: the ``bool*`` ROOT's third argument is set when
    the name came back different, and left alone when the caller passed nothing."""
    changed = Cell(False)
    assert TClassEdit.GetNameForIO("unique_ptr<T>", 0, changed) == "T*"
    assert bool(changed.value) is True
    changed = Cell(True)
    assert TClassEdit.GetNameForIO("vector<T*>", 0, changed) == "vector<T*>"
    assert bool(changed.value) is False
    assert TClassEdit.GetNameForIO("vector<T*>") == "vector<T*>"  # fmt: skip


def test_a_container_is_named_positive_and_asked_about_negative() -> None:
    """``IsSTLCont``/``UnderlyingIsSTLCont``: the kind a spelling is, positive when the name is
    asked for and negative when the allocator is - the sign ROOT's callers read - while a
    pointer to a container is a container not to be tested either way."""
    for name, (without, with_allocator) in [
        ("vector", (1, -1)), ("list", (2, -2)), ("deque", (-3, -3)), ("map", (-4, -4)),
        ("multimap", (-5, -5)), ("set", (-6, -6)), ("multiset", (-7, -7)),
        ("bitset", (-8, -8)), ("forward_list", (-9, -9)), ("unordered_set", (-10, -10)),
        ("unordered_multiset", (-11, -11)), ("unordered_map", (-12, -12)),
        ("unordered_multimap", (-13, -13)),
    ]:  # fmt: skip
        spelled = "bitset<3>" if name == "bitset" else f"{name}<int>"
        expect(
            (TClassEdit.IsSTLCont(spelled, 0), without),
            (TClassEdit.IsSTLCont(spelled, 1), with_allocator),
            (TClassEdit.UnderlyingIsSTLCont(spelled), abs(without)),
        )
    for other in ["array<int,3>", "pair<int,int>", "string", "RVec<int>"]:
        expect(
            (TClassEdit.IsSTLCont(other, 0), 0),
            (TClassEdit.UnderlyingIsSTLCont(other), 0),
        )
    expect(
        (TClassEdit.IsSTLCont("vector<int, MyAlloc<int> >", 0), 1),
        (TClassEdit.IsSTLCont("vector<int, MyAlloc<int> >", 1), -1),
        (TClassEdit.IsSTLCont("vector<int>*", 1), 1),
        (TClassEdit.IsSTLBitset("bitset<3>"), True),
        (TClassEdit.IsSTLBitset("vector<int>"), False),
    )


def test_a_container_kind_is_a_bare_name_and_its_arguments_are_counted() -> None:
    """``STLKind`` takes the name ROOT has already split off a type, so a full spelling is no
    kind at all; ``STLArgs`` is ROOT's own count of the arguments each kind's name carries."""
    for bare, kind in [
        ("vector", 1), ("list", 2), ("deque", 3), ("map", 4), ("multimap", 5), ("set", 6),
        ("multiset", 7), ("forward_list", 9), ("unordered_set", 10), ("unordered_map", 12),
        ("pair", 0), ("Foo", 0), ("", 0), ("RVec", 0), ("string", 0), ("array", 0),
        ("vector<int>", 0),
    ]:  # fmt: skip
        assert TClassEdit.STLKind(bare) == kind
    for kind, arguments in {
        0: 1, 1: 1, 2: 1, 3: 1, 4: 3, 5: 3, 6: 2, 7: 2, 8: 1, 9: 1, 10: 3, 11: 3, 12: 4,
        13: 4, 14: 1, 15: 32, 300: 101, 365: 80,
    }.items():  # fmt: skip
        assert TClassEdit.STLArgs(kind) == arguments


class _Elements:
    """The ``std::vector<std::string>`` ROOT writes a split into, as far as the writer of one
    needs it: emptied first, then one element pushed for each part."""

    def __init__(self) -> None:
        self.held = ["stale"]

    def clear(self) -> None:
        self.held.clear()

    def push_back(self, element: str) -> None:
        self.held.append(element)


def test_a_spelling_is_split_at_its_outermost_brackets() -> None:
    """``GetSplit``: the name, each of its outermost arguments and what follows its closing
    bracket, with an empty string last - into the vector ROOT writes through, which keeps
    nothing of what it held before, and into the count a nested ``::member`` is reported by."""
    for spelled, parts, nested in [
        ("vector<int>", ["vector", "int", ""], 0),
        ("map<int,int>", ["map", "int", "int", ""], 0),
        ("pair<int,double>", ["pair", "int", "double", ""], 0),
        ("int", ["", "int", ""], 0), ("TObject", ["", "TObject", ""], 0),
        ("vector<vector<int> >", ["vector", "vector<int>", ""], 0),
        ("std::vector<int>::iterator", ["std::vector", "int", "::iterator", ""], 2),
        ("vector<int, std::allocator<int> >", ["vector", "int", "std::allocator<int>", ""], 0),
        ("array<int,3>", ["array", "int", "3", ""], 0),
        ("Foo<Bar<int>>", ["Foo", "Bar<int>", ""], 0),
        ("vector<Long_t>", ["vector", "Long_t", ""], 0),
        ("map<Long64_t,vector<Long_t> >", ["map", "Long64_t", "vector<Long_t>", ""], 0),
    ]:  # fmt: skip
        output = _Elements()
        location = Cell(0)
        assert TClassEdit.GetSplit(spelled, output, location) == parts
        expect(
            (output.held, parts),
            (location.value, nested),
            (TSplitType(spelled).fNestedLocation, nested),
        )


def test_a_split_type_answers_the_parts_it_was_split_into() -> None:
    """``TSplitType``: the spelling as given, its own elements, its nested location, and the
    questions ROOT asks of it - a ``::iterator`` is in a container even where ``IsSTLCont``
    answers nothing, and a pair's ``::first_type`` is nested further still."""
    expect(
        (TClassEdit.GetSplit("vector<int", None, 7), ["vector", "int", ""]),
        (
            TClassEdit.GetSplit("std::vector<std::pair<int,double> >", mode=800),
            ["vector", "std::pair<int,double>", ""],
        ),
        (TClassEdit.GetUniquePtrType("unique_ptr<int"), "int"),
    )
    kept = TSplitType("vector<int> const")
    expect(
        (kept.fName, "vector<int> const"),
        (kept.fNestedLocation, 0),
        (len(kept.fElements), 3),
        (kept.fElements[1], "int"),
        (kept.IsInSTL(), 1),
        (kept.IsTemplate(), True),
        (kept.IsSTLCont(), 1),
    )
    pair_first = TSplitType("pair<int,int>::first_type")
    expect(
        (pair_first.fNestedLocation, 3),
        (pair_first.IsInSTL(), 0),
        (pair_first.IsSTLCont(), 0),
        (TSplitType("vector<int>::iterator").IsInSTL(), 1),
        (TSplitType("TObject").IsInSTL(), 0),
        (TSplitType("TObject").IsTemplate(), False),
    )
    answer = TString("")
    kept.ShortType(answer, 0)
    assert str(answer) == "vector<int>"


def test_a_name_is_shortened_the_way_the_mode_a_macro_passed_asks() -> None:
    """``ShortType``: a trailing star goes when ``kDropTrailStar`` is asked for, a type's own
    ``const`` goes unless ``kKeepOuterConst`` is, and a constant pointer keeps its ``const``
    against the star - in that order, which is ROOT's."""
    for spelled, mode, short in [
        ("vector<int> *", 0, "vector<int>*"), ("vector<int> *", 1, "vector<int>"),
        ("vector<int> *", 1024, "vector<int>*"), ("vector<int>*", 1, "vector<int>"),
        ("int* const", 0, "int*"), ("int* const", 1, "int"), ("int* const", 1024, "int*const"),
        ("const int* const", 0, "int*"), ("const int* const", 1, "int"),
        ("const int* const", 1024, "const int*const"),
        ("vector<int> const", 0, "vector<int>"), ("vector<int> const", 1, "vector<int>"),
        ("vector<int> const", 1024, "const vector<int>"),
        ("set<int,less<int>>", 32, "set<int>"), ("set<int,less<int>>", 2, "set<int,less<int> >"),
        ("map<int,long,less<int> >", 32, "map<int,long>"), ("vector<", 0, "vector<>"),
        # a dictionary's own spelling of a type carries the rest of the declaration after it
        ("map<int,float>, std::less<int> >", 0, "map<int,float>"),
        ("map<int,float>, std::less<int> >", 32, "map<int,float>"),
        ("vector<int>::iterator", 0, "vector<int>::iterator"),
    ]:  # fmt: skip
        assert TClassEdit.ShortType(spelled, mode) == short


def test_a_spelling_is_tidied_and_its_sixty_four_bit_integers_renamed() -> None:
    """``CleanType`` collapses the white space a name was written over and writes ROOT's
    ``tail`` through empty; ``GetLong64_Name`` renames the two ``long long`` spellings and
    nothing else."""
    tail = TString("held")
    expect(
        (TClassEdit.CleanType("unsigned\nint"), "unsigned int"),
        (TClassEdit.CleanType("\n Foo<\n  int\n>"), "Foo<int>"),
        (TClassEdit.CleanType("  int "), "int"),
        (TClassEdit.CleanType("a  b"), "a b"),
        (TClassEdit.CleanType("a & b"), "a&b"),
        (TClassEdit.CleanType("int", 0, tail), "int"),
        (str(tail), ""),
    )
    for spelled, renamed in [
        ("long long", "Long64_t"), ("unsigned long long", "ULong64_t"), ("long", "long"),
        ("unsigned long", "unsigned long"), ("int", "int"), ("Long_t", "Long_t"),
        ("Long64_t", "Long64_t"), ("ULong64_t", "ULong64_t"), ("long long*", "Long64_t*"),
        ("const long long", "const Long64_t"),
    ]:  # fmt: skip
        assert TClassEdit.GetLong64_Name(spelled) == renamed


def test_the_predicates_answer_for_the_classes_they_are_about() -> None:
    """The one-line questions ROOT's own code asks of a spelling: which of the standard
    library's classes it names, whether it is a pair or a ``unique_ptr`` or a template at all,
    whether it is a ``vector<bool>``, and what a ``unique_ptr`` holds."""
    for spelled, standard in [
        ("vector", True), ("map", True), ("string", True), ("std::string", True),
        ("pair", True), ("RVec", False),
    ]:  # fmt: skip
        assert TClassEdit.IsStdClass(spelled) is standard
    expect(
        (TClassEdit.IsStdPair("pair<int,int>"), True),
        (TClassEdit.IsStdPair("std::pair<int,int>"), True),
        (TClassEdit.IsStdPair("vector<int>"), False),
        (TClassEdit.IsUniquePtr("unique_ptr<int>"), True),
        (TClassEdit.IsUniquePtr("shared_ptr<int>"), False),
        (TClassEdit.GetUniquePtrType("unique_ptr<int>"), "int"),
        (TClassEdit.IsTemplate("vector<int>"), True),
        (TClassEdit.IsTemplate("TObject"), False),
        (TClassEdit.IsVectorBool("vector<bool>"), True),
        (TClassEdit.IsVectorBool("vector<int>"), False),
        (TClassEdit.IsVectorBool("deque<bool>"), False),
        (TClassEdit.IsArtificial("int"), False),
        (TClassEdit.IsArtificial("@artificial"), True),
        (TClassEdit.IsInterpreterDetail("__gnu_cxx::__normal_iterator<int*,vector<int> >"), False),
    )


def test_a_name_loses_its_scope_and_gains_the_standard_library_s() -> None:
    """``GetUnqualifiedName`` keeps a spelling's arguments and drops what is in front of its
    own name; ``InsertStd`` puts ``std::`` in front of a standard name and of nothing else."""
    for spelled, unqualified in [
        ("std::vector<int>::iterator", "iterator"), ("int", "int"),
        ("vector<int>", "vector<int>"), ("ns::A::B<int>", "B<int>"), ("::A", "A"),
    ]:  # fmt: skip
        assert TClassEdit.GetUnqualifiedName(spelled) == unqualified
    for spelled, inserted in [
        ("vector<int>", "std::vector<int>"), ("Foo<int>", "Foo<int>"),
        ("map<int,int>", "std::map<int,int>"), ("string", "std::string"),
        ("TObject", "TObject"), ("std::vector<int>", "std::vector<int>"),
    ]:  # fmt: skip
        assert TClassEdit.InsertStd(spelled) == inserted


def test_a_complex_is_recognised_only_written_as_one() -> None:
    """``GetComplexType``: which ``EComplexType`` a spelling is, and nothing for a pointer to
    one, a ``const`` one, or one whose brackets were written with spaces in them."""
    expect(
        (TClassEdit.GetComplexType("complex<double>"), TClassEdit.kComplexDouble),
        (TClassEdit.GetComplexType("std::complex<float>"), TClassEdit.kComplexFloat),
        (TClassEdit.GetComplexType("complex<int>"), TClassEdit.kComplexInt),
        (TClassEdit.GetComplexType("complex<long>"), TClassEdit.kComplexLong),
        (TClassEdit.GetComplexType("complex<short>"), TClassEdit.kComplexNone),
        (TClassEdit.GetComplexType("complex<double>*"), TClassEdit.kComplexNone),
        (TClassEdit.GetComplexType("const complex<double>"), TClassEdit.kComplexNone),
        (TClassEdit.GetComplexType("complex < double >"), TClassEdit.kComplexNone),
    )


def test_a_default_allocator_comparator_hasher_and_predicate_are_recognised() -> None:
    """``IsDefAlloc``/``IsDefComp``/``IsDefHash``/``IsDefPred``: is this the standard library's
    own default for these keys? A ``less<>`` and an ``equal_to<>`` name no key at all, so
    neither is the default of any."""
    expect(
        (TClassEdit.IsDefAlloc("class std::allocator<float>", "float"), True),
        (TClassEdit.IsDefAlloc("std::allocator<std::pair<K,V>>", "K", "V"), True),
        (TClassEdit.IsDefAlloc("std::allocator<int>", "long"), False),
        (TClassEdit.IsDefAlloc("std::allocator<int>"), False),
        (TClassEdit.IsDefAlloc("MyAlloc<int>", "int"), False),
        (TClassEdit.IsDefComp("std::less<int>", "int"), True),
        (TClassEdit.IsDefComp("std::less<>", "std::string"), False),
        (TClassEdit.IsDefComp("std::less<int>", "long"), False),
        (TClassEdit.IsDefComp("std::greater<int>", "int"), False),
        (TClassEdit.IsDefHash("std::hash<int>", "int"), True),
        (TClassEdit.IsDefHash("std::equal_to<int>", "int"), False),
        (TClassEdit.IsDefPred("std::equal_to<int>", "int"), True),
        (TClassEdit.IsDefPred("std::less<int>", "int"), False),
        (TClassEdit.IsDefPred("std::equal_to<>", "int"), False),
    )


def test_a_typeid_s_own_spelling_is_read_back_and_a_mangled_name_is_refused() -> None:
    """``DemangleTypeIdName``: a translated ``typeid`` carries the spelling the translator wrote,
    which is the name ROOT's demangling arrives at; anything else - and a mangled name asking
    for ``DemangleName`` - is refused in a sentence saying what to write instead."""
    from pycxx.std.typeinfo import typeid_dynamic

    code = Cell(-1)
    assert TClassEdit.DemangleTypeIdName(typeid_dynamic(0, "int"), code) == "int"
    assert code.value == 0
    assert TClassEdit.DemangleTypeIdName(typeid_dynamic(0, "vector<int>")) == "vector<int>"
    with pytest.raises(UnsupportedFeatureError, match=r"no type a translated typeid"):
        TClassEdit.DemangleTypeIdName("int", code)
    with pytest.raises(UnsupportedFeatureError, match=r"does not demangle an Itanium name"):
        TClassEdit.DemangleName("_ZN3Foo3barEv")


def test_an_array_s_shape_is_read_off_its_spelling() -> None:
    """``GetStdArrayProperties``: the type of the values into the buffer, how many dimensions
    into the count, and each one's size into the maximum-index array, outermost first - and
    nothing at all for a spelling that is no ``array``.

    An array of arrays holds one, so each front is taken in turn; five nestings is where ROOT's
    walk stops, leaving the sixth front's own name in the buffer and the count one past it.
    """
    assert TClassEdit.GetStdArrayProperties("int", TString(""), [0] * 5, Cell(0)) is False
    written, sizes, count = TString(""), [0] * 5, Cell(0)
    assert TClassEdit.GetStdArrayProperties("array<int,3>", written, sizes, count) is True
    expect(
        (str(written), "int"),
        (sizes[:1], [3]),
        (count.value, 1),
    )
    written, sizes, count = TString(""), [0] * 5, Cell(0)
    assert TClassEdit.GetStdArrayProperties(
        "array<array<A<array<int,6>>,4>,3>", written, sizes, count
    )
    expect((str(written), "A<array<int,6> >"), (sizes[:2], [3, 4]), (count.value, 2))
    written, sizes, count = TString(""), [0] * 5, Cell(0)
    assert TClassEdit.GetStdArrayProperties(
        "array<array<array<array<array<array<int,6>,5>,4>,3>,2>,1>", written, sizes, count
    )
    expect((str(written), "array"), (sizes, [1, 2, 3, 4, 5]), (count.value, 6))


def test_a_name_registered_as_a_class_is_normalised_the_way_root_registers_it() -> None:
    """``GetNormalizedName``: ROOT's own test's rows - the ``class`` inside a template argument
    goes with the default allocator it was written on (issue 6607), an ``_Atomic(`` keeps its
    prefix (issue 18643) and one that never closes is refused, as ROOT refuses it."""
    for spelled, normal in [
        ("std::vector<float, class std::allocator<float>>", "vector<float>"),
        ("std::vector<int, std::allocator<int>>::iterator", "vector<int>::iterator"),
        ("int const", "const int"),
        ("vector<Data<int const> >", "vector<Data<const int> >"),
        ("_Atomic(map<string, TObjArray* >*)", "_Atomic(map<string,TObjArray*>*)"),
    ]:  # fmt: skip
        assert TClassEdit.GetNormalizedName(spelled) == normal
    written = TString("")
    assert TClassEdit.GetNormalizedName(written, "int const") == "const int"
    assert str(written) == "const int"
    with pytest.raises(RuntimeError, match=r"opens an _Atomic"):
        TClassEdit.GetNormalizedName("_Atomic(map<string, TObjArray* >*")


def test_a_container_written_out_in_full_normalises_to_the_arguments_that_matter() -> None:
    """``GetNormalizedName``'s own rows past ROOT's issue 18654: an ``unordered_map`` spelled with
    the hasher, the predicate and the allocator the standard library would have chosen
    normalises to its key and value alone - for the ``__cxx11`` spelling of ``basic_string`` and
    the plain one - and each of them is dropped from the position it actually stands at, so a
    ``less`` over a key it is not the default for keeps the allocator behind it."""
    basic = "std::basic_string<char, std::char_traits<char>, std::allocator<char> >"
    for key in (basic, "std::__cxx11::" + basic.removeprefix("std::")):
        spelled = (
            f"std::unordered_map<{key}, char, std::hash<{key} >, std::equal_to<{key} >,"
            f" std::allocator<std::pair<{key} const, char> > >"
        )
        assert TClassEdit.GetNormalizedName(spelled) == "unordered_map<string,char>"
    expect(
        (
            TClassEdit.GetNormalizedName("std::unordered_map<int,char,std::hash<int>>"),
            "unordered_map<int,char>",
        ),
        (
            TClassEdit.GetNormalizedName("std::unordered_map<int,char,std::less<int>>"),
            "unordered_map<int,char,less<int> >",
        ),
        (
            TClassEdit.GetNormalizedName(
                "std::unordered_set<int,std::hash<int>,std::equal_to<int>,std::allocator<int>>"
            ),
            "unordered_set<int>",
        ),
        (
            TClassEdit.GetNormalizedName(
                "unordered_multimap<int,char,std::hash<int>,std::equal_to<int>,"
                "std::allocator<std::pair<const int,char>>>"
            ),
            "unordered_multimap<int,char>",
        ),
        (
            TClassEdit.GetNormalizedName("set<int,std::less<int>,std::allocator<int>>"),
            "set<int>",
        ),
        (TClassEdit.GetNormalizedName("set<char,std::less<int>>"), "set<char,less<int> >"),
        (
            TClassEdit.GetNormalizedName(
                "map<int,int,std::less<int>,std::allocator<std::pair<const int,int>>>"
            ),
            "map<int,int>",
        ),
        (
            TClassEdit.GetNormalizedName("map<int,int,std::greater<int>>"),
            "map<int,int,greater<int> >",
        ),
    )


def test_a_typedef_a_session_declared_resolves_the_way_an_interpreters_does() -> None:
    """``ResolveTypedef`` and ``GetNormalizedName`` on aliases a session declared itself: a
    ``typedef const int mytype_t`` a macro wrote is a name an interpreter keeps, so it resolves
    to ``const int`` afterwards, and a ``using MyMap = std::map<…,MyAlloc>`` normalises to the
    ``map`` it stands for - which is what ROOT's own test asks of both."""
    ROOT.gInterpreter.Declare("typedef const int mytype_t;")
    ROOT.gInterpreter.Declare("typedef const int cmytype_t;")
    expect(
        (TClassEdit.ResolveTypedef("mytype_t"), "const int"),
        (TClassEdit.ResolveTypedef("cmytype_t"), "const int"),
    )
    ROOT.gInterpreter.Declare(
        "struct MyAlloc {}; using MyMap = std::map<int,int,std::less<int>,MyAlloc>;"
    )
    assert TClassEdit.GetNormalizedName("MyMap") == "map<int,int,less<int>,MyAlloc>"
    ROOT.gInterpreter.Declare(
        "using MyMapDefault = std::map<int,int,std::less<int>,"
        "std::allocator<std::pair<const int,int>>>;"
    )
    assert TClassEdit.GetNormalizedName("MyMapDefault") == "map<int,int>"
    assert TClassEdit.EModType(1 << 6) == TClassEdit.kDropComparator


def test_the_flags_and_the_container_kinds_are_root_s_own_numbers() -> None:
    """A macro writes the mode it wants as a number, so every bit has to be the one ROOT gives
    it - ``ShortType(name, 1186)`` means what ROOT means by it."""
    expect(
        (TClassEdit.kNone, 0),
        (TClassEdit.kDropTrailStar, 1 << 0),
        (TClassEdit.kDropDefaultAlloc, 1 << 1),
        (TClassEdit.kDropAlloc, 1 << 2),
        (TClassEdit.kInnerClass, 1 << 3),
        (TClassEdit.kInnedMostClass, 1 << 4),
        (TClassEdit.kDropStlDefault, 1 << 5),
        (TClassEdit.kDropComparator, 1 << 6),
        (TClassEdit.kDropAllDefault, 1 << 7),
        (TClassEdit.kLong64, 1 << 8),
        (TClassEdit.kDropStd, 1 << 9),
        (TClassEdit.kKeepOuterConst, 1 << 10),
        (TClassEdit.kResolveTypedef, 1 << 11),
        (TClassEdit.kDropPredicate, 1 << 12),
        (TClassEdit.kDropHash, 1 << 13),
        (TClassEdit.kNotSTL, 0),
        (TClassEdit.kVector, 1),
        (TClassEdit.kBitSet, 8),
        (TClassEdit.kForwardlist, 9),
        (TClassEdit.kUnorderedMap, 12),
        (TClassEdit.kROOTRVec, 14),
        (TClassEdit.kEnd, 15),
        (TClassEdit.kAny, 300),
        (TClassEdit.kString, 365),
        (TClassEdit.kComplexNone, 0),
        (TClassEdit.kComplexLong, 4),
    )
