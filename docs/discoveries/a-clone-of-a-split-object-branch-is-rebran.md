# A clone of a split object branch is re-branched, not copied column by column

`TTree::CloneTree` does not copy a split *object* branch's leaves as flat
columns: ROOT's clone shares the source's branch addresses and re-streams
the object at `Fill`, through the class's own dictionary, so the file it
writes carries the deep branch tree the source's file had - a branch per
member, and a base class's members under the base's own
(roottest/root/io/tree/copy, whose `emcl` branch of `TEmcl : TPhysObj :
TObject` writes `emcl.TPhysObj.TObject.fUniqueID`, `...fBits` and `emcl.e`
again in the clone).

The recogniser is the file's own record of the branch: a `TBranchElement`
top that holds the whole class it names split as members carries `fID` -2
and sub-branches, and the split level it was asked for
(`BranchRecord.element` and `.split`); whether the *session* declares the
class is what says the clone can re-stream it, exactly as ROOT needs the
dictionary. Without the declaration there is nothing to re-stream through,
and the clone refuses in a sentence rather than writing a tree of flat
columns the file never had - which is what it did before, one column per
leaf, colliding spellings and all.

Two ways round the values at `Fill`, in the order ROOT's own clone keeps
(`pyroot/trees/objects.py`, `ClonedObject`):

- **The object the source's `SetBranchAddress` bound** - the same code path the
  writer streams a live object with (`MacroSplit.entry`), so a member
  deeper than a number - a string, a collection - answers too.
- **Each member's own column**, where no object was bound: a number
  straight from its column, `TObject::fBits` as the word with the process
  its identifier's byte names beside it (`_bits_word`'s law, for an
  identifier a clone's read already folded the byte into), and a member
  no column holds is refused until the object is bound.

The class the session declares is paired with the file's tree by name, in
the order both walk the class - bases before members, the streamer
information's order - so a session whose declaration differs from the file's
model (a renamed member, a wider one) is refused with both spellings in the
sentence rather than guessed at. A declaration that *widens* a number -
`float` to `double`, as `tree/evolution`'s `cloning` does - pairs by name and
converts, which is ROOT's own answer.

Measured against the 6.40 oracle, the clone's baskets are byte-identical to
its own `CloneTree`'s (`copy.root`: `00 00 00 00` words, `00 00 00 02` for
`emcl.e`), and the file carries the classes with the versions their
`ClassDef`s wrote - which is what `read.C` checks.
