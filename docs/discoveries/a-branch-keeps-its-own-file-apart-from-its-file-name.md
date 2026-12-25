# A branch keeps its own file apart from its file name

`TBranch` has two pieces of state for where its baskets go — `fDirectory` (a `TFile`) and
`fFileName` (a string) — and `SetFile` sets them differently depending on what it is handed. A
branch whose baskets are in the tree's own file has an **empty** name and a directory; a branch
given a name beside the tree's has that name and no directory until its first basket opens the
file. Reading one of those two as the other gives a branch that claims a file it will never
write to.

## What ROOT does

`TBranch.cxx` in 6.40 has four operations, and each answers from one of the two fields:

| Call | `fDirectory` | `fFileName` | Answers |
|---|---|---|---|
| `SetFile(TFile *f)` where `f == fTree->GetCurrentFile()` | `f` | `""` | `GetFile()` is `f`, `GetFileName()` is `""` |
| `SetFile(TFile *f)` for another file | `f` | `f->GetName()` | `GetFile()` is `f` |
| `SetFile(const char *name)` | `nullptr` | `name` | `GetFileName()` is `name`; `GetFile()` looks the name up |
| `SetFile(nullptr)` | `nullptr` | `""` | `GetFile()` is null |

`GetFile(mode)` (`:1852`) answers `fDirectory->GetFile()` when the directory is set, and otherwise
looks `fFileName` up in `gROOT->GetListOfFiles()`, caching what it finds in `fDirectory`. A name
whose file is not there is not an error: `TFile::Open(name, "")` says the file does not exist, the
answer is null, and `fDirectory` stays null, so a later `GetFile(1)` opens it afresh — this time
for `"recreate"`, which makes the file, and it joins `gROOT`'s list.

`TTree::SetDirectory` (`TTree.cxx:9221`) ends by handing **every** branch — the `TBranchRef`
first — `SetFile(file)` for the tree's new file. That is what makes a branch's own file the tree's
again when the tree moves, and it is why the name of a branch whose own file *was* the tree's is
emptied rather than kept.

## What this costs a wrapper

Every view of a branch is a fresh object: `t.GetBranch("n") is b` and `t.GetListOfBranches()[0] is b`
are both false (probe R43786), so state written onto the branch a macro holds is not visible
through the next lookup. ROOT has no such problem because the tree hands out the same `TBranch`
each time. Here the writer keeps the name instead — `store.files[branch] = path` — and every view
reads it back, which is why `TTree::SetDirectory` has to clear it through the writer for a move to
stick, and why `TBranch.SetFile` must never put anything but a path string in that record: a
`WritableFile` in `store.files` reaches `wtree.divert` as a `repr` and is opened as a file name.

```mermaid
flowchart LR
    A["SetFile(f)"] -->|"f is the tree's file"| B["directory = f, name = empty"]
    A -->|"another file"| C["directory = f, name = f.GetName()"]
    D["SetFile(name)"] --> E["directory = null, name = name"]
    E --> F["GetFile(mode) looks the name up in gROOT"]
    F -->|"found"| G["cache it in directory"]
    F -->|"not there, mode 0"| H["null; the name stays for a later try"]
    F -->|"not there, mode 1"| I["TFile(name, recreate) and it joins gROOT"]
```
