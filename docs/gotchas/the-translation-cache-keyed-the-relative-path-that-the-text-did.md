---
title: "The translation cache keyed the relative path that the text did not carry"
kind: "gotcha"
summary: "The CINT cache replayed a dead sandbox's absolute __FILE__ into every later run of the same macro — the key must hash what the text bakes, which is the absolute path."
tags: [pycxx, cache, tutorials, sandbox, __file__, harness]
created: "2026-12-01T06:32:43.410Z"
updated: "2026-12-01T06:32:43.410Z"
---
The CINT translation cache (`~/.cache/xrdroot/cint/<sha>.json`) was filed under the hash of the program's text and *relative* path, while the translation itself bakes `__FILE__`'s **absolute** path into its Python text (`preprocessor._position` absolutises against the CWD at translation time). The same macro run from a second working directory hit the first run's entry and replayed a path into a directory that had already been deleted — `tree131_clones_event.C` failed with `FileNotFoundError` naming a *previous sandbox* in every harness run after its first, even though `clones_event.cxx` sat beside it in each workdir. `cache.key` now hashes the absolute path the translation carries, which is what its own docstring's "the program's text and path" meant.

```mermaid
flowchart LR
    A["key = hash(text,<br/>relative 'who.C')"] --> B["entry 01e1..."]
    C["text carries __FILE__ =<br/>'/tmp/sandbox-1/who.C'"] --> B
    B --> D["run from sandbox-2:<br/>cache hit, replays sandbox-1's path"]
    D --> E["FileNotFoundError into a<br/>directory that no longer exists"]
    E -. the fix .-> F["key = hash(text, absolute path):<br/>each run its own entry"]
```

## How to recognise it

- The FileNotFoundError names a `tutorial-XXXXXXXX` directory that is not the run's own `workdir` in the same `result.json` — two different sandboxes in one record is the tell.
- Clearing the cache (`rm -rf ~/.cache/xrdroot/cint`) makes the tutorial pass once, then break again on the *second* run from another directory: a "passes alone, fails in the suite" tutorial with a path-shaped error is this, not a fixture problem.

## What not to do

Do not "fix" it in the harness by copying more files into the sandbox — the file was there all along; the translated program was looking somewhere else. And do not exclude `__FILE__` from the translation: macros legitimately locate their neighbours through it (`tree131`, `demos.C` via `GetCurrentMacroName`), and the fix is that the cache key names what the text depends on, not that the text stops knowing where it is.

The general rule for any translation cache: **hash every value the translation bakes in**. If `_position` ever learns to bake more of the environment (include paths, defines), each of those joins the key the same way, or the cache replays a translation that was made somewhere else.
