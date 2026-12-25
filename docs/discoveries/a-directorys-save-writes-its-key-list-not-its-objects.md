# A directory's Save writes its key list, not its list of objects

`TDirectoryFile::Save()` looks like it should write everything the directory holds, and a test that
calls it before `TTree::Write` is entitled to expect the tree in the file afterwards. It is not
there: `Save` writes the directory's **header and key list**, so it can only make an object
readable once something has already put that object in a key.

## What ROOT does

`TDirectory::Save()` is `virtual void Save() {}` (`TDirectory.h:254`) — nothing at all.
`TDirectoryFile` overrides it (`TDirectoryFile.h:114`) at `io/io/src/TDirectoryFile.cxx:1571`:

1. a `TDirectory::TContext` on itself,
2. `SaveSelf()` — which writes the key list and header **only** when
   `IsWritable() && (fModified || force) && fFile`,
3. `Save()` on every sub-directory.

`TTree::Write` is what appends the tree to the directory and writes its baskets; `Save` afterwards
only lays the bookkeeping out again. In an xrdroot file everything is written at `Write` time and
`TFile::Write` already checkpoints, so `TDirectoryFile::Save` here is that same checkpoint: a
write-through file lays its bookkeeping out again (which is nothing), and a file opened to read is
untouched.

## Why roottest needs it

`roottest/root/tree/branches/runseparate.C` fills a tree in `treeobj.root` with one branch's
baskets in `branch.root`, calls `file->Write()`, then finds the other file in `gROOT`'s list and
calls `other->Save()` on it. That `Save` is the last thing standing between the branch and its own
file: without it the macro answers `Error: no member named 'Save'` and the branch's file is never
opened for update, so the test's own `GetFileName()` check reads the wrong file. With `Save` on
the directory and the branch's file opened by `Write`, the macro runs and passes.

```mermaid
sequenceDiagram
    participant M as macro
    participant T as tree
    participant F as treeobj.root
    participant B as branch.root
    M->>T: Write()
    T->>F: the tree, its baskets
    T->>B: this branch's baskets apart
    T-->>M: branch.root is open and listed
    M->>B: Save()
    B-->>M: header and key list only
```
