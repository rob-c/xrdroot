---
title: "pyminuit2 is pure Python; its oracle is a hand-built CLI, and xrdroot's fits still use iminuit"
kind: "discovery"
summary: "pyminuit2 imports only stdlib and ships no compiled artefact; its C++ oracle is a hand-run build.sh the tests never invoke, and xrdroot's own fits still call the compiled iminuit extension."
tags: [pyminuit2, minuit2, oracle, c, compiled-extension]
created: "2026-11-29T21:21:06.376Z"
updated: "2026-11-29T21:21:06.376Z"
---
`pyminuit2` itself is pure Python — its only imports are `math`, `dataclasses` and `typing`, there is no `ctypes`/`cffi`/`subprocess` in it, and no `.so`/`.pyd`/`.dylib` exists anywhere under `src/`. The C++ that exists is a hand-built verification oracle under `src/pyminuit2/oracle/`, and the test suite never compiles or runs it: `tests/test_pyminuit2_oracle.py` just `json.loads` the recorded `oracle/minuit2-standalone.json`.

```mermaid
flowchart LR
  A["xrdroot fit layer<br/>fit/minuit.py"] -->|"import iminuit._core<br/>(compiled C++)"| B["iminuit 2.33.0<br/>_core.*.so"]
  C["pyminuit2<br/>pure Python"] -.->|"imported only by<br/>src/pyminuit/core.py"| D["pyminuit<br/>(in flight)"]
  E["oracle/build.sh<br/>clang++ by hand"] --> F["oracle/minuit2-standalone.json"]
  F -->|"json.loads, no compile"| G["tests/test_pyminuit2_oracle.py"]
  C -->|"numbers compared"| G
```

The C++ boundary that remains is elsewhere: `xrdroot`'s own fitting layer still reaches the compiled extension — `src/xrdroot/fit/minuit.py:45` (`import iminuit`), `:59` (`import iminuit._core`), `:275` (`from iminuit._core import MnContours`), and `src/xrdroot/roofit/fitting/minimizer.py:26`. In this venv that is `iminuit` 2.33.0 with `_core.cpython-311-darwin.so`. Only `src/pyminuit/core.py:22` imports `pyminuit2` at all, so answering "does Minuit go through C++?" needs the caller named.

## The oracle is not what the architecture note describes

`docs/architecture/pyminuit2-is-a-pure-python-minuit2-verified-against-a-standalone.md` describes `pyminuit2/oracle/CMakeLists.txt` plus `mit2_oracle.cxx` and a `python -m pyminuit2.oracle.record` recorder writing `tests/data/*.json`. None of those exist. What exists is `oracle/build.sh` (clang++, sources = ROOT's `math/minuit2/src/*.cxx` minus the `Fumili`/`Minuit2Minimizer`/`NumericalDerivator` units), `oracle/oracle.cxx`, a 20-line `oracle/stubs/Math/Util.h` for the one ROOT utility Minuit2 uses (`TimingScope`/`EvalLog`), and fixtures recorded in `oracle/minuit2-standalone.json` beside the source, read by the test with a plain `json.loads`.

## How to check it from a clone

```bash
rg -n "^(from|import) |ctypes|cffi|subprocess" src/pyminuit2/__init__.py   # three stdlib lines
fd -e so -e pyd -e dylib . src                                            # nothing
rg -n "import iminuit|from iminuit" src                                   # the C++ boundary, in fit/
```
