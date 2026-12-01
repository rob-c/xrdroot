---
title: "pyrandom, pyquaf and pyformula are separate projects; xrdroot keeps the ROOT dialect over them"
kind: "architecture"
summary: "The three engines are now top-level projects with their own payloads; xrdroot keeps ROOT's dialect through six documented seams, and hatch/pytest/mypy/ruff/components plumbing carries the extra source trees."
tags: [extraction, pyrandom, pyquaf, pyformula, components, packaging, seams]
created: "2026-12-01T12:31:40.597Z"
updated: "2026-12-01T12:31:40.597Z"
---
Three engines now live in their own projects at the top of the checkout, each with its own `pyproject.toml`, `README.md`, `src/<name>/` and `tests/`: `pyrandom` (2,100 lines: the generators and distributions), `pyquaf` (900 lines: QAGS quadrature, Brent root finding and Brent minimisation) and `pyformula` (~3,000 lines: the expression lexer, parser, binder, evaluator and the `Jagged` rows type). What is left in `src/xrdroot/random`, `src/xrdroot/numerics` and `src/xrdroot/formula` is a wrapper per module: one `from <engine.module> import (...)` statement re-exporting every name the old module had, `as` itself, plus whatever ROOT's dialect adds. `xrdroot.jagged` is now such a wrapper too. Nothing above them changed: `from ..random import libm`, `from .formula.nodes import Ref` and `TRandom3(4357).rndm(3)` all still work, and the class `xrdroot.random.TRandom3` is a subclass of `pyrandom.MersenneTwister` rather than an alias, because ROOT's `rndm`/`rannor`/`poisson_d` spellings are methods it must carry.

## The five seams a host fills in

The engines import nothing of xrdroot and none of them names a ROOT class. Each thing ROOT's dialect needs is an extension point, and each is installed once, at import of `xrdroot.formula` or `xrdroot.jagged`:

| seam | in the engine | installed by |
|---|---|---|
| refusal type | `pyformula.errors.use_refusal(kind)`; every `errors.refuse(...)` raises `REFUSAL` | `src/xrdroot/formula/errors.py` installs `FormulaUnsupported(Unsupported, UnsupportedFeatureError)` |
| error class | `pyformula.errors.FormulaError(ValueError)` | `xrdroot.formula.errors.FormulaError` **is** that class, not a subclass, so `except` on either side catches the engine's raises |
| call names | `pyformula.functions.register(mapping)`, `FUNCTIONS`, `CASTS` | `src/xrdroot/formula/functions.py` adds `TMath::*`, `sq`, and ROOT's `*_t` typedefs for casts |
| functions a session adds | `pyformula.functions.LOOKUP` | set to the `lookup_loaded("formula.user_function")` provider in the same file |
| rows → Awkward/Arrow | `pyformula.jagged.convert_with(kind, make)` | `src/xrdroot/jagged.py` registers thunks that import `.library` lazily, which is what keeps the `pip install awkward` message |
| whole objects | `pyformula.whole.Whole` is a `Protocol` (`dims`, `member`, `owner`, `tested`) | `xrdroot.formula.objects.Whole` satisfies it structurally; nothing is registered |

```mermaid
flowchart LR
  subgraph engines["separate projects"]
    pyrandom["pyrandom"]
    pyquaf["pyquaf"]
    pyformula["pyformula"]
  end
  pyformula -->|"libm"| pyrandom
  subgraph host["src/xrdroot"]
    rnd["random/ (TRandom*, gRandom)"]
    num["numerics/ (BrentMinimizer1D, ROOT's stderr)"]
    frm["formula/ (TMath::, typedefs, select, objects)"]
    jag["jagged (one Jagged class, two converters)"]
  end
  rnd --> pyrandom
  num --> pyquaf
  frm --> pyformula
  jag --> pyformula
```

## The plumbing, which is what makes it work in one checkout

- `[tool.hatch.build.targets.wheel] packages` lists all four source trees, so the documented `pip install -e ".[dev,zstd]"` puts `import pyrandom` on the path as well as `import xrdroot`.
- `[tool.pytest.ini_options] pythonpath` adds `pyrandom/src`, `pyquaf/src`, `pyformula/src`, so a bare `pytest` in a fresh clone works with no install step at all.
- `[tool.mypy] mypy_path` lists the same three, and `packages` stays `["xrdroot"]`: the engines are strict-checked as libraries when they are imported.
- `[tool.ruff] src` lists them; the gate command still checks `src tests tools`, and the three projects are linted by adding their paths.
- `[tool.xrdroot.components.ownership.core].hard` gained `pyrandom`, `pyquaf`, `pyformula`; `.hist.hard` gained `pyformula` and `pyrandom`. One wart is documented there: core needs `pyformula` for `Jagged` alone, because a column reader and an expression must share one rows type. A future `pyrows` package would remove that edge.
- The provider declaration `formula.user_function` moved its `caller` from `xrdroot.formula.parser` to `xrdroot.formula.functions`, since that is where `lookup_loaded` is now called. `python tools/components.py check` fails with `provider-edge` if this is missed.

## What had to change in the host's own tests

Four assertions named ROOT in an engine message (`"not a function ROOT's formulas know"`, `"not one of ROOT's special names"`, `"a name ROOT's formulas know"`) and the messages now say "this language", because the sentence is the engine's and the engine is not ROOT's. The conditions asserted are unchanged. Three tests also monkey-patched implementation module globals (`trandom.uuid_bytes`, `tausworthe.uuid_bytes`, `TRandom1.engines`) which now live in `pyrandom`, so they patch `pyrandom.base`, `pyrandom.tausworthe` and `pyrandom.ranlux.Ranlux` instead — same behaviour, the module that owns it. And `TRandom1(1, 0).rndm(n)` reaching a mean past 2**62 now gets ROOT's advice from the wrapper: `pyrandom` raises `CountTooLarge(ValueError)` with no method name in it, and `_RootSpellings.poisson` catches it and says `poisson_d`.

## Checking any of it

```bash
python -m pytest -q pyrandom/tests pyquaf/tests pyformula/tests   # 77 tests, no ROOT needed
python -m pytest -q tests/test_random_generators.py tests/test_numerics.py tests/test_formula_language.py
python tools/components.py check
.venv/bin/python -m mypy && .venv/bin/python -m ruff check src tests tools
```
