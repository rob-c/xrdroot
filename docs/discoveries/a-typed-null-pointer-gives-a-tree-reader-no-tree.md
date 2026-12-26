# A typed null pointer gives a tree reader no tree

The translator hands a C++ cast null such as `(TTree*)nullptr` to a call as a typed null-pointer object, not as Python `None`. `TTreeReader` must treat both that object and PyROOT's `MakeNullPointer` as no tree, so `SetTree` leaves `GetTree()` empty and the status at `kEntryNoTree` instead of trying to wrap the null as a tree.

## What it needs

- `_tree_of` checks for `xrdroot.pycxx.runtime.objects.NullPointer` and `xrdroot.pyroot.core.objects._NullPointer` before wrapping a non-name tree.
- A reader told either null pointer reports `GetTree() is None`, `GetEntryStatus() == kEntryNoTree`, and `IsInvalid() == True`.
- The `TTreeReaderBasic.ErrorProbing` gtest exercises the translator's `(TTree*)nullptr` spelling.
