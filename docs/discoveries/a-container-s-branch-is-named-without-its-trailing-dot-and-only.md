---
title: "A container's branch is named without its trailing dot, and only a pointer collection split above 100 keeps it"
kind: "discovery"
summary: "A container branch loses the dot `Branch(\"Name.\", ...)` gave it - only a pointer collection above split 100 (TBranchSTL) keeps it; object branches keep it, and both lookups are exact."
tags: [roottest, tbranch, naming, tbranchelement, tbranchstl, split-read, cms-00]
created: "2026-12-06T05:35:34.408Z"
updated: "2026-12-06T05:35:34.408Z"
---
A branch of a standard container loses the trailing dot the macro's `Branch("Name.", ...))` wrote,
and only a collection *of pointers* above the split level 100 keeps it. The whole rule is one
comparison in `TTree::BronchExec`, and every branch kind in `cms-00/test1.cxx` states it.

```mermaid
flowchart LR
    A["Branch(\"Name.\", ...)"] --> B{a collection proxy?}
    B -- no --> O["TBranchElement<br/>object arm<br/>name kept: Name."]
    B -- yes --> C{split &gt; 100<br/>and of pointers?}
    C -- yes --> S["TBranchSTL<br/>name kept: Name."]
    C -- no --> E["TBranchElement<br/>collection arm<br/>dot removed: Name"]
```

`TBranchElement::Init` has two arms. The collection arm removes a trailing dot before `SetName`:

```cpp
TString name( bname );
if (name[name.Length()-1]=='.') { name.Remove(name.Length()-1); }
SetName(name);
```

and `TBranchSTL` - the class `BronchExec` picks when `splitlevel > kSplitCollectionOfPointers`
*and* the collection holds pointers - sets its name as given. The object arm sets its name as
given too, so an object's, a pair's and a `TClonesArray`'s branch all keep the dot.

## The measured table

On the 6.40 oracle, this macro and its file's branch names:

```cpp
tree->Branch("ltrack.", &ltrack, 32000, 99);      // object      -> ltrack.
tree->Branch("TestANS.", &objA, 32000, 0);        // object      -> TestANS.
tree->Branch("TestVectorDbl.", &vd);               // container   -> TestVectorDbl
tree->Branch("TestVectorAS.", &vAS, 32000, 99);    // of pointers -> TestVectorAS
tree->Branch("TestVectorASS.", &vAS, 32000, 200);  // pointers >100 -> TestVectorASS.
```

The boundary is `kSplitCollectionOfPointers = 100`, and the comparison is strictly greater:
`P99` and `P100` are `TBranchElement` branches (stripped), `P101.` and `P200.` are `TBranchSTL`
(kept). A collection of *values* at 200 is stripped too - measured, `vv200` - because only a
pointer collection is a `TBranchSTL`.

## Both lookups are exact

`GetBranch` and `FindBranch` find no tolerance on either spelling: on the oracle's own file,
`GetBranch("TestVectorDbl.")` answers nothing while `GetBranch("TestVectorDbl")` answers the
branch - and *in memory too*, right after `Branch("myvec.", &vd)`, the branch is `myvec` and the
dotted ask is null. A read that spells the name as the write did binds; one that spells it the
other way prints `Error in <TTree::SetBranchAddress>: unknown branch -> ...`, which ROOT's own
`tree/stl/runsimple.C` does and whose `.ref` captures.

The same three characters were the split read's whole defect: a split object branch keeps the
dot, and its member columns are `TestA.m_c` - the branch's name *without* its dot - so a reader
that strips the prefix by comparing against the dotted name never matches, every column falls to
the member's own walk, and the object comes back with its constructor's defaults.

## Where the law lives in this kit

`pyroot/trees/tree.py::_root_branch_name` decides the name for both write paths, and
`pyroot/trees/bind.py::_member` strips the prefix with `branch.rstrip(".")`.
