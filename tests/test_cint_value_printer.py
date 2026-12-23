"""``gInterpreter->ToString``: ROOT's value printer, which a macro may ask of a value.

ROOT's own unit test ``readerarray_iterator`` prints a ``TTreeReaderArray`` before the
reader is at an entry, which is ROOT-11006: cling read the array and crashed. The
translated program must print something and go on.
"""

from __future__ import annotations

import xrdroot.pyroot  # noqa: F401 - the ROOT a translated program runs against
from xrdroot.pycint.execute import run_source

#: The C++ of that case, with the printed text compared rather than thrown away.
PROGRAM = r"""
#include <vector>
void printer() {
   std::vector<int> v{1, 2, 3};
   TTree t("a", "b");
   t.Branch("v", "v", &v);
   t.Fill();
   TTreeReader r(&t);
   TTreeReaderArray<int> rv(r, "v");
   printf("%s\n", gInterpreter->ToString("TTreeReaderArray<int>", &rv).c_str());
   r.Next();
   printf("%s\n", gInterpreter->ToString("TTreeReaderArray<int>", &rv).c_str());
}
"""


def test_a_reader_array_is_printed_before_the_reader_is_at_an_entry(
    capsys,
) -> None:
    """Printing a value reads nothing the program has not read: a reader at no entry prints
    as itself, and once it has one its elements are printed in braces as cling writes them."""
    run_source(PROGRAM, "printer.C")
    before, after = capsys.readouterr().out.splitlines()
    assert before.startswith("(TTreeReaderArray<int> &) @0x")
    assert after.startswith("(TTreeReaderArray<int> &) @0x")
    assert after.endswith("= { 1, 2, 3 }")


def test_a_pointer_to_no_object_is_printed_as_null(capsys) -> None:
    """``ToString(type, (void *)0)``: the null pointer, which cling writes ``nullptr``."""
    run_source(
        'void nothing() { printf("%s\\n", gInterpreter->ToString("TTree", 0).c_str()); }',
        "nothing.C",
    )
    assert capsys.readouterr().out == "(TTree *) nullptr\n"
