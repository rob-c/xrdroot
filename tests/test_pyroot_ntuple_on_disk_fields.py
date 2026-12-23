"""A model's fields held to the fields a file records of them, as ROOT holds them.

ROOT connects each field of a model to the file's own field of that name, and refuses the
two where they disagree in a way no automatic evolution covers. Those refusals are what
`ntuple_evolution_shape` asserts, and what a class whose dictionary no longer describes the
record the file was written with meets: the model is reconciled when a reader hands it out.

The descriptor here is written by hand rather than read from a file, so that a dictionary
which changed after the file was written can be stated in one line, as ROOT's own tests
state it by writing a file in one process and declaring the class in another.
"""

from __future__ import annotations

import pytest

from xrdroot import pyroot as ROOT
from xrdroot.pyroot.ntuple import model as model_module
from xrdroot.pyroot.ntuple.descriptor import ENTupleStructure
from xrdroot.pyroot.ntuple.fields import field_type
from xrdroot.pyroot.ntuple.model import RException

#: What a field of a file says of itself, as ``RNTupleDescriptor`` answers for one.
PLAIN, COLLECTION, RECORD, VARIANT = (
    ENTupleStructure.kPlain,
    ENTupleStructure.kCollection,
    ENTupleStructure.kRecord,
    ENTupleStructure.kVariant,
)


class Recorded:
    """One field of a file, as a descriptor describes it."""

    def __init__(
        self,
        name: str,
        type_name: str,
        role: int = PLAIN,
        children: tuple[Recorded, ...] = (),
        repetitions: int = 0,
        type_version: int = 0,
        field_version: int = 0,
    ) -> None:
        self.name, self.type_name, self.role = name, type_name, role
        self.children, self.repetitions, self.type_version = children, repetitions, type_version
        self.field_version = field_version
        self.id = 0

    def GetId(self) -> int:
        return self.id

    def GetFieldName(self) -> str:
        return self.name

    def GetTypeName(self) -> str:
        return self.type_name

    def GetStructure(self) -> int:
        return self.role

    def GetLinkIds(self) -> list[int]:
        return [child.id for child in self.children]

    def GetNRepetitions(self) -> int:
        return self.repetitions

    def GetTypeVersion(self) -> int:
        return self.type_version

    def GetFieldVersion(self) -> int:
        return self.field_version


class Descriptor:
    """A file's fields: the top-level ones, and every child numbered."""

    def __init__(self, *tops: Recorded) -> None:
        self._tops = list(tops)
        self._by_id: dict[int, Recorded] = {}
        for top in self._tops:
            self._number(top)

    def _number(self, field: Recorded) -> None:
        field.id = len(self._by_id)
        self._by_id[field.id] = field
        for child in field.children:
            self._number(child)

    def GetTopLevelFields(self) -> list[Recorded]:
        return list(self._tops)

    def GetFieldDescriptor(self, which: int) -> Recorded:
        return self._by_id[int(which)]


def _declared(*source: str) -> None:
    """The classes these tests' models are made of, declared as a macro declares one."""
    for text in source:
        assert ROOT.gInterpreter.Declare(text)


def _model(*fields: tuple[str, str]) -> ROOT.RNTupleModel:
    """A model holding one field of each type name given, by its name."""
    made = ROOT.RNTupleModel.Create()
    for type_name, name in fields:
        made.MakeField[type_name](name)
    return made


@pytest.fixture(autouse=True)
def _classes():
    _declared(
        "struct R2OnDisk { int a = 0; float b = 0.0f; };",
        "struct R2Empty {};",
        "struct R2Base { int x = 0; };",
        "struct R2OtherBase { int y = 0; };",
        "struct R2Derived : public R2Base { int d = 0; };",
        "struct R2TwiceBased : public R2Base, public R2OtherBase { int e = 0; };",
        "struct R2InnerA { int v = 0; };",
        "struct R2InnerB { int v = 0; };",
        "struct R2HoldingA { R2InnerA in; };",
    )


def test_a_record_the_dictionary_still_describes_is_read():
    model = _model(("R2OnDisk", "f"))
    described = Descriptor(
        Recorded(
            "f",
            "R2OnDisk",
            RECORD,
            (Recorded("a", "std::int32_t"), Recorded("b", "float")),
        )
    )
    model_module.ensure_matching_on_disk(model, described)


def test_a_field_the_file_keeps_nowhere_is_the_models_own_and_is_not_reconciled():
    model = _model(("std::int32_t", "added"))
    model_module.ensure_matching_on_disk(model, Descriptor(Recorded("other", "std::int32_t")))


def test_a_record_is_not_read_as_a_collection():
    model = _model(("R2OnDisk", "f"))
    described = Descriptor(Recorded("f", "R2OnDisk", COLLECTION))
    with pytest.raises(RException, match=r"structural role Record vs\. Collection"):
        model_module.ensure_matching_on_disk(model, described)


def test_a_number_the_file_keeps_as_a_string_is_refused():
    model = _model(("std::int32_t", "x"))
    described = Descriptor(Recorded("x", "std::string"))
    with pytest.raises(RException, match="incompatible on-disk type name std::string"):
        model_module.ensure_matching_on_disk(model, described)


def test_a_number_of_another_family_the_file_keeps_is_read_as_the_cast_it_is():
    model = _model(("std::int32_t", "x"))
    model_module.ensure_matching_on_disk(model, Descriptor(Recorded("x", "bool")))


def test_an_array_whose_length_the_file_records_otherwise_is_refused():
    model = _model(("std::array<float,3>", "a"))
    described = Descriptor(Recorded("a", "std::array<float,2>", PLAIN, repetitions=2))
    with pytest.raises(RException, match=r"repetition count 3 vs\. 2"):
        model_module.ensure_matching_on_disk(model, described)


def test_a_class_that_gained_a_second_base_class_is_refused():
    model = _model(("R2TwiceBased", "f"))
    described = Descriptor(
        Recorded("f", "R2TwiceBased", RECORD, (Recorded(":_0", "R2Base", RECORD),))
    )
    with pytest.raises(RException, match="incompatible number of base classes"):
        model_module.ensure_matching_on_disk(model, described)


def test_a_class_that_gained_its_first_base_class_is_read():
    model = _model(("R2Derived", "f"))
    described = Descriptor(
        Recorded(
            "f",
            "R2Derived",
            RECORD,
            (Recorded("d", "std::int32_t"),),
        )
    )
    model_module.ensure_matching_on_disk(model, described)


def test_a_member_the_file_keeps_as_another_type_is_refused():
    model = _model(("R2OnDisk", "f"))
    described = Descriptor(
        Recorded(
            "f",
            "R2OnDisk",
            RECORD,
            (Recorded("a", "std::string"), Recorded("b", "float")),
        )
    )
    with pytest.raises(RException, match="incompatible type name for field a"):
        model_module.ensure_matching_on_disk(model, described)


def test_a_member_the_file_does_not_hold_is_an_added_member_and_is_read():
    model = _model(("R2OnDisk", "f"))
    described = Descriptor(Recorded("f", "R2OnDisk", RECORD, (Recorded("b", "float"),)))
    model_module.ensure_matching_on_disk(model, described)


def test_a_member_record_is_reconciled_member_by_member():
    model = _model(("R2HoldingA", "f"))
    described = Descriptor(
        Recorded(
            "f",
            "R2HoldingA",
            RECORD,
            (Recorded("in", "R2InnerA", RECORD, (Recorded("v", "std::string"),)),),
        )
    )
    with pytest.raises(RException, match="incompatible type name for field v"):
        model_module.ensure_matching_on_disk(model, described)


def test_a_class_renamed_under_an_io_rule_is_read_through_the_rule(monkeypatch):
    model = _model(("R2HoldingA", "f"))
    described = Descriptor(
        Recorded(
            "f",
            "R2HoldingA",
            RECORD,
            (Recorded("in", "R2InnerB", RECORD, (Recorded("v", "std::int32_t"),)),),
        )
    )
    with pytest.raises(RException, match="incompatible type name for field in"):
        model_module.ensure_matching_on_disk(model, described)

    class Rules:
        def FindRules(self, type_name: str, version: int) -> list[str]:
            return [f"{type_name}@{version}"]

    monkeypatch.setattr(
        "xrdroot.pyroot.core.schemarules.rules_for", lambda cxx, create=False: Rules()
    )
    model_module.ensure_matching_on_disk(model, described)


def test_a_class_the_dictionary_describes_no_member_of_is_read_as_the_field_alone():
    model = _model(("R2Empty", "f"))
    described = Descriptor(Recorded("f", "R2Empty", RECORD))
    model_module.ensure_matching_on_disk(model, described)


def test_a_role_no_enumeration_of_roots_names_is_spelled_invalid():
    assert model_module._structure_name(99) == "(invalid)"
    assert model_module._structure_name(RECORD) == "Record"


def test_a_type_name_the_layer_cannot_read_is_no_cast_it_knows():
    assert not model_module._castable(field_type("std::int32_t"), "std::random_device")


def test_a_collection_of_another_number_type_is_read_as_the_collection_it_is():
    assert model_module._castable(field_type("std::vector<std::int32_t>"), "std::vector<short>")


def test_two_types_of_another_shape_are_no_cast():
    assert not model_module._castable(field_type("std::int32_t"), "std::string")
    assert not model_module._castable(field_type("std::optional<float>"), "std::vector<float>")
    assert not model_module._castable(field_type("std::optional<float>"), "std::string")
    assert not model_module._castable(field_type("R2OnDisk"), "std::int32_t")
    assert model_module._castable(
        field_type("std::vector<std::vector<double>>"), "std::vector<std::vector<float>>"
    )


def test_a_variants_number_of_alternatives_is_part_of_its_shape():
    assert not model_module._castable(
        field_type("std::variant<std::int32_t,float>"),
        "std::variant<std::int32_t,double,float>",
    )
    assert model_module._castable(
        field_type("std::variant<std::int32_t,float>"), "std::variant<std::int64_t,double>"
    )


def test_a_model_field_of_an_array_is_plain_and_repeats():
    made = _model(("std::array<float,3>", "a"))
    field = made.fields()["a"]
    assert field.GetStructure() == ENTupleStructure.kPlain
    assert field.GetNRepetitions() == 3


def test_a_model_field_of_a_class_is_a_record_and_one_of_a_variant_a_variant():
    made = _model(("R2OnDisk", "r"), ("std::variant<std::int32_t,float>", "v"))
    fields = made.fields()
    assert fields["r"].GetStructure() == ENTupleStructure.kRecord
    assert fields["v"].GetStructure() == ENTupleStructure.kVariant


def test_a_view_of_a_field_the_file_wrote_with_another_field_version_is_refused():
    """ROOT's ``EnsureMatchingOnDiskField`` compares the versions before any value is read:
    a class that declared another field version describes other bytes under the same name,
    which is what ``ntuple_evolution_type``'s ``RNewStringField`` writes."""
    from xrdroot.pyroot.ntuple import reading

    described = Recorded("f1", "std::string", field_version=137)
    with pytest.raises(RException, match=r"field version 0 vs\. 137"):
        reading._check_versions("f1", "std::string", described)


def test_a_view_of_a_field_the_file_wrote_with_another_type_version_is_refused():
    from xrdroot.pyroot.ntuple import reading

    described = Recorded("f2", "std::string", type_version=138)
    with pytest.raises(RException, match=r"type version 0 vs\. 138"):
        reading._check_versions("f2", "std::string", described)


def test_a_record_is_left_to_the_models_own_reconciliation_and_not_held_to_a_version():
    """A class's type version is its dictionary's, which is read where the model is made."""
    from xrdroot.pyroot.ntuple import reading

    described = Recorded("f", "R2OnDisk", RECORD, type_version=2)
    reading._check_versions("f", "R2OnDisk", described)


def test_a_view_of_another_name_for_a_number_is_named_as_the_file_keeps_it():
    """A field of one value that the file keeps under another name is ROOT's own refusal,
    worded with the name the file keeps - which is what a class that renamed its type
    meets when nothing converts one name to the other."""
    from xrdroot.pyroot.ntuple import reading

    sentence = reading._incompatible(
        "f", "std::string", "std::fancy_string", "std::fancy_string", Recorded("f", "std::x")
    )
    assert "incompatible on-disk type name std::fancy_string;" in sentence


def test_a_view_of_a_structure_of_another_shape_keeps_the_wording_of_this_layer():
    """A record asked for as a collection is no name's difference, so the refusal says which
    view would have read the field."""
    from xrdroot.pyroot.ntuple import reading

    sentence = reading._incompatible(
        "f", "R2OnDisk", "std::vector<int>", "array<number>", Recorded("f", "std::x")
    )
    assert "which is not what a view of R2OnDisk reads" in sentence


def test_a_view_of_an_array_the_file_repeats_otherwise_is_worded_as_root_words_it():
    from xrdroot.pyroot.ntuple import reading

    sentence = reading._incompatible(
        "f",
        "std::array<char,3>",
        "std::array<char,2>",
        "array2<number>",
        Recorded("f", "std::array<char,2>", PLAIN, repetitions=2),
    )
    assert sentence.startswith("in-memory field f of type std::array<char,3>")
    assert "repetition count 3 vs. 2;" in sentence


def test_a_view_of_a_field_the_file_keeps_nothing_of_keeps_this_layers_wording():
    """A reader that holds no descriptor of the field has no repetition to compare, and the
    refusal says which view would have read the field."""
    from xrdroot.pyroot.ntuple import reading

    sentence = reading._incompatible("f", "R2OnDisk", "std::vector<int>", "array<number>", None)
    assert "which is not what a view of R2OnDisk reads" in sentence


def test_a_type_nothing_here_knows_repeats_no_values_this_layer_can_count():
    """``std::fancy_string`` is a type only the class that wrote it names, so no repetition
    count of this layer's is the file's to compare."""
    from xrdroot.pyroot.ntuple import reading

    assert reading._repetitions_of("std::fancy_string") is None
    assert reading._repetitions_of("std::array<char,3>") == 3
    assert reading._repetitions_of("std::string") is None
