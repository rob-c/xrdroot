# A tree's tail is read by its layout, not by its version word

`TTree::Streamer` writes `fBranches` and then the same run of members — `fLeaves`,
`fAliases`, `fIndexValues`, `fIndex`, `fTreeIndex`, `fFriends`, `fUserInfo`, `fBranchRef` — in
that one order from version 15 through version 20. The reader used to gate the whole tail on
`version < 16`, so a version 15 file lost everything the tail says: `roottest/root/tree/friend`'s
`dat_001.root` has a `tRawData` tree whose recorded friend `tCorrectedData` was silently
dropped, and `treeFriend`-style tests then read a tree with no friend at all.

The version word is not a guide to the tail's shape. What *is* a guide is where the record ends:
after the friends and the user info, only `fBranchRef` is left, and a pointer takes four bytes.
So the tail is now read whatever the version says, and then believed only if exactly those four
bytes remain. A tree of another shape — version 11 or 12 leaves none — is read for its columns
and keeps no friends, index or aliases, which is the refusal this module already made for
anything it could not parse.

## Two things a hand-built tail must get right

- **An empty `fLeaves` is a `TObjArray` record, not a zero word.** `Buffer.skip_record()` needs
  the byte count a record starts with, so `u32(0)` raises `FormatError: a record without a byte
  count cannot be skipped`. The tests build it with `Out().start(3)`/`end`, the writer's own
  helper, so the layout cannot drift from `wtree.py`.
- **The `fIndexValues`/`fIndex` arrays are counted even when empty**: an empty `TArrayD` writes
  its length word, so the tail carries `struct.pack(">IiiI", 0, 0, 0, 0)` there.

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
`read_tree` (which passes the record's own version in and never branches on it for the tail).
The writer's matching order is `src/xrdroot/wtree.py` (the `fBranches`…`fBranchRef` block), and
`tests/test_tree_friends_written.py` still proves `tests/data/friends-6.40.root` is byte for byte
ROOT's own output.
