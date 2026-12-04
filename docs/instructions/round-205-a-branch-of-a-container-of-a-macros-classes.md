---
title: "Round 205: a container of a macro's classes is branched whole, and the stream told on the TClass gaps"
kind: "instruction"
summary: "Round 205: a container of a macro's classes branches whole via wdobjects.write_value; the four TClass answers the datamodelevolution generator needed, and why a dump that matches then stops matching is a random-stream divergence."
tags: [roottest, datamodelevolution, tclass, pair, declared-classes, branches]
created: "2026-12-04T01:30:47.011Z"
updated: "2026-12-04T01:30:47.011Z"
---
A branch of a container of the objects of a class a program declared refused as "elements carry sizes of their own" although the write of one already existed: `wdobjects.write_value` writes a collection member-wise exactly as ROOT does. The branch became a *kind* (`DeclaredRecords` in `pyroot/trees/objects.py`) whose entry hands the items as plain data to that function, with a `DescribedCollection` spec carrying the `Described` tuples the file must record — and the four TClass answers the same test's generator and dumper needed came out of measuring why the *dumps* diverged, not the branches.

## The stream tells you the wall is upstream

`01/test1`'s stdout matched ROOT's `.ref` for three dumps and then grew a vector of the wrong length. Nothing about the branch write was wrong yet — the pair's `TClass` had answered **no** data members, so the generator drew **zero** random numbers for one where ROOT draws two, and every later number of the file grew from a stream shifted against ROOT's. When a dump matches and then stops matching, count the draws the missing members should have made before suspecting the values.

```text
TClass(pair<int,double>) -> []          # ROOT: first (int), second (double)
Length = 10  (ROOT: 16)                 # the size draw spent on the pair's `first`
```

## The one table both sides of a member offset read

The generator fills a member through `*(int*)(((char*)obj) + member->GetOffset())` and the dumper reads the same way, so `TDataMember::GetOffset` and `cppstd.cells.byte_offset` must agree. A pair's offsets live on the class every pair value is — `Pair._cxx_offsets_ = {"first": 0, "second": 8}` on both the plain `cppstd.objects.Pair` and the made `cppstd.containers._Pair` — and the number is a *key* shared with `byte_offset` (which reads the member by name), not a width any spelling computes.

## A class is-a itself, and an object is its own class

Measured on the 6.40 oracle, `TNamed->GetBaseClass("TNamed")` answers the class — which is what `getConcreteClasses`' walk over the classes that may fill a pointer of a type finds. Answering `None` shrank the walk's modulo (`genInt(cls.size()+1)`), so the *same* draw picked a different class: the values in the dump were ROOT's own, printed under the wrong class name, because `GetActualClass` of a declared instance answered the class it was asked of rather than the class the object is.

```mermaid
flowchart LR
    A["TClass(pair) lists no members"] -->|"zero draws"| B["stream shifts"]
    C["GetBaseClass(self) is None"] -->|"modulo shrinks"| D["same draw, wrong class"]
    E["GetActualClass answers the base"] -->|"dump prints ClassA"| F["the ClassB is hidden"]
    B --> G["the .ref diverges mid-dump"]
    D --> G
    F --> G
```
