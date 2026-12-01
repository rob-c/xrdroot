---
title: "Eight of the nine missing surfaces already exist; four methods do not"
kind: "discovery"
summary: "TClass, TMethod, TProfile2Poly, TTreeFormula, MnUserParameterState/MnApplication all already resolve — the real gap is four methods: TMethod.GetNargs/GetListOfMethodArgs, SetBinPolygon/BinAt/Slice, Compile, Minimize/Value/Minimizer."
tags: [api-coverage, minuit2, reflection, trees, hists]
created: "2026-11-30T07:36:53.479Z"
updated: "2026-11-30T07:36:53.479Z"
---
Eight of the nine "missing" surfaces already exist; the real gap is **four methods**, and the api-coverage dump was never measuring them. `TClass`, `TMethod`, `TProfile2Poly`, `TTreeFormula`, `MnUserParameterState`, `MnApplication` and `MnUserCovariance` all resolve in `xrdroot.pyroot` already — the dump counts ROOT's dictionary, which lists template and internal families a Python kit has no counterpart for.

```bash
PYTHONPATH=$PWD/src python -c "
import xrdroot.pyroot as R
for cls, names in ((R.TProfile2Poly, ('SetBinPolygon','BinAt','Slice')),
                   (R.TTreeFormula, ('Compile','EvalInstance')),
                   (R.MnApplication, ('Minimize','Value','Minimizer')),
                   (R.TMethod, ('GetNargs','GetListOfMethodArgs'))):
    print(cls.__name__, 'missing:', [n for n in names if not hasattr(cls, n)])"
```

```mermaid
flowchart LR
    A["api-coverage: nine surfaces missing"] --> B["getattr(R, name).__module__ on each"]
    B --> C["TClass/TMethod -> pyroot/core/reflection.py"]
    B --> D["TProfile2Poly -> pyroot/th2poly.py"]
    B --> E["TTreeFormula -> pyroot/trees/formula.py"]
    B --> F["MnUserParameterState/MnApplication/MnUserCovariance -> pyroot/minuit2"]
    C --> G["real gap: TMethod.GetNargs, GetListOfMethodArgs"]
    D --> H["real gap: SetBinPolygon, BinAt, Slice"]
    E --> I["real gap: Compile"]
    F --> J["real gap: MnApplication.Minimize, Value, Minimizer"]
```

## The exact gaps, measured

| class | present | missing |
|---|---|---|
| `TClass` | `GetName`, `GetMethodAny`, `GetListOfMethods` | — |
| `TMethod` | `GetName` | `GetNargs`, `GetListOfMethodArgs` |
| `TProfile2Poly` | `Fill`, `GetBinContent` | `SetBinPolygon`, `BinAt`, `Slice` |
| `TTreeFormula` | `EvalInstance`, `GetNdata`, `GetNdim` | `Compile` |
| `MnUserParameterState` | `Params`, `Errors`, `Covariance`, `IsValid` | — |
| `MnApplication` | `State` | `Minimize`, `Value`, `Minimizer` |

Four methods to add, not nine classes to write — and `THnSparseD`, `TSystem`, `TRint` and `TPluginManager`, the four that geniunely were absent, landed in `cb702088` and `cd781bc5`.

## The rule

`getattr(R, name, None)` first, `hasattr` on the specific methods second. A class being imported from ROOT's dictionary means nothing about what a macro can call on it, and a class existing in the kit means nothing about whether the method the dump implies is there.
