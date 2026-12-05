---
title: "A page failure must be posted back, not left to a timeout"
kind: "decision"
summary: "The GL viewer's page posts a 'picture' event carrying ok/reason/ticket for every snapshot outcome, so a rejected toImage returns at once instead of hanging out the 30 s wait."
tags: [glviewer, plotly, webengine, timeout, picture]
created: "2026-12-05T20:20:30.296Z"
updated: "2026-12-05T20:20:30.296Z"
---
A snapshot asked of the viewer's page either succeeds or posts a `picture` event saying it failed and why; Python waits for that event, not for a timeout, so a rejected `Plotly.toImage` costs milliseconds instead of the whole 30 s wait. The page's only words to Python are the console lines the `QWebEnginePage` hears, so any failure a page can suffer must be posted back: a promise rejection left unhandled is a silent hang. Each asking carries a ticket and the page keeps its picture under it, so a slow answer to an earlier asking cannot be taken for this one's.

```mermaid
sequenceDiagram
    participant P as GLView.picture
    participant V as Python page
    participant J as viewer.js
    P->>J: xrd.snapshot(w, h, kind, ticket)
    J->>J: Plotly.toImage(plot, asked)
    alt made
        J-->>V: xrd: {"event":"picture","ok":true,"ticket":n}
        V-->>P: xrd.pictures[n] is the data URL
    else refused or no plot
        J-->>V: xrd: {"event":"picture","ok":false,"ticket":n,"reason":...}
        V-->>P: reason, ask once more
    end
```

## What follows from it

- `xrd.snapshot(width, height, format, ticket)` posts `{event: "picture", ok: false, ticket, reason}` for a missing plotly.js, an undrawn plot, a synchronous throw, a rejection, and an empty URL; success posts `ok: true`.
- `GLView._snapshot` gives the whole picture one 30 s budget (`PICTURE_TIMEOUT`): each asking gets `SNAPSHOT_TIMEOUT` (10 s) of it, clamped by `_budget`, then prints `Error in <TGLViewer::SavePicture>: <reason>` and gives up with `False`. Two 30 s waits would outlast the harness's 120 s timeout, which is why the budget is the picture's, not the asking's.
- The asking is guarded in the script it sends: a page whose `xrd` has not appeared yet posts "the page has no script yet" instead of throwing where Python cannot hear it.
- A page that says nothing at all is not asked the same question again: it is pinged, its plot is reloaded, and failing that it is rebuilt - see [A page that says nothing is revived, not asked the same question again](a-page-that-says-nothing-is-revived-not-asked-again.md).
