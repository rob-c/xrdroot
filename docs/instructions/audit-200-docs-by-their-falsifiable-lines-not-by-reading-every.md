---
title: "Audit 200 docs by their falsifiable lines, not by reading every paragraph"
kind: "instruction"
summary: "Extract the lines of every doc that name a path, command, class or number, check each against the tree, and keep a full read for the docs whose title asserts a state — 15 false claims hid behind 147 swept-but-unread docs."
tags: [docs, audit, verification, baselines, archive]
created: "2026-11-29T04:15:37.514Z"
updated: "2026-11-29T04:15:37.514Z"
---
Auditing 200 docs by reading them all is two days of context; auditing them by their falsifiable lines is one pass. A doc can only be wrong where it names something checkable — a path, a `file.py:NNN`, a command, a class it calls missing, a number — so extract those lines from every doc, then check each one against the tree. On 2026-11-29 this found 15 false statements across 147 docs that a path/symbol sweep alone had passed.

## The extraction

```python
# keep only lines that can be false: digits, absence words, paths, versions, TODO/W0 tags
pat = r'\d|\bat this writing\b|\bnow\b|\bnot yet\b|\bdoes not\b|refus|missing|absent|W0-\d+|6\.40|/tmp/|\.py[:`]'
```

Strip the front matter, replace ```` ``` ```` blocks with `[code]`, keep each matching line (220 chars). The output for `docs/gotchas/` plus `docs/instructions/` was 1 061 lines — readable, and every line is a claim.

## What each extracted line is checked against

1. **A path** — does it exist? `tools/gen_infos.py` did not, and two docs made it the centre of their recipe.
2. **`file.py:NNN`** — is the file that long, and is the line the one quoted? (44 refs; all resolved, but 3 named files that had moved.)
3. **A command** — does the module, subcommand or flag exist? `python -m tools.tutorials unsupported` does; `why.py` in `~/.cache/xrdroot-runs` does not and is not in the repo.
4. **A name called missing** — `hasattr(ROOT, name)` in the project venv, plus `winfo.INFOS` for layouts. TGraphSmooth and RooCustomizer both exist, so `root.md`'s refusal lists were wrong.
5. **A number** — re-derive it from the committed artefact, never from memory: `tools/rootsuite/baseline.json`, `tools/tutorials/baseline.json`, `python -m tools.tutorials api-coverage`.

```mermaid
flowchart LR
    A["216 docs"] --> B["extract falsifiable lines"]
    B --> C{"what does it name?"}
    C -->|path / line ref| D["test -e, wc -l"]
    C -->|command| E["does the module or flag exist?"]
    C -->|class said missing| F["hasattr(ROOT, name), winfo.INFOS"]
    C -->|number| G["recompute from the committed baseline"]
    D --> H{"true?"}
    E --> H
    F --> H
    G --> H
    H -->|no| I["correct it, or retire it to docs/archive/ with the date"]
    H -->|yes| J["stamp updated: today"]
```

## What it does not find

A prose argument that is subtly wrong — a mechanism explained backwards, a cause attributed to the wrong layer. Those need the doc read. Budget a full read for the ~10 docs whose title asserts a state about the project ("does not exist yet", "needs a streamer first") and for anything an edit touches; the rest of the corpus is code rationale that only rots where it names something.
