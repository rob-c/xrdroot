# A tree's tail is read by its layout, not by its version word

`TTree::Streamer` writes `fBranches` and then the same run of members — `fLeaves`,
`fAliases`, `fIndexValues`, `fIndex`, `fTreeIndex`, `fFriends`, `fUserInfo`, `fBranchRef` — in
that one order from version 15 through version 20. The reader used to gate the whole tail on
`version < 16`, so a version 15 file lost everything the tail says: `roottest/root/tree/friend`'s
`dat_001.root` has a `tRawData` tree whose recorded friend `tCorrectedData` was silently
dropped, and `treeFriend`-style tests then read a tree with no friend at all.

The version word is not a guide to the tail's shape. What *is* a guide is where the record ends:
after the friends and the user info, only the last pointer, `fBranchRef`, is left. So the tail is
now read whatever the version says, and then believed only if exactly the bytes the class ends
with remain — and how many those are is a property of the class, not of the version.

## How many bytes a record ends with

- **A plain `TTree` ends with `fBranchRef` alone**: four bytes. Version 20 is the usual spelling,
  and a version 20 `TTree` that leaves eight has a tail this reader cannot account for, so it is
  not believed.
- **A `TNtuple` or `TNtupleD` adds its own `fNvar`** — the number of variables it was made with —
  after the `TTree` record it embeds, because `TNtuple` derives from `TTree` and streams its own
  member afterwards. `wtree.py`'s `TREE_KINDS` (`{"TTree": None, "TNtuple": 2, "TNtupleD": 1}`)
  says exactly this, and a written ntuple read back leaves eight bytes, not four.

Reading an ntuple with the plain tree's four was the bug: every alias and the user info of an
ntuple were refused as "a tail leaving more than the last pointer", which `pyrootfile`'s own
`tests/data/*.root` ntuples hit as soon as they carried a name. `_tail_bytes(classname)` now
answers `POINTER_BYTES` for a `TTree` and `POINTER_BYTES + NTUPLE_VARIABLES_BYTES` otherwise, so
the strict check stays strict where it is answerable.

A tree of another shape — version 11 or 12 leaves none — is read for its columns
and keeps no friends, index or aliases, which is the refusal this module already made for
anything it could not parse.

## Two things a hand-built tail must get right

- **An empty `fLeaves` is a `TObjArray` record, not a zero word.** `Buffer.skip_record()` needs
  the byte count a record starts with, so `u32(0)` raises `FormatError: a record without a byte
  count cannot be skipped`. The tests build it with `Out().start(3)`/`end`, the writer's own
  helper, so the layout cannot drift from `wtree.py`.
- **The `fIndexValues`/`fIndex` arrays are counted even when empty**: an empty `TArrayD` writes
  its length word, so the tail carries `struct.pack(">IiiI", 0, 0, 0, 0)` there.
- **A `TNtuple`'s `fNvar` is part of its tail, not of its branches.** A hand-built tail for an
  ntuple leaves `POINTER_BYTES + NTUPLE_VARIABLES_BYTES`; `tests/test_pyroot_tree_user_info.py`
  writes an ntuple carrying an alias and reads it back, which fails if those four are missing.

```mermaid
flowchart TD
    rec["TTree record after fBranches"] --> leaves["skip fLeaves (a TObjArray record)"]
    leaves --> rest["fAliases, fIndexValues, fIndex, fTreeIndex, fFriends, fUserInfo"]
    rest --> end{"exactly fBranchRef's 4 bytes left?"}
    end -- yes --> keep["friends, index and aliases are kept"]
    end -- "no, or a FormatError on the way" --> drop["columns only; no friends, no index, no aliases"]
```

## Where it lives

`src/xrdroot/objects.py`: `_tree_tail` (the read), `POINTER_BYTES` (what `fBranchRef` takes),
`NTUPLE_VARIABLES_BYTES` (what an ntuple's `fNvar` takes), `_tail_bytes` (which of the two a
class leaves) and `read_tree` (which passes the record's own version in and never branches on it
for the tail).
The writer's matching order is `src/xrdroot/wtree.py` (the `fBranches`…`fBranchRef` block), and
`tests/test_tree_friends_written.py` still proves `tests/data/friends-6.40.root` is byte for byte
ROOT's own output.
