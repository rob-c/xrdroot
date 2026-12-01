---
title: "The session's gVirtualX name and the engine's registry name are two names for one system"
kind: "discovery"
summary: "ROOT's gVirtualX answers its class name (\"TVirtualX\" in batch) while the engine's registry needs the implementation's name (\"batch\") — translate at the pyroot seam, not inside the engine."
tags: [gvirtualx, window-system, seam, graphics, naming]
created: "2026-12-01T16:10:40.524Z"
updated: "2026-12-01T16:10:40.524Z"
---
ROOT's session-level `gVirtualX->GetName()` and the engine's registry name are two different names for the same window system, and pinning them to one value breaks the other side's tests. The fix is a seam, not a choice.

In ROOT, the batch `gVirtualX` is the base `TVirtualX` itself — nothing was plugged in — so the session answers the class name; a plugged-in backend answers its own name ("qt" here). But `xrdroot.canvas.virtualx`'s registry needs the implementation's name ("batch", "qt") because `set_virtual_x(previous.GetName())` round-trips it.

## What each side pins

`tests/test_pyroot_parallel.py` pins `ROOT.gVirtualX.GetName() == "TVirtualX"` in batch. `tests/test_gui_and_html.py` pins `BatchVirtualX().GetName() == "batch"` — the registry key — and `gui/window.py` restores the previous window system by exactly that name when a window closes.

## The seam

`pyroot/graphics/virtualx.py` wraps the engine's live session proxy in `RootVirtualX`, whose `GetName()` answers `"TVirtualX"` while `IsBatch()` holds and the implementation's name otherwise, delegating everything else through. The engine's proxy and its instances keep the registry names, which the engine tests and the GUI's save/restore read.

```text
ROOT.gVirtualX (RootVirtualX)   ──GetName──> "TVirtualX" | "qt"
        │ delegates
canvas.virtualx.gVirtualX (_Current) ──GetName──> "batch" | "qt"
        │ chooses
BatchVirtualX().GetName() == "batch"   (registry key, set_virtual_x round-trips it)
```

## What the first attempt got wrong

Changing the engine proxy's `GetName` to answer "TVirtualX" broke `set_virtual_x(previous.GetName())` — the registry was handed "TVirtualX", which it refuses. The wrapper's module must also keep the engine proxy under a private alias (`_session_virtual_x`), or rebinding `gVirtualX` at module level makes the wrapper delegate to itself and recurse.
