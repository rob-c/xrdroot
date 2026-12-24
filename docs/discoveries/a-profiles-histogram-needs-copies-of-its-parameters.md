---
title: "A profile's histogram needs copies of its parameters, not the live ones"
kind: "discovery"
summary: "RooProfileLL.createHistogram must give its plot copy cloned parameters of interest, or bin centres re-evaluate the live likelihood and the surface is a wedge instead of ROOT's plane; pyroofit v2.3.6 does this."
tags: [roofit, profile-likelihood, createhistogram, rs401d, pyroofit, rendering]
created: "2026-12-24T12:48:20.384Z"
updated: "2026-12-24T12:48:20.384Z"
---
A profile likelihood's `createHistogram` must fill each bin from a copy of the profile whose parameters of interest are copies too, or every bin centre re-evaluates the live likelihood and the surface comes out a valley instead of the flat plane ROOT draws. pyroofit v2.3.6 clones the parameters of interest into the plot copy; before that, `rs401d_FeldmanCousins.py`'s pad 3 was a sharp wedge against ROOT's flat surface.

## What ROOT does, and what we did

`RooProfileLL::createHistogram` delegates to `RooAbsReal::fillHistogram`, which per bin clones the plotted variables at the bin centres (`RooAbsReal.cxx` :944–1100) and calls `SetBinContent` with `result`. The profiled likelihood inside that copy is kept at the minimum the copy found, so with nothing moving it is constant: the drawn surface is a plane.

`pyroofit.fitting.profile.RooProfileLL.createHistogram` built its copy as
`RooProfileLL(self._name, self._title, self._nll, list(self._obs))` — the copy shared the *original*
`_nll` and `_obs` objects, so the bin centres moved the live likelihood. The docstring claimed
"a copy with parameters of its own" while the code gave it none. The fix mirrors `_plotted_copy()`,
which already cloned `_param_abs_min`, `_obs_abs_min` and the detached parameters for `plotOn`:

```python
copy._obs = copy._list_proxy("paramOfInterest", [p.clone(p.GetName()) for p in self._obs])
```

## How the flat target was established

The cached harness oracle `3.png` for this tutorial (34668 bytes) is a comb of 1600 spikes, but a
**fresh** oracle run does not reproduce it: the full-flow probe dumped ROOT's own 1600 bin contents
as essentially all zeros with a single 6.3494e-08 corner, and drawing exactly that grid back in ROOT
gives a plane at the base with one spike — not a comb. Three ROOT probes pinned the rendering rules:

| histogram | ROOT z range | ROOT draws |
|---|---|---|
| every bin 6.3495e-08 | `[min,max]` degenerate, expanded about the value | flat plane mid-box, dotted grid |
| every bin 6.3495e-08 except one at 0 | `[0, 1.1×max]` | plane at the top, one drop-to-zero spike |
| oracle's own grid (zeros + one 6.3494e-08) | `[0, 1.1×max]` | plane at the base, one spike |

So ROOT's `surf` style for a constant field is what xrdroot already draws, and the comb in the cached
PNG corresponds to neither the grid ROOT produces today nor any of the three. The stale cache entry
was deleted and the oracle re-run.

```mermaid
flowchart LR
    prof[RooProfileLL live] -- createHistogram --> copy[plot copy]
    copy -- v2.3.5: shared _nll and _obs --> wedge[bin centres move the live NLL<br/>sharp wedge]
    copy -- v2.3.6: cloned POIs --> flat[constant = nll_min - absMin<br/>flat plane, ROOT's surface]
```
