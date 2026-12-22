---
title: "The C++ stdlib reflection lives in pycxx (std/ + emit_names.STD + emit_calls), not pycppstd any more"
kind: "discovery"
summary: "The C++ stdlib reflection is emit_names.STD, emit_calls._LIBRARY, the 31 pycxx/std modules and runtime/typeinfo, plus xrdroot's il; pycppstd is a shim since the 2.x consolidation, and the local xrdroot main is a diverged in-flight branch."
tags: [pycxx, cppstd, stdlib, reflection, engines, pycppstd, worktrees]
created: "2026-12-18T22:58:38.828Z"
updated: "2026-12-18T23:21:58.915Z"
---
The C++ standard library is no longer split across pycppstd: pycppstd v2.0.0 (commit 4664201) turned itself into a compatibility shim and all behaviour modules live in `pycxx/std/` (31 modules). xrdroot's `pyproject.toml` on remote `main` pins `pycxx@v2.7.0` and has no pycppstd dependency, but AGENTS.md's component table still credits `pycppstd/` as the engine.

## Where stdlib reflection actually lives (paths in the pycxx engine unless noted)

```text
translated C++  "std::sort(v.begin(), v.end())"
        │
        ▼
emit_names.STD ──(name table: cout, endl, pair, exceptions…)
emit_calls.py ───(hand-written free functions: sort, accumulate, make_unique…)
        │ unknown std:: name
        ▼
pycxx.std.containers.std ──(host namespace: the 31 pycxx/std behaviour modules)
        │
        ▼
runtime/typeinfo.py ─(typeid / type_info)── pycint/library/native.py
        │                                        │ (libclang, opt-in)
        ▼                                        ▼
pyroot/core/reflection.py (TClass il, PCM_CLASSES, NATIVE_CLASSES) + pyroot/stl.py
```

| Concern | Location |
|---|---|
| `std::` name resolution | `pycxx/emit_names.py`: `STD` dict, `STD_NAMESPACES` (chrono, this_thread); unknown std names fall to the host object — `pyroot.stl.std` under the ROOT dialect, 151 names at v2.7.0, unknown names raise `AttributeError` |
| Free functions | `pycxx/emit_calls.py` `_LIBRARY`: 30 cases (accumulate, advance, begin/end, count_if, fill, find, find_if, for_each, generate, getline, iota, is_sorted, make_shared, make_unique, replace, reverse, sort, stable_sort, swap, unique_ptr/shared_ptr …); `swap`, `strcpy`, `sprintf`, `max_element`, `min_element` answer with `_unsupported` refusals |
| Compile-time | `traits.py` (`UNARY`/`BINARY` tables, `_v` suffix and `::value`), `limits.py`, `sizes.py`, `typeids.py`, `ctype.STD_TYPEDEFS` |
| Runtime RTTI | `pycxx/runtime/typeinfo.py` (exports `type_info`, `typeid_of`, `typeid_dynamic`, `bad_typeid`; `name()` is the *mangled* name — `typeid(1).name()` is `"i"`); real-header reflection via `pycxx/native/` (libclang, opt-in) |
| ROOT-facing | `pycint/dialect.py`, `pyroot/core/reflection.py` (il, `PCM_CLASSES`), `pyroot/stl.py` |

`pycxx/std/containers.py` already has `queue`/`stack` adaptors, `stdlib.py` has `regex` and `tuple_type`, `streams.py` has `fstream`, `objects.py` has `function_template` — the module docstrings (which still say "What is not here - std.deque, std.cout…" and name `xrdroot.pyroot.stl`/`TTree::Branch`) are stale and violate the engine-purity rule. Do not trust them; probe instead.

## Engine working clones and the two checkouts

The fourteen engine repos are cloned under `~/.cache/xrdroot-engines/<name>`. The pycxx clone's `remote.origin.fetch` was pinned to a single tag refspec (`+refs/tags/v1.1.1:…`), so `git fetch`/`git pull` silently left it at v1.3.0 while remote `main` sat at v2.7.0; fix with `git fetch origin '+refs/heads/*:refs/remotes/origin/*'`.

`~/src/xrdroot`'s `main` is an in-flight branch: ~100 unpushed commits ahead of `origin/main` and ~14 behind, and its `xrdroot.pycxx.runtime` imports engine names (e.g. `moved_in`) that no released pycxx has — so the shared `.venv` (whose pycxx wheel was built from a since-deleted `/tmp` worktree) cannot import `xrdroot.pycint` at all against the local tree. Remote `main` pins `pycxx@v2.7.0` and its CI is green. To run or measure anything against the released pair: `git worktree add /tmp/xr origin/main`, install the engine pins isolated (`pip install --target /tmp/xr-engines <pins from pyproject.toml>`), then `PYTHONPATH=/tmp/xr/src:/tmp/xr-engines`.
