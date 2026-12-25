ROOT refuses an RNTuple field of a class it cannot lay out, and says so in one of three sentences; xrdroot used to make the field anyway. The gate now lives at `RNTupleModel.MakeField`, the writer's own door, and never at `RFieldBase::Create`, which the reader and the record assembler also open.

## Where ROOT asks

`tree/ntuple/src/RFieldMeta.cxx` asks twice, and `tree/ntuple/test/rfield_class.cxx` is the
oracle for both:

- `EnsureValidClass` (:59) asks `TClass::GetClass` for the type and throws
  `RField: no I/O support for type X` when the class table has nothing.
- `EnsureValidUserClass` (:69) then refuses `TObject` by name ("only supported through
  `RField<TObject>`"), a class `kIsDefinedInStd`, a class with a collection proxy, and a class
  whose members no member-wise write can reach: `!CanSplit() && Size() > 1` — the streaming
  classes such as `TString` and `TGraph`. An **empty** class is stored all the same.
- The test's own `TEST(RNTuple, TClass)` expects `MakeField<RNoDictionary>` and
  `MakeField<TDatime>` both to throw `ROOT::RException`, and `:35` explains the second:
  "TDatime would be a supported class layout but it is blocked due to its custom streamer".

## What xrdroot can and cannot see

- `TClass::HasDictionary()` is useless as a gate: it answers **True** even for a class only
  `gInterpreter.Declare` described (`ANone`, `AFull`). The no-dictionary answer is
  `TClass::GetDict(name) is None`, which `fields.py::_class_missing` already uses.
- An **interpreted** class is accepted by ROOT (`GetState() == kInterpreted`, 3, is not
  `< kInterpreted`), so a class the session declares must keep making a record. Measured on
  this kit: `CustomStruct` dict=1 state=4, `RNoDictionary` dict=0 state=3, `TDatime` dict=1
  state=4, `TObject` dict=1 state=4 custom=1, `TString`/`TGraph` state=4 cansplit=0.
- So the session's answer to "is this type described at all" is: a layout a file described
  (`FILE_INFOS`), a declaration the interpreter holds (`core/declared.find_class`), or a class
  `TClass::GetClass` reports at **state 4** (`kHasTClassInit`, what a compiled dictionary
  gives). `fields.py::_undescribed` asks exactly those three, and `DICTIONARIED_STATE = 4`
  names the number.
- `TClass::GetClass` is asked **last** because it has a side effect nothing else has: it loads
  a dictionary within reach. In a test that runs `build_dictionary("Electron", [header])` and
  stays in that directory, `GetDict("Electron")` is `None`, `GENERATED` is empty and
  `find_class("Electron")` is `None` - but after `GetClass("Electron")` the class reports state
  4 and `find_class` answers a `__cint__` class, because the `libElectron.xrdlib` beside the
  test was read. `build_dictionary` only **writes** the library; nothing is described until
  something asks for the class by name.
- `HasDictionary()` is the wrong half of that answer: it is True both for a compiled dictionary
  (state 4) and for a class only `gInterpreter.Declare` described (state 3).
- `TDatime` passes every question this kit can ask — `HasCustomStreamerMember()` False,
  `CanSplit()` True, `Size()` 8 — while ROOT refuses it. That gap is a dictionary fact ROOT
  keeps and xrdroot does not, so `rfield_class`'s second assertion stays red for now.
- A class in an **anonymous namespace** (`namespace { class RNoDictionary {}; }`) is unknown to
  ROOT's class table and is known to pycxx, which does not model unnamed namespaces. That is
  `rfield_class`'s first assertion, and the gap is pycxx's.

## The rule the kit implements

`fields.py::refused_class(cxx) -> str` answers ROOT's reason, or `""`, and
`model.py::field_of(..., refuse=True)` raises it as `RException`:

- a spelling that is a template (`<`) is left to the kit's own vocabulary — `ROOT::RVec<int>` is
  a field ROOT keeps, not a class its table describes — and a lowercase spelling is no class of
  ROOT's (`std::string`);
- a **bare or qualified** capitalised name is refused as unknown when `_undescribed` says nothing
  describes it (`my::Struct`, `ROOT::Math::SMatrix` with no arguments); a class table that cannot
  be asked about the class at all counts as describing nothing, because ROOT's refusal needs a
  class and there is none;
- `TObject` is refused by name;
- a class that cannot be split and holds more than one byte is refused as "cannot be stored
  natively in RNTuple";
- a dictionary xrdroot cannot read answers nothing, and then no reason was established.

`RFieldBase.Create` keeps making a record of a name nothing describes, because the C++ tests
that ask for one (`roottest`'s atlas-datavector `write.cxx`) have a dictionary in their own
build that our session has no copy of.

```mermaid
flowchart TD
    makefield["RNTupleModel.MakeField[spelling]"] --> refuse{"field_of(refuse=True)"}
    refuse -->|"kind is None: no type named"| made[RField]
    refuse --> gate["fields.refused_class"]
    gate -->|"< or ::"| made
    gate -->|"lowercase head"| made
    gate -->|"TObject"| raise["RException: only through RField&lt;TObject&gt;"]
    gate --> unde{"_undescribed"}
    unde -->|"FILE_INFOS / find_class"| split{"_split_and_size"}
    unde -->|"GetClass state &ge; 4"| split
    unde -->|"nothing describes it"| raise2["RException: no I/O support for type X"]
    split -->|"not CanSplit and Size > 1"| raise3["RException: cannot be stored natively"]
    split -->|"splittable, or unreadable dictionary"| made
    create["RFieldBase.Create (reader, assembler)"] --> made
```

## Sources

`rootsrc-6.40/tree/ntuple/src/RFieldMeta.cxx:59`, `:69`; `rootsrc-6.40/tree/ntuple/test/rfield_class.cxx:30`,
`:35`, `:36`; `src/xrdroot/pyroot/ntuple/fields.py::refused_class`, `::_undescribed`,
`::_split_and_size`, `::DICTIONARIED_STATE`, `::_class_missing`; `src/xrdroot/pyroot/ntuple/model.py::field_of`,
`::_made_field`; `src/xrdroot/pyroot/core/reflection.py::TClass.GetDict`, `::HasDictionary`,
`::GetState`, `::CanSplit`, `::Size`; `tests/test_pyroot_ntuple_class_gate.py`.
