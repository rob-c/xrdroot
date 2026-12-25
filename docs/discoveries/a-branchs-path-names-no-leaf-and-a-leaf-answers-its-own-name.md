A `TTree` says which leaf a name means by comparing that name with each leaf's own name and its full name, and with nothing else. So a branch's path is not a leaf's name: `t.GetLeaf("arr")` answers nothing for `roottest`'s branch `arr`, whose leaves are `arr_`, `arr.fUniqueID`, `arr.fBits`, `arr.fName` and `arr.fTitle`. ROOT's own comment in `execLeafFullName.cxx` says an answer there meant something had gone wrong.

## The two lookups are not one

`TTree::GetBranch` answers a branch by its name, `TTree::SearchBranchWithCompositeName` answers one by its path, and `TTree::GetLeaf` is a third thing: `GetLeafImpl(nullptr, name)` scans `GetListOfLeaves()` comparing `leaf->GetFullName()` and `leaf->GetName()` (`TTree.cxx:6210-6240`). A name carrying a `/` is read as `branch/leaf` first (`TTree.cxx:6327`), and that form asks `TBranch::GetLeaf`, which compares the leaf's own name alone (`TBranch.cxx:2054-2062`).

`xrdroot` had a `_leaf_by_path` that matched a branch's path *as a leaf*, which is how `GetLeaf("arr")` came to answer `arr_` — the behaviour ROOT removed. It was replaced by `_leaf_named`, which walks the tree's leaves and compares `leaf.name` and `TLeaf.GetFullName()`.

## What a full name is

A leaf's full name is the branches above it and then, for a leaf list, its own name: `n` under branch `n` is `n.n`. A `TLeafElement` answers the branch's path alone, which is why a split object's member `x` under the branch `i` is `i.x` and a collection's count leaf is `arr_`. Those are the names `GetLeaf` compares, so a member is reachable as `GetLeaf("x")` and `GetLeaf("i.x")` at once — one leaf, one object, as `EXPECT_EQ(t.GetLeaf("a"), t.GetLeaf("c.a"))` requires.

```mermaid
flowchart TD
    A["GetLeaf(name)"] --> B{"a '/' in name?"}
    B -->|yes| C["GetBranch(where), then branch.GetLeaf(below)"]
    B -->|no| D["_leaf_named(name)"]
    D --> E["leaf.name == name"] --> G["that leaf"]
    D --> F["str(leaf.GetFullName()) == name"] --> G
    D --> H["no leaf"] --> I["_friend_leaf(name)"]
```

## What it leaves behind

`execLeafFullName` is a DIFF now rather than a failure: it reaches `leaf is null`. The rest of its output is a branch's own shape, not `GetLeaf`: a `std::vector<TNamed>` branch must split into `vec_` and four member branches, which needs the container split that `pyroot/trees/objects.py::_declared_collection` still refuses for one of ROOT's own classes.
