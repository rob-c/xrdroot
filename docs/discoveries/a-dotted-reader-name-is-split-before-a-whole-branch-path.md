ROOT's `SearchBranchWithCompositeName` splits a dotted reader name at its last dot and resolves the branch and leaf it names before it ever considers the whole string as a branch's path. So a tree with a top branch `v` holding leaf `a` beside a split object `w` whose member is also `v.a` reads the leaf of `v`, not the member of `w` (`TTreeReaderLeafs.NamesWithDots`).

## The order the two lookups run in

`_of_a_branch` in `src/xrdroot/pyroot/trees/reader.py` used to ask `_branch_at(name)` first. That found the split member branch whose short name is `v.a` and returned its leaf, 132 instead of 64. The split-and-walk loop now runs first; the whole name is tried as a branch path only when no branch-and-leaf split matched, which still finds `i.x` under a split object because its top branch `i` has no leaf `x` of its own.

## What proves it

`tests/test_pyroot_trees_branch_ids.py::test_a_reader_of_a_dotted_name_reads_a_top_branch_before_a_split_members_path` builds that exact tree; with the old order it reads 132. `TTreeReaderLeafs.NamesWithDots` in ROOT's `leafs.cxx` passes with the new order, along with the rest of that file and the existing `i.x`/`x.x` reader tests.
