---
title: "Read the component graph with one command"
kind: "instruction"
summary: "`python tools/components.py graph` prints all eighteen components with module counts and dependencies; check/isolate enforce the lower-never-imports-higher rule."
tags: [components, architecture, imports, gate]
created: "2026-11-28T23:01:07.027Z"
updated: "2026-11-28T23:01:07.027Z"
---
`python tools/components.py graph` prints the whole component graph in one screen, which is the fastest way to answer "what is under xrdroot and what may it import" — the eighteen components, their module counts and their dependencies, straight from `[tool.xrdroot.components.ownership.*]` in `pyproject.toml`.

```bash
python tools/components.py graph                              # the graph, one line per component
python tools/components.py check                              # every import, lazy ones included
python tools/components.py isolate cppstd core pycxx pycint   # fresh-process import isolation
python tools/components.py isolate pycxx --tests pycxx        # the translator, with no ROOT importable
```

```mermaid
flowchart LR
    cppstd --> core --> hist --> io
    io --> rdf
    core --> geom --> graphics
    hist --> graphics
    io --> roofit
    roofit --> roostats --> histfactory
    hist --> tmva
    cppstd --> pycxx
    pyroot --> pycint --> cppyy
    app["app (CLI)"]
```

## What the graph says at a glance

`cppstd` (27 modules) depends on nothing; `core` (43) only on it; `hist` (65) on core; `io` (48) on core and hist; then the engines fan out — `rdf` 23, `geom` 11, `graphics` 67, `roofit` 175, `roostats` 36, `histfactory` 15, `tmva` 83, `spectrum` 32, `fits` 5 — and the ROOT-facing layers sit on top: `pyroot` 297, `pycint` 40, `cppyy` 4, `app` 29. `pycxx` (70) hangs off `cppstd` alone, because the translator must know no library past the standard one.

## The rule a new module must obey

A lower component never imports a higher one. When an engine needs something from above, return plain data, take a callable, or register a provider in `xrdroot.plugins` — as `roofit` does for the current directory instead of importing `pyroot`. `tools/components.py check` is what turns that from a convention into a gate, and it counts **1070 source modules, 12783 imports, 0 undeclared** on the current tree.
