---
title: "rf401, rf402 and rf513 are one parameter-split feature"
kind: "instruction"
summary: "rf401, rf402 and rf513 share one missing feature — splitting a PDF tree over a RooCategory; write the split before the SIMCLONE/EDIT rule parser."
tags: [roofit, rf513, rf401, rf402, simwstool, workspace]
created: "2026-11-29T15:41:48.869Z"
updated: "2026-11-29T15:41:48.869Z"
---
`rf401`, `rf402` and `rf513` are one missing feature, not three: a **parameter/observable split over a `RooCategory`**, applied as a recursive transform to a PDF tree. `RooSimWSTool::build` performs the split directly for rf401/rf402; rf513 drives the same operation from a `SIMCLONE:`/`EDIT:` rule string. Build the split first, the rule parser last.

```bash
ROOTS=/Users/rcurrie/src/.xrdroot-scratch/rootsrc
ls "$ROOTS/tutorials/roofit" | grep -E '^rf(401|402|513)'     # confirm the sparse checkout has them
PYTHONPATH=$PWD/src python -m tools.tutorials run \
    --tutorials "$ROOTS/tutorials" \
    --oracle-prefix /Users/rcurrie/.local/root-oracle --xrdroot-src $PWD/src \
    --out ~/.cache/xrdroot-runs/rf-split --only 'roofit/rf513'
```

```mermaid
flowchart TD
    A["rf401 / rf402: RooSimWSTool.build()"] --> C["split a PDF tree over a category"]
    B["rf513: SIMCLONE / EDIT rules"] --> C
    C --> D["per-state clones + per-state parameter proxies"]
    D --> E["simultaneous PDF keyed by state name"]
    E --> F["compare printed workspace with ROOT 6.40.04"]
```

## The three things that can be silently wrong

| decision | why it changes the answer |
|---|---|
| which parameters are shared vs split | changes the PDF's norm set and the file written |
| how category state labels map to object names | changes the clone names ROOT prints |
| simultaneous-PDF component ordering | changes `RooSimultaneous`'s written layout |

None of them is visible without comparing against the oracle, which is why a blind implementation is worse than a refusal: the tutorial would "pass" against nothing.

## Where the code goes

`src/xrdroot/roofit/io/layouts.py`, `wnodes.py`, `links.py` hold the workspace-object model; the split belongs with the proxy/PDF algebra rather than in the tutorials' compatibility layer, so rf401, rf402 and rf513 share it. Add the `SIMCLONE:`/`EDIT:` parser only after the direct split passes on rf401/rf402, so syntax and semantics are not debugged together.
