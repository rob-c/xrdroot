---
title: "The summary line, not the tree, is what asks for the work again"
kind: "gotcha"
summary: "A decision doc's front-matter summary is the index's face: the body was updated and the summary never was, so the index kept telling an unfinished story about finished work — and the same ask arrived three times."
tags: [docs, front-matter, summary, index, decision-doc]
created: "2026-12-01T09:59:55.279Z"
updated: "2026-12-01T09:59:55.279Z"
---
The unification decision asked for itself three times. The body of `docs/decisions/unify-the-four-drawing-paths-on-the-picture-layer.md` was rewritten when rows 2 and 4's substance landed — all four rows, commits named. The front-matter `summary:` never was: it still said two rows landed and "the branch's implementations stayed on the branch". The summary is the docs index's face — the index rebuilt around it — so the recorded project state kept announcing unfinished work while the tree was finished, and the same instruction arrived again.

```text
the tree:      all four rows landed, commits named in the body
the body:      rewritten with the second landing       ✓ true
the summary:   still the FIRST landing's story          ✗ "two rows stayed on the branch"
the index:     carries the summary, not the body        → "unfinished" is what everyone reads
the ask:       "implement it fully NOW" — a third time
```

## What happens

A reader (or an agent, or an operator) consults the index before the doc: the summary is the one line it carries. When the summary contradicts the body, the summary wins — it is what says the work is undone, and an undone-looking decision gets re-asked, regardless of the tree being finished and the body naming the commits.

## What to do

Update the front matter in the same commit as the body, always: the fix was one line (`266fe19b`), and the summary now says what the body says — all four rows on main. Treat a stale summary as a defect, not trivia. And when an ask arrives for work believed done, audit every claim against the tree before touching anything: run each row's promise (`plot(R.TH1D)` by every backend, `painter.paint(..., backend=)`, `Pad.picture()`/`plot(backend=)`, `pads.deep`/`page`, `CanvasWindow.SetRendering`) — all held at the tip. Run the touched modules' coverage with the FULL canvas family: a focused file list makes `canvas/model.py` and `plot/build.py` look below 100 per cent when the byte-comparison suite is what covers them (487 statements, 94 branches, 521 tests, all at 100 with the family included).
