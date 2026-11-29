---
title: "An isolated component run has a coverage floor at the import boundary"
kind: "discovery"
summary: "hist's isolated run cannot reach 50 statements whose only path in is a TTree object from the higher io component; quote the floor and the whole-suite 100% together."
tags: [coverage, components, isolation, formula, tree]
created: "2026-11-28T22:52:58.469Z"
updated: "2026-11-28T22:52:58.469Z"
---
A component's **isolated** coverage run has a structural floor: any statement whose only path in goes through a *higher* component can never be exercised there, because the import graph forbids a lower component from importing an upper one. For `hist` that floor is exactly **50 statements**, all of them in `formula/select.py` (20), `formula/parser.py` (15) and `formula/loops.py` (15), and every one of them needs a `TTree`-side object - a branch's `leaf.title`/`length`/`is_jagged`/`typename`, a `Whole` learnt from a tree's objects, or a `Layout`/`Space` pair built from a real column. Trees are the `io` component, which sits **above** `hist`.

## Measure the floor, do not chase it

| run | `xrdroot.formula` | meaning |
|---|---|---|
| `tools/components.py isolate hist --tests hist` (980 tests) | 50 statements unexercised | the floor: paths through `io` are unreachable here |
| whole suite, `pytest tests --cov=xrdroot.formula` (14 839 tests) | `TOTAL 1805 0 528 0 100%` | every line and branch, `missing_lines []` per file |
| the gate, `--cov=xrdroot` | `TOTAL 128337 0 32228 0 100%` | nothing in the package is untested |

```mermaid
flowchart LR
    A["hist scope run"] -->|"may import only cppstd, core, hist"| B["formula/*.py"]
    C["io scope / whole suite"] -->|"may import hist too"| B
    D["TTree side: Branch, Whole, Layout"] --> B
    A -->|"cannot reach the tree-side arms"| E["50 statements: the floor"]
```

## How to use it

Quote the two numbers together, never the isolated one alone: "980 tests, 0 failures, 50 statements reachable only from `io`" is the honest sentence, and the whole-suite 100 % is what proves the code is exercised. `TODO.md` records the same distinction for the other components, and a future split of `hist` into its own project inherits the floor: the tree-side arms then belong to whichever project owns trees, and stay covered by its own run.
