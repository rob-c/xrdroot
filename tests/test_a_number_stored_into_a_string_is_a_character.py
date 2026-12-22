"""A number stored into a ``std::string`` field is the one character it names.

``ntuple_merger``'s ``ChangeCompressionMixed`` fills a ``std::string`` field with
``*fieldFoo = (char)(i + 'A')``, which C++ takes through ``std::string::operator=(char)``:
the entry is the one-character string, cut to a ``char`` as C++ cuts it.
"""

from __future__ import annotations

import xrdroot.pyroot as ROOT


def test_a_number_stored_into_a_string_field_is_the_character_it_names() -> None:
    model = ROOT.RNTupleModel.Create()
    text = model.MakeField['std::string']("text")
    text.value = ord("A")
    assert text.value == "A"
    # A ``char`` is eight bits, so a wider number is kept to the bits it has room for.
    text.value = 0x141
    assert text.value == "A"
    text.value = "written as text"
    assert text.value == "written as text"
    # A truth value is no character: only a number is.
    text.value = True
    assert text.value is True


def test_the_entries_a_string_field_is_filled_with_are_one_character_each(tmp_path) -> None:
    path = f"{tmp_path}/chars.root"
    model = ROOT.RNTupleModel.Create()
    text = model.MakeField['std::string']("text")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntuple", path)
    for i in range(3):
        text.value = ord("A") + i
        writer.Fill()
    writer.reset()
    reader = ROOT.RNTupleReader.Open("ntuple", path)
    view = reader.GetView['std::string']("text")
    assert [view(i) for i in range(3)] == ["A", "B", "C"]
