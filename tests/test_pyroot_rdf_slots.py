"""``DefineSlot`` and ``DefineSlotEntry`` with a macro's functions, called once an entry.

What the macro prints is what ROOT 6.40.04 prints for it.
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
