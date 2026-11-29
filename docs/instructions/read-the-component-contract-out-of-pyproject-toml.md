---
title: "Read the component contract out of pyproject.toml, not the prose table"
kind: "instruction"
summary: "`[tool.xrdroot.components]` in `pyproject.toml` is the authoritative 18-component map (roofit depends on `io` there, not in the prose table); print it with tomllib and `python tools/components.py check`."
tags: [components, architecture, pyproject, boundaries, tomllib]
created: "2026-11-28T15:41:14.498Z"
updated: "2026-11-29T12:00:55.093Z"
---
The component table in `docs/components/index.md` is prose; the machine-readable truth is `[tool.xrdroot.components]` in `pyproject.toml`, and a fresh clone can print it without reading the file by eye.

```bash
cd /Users/rcurrie/src/xrdroot
.venv/bin/python -c "import tomllib,pathlib; c=tomllib.loads(pathlib.Path('pyproject.toml').read_text())['tool']['xrdroot']['components']; print(len(c['ownership']), list(c['ownership'])); print({k: len(v) for k, v in c['groups'].items()})"
.venv/bin/python -c "import tomllib,pathlib; c=tomllib.loads(pathlib.Path('pyproject.toml').read_text())['tool']['xrdroot']['components']['ownership']; [print(f'{n}: {len(e[\"modules\"])} modules depends={e.get(\"depends\")}') for n, e in c.items()]"
python tools/components.py check        # 1078 modules, 12943 imports, 0 undeclared
```

```text
[tool.xrdroot.components]
  ownership.<component> = modules[], depends[], hard[], optional[], exact[]   the 18 components
  groups.engines (13) / groups.facade (14)                                    names for @engines, @facade
  extensions[] (46)        an upward caller/point/provider/target, through xrdroot.plugins
  registrations[] (3)      a callback a lower component is handed once at import
  private_imports[] (2)    iminuit._core only, each with its reason
  dynamic[]                the importlib calls, scoped and justified
  tests.<component>        which test files belong to it
```

## What each key means

`ownership.<name>.modules` is the packages the component owns; `depends` is its allowed *direct component* imports (`@engines`/`@facade` expand the groups); `exact` names single modules a higher component may import from a lower one (`xrdroot.geom.paint` for `graphics`, `xrdroot` for `app`); `hard` and `optional` are the third-party imports it may make. A dependency is a permission, not a transitive grant: a component may only import what its own `depends` lists, which is what `tools/components.py check` enforces on every import, lazy ones included.

## Why not just read the prose table

The prose table lists fifteen rows because it groups the five analysis engines' docs; the map has eighteen entries, and the numbers move (46 extensions, 3 registrations, 13 engines, 14 facade members at this writing; 1078 modules and 12943 imports as `check` reports them). The two also differ in substance, not only in count: `pyproject.toml` gives `roofit` the dependency `["core", "hist", "cppstd", "io"]`, while the prose table's roofit row lists only core, hist and cppstd — so quoting the table would under-report what `xrdroot/roofit` may import. `check` also reports the declared private imports (`iminuit._core`, in `xrdroot/fit/minuit.py`) and would fail an undeclared one, so quoting the map is how a change is reviewed.
