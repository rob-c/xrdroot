---
title: "ruff --fix with a narrowed --select strips legitimate noqa comments"
kind: "gotcha"
summary: "ruff --fix with a narrowed --select strips legitimate noqa comments (RUF100 judges them unused), silently re-breaking the next full lint"
tags: [ruff, noqa, lint, ruff-fix, gate]
created: "2026-12-02T12:25:03.629Z"
updated: "2026-12-02T12:25:03.629Z"
---
`ruff check --fix --select I001,F401,RUF100` on a tree whose files carry
`# noqa: E501`/`E712`/`F403` comments deletes them: under a narrowed
`--select`, RUF100 judges a noqa for an unselected rule "unused" and the fix
removes it, so the next full `ruff check src tests tools` fails on lines that
were deliberately suppressed. This bit twice in one session: ~20 existing
files in `tests/` and `src/xrdroot/` lost legitimate suppressions, and freshly
generated `# noqa: F811`/`E402` annotations on wrapper modules were stripped by
the same mechanism.

```text
full select:  E501 noqa on a line  ->  RUF100 sees E501 firing  ->  noqa kept
narrowed:     E501 noqa on a line  ->  E501 not selected        ->  "unused"
                                          -> --fix deletes it   ->  next full
                                             run fails on that line
```

## The rule

Never run `ruff --fix` with a `--select` narrower than the project's rule set
(the `select` in `[tool.ruff.lint]`). Auto-fixes are safe only with the full
configuration:

```bash
.venv/bin/ruff check src tests tools <every engine tree> --fix   # full select
```

If a fix is wanted for one rule family only, apply it without `--fix`
(`ruff check --select X` reports; edit by hand), or run the full-select fix and
accept that it fixes everything it can.

## Repair, when it has already happened

The noqas live in git, so the repair is diff-driven: for every file in
`git status`, read the `HEAD:` blob, and for each line carrying `# noqa:` find
the working-tree line with the same content modulo the comment, and restore it.
Two traps in that repair:

- Match the *whole* line, not the comment: the same bare text can occur many
  times in one file (every `"""` terminator), and a first-match restore puts
  the noqa on the wrong one — the `tests/test_roofit_decays.py` docstring lost
  its `# noqa: E501` to a `"""` three hundred lines up.
- A noqa narrowed by the fix (`# noqa: E402, F401` reduced to
  `# noqa: F401`) still *contains* "noqa", so a "restore where absent" pass
  skips it; grep for multi-code noqas whose code list shrank and re-add the
  dropped codes by hand.
