A branch of a `std::vector<TNamed>` or a `TClonesArray("TNamed")` is filled with ROOT's own
objects, and those are the one kind of item nothing in the write path recognised: they carry
no `_xrd` for `record_bytes` to unwrap, no `classname` of their own, and no members named the
way this writer names them. `Fill` died in `object_payload` with `'TNamed' object has no
attribute 'classname'`. Each item is now turned into the record its layout writes before the
branch keeps it, and a `TClonesArray` of a class the program does not declare is read as the
members `root_row` gives it.

## Two conversions, one reason

`store._row_item` asks whether an item is one of ROOT's own objects - `GetUniqueID` and no
bytes of its own - and hands it to `pyroot.core.records.recorded`, which is the converter the
writer already uses for a key's object. An object of this writer's classes keeps itself, so the
deep copy `_at_fill` makes is still a copy of a live histogram and not of its bytes.

```mermaid
flowchart LR
  fill["Fill()"] --> at["_at_fill(value, ROWS)"]
  at --> item["_row_item(one)"]
  item -->|"_xrd or classname"| keep["kept as it is"]
  item -->|"GetUniqueID"| rec["records.recorded -> Record"]
  item -->|"a number"| keep
```

`declared._clones` has the matching half: a `TClonesArray` whose held class no catalogue
declares but `winfo.INFOS` knows - ROOT's own `TNamed` - is `Clones` of `Instance`s built from
`root_row`, before the declared-class path is tried at all.

## Why a `TString`

`TBranch.h` and `TLeaf.h` declare `TString GetFullName() const`, and `execLeafFullName` prints
`leaf->GetFullName().Data()`. Both answered a `str`, which has no `Data`, so the macro stopped
at its first print. They answer a `TString` now; it still compares equal to its text, so every
caller that wanted a path keeps working.

## The test that polluted the next one

The test for `_row_item` first made a `TH1F("h", "h", 3, 0, 1)`, and a histogram made outside a
directory stays in `gDirectory`. `tests/pyrootsupport.py` does not empty that list, so
`tests/test_tree_draw.py`'s `t.Draw("x>>h", "x<100")` found the leftover `h` and filled it: the
axis read `x 3 0 1 ... entries 100 mean 0` instead of `x 100 -0.99 108 ...`, and only in a run
of the whole tree gate. A test that makes a histogram deletes it, and a drawing test's `h` is a
name to stay away from.
