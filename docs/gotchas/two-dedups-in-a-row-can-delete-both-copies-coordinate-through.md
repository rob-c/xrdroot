---
title: "Two dedups in a row can delete both copies: coordinate through the commit message"
kind: "gotcha"
summary: "Two sessions deduplicating the same merge leftover each deleted the other's survivor, leaving only the calls - check git log for two same-shaped fix commits before deduping, and never race the session that has a fresh fix commit on a file"
tags: [multi-session, shared-checkout, merge, dedup, ci, landing, collaboration]
created: "2026-12-04T08:43:00.544Z"
updated: "2026-12-04T08:43:00.544Z"
---
When several sessions work the same shared checkout and all of them push to
main, a merge leftover that two sessions both notice gets "fixed" twice, and
the two fixes can cancel: in cuts.py, a merge of two independent splits of
`_written` left two same-named helpers, and two sessions each committed a
dedup that deleted the helper they saw as the duplicate — each expecting the
*other* copy to survive. The merged result kept only the calls: `_written`
referenced `_polygon` and `_numbers`, neither defined, and mypy (name
resolution) plus every cut test failed on CI while each session's local tree
had been green before its own push.

```text
session A: deletes _polygon  (expects session B's copy to survive)
session B: deletes _polygon  (expects session A's copy to survive)
merge:     both land -> _written calls _polygon -> NameError, mypy no-redef or F821
```

## The rule

Before deleting an apparently-duplicated definition, check whether the two
copies came from the same merge on both sides: `git log --oneline -- FILE`
showing two same-shaped fix commits from two sessions minutes apart is the
signature. When it is, the dedup must delete exactly one copy and say which
survives in its message ("one _polygon in cuts.py, the sibling's _numbers
kept"), and a session that lands after a dedup commit should re-run the
fast gates on the merged file — ruff catches the missing name in seconds —
before pushing, because the other session's dedup may have landed in
between.

## The wider lesson: landing into a moving main

A landing session pushes into a main that other sessions keep advancing, so
"run the gates, commit, push" becomes a loop: fetch, merge (usually a
two-file delta), quick gates on the merged result, push — until
`git rev-list --count origin/main..HEAD` reads zero — and then watch CI,
expecting the superseded runs to show as cancelled (the workflow's
concurrency group cancels them). Each new CI failure layer was real and
fixable in this loop: the clean-install wrapper import, the component
isolation origins, the NumPy-2 repr of scalars inside generated cut text,
`np.trapz` removed in NumPy 2, one uncovered guard, an NPath limit crossed
by the fix itself, and the double dedup. What remains red at the time of
writing is three headless-Linux rendering tests owned by a session still
mid-loop on them: on a shared checkout, fix your own layer and leave the
file the other session has a fresh fix commit on alone — racing it is how
the double dedup happened.
