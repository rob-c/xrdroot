---
title: "HS3 round-trips a workspace through JSON"
kind: "instruction"
summary: "RooJSONFactoryWSTool writes/reads HS3 JSON for five basic PDFs (commit 26a176f6); watch infinite bounds needing null, RooUniform's `xs`, and getMin/getMax naming."
tags: [roofit, hs3, json, workspace, api-coverage]
created: "2026-11-29T17:47:02.589Z"
updated: "2026-11-29T17:47:02.589Z"
---
RooFitHS3 is `src/xrdroot/roofit/hs3.py` now: `RooJSONFactoryWSTool` turns a `RooWorkspace` into the HS3 JSON document ROOT's own interface defines and builds the objects back from one, with `RooFit::JSONIO`'s `Exporter`, `Importer`, `ExportKeys` and `ImportExpression` beside it. Committed `26a176f6`.

```bash
python -c "
import xrdroot.pyroot as R, json
from xrdroot.roofit.hs3 import RooJSONFactoryWSTool
ws = R.RooWorkspace('w','w')
for e in ('x[0,10]','mu[5]','s[1]'): ws.factory(e)
ws.factory('Gaussian::g(x,mu,s)')
text = RooJSONFactoryWSTool(ws).exportJSONtoString()
back = R.RooWorkspace('back','back'); RooJSONFactoryWSTool(back).importJSONfromString(text)
print([p.GetName() for p in back.allPdfs()], back.obj('mu').getVal())
"
pytest -q tests/test_roofit_hs3.py     # 16 passed, 100 % of hs3.py
```

```mermaid
flowchart LR
    A["RooWorkspace"] --> B["RooJSONFactoryWSTool.exportJSONtoString"]
    B --> C["metadata / distributions / domains / parameter_points"]
    C --> D["importJSONfromString"]
    D --> E["variables + PDFs rebuilt in a workspace"]
```

## The three details that decide whether it round-trips

| detail | what happens if ignored |
|---|---|
| a bound that is infinite must be written as `null` | `json.dumps` emits `-Infinity`, which is not JSON and no other reader accepts |
| `RooUniform` keeps its observables in a list named `xs`, not `x` | the export raises `AttributeError: 'RooUniform' object has no attribute 'x'` |
| `RooRealVar`'s range is `getMin()`/`getMax()`, not `GetMin()`/`GetMax()` | `AttributeError` on the first variable written |

## What round-trips, and what refuses

Five PDFs cross: `RooGaussian`, `RooExponential`, `RooPolynomial`, `RooChebychev`, `RooUniform` — listed in `TYPES` with their HS3 type names and argument order. Anything else (`RooPoisson` and the rest) is refused with a sentence naming the class this tool cannot write; an unknown type in a document is refused naming the types it can build. `cleanWS` refuses on a `RooWorkspace`, which cannot drop what it holds, and drops everything on one that can.

## Wiring

`"hs3": ["RooJSONFactoryWSTool"]` in `src/xrdroot/roofit/registry.py` puts the tool in the namespace, and `RooFit.JSONIO` is attached in `src/xrdroot/pyroot/roofit/commands.py` so the `::` path the coverage report walks resolves. A base `Exporter`/`Importer` refuses rather than pretending, and `error()` is annotated `NoReturn` so the type checker narrows after a refusal.
