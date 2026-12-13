---
title: "HS3 round-trips a workspace through JSON"
kind: "instruction"
summary: "RooJSONFactoryWSTool writes and reads the HS3 documents ROOT 6.40.04 does, byte for byte; the tool is pyroofit's hs3 package, checked against ROOT's own output."
tags: [roofit, hs3, json, workspace, api-coverage]
created: "2026-11-29T17:47:02.589Z"
updated: "2026-12-13T12:00:00.000Z"
---
RooFitHS3 is the engine's `pyroofit.hs3` package; `src/xrdroot/roofit/hs3/` holds its shims. `RooJSONFactoryWSTool` turns a `RooWorkspace` into the HS3 document ROOT 6.40.04 writes for it, and builds the objects back from one, through `RooFit::JSONIO`'s exporters, importers, export keys and factory expressions.

```bash
python -c "
import xrdroot.pyroot as R
ws = R.RooWorkspace('w','w')
for e in ('x[0,10]','mu[5]','s[1]','Gaussian::g(x,mu,s)'): ws.factory(e)
text = R.RooJSONFactoryWSTool(ws).exportJSONtoString()
back = R.RooWorkspace('back','back'); R.RooJSONFactoryWSTool(back).importJSONfromString(text)
print([p.GetName() for p in back.allPdfs()], back.obj('mu').getVal())
"
pytest -q tests/test_roofit_hs3.py
```

```mermaid
flowchart LR
    A["RooWorkspace"] --> B["RooJSONFactoryWSTool.exportJSONtoString"]
    B --> C["distributions / functions / domains / data / likelihoods / analyses / parameter_points / misc"]
    C --> D["importJSONfromString"]
    D --> E["variables, functions, PDFs, data, ModelConfigs and snapshots in a workspace"]
```

## How the document is ROOT's

| detail | what happens if ignored |
|---|---|
| every section is a list of objects with a `name`, not a table by name | ROOT's reader refuses the document |
| keys are sorted, and a whole number of a double keeps its `.0` | the text differs from ROOT's though the content does not |
| a bound that is infinite is written as `null` | `-Infinity` is not JSON and no other reader accepts it |
| an exponential's `c` is written as a generic `..._exponential_inverted` function, marked `roofit_skip` in `misc` | the standard's exponential falls where RooFit's rises |
| HistFactory's channels are written as `histfactory_dist`, with samples and modifiers | the model is a web of helper functions nobody else can read |

## What is refused

A class with no exporter is refused in a sentence that names it and the classes known; ROOT leaves it out of the document and says so on the error stream alone. `RooRealIntegral`, `RooSpline`, `RooLegacyExpPoly` and `RooTFnBinding`, a formula's own `axes`, and `sanitizeWS` are refused too. A type in a document that no importer knows raises ROOT's own error.

## Where things are

`pyroofit/hs3/tool.py` is the tool; `reading.py` and `writing.py` its two halves; `forms.py` and `shapes.py` the standard's simple densities; `samples.py`, `channels.py` and `channelwriter.py` HistFactory's; `jsonio.py` the registries. `tests/reference/hs3.json` in that repository holds ROOT's documents, made by the macros beside it. The release a document is stamped with comes from the host through the `root.release` provider.
