A leaf list's colons are counted one leaf per token, and a clone of a tree read from a file fills only after its source has read an entry. Both are ROOT's own behaviour, measured on the 6.40.04 oracle, and both were wrong here.

## A run of colons is one leaf per token

`t.Branch("b", &n, "n/I:::/F")` gives ROOT **four** leaves, not three: its scanner takes one token between colons at a time, so `n`, then an unnamed leaf, then another unnamed leaf, then `F`. The unnamed ones are warned about by their number, and ROOT names them `__nona`/`__nonam`/`__noname` out of its own leaf-name buffer:

| title | leaves | warnings |
|---|---|---|
| `n/I:/F` | `n`, `__nona` | leaf number `1` |
| `n/I::/F` | `n`, `__nonam`, `__nonam` | `1`, `2` |
| `n/I:::/F` | `n`, `__noname`, `__noname`, `__noname` | `1`, `2`, `3` |

Our parser collapsed the run, so three and four colon runs all came out at three leaves. The parse is a plain `str.split(":")`; the empty tokens are the unnamed leaves.

A leaf list written over **one number's address** - `t.Branch("b", Cell(np.int32(5)), "a/I:c/I")` - reads that one number for every leaf, so the branch's row is `[5, 5]`. ROOT itself would read the leaves of the list on past the one number it was handed, which is memory the macro never gave it; reading the number again is the honest equivalent and keeps the row width right.

## A clone fills only once its source has read

`CloneTree` copies each branch's *address*, not the value. For a tree filled in memory that address is the caller's variable, so a clone fills straight away. For a tree **read from a file** the branches have no address of their own until `GetEntry` runs, so `clone.Fill()` before any read has no entry to copy and says so:

```
ValueError: the clone reads 'n' from the entry 't' last read, and it has read none yet;
call GetEntry on it before Fill
```

After `source.GetEntry(2)` the clone fills with that entry. ROOT's `execbref` fills a clone of a never-read tree, but there the source's addresses were declared by the macro that wrote the file; through our reader there is nothing to copy.

## A memory directory is handed to the branches as itself

`TDirectory("sub", "sub").GetFile()` is `None`, so `TTree.SetDirectory` cannot reach a file through it. ROOT hands each branch the directory itself: `GetFileName()` stays `""` and `GetFile()` answers the directory.

```mermaid
flowchart TD
    A["t.Branch('b', cell, 'a/I:c/I')"] --> B["_addressed(address, leaves)"]
    B --> C{"one leaf?"}
    C -->|yes| D["_single_leaf"]
    C -->|no| E{"has .value and is not an Address?"}
    E -->|yes| F["address_of(address) * len(leaves)"]
    E -->|no| G["members_of"]
    F --> H["every leaf reads the one number"]
```

## What is still open

The `Cell` row is what our writer does; ROOT's own would read out of bounds, so this is an equivalent rather than a copy of ROOT's memory behaviour. The leaf-list parser still does not refuse a list whose leaves outnumber the memory it was handed - it multiplies the one address instead.
