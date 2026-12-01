---
title: "Check for a concurrent writer before trusting a gate run or a commit"
kind: "gotcha"
summary: "A second agent editing this checkout masquerades as harness flakiness (phantom import errors, coverage at 0%); check fresh mtimes before committing, and never push mid-flight."
tags: [concurrent-writer, git, worktree, gates, flakiness]
created: "2026-12-01T12:18:06.393Z"
updated: "2026-12-01T12:18:06.393Z"
---
This checkout can have a second writer in it: a claude-code VSCode extension agent (or any other session) editing `src/xrdroot/` while another works in the same tree. Its symptoms look like harness flakiness: a full pytest run whose workers suddenly cannot import a package that is plainly installed ("cannot import name 'chain' from 'pyrandom' (unknown location)"), coverage listing modules at 0% that were fully covered the run before, and `git add <dir>` leaving files modified seconds later because their content changed between the add and the status.

## What to do

Before starting or committing a gate-verified batch, check the tree is not being written under you:

```bash
find src tools tests -name "*.py" -mmin -3   # anything touched in the last minutes
ps aux | grep -E "claude|copilot|cursor" | grep -v grep
```

And if a full-suite run fails in ways that contradict every isolated reproduction — an import that resolves, a covered module at 0% — check fresh mtimes before blaming the code, the harness or the machine.

## Why it matters here

The gates certify a *tree state*. A concurrent writer means the state the gates ran on is not the state the commit captures; `git add` of a directory can silently stage half-finished files from the other writer. The commit chain must stop before `git push` until the other writer is finished or moved to its own worktree (`git worktree add`), which is the project's own rule: one writer per worktree.

```mermaid
flowchart TD
    A[gate run looks flaky] --> B{files touched in the last minutes?}
    B -- yes --> C[a second writer is in the tree]
    C --> D[stop: do not add, commit or push]
    D --> E[wait for it, or move one writer to its own worktree]
    B -- no --> F[the failure is real - investigate the code]
```
