---
title: "A page that says nothing is revived, not asked the same question again"
kind: "decision"
summary: "When a snapshot gets no answer, GLView.picture() pings the page: an answered page has its plot purged and redrawn, a page that cannot answer a ping is rebuilt with a profile of its own, and every wait is clamped to one 30 s budget."
tags: [glviewer, plotly, webengine, webgl, timeout, picture, decision]
created: "2026-12-05T21:07:11.000Z"
updated: "2026-12-05T21:07:11.000Z"
---

A snapshot that gets no answer at all is not a snapshot to ask for again: `Plotly.toImage` on a
WebGL (3-D) plot either settles in well under a second or never settles, and the second asking of
a page that has stopped running JavaScript is answered by the same silence. So `GLView.picture()`
treats a silence and a refusal differently. A refusal is posted back with its reason and asked
again at once, as before. A silence is a page to mend: the page is pinged with `1 + 1` through
`runJavaScript`, an answered page has its plot purged and the same scene drawn into a new `div` -
a fresh WebGL context - and a page that does not answer even the ping is replaced by a new view,
a new page and a profile of its own, with its scene, settings and camera put back.

```mermaid
flowchart TD
    P["picture(w, h, kind)"] --> D["deadline = now + 30 s"]
    D --> A["ask the page: xrd.snapshot(...)"]
    A -->|"a picture"| S["write the file"]
    A -->|"a refusal"| R["ask once more at once"]
    A -->|"silence"| Q{"does '1 + 1' run?"}
    Q -->|"yes"| L["purge the plot,<br/>draw the scene into a new div"]
    L -->|"drawn"| A
    Q -->|"no"| B["new view, new page,<br/>a profile of its own"]
    B -->|"drawn"| A
    A -->|"silence again"| E["Error in TGLViewer::SavePicture"]
    R --> E
```

## What follows from it

- `PICTURE_TIMEOUT` (30 s) is the budget for the whole of `_snapshot`, and `_budget(deadline, t)`
  clamps every wait inside it, so the askings, the ping, the reload and the rebuild together
  cannot outlast ROOT's own 30 s wait for a picture. `SNAPSHOT_TIMEOUT` (10 s) is one asking,
  `PING_TIMEOUT` (5 s) is the ping, `REVIVE_TIMEOUT` (10 s) is the drawing after either.
- The reload replaces the plot's `div` rather than purging it in place: a new element has no
  inherited listeners, and the scene is drawn into it with the camera the old one had.
- The rebuilt page gets a `QWebEngineProfile` of its own, so it has a process of its own: a page
  made again to replace a page whose renderer has wedged cannot share that renderer. The profile
  is held until `close()`, because deleting it while its page still exists is a Qt warning and a
  crash waiting to happen.
- The page that went quiet is *silenced* first (`ViewerPage.silence`) and deleted only after the
  new one has drawn. Its late `drawn`/`done` events would otherwise be counted as the new page's,
  and deleting a view with a script still in flight wedges the page that replaces it - observed
  here as a new page that never draws at all.
- `SavePicture` therefore returns a picture after a stalled `toImage` on macOS CI, where the same
  two tests failed twice with "the page did not answer within 10 s" from one xdist worker.
