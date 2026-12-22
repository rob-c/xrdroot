---
title: "rg -rn silently replaces matches with 'n'; busybox git worktree add fails on slashed branch names"
kind: "gotcha"
summary: "rg -rn/-rln are rg's --replace flag — matches print as 'n'/'ln' and mangle output; busybox git worktree add needs mkdir -p for slashed branch names."
tags: [rg, git, busybox, flags, output-mangling]
created: "2026-12-21T04:31:45.306Z"
updated: "2026-12-21T04:31:45.306Z"
---
The busybox drop-ins of `rg` and `git` parse flags that bite when a habit from GNU tools carries over. `rg -rn PATTERN` is not "recursive with line numbers" — `-r` is rg's **replace** flag, so `-rn` replaces every match with the literal text `n` and `-rln` replaces it with `ln`. Several outputs in one session were silently mangled this way: `from xrdroot.pyroot import TSpectrum` printed as `from xrdroot.ln import TSpectrum`, and `gObjectTable` appeared as `ln` or `n` — which sent diagnosis down a wrong path until the source files were read directly. rg needs no recursion flag at all: write `rg -n PATTERN` (or `rg --line-number`), and when a call's output shows an identifier that is a single letter or two, suspect the replace flag and re-read the file with `read` before believing it.

The git drop-in has its own quirk with `worktree add -b name/with/slash`: it names the administrative directory under `$GIT_COMMON_DIR/worktrees/` after the branch, slashes included, and does not mkdir -p the intermediate directories — `git worktree add -b fix/tutorials /tmp/xr-tut main` fails with "failed to make directory '.git/worktrees/fix/tutorials': No such file or directory" until `mkdir -p .git/worktrees/fix` is run first. The worktree then registers and works normally.

## Correct spellings

```text
rg -n PATTERN          line numbers, no replacement
rg -l PATTERN          files with matches
git worktree add -b fix/tutorials /tmp/xr-tut main   (after mkdir -p .git/worktrees/fix)
```
