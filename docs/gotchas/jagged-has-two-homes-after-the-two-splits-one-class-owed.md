---
title: "Jagged has two homes after the two splits, one class owed"
kind: "gotcha"
summary: "Two parallel splits each moved Jagged — pyntuple.jagged and pyformula.jagged are both live on main, the RNTuple reader yields one and tree branches the other, until a shared pyrows package unifies them."
tags: [jagged, pyntuple, pyformula, extraction, rows, divergence]
created: "2026-12-01T17:08:35.441Z"
updated: "2026-12-01T17:08:35.441Z"
---
Two parallel splits moved `Jagged` twice, and main currently carries **two rows classes**. pyntuple's extraction put the class in `pyntuple/jagged.py` (my doc `the-ntuple-reader-and-the-dataframe-are-their-own-packages-now.md` still says so); the pyrandom/pyquaf/pyformula split later put a copy in `pyformula/src/pyformula/jagged.py` and rewired `xrdroot.jagged` as a wrapper over **that** one. So today `xrdroot.rntuple` — aliased to pyntuple's reader — yields `pyntuple.jagged.Jagged`, while `xrdroot.tree` branches yield `pyformula.jagged.Jagged`: structurally identical, not one class, and an `isinstance` check, `pyformula`'s expression binding, or a `concatenate` across the two sees them as strangers. The pyrandom architecture doc already names the cure: a future `pyrows` package that both engines re-export, which also removes core's need for pyformula.

```text
main today:
  xrdroot.rntuple → pyntuple.jagged.Jagged   (the reader's rows)
  xrdroot.tree    → pyformula.jagged.Jagged  (branches, expressions)
  xrdroot.jagged  → wraps pyformula's        (the door points at one of them)
                   ↑ the other door points at the other — two homes, one class owed
```

## What to do

Nothing is broken on main's gates — the two classes never meet inside one code path, which is exactly why the components checker and the suites stay green — but any new code that mixes RNTuple columns with tree branches or formula expressions will hit the seam. Until `pyrows` exists, write such code against the *interface* (content + offsets), not the class, or pick the reader the rest of the pipeline uses. Whoever builds `pyrows` should make both engines re-export it and delete both copies; `pyntuple.convert`'s `awkward_list`/`arrow_list` and `pyformula.jagged.convert_with` then both install into the one class.
