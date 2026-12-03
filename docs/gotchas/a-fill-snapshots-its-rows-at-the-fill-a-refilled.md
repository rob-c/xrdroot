# A fill snapshots its rows at the fill; a refilled container must not reach back into an entry already taken

A tree's slot keeps what each `Fill` read until the tree is written, so the moment the
rows are *taken* is the moment they must be copied: `TTree::Fill` copies its buffer into
the basket at the fill, and a macro refills the very same objects for the next entry —
clears the container, fills a histogram inside it again — before the earlier entry is
written. A slot that keeps the live objects writes the final state into every entry, and
a test that accumulates the same object across fills (ROOT's own `cpp11Containers`
compares each entry against the accumulator) then sees every entry holding the last
event's contents.

Only a container column's rows share what a later fill can change. A number, a string
and a counted array are read as values nothing else holds, and a plain `std::vector` of
numbers is read as a fresh array; the rows of a container of pairs or of class objects
are the very items the address holds, so `Slot.keep` copies them deeply — the same copy
the reading side's `containers._held` makes, with the same rule that a histogram held
this way must not be registered with an open directory.

```mermaid
flowchart LR
    F["Fill"] -->|reads the address| A["the live container"]
    A -->|rows copied deeply| K["the entry's kept rows"]
    A -->|next Fill refills it| M["the same objects, changed"]
    K -.->|already a snapshot| W["Write"]
    M -.->|must not reach| W
```
