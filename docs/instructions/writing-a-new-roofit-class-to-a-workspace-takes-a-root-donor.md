---
title: "Writing a new RooFit class to a workspace takes a ROOT donor plus a compare projection"
kind: "instruction"
summary: "To add workspace I/O for a RooFit class: ROOT donor, schema-test donor list, regenerate layouts.py, a wnodes method, a models maker, and graph.py transient fields."
tags: [roofit, workspace, io, layouts, compare]
created: "2026-12-04T21:09:02.930Z"
updated: "2026-12-04T21:09:02.930Z"
---
Adding workspace I/O for a RooFit class is five edits, and the last is the one that bites: a workspace written back is projected field by field, and an engine object holding a compiled Python closure has no persisted counterpart, so `compare` refuses the whole file until that state is declared transient.

```mermaid
flowchart LR
  A["ROOT 6.40.04 writes tests/data/NAME.root"] --> B["DONORS in test_roofit_write_schema.py"]
  B --> C["tools/roofit_write_schema.py -> io/layouts.py"]
  C --> D["wnodes.Nodes._model + member method"]
  D --> E["models.py @maker"]
  E --> F["graph.py *_TRANSIENT for derived state"]
  F --> G["compare(native, written) == []"]
```

## The five steps

1. Write a donor with ROOT 6.40.04 (`~/.local/root-oracle/bin/python`, `RooWorkspace("w").writeToFile(...)`) holding the class and what it needs; put it in `tests/data/`.
2. Add the donor to `DONORS` in `tests/test_roofit_write_schema.py` and run `python tools/roofit_write_schema.py <donors...> LAYOUTS`, where `LAYOUTS` is `src/pyroofit/io/layouts.py` in a clone of pyroofit; the committed file must be byte-identical to what the test regenerates.
3. Write the member records in `Nodes` (`pyroofit/io/wnodes.py`) and register the class in `Nodes._model`, or add a function to `WRITERS` in `pyroofit/io/wmodels.py`; a proxy's name is ROOT's member name without the underscore (`_actualVars` is the proxy `actualVars`).
4. Read them back with a `@maker` in `src/xrdroot/roofit/io/models.py`; refuse a member you cannot honour (a non-empty `_binnings`, say) rather than dropping it.
5. For derived state, add it to a `*_TRANSIENT` set in `src/xrdroot/roofit/io/graph.py` (`RooFormula`'s `text`, `used`, `_compiled`), or `compare` fails with "Comparing persisted workspace state of type function is not implemented".

## Objects beside the workspace

Datasets, fit results, frames, sets and lists written on their own go through the same records: `RECORDS` in `pyroofit/io/wworkspace.py` names the maker for each class. Their donors are `tests/data/roofit-write-objects-6.40.root` and `roofit-write-histfactory-6.40.root`, both made by ROOT from `tests/data/roofit_write_objects.C`. What a frame draws that is not RooFit's (a histogram, a pave, an arrow) is written by the host through the provider `roofit.drawn_record`.

## Checking it

`tests/test_roofit_formula_var_io.py` has the shape: values read back against ROOT's numbers, then `compare(native, made, Tolerance()) == []` after writing ROOT's own file back.
