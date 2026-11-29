---
title: "Expand the GUI one row of names per commit, with coverage checked before it"
kind: "instruction"
summary: "pyroot/gui is gated at 100 % coverage, so add ROOT's GUI surface one small row of names per commit and run the coverage command before committing — batching three rows took 13→19 tutorials and had to be reverted twice."
tags: [gui, qt, coverage, batching, tutorials, gate]
created: "2026-11-29T13:53:38.078Z"
updated: "2026-11-29T13:53:38.078Z"
---
`src/xrdroot/pyroot/gui` is gated at 100 % line and branch, like the rest of the package. That makes expanding ROOT's GUI surface a different job from expanding anything else: each new widget or accessor is twenty to forty statements, and **every one of them must be exercised — including its Qt half — in the same commit that adds it**. On 2026-11-29 I learned this the expensive way. Three batches of small widgets took ROOT's GUI tutorials from 13 of 34 to 19, and all three had to be reverted: the batches left `--cov=xrdroot.pyroot.gui` at 94–97 %, the gate went red, and chasing it one pass at a time produced two *duplicate* `SetTitle`/`SetTextColor` definitions (re-adding a method that already existed), which coverage then reported as dead code.

## The rule

One commit per row of names, and the coverage command run before the commit, not after:

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q \
  tests/test_pyroot_gui_widgets.py tests/test_pyroot_gui_qt.py tests/test_pyroot_gui_members.py \
  --cov=xrdroot.pyroot.gui --cov-branch --cov-report=term-missing
# TOTAL ... 100 % — or do not commit
```

Then the check that the surface actually moved:

```bash
cd ~/src/.xrdroot-scratch/rootsrc/tutorials/visualisation/gui
for f in *.C *.py; do QT_QPA_PLATFORM=offscreen python -m xrdroot run "$f" >/dev/null 2>&1 \
  && echo "OK $f"; done | wc -l
```

```mermaid
flowchart LR
    A["a row of missing names<br/>(~6 methods)"] --> B["implement + tests"]
    B --> C{"cov(xrdroot.pyroot.gui)<br/>== 100 %?"}
    C -->|no| D["still red: finish the tests,<br/>do not start the next row"]
    C -->|yes| E["commit, then re-run the folder<br/>and count the OK lines"]
    E --> A
```

## What a red gate is telling you here

`--cov-report=term-missing` naming a method you just wrote usually means one of two things, and they are not the same fix: the method was never called by a test (write one), or the method was defined twice because your edit re-added it (delete the earlier one — the later definition wins and the earlier is dead code). The second shape looks like a coverage problem and is a merge-of-your-own-edits problem.
