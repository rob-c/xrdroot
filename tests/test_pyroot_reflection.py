"""``TClass`` of the classes a macro declares and of ROOT's: versions, members, bases and
layouts as ROOT 6.40 reports them, ``TBufferFile`` round trips, and collection proxies.

Each listing below is what ROOT 6.40.04 printed for the same classes, compiled
by ACLiC from ``declared_objects.C``, with the offsets ROOT's compiler chose
left out, as roottest's own comparisons leave them out.
"""

from __future__ import annotations

import pathlib
import re

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot import streamers
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.core import declared, reflection, troot

DATA = pathlib.Path(__file__).parent / "data"
SOURCE = (DATA / "declared_objects.C").read_text()


def _reflection():  # the module these tests reach into
    from xrdroot.pyroot.core import reflection

    return reflection


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    declared = dict(DECLARED)
    infos = {name: list(found) for name, found in reflection.FILE_INFOS.items()}
    recorded = {name: dict(found) for name, found in reflection.RECORDED.items()}
    frozen = dict(reflection.FROZEN_OFFSETS)
    described = dict(reflection.DESCRIBED)
    built = set(reflection.BUILT)
    reloaded = set(reflection.RELOADED)
    registered = set(reflection.REGISTERED)
    enums = dict(troot._ENUMS)
    troot._ENUMS.clear()
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared)
    reflection.FILE_INFOS.clear()
    reflection.FILE_INFOS.update(infos)
    reflection.RECORDED.clear()
    reflection.RECORDED.update(recorded)
    reflection.FROZEN_OFFSETS.clear()
    reflection.FROZEN_OFFSETS.update(frozen)
    reflection.DESCRIBED.clear()
    reflection.DESCRIBED.update(described)
    reflection.BUILT.clear()
    reflection.BUILT.update(built)
    reflection.RELOADED.clear()
    reflection.RELOADED.update(reloaded)
    reflection.REGISTERED.clear()
    reflection.REGISTERED.update(registered)
    reflection.DISAGREED.clear()
    reflection.GENERATED.clear()
    reflection.INTERPRETED_METHODS.clear()
    troot._ENUMS.clear()
    troot._ENUMS.update(enums)


def _names(cls):
    return {member.GetName() for member in cls.GetListOfAllPublicDataMembers()}


def _declared():
    run_source(SOURCE, "declared_objects.C", call=False)


def _listing(text):
    """A listing with the offsets left out, as roottest leaves them out, and each line's padding
    after the title - twenty characters of it, which the test that prints it holds to."""
    assert all(
        len(line) >= 59 for line in text.splitlines() if " type=" in line and "i=" not in line
    )
    return "\n".join(
        line.rstrip() for line in re.sub(r"offset=\s*\d+", "offset=na", text).split("\n")
    )


NAMED = """
StreamerInfo for class: Named, version=2, checksum=0xa3400129
  TNamed         BASE            offset=na type=67 The basis for a named object (name, title)
  int            fN              offset=na type= 3
   i= 0, TNamed          type= 67, offset=na, len=1, method=0
   i= 1, fN              type=  3, offset=na, len=1, method=0
"""

DERIVED = """
StreamerInfo for class: Derived, checksum=0xb0a379ae
  Base1          BASE            offset=na type= 0
  ns::Deep       deep            offset=na type=62
  int            arr2[2][3]      offset=na type=23
  vector<vector<float> > vvf             offset=na type=300 stl=1 ctype=61
  vector<Inner*> vpinner         offset=na type=300 stl=1 ctype=63
"""


def test_a_declared_classs_layout_lists_as_roots_does(capsys):
    _declared()
    ROOT.TClass.GetClass("Named").GetStreamerInfo().ls()
    ROOT.TClass.GetClass("Derived").GetStreamerInfo().ls()
    printed = _listing(capsys.readouterr().out)
    assert printed.startswith(NAMED)
    assert DERIVED in printed


def test_a_class_reports_its_version_checksum_and_kind_as_root_does():
    _declared()
    found = {name: ROOT.TClass.GetClass(name) for name in ("Base1", "Versioned", "Named")}
    named = found["Named"]
    expect(
        ([c.GetClassVersion() for c in found.values()], [-1, 3, 2]),
        ([c.IsForeign() for c in found.values()], [True, False, False]),
        ([c.IsTObject() for c in found.values()], [False, False, True]),
        ((named.GetCheckSum(), named.GetState()), (0xA3400129, 4)),
        ((named.InheritsFrom("TObject"), named.IsLoaded()), (True, True)),
        ((ROOT.TClass.GetClass("int"), ROOT.TClass.GetClass("Some").GetName()), (None, "Some")),
        (ROOT.gROOT.GetClass("vector<int>").GetName(), "vector<int>"),
        (ROOT.TClass.GetClass(ROOT.TH1F).GetName(), "TH1F"),
        (ROOT.TClass.GetClass(named) is named, True),
    )


def test_data_members_are_described_as_the_dictionary_describes_them():
    _declared()
    plain = ROOT.TClass.GetClass("Plain")
    members = {m.GetName(): m for m in plain.GetListOfDataMembers()}
    ll, var, trans, mid, arr = (members[name] for name in ("ll", "var", "trans", "mid", "arr"))
    expect(
        ((ll.GetTypeName(), ll.GetTrueTypeName(), ll.IsBasic()), ("Long64_t", "Long64_t", True)),
        ((var.GetTypeName(), var.GetFullTypeName(), var.IsaPointer()), ("double", "double*", True)),
        ((var.GetArrayIndex(), var.GetUnitSize(), var.GetOffset()), ("n", 8, 88)),
        ((trans.IsPersistent(), trans.GetComment()), (False, "!")),
        (
            (mid.GetFullTypeName(), mid.IsSTLContainer(), mid.IsBasic()),
            ("map<int,double>", 4, False),
        ),
        (
            (arr.GetArrayDim(), arr.GetMaxIndex(0), arr.GetMaxIndex(1), arr.GetUnitSize()),
            (1, 3, -1, 4),
        ),
        ((arr.IsEnum(), arr.GetClass()), (False, plain)),
        (plain.GetDataMember("arr[3]").GetName(), "arr"),
        (plain.GetDataMember("nothing"), None),
    )


#: A class template, whose instance a macro's linkdef asks for by the spelling it was written
#: with - ``Holder<Double32_t>`` - while the declaration settles on the typedef's type.
HOLDER = """
template <typename T>
class Holder { public: T value; double reg; };
Holder<Double32_t> held;
"""


def test_a_template_instance_is_found_by_the_double32_spelling_its_linkdef_asked_for():
    """roottest's ``io/double32`` asks ``TClass::GetClass("MyVector<Double32_t>")`` for the
    class a ``#pragma link C++ class MyVector<Double32_t>+`` selected, and ROOT answers it:
    the dictionary was generated under that spelling. The translation makes ``Double32_t`` a
    ``double``, so the class here is ``Holder<double>``, and the typedef's spelling has to
    find it or the class is one nothing describes and ``GetStreamerInfo`` is ``nullptr``.
    """
    run_source(HOLDER, "holder.C", call=False)
    found = ROOT.TClass.GetClass("Holder<Double32_t>")
    members = found.GetListOfDataMembers()
    expect(
        (found.GetName(), "Holder<Double32_t>"),
        (found.HasDictionary(), True),
        (found.GetState(), reflection.K_HAS_TCLASS_INIT),
        (found.GetStreamerInfo() is not None, True),
        ([(m.GetName(), m.GetTypeName()) for m in members],
         [("value", "Double32_t"), ("reg", "double")]),
    )  # fmt: skip
    assert (
        found.GetStreamerInfo().GetCheckSum()
        == ROOT.TClass.GetClass("Holder<double>").GetCheckSum()
    )


def test_a_name_that_is_not_a_template_instance_finds_nothing_by_its_plain_spelling():
    """Only a ``Double32_t``/``Float16_t`` argument is looked for under the type it spells, so
    a name nothing declares is still a class with no dictionary rather than a cousin's."""
    _declared()
    assert reflection._plain_spelling("Named") == "Named"
    expect(
        (reflection._plain_spelling("Holder<Float16_t>"), "Holder<float>"),
        (ROOT.TClass.GetClass("Holder<Float16_t>").GetStreamerInfo(), None),
        (ROOT.TClass.GetClass("Nothing<Double32_t>").HasDictionary(), False),
    )


def test_bases_are_listed_and_found_at_any_depth():
    _declared()
    named = ROOT.TClass.GetClass("Named")
    bases = list(named.GetListOfBases())
    expect(
        ([b.GetName() for b in bases], ["TNamed"]),
        (bases[0].GetClassPointer().GetName(), "TNamed"),
        ((bases[0].GetDelta(), bases[0].IsSTLContainer()), (0, 0)),
        (named.GetBaseClass("TObject").GetName(), "TObject"),
        # A class is-a itself: ROOT answers one's own name back, which is what a walk over
        # the classes that may fill a pointer of its type finds - the type among them.
        (named.GetBaseClass("Named").GetName(), "Named"),
        (named.GetBaseClass("TH1"), None),
        ({"fN", "fName", "fUniqueID"} <= _names(named),
         True),
    )  # fmt: skip


def test_a_pair_lists_the_members_roots_own_description_of_one_gives_it():
    """A ``pair<A,B>`` is no ``ClassDef`` class, but ROOT's dictionary answers its two
    members all the same - each at the offset the pair's class lays it out, the one table
    a program writing through a member's offset and the reader of the same member share -
    which is what a generator fills and a dumper prints."""
    pair = ROOT.TClass("pair<int,double>")
    members = list(pair.GetListOfDataMembers())
    expect(
        ([m.GetName() for m in members], ["first", "second"]),
        ([m.GetTrueTypeName() for m in members], ["int", "double"]),
        ([m.IsBasic() for m in members], [True, True]),
        ([m.GetOffset() for m in members], [0, 8]),
        ([b.GetName() for b in pair.GetListOfBases()], []),
        # A name spelled like a pair that is not one - a template instance of one argument -
        # is no pair, and answers no members.
        (list(ROOT.TClass("pair<int>").GetListOfDataMembers()), []),
    )  # fmt: skip


def test_an_object_of_a_derived_class_answers_its_own_class_when_asked_of_its_base():
    """``GetActualClass`` of an object handed to its base's class is the class the object
    really is - the ``Derived`` in a ``Base1*`` is a ``Derived`` to a walk that dumps it -
    and anything not of the family leaves the class it was asked of."""
    _declared()
    base = ROOT.TClass.GetClass("Base1")
    derived = ROOT.TClass.GetClass("Derived").New()
    expect(
        (base.GetActualClass(derived).GetName(), "Derived"),
        (base.GetActualClass(base.New()).GetName(), "Base1"),
        (base.GetActualClass(3).GetName(), "Base1"),
        # An object of a declared class the asked class has no part of leaves the asked class.
        (base.GetActualClass(ROOT.TClass.GetClass("Inner").New()).GetName(), "Base1"),
    )  # fmt: skip


def test_a_layout_a_file_holds_is_listed_beside_the_one_in_memory(capsys):
    _declared()
    ROOT.TFile(str(DATA / "declared-objects-6.40.root"))
    infos = ROOT.TClass.GetClass("Derived").GetStreamerInfos()
    assert infos.GetEntries() == 1  # the file's layout is the one in memory
    pair = ROOT.TClass.GetClass("pair<int,string>")
    assert pair.GetStreamerInfo(1).GetCheckSum() == 0xB5FB752
    assert pair.FindStreamerInfo(0xB5FB752).GetClassVersion() == 1
    # ``TClass::GetStreamerInfo(version)`` clamps a version past the last one to it and
    # answers the class's current layout where a slot is empty (``core/meta/src/TClass.cxx``),
    # so the layout is never absent while the class has one; a *checksum* nobody recorded is.
    assert pair.GetStreamerInfo(7).GetCheckSum() == 0xB5FB752
    assert pair.FindStreamerInfo(1) is None
    pair.GetStreamerInfos().ls()
    printed = capsys.readouterr().out
    assert printed.startswith("OBJ: TObjArray\tTObjArray\tAn array of objects : 0\n")
    assert (
        "string         second          offset=  8 type=300 stl=365 ctype=365 Emulation" in printed
    )
    # An emulated class's layouts are all built, so the action each element is read with is
    # listed: the 6.40 oracle prints both of them for a ``pair<int,string>`` file it wrote
    # (``probe/lists.C``, "plain immediate"), the int at 0 and the string at 8.
    assert "   i= 0, first           type=  3, offset=  0, len=1, method=0" in printed
    assert "   i= 1, second          type=300, offset=  8, len=1, method=0" in printed


def test_a_class_only_files_describe_is_built_from_the_first_layout_read(capfd):
    """ROOT emulates a class nothing in memory describes from the first layout a file read
    gave it, and ``GetStreamerInfo`` hands that one back built - each element listed with the
    action it is read with - and a later file's layout still by its version. A listing of
    the layouts as the file holds them stays unbuilt, so it names no action."""
    _evo("int", "one.root")
    _evo("float", "two.root")
    ROOT.TFile("one.root")
    ROOT.TFile("two.root")
    evo = ROOT.TClass.GetClass("Evo")
    current = evo.GetStreamerInfo()
    assert (current.IsBuilt(), current.GetClassVersion()) == (True, 1)
    assert current.GetElement(0).GetTypeName() == "int"
    assert evo.GetStreamerInfo(2).GetElement(0).GetTypeName() == "float"
    assert evo.GetStreamerInfo(2).IsBuilt() and evo.GetStreamerInfo(3).GetClassVersion() == 1
    current.ls()
    printed = capfd.readouterr().out
    # A class only a file describes is versioned: ROOT prints the version the file gave it.
    assert "StreamerInfo for class: Evo, version=1, checksum=" in printed
    assert "   i= 0, a               type=  3, offset=  0, len=1, method=0" in printed


def test_a_class_only_files_describe_takes_the_version_its_files_give_it():
    """``TClass::GetClassVersion`` answers the version the file gave a class nothing in memory
    describes - ``roottest``'s ``io/tree/read`` unloads ``classes_C`` and asks what its file
    records for ``TNonPhysObj``, which is version 0 - where an in-memory answer would be no
    answer at all. A class the session does describe keeps the version it is declared with.
    """
    _declared()
    reflection.note_file_infos([("FromFile", (0x2468, 0, (LONG64,)))], "one.root")
    reflection.note_file_infos([("Later", (0x9876, 7, (LONG64,)))], "two.root")
    reflection.note_file_infos([("Named", (0x1357, 9, (LONG64,)))], "three.root")
    from_file = ROOT.TClass.GetClass("FromFile")
    expect(
        ((from_file.GetClassVersion(), from_file.IsForeign()), (0, False)),
        (from_file.GetState(), 2),
        (ROOT.TClass.GetClass("Later").GetClassVersion(), 7),
        (ROOT.TClass.GetClass("Named").GetClassVersion(), 2),  # its own, not the file's 9
        (ROOT.TClass("TNoSuch").GetClassVersion(), 1),  # no file describes it
    )


def test_a_pair_names_no_version_where_a_plain_class_names_the_files_own(capsys):
    """ROOT tells the layouts of a ``pair<A,B>`` apart by checksum - it is never given a
    ``ClassDef`` - so a listing of one names no version, and the emulated layout is built."""
    ROOT.TFile(str(DATA / "declared-objects-6.40.root"))
    pair = ROOT.TClass.GetClass("pair<int,string>")
    info = pair.GetStreamerInfo()
    assert info is not None and info.IsBuilt()
    info.ls()
    printed = capsys.readouterr().out
    assert "StreamerInfo for class: pair<int,string>, checksum=" in printed
    assert "version=" not in printed and "   i= 0, first" in printed
    found = pair.FindStreamerInfo(info.GetCheckSum())
    assert (found.GetCheckSum(), found.IsBuilt()) == (info.GetCheckSum(), False)
    found.ls()
    printed = capsys.readouterr().out
    assert "version=" not in printed and "   i=" not in printed


def test_a_streamer_info_hands_out_its_elements_by_their_kinds():
    _declared()
    info = ROOT.TClass.GetClass("Plain").GetStreamerInfo()
    kinds = {e.GetName(): e.ClassName() for e in info.GetElements()}
    vi, arr = info.GetElement(19), info.GetElement(14)
    expect(
        ((kinds["var"], kinds["str"]), ("TStreamerBasicPointer", "TStreamerSTLstring")),
        ((info.GetElement(16).GetCountName(), info.GetElement(99)), ("n", None)),
        ((vi.GetSTLtype(), vi.GetCtype(), vi.GetSize()), (1, 3, 24)),
        (vi.GetTypeNameBasic(), "vector<int>"),
        ((arr.GetFullName(), arr.GetArrayLength(), arr.GetArrayDim()), ("arr[3]", 3, 1)),
        ((arr.GetMaxIndex(0), arr.GetMaxIndex(9)), (3, 0)),
        ((arr.IsBase(), arr.IsaPointer()), (False, False)),
        (info.GetElement(24).GetClassPointer().GetName(), "Inner"),
        ((info.GetNelement(), info.IsBuilt(), info.IsCompiled()), (25, True, True)),
        ((info.GetClass().GetName(), info.GetClassVersion()), ("Plain", 1)),
    )  # fmt: skip
    base = ROOT.TClass.GetClass("Named").GetStreamerInfo().GetElement(0)
    empty = ROOT.TStreamerInfo()
    empty.Build()
    expect(
        ((base.IsBase(), base.GetBaseVersion()), (True, 1)),
        ((empty.IsBuilt(), ROOT.TStreamerElement().GetType()), (True, 0)),
    )


def test_a_class_is_made_and_unmade_and_its_methods_listed():
    _declared()
    named = ROOT.TClass.GetClass("Named")
    made = named.New()
    named.Destructor(made)
    named.Destructor(ROOT.TH1F("h", "h", 1, 0, 1))
    named.Destructor(object())
    unknown = ROOT.TClass("TNoSuch")
    expect(
        ((made.ClassName(), named.GetActualClass(made)), ("Named", named)),
        (ROOT.TClass.GetClass("Plain").GetActualClass(3).GetName(), "Plain"),
        ((named.GetBaseClassOffset("TNamed"), named.GetBaseClassOffset("TH1")), (0, -1)),
        (named.GetMethodAny("Class_Name").GetName(), "Class_Name"),
        (named.GetMethodAllAny("Nope"), None),
        ((named.Size() > 0, named.GetClassSize() == named.Size(), named.CanSplit()), (True,) * 3),
        ((named.GetDeclFileName(), named.GetImplFileName(), named.GetDeclFileLine()), ("", "", -1)),
        ((named.Property(), ROOT.TClass("A").Property()), (ROOT.TClass.kIsTObject, 0)),
        ((unknown.GetState(), unknown.GetCheckSum(), unknown.GetClassVersion()), (2, 0, 1)),
        (list(unknown.GetListOfMethods()), []),
        ([b.GetName() for b in ROOT.TClass("TList").GetListOfBases()], ["TSeqCollection"]),
        (ROOT.TClass.GetClass("TH1F").GetStreamerInfo().GetClassVersion(), 3),
    )  # fmt: skip


def test_a_container_is_interpreted_until_a_dictionary_is_generated_for_it():
    """ROOT's ``ReuseMethod``: a standard container is a class the interpreter describes, so
    ``kInterpreted`` - 3, ROOT's number for it - until ``GenerateDictionary`` gives it one, and
    then ``kHasTClassInit``. The ``TMethod`` found before the dictionary is still the list's."""
    container = ROOT.TClass.GetClass("vector<TObject*>")
    size = container.GetMethodWithPrototype("size", "")
    assert (container.GetState(), ROOT.TClass.kInterpreted) == (3, 3)
    assert not container.IsLoaded()
    assert ROOT.gInterpreter.GenerateDictionary("vector<TObject*>") == 1
    again = ROOT.TClass.GetClass("vector<TObject*>")
    assert again.IsLoaded()
    expect(
        (again.GetState(), ROOT.TClass.kHasTClassInit),
        (again.GetState(), ROOT.TClass.kLoaded),
        ([m.GetName() for m in again.GetListOfMethods(False)], ["size"]),
        (again.GetListOfMethods(False).At(0) is size, True),
        ((ROOT.TClass.GetClass("TH1F").GetState(), ROOT.TClass("TNoSuch").GetState()), (4, 2)),
    )  # fmt: skip


def test_a_containers_method_list_holds_the_functions_looked_up_in_it():
    """ROOT lists none of a class's functions until something asks for one, and the list holds
    what the interpreter was asked to make from then on. Only a member a container declares
    with no argument is here to be found."""
    container = ROOT.TClass.GetClass("vector<int>")
    before = list(container.GetListOfMethods(False))
    found = container.GetMethodWithPrototype("size", "")
    expect(
        (before, []),
        ([m.GetName() for m in container.GetListOfMethods(False)], ["size"]),
        (container.GetMethodWithPrototype("size", "") is found, True),
        (container.GetMethodAny("size") is found, True),
        (container.GetMethodWithPrototype("size", "int"), None),
        (container.GetMethodWithPrototype("push_back", ""), None),
        (container.GetMethodWithPrototype("grow", ""), None),
    )


def test_a_declared_classs_method_is_found_by_name_and_prototype():
    _declared()
    named = ROOT.TClass.GetClass("Named")
    expect(
        (named.GetMethodWithPrototype("Class_Name", "").GetName(), "Class_Name"),
        (named.GetMethodWithPrototype("Class_Name", "int"), None),
        (named.GetMethodWithPrototype("NoSuchMethod", ""), None),
    )


def test_generate_dictionary_refuses_an_empty_class_list_as_root_does(capsys):
    """``TCling::GenerateDictionary`` says what it was not given, under its full scope."""
    assert ROOT.gInterpreter.GenerateDictionary("", "") == 0
    assert ROOT.gInterpreter.GenerateDictionary(None, None) == 0
    printed = capsys.readouterr().err
    assert printed == (
        "Error in <TInterpreter::TCling::GenerateDictionary>: "
        "Cannot generate dictionary without passing classes.\n"
    ) * 2


def test_a_dictionary_generated_for_several_classes_is_noted_for_each():
    assert ROOT.gInterpreter.GenerateDictionary("vector<int>; std::vector<double>; ") == 1
    expect(
        (ROOT.TClass.GetClass("vector<int>").GetState(), ROOT.TClass.kHasTClassInit),
        (ROOT.TClass.GetClass("std::vector<double>").GetState(), ROOT.TClass.kHasTClassInit),
        (ROOT.TClass.GetClass("vector<float>").GetState(), ROOT.TClass.kInterpreted),
    )


def test_the_class_table_answers_for_the_classes_a_dictionary_describes():
    # A program asks this to decide whether it must load a library first, so a class of
    # ROOT's answers by its qualified name too, and one nobody describes does not.
    assert ROOT.TClassTable.GetDict("TH1F").GetName() == "TH1F"
    assert ROOT.TClassTable.GetDictAny("ROOT::TNamed").GetName() == "TNamed"
    assert ROOT.gClassTable.GetDict("TNamed").GetName() == "TNamed"
    assert ROOT.TClassTable.GetDict("NoSuchClassIsHere") is None
    assert ROOT.TClassTable.GetDict("TH1F").IsLoaded()
    ROOT.TClassTable.Add("NotedByHand", 1)  # a dictionary's class, noted as one from now on
    assert ROOT.TClassTable.GetDict("NotedByHand").GetName() == "NotedByHand"


def test_t_class_get_dict_is_the_class_table_s_answer_in_its_older_spelling():
    """ROOT keeps ``TClass::GetDict`` beside ``TClassTable::GetDict``, and a program asks it to
    decide whether it must load a library first - so a class a dictionary describes answers,
    and one nothing describes does not, whatever spellings the name is asked for in."""
    assert ROOT.TClass.GetDict("TH1F").GetName() == "TH1F"
    assert ROOT.TClass.GetDict("ROOT::TNamed").GetName() == "TNamed"
    assert ROOT.TClass.GetDict("NoSuchClassIsHere") is None
    assert ROOT.TClass.GetDict("TH1F", False, True).GetName() == "TH1F"


def test_a_data_type_is_a_fundamental_type_named_and_sized_as_root_has_it():
    """``TDataType::GetDataType`` turns the ``EDataType`` code ``TEnum::GetUnderlyingType``
    answers with into the type: roottest's ``enumSize`` checks that ``enum E : short`` is a
    ``short`` that way."""
    short = ROOT.TDataType.GetDataType(2)
    assert (short.GetName(), short.GetType(), short.Size()) == ("short", 2, 2)
    assert (short.GetAlignOf(), short.Size()) == (2, 2)  # ``short``, on the 64-bit oracle
    assert (short.GetTypeName(), short.GetFullTypeName()) == ("short", "short")
    assert [ROOT.TDataType.GetDataType(code).GetName() for code in (1, 8, 18, 4)] == [
        "char",
        "double",
        "bool",
        "long",
    ]
    assert ROOT.TDataType.GetDataType(4).Size() == 8  # ``long`` on the 64-bit oracle
    assert ROOT.TDataType().Size() == 0


def test_a_code_that_describes_no_type_is_no_data_type():
    """``kNumDataTypes`` is one past the last code ``TDataType`` describes, and the codes
    outside its range - ``kNoType_t`` 0, a number this knows nothing of - name no type."""
    assert ROOT.kNumDataTypes == 23
    assert ROOT.TDataType.GetDataType(ROOT.kNumDataTypes) is None
    assert ROOT.TDataType.GetDataType(0) is None
    assert ROOT.TDataType.GetDataType("no code") is None


def test_the_class_table_lists_the_classes_it_holds(capsys):
    ROOT.TClassTable.Add("NotedByHand", 1)
    names = ROOT.TClassTable.GetTable()
    assert names == sorted(names) and "TH1F" in names and "NotedByHand" in names
    assert ROOT.TClassTable.Classes() == len(names)
    assert ROOT.TClassTable.At(0) == names[0]
    assert ROOT.gClassTable.GetName() == "TClassTable"
    ROOT.TClassTable.Print("TH1F")
    assert "TH1F\n" in capsys.readouterr().out


def test_tvirtualstreamerinfos_switches_are_kept():
    previous = ROOT.TVirtualStreamerInfo.SetStreamMemberWise(False)
    assert previous and not ROOT.TVirtualStreamerInfo.GetStreamMemberWise()
    ROOT.TVirtualStreamerInfo.SetStreamMemberWise(True)
    ROOT.TVirtualStreamerInfo.SetCanDelete(False)
    ROOT.TVirtualStreamerInfo.SetFactory(None)


BUFFERS = r"""
#include "TBufferFile.h"
#include <vector>
#include <map>
class Hits {
public:
   int n = 1;
   float x = 2;
   std::vector<double> v;
   std::map<int, int> m;
};
void buffers() {
   std::vector<int> v{1, 2, 3, 4, 5, 6, 7};
   TBufferFile *buff = new TBufferFile(TBuffer::kWrite);
   buff->WriteObjectAny(&v, TClass::GetClass("vector<int>"));
   buff->WriteObjectAny(nullptr, TClass::GetClass("vector<int>"));
   buff->SetReadMode();
   buff->Reset();
   void *read = buff->ReadObjectAny(TClass::GetClass("vector<float>"));
   std::vector<float> &w = *reinterpret_cast<std::vector<float> *>(read);
   void *none = buff->ReadObjectAny(TClass::GetClass("vector<int>"));
   printf("%g %g %d %d\n", w[0], w[6], (int)w.size(), none == nullptr);

   TBufferFile b(TBuffer::kWrite, 32000);
   Hits a;
   a.v.push_back(3.5);
   a.m[1] = 2;
   TClass *cl = TClass::GetClass(typeid(a));
   for (int i = 0; i < 3; ++i) cl->Streamer(&a, b);
   printf("%d %d %d\n", b.Length(), b.IsWriting(), b.BufferSize() >= b.Length());
   b.SetReadMode();
   b.Reset();
   Hits c;
   c.n = 0;
   cl->Streamer(&c, b);
   printf("%d %g %d %g %d %d\n", c.n, c.x, (int)c.v.size(), c.v[0], c.m[1], b.IsReading());
}
"""


def test_objects_go_into_a_tbufferfile_and_come_back_as_the_class_asked_for(capfd):
    run_source(BUFFERS, "buffers.C")
    assert capfd.readouterr().out.splitlines() == ["1 7 7 1", "180 1 1", "1 2 1 3.5 2 1"]


TEMPLATE_BUFFER = r"""
#include "TBufferFile.h"
#include "TObject.h"
template <class T1, class T2>
class Boxed : public TObject {
public:
   T1 a;
   T2 b;
   Boxed() : a(0), b(0) {}
   ClassDefOverride(Boxed, 1)
};
void boxed() {
   TBufferFile b(TBuffer::kWrite);
   Boxed<int, int> *box = new Boxed<int, int>();
   box->a = 4;
   box->b = 5;
   b << box;
   b.SetReadMode();
   b.Reset();
   Boxed<int, int> *back = nullptr;
   b >> back;
   printf("%d %d\n", back->a, back->b);
}
"""


def test_a_buffer_round_trips_a_template_instance_spelled_with_a_space(capfd):
    """A translated template instance names itself with the comma-space of C++, while the
    catalogue keys it without the space; reading the buffer finds the layout regardless."""
    run_source(TEMPLATE_BUFFER, "boxed.C")
    assert capfd.readouterr().out == "4 5\n"


def test_a_buffer_round_trips_a_root_array_of_numbers():
    """``TArrayI`` streams as its count and values with no record round them, so reading it
    back from a ``TBufferFile`` asks the array reader rather than its absent class record."""
    buf = ROOT.TBufferFile(ROOT.TBuffer.kWrite)
    array = ROOT.TArrayI(3)
    for index in range(3):
        array[index] = index + 1
    buf << array
    buf.SetReadMode()
    buf.SetBufferOffset(0)
    assert list(buf.ReadObject(ROOT.TArrayI.Class())) == [1, 2, 3]


def test_a_tbufferfile_reads_and_writes_numbers_strings_and_objects_of_roots():
    buf = ROOT.TBufferFile(ROOT.TBuffer.kWrite)
    buf.WriteInt(7)
    buf.WriteDouble(2.5)
    buf.WriteString("hello")
    buf.WriteTString("x" * 300)
    named = ROOT.TNamed("n", "t")
    buf.WriteObject(named)
    assert buf.Length() == len(buf.Buffer()) and buf.GetBufferOffset() == buf.Length()
    buf.SetReadMode()
    buf.SetBufferOffset(0)
    buf.ResetMap()  # ROOT's, before reading a buffer back from its start
    assert (buf.ReadInt(), buf.ReadDouble(), buf.ReadString(), len(buf.ReadTString())) == (
        7,
        2.5,
        "hello",
        300,
    )
    read = buf.ReadObject(ROOT.TNamed.Class())
    assert (read.GetName(), read.GetTitle()) == ("n", "t")
    with pytest.raises(AttributeError, match="TBuffer has WriteShout"):
        buf.WriteShout(1)
    buf.SetWriteMode()
    buf.Reset()
    buf.StreamObject(named, "TNamed")
    assert buf.Length() > 0


def test_a_tf1_streamed_into_a_buffer_is_read_back_into_the_object_asked_for():
    """ROOT's ``hist/hist/test/test_tf1_simple.cxx``: ``Streamer(buffer)`` each way, into a
    fresh ``TF1``, whose parameters are its formula's rather than its own members."""
    f = ROOT.TF1("f1", "gaus")
    f.SetParameters(2.0, 0.5, 1.5)
    buf = ROOT.TBufferFile(ROOT.TBuffer.kWrite, 10000)
    f.Streamer(buf)
    assert buf.Length() == 461  # a TF1's record, as 6.40 writes one
    buf.SetReadMode()
    buf.ResetMap()
    buf.SetBufferOffset(0)
    copy = ROOT.TF1()
    assert copy.Streamer(buf) is None
    assert (copy.GetName(), copy.GetTitle()) == ("f1", "gaus")
    assert [copy.GetParameter(index) for index in range(3)] == [2.0, 0.5, 1.5]
    assert (copy.GetXmin(), copy.GetXmax(), copy.GetNpar()) == (0.0, 1.0, 3)
    assert copy.Eval(0.5) == f.Eval(0.5)


def test_a_histogram_fits_the_tf1_read_back_out_of_a_buffer_as_the_original():
    """ROOT's issue #16184, as ``test_tf1_simple.cxx`` proves it: the copy is the fit."""
    h = ROOT.TH1F("myHist", "myTitle", 64, -4, 4)
    h.FillRandom("gaus")
    f = ROOT.TF1("f1", "gaus")
    buf = ROOT.TBufferFile(ROOT.TBuffer.kWrite, 10000)
    f.Streamer(buf)
    buf.SetReadMode()
    buf.ResetMap()
    buf.SetBufferOffset(0)
    copy = ROOT.TF1()
    copy.Streamer(buf)
    assert h.Fit(f, "SQN").Status() == 0
    assert h.Fit(copy, "SQN").Status() == 0
    # The two starts are the same three numbers and the fit is what ROOT's is, so the two
    # minima are the same digit for digit.
    assert [copy.GetParameter(index) for index in range(3)] == [
        f.GetParameter(index) for index in range(3)
    ]


def test_a_collection_proxy_says_what_a_container_is_and_holds():
    proxy = ROOT.TClass.GetClass("vector<int>").GetCollectionProxy()
    v = ROOT.std.vector["int"]()
    v.push_back(4)
    proxy.PushProxy(v)
    expect(
        ((proxy.GetCollectionType(), proxy.GetType(), proxy.HasPointers()), (1, 3, False)),
        ((proxy.GetValueClass(), proxy.GetCollectionClass().GetName()), (None, "vector<int>")),
        ((proxy.GetProperties(), proxy.Sizeof()), (proxy.kIsInitialized, 24)),
        (proxy.GetIncrement(), 8),
        ((proxy.Size(), proxy.At(0), proxy.At(3)), (1, 4, None)),
    )  # fmt: skip
    proxy.Clear()
    proxy.PopProxy()
    proxy.PopProxy()
    expect((proxy.Size(), 0), (v.size(), 0))


def test_a_proxy_of_a_map_holds_pairs_and_one_of_pointers_says_so():
    mapped = ROOT.TClass.GetClass("map<int,double>").GetCollectionProxy().Generate()
    m = ROOT.std.map["int", "double"]()
    m[1] = 2.0
    mapped.PushProxy(m)
    pointers = ROOT.TVirtualCollectionProxy("vector<TH1F*>")
    bare = ROOT.TVirtualCollectionProxy()
    expect(
        (mapped.GetValueClass().GetName(), "pair<int,double>"),
        (bool(mapped.GetProperties() & mapped.kIsAssociative), True),
        ((mapped.GetType(), mapped.At(0)), (ROOT.EDataType.kInt_t, (1, 2.0))),
        (mapped.New().size(), 0),
        ((pointers.HasPointers(), pointers.GetValueClass().GetName()), (True, "TH1F")),
        ((bare.GetCollectionType(), bare.GetType()), (0, ROOT.EDataType.kOther_t)),
        (bare.New(), None),
        (ROOT.TClass.GetClass("TH1F").GetCollectionProxy(), None),
    )  # fmt: skip


VERSIONS = r"""
class Evo {
public:
   %s a = 1;
};
void evo(const char *name) {
   TFile f(name, "RECREATE");
   Evo e;
   f.WriteObject(&e, "e");
}
"""


def _evo(kind, name):
    run_source(VERSIONS % kind, "evo.C", (name,))
    DECLARED.pop("Evo")


VERSED = """
class Versed {
public:
   int a = 1;
   ClassDef(Versed, 1);
};
"""

#: A file's layout of that member, as ``TStreamerInfo`` records one - its kind, name, title,
#: ROOT's type code, its width, and the array bookkeeping after them - recorded at eight bytes.
LONG64 = ("TStreamerBasicType", "a", "", 16, 8, 1, 0, (0, 0, 0, 0, 0), "Long64_t", ())
#: The same member spelled ``Int_t`` at four bytes, under a type code today's ROOT no longer
#: writes for it: what an old file records, and not a difference.
AS_WIDE = ("TStreamerBasicType", "a", "", 6, 4, 1, 0, (0, 0, 0, 0, 0), "Int_t", ())


def test_a_file_layout_differing_from_the_one_in_memory_names_the_file(capfd):
    """ROOT's ``TStreamerInfo::BuildCheck``, which names the file when a layout of a version
    the class has in memory records a member at another width, and ``CompareContent``, which
    sets that member's two declarations out - once for the class, not once for each file."""
    run_source(VERSED, "versed.C", call=False)
    ROOT.TClass("Versed").GetStreamerInfo()
    reflection.note_file_infos([("Versed", (0x1234567, 1, (LONG64,)))], "one.root")
    reflection.note_file_infos([("Versed", (0x7654321, 1, (LONG64,)))], "two.root")
    printed = capfd.readouterr().err
    assert printed.count("Warning in <TStreamerInfo::BuildCheck>:") == 1
    assert (
        "   The StreamerInfo for version 1 of class Versed read from the file one.root\n"
        "   has a different checksum than the previously loaded StreamerInfo." in printed
    )
    assert (
        "Warning in <TStreamerInfo::CompareContent>: The following data member of\n"
        "the on-file layout version 1 of class 'Versed' differs from \n"
        "the in-memory layout version 1:\n   Long64_t a; //\nvs\n   int a; //" in printed
    )


def test_a_member_as_wide_either_way_is_not_reported(capfd):
    """A number is compared by its width, so a member the file records at the width the class
    in memory gives it is read across and ROOT says nothing - an old file spells ``Int_t``
    under a type code today's ROOT no longer writes for it, and ``io/evolution/ClonesArrayEvo``
    reads such a file and prints nothing - and a class with no layout in memory is not
    reported either."""
    reflection.FILE_INFOS.pop("Versed", None)
    reflection.DISAGREED.discard("Versed")
    run_source(VERSED, "versed.C", call=False)
    reflection.note_file_infos([("Versed", (0x1234, 1, (AS_WIDE,)))], "one.root")
    assert "BuildCheck" not in capfd.readouterr().err
    reflection.note_file_infos([("Elsewhere", (0x5678, 1, (LONG64,)))], "one.root")
    assert "BuildCheck" not in capfd.readouterr().err


def test_a_layout_whose_file_is_unknown_names_no_file(capfd, monkeypatch):
    """``BuildCheck`` names the file a layout came from, so a layout noted when nothing says
    which file it was read from is answered with the members alone."""
    monkeypatch.setattr(streamers, "LAST_SOURCE", "")
    run_source(VERSED, "versed.C", call=False)
    ROOT.TClass("Versed").GetStreamerInfo()
    reflection.note_file_infos([("Versed", (0x1234, 1, (LONG64,)))])
    printed = capfd.readouterr().err
    assert "BuildCheck" not in printed and "   Long64_t a; //" in printed


def test_the_last_file_read_names_the_layout_it_described(capfd, monkeypatch):
    """Opening a file notes its layouts without naming it, so the name the warning gives is
    the one :mod:`xrdroot.streamers` read those layouts from."""
    monkeypatch.setattr(streamers, "LAST_SOURCE", "read.root")
    run_source(VERSED, "versed.C", call=False)
    ROOT.TClass("Versed").GetStreamerInfo()
    reflection.note_file_infos([("Versed", (0x1234, 1, (LONG64,)))])
    assert "class Versed read from the file read.root" in capfd.readouterr().err


def test_a_files_pair_base_is_no_missing_dictionary(capfd):
    """``__pair_base<A,B>`` is not a class a program can ask for - ROOT's ``TClass::Init``
    skips the warning for a ``pair``'s base - so the file ``roottest/root/io/stdpair`` reads,
    which describes one beside its pair, opens without a word about it."""
    reflection.note_file_infos(
        [("__pair_base<edm::Hash<1>,edm::ParameterSetBlob>", (0x2829819F, 1, ()))]
    )
    assert capfd.readouterr().err == ""
    reflection.note_file_infos([("std::__pair_base<int,int>", (0x2829819F, 1, ()))])
    assert capfd.readouterr().err == ""


def test_a_files_instance_of_a_dictionarys_template_needs_no_dictionary(capfd):
    """ROOT asks the interpreter for the class of a name a file describes, and the interpreter
    answers a template's instance from the template: with ``Ref``'s dictionary in the session,
    ``edm::Ref<vector<int>>`` is a type cling can declare, so ``TClass::Init`` makes no
    complaint about it - and without that dictionary it does, as ``pairEnumEvo``'s runs that
    read the file before loading the library print."""
    described = [("edm::Ref<vector<int> >", (0x251EA0D5, 11, ()))]
    reflection.note_file_infos(described)
    assert "no dictionary for class edm::Ref<vector<int> > is available" in capfd.readouterr().err
    ROOT.TClassTable.Add("Ref", 11)
    reflection.note_file_infos(described)
    assert capfd.readouterr().err == ""


def test_a_name_that_is_no_instance_of_anything_needs_its_dictionary(capfd):
    """``<`` alone is no template's instance - a name without one, or whose head is empty, is
    judged by its own dictionary alone."""
    reflection.note_file_infos([("Nowhere", (0x1, 1, ())), ("<odd>", (0x2, 1, ()))])
    printed = capfd.readouterr().err
    assert "no dictionary for class Nowhere is available" in printed
    assert "no dictionary for class <odd> is available" in printed


def test_a_user_class_named_like_roots_own_needs_its_dictionary(capfd):
    """A name's spelling says nothing about whose class it is: ``roottest/root/io/tree``'s
    ``missingClass`` reads a file describing ``TEmcl``, ``TPhysObj``, ``TNonEmcl`` and
    ``TNonPhysObj``, a program's own classes all four, and ROOT warns of each beside the
    ``TTree`` its file describes without a word."""
    reflection.note_file_infos([("TEmcl", (0x7D5A2E11, 1, ()))])
    assert (
        "Warning in <TClass::Init>: no dictionary for class TEmcl is available"
        in capfd.readouterr().err
    )


def test_a_root_class_the_kit_streams_needs_no_dictionary(capfd):
    """ROOT's own classes have the dictionaries its libraries were built with, and the kit
    knows them by what it streams: the layout ``TH1F`` is written with, ``TBasket``'s reader,
    ``THnSparseD``'s branches and ``TRef``'s."""
    described = [
        (name, (index, 1, ()))
        for index, name in enumerate(("TH1F", "TBasket", "THnSparseD", "TRef"))
    ]
    reflection.note_file_infos(described)
    assert capfd.readouterr().err == ""


def test_a_root_class_the_kit_implements_without_a_tobject_needs_no_dictionary(capfd):
    """``TStyle``, ``TCanvas`` and ``TColor`` are ROOT's own classes and have their
    dictionaries, though the namespace's implementations of them derive from no ``TObject``
    - a file describing one opens as quietly as ROOT opens it."""
    reflection.note_file_infos([("TStyle", (0x11, 1, ())), ("TColor", (0x12, 1, ()))])
    assert capfd.readouterr().err == ""


def test_files_layouts_are_numbered_as_met_while_no_class_is_in_memory(capfd):
    _evo("int", "one.root")
    _evo("float", "two.root")
    ROOT.TFile("one.root")
    ROOT.TFile("two.root")
    ROOT.TFile("two.root")
    evo = ROOT.TClass.GetClass("Evo")
    infos = list(evo.GetStreamerInfos())
    assert [(i.GetClassVersion(), i.GetElement(0).GetTypeName()) for i in infos] == [
        (1, "int"),
        (2, "float"),
    ]
    assert evo.GetStreamerInfo(2).GetElement(0).GetTypeName() == "float"
    assert (
        "Warning in <TClass::Init>: no dictionary for class Evo is available"
        in capfd.readouterr().err
    )
    run_source(VERSIONS % "float", "evo.C", call=False)
    evo.GetStreamerInfos().ls()
    printed = capfd.readouterr().out
    assert (
        printed.count("StreamerInfo for class: Evo, checksum=") == 3 and "version=" not in printed
    )
    assert evo.FindStreamerInfo(evo.GetCheckSum()).IsBuilt()


#: A layout of a class nothing in memory describes whose second member is a class the session may
#: or may not know: a class this session has no dictionary for, so the emulated alignment applies.
FIRST = ("TStreamerBasicType", "first", "", 3, 4, 1, 0, (0, 0, 0, 0, 0), "int", ())
SECOND = ("TStreamerObjectAny", "second", "", 62, 24, 1, 0, (0, 0, 0, 0, 0), "ProbeRef", ())
WITH_REF = "pair<First,ProbeRef>"


def _offsets_printed(capfd):
    """The offset each element line of a layout's listing names."""
    ROOT.TClass.GetClass(WITH_REF).GetStreamerInfo().ls()
    return [
        int(line.split("offset=")[1].split()[0])
        for line in capfd.readouterr().out.splitlines()
        if "offset=" in line and " i= " not in line
    ]


#: The same two members as an emulation spells them: the enum kept as the unsigned type it was
#: declared with, every element titled ``Emulation`` - what ``R__CreateEmulatedElement`` makes.
EMULATED = (
    ("TStreamerBasicType", "first", "Emulation", 13, 4, 1, 0, (0, 0, 0, 0, 0), "int", ()),
    ("TStreamerObjectAny", "second", "Emulation", 62, 24, 1, 0, (0, 0, 0, 0, 0), "ProbeRef", ()),
)


def test_a_helper_of_this_kits_is_no_class_of_roots():
    """``Axis`` and ``Field`` are names the kit's modules hold for themselves: a file of a
    program's own class called that is still one ROOT warns has no dictionary."""
    import xrdroot.pyroot.unfold  # noqa: F401 - whose modules import an Axis

    assert "Axis" in reflection._namespace_classes()
    assert reflection._undictionaried("Axis") and reflection._undictionaried("Field")
    assert ROOT.TUUID and not reflection._undictionaried("TUUID")
    assert ROOT.TStyle and not reflection._undictionaried("TStyle")
    assert ROOT.RooRealVar and not reflection._undictionaried("RooRealVar")


def test_a_template_a_bare_declaration_answers_for_is_no_missing_dictionary():
    """A type the interpreter *declares* needs no dictionary, however it is spelled.

    ``cmspair.h`` declares ``edm::Ref`` and the file records its template instance: a class the
    session can describe is one ``TClass::Init`` stays silent about, and ROOT prints no warning in
    ``io/stdpair``'s four ``libtype=2`` families that read their files **after** the include - only
    in the four that read them before it, when nothing was declared yet.
    """
    assert reflection._undictionaried("Probe<int>")
    run_source("class Probe { public: int i = 0; };", "probe.h", call=False)
    assert reflection._has_dictionary("Probe<int>")
    assert not reflection._undictionaried("Probe<int>")


def test_a_class_s_layouts_remember_whether_the_session_described_it_at_the_read(capfd):
    """Which layout is current is decided **when the file is read**, not when it is printed.

    ``io/stdpair``'s ``0_*_1_1`` families read their files before the library load and the
    ``0_*_0_1`` families after it, and a session that learns the class afterwards does not renumber
    the layouts it already holds - so the state is kept beside the layouts, once, as the first of
    them is noted.
    """
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "before.root",
    )
    assert reflection.DESCRIBED[WITH_REF] is None
    reflection.note_generated_dictionary("ProbeRef")
    assert reflection.DESCRIBED[WITH_REF] is None  # read before anything described it
    current = ROOT.TClass.GetClass(WITH_REF)._current_layout()
    assert current is not None and current[0] == 0xB15D1241


def test_a_pair_a_dictionary_describes_still_reads_a_first_record_its_own_spelling_lacks(capfd):
    """A dictionary makes ROOT *emulate* the class, but a file's layout can still be the only one
    there is: the file's first record is then the current layout, as ``io/stdpair``'s mismatched
    orders show."""
    reflection.note_generated_dictionary("ProbeRef")
    reflection.note_file_infos([(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND)))], "one.root")
    assert reflection.DESCRIBED[WITH_REF] == "dictionary"
    current = ROOT.TClass.GetClass(WITH_REF)._current_layout()
    assert current is not None and current[0] == 0xB15D1241


def test_a_pair_the_interpreter_only_declares_is_laid_out_from_the_declaration(capfd):
    """An ``#include`` is a declaration, not a dictionary: the class is laid out **from it**, so its
    own layout is the file's *mapped* spelling - where a loaded library's dictionary makes ROOT
    *emulate* the class and its own layout the emulated one.

    ``io/stdpair`` prints the difference: the four ``libtype=2`` families that read their files
    after ``#include "cmspair.h"`` list the mapped layout as current with the emulated one beside
    it, and the families that read their files before the include or load list whichever record
    came first.
    """
    run_source("class ProbeRef { public: int i = 0; };", "ref.h", call=False)
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "after.root",
    )
    assert reflection.DESCRIBED[WITH_REF] == "declaration"
    current = ROOT.TClass.GetClass(WITH_REF)._current_layout()
    assert current is not None and current[0] == 0xB15D1241


def test_a_pair_a_library_s_dictionary_reaches_is_emulated_before_its_files(capfd):
    """A pair's layouts are the emulation's first when a **library** the session loaded carries a
    dictionary of a member's type, and the file's first record's when nothing does.

    ``io/stdpair`` states it: ``libtype`` 0 and 1 load a library whose ``cmspair.h`` dictionaries
    ``edm::Ref`` and not the pair, and print the emulated layout as the current one whichever
    file is read first; ``kNothing`` and the interpreted ``libtype=2`` print the first record a
    file holds, which is the mapped layout when ``ab02.root`` comes first.
    """
    reflection.note_generated_dictionary("ProbeRef")
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "ab02.root",
    )
    current = ROOT.TClass.GetClass(WITH_REF)._current_layout()
    assert current is not None and current[0] == 0xB5FB752
    assert current[1] == 1  # the class's own version, not the version that record named
    infos = list(ROOT.TClass.GetClass(WITH_REF).GetStreamerInfos())
    assert [info.GetCheckSum() for info in infos] == [0xB5FB752, 0xB15D1241]


def test_a_declared_class_s_file_layout_is_set_against_its_own_emulated_spelling(capfd):
    """A class only an ``#include`` declares is in memory from the first read, so **every** file
    layout is set against it - the current one included - and the emulated copies, which *are*
    that spelling, against nothing.

    ``io/stdpair``'s ``2_*_0_*`` families print the file's mapped layout as ``type= 3
    newtype=13`` read with action ``203`` and the emulated copies plain. Measured on the 6.40
    oracle: the declared class's own layout spells the enum ``kInt`` with ``fNewType`` the
    ``kUInt`` it is today, and ``TStreamerInfo::Compile`` reads a converted member with the
    action ``kConv`` (200) above its type.
    """
    run_source("class ProbeRef { public: int i = 0; }; ", "ref.h", call=False)
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "after.root",
    )
    assert reflection.DESCRIBED[WITH_REF] == "declaration"
    ROOT.TClass.GetClass(WITH_REF).GetStreamerInfo().ls()
    printed = capfd.readouterr().out
    assert "type= 3 newtype=13" in printed
    assert "i= 0, first           type=203" in printed
    assert printed.count("newtype=") == 1  # the emulated copies carry none


def test_a_layout_no_file_recorded_at_the_class_s_version_is_one_root_builds(capfd):
    """``TStreamerInfo::Build`` is what warns of a member no streamer saves, and ROOT builds the
    layout only where no record of the class sits at the version it gives it.

    ``io/stdpair``'s two ``2_*_0_*`` orders say it with the same two files: reading ``ab02.root``
    first records the mapped layout at version 1 and nothing is built; reading ``aa02.root`` first
    records it at version 2, so the class's own version holds no record and the oracle shows the
    layout there with ``fOnFileClassVersion`` 0 and prints the warning.
    """
    run_source("class ProbeRef { public: int i = 0; }; ", "ref.h", call=False)
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "ab02.root",
    )
    capfd.readouterr()
    assert WITH_REF not in reflection.BUILT  # a record of it sits at version 1
    assert reflection._recorded_at(WITH_REF, (0xB15D1241, 1, ()))

    reflection.FILE_INFOS.clear()
    reflection.RECORDED.clear()
    reflection.DESCRIBED.clear()
    reflection.note_file_infos(
        [(WITH_REF, (0xB5FB752, 1, EMULATED)), (WITH_REF, (0xB15D1241, 2, (FIRST, SECOND)))],
        "aa02.root",
    )
    said = capfd.readouterr().err
    assert WITH_REF in reflection.BUILT
    assert not reflection._recorded_at(WITH_REF, (0xB15D1241, 1, ()))
    assert ('Warning in <TStreamerInfo::Build>: ' + WITH_REF + ": ProbeRef has no streamer or"
            ' dictionary, data member "second" will not be saved') in said  # fmt: skip


def test_a_member_spelled_with_a_number_s_code_asks_for_no_streamer():
    """The warning is of a member that **names a class**: a pair's enumeration is a number's code
    and ROOT asks no streamer for it, where its ``edm::Ref`` member is ``kAny`` (62)."""
    assert reflection._streams("int")  # a number needs no streamer
    assert not reflection._streams("ProbeRef")  # declared, not loaded: no streamer either way
    assert reflection._streams("TObject")  # a layout this kit writes
    assert FIRST[3] < reflection._OBJECT_TYPE <= SECOND[3]


def test_a_pair_a_library_dictionaries_is_not_emulated_before_its_files(capfd):
    """A load whose LinkDef selected the **pair itself** gives it a dictionary, so there is no
    emulated layout to build and nothing to adopt: the file's first record is current - which is
    what ``io/stdpair``'s ``3_*`` families print, their current layout being the file's mapped one.
    """
    reflection.note_generated_dictionary(WITH_REF)
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "ab02.root",
    )
    current = ROOT.TClass.GetClass(WITH_REF)._current_layout()
    assert current is not None and current[0] == 0xB15D1241


def test_a_pair_nothing_describes_is_laid_out_from_the_first_record_a_file_holds(capfd):
    """The other side: no library, no dictionary - the class is made *from* the file's first
    record, so that record's layout is the current one and the emulation's is beside it."""
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "ab02.root",
    )
    pair = ROOT.TClass.GetClass(WITH_REF)
    current = pair._current_layout()
    assert current is not None and current[0] == 0xB15D1241
    assert pair.GetStreamerInfos().GetEntries() == 2
    assert pair.GetStreamerInfo(1) is pair.GetStreamerInfo()


def test_a_file_layout_keeps_the_offsets_the_session_did_not_know_yet(capfd):
    """``TStreamerInfo::BuildOld`` lays a file's members out **as the file is read**, and a class
    the session learns afterwards does not move them.

    ``io/stdpair``'s ``2_*_1_*`` families read their files before ``#include "cmspair.h"`` and
    print ``second offset= 8`` - the emulated guess for a class nothing describes - where the
    ``2_*_0_*`` families, which read after the include, print 4. A count of a member's offset that
    is worked out when the layout is *printed* answers 4 in both, which is what round 116 left.
    """
    reflection.note_file_infos([(WITH_REF, (0x5E, 1, (FIRST, SECOND)))], "before.root")
    run_source("class ProbeRef { public: int i = 0; };", "ref.h", call=False)
    assert _offsets_printed(capfd) == [0, 8]


def test_a_file_layout_read_with_the_class_known_puts_the_member_at_four(capfd):
    """The other side of the same rule: known when the file is read, a class the session
    describes aligns at 4 - the alignment of the class's own compiled layout."""
    run_source("class ProbeRef { public: int i = 0; };", "ref.h", call=False)
    reflection.note_file_infos([(WITH_REF, (0x5E, 1, (FIRST, SECOND)))], "after.root")
    assert _offsets_printed(capfd) == [0, 4]


def test_a_load_lays_a_class_s_file_layouts_out_again(capfd):
    """``TClass::Update`` re-emulates a class a load touches and ``BuildOld`` runs a second time,
    so the offsets of the layouts its files were read with are laid out again - which is why
    ``io/stdpair``'s ``0_*_1_1``/``1_*_1_1`` families, read before the load, print 4."""
    reflection.note_file_infos([(WITH_REF, (0x5E, 1, (FIRST, SECOND)))], "before.root")
    assert _offsets_printed(capfd) == [0, 8]
    run_source("class ProbeRef { public: int i = 0; };", "ref.h", call=False)
    reflection.reload_emulated()
    assert _offsets_printed(capfd) == [0, 4]


def test_a_second_load_leaves_a_class_memory_already_describes_alone():
    """``TClass::Update`` re-reads only a class nothing in memory describes: a class the
    session declared keeps the layout it has, though files hold older layouts of it, and a
    load does not re-emulate it - which no test could leave to the order the suite runs in."""
    run_source("class ProbeRef { public: int i = 0; };", "ref.h", call=False)
    assert ROOT.TClass.GetClass("ProbeRef")._layout() is not None
    reflection.note_file_infos([("ProbeRef", (0x5E, 1, (FIRST,)))], "before.root")
    reflection.reload_emulated()
    assert "ProbeRef" not in reflection.RELOADED
    assert ROOT.TClass.GetClass("ProbeRef").GetStreamerInfo().GetClassVersion() == 1


def test_a_versioned_classs_layouts_are_listed_by_version():
    """ROOT lists a versioned class's layouts in the order of their versions, which is not the
    order the files were read in: ``roottest``'s ``AddVersion-1-4`` reads a file holding
    versions 1 and 3 beside a library at version 2 and prints them 1, 2, 3. A class told apart
    by checksum has no version to be sorted by, so it keeps the order it met them in - and the
    layout in memory stays built where a file's does not."""
    _evo("int", "one.root")
    _evo("float", "two.root")
    ROOT.TFile("one.root")
    ROOT.TFile("two.root")
    run_source(
        VERSIONS.replace("public:", "public: ClassDef(Evo, 3)") % "double", "evo.C", call=False
    )
    infos = list(ROOT.TClass.GetClass("Evo").GetStreamerInfos())
    assert [(i.GetClassVersion(), i.GetElement(0).GetTypeName()) for i in infos] == [
        (1, "int"),
        (2, "float"),
        (3, "double"),
    ]
    assert [i.IsBuilt() for i in infos] == [False, False, True]


def test_a_versioned_classs_layouts_are_indexed_by_version_and_a_hole_stays_empty():
    """ROOT's ``fStreamerInfo`` is a ``TObjArray`` indexed by class version, so a class whose
    files recorded versions 2 and 3 has an empty slot at 1 and ``GetSize()`` 4 - and asking for
    a version the class has no layout of answers the class's current one
    (``TClass::GetStreamerInfo`` is ``At(version)`` with a fall-back to it)."""
    reflection.FILE_INFOS["Gapped"] = [
        (0x11, 2, (("TStreamerBasicType", "x", "", 3, 4, 0, 0, (0, 0, 0, 0, 0), "int", ()),)),
        (0x12, 3, (("TStreamerBasicType", "x", "", 7, 4, 0, 0, (0, 0, 0, 0, 0), "float", ()),)),
    ]
    gapped = ROOT.TClass("Gapped")
    infos = gapped.GetStreamerInfos()
    # The array reports the **room** ROOT's ``fStreamerInfo`` has, not the entries it holds:
    # the 6.40 oracle answers ``GetSize() 13`` for a class of two layouts (`probe/lists.C`).
    assert infos.GetSize() == 13
    assert infos.At(1) is None
    assert (infos.At(2).GetClassVersion(), infos.At(3).GetClassVersion()) == (2, 3)
    # A version the class has no layout of answers the class's current one, which for a class
    # nothing in memory describes is the first layout a file gave it.
    assert gapped.GetStreamerInfo(1).GetClassVersion() == 2
    assert [info.GetClassVersion() for info in infos] == [2, 3]
    assert gapped.GetStreamerInfo(2).GetElement(0).GetTypeName() == "int"


def test_a_member_is_laid_out_on_the_alignment_the_session_s_own_dictionaries_give_it():
    """``TStreamerInfo::BuildOld`` rounds each member to its alignment, and the alignment follows
    what the session knows: eight for a container - the 6.40 oracle puts a ``pair<int,string>``'s
    string at 8 - four for a number or a class a dictionary has declared, and **eight for a class
    no dictionary has**, which is ROOT's emulated guess and the whole of ``io/stdpair``'s
    ``offset= 4``-against-``8`` split: the twenty-eight families whose run loads a dictionary say
    4 and the twelve that load nothing say 8."""
    made = reflection.element_of
    basic = made(("TStreamerBasicType", "n", "", 3, 4, 0, 0, (0,) * 5, "int", ()))
    string = made(("TStreamerSTL", "s", "", 500, 0, 0, 0, (0,) * 5, "string", ()))
    flag = made(("TStreamerBasicType", "b", "", 18, 1, 0, 0, (0,) * 5, "bool", ()))
    known = made(("TStreamerObject", "a", "", 61, 24, 0, 0, (0,) * 5, "TNamed", ()))
    unknown = made(("TStreamerObject", "r", "", 62, 24, 0, 0, (0,) * 5, "edm::Ref<int>", ()))
    assert reflection._alignment_of(basic, 4) == 4
    assert reflection._alignment_of(string, 0) == 8
    assert reflection._alignment_of(flag, 1) == 1
    assert reflection._alignment_of(known, 24) == 4
    assert reflection._alignment_of(unknown, 24) == 8


def test_a_type_has_a_dictionary_through_the_template_that_answers_for_it():
    """A number needs none and a class ``winfo`` describes has one; a pointer is the type it points
    at; and a template instance answers only when its template does - which is how ``cmspair.h``'s
    ``edm::Ref`` puts ``io/stdpair``'s member at 4 once the library is loaded, and why a session
    that has loaded nothing answers nothing for it."""
    assert reflection._has_dictionary("int")
    assert reflection._has_dictionary("TNamed")
    assert reflection._has_dictionary("TNamed*")
    assert not reflection._has_dictionary("Nonexistent")
    assert not reflection._has_dictionary("const Nonesuch *")
    assert not reflection._has_dictionary("pair<int,string>")


def test_a_load_registers_an_emulated_class_s_layout_a_second_time():
    """ROOT's ``TClass::Update`` emulates a class again when the classes its members hold arrive
    with a dictionary, so ``fStreamerInfo`` holds the class's current layout **twice** - which
    ``pairEnumEvo`` prints as a block of its own - and ``GetStreamerInfo`` answers the array's
    ``At(version)``, duplicate included. A class the session describes in memory is not reloaded."""
    layout = (("TStreamerBasicType", "x", "", 3, 4, 0, 0, (0,) * 5, "int", ()),)
    reflection.note_file_infos([("Reloaded", (0x51, 1, layout)), ("InMemory", (0x52, 1, layout))])
    reloaded = ROOT.TClass("Reloaded")
    assert [e.GetClassVersion() for e in reloaded.GetStreamerInfos()] == [1]
    reflection.reload_emulated()
    infos = reloaded.GetStreamerInfos()
    assert [e.GetClassVersion() for e in infos] == [1, 1]
    assert infos.At(2) is not infos.At(1)
    assert reloaded.GetStreamerInfo(2) is infos.At(2)
    assert reloaded.GetStreamerInfo(1) is infos.At(1)


def test_a_pair_is_warned_of_when_nothing_in_the_session_answers_for_it(capfd):
    """ROOT hands a ``pair`` to its interpreter as one class: with a dictionary loaded for an
    argument's template - ``edm::Ref<...>`` - the pair is silent; with nothing loaded it is
    warned of, as ``io/stdpair``'s twelve dictionary-less families print."""
    reflection.note_file_infos(
        [("pair<reco::Muon::MuonTrackType,edm::Ref<reco::Track> >", (0x31, 1, ()))]
    )
    assert "no dictionary for class pair<reco::Muon::MuonTrackType," in capfd.readouterr().err
    reflection.note_file_infos([("pair<int,string>", (0x32, 1, ()))])
    assert "pair<int,string>" not in capfd.readouterr().err
    # A template that is no pair is a name ROOT's own dictionaries answer for, so no warning.
    reflection.note_file_infos([("vector<int>", (0x33, 1, ()))])
    assert "vector<int>" not in capfd.readouterr().err


def test_a_classs_layouts_array_is_the_one_it_keeps():
    """ROOT keeps the layouts array per class, so asking twice hands back the same one - which is
    also what makes an entry comparable with ``GetStreamerInfo``'s answer by identity, as
    ``roottest``'s ``pairEnumEvo`` compares them."""
    reflection.FILE_INFOS["Kept"] = [
        (0x21, 2, (("TStreamerBasicType", "x", "", 3, 4, 0, 0, (0, 0, 0, 0, 0), "int", ()),)),
        (0x22, 3, (("TStreamerBasicType", "x", "", 7, 4, 0, 0, (0, 0, 0, 0, 0), "float", ()),)),
    ]
    kept = ROOT.TClass("Kept")
    first = kept.GetStreamerInfos()
    assert kept.GetStreamerInfos() is first
    assert kept.GetStreamerInfo(2) is first.At(2)


def test_a_layout_the_class_in_memory_has_is_not_noted_again():
    run_source(
        VERSIONS.replace("public:", "public: ClassDef(Evo, 1)") % "short", "evo.C", ("v.root",)
    )
    ROOT.TFile("v.root")
    assert ROOT.TClass.GetClass("Evo").GetStreamerInfos().GetEntries() == 1


def test_a_files_description_that_cannot_be_read_notes_nothing(monkeypatch):
    from xrdroot.errors import FormatError
    from xrdroot.pyroot.core import files

    def broken(source):
        raise FormatError("no")

    monkeypatch.setattr("xrdroot.streamers.read_infos", broken)
    files._note_layouts(type("Reading", (), {"_source": None})())


def test_a_file_without_a_description_describes_nothing():
    from xrdroot.streamers import read_infos

    assert read_infos(type("Source", (), {"info": (0, 0)})()) == []


def test_elements_answer_for_their_type_and_place_and_objects_are_destroyed():
    element = ROOT.TStreamerElement(
        ("TStreamerBasicType", "x", "", 3, 4, 0, 0, (0,) * 5, "int", ())
    )
    assert (element.GetTypeName(), element.GetOffset()) == ("int", 0)
    closed = []
    held = type("Held", (), {"_destruct": lambda self: closed.append(1)})()
    ROOT.TClass("Held").Destructor(held)
    assert closed == [1]


def test_a_value_of_a_type_nothing_makes_is_none_and_a_proxy_of_nothing_clears_nothing():
    from xrdroot.pyroot.core.declared import new_value

    assert new_value("NoSuchClassAtAll") is None and new_value("TNamed").GetName() == ""
    proxy = ROOT.TVirtualCollectionProxy("vector<int>")
    proxy.Clear()
    proxy.PushProxy((1, 2))
    proxy.Clear()
    assert proxy.Size() == 2


MAPS = r"""
#include <map>
#include "TBufferFile.h"
class Leaf : public TObject {
public:
   int v = 3;
   ClassDefOverride(Leaf, 1);
};
class Tree {
public:
   std::map<std::string, Leaf*> leaves;
   std::map<int, std::string> empty;
};
void maps(const char *name) {
   Tree t;
   t.leaves["a"] = new Leaf();
   TFile f(name, "RECREATE");
   f.WriteObject(&t, "t");
   TBufferFile b(TBuffer::kWrite);
   std::map<int, int> m;
   m[1] = 2;
   b.WriteObjectAny(&m, TClass::GetClass("map<int,int>"));
   b.SetReadMode();
   b.Reset();
   void *read = b.ReadObjectAny(TClass::GetClass("map<int,int>"));
   std::map<int, int> *back = (std::map<int, int> *)read;
   printf("%d\n", (*back)[1]);
}
"""


def test_a_map_of_pointers_to_objects_goes_out_and_comes_back(capfd):
    run_source(MAPS, "maps.C", ("maps.root",))
    assert capfd.readouterr().out == "2\n"
    tree = ROOT.TFile("maps.root").Get("t")
    assert tree.leaves["a"].v == 3 and tree.empty.size() == 0


def test_cling_s_optimisation_level_is_no_command_to_refuse():
    assert ROOT.gROOT.ProcessLine(".O0") == 0
    assert (ROOT.TObject.kSingleKey, ROOT.TObject.kOverwrite, ROOT.TNamed.kCanDelete) == (1, 2, 1)


def test_a_map_of_pointers_written_object_wise_reads_pair_by_pair():
    from xrdroot.buffer import Buffer
    from xrdroot.interp import _pointer_map

    step = _pointer_map("map<int,TNamed*>", type("Source", (), {"streamers": dict})(), ())
    raw = bytes.fromhex("4000000e000a000000010000000700000000")
    assert step(Buffer(raw), {}) == [(7, None)]
    assert _pointer_map("map<int,TNamed>", None, ()) is None


def test_an_array_lists_what_it_holds_and_passes_over_its_empty_slots(capsys):
    held = ROOT.TObjArray()
    held.AddAt(ROOT.TNamed("n", "t"), 2)
    held.ls()
    assert capsys.readouterr().out.count("OBJ: TNamed") == 1
    _evo_declared()
    from xrdroot.pyroot.core.declared import new_value

    assert ROOT.TClass("Evo").New().a == 1 and new_value("Evo").a == 1


def _evo_declared():
    run_source(VERSIONS % "int", "evo.C", call=False)


STREAMED = r"""
#include "TBufferFile.h"
class simple {
public:
   int i = 0;
   float f = 0;
   simple() {}
   simple(int) : i(3), f(1.5) {}
   ClassDef(simple, 2);
};
void streamed() {
   TBufferFile buf(TBuffer::kWrite);
   simple out(3);
   out.Streamer(buf);
   buf.SetReadMode();
   buf.Reset();
   simple in;
   in.Streamer(buf);
   printf("%d %g %s\n", in.i, in.f, in.IsA()->GetName());
}
"""


def test_classdef_gives_a_class_its_own_streamer_and_isa(capfd):
    run_source(STREAMED, "streamed.C")
    assert capfd.readouterr().out == "3 1.5 simple\n"


def test_get_class_info_answers_for_a_class_something_describes_and_null_otherwise():
    """A macro asks ``cl->GetClassInfo() == 0`` to decide whether to load a dictionary first,
    so a class that is here answers with one and a class nobody describes with nothing."""
    _declared()
    known = ROOT.TClass.GetClass("Named").GetClassInfo()
    expect(
        ((known.IsValid(), known.GetName(), known.Tagnum()), (True, "Named", 0)),
        (known.Size() > 0, True),
        (repr(known), "<ClassInfo_t of Named>"),
        (ROOT.TClass.GetClass("vector<int>").GetClassInfo().GetName(), "vector<int>"),
        (ROOT.TClass.GetClass("NobodyKnowsThis").GetClassInfo(), None),
    )


def test_has_interpreter_info_answers_for_a_class_the_interpreter_describes():
    """``HasInterpreterInfo`` tells ROOT whether the class has a declaration to build a
    ``TStreamerInfo`` from: one PyROOT has, one C++ declared and a container do, a class
    nobody describes does not."""
    _declared()
    expect(
        (ROOT.TClass.GetClass("Named").HasInterpreterInfo(), True),
        (ROOT.TClass.GetClass("TNamed").HasInterpreterInfo(), True),
        (ROOT.TClass.GetClass("vector<int>").HasInterpreterInfo(), True),
        (ROOT.TClass.GetClass("NobodyKnowsThis").HasInterpreterInfo(), False),
    )


def test_an_enum_constant_is_one_of_a_class_s_data_members_as_cpp_lists_it():
    """A dictionary lists ``TObject::kZombie`` among ``TNamed``'s public data members, so a
    macro looking for it finds it - and a class nothing describes has no constants."""
    from xrdroot.pyroot.core.reflection import _is_constant

    members = ROOT.gROOT.GetClass("TNamed").GetListOfAllPublicDataMembers()
    named = [member.GetName() for member in members]
    assert "kZombie" in named and "kIsOnHeap" in named and "fName" in named
    assert ROOT.gROOT.GetClass("TNamed").GetDataMember("kZombie").GetName() == "kZombie"
    assert ROOT.gROOT.GetClass("TNamed").GetDataMember("notAMember") is None
    assert [_is_constant(name, value) for name, value in
            (("kZombie", 1), ("fName", 1), ("kThing", "text"), ("ALLCAPS", 2), ("CamelCase", 3))
            ] == [True, False, False, True, False]  # fmt: skip
    assert ROOT.TObject.kZombie == 0x04000000 and ROOT.TH1F.kIsOnHeap == 0x01000000
    assert list(ROOT.TClass("NobodyKnowsThis").GetListOfDataMembers()) == []


def test_a_class_lists_the_enums_it_declares_and_an_empty_list_for_none():
    """``TClass::GetListOfEnums`` is the session's table filtered by owner, as ROOT's is: a
    class declaring no enumeration answers with an empty list rather than ``nullptr``, which
    is what roottest's ``execEnumsTest`` walks."""
    nested = troot.note_enum("A::B::C::enumC1", [("kClassEnumC1A", 0)])
    sibling = troot.note_enum("A::B::C::enumC2", [("kClassEnumC2A", 0)])
    troot.note_enum("A::B::enumB", [("kClassEnumB1", 0)])
    troot.note_enum("ETest", [("kA", 3)])
    listed = ROOT.TClass.GetClass("A::B::C").GetListOfEnums()
    assert listed.ClassName() == "TListOfEnums"
    assert list(listed) == [nested, sibling]
    assert listed.FindObject("enumC1") is nested
    # The flag ROOT reads the class's payload for fills the same table in, so it adds nothing.
    assert list(ROOT.TClass.GetClass("A::B::C").GetListOfEnums(True)) == [nested, sibling]
    assert ROOT.TClass.GetClass("TNamed").GetListOfEnums().GetSize() == 0
    assert list(ROOT.TClass("NobodyKnowsThis").GetListOfEnums()) == []


def test_a_namespace_answers_with_the_enums_declared_in_it():
    """A namespace is a ``TClass`` too, and ``TClass::GetClass("N")->GetListOfEnums()`` is
    how ``runTEnum`` reaches ``N::namespaceEnum`` - the enum's owner is what owns it."""
    namespaced = troot.note_enum("N::namespaceEnum", [("kNamespace", 1)])
    troot.note_enum("N2::otherEnum", [("kOther", 1)])
    assert namespaced.GetClass() is not None
    assert list(ROOT.TClass.GetClass("N", True).GetListOfEnums()) == [namespaced]


def test_a_file_written_before_a_class_had_a_version_is_listed_above_the_librarys():
    """ROOT records version 1 for a class whose library had none when the file was written, so
    that layout belongs above the in-memory one rather than at 1 where ``ClassDef`` put it -
    ``AddVersion-1-3`` reads a version-1 file beside a library at version 3."""
    from xrdroot.pyroot.core.reflection import _free_version

    run_source(
        VERSIONS.replace("public:", "public: ClassDef(Evo, 3)") % "long", "evo.C", call=False
    )
    assert _free_version("Evo", 1, {3}) == 1


def test_an_emulated_classs_second_layout_takes_the_next_number():
    """A class nothing in memory describes is emulated from its files and ROOT numbers the
    layouts as they come, so a version already taken gets the next number."""
    from xrdroot.pyroot.core.reflection import _free_version

    _evo("int", "one.root")
    ROOT.TFile("one.root")
    assert _free_version("Evo", 1, {1}) == 2


#: A class with what a program searching it by prototype has to tell apart: two overloads of
#: one name that differ only in constness, a constructor, a destructor, a conversion, a
#: member function template, and functions declared inline in the class and out of it.
OVERLOADED = r"""
class Holder {
   int fValue;
   static const int fConfig;
public:
   Holder(const char *name) { fValue = 0; }
   Holder() { fValue = 0; }
   ~Holder() {}
   int data() const { return fValue; }
   int& data() { return fValue; }
   int value() { return fValue; }
   static const int& config() { return fConfig; }
   operator int() const { return 0; }
   template <typename T> int templated() { return fValue; }
   inline int declared() const;
   int outOfLine();
   int two(int a, const char *b) const { return fValue + a; }
   int mapped(std::map<int, double> m) const { return fValue; }
};
const int Holder::fConfig = 3;
inline int Holder::declared() const { return fValue; }
int Holder::outOfLine() { return fValue; }
"""


def _holder():
    run_source(OVERLOADED, "holder.C", call=False)
    return ROOT.TClass.GetClass("Holder")


def test_a_declared_class_lists_each_overload_its_translation_describes():
    """A const function and a non-const one of the same parameters are two overloads, and a
    function declared in the class and defined outside it is one - listed once.

    A member function template is not here: ``GetFunctionTemplate`` lists it, as ROOT's own
    ``TListOfFunctions`` does for a class it described without one. The copy constructor and
    copy assignment are, because the class's destructor only takes the move pair away.
    """
    holder = _holder()
    names = [method.GetName() for method in holder.GetListOfMethods()]
    assert names == ["Holder", "Holder", "~Holder", "data", "data", "value", "config",
                     "operator int", "declared", "outOfLine", "two", "mapped", "Holder",
                     "operator="]  # fmt: skip
    assert holder.GetListOfMethods().At(0) is holder.GetListOfMethods().At(0)


#: Four classes that differ in which of C++'s special members they spell, as the ROOT 6.40.04
#: oracle lists them: nothing declared, a destructor, and a constructor template alongside a
#: declared default and ``char*``. The signatures are what ``TListOfFunctions`` answers with.
SPECIALS = r"""
struct Nothing { int a; };
struct OwnDtor { virtual ~OwnDtor() {} double d; };
struct Declared {
   const char *fMember = nullptr;
   template <class T = float> Declared(char) : fMember(T()) {}
   Declared(char *) {}
   Declared() = default;
};
"""


def _signatures(name: str) -> list[tuple[str, str]]:
    run_source(SPECIALS, "specials.C", call=False)
    found = ROOT.TClass.GetClass(name).GetListOfMethods()
    return [(method.GetName(), method.GetSignature()) for method in found]


def test_a_class_that_declares_nothing_is_listed_with_the_pair_it_can_still_be_copied_by():
    """``Nothing`` has no member of its own, and a dictionary still describes the six C++ gives."""
    assert _signatures("Nothing") == [
        ("Nothing", "()"),
        ("Nothing", "(const Nothing&)"),
        ("operator=", "(const Nothing&)"),
        ("Nothing", "(Nothing&&)"),
        ("operator=", "(Nothing&&)"),
        ("~Nothing", "()"),
    ]


def test_a_destructor_of_its_own_leaves_a_class_the_copy_pair_and_no_move():
    """C++ suppresses the move operations for a class whose destructor it did not write."""
    assert _signatures("OwnDtor") == [
        ("~OwnDtor", "()"),
        ("OwnDtor", "()"),
        ("OwnDtor", "(const OwnDtor&)"),
        ("operator=", "(const OwnDtor&)"),
    ]


def test_a_constructor_template_is_no_constructor_of_the_class_that_declares_it():
    """ROOT lists four constructors for ``Declared`` - and ``GetFunctionTemplate`` the fifth."""
    assert _signatures("Declared") == [
        ("Declared", "(char*)"),
        ("Declared", "()"),
        ("Declared", "(const Declared&)"),
        ("operator=", "(const Declared&)"),
        ("Declared", "(Declared&&)"),
        ("operator=", "(Declared&&)"),
        ("~Declared", "()"),
    ]
    templated = ROOT.TClass.GetClass("Declared").GetFunctionTemplate("Declared")
    assert templated is not None


def test_a_method_is_found_by_name_and_prototype_and_says_what_it_returns():
    holder = _holder()
    nonconst = holder.GetMethodWithPrototype("data", "")
    assert (nonconst.GetName(), nonconst.GetReturnTypeName()) == ("data", "int&")
    assert (nonconst.GetPrototype(), nonconst.GetClass()) == ("int& Holder::data()", holder)
    const = holder.GetMethodWithPrototype("data", "", True)
    assert const.GetReturnTypeName() == "int"
    assert holder.GetMethodWithPrototype("data", "int&") is None  # a parameter, not a return
    assert holder.GetMethod("value", "", True) is None  # no const overload to find
    assert holder.GetMethod("nothing", "") is None


def test_an_exact_search_wants_the_type_as_it_is_declared_and_a_conversion_does_not():
    holder = _holder()
    assert holder.GetMethodWithPrototype("Holder", "char*", False) is not None
    assert holder.GetMethodWithPrototype("Holder", "char*", False, ROOT.kExactMatch) is None
    exact = holder.GetMethodWithPrototype("Holder", "const char*", False, ROOT.kExactMatch)
    assert exact is not None


def test_a_constructor_a_destructor_and_a_conversion_say_what_they_are():
    holder = _holder()
    constructor = holder.GetMethod("Holder", "", True)
    assert constructor.ExtraProperty() & ROOT.kIsConstructor
    assert constructor.GetReturnTypeName() == "Holder"
    destructor = holder.GetMethodWithPrototype("~Holder", "", True)
    assert destructor.ExtraProperty() & ROOT.kIsDestructor
    conversion = holder.GetMethodWithPrototype("operator int", "", True)
    assert conversion.ExtraProperty() == ROOT.kIsConversion | ROOT.kIsInlined
    assert holder.GetMethod("data", "") is not None


def test_a_function_defined_in_its_class_is_inline_and_one_defined_out_of_it_is_not():
    holder = _holder()
    assert holder.GetMethod("declared", "").ExtraProperty() & ROOT.kIsInlined
    assert not holder.GetMethod("outOfLine", "").ExtraProperty() & ROOT.kIsInlined


def test_a_parameter_list_is_split_at_the_commas_no_bracket_holds():
    """``GetMethod``'s prototype is a list of types, and a type of its own may hold commas -
    ``map<int, double>`` - which do not start the next parameter."""
    holder = _holder()
    assert holder.GetMethodWithPrototype("two", "int, char*") is not None
    assert holder.GetMethodWithPrototype("mapped", "map<int, double>") is not None
    assert holder.GetMethodWithPrototype("mapped", "map<int, double>, int") is None


def test_a_member_function_template_is_found_as_one():
    holder = _holder()
    found = holder.GetFunctionTemplate("templated")
    assert found is not None and found.GetName() == "templated"
    assert found.ExtraProperty() & ROOT.kIsInlined
    assert found.ExtraProperty() & ROOT.kIsCompiled  # ROOT's bit for a template's function
    assert holder.GetFunctionTemplate("data") is None
    # a class of no templates has none, and a class only the interpreter describes neither
    assert ROOT.TClass.GetClass("Base").GetFunctionTemplate("templated") is None
    assert ROOT.TClass("vector<int>").GetFunctionTemplate("templated") is None


def test_a_function_only_a_python_name_gives_says_nothing_of_its_prototype():
    """Python-only methods without C++ signatures answer empty prototype metadata."""
    cloned = ROOT.TObject.Class().GetMethodAny("Clone")
    assert cloned.GetName() == "Clone"
    assert (cloned.ExtraProperty(), cloned.GetReturnTypeName()) == (0, "")
    assert cloned.GetPrototype() == "Clone(...)"
    assert ROOT.TObject.Class().GetMethod("Clone", "int") is None


#: A class of one member of a class, one of a container of it, and a number.
HOLDING = r"""
#include <vector>
class Element { public: int x; };
class Container { public: std::vector<Element> items; Element one; int n; };
"""


def test_the_classes_no_dictionary_describes_are_a_class_and_what_its_members_are():
    run_source(HOLDING, "holding.C", call=False)
    found = ROOT.THashTable()
    ROOT.TClass.GetClass("Container").GetMissingDictionaries(found)
    assert sorted(item.GetName() for item in found) == ["Container", "Element", "vector<Element>"]


def test_a_class_a_dictionary_describes_is_not_missing_and_its_members_still_are():
    run_source(HOLDING, "holding.C", call=False)
    reflection.GENERATED.add("Container")
    found = ROOT.THashTable()
    ROOT.TClass.GetClass("Container").GetMissingDictionaries(found)
    assert sorted(item.GetName() for item in found) == ["Element", "vector<Element>"]
    assert not ROOT.TClass("TList")._dictless()  # one of ROOT's own is described


def test_a_recursion_walks_into_the_classes_it_found_and_a_wrapper_holds_what_it_is_of():
    run_source(HOLDING, "holding.C", call=False)
    held = ROOT.THashTable()
    ROOT.TClass.GetClass("std::unique_ptr<Element>").GetMissingDictionaries(held, True)
    assert [item.GetName() for item in held] == ["Element"]
    assert ROOT.TClass("array<long, 4>")._dictless() is False
    assert ROOT.TClass("vector<int>")._dictless() is False  # a dictionary instantiates it
    assert ROOT.TClass("vector<Element>")._dictless() is True


#: A class deriving from one no dictionary describes, holding one made by a program's own
#: template, a pointer to a class - two of them - and members that name no class at all.
DERIVED_HOLDING = r"""
#include <array>
#include <map>
template <typename T> class Box { T held; };
class Base { public: int b; };
class Element { public: int x; };
class Derived : public Base {
public:
   Box<Element> box;
   Element *ptr;
   Element *other;
   std::array<Element, 4> arr;
   std::vector<char*> words;
   int counts[3];
   double d;
};
"""


def test_a_base_and_a_pointer_to_a_class_are_missing_and_a_number_is_no_class():
    """A class no dictionary describes is reported with its base, the class a pointer member
    is of - once, however many members are of it - and the class a program's own template
    makes; a number, an array of them and what a wrapper holds where it is no class are not."""
    run_source(DERIVED_HOLDING, "derived.C", call=False)
    found = ROOT.THashTable()
    ROOT.TClass.GetClass("Derived").GetMissingDictionaries(found)
    assert sorted(item.GetName() for item in found) == [
        "Base",
        "Box<Element>",
        "Derived",
        "Element",
    ]


def test_a_hash_table_says_itself_when_it_holds_nothing():
    """``THashTable::Empty`` is ROOT's name for what ``IsEmpty`` says, which roottest's
    ``checkMissingDictionaries`` asks after it has filled a table by name."""
    held = ROOT.THashTable()
    assert held.Empty()
    held.Add(ROOT.TClass("Container"))
    assert not held.Empty()
    held.Clear()
    assert held.Empty()


#: A file's layout of a versioned class, naming the member ``int myvar_one`` where the class
#: in memory declares ``double mydouble_two`` - ``roottest``'s ``checkWarn``, whose class is
#: given a version of its own in each macro.
ON_FILE_INT = ("TStreamerBasicType", "myvar_one", "", 3, 4, 1, 0, (0, 0, 0, 0, 0), "int", ())


def _renamed_class(name, spelling):
    run_source(VERSED.replace("Versed", name).replace("int a = 1", f"{spelling} = 1"),
               f"{name}.C", call=False)  # fmt: skip


def test_a_member_the_file_names_differently_is_set_against_the_class_s_own(capfd):
    """``roottest``'s ``checkWarn`` opens a file recording ``int myvar_one`` where the class in
    memory declares ``double mydouble_two``: once the class's streamer information has been asked
    for, its layout sits at the version's slot, so ROOT pairs the two members by where each comes
    - not by name - and sets the two declarations out."""
    _renamed_class("Renamed", "double mydouble_two")
    ROOT.TClass("Renamed").GetStreamerInfo()
    reflection.note_file_infos([("Renamed", (0x1234567, 1, (ON_FILE_INT,)))], "data1.root")
    printed = capfd.readouterr().err
    assert "Warning in <TStreamerInfo::BuildCheck>:" in printed
    assert "   int myvar_one; //\nvs\n   double mydouble_two; //" in printed


def test_a_class_nobody_asked_about_leaves_the_file_its_version_s_slot(capfd):
    """``checkWarn``'s second case compiles the class and opens the file without asking for its
    streamer information first: ROOT finds that version's slot empty, keeps the file's layout as
    that version's own, and says the class should be given the next version - and the member the
    class declares under another name is the one the file's layout is missing."""
    _renamed_class("Fresh", "double mydouble_two")
    reflection.note_file_infos([("Fresh", (0x1234567, 1, (ON_FILE_INT,)))], "data1.root")
    printed = capfd.readouterr().err
    assert (
        "Warning in <TStreamerInfo::BuildCheck>: \n"
        "   The StreamerInfo of class Fresh read from file data1.root\n"
        "   has the same version (=1) as the active class but a different checksum.\n"
        "   You should update the version to ClassDef(Fresh,2)." in printed
    )
    assert (
        "the in-memory layout version 1 of class 'Fresh' is missing from \n"
        "the on-file layout version 1:\n   int myvar_one; //" in printed
    )


def test_a_class_a_header_only_declares_keeps_the_file_s_layout_quietly(capfd):
    """``datamodelevolution``'s ``test3`` opens a file of classes its headers declare and nothing
    versions: ROOT emulates such a class from the file's own layout, so the file's layout is that
    class's, whatever checksum the class in memory computes, and no version is to be updated."""
    run_source("class Bare { public: int myvar_one; };", "bare.h", call=False)
    reflection.note_file_infos([("Bare", (0x1234567, 1, (ON_FILE_INT,)))], "data1.root")
    assert "Bare" not in capfd.readouterr().err


def test_a_member_named_in_both_layouts_is_never_paired_by_position(capfd):
    """A file that names a member the class has is set against that member, so a layout with
    one member the class shares and one it does not names only the one it cannot read."""
    run_source(VERSED, "versed.C", call=False)
    somewhere = (*ON_FILE_INT[:1], "b", *ON_FILE_INT[2:])
    reflection.note_file_infos([("Versed", (0x1234567, 1, (LONG64, somewhere)))], "one.root")
    printed = capfd.readouterr().err
    assert "   Long64_t a; //\nvs\n   int a; //" in printed
    assert "myvar_one" not in printed


def test_a_dictionary_loaded_after_the_file_is_a_post_load_check(capfd):
    """``roottest``'s ``checkWarn0`` reads ``data1.root`` and then loads the class: the file's
    layout is the only description of the class there was, so ROOT says the version should be
    updated and lists the members the class in memory does not declare."""
    reflection.note_file_infos([("Renamed", (0x1234567, 1, (ON_FILE_INT,)))], "data1.root")
    _renamed_class("Renamed", "double mydouble_two")
    capfd.readouterr()
    reflection.note_generated_dictionary("Renamed")
    printed = capfd.readouterr().err
    assert (
        "Warning in <TClass::PostLoadCheck>: \n"
        "   The StreamerInfo version 1 for the class Renamed which was read\n"
        "   from a file previously opened has the same version as the active class\n"
        "   but a different checksum. You should update the version to ClassDef(Renamed,2).\n"
        "   Do not try to write objects with the current class definition,\n"
        "   the files will not be readable.\n" in printed
    )
    assert (
        "Warning in <TStreamerInfo::CompareContent>: The following data member of\n"
        "the in-memory layout version 1 of class 'Renamed' is missing from \n"
        "the on-file layout version 1:\n   int myvar_one; //" in printed
    )


def test_a_dictionary_is_checked_against_the_file_once(capfd):
    """ROOT warns once per class however many dictionaries a session loads of it, so a second
    load of the class says nothing."""
    reflection.note_file_infos([("Renamed", (0x1234567, 1, (ON_FILE_INT,)))], "data1.root")
    _renamed_class("Renamed", "double mydouble_two")
    reflection.note_generated_dictionary("Renamed")
    capfd.readouterr()
    reflection.note_generated_dictionary("Renamed")
    assert "PostLoadCheck" not in capfd.readouterr().err


def test_a_dictionary_of_a_class_no_file_disagrees_with_says_nothing(capfd):
    """A class whose layout in memory nothing disagrees with - no file read it, or a file whose
    checksum is the class's own - is loaded without a word."""
    run_source(VERSED, "versed.C", call=False)
    reflection.note_generated_dictionary("Versed;Nonesuch")
    assert "PostLoadCheck" not in capfd.readouterr().err
    checksum = reflection.TClass("Versed")._layout()[0]
    reflection.note_file_infos([("Versed", (checksum, 1, (LONG64,)))], "same.root")
    reflection.note_generated_dictionary("Versed")
    assert "PostLoadCheck" not in capfd.readouterr().err


def test_a_file_layout_of_a_class_with_no_classdef_is_no_post_load_check(capfd):
    """A class declared without ``ClassDef`` is told apart by checksum rather than by version,
    so a file's layout of it is no version the class failed to update."""
    run_source("class Forin {\npublic:\n   int a = 1;\n};\n", "forin.C", call=False)
    reflection.note_file_infos([("Forin", (0x1234567, 1, (ON_FILE_INT,)))], "data1.root")
    reflection.note_generated_dictionary("Forin")
    assert "PostLoadCheck" not in capfd.readouterr().err


def test_a_layout_the_class_in_memory_disowns_is_listed_as_roots_file_layout(capfd):
    """A file's layout of a version the class in memory also has, with a checksum of its own,
    stays the class's current one - ROOT warns the class should be given the next version
    rather than replacing it - and is listed with each element set against nothing: a type a
    hundred above the file's own, no new type, and the missing offset."""
    reflection.note_file_infos([("Owned", (0x589374F7, 1, (ON_FILE_INT,)))], "data1.root")
    _renamed_class("Owned", "double mydouble_two")
    info = ROOT.TClass.GetClass("Owned").GetStreamerInfo()
    assert (info.GetCheckSum(), info.GetClassVersion()) == (0x589374F7, 1)
    info.ls()
    printed = capfd.readouterr().out
    assert "checksum=0x589374f7" in printed
    assert "  int            myvar_one       offset=99999 type= 3 newtype=-1" in printed
    assert "   i= 0, myvar_one       type=103, offset=99999, len=1, method=0" in printed


def test_a_class_whose_members_a_file_names_alike_lists_them_at_their_offsets(capfd):
    """The class in memory's own layout - the one ROOT builds - is listed with each element's
    offset and the action it is read with, and a file's layout that agrees with it changes
    nothing."""
    run_source(VERSED, "versed.C", call=False)
    reflection.note_file_infos([("Versed", (0x1234, 1, (AS_WIDE,)))], "one.root")
    ROOT.TClass.GetClass("Versed").GetStreamerInfo().ls()
    printed = capfd.readouterr().out
    assert "offset=  0 type= 3" in printed and "newtype" not in printed


def test_an_element_a_file_spelled_another_way_names_the_type_in_memory(capsys):
    """ROOT lists a file's element with the *new* type the class in memory gives that member,
    and reads it with an action numbered two hundred above the file's - ``kHasNewType``. An
    enum a file wrote as the ``int`` it is declared as is the case the roottest pair shows."""
    spelled = [("TStreamerBasicType", "first", "", 3, 4, 0, 0, (0,) * 5, "AnEnum", ())]
    today = [("TStreamerBasicType", "first", "", 13, 4, 0, 0, (0,) * 5, "AnEnum", ())]
    from xrdroot.pyroot.core.reflection import TStreamerInfo

    TStreamerInfo(
        "Spelled", (0xB15D1241, 2, tuple(spelled)), built=True, from_file=True, memory=tuple(today)
    ).ls()
    printed = capsys.readouterr().out
    assert "  AnEnum         first           offset=  0 type= 3 newtype=13" in printed
    assert "   i= 0, first           type=203, offset=  0, len=1, method=0" in printed


def test_a_member_the_two_layouts_type_alike_names_no_new_type(capsys):
    """The same type in both layouts is no new type: ROOT's listing is the file's own."""
    same = [("TStreamerBasicType", "first", "", 3, 4, 0, 0, (0,) * 5, "int", ())]
    extra = [("TStreamerBasicType", "gone", "", 3, 4, 0, 0, (0,) * 5, "int", ())]
    from xrdroot.pyroot.core.reflection import TStreamerInfo

    info = TStreamerInfo("Alike", (1, 2, tuple(same + extra)), built=True, memory=tuple(same))
    info.ls()
    printed = capsys.readouterr().out
    assert "newtype" not in printed
    assert "   i= 0, first           type=  3, offset=  0, len=1, method=0" in printed
    # A member the layout in memory does not have is the file's own, new type or no - and its
    # offset is the one ROOT accumulates, ``AlignUp(offset, GetAlignment())`` then
    # ``offset += GetSize()`` (``io/io/src/TStreamerInfo.cxx``), so the second int is at 4.
    assert "   i= 1, gone            type=  3, offset=  4, len=1, method=0" in printed


def test_a_files_classes_are_warned_of_in_the_order_root_wrote_them(capfd):
    """ROOT registers a class's streamer information as it first streams an object of it and a
    base's after the derived class's, so ``roottest/root/io/tree``'s file lists ``TEmcl``
    before its base ``TPhysObj`` and ``missingClass.ref`` names it first. The writer here lays
    a base down first, so the warnings are put in ROOT's order before they are given."""
    base = ("TStreamerBase", "TPhysObj", "", 0, 0, 0, 0, (0, 0, 0, 0, 0), "BASE", (0,))
    described = [("TPhysObj", (0x1, 1, ())), ("TEmcl", (0x2, 1, (base,)))]
    reflection.note_file_infos(described)
    printed = capfd.readouterr().err
    assert printed.index("class TEmcl") < printed.index("class TPhysObj")


def test_a_class_the_namespace_holds_is_found_once_and_kept_by_name() -> None:
    """``_class_named`` answers from a cache of what it found, so a hot loop that asks for
    the same handful of names does not walk ``sys.modules`` every time - 152 million
    ``getattr``s in ``execmanydirs`` before this, and a file's streamer info naming every
    class it describes at every open. A name it did *not* find is kept too, until a module
    or a dictionary could have brought one: what a dictionary changes is counted, and the
    counting is what empties the cache, so the class a dictionary declared is found."""
    reflection = _reflection()

    found = reflection._class_named("TNamed")
    assert found is ROOT.TNamed
    assert reflection._FOUND_CLASSES["TNamed"] is found
    assert reflection._class_named("TNamed") is found  # the cached answer

    assert reflection._class_named("NoSuchClassAnywhere") is None
    assert reflection._FOUND_CLASSES["NoSuchClassAnywhere"] is None  # the miss, kept
    assert reflection._class_named("NoSuchClassAnywhere") is None  # and answered from it
    # A dictionary arriving can declare the class the miss was about, so every name is
    # asked again: noting it is counted, and the counting empties the cache.
    at = reflection._classes_at()
    reflection.note_generated_dictionary("NoSuchClassAnywhere", "libLate")
    assert reflection._classes_at() != at
    assert reflection._class_named("TNamed") is ROOT.TNamed
    assert set(reflection._FOUND_CLASSES) == {"TNamed"}  # the miss was not carried over


def test_forgetting_the_dictionaries_forgets_the_classes_found_by_name() -> None:
    reflection = _reflection()

    assert reflection._class_named("TNamed") is ROOT.TNamed
    reflection.forget_dictionaries()
    assert reflection._FOUND_CLASSES == {}


def test_the_namespace_index_names_the_classes_the_kit_defines() -> None:
    """``_implemented`` asks the index rather than walking the modules: a name the kit
    defines is there, and a name nothing defines is not."""
    reflection = _reflection()

    index = reflection._namespace_classes()
    assert index["TNamed"] is ROOT.TNamed
    assert reflection._implemented("TNamed") is True
    assert reflection._implemented("NoSuchClassAnywhere") is False


def test_a_pair_base_and_a_pair_instance_are_recognised_by_their_spelling() -> None:
    reflection = _reflection()

    assert reflection._pair_base("__pair_base<int,int>") is True
    assert reflection._pair_base("pair<int,int>") is False
    assert reflection._synthetic_pair("std::pair<int,int>") is True
    assert reflection._synthetic_pair("std::vector<int>") is False


def test_a_load_re_emulates_every_class_a_file_described_not_only_the_first():
    """``TClass::Update`` walks the whole list, so a load re-emulates each class no description
    holds - the second and later ones as much as the first, which is what a session that read
    several files before its library loaded needs (`io/stdpair`'s ``0_*_1_1``/``1_*_1_1``)."""
    layout = (("TStreamerBasicType", "x", "", 3, 4, 0, 0, (0,) * 5, "int", ()),)
    reflection.note_file_infos(
        [("FirstRead", (0x61, 1, layout)), ("SecondRead", (0x62, 1, layout))]
    )
    assert {"FirstRead", "SecondRead"} <= set(reflection.FILE_INFOS)
    reflection.reload_emulated()
    assert {"FirstRead", "SecondRead"} <= reflection.RELOADED


def test_a_load_re_emulates_a_class_read_before_it_and_keeps_every_record_it_met(capfd):
    """A load that re-emulates a class nothing described leaves the file layouts where it met them.

    ``io/stdpair``'s ``0_*_1_0``/``1_*_1_0`` families read ``ab02.root`` first - which records the
    pair twice, the mapped spelling at version 1 and the emulation's at version 2 - then a second
    file repeating the emulation's, and only then load the library. ROOT lists four blocks there:
    the emulation as the class's own, then the mapped layout, then the emulation twice. So the class
    gains the emulation's spelling as its own *and* keeps all three records, where a library loaded
    before the reads makes a file's copy of that spelling the same layout and nothing more.
    """
    reflection.note_file_infos(
        [
            (WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))),
            (WITH_REF, (0xB5FB752, 2, EMULATED)),
            (WITH_REF, (0xB5FB752, 3, EMULATED)),
        ],
        "before.root",
    )
    assert reflection.DESCRIBED[WITH_REF] is None
    pair = ROOT.TClass.GetClass(WITH_REF)
    assert pair._current_layout() is not None and pair._current_layout()[0] == 0xB15D1241  # as met
    reflection.reload_emulated()
    assert pair._reemulated()
    current = pair._current_layout()
    assert current is not None and current[0] == 0xB5FB752  # the emulation's spelling
    assert [info.GetCheckSum() for info in pair.GetStreamerInfos()] == [
        0xB5FB752,
        0xB15D1241,
        0xB5FB752,
        0xB5FB752,
    ]
    capfd.readouterr()
    pair.GetStreamerInfos().At(2).ls()  # the mapped layout, beside the class's own emulation
    printed = capfd.readouterr().out
    assert "type= 3 newtype=13" in printed
    assert "i= 0, first           type=203" in printed


def test_a_load_duplicates_the_current_layout_of_a_class_the_session_described():
    """A load re-emulates a described class too, and that class gains no new spelling.

    ``io/stdpair``'s ``2_*_1_*`` families read their files before the ``#include`` and then load a
    library: the class's own layout is the one the declaration gives it, and ROOT's re-emulation
    adds a second copy of that same layout rather than a differently-spelled one - so the array
    holds it twice and the file's other layout once.
    """
    run_source("class ProbeRef { public: int i = 0; }; ", "ref.h", call=False)
    reflection.note_file_infos(
        [(WITH_REF, (0xB15D1241, 1, (FIRST, SECOND))), (WITH_REF, (0xB5FB752, 2, EMULATED))],
        "before.root",
    )
    assert reflection.DESCRIBED[WITH_REF] == "declaration"
    reflection.reload_emulated()
    pair = ROOT.TClass.GetClass(WITH_REF)
    assert not pair._reemulated()  # the session described it, so its own layout is the declared one
    assert [info.GetCheckSum() for info in pair.GetStreamerInfos()] == [
        0xB15D1241,
        0xB15D1241,
        0xB5FB752,
    ]


def test_a_class_with_its_own_dictionary_is_listed_from_slot_zero(capfd):
    """A class the session holds a **dictionary of its own** answers for its layout.

    ``io/stdpair``'s ``3_*`` families load the library whose LinkDef selects the pair itself. ROOT
    lays the class out from that compiled layout - the file's *mapped* spelling - registers it at
    slot 0, an unversioned class having no class version to file it under, and keeps every record a
    file holds from slot 1 on: so the macro's walk, which starts at 1, prints the emulation and then
    the mapped record, and never sees the current layout at all.
    """
    reflection.note_generated_dictionary(WITH_REF)
    reflection.note_file_infos(
        [(WITH_REF, (0xB5FB752, 1, EMULATED)), (WITH_REF, (0xB15D1241, 2, (FIRST, SECOND)))],
        "after.root",
    )
    pair = ROOT.TClass.GetClass(WITH_REF)
    assert pair._own_dictionary() and pair._reemulated() is False
    current = pair._current_layout()
    assert current is not None and current[0] == 0xB15D1241  # the file's mapped spelling
    infos = pair.GetStreamerInfos()
    assert [info.GetCheckSum() for info in infos] == [0xB15D1241, 0xB5FB752, 0xB15D1241]
    assert pair.GetStreamerInfo(0).GetCheckSum() == 0xB15D1241  # the class's own, at slot 0
    assert pair.GetStreamerInfo(1).GetCheckSum() == 0xB5FB752  # the emulation, first met
    assert pair.GetStreamerInfo().GetClassVersion() == current[1]
    pair.GetStreamerInfo().ls()
    printed = capfd.readouterr().out
    assert "type= 3 newtype=13" in printed  # the mapped layout set against the emulation
    assert "type=203" in printed


def test_the_class_s_own_dictionary_outranks_a_load_that_re_emulated_it():
    """The two states can both hold, and the class's own dictionary wins.

    ``io/stdpair``'s ``3_*_1_*`` families read their files first and load the pair's own library
    afterwards, so the class is in ``RELOADED`` as well as dictionaried. ROOT still lists the layout
    its dictionary gives it first and from slot 0, so the mapped spelling stays current and the
    records keep their order.
    """
    reflection.note_file_infos(
        [(WITH_REF, (0xB5FB752, 1, EMULATED)), (WITH_REF, (0xB15D1241, 2, (FIRST, SECOND)))],
        "before.root",
    )
    reflection.note_generated_dictionary(WITH_REF)
    reflection.reload_emulated()
    pair = ROOT.TClass.GetClass(WITH_REF)
    assert pair._own_dictionary() and pair._reemulated()
    current = pair._current_layout()
    assert current is not None and current[0] == 0xB15D1241
    assert [info.GetCheckSum() for info in pair.GetStreamerInfos()] == [
        0xB15D1241,
        0xB5FB752,
        0xB15D1241,
    ]


def test_a_members_offset_is_where_the_itanium_layout_puts_it() -> None:
    """``TDataMember::GetOffset`` is the member's byte offset in its class, which a macro writes
    through: roottest's ``datamodelevolution`` sets a member with
    ``*(int *)(((char *)obj) + member->GetOffset())``, so ``int``, ``double`` and ``char`` members
    start at 0, 8 and 16, and a pointer takes eight bytes aligned to eight."""
    ROOT.gInterpreter.Declare("struct OffsetsProbe { int n; double x; char c; int *p; };")
    members = {
        one.GetName(): one.GetOffset()
        for one in ROOT.TClass.GetClass("OffsetsProbe").GetListOfDataMembers()
    }
    assert members == {"n": 0, "x": 8, "c": 16, "p": 24}


def test_a_members_offset_is_the_layouts_and_zero_where_no_layout_is_known() -> None:
    """The offsets are ROOT's own, read off the oracle:

        struct UnableProbe { int n[3]; TObject *o; TString text; };
        --- UnableProbe (size 48)
          n        int              offset=   0 unit=4
          o        TObject*         offset=  16 unit=8
          text     TString          offset=  24 unit=24

    ``n`` is at 0 because it starts there, not because an array has no offset - ROOT's ``Plain``
    puts its own ``int arr[3]`` at 72 - and the pointer is at 16 because it needs eight bytes of
    alignment after twelve.
    """
    ROOT.gInterpreter.Declare("struct UnableProbe { int n[3]; TObject *o; TString text; };")
    offsets = {
        one.GetName(): one.GetOffset()
        for one in ROOT.TClass.GetClass("UnableProbe").GetListOfDataMembers()
    }
    assert offsets == {"n": 0, "o": 16, "text": 24}
    # a class no macro declared: this kit has no layout of ``TNamed`` to hand out, so it answers 0
    # rather than a number it made up. ROOT, whose dictionary carries the number, says 16 and 40
    # (``TObject`` is sixteen bytes: its virtual table's pointer and two four-byte counters), which
    # is what a table of ROOT's own layouts would give this - ``W0-266``.
    named = [one.GetOffset() for one in ROOT.TClass.GetClass("TNamed").GetListOfDataMembers()]
    assert named and set(named) == {0}


def test_a_basic_members_data_type_is_the_one_its_type_has() -> None:
    """``TDataMember::GetDataType`` answers the ``TDataType`` a basic member's own type is - the
    code ``Generator.h`` switches on (``kInt_t`` 3, ``kDouble_t`` 8, ``kChar_t`` 1) - and nothing
    for a member that is a class or a pointer, which ROOT does not call basic either."""
    ROOT.gInterpreter.Declare("struct OffsetsProbe { int n; double x; char c; int *p; };")
    codes = {
        one.GetName(): (None if one.GetDataType() is None else one.GetDataType().GetType())
        for one in ROOT.TClass.GetClass("OffsetsProbe").GetListOfDataMembers()
    }
    assert codes == {"n": 3, "x": 8, "c": 1, "p": None}


def test_a_derived_classs_offsets_begin_after_its_base() -> None:
    """A base is not a member, but it takes room: ``OffDerived``'s own ``c`` starts at 16, where
    ``OffBase`` - an ``int`` and a ``double`` - ends, which is what ROOT says for the same pair."""
    ROOT.gInterpreter.Declare(
        "struct OffBase { int a; double b; };struct OffDerived : OffBase { int c; };"
    )
    found = {
        one.GetName(): one.GetOffset()
        for one in ROOT.TClass.GetClass("OffDerived").GetListOfDataMembers()
    }
    assert found == {"c": 16}
    base = {
        one.GetName(): one.GetOffset()
        for one in ROOT.TClass.GetClass("OffBase").GetListOfDataMembers()
    }
    assert base == {"a": 0, "b": 8}


def test_a_default_made_pair_holds_a_zero_of_each_member() -> None:
    """``new pair<A,B>()`` is a pair of zeros, and ROOT's own generator makes one before a branch of
    it - the members' types are what says which zero, a nested pair included."""
    from xrdroot.cppstd.objects import Pair

    made = ROOT.TClass.GetClass("pair<int,double>").New()
    assert made == Pair(0, 0.0)
    assert ROOT.TClass.GetClass("pair<std::string,int>").New() == Pair("", 0)
    assert ROOT.TClass.GetClass("pair<Some,double>").New() == Pair(None, 0.0)
    assert ROOT.TClass.GetClass("pair<pair<int,int>,double>").New() == Pair(Pair(0, 0), 0.0)


def test_a_method_reports_how_many_parameters_its_declaration_names():
    """``GetNargs`` and ``GetListOfMethodArgs`` read the signature the class table recorded."""
    from xrdroot.pyroot.core.reflection import TMethod

    measured = TMethod("data", None, (None, "int", ["const char*", "int"], True))
    assert measured.GetNargs() == 2
    assert measured.GetListOfMethodArgs() == ["const char*", "int"]


DOXYGEN = """
class Marked {
public:
   int kept = 1;   // streamed
   int gone = 2;   ///<!
};
void doxygen() {}
"""


def test_a_transient_marker_in_the_doxygen_after_form_marks_its_member_too():
    """A member commented ``///< !`` is transient as one commented ``//!`` is - ROOT reads
    the ``!`` wherever the comment puts it, and cms-00's model writes the doxygen-after
    form - so the dumper prints ``t`` for it and the writer leaves it out of the layout."""
    run_source(DOXYGEN, "doxygen.C", call=False)
    marked = ROOT.TClass.GetClass("Marked")
    members = {m.GetName(): m for m in marked.GetListOfDataMembers()}
    expect(
        ((members["kept"].IsPersistent(), members["kept"].GetComment()), (True, "streamed")),
        ((members["gone"].IsPersistent(), members["gone"].GetComment()), (False, "!")),
        ({e.GetName() for e in marked.GetStreamerInfo().GetElements()}, {"kept"}),
    )  # fmt: skip


def test_a_method_made_from_a_python_name_alone_names_no_parameters():
    from xrdroot.pyroot.core.reflection import TMethod

    bare = TMethod("remember")
    assert bare.GetNargs() == 0
    assert bare.GetNargsOpt() == 0
    assert bare.GetSignature() == "()"
    assert bare.GetListOfMethodArgs() == []


def test_tclass_execute_arity_menu_items_signature_and_exact_const_match(capsys):
    from xrdroot.pyroot.core.reflection import TMethod

    cl_n, cl_h = ROOT.TNamed.Class(), ROOT.TH1.Class()
    supplied = ROOT.TList()
    m_print = cl_n.GetMethodWithPrototype("Print", "const char*", True, ROOT.kExactMatch)
    assert (
        cl_n.GetMenuItems(supplied) is supplied,
        isinstance(cl_n.GetMenuItems(), ROOT.TList),
        cl_n.GetMethodAllAny("Sizeof") is not None,
        cl_n.GetMethodAllAny("Print") is not None,
        cl_n.GetMethodAllAny("NoSuchMethod"),
        cl_n.GetMethodWithPrototype("Print", "char*", True) is not None,
        cl_n.GetMethodWithPrototype("Print", "const char*", False, ROOT.kExactMatch),
        m_print is not None,
        m_print.GetSignature(),
        m_print.GetNargsOpt(),
    ) == (True, True, True, True, None, True, None, True, "(const char*)", 1)

    named = ROOT.TNamed("n1", "t1")
    named.Execute("SetName", '"n2"')
    named.Execute("NoSuchMethod", "")
    name_after_str = named.GetName()
    named.Execute(None, 0)
    arr = ROOT.TObjArray()
    named.Execute(cl_n.GetMethodAny("SetName"), arr)
    arr.Add(ROOT.TObjString("n3"))
    named.Execute(cl_n.GetMethodAny("Sizeof"), arr)
    named.Execute(cl_n.GetMethodAny("SetName"), arr)
    h = ROOT.TH1F("h_ex", "h_ex", 2, 0.0, 1.0)
    h.Execute(cl_h.GetMethodAny("Divide"), ROOT.TObjArray())
    ROOT.gInterpreter.Execute(named, cl_n, m_print, 0)
    ROOT.gInterpreter.Execute(named, cl_n, TMethod("NotOnNamed", cl_n), 0)
    err = capsys.readouterr().err
    assert (
        name_after_str,
        named.GetName(),
        "No method was defined" in err,
        "Too many parameters to call Sizeof" in err,
        "Too few arguments to call SetName" in err,
        "Too few arguments to call Divide" in err,
    ) == ("n2", "n3", True, True, True, True)


def test_callfunc_set_func_proto_suspend_autoparsing_and_methodcall_execute():
    from pycxx.std.cells import Cell

    from xrdroot.pyroot.core.interpmeta import CallFunc, TMethodCall, _resolve_callable

    guard = ROOT.TInterpreter.SuspendAutoParsing(ROOT.gInterpreter)
    guard._destruct()

    cf = ROOT.gInterpreter.CallFunc_Factory()
    ci_str = ROOT.TClass.GetClass("string").GetClassInfo()
    ROOT.gInterpreter.CallFunc_SetFuncProto(cf, ci_str, "string", "", 0)
    ok_str = ROOT.gInterpreter.CallFunc_IsValid(cf)
    ROOT.gInterpreter.CallFunc_SetFuncProto(cf, ci_str, "std::basic_string<char>", "", 0)
    bad_ns = ROOT.gInterpreter.CallFunc_IsValid(cf)
    ROOT.gInterpreter.CallFunc_SetFuncProto(cf, ci_str, "other", "", 0)
    bad_name = ROOT.gInterpreter.CallFunc_IsValid(cf)
    ROOT.gInterpreter.CallFunc_SetFuncProto(
        cf,
        ci_str,
        "basic_string<char,char_traits<char>,allocator<char> >",
        "const string&",
        0,
        ROOT.kExactMatch,
    )
    ok_copy = ROOT.gInterpreter.CallFunc_IsValid(cf)

    ci_vec = ROOT.TClass.GetClass("std::vector<float>").GetClassInfo()
    ROOT.gInterpreter.CallFunc_SetFuncProto(cf, ci_vec, "at", "vector<_Tp,_Alloc>::size_type", 0)
    bad_tp = ROOT.gInterpreter.CallFunc_IsValid(cf)
    ROOT.gInterpreter.CallFunc_SetFuncProto(cf, ci_vec, "at", "unsigned int", 0)
    ok_at = ROOT.gInterpreter.CallFunc_IsValid(cf)
    assert (ok_str, bad_ns, bad_name, ok_copy, bad_tp, ok_at) == (
        True,
        False,
        False,
        True,
        False,
        True,
    )

    ci_obj = ROOT.TObject.Class().GetClassInfo()
    ROOT.gInterpreter.CallFunc_SetFuncProto(cf, ci_obj, "Print", "const char*", 0)
    assert ROOT.gInterpreter.CallFunc_IsValid(cf)
    ROOT.gInterpreter.CallFunc_SetFuncProto(cf, ci_obj, "TObject", "", 0)
    made = ROOT.gInterpreter.CallFunc_ExecInt(cf, 0)
    assert isinstance(made, ROOT.TObject)
    assert _resolve_callable(ROOT.TClass("NoSuchClassXYZ"), "f") is None
    assert _resolve_callable(ROOT.TNamed.Class(), "GetName") is not None

    ROOT.gInterpreter.Declare("int _w6_ret_val() { return 42; }")
    cf2 = CallFunc()
    cf2.set_func_proto(ROOT.gInterpreter.ClassInfo_Factory(""), "_w6_ret_val", "")
    assert ROOT.gInterpreter.CallFunc_ExecInt(cf2, 0) == 42

    out_cell = Cell(0)
    TMethodCall(None, "_w6_ret_val", "").Execute(out_cell)
    assert out_cell.value == 42
    named = ROOT.TNamed("mc1", "mc1")
    TMethodCall(ROOT.TNamed.Class(), "GetName", "").Execute(Cell(named))
    txt_cell = Cell(None)
    TMethodCall(ROOT.TNamed.Class(), "Class_Name", "").Execute(txt_cell)
    assert txt_cell.value == "TNamed"
    ROOT.gROOT.ProcessLine("int _w6_err_ok = 1;", 0)
    ROOT.gROOT.ProcessLine("int _w6_err_cell = 2;", out_cell)
    assert out_cell.value == 0


def test_dot_u_unloads_dot_x_executed_macro_and_cppyy_python_owns(tmp_path):
    from xrdroot.cppyy import py as cppyy_py
    from xrdroot.pycint import execute
    from xrdroot.pycint.interactive import Interpreter

    macro = tmp_path / "w6_x_unload.C"
    macro.write_text("int w6_x_unload() { return 5; }\n", encoding="utf-8")
    assert execute.process_line(f".x {macro}") == 5
    interp = Interpreter()
    assert list(interp.feed(f".U {macro.name}")) == []
    assert any("nothing to unload" in s.text for s in interp.feed(".U never_loaded.C"))

    class _Plain:
        pass

    class _Owned:
        __python_owns__ = False

    cppyy_py.pythonized(_Plain, "_Plain")
    cppyy_py.pythonized(_Owned, "_Owned")
    assert (_Plain.__python_owns__, _Owned.__python_owns__) == (True, False)


#: The class a file is written with: one member kept in a container, one a class declaring an
#: array still converts - ``roottest``'s ``OrderClass`` has the same pair the other way round.
ORDERED_WRITTEN = r"""
#include "TFile.h"
#include <vector>

class OrderedValues {
public:
   std::vector<int> fArray;
   int fN;
   void Fill(int n) { fArray.push_back(11); fArray.push_back(22); fN = n; }
};

void write_ordered(const char *name) {
   TFile *file = new TFile(name, "RECREATE");
   OrderedValues first;
   first.Fill(2);
   OrderedValues second;
   second.Fill(5);
   file->WriteObject(&first, "first");
   file->WriteObject(&second, "second");
   file->Close();
}
"""

#: The class the session declares instead, the container its own element type as an array.
ORDERED_READ = r"""
#include <vector>

class OrderedValues {
public:
   int fArray[2];
   int fN;
};

void ordered_reader() {}
"""


def test_a_member_kept_in_a_container_is_skipped_read_into_a_class_declaring_an_array(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``roottest``'s ``OrderClass``: a file written from a class holding ``std::vector<int>
    fArray`` read into one declaring ``int fArray[2]``. ``TStreamerInfo::BuildOld`` cannot
    convert a container into an array, so it warns once and leaves the member at what the class's
    constructor made it, while the members it can convert - ``fN`` here - are read as ever. The
    second object read out of the file says nothing: the conversion is refused once for a class
    and member, not once for every record that holds it.
    """
    from xrdroot.pycint.execute import load

    monkeypatch.setattr(declared, "_REFUSED_CONVERSIONS", set())
    run_source(ORDERED_WRITTEN, "write_ordered.C", ("ordered.root",))
    pathlib.Path("read_ordered.C").write_text(ORDERED_READ, encoding="utf-8")
    load("read_ordered.C+")
    opened = ROOT.TFile.Open("ordered.root")
    first, second = opened.Get("first"), opened.Get("second")
    err = capsys.readouterr().err
    assert (list(first.fArray), first.fN, list(second.fArray), second.fN) == (
        [0, 0],
        2,
        [0, 0],
        5,
    )
    assert (
        err.count(
            "Cannot convert OrderedValues::fArray from type: vector<int> to type: int, skip element"
        )
        == 1
    )


#: A class of three numbers, so a question asked once for each member of it is asked three
#: times for each record read into it.
COUNTED = r"""
class Counted {
public:
   int fA;
   int fB;
   int fC;
};

void counted_probe() {}
"""


def test_a_files_spelling_of_a_class_is_asked_for_once_for_each_record_filled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ROOT works a file's spelling of a class out once for a record, not once for each of the
    class's members: reading ``roottest``'s container of a thousand ``Track``s record by record
    walked every layout the class has a thousand times for every member of it, which was four
    fifths of a twenty-second read. Asked about a class the file spells no member of as a
    collection, the answer converts every member as ever."""
    run_source(COUNTED, "counted.C")
    asked: list[str] = []
    original = declared._file_spellings
    monkeypatch.setattr(
        declared, "_file_spellings",
        lambda cls: asked.append(cls.__name__) or original(cls),
    )  # fmt: skip
    rows = [{"fA": 1, "fB": 2, "fC": 3}, {"fA": 4, "fB": 5, "fC": 6}]
    read = [declared.made_from("Counted", row) for row in rows]
    assert [(one.fA, one.fB, one.fC) for one in read] == [(1, 2, 3), (4, 5, 6)]
    assert asked == ["Counted", "Counted"]


# -- a class that became versioned after files of it were read -------------------


def _versioned_class(name, version):
    """A class the session has a layout of its own for, ``ClassDef``'d at ``version``."""
    run_source(VERSED.replace("Versed", name).replace(", 1);", f", {version});"),
               f"{name}.C", call=False)  # fmt: skip


#: A member a file records that the class in memory does not declare at all.
EXTRA = ("TStreamerBasicType", "extra", "", 3, 4, 1, 0, (0, 0, 0, 0, 0), "int", ())


def test_a_file_layout_alike_the_class_s_own_keeps_the_class_s_own_and_says_nothing(capfd):
    """ROOT's transitional class: loaded after files of it were, it holds a layout at the slot
    a later file's would take, so the file's is dropped. The two read alike here - the same
    member, recorded from the same version - and ROOT says nothing at all."""
    _versioned_class("Seated", 3)
    ROOT.TClass("Seated").GetStreamerInfo()
    reflection.note_file_infos([("Seated", (0x11, 1, (LONG64,)))], "one.root")
    reflection.note_file_infos([("Seated", (0x22, 1, (LONG64,)))], "two.root")
    capfd.readouterr()
    reflection.note_file_infos([("Seated", (0x33, 2, (LONG64,)))], "three.root")
    assert capfd.readouterr().err == ""
    assert [found[1] for found in reflection.FILE_INFOS["Seated"]] == [1, 2]  # not a third


def test_a_transitioned_class_is_told_its_unversioned_layouts_are_too_many(capfd):
    """ROOT's own words for the state: a class gone from unversioned to versioned, with too
    many non-versioned layouts loaded for the versioned ones to be read - and the file's
    layout dropped, its members set against the class's own by name and by place."""
    _versioned_class("Transed", 3)
    ROOT.TClass("Transed").GetStreamerInfo()
    reflection.note_file_infos([("Transed", (0x11, 1, (LONG64,)))], "one.root")
    reflection.note_file_infos([("Transed", (0x22, 1, (AS_WIDE,)))], "two.root")
    capfd.readouterr()
    reflection.note_file_infos([("Transed", (0x33, 2, (LONG64, EXTRA)))], "three.root")
    printed = capfd.readouterr().err
    assert (
        "Warning in <TStreamerInfo::BuildCheck>: \n"
        "   The class Transed transitioned from not having a specified class version\n"
        "   to having a specified class version (the current class version is 3).\n"
        "   However too many different non-versioned layouts of the class have been\n"
        "   loaded so far.  This prevent the proper reading of objects written with\n"
        "   the class layout version 2, in particular from the file:\n"
        "   three.root.\n" in printed
    )
    assert (
        "the on-file layout version 2 of class 'Transed' differs from \n"
        "the in-memory layout version 2:\n   Long64_t a; //\nvs\n   Int_t a; //" in printed
    )
    assert (
        "of class 'Transed' is missing from \nthe on-file layout version 2:\n   int extra; //"
        in printed
    )


def test_a_compiled_library_s_list_of_classes_may_hold_an_empty_place(monkeypatch):
    """ACLiC answers with a semicolon separated list of everything its translation unit
    declared, the headers it included too, and an empty place in that list is no class."""
    looked = []
    monkeypatch.setattr(reflection, "_post_load_check", looked.append)
    reflection.note_compiled_classes("First;;Second;")
    assert looked == ["First", "Second"]


def test_an_offset_nothing_laid_out_is_spelled_as_the_reference_listing_spells_it():
    """``checkWarn1``'s reference output prints ``n/a`` where a member was never given an
    offset, and every member that was prints its place."""
    assert reflection._offset_column(None) == "n/a"
    assert reflection._offset_column(7) == "  7"
    assert reflection._offset_column(1024) == "1024"


# -- the layout a conversion rule reads by --------------------------------------


CONVERSIONS = """
class ConversionSource {
public:
   int a = 1;
   ClassDef(ConversionSource, 7);
};

class ConversionForeign {
public:
   int a = 1;
};

class ConversionTarget {
public:
   int a = 1;
   ClassDef(ConversionTarget, 4);
};
"""


def test_a_conversion_s_layout_is_asked_for_at_the_version_its_source_recorded():
    """``TVirtualStreamerInfo::GetConversionStreamerInfoFor``: the source class's layout as the
    rule reads it. A class without ``ClassDef`` is asked at ``-1``, the version it has, and a
    rule of no particular version answers it; a class of the session's own is asked at the
    version the checksum's layout carries. A source no rule of the class names has none, and
    asking twice answers the one object."""
    from xrdroot.pyroot.core import schemarules

    run_source(CONVERSIONS, "conversions.C", call=False)
    for source in ("ConversionSource", "ConversionForeign"):
        schemarules.register_rule(f'sourceClass="{source}" targetClass="ConversionTarget"')
    target = ROOT.TClass("ConversionTarget")
    assert target.GetConversionStreamerInfo(  # a class no rule of it names
        "ConversionElsewhere", 1
    ) is None
    assert ROOT.TClass("ConversionNowhere").GetConversionStreamerInfo("ConversionSource", 1) is None
    foreign = target.FindConversionStreamerInfo("ConversionForeign", 0x1234)
    assert (foreign.GetName(), foreign.GetClassVersion()) == ("ConversionForeign", -1)
    criteria, version, _members = ROOT.TClass("ConversionSource")._layout()
    recorded = target.FindConversionStreamerInfo("ConversionSource", criteria)
    assert (recorded.GetName(), recorded.GetClassVersion()) == ("ConversionSource", version)
    assert target.FindConversionStreamerInfo("ConversionSource", 0x999).GetClassVersion() == 7
    assert recorded is target.FindConversionStreamerInfo("ConversionSource", criteria)


def test_a_place_both_layouts_fill_alike_is_passed_over_and_only_the_rest_named(capfd):
    """The two layouts are walked place by place, and where both hold the same member there is
    nothing to say: the walk goes on to the place only the file fills, which is the one named."""
    _versioned_class("Agreed", 3)
    ROOT.TClass("Agreed").GetStreamerInfo()
    reflection.note_file_infos([("Agreed", (0x11, 1, (LONG64,)))], "one.root")
    reflection.note_file_infos([("Agreed", (0x22, 1, (AS_WIDE,)))], "two.root")
    capfd.readouterr()
    reflection.note_file_infos([("Agreed", (0x33, 2, (AS_WIDE, EXTRA)))], "three.root")
    printed = capfd.readouterr().err
    assert "   int extra; //" in printed
    assert "vs" not in printed  # the member both layouts hold at the first place is not named


#: roottest's ``directory/withautoadd``: a class whose ``DirectoryAutoAdd`` member a directory
#: calls as an object of it is added to one, and two classes that have no such member.
AUTO_ADDED = """
class AutoAdded {
public:
   void DirectoryAutoAdd(int where) { printf("DirectoryAutoAdd %d\\n", where); }
};

class AddedDerived : public AutoAdded {
public:
   int fValue;
};

class NotAutoAdded {
public:
   int fValue;
};
"""


def test_a_class_says_what_a_directory_calls_as_an_object_of_it_is_added(capfd):
    """``GetDirectoryAutoAdd`` is the wrapper ROOT's dictionary makes of the class's own
    ``DirectoryAutoAdd`` member, called with the object and the directory adding it; a class
    with no such member answers ``nullptr`` and a directory leaves it alone."""
    run_source(AUTO_ADDED, "autoadd.C", call=False)
    added = ROOT.TClass.GetClass("AutoAdded")
    added.GetDirectoryAutoAdd()(added.New(), 4)  # what a directory does as the object is added
    assert capfd.readouterr().out.splitlines() == ["DirectoryAutoAdd 4"]
    derived = ROOT.TClass.GetClass("AddedDerived")
    derived.GetDirectoryAutoAdd()(derived.New(), 5)  # found up the bases, as ROOT's search is
    assert capfd.readouterr().out.splitlines() == ["DirectoryAutoAdd 5"]
    assert ROOT.TClass.GetClass("NotAutoAdded").GetDirectoryAutoAdd() is None
    assert ROOT.TClass.GetClass("NoSuchClassAtAll").GetDirectoryAutoAdd() is None


def test_a_class_can_be_told_whether_its_objects_may_be_split():
    """``SetCanSplit``: 0 refuses the split of the class's objects for good and 1 forces it,
    and a negative value hands the question back to the class's dictionary - which is why a
    histogram, whose streamer is its own, is not split until it is told it may be.

    roottest's ``writeMemberWise`` writes one key of a file member-wise and the next whole from
    the same class, and reads both back."""
    histogram = ROOT.TClass.GetClass("TH1F")
    assert not histogram.CanSplit()
    histogram.SetCanSplit(1)
    assert histogram.CanSplit()
    histogram.SetCanSplit(0)
    assert not histogram.CanSplit()
    histogram.SetCanSplit(-1)
    assert not histogram.CanSplit()  # the dictionary's own answer again


COLLECTION_CONTENT = """
class CollectionContent {
public:
   int fId;
};
"""


def test_a_class_is_read_and_written_as_the_collection_its_proxy_was_copied_from():
    """``CopyCollectionProxy``: roottest's ``execWriteCustomCollection`` lays a class out as
    ``vector<Content>`` is and copies that container's proxy onto it, because no dictionary of
    the class's own says so. ``GetCollectionProxy`` then answers the copy itself - the object
    the test re-points at its own class - where a class of no container answers ``nullptr``."""
    run_source(COLLECTION_CONTENT, "customcollection.C", call=False)
    from xrdroot.pyroot.core.collectionproxy import TVirtualCollectionProxy

    made = ROOT.TClass.GetClass("CollectionContent")
    assert made.GetCollectionProxy() is None
    vector = ROOT.TClass.GetClass("vector<int>").GetCollectionProxy()
    made.CopyCollectionProxy(vector)
    copied = made.GetCollectionProxy()
    expect(
        (copied is made.GetCollectionProxy(), True),  # the copy, not one made per ask
        (copied is vector, False),
        (copied.GetCollectionClass().GetName(), "vector<int>"),
    )
    made.CopyCollectionProxy(TVirtualCollectionProxy())  # a proxy of no collection at all
    assert made.GetCollectionProxy().GetCollectionClass().GetName() == ""


def test_class_property_reports_constructor_and_destructor_bits() -> None:
    ROOT.gInterpreter.Declare(
        "class TCPropExplicitCtor { public: TCPropExplicitCtor(){} };\n"
        "class TCPropParamCtor { public: TCPropParamCtor(int); };\n"
        "class TCPropExplicitDtor { public: ~TCPropExplicitDtor(){} };\n"
        "class TCPropImplicitCtor { TCPropExplicitCtor c; };\n"
        "class TCPropImplicitDtor { TCPropExplicitDtor c; };\n"
        "class TCPropAbstract { virtual void Pure() = 0; };\n"
        "class TCPropVirtual { virtual void Virtual() {} };\n"
        "class TCPropAssign { TCPropAssign& operator=(const TCPropAssign&); };\n"
    )
    for name, expected in (
        ("TCPropExplicitCtor", 0x51),
        ("TCPropParamCtor", 0x51),
        ("TCPropExplicitDtor", 0x4101),
        ("TCPropImplicitCtor", 0x61),
        ("TCPropImplicitDtor", 0x201),
        ("TCPropAbstract", 0x3061),
        ("TCPropVirtual", 0x1061),
        ("TCPropAssign", 0x4081),
    ):
        info = ROOT.TClass.GetClass(name).GetClassInfo()
        assert info is not None
        assert info.ClassProperty() == expected, name
        assert ROOT.gInterpreter.ClassInfo_ClassProperty(info) == expected, name


def test_class_property_reports_aggregate_union_and_namespace_bits() -> None:
    ROOT.gInterpreter.Declare(
        "struct TCPropAggregate { int x; double y; };\n"
        "struct TCPropBase {};\n"
        "struct TCPropDerived : TCPropBase { int z; };\n"
        "union TCPropUnion { int a; float b; };\n"
    )
    for name, expected in (
        ("TCPropAggregate", 0x4001),
        ("TCPropBase", 0x4001),
        ("TCPropDerived", 0x1),
        ("TCPropUnion", 0),
    ):
        info = ROOT.TClass.GetClass(name).GetClassInfo()
        assert info is not None
        assert info.ClassProperty() == expected, name
    union_info = ROOT.TClass.GetClass("TCPropUnion").GetClassInfo()
    assert union_info is not None
    assert union_info.Property() == ROOT.kIsUnion
    empty = ROOT.gInterpreter.ClassInfo_Factory("")
    assert empty.Property() == ROOT.kIsNamespace
    assert ROOT.gInterpreter.ClassInfo_ClassProperty(empty) == 0
    assert ROOT.gInterpreter.ClassInfo_ClassProperty(None) == 0


def test_class_property_helpers_treat_no_class_as_trivial() -> None:
    from xrdroot.pyroot.core import reflection

    assert reflection._class_property(None) == 0
    assert reflection._member_types(None) == []
    assert reflection._class_methods(None) == ()
    assert reflection._is_polymorphic(None) is False
    assert reflection._trivial_default_constructor(None) is True
    assert reflection._non_trivial_destructor(None) is False
    assert reflection._class_is_aggregate(None) is False
    assert reflection._class_has_assign_operator(None) is False


def test_class_property_helpers_treat_an_untranslated_field_as_trivial() -> None:
    from xrdroot.pyroot.core import reflection

    class Bare:
        pass

    assert reflection._class_property(Bare) == 1
    assert reflection._trivial_default_constructor(Bare) is True
    assert reflection._non_trivial_destructor(Bare) is False
    assert reflection._class_is_aggregate(Bare) is False
    assert reflection._class_has_assign_operator(Bare) is False
    ROOT.gInterpreter.Declare(
        "struct TCPropBase {};\nstruct TCPropDerived : TCPropBase { int z; };\n"
    )
    base = ROOT.TClass.GetClass("TCPropBase")._class()
    derived = ROOT.TClass.GetClass("TCPropDerived")._class()
    assert reflection._member_types(derived) == [base, None]


def test_interpreter_data_member_lookup_answers_a_global_variable() -> None:
    from xrdroot.pycint.interactive import lines
    from xrdroot.pyroot.core import interpmeta

    interp = ROOT.gInterpreter
    lines.run_line("int tcGlobalForReflection = 7;", echo=False)
    found = interp.GetDataMember(None, "tcGlobalForReflection")
    assert found is not None
    assert found.GetName() == "tcGlobalForReflection"
    assert found.GetTypeName() == "int"
    assert found.GetClass() is None
    assert found.GetAttributeMap() is None
    assert found.CreateAttributeMap() is not None
    assert interp.GetDataMember(None, "tcNoSuchGlobalMember") is None
    interpmeta.MEMBER_ATTRIBUTES.pop(("", "tcGlobalForReflection"), None)


def test_global_data_member_of_an_unspelled_variable_is_auto() -> None:
    from xrdroot.pycint.interactive import lines
    from xrdroot.pyroot.core import interpmeta

    lines.session_unit().types["tcAutoSpelled"] = ""
    made = ROOT.gInterpreter.GetDataMember(None, "tcAutoSpelled")
    try:
        assert made is not None and made.GetTypeName() == "auto"
    finally:
        interpmeta.MEMBER_ATTRIBUTES.pop(("", "tcAutoSpelled"), None)


def test_interpreter_data_member_lookup_answers_class_members_and_no_translation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.pyroot.core import troot

    interp = ROOT.gInterpreter
    named = ROOT.TClass.GetClass("TNamed")
    assert interp.GetDataMember(named, "fName").GetName() == "fName"
    assert interp.GetDataMember(named.GetClassInfo(), "fName").GetName() == "fName"
    monkeypatch.setattr(troot, "_translator", lambda name: None)
    assert interp.GetDataMember(None, "nothing here") is None


def test_interpreter_get_enum_uses_the_class_scope_and_falls_back_to_the_global_one() -> None:
    nested = troot.note_enum("TCEnumScope::Mode", [("kA", 1)])
    global_enum = troot.note_enum("TCGlobalMode", [("kB", 2)])
    owner = ROOT.TClass("TCEnumScope")
    interp = ROOT.gInterpreter
    assert interp.GetEnum(owner, "Mode") is nested
    assert interp.GetEnum(owner, "TCGlobalMode") is global_enum
    assert interp.GetEnum(None, "TCGlobalMode") is global_enum
    assert interp.GetEnum(owner, "NoSuchEnum") is None


def test_process_line_declaring_a_namespace_a_class_handle_names_reports_refresh(
    capsys: pytest.CaptureFixture[str],
) -> None:
    name = "TCRefreshShadowedForTest"
    try:
        ROOT.TClass.GetClass(name)
        assert name in reflection.LOADED_CLASSES
        assert ROOT.gInterpreter.ProcessLine(f"namespace {name} {{}}") == 0
        assert capsys.readouterr().err == (
            "Error in <TInterpreter::RefreshClassInfo>: "
            f"Should not need to update the classInfo a non type decl: {name}\n"
        )
        assert ROOT.gInterpreter.ProcessLine("namespace TCNotLoadedForRefresh {}") == 0
        assert capsys.readouterr().err == ""
    finally:
        reflection.LOADED_CLASSES.pop(name, None)
