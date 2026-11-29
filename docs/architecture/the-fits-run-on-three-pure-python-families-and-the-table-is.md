---
title: "The fitting table lists only the family that exists, and MINOS is implemented"
kind: "architecture"
summary: "backends lists only minuit2; the iminuit-shaped Minuit facade with MINOS (offsets, sqrt(errordef) scaling) is on main at e82fd55e with 29 tests at 100 % line and branch."
tags: [fitting, minuit, backends, minos, pure-python]
created: "2026-11-29T23:18:55.949Z"
updated: "2026-11-29T23:45:01.864Z"
---
`xrdroot.fit.backends` lists **only the family whose engine exists** — `minuit2`, supplied by `pyminuit2` (or its older in-flight name `iminuit2`). `minuit1` and `fumili` are not in the table: they were listed before either module was written, which made `missing()` report two engines nobody could install and made every refusal read as if the whole programme were broken. They rejoin with their modules, not before.

```mermaid
flowchart LR
  A["xrdroot.fit.backends<br/>FAMILIES = {minuit2}"] -->|"require('minuit2')"| B["pyminuit2"]
  A -.->|"refused by name"| C["minuit1, fumili, ceres"]
  D["xrdroot.fit.pureminuit<br/>Minuit facade"] -->|"migrad / hesse / minos"| B
```

## MINOS, implemented and pinned

`src/xrdroot/fit/pureminuit.py` (on `main`, `e82fd55e`) is iminuit's `Minuit` surface over the pure-Python Minuit2, and `tests/test_fit_pureminuit.py` covers it: **29 tests, 100 % line and branch** (278 statements, 48 branches, none partial), ruff and mypy clean, `tests/test_fit_backends.py` alongside at 100 %.

Two details matter and are pinned:

- `MnMinos` returns parameter **values**, so the facade subtracts the centre to give iminuit's **offsets**, each `Merror` carrying `lower`, `upper`, `is_valid`.
- The interval is an offset at a fixed one-sigma rise, so it scales by `sqrt(errordef)`; the covariance, being a variance, scales by `errordef`.

Against iminuit on 5 000 events in `gaus` (`h.fit("gaus", "E Q")`):

| engine | Constant | Mean | Sigma |
|---|---|---|---|
| iminuit | −6.911, 6.957 | −0.014528, 0.014570 | −0.010821, 0.010818 |
| facade | −6.996, 6.872 | −0.014357, 0.014741 | −0.011077, 0.010562 |

`minos()` with no name does every free parameter and skips fixed ones.

## What still keeps the flip off

`fit/minuit.py` still imports the compiled `iminuit`, because one MIGRAD pass of the engine cannot leave a pathological start (amplitude `-3.3e6`, χ² `1.03e13` → ends at 19838 with `IsValid()` true): `_search` only halves, `_settled`'s EDM is satisfied by a tiny metric, and a growth-step patch breaks 4 of `src/pyminuit2`'s 56 oracle-pinned tests. That fix belongs to that package's owner, with its fixtures.

## Commands

```bash
PYTHONPATH=src python -c "from xrdroot.fit import backends; print(backends.installed(), backends.missing())"
PYTHONPATH=src python -c "
from xrdroot.fit import pureminuit
f = pureminuit.Minuit(lambda p: (p[0]-2.0)**2, [0.0], name=('a',)).migrad(); f.minos('a')
print(f.values, f.errors, {k: (v.lower, v.upper) for k, v in f.merrors.items()})"
python -m pytest -q tests/test_fit_backends.py tests/test_fit_pureminuit.py   # 41 tests, 100 % both
```
