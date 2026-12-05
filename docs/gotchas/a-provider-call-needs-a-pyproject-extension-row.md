---
title: "A provider call needs a pyproject extension row, or the components gate says provider-edge"
kind: "gotcha"
summary: "A new module calling xrdroot.plugins.lookup fails tools/components.py with [provider-edge] until its row is added to [tool.xrdroot.components].extensions."
tags: [components, plugins, providers, gates, pyproject]
created: "2026-12-04T16:58:22.461Z"
updated: "2026-12-04T16:58:22.461Z"
---
A pyroot module that reaches a higher component must declare the provider call in `pyproject.toml`, or `tools/components.py check` rejects it with `[provider-edge]` even though the import already goes through `xrdroot.plugins.lookup`.

`tools/components.py` records every `plugins.lookup`/`require` call as a *provider* edge, and calls it undeclared unless `[tool.xrdroot.components].extensions` has a row naming the caller module, the point, the provider component and the target `module:attribute`. Adding `src/xrdroot/pyroot/web/httpserver.py`, which runs a published command's C++ statement through `interpreter.process_line`, failed the gate with `pyroot -> default [provider-edge]` until the row below was added beside `xrdroot.pyroot.core.troot`'s.

```toml
{ caller = "xrdroot.pyroot.web.httpserver", point = "interpreter.process_line",
  provider = "pycint", target = "xrdroot.pycint.execute:process_line" },
```

## How a row is checked

```mermaid
flowchart TD
    call["plugins.lookup(point, key)\nin the caller module"] --> gate["tools/components.py check"]
    row["extensions row:\ncaller, point, provider, target"] --> gate
    gate -->|"no row"| red["provider-edge\n(the gate fails)"]
    gate -->|"row names the owner"| green["allowed upward dispatch"]
```

- `caller` is the module that makes the call, spelled out in full, not the component.
- `provider` must be the component that owns the target module, or the answer is `provider-owner`.
- A point with no row anywhere answers `provider-point-undeclared`; a target that is no known module answers `provider-missing`.

## Why it exists

The gate is the only place upward dispatch is reviewed: a provider call may point at a higher component precisely because somebody wrote the row and a reviewer can see it. Passing the gate without the row would silently widen what `pyroot` may reach.
