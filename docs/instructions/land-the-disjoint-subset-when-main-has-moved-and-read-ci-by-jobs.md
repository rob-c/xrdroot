---
title: "Land the disjoint subset when main has moved, and read CI by its jobs"
kind: "instruction"
summary: "When main has diverged, land only `docs/**` and `tools/**` (provably green) and keep the code on a side branch; when pushes are frequent, read CI's per-job conclusions because a superseded run reports `cancelled`."
tags: [git, ci, push, docs, workflow]
created: "2026-11-29T13:58:19.156Z"
updated: "2026-11-29T13:58:19.156Z"
---
When this session's branch and `origin/main` have each rewritten the same modules, the way to get *something* onto main today is to land only the files the two sides never touched: here `docs/**` and `tools/**`, which cannot conflict with main's code and need no coverage. The code that diverged stays on a side branch, and the push goes through.

```mermaid
flowchart LR
  M["origin/main<br/>256 newer commits"] --> L["land branch<br/>= origin/main's tree"]
  B["backup/core-primitives-local<br/>this session's code"] -->|"only docs/** and tools/**"| L
  L --> G{"gates: ruff, mypy,<br/>components, mkdocs, pytest"}
  G -->|green| P["git rebase origin/main<br/>git push origin HEAD:main"]
  B --> S["side branch: the code<br/>waits for a per-file union"]
```

```bash
cd /Users/rcurrie/src/xrdroot
git fetch origin
git checkout -f -B land origin/main                      # main's tree, my code nowhere near it
git diff --name-only --diff-filter=ACMR $(git merge-base backup/core-primitives-local origin/main) \
    backup/core-primitives-local | grep -E '^(docs|tools)/' | xargs git checkout backup/core-primitives-local --
.venv/bin/python -m ruff check src tests tools && .venv/bin/python -m mypy
.venv/bin/python tools/components.py check && .venv/bin/python -m mkdocs build --strict
.venv/bin/python -m pytest -q -p no:cacheprovider -n 4 tests/ --no-cov   # 14 982 passed
git add -A && git commit -m "docs: ..." && git rebase origin/main && git push origin HEAD:main
```

## Why this works, and what it costs

A reduced landing is *provably* green: main's own tree plus files that reference nothing in main's code (`tools/` is not imported by the package, and `docs/` is not imported at all). The cost is that the features those tools measure are not on main yet - they wait on `backup/core-primitives-local`, and the reason is in `docs/gotchas/two-sessions-rewrote-the-same-modules-a-hunk-merge-cannot-land.md`.

## Reading CI when pushes are frequent

`git push` here is followed within seconds by another session's push, and GitHub **cancels** the in-progress run for a superseded commit. The run's `conclusion` is then `cancelled` even though every job that finished was green, so read the jobs rather than the run:

```bash
gh run list --limit 3 --json databaseId,status,conclusion,headSha
gh run view <id> --json conclusion,jobs --jq '.conclusion, (.jobs[] | "\(.name): \(.conclusion)")'
```

`cancelled` + `docs: success, distribution: success, lint: success, test (ubuntu-latest, 3.10..3.13): success` means the commit is fine and only the macOS job lost the race; `git merge-base --is-ancestor <sha> origin/main` confirms the commit actually landed before chasing a red run that belongs to someone else's commit.
