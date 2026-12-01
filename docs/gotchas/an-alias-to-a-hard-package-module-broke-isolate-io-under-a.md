---
title: "An alias to a hard-package module broke isolate io, hidden by a cancelled CI run"
kind: "gotcha"
summary: "A merge with a cancelled CI run broke isolate io: rntuple's sys.modules aliases to pyntuple failed verify_origin until the contract learned hard-package alias targets."
tags: [components, isolation, alias, pyntuple, ci]
created: "2026-12-01T16:25:46.107Z"
updated: "2026-12-01T16:25:46.107Z"
---
A merge landed on main with its CI run cancelled, and it broke the `fresh component imports` gate on both platforms: `xrdroot.rntuple.checksum` — one of six modules the RNTuple extraction turned into `sys.modules[__name__] = pyntuple.checksum` aliases — failed `isolate io` with "Component isolation loaded xrdroot.rntuple.checksum from another source tree". The module the child imported was the pyntuple module (whose `__file__` is in the installed hard package), so `verify_origin`'s comparison against the alias stub's path could never pass. Nothing in the merge ever saw a completed CI run, so the red was invisible until the next push.

## What to do

Prove it on the unchanged tree first (`git worktree add /tmp/iso-parent <parent> && python tools/components.py isolate io`) — the failure reproduced on the parent commit, before any of my changes. The fix is in the contract, not the aliased files: a module alias may now name a module of a **hard package its owner declares** (`_names_hard_package` in `tools/component_contract/modulealiases.py`), validated at policy construction and verified at isolation by the loaded module's *identity* rather than its origin, because no source tree in the checkout can vouch for an installed package. The six rntuple aliases are declared in `pyproject.toml` with reasons.

```mermaid
flowchart LR
    stub[rntuple/checksum.py: sys.modules self = pyntuple.checksum] -->|import| installed[pyntuple.checksum, the hard package]
    child[isolate io child] -->|import_module| stub
    stub -->|returns| installed
    installed -->|__file__ not under the root| old[verify_origin: another source tree]
    installed -->|module identity is the target| new[verify_alias: identity, no origin]
    hard[io declares hard pyntuple] --> new
```

## The tell

A cancelled CI run is not a green run. After any merge onto main, the next push pays for whatever the cancellation hid — run the isolate chain (`python tools/components.py isolate cppstd core hist spectrum fits io rdf geom graphics roofit roostats histfactory tmva pycxx pyroot pycint cppyy app`) before pushing if the merge touched `src/`'s module layout at all.
