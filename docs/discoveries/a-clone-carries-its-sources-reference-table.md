# A clone carries its source's reference table, and reads its address before an entry

`CloneTree` is not "copy the entries" — ROOT copies each branch's **address**, so a clone of a
tree that has read nothing still has something to fill a branch from: the variable the source's
branch was declared with. And a clone of a tree that has a `TBranchRef` gets one of its own,
because a `TRef` in the cloned entries is looked up through it.

## What ROOT does

`TTree::CloneTree` walks the source's branches and gives each `TBranch::CopyAddresses`, which
points the clone's branch at the source branch's own address — the `Float_t` a macro handed
`Branch`, not an entry that has been read. `execbref.C` fills a clone of a tree that was never
filled, and `execbref.ref` is empty because it prints nothing: the clone takes the entries, and
`newTree->GetBranchRef()->GetFile() != fFile` is the whole check.

`TTree::CloneTree` also does

```c++
if (fBranchRef) { newTree->BranchRef(); }
```

so the clone's `TRef`s are resolved through its own table rather than the source's.

## What this costs a wrapper

A `Follow` address reads a clone's column out of the source's entry, and the source has no entry
until `GetEntry` is called — where the old code raised `ValueError: … it has read none yet`. ROOT
has no such state: the address exists from the moment `Branch` was called. So a follow that finds
no entry reads the source's own declared address (`tree._own_addresses[column]`), and only when
even that is missing — a source branch with no address of its own — keeps the refusal, which is a
branch a macro never gave anything to.

Once an entry *has* been read it stays the source of truth. Reading the declared address first
would make a clone see the variable's value rather than the entry the loop is standing on, which
is exactly the bug `_filled` must not reintroduce:

```mermaid
flowchart TD
    A["clone.Fill() reads a column"] --> B{"source has an entry?"}
    B -->|"yes"| C["the entry: tree._current(column)"]
    B -->|"no"| D{"source branch has a declared address?"}
    D -->|"yes"| E["that address's value"]
    D -->|"no"| F["ValueError: call GetEntry on it before Fill"]
```
