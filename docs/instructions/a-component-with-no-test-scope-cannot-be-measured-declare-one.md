---
title: "A component with no test scope cannot be measured — declare one first"
kind: "instruction"
summary: "Declare [tool.xrdroot.components.tests.<name>] before measuring a component: select files by their imports, run --cov=xrdroot over them, filter to the modules ownership lists, then isolate."
tags: [components, coverage, pyproject, io, measurement]
created: "2026-11-28T23:18:46.450Z"
updated: "2026-11-28T23:18:46.450Z"
---
A component can only be measured if `pyproject.toml` declares `[tool.xrdroot.components.tests.<name>]`; without it `tools/components.py isolate <name> --tests <name>` has nothing to run. `hist` and `core` had scopes, `io` **did not**, so its 32 modules had never been measured as a component at all — the project-wide 100 % coverage hid that, because other components' tests exercise io's code.

## Measure, then declare

```bash
# 1. which test files touch this component? (imports are the selection rule)
rg -l 'from xrdroot\.(tree|file|writer|streamers|chain|rntuple|scan|interp|known)\b' tests/test_*.py

# 2. what do those files leave unexercised? measure all of xrdroot, then read only this
#    component's rows - the modules it owns are listed in [tool.xrdroot.components.ownership]
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider -n 4 \
  $(cat /tmp/io_tests.txt | tr '\n' ' ') --cov=xrdroot --cov-report=term-missing > iocov.log 2>&1
```

Then declare the scope with the files that isolate (a file importing `pyroot` or another engine built on the component does not belong):

```toml
[tool.xrdroot.components.tests.io]
components = ["io"]
paths = ["tests/test_reference_readers_engine.py"]
support = ["tests/conftest.py", "tests/refmachine.py", "tests/rootrandom.py"]
confcutdir = "tests"
```

```mermaid
flowchart LR
    A["rg for imports"] --> B["pytest ... --cov=xrdroot"]
    B --> C["filter the report to ownership.io modules"]
    C --> D["declare [tool.xrdroot.components.tests.io]"]
    D --> E["components.py isolate io --tests io"]
```

## What the numbers were

Measured this way, io was **144** unexercised statements over **10** modules (2 860 tests), against the whole-suite figure of 100 %. Two of those modules — `known.py` 13 and `scan.py` 9 — closed with one crafted-record test file, leaving **123** over 8 (`chain.py` 44, `writer.py` 36, `interp.py` 19, `wtree.py` 16, then four at 2). That list, not a guess, is what the next round works from.
