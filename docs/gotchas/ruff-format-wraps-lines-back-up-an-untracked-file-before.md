---
title: "Ruff format wraps lines; back up an untracked file before touching it"
kind: "gotcha"
summary: "Never sed-wrap source lines — ruff format owns wrapping, and an untracked file is the only copy (git checkout restores nothing): copy it aside before any surgery, then format, hand-fix, and re-run its tests."
tags: [ruff-format, line-wrapping, sed, untracked-files, lint, tooling-damage]
created: "2026-12-20T04:36:30.169Z"
updated: "2026-12-20T04:36:30.169Z"
---
Wrapping over-long lines in a hand-written test file with `sed` and a Python
script broke its syntax twice in a row — first an orphaned `) -> None:` from
a multi-line signature, then doubled closing parens where the script split a
`repr(...)` call — and because the file was *untracked* (a cut-off lane's
new test), `git checkout --` had nothing to restore: the mangled bytes were
the only copy. The repair was `ruff format` plus two hand edits at the exact
broken lines, then a full re-run of the file's 43 tests before landing.

```text
the order that works on an untracked file with lint debt
ruff check --fix --unsafe-fixes  (imports, unused names — the safe bulk)
ruff format                     (line lengths, wrapping — not a script)
hand edit                       (only what the formatter cannot parse)
pytest the whole file           (the gate: 43 passed before the commit)
```

## The rule

Never script line surgery on source with `sed` or a regex splitter: a
formatter owns that job, and a script that half-matches produces parse
errors in places the diff preview does not show. And before *any* surgery
on an untracked file, copy it aside — `cp FILE FILE.bak` — because
`git checkout --` restores nothing that was never committed; the untracked
file is the only copy in existence. (This turn's damage and repair:
`tests/test_pyroot_ntuple_serialize_meta.py`, parse errors at 534:86 and
457:1 caught by `ruff format` itself, fixed and re-verified green before
commit `01510835`.)
