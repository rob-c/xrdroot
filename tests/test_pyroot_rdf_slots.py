"""``DefineSlot``, ``DefineSlotEntry`` and the two that replace a column, with a macro's
functions, called once an entry.

What each macro prints is what ROOT 6.40.04 prints for it.
"""

from __future__ import annotations

from xrdroot.pycint.execute import run_source

#: A column of each of ROOT's overloads: the slot and columns, the slot alone, the slot and
#: the entry with columns, and the slot and the entry alone; then names that are taken.
MACRO = r"""
void slots() {
   ROOT::RDataFrame df(5);
   auto d = df.Define("x", "rdfentry_ * 2")
              .DefineSlot("a", [](unsigned int slot, ULong64_t x) { return x + slot + 1; }, {"x"})
              .DefineSlot("b", [](unsigned int slot) { return slot + 10; })
              .DefineSlotEntry("c", [](unsigned int slot, ULong64_t entry, ULong64_t x) {
                 return entry * 100 + x + slot; }, {"x"})
              .DefineSlotEntry("e", [](unsigned int slot, ULong64_t entry) {
                 return double(entry) / 2 + slot; });
   for (auto v : d.Take<ULong64_t>("a")) std::cout << " " << v;
   std::cout << std::endl;
   for (auto v : d.Take<unsigned int>("b")) std::cout << " " << v;
   std::cout << std::endl;
   for (auto v : d.Take<ULong64_t>("c")) std::cout << " " << v;
   std::cout << std::endl;
   for (auto v : d.Take<double>("e")) std::cout << " " << v;
   std::cout << std::endl;
   std::cout << *d.Filter("c > 100").Sum<ULong64_t>("c") << std::endl;
   try {
      d.DefineSlot("a", [](unsigned int slot) { return slot; });
   } catch (const std::runtime_error &e) {
      std::cout << e.what() << std::endl;
   }
   try {
      d.DefineSlotEntry("x", [](unsigned int slot, ULong64_t) { return slot; });
   } catch (const std::runtime_error &e) {
      std::cout << e.what() << std::endl;
   }
}
"""

#: The macro's output from ROOT 6.40.04.
PRINTED = """ 1 3 5 7 9
 10 10 10 10 10
 0 102 204 306 408
 0 0.5 1 1.5 2
1020
RDataFrame::DefineSlot: cannot define column "a". A column with that name has already \
been Define'd. Use Redefine to force redefinition.
RDataFrame::DefineSlotEntry: cannot define column "x". A column with that name has already \
been Define'd. Use Redefine to force redefinition.
"""


def test_a_macros_functions_are_given_the_slot_and_the_entry_as_root_gives_them(capsys):
    run_source(MACRO, "slots.C")
    assert capsys.readouterr().out == PRINTED


#: ``RedefineSlot`` and ``RedefineSlotEntry`` of each overload; the names ROOT's own columns
#: had when its frame was TDataFrame; and what ROOT refuses: a column that is not there, an
#: alias, a ``Range`` that is no span, and any ``Range`` while its threads are on.
REPLACING = r"""
void replaced() {
   ROOT::RDataFrame df(5);
   auto d = df.Define("x", [] { return 0; })
              .RedefineSlot("x", [](unsigned int slot) { return 42 + (int)slot; })
              .Define("y", "rdfentry_ * 2")
              .RedefineSlot("y", [](unsigned int slot, ULong64_t y) { return y + slot + 1; }, {"y"})
              .Define("z", "1.5")
              .RedefineSlotEntry("z", [](unsigned int slot, ULong64_t entry, double z) {
                 return entry * 100 + z + slot; }, {"z"})
              .Define("w", "0")
              .RedefineSlotEntry("w", [](unsigned int, ULong64_t entry) { return (int)entry - 1; });
   std::cout << *d.Max<int>("x") << std::endl;
   for (auto v : d.Take<ULong64_t>("y")) std::cout << " " << v;
   std::cout << std::endl;
   for (auto v : d.Take<double>("z")) std::cout << " " << v;
   std::cout << std::endl;
   for (auto v : d.Take<int>("w")) std::cout << " " << v;
   std::cout << std::endl;
   std::cout << *df.Range(1, 4).Max<ULong64_t>("tdfentry_") << " "
             << *df.Max<unsigned int>("tdfslot_") << " "
             << *df.Filter("tdfentry_ > 2").Count() << std::endl;
   try {
      d.RedefineSlot("nope", [](unsigned int slot) { return slot; });
   } catch (const std::runtime_error &e) {
      std::cout << e.what() << std::endl;
   }
   try {
      d.Alias("v", "x").RedefineSlotEntry("v", [](unsigned int slot, ULong64_t) { return slot; });
   } catch (const std::runtime_error &e) {
      std::cout << e.what() << std::endl;
   }
   try {
      df.Range(3, 2);
   } catch (const std::runtime_error &e) {
      std::cout << e.what() << std::endl;
   }
   ROOT::EnableImplicitMT(2);
   try {
      df.Range(2);
   } catch (const std::runtime_error &e) {
      std::cout << e.what() << std::endl;
   }
   ROOT::DisableImplicitMT();
   std::cout << *df.Range(2).Count() << std::endl;
}
"""

#: The macro's output from ROOT 6.40.04.
REPLACED = """42
 1 3 5 7 9
 1.5 101.5 201.5 301.5 401.5
 -1 0 1 2 3
3 0 2
RDataFrame::RedefineSlot: cannot redefine or vary column "nope". No column with that name \
was found in the dataset. Use Define to create a new column.
RDataFrame::RedefineSlotEntry: cannot redefine or vary column "v". An alias with that name, \
pointing to column "x", already exists. Aliases cannot be Redefined or Varied.
Range: stride must be strictly greater than 0 and end must be greater than begin.
Range was called with ImplicitMT enabled, but multi-thread is not supported.
2
"""


def test_a_macro_replaces_columns_with_functions_given_the_slot_as_root_does(capsys):
    run_source(REPLACING, "replaced.C")
    assert capsys.readouterr().out == REPLACED
