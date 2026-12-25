A branch of a split class is *named* after its member (`x`) and *reached* by the path it hangs
off (`i.x`): ROOT's `TTree::GetBranch` answers the name only, while `SearchBranchWithCompositeName`
- what `SetBranchAddress` and every `TTreeReader` proxy fall back to - answers the path. Our tree
kept one string for both, so `GetBranch("i.x")` was either nothing at all or the wrong branch,
depending on which lookup ran.

## Two lookups, not one

`BranchInfo.full_name` now carries the path a branch is reached by, empty for a branch reached by
its name alone (every branch at the top of the tree). `TTree._branch_info` is ROOT's
`GetBranch`: a top-of-tree short name, then any branch's short name. `TTree._branch_at` is
`SearchBranchWithCompositeName`: the same, and then any branch whose `full_name` is the path. The
reader, `TBranch._info` and `SetBranchAddress` ask the second; a macro's `t.GetBranch("i.x")` gets
what ROOT gives it, `None` - `tests/test_pyroot_trees_branch_ids.py` holds both halves.

`TLeaf.GetFullName` follows from the same split: the branch's path plus the leaf's own name, so a
member's leaf is `i.x` and a top branch `x`'s leaf is `x.x`. A leaf listed under a `TClonesArray`
branch answers `<branch>_` whether the file recorded the count by the whole path or the member.

## The column, and why two passes name it

A member's column is its label, and a label that another branch already holds becomes
`<top>.<member>`. Naming the object branches in tree order was wrong: a tree that holds `x`
beside an object with a member `x` gave both the column `x` when the object came first, and the
reader then read the top branch's storage for either. `_labelled` now takes the plain branches'
columns first, whatever order the tree made them in. A reader of a member's column finds no store
slot of that name, which is not an error: the value is read through the object the branch holds.

## What it closed, and what it left

`roottest/root/tree/branches/GetBranch` passes end to end - `SetBranchAddress("i.x", &x)` reads
the member's -1 and `SetBranchAddress("x", &x)` the top branch's 1, before and after
`SetMakeClass(false)` and `GetEntry(0)`. A `std::pair` branch still answers no
`TestPair.first` from `GetBranch`, as the oracle measured. `LeafFullName` and the five other
`tree/branches` failures have their own causes and are untouched by this.
