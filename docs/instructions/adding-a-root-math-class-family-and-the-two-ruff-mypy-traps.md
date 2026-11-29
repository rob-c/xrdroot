---
title: "Adding a ROOT::Math class family, and the two lint traps that cost time"
kind: "instruction"
summary: "Wire a maths class through the module, maths.py and FAMILIES; PLC0415 is off (RUF100) and a ClassVar dict cannot be re-annotated in a subclass."
tags: [maths, mathmore, survey, ruff, mypy, wiring]
created: "2026-11-29T17:19:53.673Z"
updated: "2026-11-29T17:19:53.673Z"
---
Adding a family of `ROOT::Math` classes takes three edits: the module that implements them, one import in `src/xrdroot/pyroot/core/maths.py` (the `ROOT.Math` namespace *is* that module), and, for a class that lives at the top of `ROOT` rather than under `.Math`, one name in `FAMILIES` in `src/xrdroot/pyroot/core/__init__.py` — `_gather` copies every family's `__all__` into the namespace, so a class in neither place is invisible to `ROOT.<name>` **and** to the survey, which then reports it missing however good the code is.

```text
src/xrdroot/pyroot/core/mathsmore.py   the classes + their __all__
        |                             (__all__ is what maths re-exports)
        v
maths.py:  from .mathsmore import *  /  from .mathsmore import __all__ as _mathmore
           __all__ = [... , *_mathmore]          <- ROOT.Math.<name>
        |
        v
core/__init__.py FAMILIES = (..., "mathmore", ...)  <- ROOT.<name>, for a top-level class
```

```bash
python tools/maths_survey.py --library MathMore           # what answers now
python tools/maths_survey.py --missing --library MathMore # the queue
python tools/maths_survey.py --json tools/maths_baseline.json && git add tools/maths_baseline.json
```

## Two lint facts that cost real time here

- `PLC0415` (import outside the top level) is **not** enabled in this project's ruff config, so a `# noqa: PLC0415` after a function-local import is reported by `RUF100` as an unused directive. Write the local import bare.
- A `DEFAULTS: ClassVar[dict[str, Any]] = {...}` on a base class cannot be re-annotated in a subclass: mypy says "Cannot override instance variable with class variable". Annotate it once on the base, and override with a plain assignment plus `# noqa: RUF012`.

`mathsmore.py` (MathMore's non-engine classes) and `minuit.py` (`TMinuitMinimizer`, `TLinearMinimizer`, `TFitter`) are the worked examples.
