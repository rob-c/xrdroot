# A member typed with a nested class's qualified name finds no class

`Outer::Inner m_cache;` is how a macro spells a class declared inside another, and a translation
registers that class under its **own** name - `class Inner`, because that is the Python class it
writes. So a lookup of `Outer::Inner` in `program.classes` found nothing, and every consequence
was silent: the member had no size, so `sizeof(Outer)` was refused and `member_offsets(Outer)`
answered `None`, so `TDataMember::GetOffset` gave **0 for every member** and
`cppstd.cells.byte_offset` refused to move an object into its middle at all.

## What to do

Resolve a qualified class name one owner at a time (`pycxx/sizes.py::_declared`): the owner is
asked first, and a name the owner does not declare is no class of the program's - so a second
`Inner` in another scope cannot be picked up by accident. Every place that turns a spelled type
into a class goes through it, because they are all the same question: `_element` (the size),
`_base`, `_base_members`, `_plain_bases`, `_plain_member` and `_polymorphic_base`.

## What it looked like

roottest's `io/datamodelevolution/common/Generator.h` fills a class member by member through
`*(int *)(((char *)obj) + member->GetOffset())`, and its `ClassAIns` declares
`ClassAIns::Transient m_cache`. Measured on the ROOT 6.40.04 oracle:

```text
ClassAIns=24 ClassABase=24 ClassA=64 ClassB=80 ClassC=40 ClassD=48
```

`ClassC`, whose members are numbers only, was already right; `ClassAIns`, `ClassA`, `ClassB` and
`ClassD` - every class holding or deriving from one with the nested member - had no layout at
all. With the resolver in place all six agree with the oracle, and the offsets are the Itanium
ones: `ClassAIns {int 0, double 8, Transient 16}`, `ClassA {m_a 8, m_b 16, m_c 24, m_d 32,
m_e 56, m_unit 60}`.
