# An index naming what the parent lacks reads the friend in step

A `TTreeIndex` is built from two names on the *friend* tree, and the same two names are then
looked for on whatever parent the friend is added to. `roottest/root/tree/friend`'s
`execMissingParentValue.C` is the whole story of what ROOT does when the parent has neither:

```text
The run2 branch is not yet found: 0
Error in <TTreeFormula::Compile>:  Bad numerical expression : "run2"
Error in <TTreeFormula::Compile>:  Bad numerical expression : "event2"
The run2 branch is found because they are now friends: 1
GetEntryNumberFriend = 2
```

Three separate behaviours are in those five lines, and xrdroot was raising `FormulaError` on the
first of them, which stopped the macro at line 3.

## The three behaviours

1. **`TTreeIndex::IsValidFor(parent)` compiles the two names as formulas on the parent with the
   index's own tree locked out of the friend search** (`TFriendLock` over
   `kFindLeaf|kFindBranch|kGetBranch|kGetLeaf`). A name that is neither the parent's own column
   nor a name `SetAlias` gave an expression therefore cannot be found - the friend holding it is
   the very tree that is locked - and ROOT prints
   `Error in <TTreeFormula::Compile>:  Bad numerical expression : "X"` for each such name and
   carries on. The two compiled formulas are kept, so the same query about the same parent is
   never asked and never printed again.
2. **`TTreeIndex::GetEntryNumberFriend(parent)`** answers, in this order: `-3` for no parent,
   `-2` when the parent's read entry is past its end, `-1` when a name has no formula, the
   parent's own entry when a name is unreadable *and* the friend has that entry, `-2` again when
   the friend has fewer entries, and otherwise the entry its two key values name.
3. **`TTree::AddFriend` asks the friend's index `IsValidFor`** (through `CheckReshuffling`), which
   is why the two error lines appear between the macro's second and third `printf`.

So an unreadable index does not stop a friend being read: the friend is read entry for entry,
to the end of the shorter of the two, and `Scan` leaves the parent's row with the friend's
column blank after that. Once the macro's `SetAlias("run2", "run")`/`("event2", "event")` are
set and `BuildIndex` is called again, the new index compiles the two names to the parent's own
`run`/`Event` and the second scan is correlated - `GetEntryNumberFriend` answers 2 for the
parent's entry 3, and both scans then agree.

## The macro also needed a pointer type

`one->GetBranch("run2") != 0` is a pointer test in ROOT, and without `("TTree", "GetBranch"):
"TBranch*"` in the dialect's `RETURNED` table the translator emitted Python's `None != 0`, which
is `True` - so the "not yet found" line printed `1` where ROOT prints `0`. `FindBranch`,
`GetBranchLoop`, `GetTreeIndex`/`GetTreeIndexObject`, `GetFriend`/`GetFriendElement`,
`TFriendElement::GetTree`/`GetFile` and `TChain::GetTree` carry their pointer types for the same
reason.

```mermaid
flowchart TD
    add["TTree::AddFriend(friend)"] --> valid{"friend's index IsValidFor(parent)?"}
    valid -- "no: names unreadable" --> say["Error in TTreeFormula::Compile, once per name"]
    valid -- yes --> indexed["read the friend by its keys"]
    say --> step["read the friend in step with the parent, to the shorter end"]
    indexed --> keys["key = parent's column or SetAlias expression, current entry"]
    keys --> find["find(major, minor) in the friend's index"]
```

## Where it lives

| Piece | Path |
|---|---|
| the parent's answer and the once-per-parent diagnostic | `src/xrdroot/pyroot/trees/friends.py` (`TTreeIndex.IsValidFor`) |
| `-2`/`entry`/`find` arms | `src/xrdroot/pyroot/trees/friends.py` (`TTreeIndex.GetEntryNumberFriend`) |
| the read-side equivalent, for `Scan` and `Draw` | `src/xrdroot/pyroot/trees/friends.py` (`_Friends._entries_in`) |
| the parent's key, read through `SetAlias` | `src/xrdroot/pyroot/trees/friends.py` (`_Friends._key`) |
| what "readable on the parent" means | `src/xrdroot/pyroot/trees/friends.py` (`_readable_on`) |
| the pointer return types | `src/xrdroot/pycint/dialect.py` (`RETURNED`) |

`_key` resolves the name through the parent's aliases *before* asking for a column, because a
friend attached to the same backing carries the name too (`Run2`/`Event2`) and would otherwise
shadow the alias. That is ROOT's own precedence: the index's tree is locked out of the search.
