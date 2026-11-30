---
title: "A -k filter on \"rint\" drags in the TMVA network test that segfaults"
kind: "gotcha"
summary: "`-k \"system or rint or plugin\"` segfaults because \"rint\" matches test_tmva_learn_networks.py's \"prints\" test, which the gate already excludes; read the last PASSED line under -v to find it."
tags: [pytest, segfault, tmva, gate, triage]
created: "2026-11-30T13:51:15.984Z"
updated: "2026-11-30T13:51:15.984Z"
---
`pytest -k "system or rint or plugin"` segfaults (exit 139) because the substring **"rint"** matches `test_tmva_learn_networks.py::test_a_deep_network_asked_to_be_verbose_prints_the_options_it_parsed` — the TMVA deep-network test that the project already excludes from the first half of its two-part gate. It is not a `TRint`/`TSystem` failure, and nothing in `pyroot/core/systemsession.py` is involved.

```bash
# what actually crashes, in the order it runs
PYTHONPATH=$PWD/src pytest -v -p no:randomly -k "system or rint or plugin" tests/ 2>&1 \
  | grep -E "PASSED|Fatal" | tail -3
# tests/test_tmva_learn_networks.py::test_a_deep_network_asked_to_be_verbose_prints_the_options_it_parsed
# Fatal Python error: Segmentation fault
```

```mermaid
flowchart LR
    A["-k 'system or rint or plugin'"] --> B["substring match"]
    B --> C["TRint, TSystem, plugin tests — all pass"]
    B --> D["prints contains rint"]
    D --> E["test_tmva_learn_networks.py deep network"]
    E --> F["Segmentation fault, exit 139"]
    F --> G["already excluded from gate part 1 for this reason"]
```

## How to triage a segfault in this suite

Run with `-v -p no:randomly` in one process and read the **last PASSED line before `Fatal Python error`** — that names the test, which is what a `-n 4` run hides behind a worker exit. Per-file runs cannot find it: every file matched by the filter passed when run alone (the loop over 150 files exited cleanly), because the crash needs the state the earlier TMVA tests leave behind.

## The exclusion is not decoration

`pytest -q -n 4 --cov=xrdroot --ignore=tests/test_tmva_learn_networks.py --ignore=tests/test_pyroot_references.py` — that `--ignore` is the reason the gate's first half runs at all on this machine; `tests/test_tmva_learn_networks.py` is exercised in the second half alone. Any ad-hoc `-k` filter that picks up the word "prints", "string" or "sprint" drags it in and produces a segfault that looks like whatever else the filter matched.
