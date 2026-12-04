---
title: "Three traps when an engine moves to a sibling package"
kind: "gotcha"
summary: "Moving engine code to a sibling package breaks module-string trust guards, ruff --fix deletes underscore re-exports, and mypy can't see through sys.modules aliases."
tags: [extraction, ruff, mypy, shims, supply-chain, components]
created: "2026-12-01T16:02:20.334Z"
updated: "2026-12-01T16:02:20.334Z"
---
Moving engine code out of `src/xrdroot` into a sibling package (pyntuple, pyminuit, pyformula) breaks three things that static grep finds only if you know to look for them, and ruff's `--fix` can silently undo one of the repairs.

```text
before:  xrdroot.rntuple.envelope  ──  the class lives here
after:   pyntuple.envelope         ──  the class lives here
         xrdroot.rntuple.envelope  ──  sys.modules alias, one line

   xrdroot code importing THROUGH the alias ── mypy: "has no attribute"
   xrdroot code importing pyntuple directly ── mypy: fine
   vectorrows' "__module__ == 'xrdroot.jagged'" guard ── now false
   compression's "from pyntuple.compress import _lz4" ── ruff --fix deletes it
```

## The module-string guards follow the class

`src/xrdroot/pyroot/rdf/vectorrows.py` and `masknative.py` validate that `Jagged.__init__` comes from a trusted module **by literal string** (`__module__ == "..."`). After moving the class, the check rejects the genuine class until the string is updated — and the failure looks like a supply-chain refusal, not a missing update. Grep for the OLD dotted name in string literals when a class moves: `rg '"xrdroot\.jagged"' src`.

## Ruff's autofix deletes underscore re-exports

A shim module (`xrdroot.compression`) that re-imports a private helper from the new home (`from pyntuple.compress import _lz4`) is an "unused import" by ruff's lights, and `ruff check --fix` **silently deletes it**, breaking every `from xrdroot.compression import _lz4` downstream. Always write private re-exports in the explicit form — `from pyntuple.compress import _lz4 as _lz4` — which ruff treats as a deliberate re-export and keeps; then re-run the affected suites after any `--fix` pass.

## Mypy cannot see through `sys.modules` aliases

`xrdroot/rntuple/envelope.py` is a one-line alias (`sys.modules[__name__] = pyntuple.envelope`) because `from .envelope import FOOTER` must keep working. Runtime is fine; **mypy resolves the file's own (now empty) namespace** and reports dozens of `has no attribute` errors for every consumer. The fix is to point the *writer's* imports straight at the new package (`from pyntuple.envelope import FOOTER, HEADER`) rather than through the alias — the alias stays for external importers, and internal code doesn't lean on what mypy can't see through.
