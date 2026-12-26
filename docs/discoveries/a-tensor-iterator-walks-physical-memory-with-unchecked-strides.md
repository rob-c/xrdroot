A TMVA `RTensor`'s `operator()` and iterator both work from the tensor's stored `fStrides`, not from a fresh stride table for its shape. A slice therefore keeps the source strides and moves `fData` to the slice's first element; indexing is unchecked, so a column-major slice can legally be asked for an index outside its shape as long as the computed offset stays in memory.

## What follows for the wrapper

- `operator()` computes `sum(index * fStrides)` and reads the flat storage directly; Python's NumPy view indexing would raise for the out-of-bounds reads `SliceColumnMajor` expects, so `pytmva.tensor.RTensor` now addresses its owning flat buffer through those strides.
- An iterator walks the physical memory order: it unravels its global index using the tensor's shape and layout, then indexes through the view's original strides. Its `__deref__` must expose `_position` so pycxx's `held` reads through it.
- `TMVA::Experimental::Internal::ComputeIndicesFromGlobalIndex` is spelled `Internal::...` inside `using namespace TMVA::Experimental`; the translator renders it as `ROOT.Internal`, so xrdroot exposes it there.
