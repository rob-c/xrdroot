A standard container deep-copies the class values it holds — the C++
ownership a `map<int,TH1F>` gives its `second` — and a pyroot wrapper
whose directory is an open file cannot be copied: build the histogram with
`TH1::AddDirectory(0)`, which is what ROOT's own tests do before they fill
one.

## What happens otherwise

`m[1] = h` on a kit map goes through `containers.py::_held`, which
`copy.deepcopy`s the value so the container owns its own copy as C++ would.
Deepcopying a pyroot `TH1F` pickles the wrapper's state, and a histogram
registered with a directory — the default, and any made inside a
`TFile.Open(..., "RECREATE")` block — drags the open file's buffered writer
into it:

```
TypeError: cannot pickle '_io.BufferedWriter' object
```

`roottest/root/io/cpp11Containers`'s own tests begin with
`TH1::AddDirectory(0)` before they fill their maps of histograms, so the
assignment there copies a histogram no directory owns and the fill works.
A test that wants the same round trip does the same thing first; the
translated C++ keeps the call and the kit honours it.

The engine objects — `xrdroot.Histogram` and friends — copy fine, so the
engine-level writer never meets this: it is a pyroot-wrapper concern only.
