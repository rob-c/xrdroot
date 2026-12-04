# A pair's branch is the branch ROOT makes it, and its bits are `kBranchAny`'s

`tree->Branch("TestPair", &pr)` over a `std::pair` used to be a leaf list's
answer - two top-level `first`/`second` branches beside the tree's others -
because the object writer had no layout for a pair. Measured on the 6.40
oracle, ROOT's own branch is never that: a pair is an object to it, with the
branch shapes every other object gets, and a file whose pair differs is a file
roottest's `io/datamodelevolution/01/test2` prints five wrong lines for - two
`unknown branch -> TestPair`, two null-pointer dumps, and a lost `MATCH`.

## The two shapes, and what each entry holds

- **Split level one or above** - `PairObject` in `pyroot/trees/objects.py`: a
  top `TBranchElement` of `fID` -2 whose one leaf is typed the pair and whose
  own bytes are none, with the two members' branches under it, named `first`
  and `second` short - `FindBranch("TestPair.first")` answers none on the
  oracle either, only the short names. The members' columns are the pair's
  two numbers, each packed by its own type - the declared spelling of the
  address wins over the values it holds when the cell carries one, and the
  values are the leaf list's own source otherwise, because a translated
  `new pair<int,double>(...)` reaches `Branch` with the template's head alone.
- **Below one** - `PairWhole`: one whole branch of `fID` -1, a single leaf
  typed the pair, each entry the two members with **no record round them** -
  the same bytes ROOT's own basket holds, measured byte for byte. A record
  belongs to a value inside a container; a branch's entry is the members
  alone, as an unsplit branch of a macro's class is.

```mermaid
flowchart TD
    B["Branch(name, cell holding a pair)"] --> K{"_pair_kind:<br/>two number members?"}
    K -->|no| L["the leaf list's two branches<br/>(a pair that is not two numbers)"]
    K -->|split >= 1| S["PairObject: the split pair,<br/>first and second under it,<br/>no TestPair.first to find"]
    K -->|split < 1| W["PairWhole: one whole branch,<br/>each entry the members alone"]
    S --> D["the file describes pair&lt;A,B&gt;<br/>v1, checksum 3270786586 for int,double"]
    W --> D
    W --> BITS["branch bits kBranchAny 0x20000<br/>- never kBranchObject 0x1000"]
    D --> R["the reader binds either as an object:<br/>split, the members dress a made pair;<br/>whole, one entry's members rebuild it"]
```

## `kBranchAny`, never `kBranchObject`

The whole branch's bits are `kBranchAny` (`0x20000`) - exactly what the
oracle's own branch carries. The whole-object default was `kBranchObject`
(`0x1000`), which is right for a class that derives from `TObject` and fatal
for a pair: `TBranchElement::ReadLeavesMember` answers that bit by casting the
object to a `TObject*` for the buffer's pointer map, and ROOT's own reader
segfaults in `TBufferIO::MapObject` reading the file back. `DeclaredWhole`
takes the bits from its maker for this reason, and `PairWhole` passes
`BRANCH_ANY`; a whole branch of a macro's class keeps the old default until
that is measured the same way (`W0-317`).

## The reader's side

A standalone pair branch binds as an object branch (`bind.is_object` answers
for a pair's spelling even though the pair stands among the containers), and
both shapes read: the split one dresses each member into a made pair - the
`TClass` of a pair answers its two members, which is what `bind._members_of`
now reads - and the whole one rebuilds one entry's members into the pair at
the address, made of zeros where the pointer was null, as
`declared.new_value` makes one. A pair a leaf's *title* spells is still
refused, and says so: only the branch shape reads.
