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

from pyrootsupport import expect
from xrdroot.cppstd.cells import Cell
from xrdroot.pyroot.core import reflection
from xrdroot.pyroot.core.classedit import TClassEdit
from xrdroot.pyroot.core.strings import TString


@pytest.fixture(autouse=True)
def _restored_typedefs() -> Iterator[None]:
    """A test may add the typedef a roottest header declares, and leaves the table as it was."""
    kept = dict(reflection.TYPEDEFS)
    yield
    reflection.TYPEDEFS.clear()
    reflection.TYPEDEFS.update(kept)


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
