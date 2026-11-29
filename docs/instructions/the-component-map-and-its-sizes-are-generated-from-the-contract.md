---
title: "The component map and its sizes are generated from the contract"
kind: "instruction"
summary: "`docs/components/map.md` draws the 18-component map and its size table, generated with `python tools/components.py sizes --markdown`; sizing found a stale owned module (`xrdroot.mathsformula`) that `check` could not see."
tags: [components, docs, sizes, map, contract]
created: "2026-11-29T12:18:20.274Z"
updated: "2026-11-29T12:26:26.884Z"
---
`docs/components/map.md` now holds the component map as a Mermaid diagram plus a size table per component, and both are generated from `[tool.xrdroot.components]` rather than retyped: `python tools/components.py sizes --markdown` prints the table (the plain form prints aligned columns for a terminal).

```text
$ python tools/components.py sizes --markdown | tail -3
| spectrum | 1 | 32 | 4097 | 3166 | ▉ 1.6% | 0 | 0 |
| cppyy | 1 | 4 | 457 | 316 | ▉ 0.2% | 0 | 0 |
| **total** | 103 | 1077 | 252650 | 198401 | 100% | 44 | 7295 |
```

## How the sizes are counted

For each component, `ownership.<name>.modules` is resolved to a file or a package directory inside `source` (`src/xrdroot`), then every `.py` file under it is counted: **Files**, physical **Lines**, and **Code** lines — non-blank, not starting with `#`. The **Tests** and **Test lines** columns count only the declared isolation scopes under `[tool.xrdroot.components.tests]`, which is why most components show zero: their tests live in `tests/` and are not attributed per component. `tools/component_contract/sizes.py` holds the counting; `measure(policy)` answers `list[Size]` and `markdown(sizes)`/`plain(sizes)` render it.

## The stale owned module it found

The first run refused to size anything: "the contract owns 'xrdroot.mathsformula', which is neither a module nor a package". `[tool.xrdroot.components.ownership.hist].modules` listed `xrdroot.mathsformula`, which does not exist — the module is `xrdroot.function.mathsformula`, already covered by `xrdroot.function`. Nothing noticed before because `tools/components.py check` only inspects files that exist; an owned name that names nothing is invisible to it. The entry is removed, and `measure` now raises on any owned module it cannot resolve, with a test (`test_a_component_owning_a_module_that_is_not_there_is_reported`) so the next stale entry fails loudly.

## What the numbers say

`pyroot` is the largest component (54 676 code lines, 27.6%) — one adapter per ROOT class — then `roofit` (24 141), `io` (18 129), `pycxx` (15 618), `hist` (14 248). The thirteen engines together are 145 k lines and the four facade/application components 41 k. `core` is 9 814 lines (4.9%) but every engine depends on it; `cppstd` (8 312) measures the C++ surface `pycxx` translates to, not ROOT.
