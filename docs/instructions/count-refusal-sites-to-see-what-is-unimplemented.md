---
title: "Count refusal sites to see what is unimplemented"
kind: "instruction"
summary: "`rg -c 'UnsupportedFeatureError' src/xrdroot` shows 173 raise sites in 16 modules — the fastest inventory of what xrdroot knows it refuses; api-coverage finds the classes that raise nothing."
tags: [inventory, unsupported, ripgrep, coverage, roadmap]
created: "2026-11-29T15:57:03.719Z"
updated: "2026-11-29T15:57:03.719Z"
---
The in-code refusal inventory is one `rg` away and is the fastest answer to "what is unimplemented": **173 `UnsupportedFeatureError` raise sites** across `src/xrdroot`, concentrated in 16 modules. Code that silently does not exist is invisible here — that is what `python -m tools.tutorials api-coverage` is for.

```bash
# counts per module, worst first
rg -c 'UnsupportedFeatureError' src/xrdroot | sort -t: -k2 -rn | head -20
# the sentences themselves, deduplicated
rg -N -A3 'UnsupportedFeatureError' src/xrdroot --no-filename \
  | rg -o '"[A-Z][^"]{20,110}"' | sed 's/^"//;s/"$//' | sort -u
rg -c 'UnsupportedFeatureError' src/xrdroot | wc -l     # 173
```

```mermaid
flowchart LR
    A["what is unimplemented?"] --> B["rg -c UnsupportedFeatureError src/xrdroot"]
    B --> C["173 raise sites, 16 modules"]
    A --> D["python -m tools.tutorials api-coverage"]
    D --> E["classes the tutorials need but that do not exist"]
    C --> F["named refusals: FITSIO filters, RDF string columns, HypoTestInverter, RNTuple fields, histv7 bins"]
```

## The measured concentration

| module | sites | refuses |
|---|---|---|
| `fitsio/rowfilter.py` + `fitsio/__init__.py` | 5 | CFITSIO column/binning filters, `TFORM X` bit columns, unknown `TFORM` |
| `rdf/functions.py`, `rdf/values.py` | 4 | string-valued `Define`/`Filter`, `DefinePerSample`, `DefaultValueFor`, Spark backend |
| `pyroot/graphics/images.py` | 3 | `TASImage` from a file or made to a size |
| `roofit/io/stream.py`, `variables.py`, `data.py` | 4 | persisted proxy state, ascii/`writeToFile` paths |
| `merging/relocate.py` | 2 | re-keying objects the merger cannot relocate |
| `roostats/inverter.py`, `inverterlimits.py` | 2 | `HypoTestInverter` expected limits and result interpolation, `BayesianCalculator` nuisance integration, `LikelihoodIntervalPlot` |
| `rntuple/fields.py` | 1 | field types not yet written |
| `pyroot/histv7/*` | 2 | ROOT 7 bin types, `TProfile2Poly` slicing/writing |

## What no `rg` will show

Subsystems absent outright — Eve/`TEve*`, `TPythia8`/`TPythia6`, Qt and `TGuiBuilder`, X11/OpenGL/SYCL/CUDA backends, `TWebCanvas`, `TRint`/`TPython`, the `TSocket` family, ROOT's radionuclide decay data, parallel geometry — plus named classes `TTask`, `TMultiLayerPerceptron`, `THnSparseD`, `TSpider`, `fopen`, `gVirtualX`, `ROOT.Numba`. Those need the API-coverage report, because a missing class raises nothing at all.
