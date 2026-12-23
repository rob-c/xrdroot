---
title: "A venv copy of uncommitted engine work, and the probe checkout that strands commits"
kind: "gotcha"
summary: "pip uninstall can destroy the only copy of an uncommitted engine state, and probe checkouts can strand engine commits off-branch — check reflog and venv pointers before declaring a measurement flip irrecoverable."
tags: [pip, venv, pyrootfile, pycxx, uncommitted, stranded-commit, rntuple, endian]
created: "2026-12-21T19:44:55.877Z"
updated: "2026-12-21T19:52:16.202Z"
---
The shared measurement venv (`/Users/rcurrie/src/xrdroot/.venv`) carried a **non-editable** pyrootfile install made at 01:00 from the engine tree while it held work-in-progress; a later `pip install -e <tree> --no-deps` **uninstalled it first**, destroying the only instance of those exact bytes (no wheel in pip's cache, no APFS snapshot, no other venv). That is a real hazard and the rule below stands — but the first diagnosis blamed `ntuple_endian`'s lost PASS on it, and that was wrong.

```mermaid
flowchart LR
    P[pycxx fixes: DTYPES + byte_of signedness] -->|committed on detached HEAD| S[stranded by a probe checkout]
    S -->|cherry-picked back| B[gtree-wave2 20a82e4]
    E[ntuple_endian 4/4] -->|actually needed| P
    E -.not.-> V[destroyed pyrootfile copy]
```

What endian actually needed was the pycxx engine half of the wave's byte work: the `<cstdint>` spellings in `DTYPES` and `byte_of`'s declared-signedness read, which a mid-diagnosis `git checkout` of an older engine commit for an A/B probe had moved off-branch — the commit existed in the object store but no branch pointed at it, and every measurement in between ran a venv whose editable path followed the *branch*, not the commit. The recovery was `git cherry-pick` of the stranded commit back onto `gtree-wave2` (now `20a82e4`), after which endian passes on a fully committed state.

## The rules

- Before any `pip install`/`pip uninstall` into the shared measurement venv, read `dist-info/direct_url.json`; a plain directory copy of a dirty tree is the only instance of those bytes — back it up first (`cp -r site-packages/<pkg> /tmp/<pkg>-salvage`).
- During A/B probes in the engine worktree, end on the branch you started from (`git checkout <branch>`) and check `git log` matches before trusting any measurement — the venv's editable path follows the working tree, and a probe checkout silently re-bases every later run on the older state.
- An unexplained PASS/FAIL flip in a venv-driven measurement is more often a stranded commit or a venv pointer than lost data: check `git reflog` for commits not on any branch before declaring anything irrecoverable.
