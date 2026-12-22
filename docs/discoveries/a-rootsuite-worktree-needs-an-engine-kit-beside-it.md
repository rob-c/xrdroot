---
title: "A rootsuite worktree needs an engine kit beside it"
kind: "discovery"
summary: "The rootsuite runner rebuilds PYTHONPATH from engines symlinked beside the worktree: build a kit (cache checkouts or pip --target wrappers) or every test dies on stale site-packages engines."
tags: [rootsuite, worktree, engines, kit, pythonpath, pyrootfile, pycxx]
created: "2026-12-19T15:05:18.673Z"
updated: "2026-12-19T15:05:18.673Z"
---
The rootsuite runner deletes the caller's `PYTHONPATH` and rebuilds it as the
xrdroot checkout's `src` plus every engine checkout beside it
(`tools/rootsuite/runner.py::_engines`). A fresh worktree run therefore resolves
the engines from the venv's site-packages, which is the operator's own diverged
environment, not the pin the branch under test declares — every tree gtest died
on `ImportError: cannot import name 'VariantSpec'` from a stale pyrootfile 2.2.0
while origin/main pins v2.3.1. The kit is the cure: symlink every engine checkout
beside the worktree and let the runner discover them.

```text
/tmp/xr-gtree                 (xrdroot worktree, branch under test)
    src/                      <- runner puts this first on PYTHONPATH
    pycxx    -> /tmp/pycxx-wt (main, the engine under development)
    pyrootfile/               <- pip --target wrapper at the pinned tag
        pyproject.toml        <- the runner's glob keys on this
        src/pyrootfile -> /tmp/xr-gtree-engines/pyrootfile
    pyrandom -> ~/.cache/xrdroot-engines/pyrandom
    ...
              |
              v
   _engines(src): every sibling with pyproject.toml + src/,
   so a renamed or newly split-out engine costs nothing
```

## Building a kit for a worktree

```bash
# engines already checked out: ~/.cache/xrdroot-engines/<name>
for e in pyrandom pyquaf pyformula pycppstd pyspectrum pymaths pygeom pyrntuple; do
    ln -s ~/.cache/xrdroot-engines/$e /tmp/xr-gtree/$e
done
```

For a branch whose pins are not checked out anywhere (origin/main pins a newer
generation than the cache holds), install them once into an isolated target and
wrap each package as a checkout-shaped directory the runner's glob finds:

```bash
pip install -q --target /tmp/xr-gtree-engines 'pyrootfile @ git+...@v2.3.1' ...
for entry in /tmp/xr-gtree-engines/<pkg>; do
    mkdir -p /tmp/xr-gtree/<pkg>/src
    printf '# installed wrapper\n' > /tmp/xr-gtree/<pkg>/pyproject.toml
    ln -s /tmp/xr-gtree-engines/<pkg> /tmp/xr-gtree/<pkg>/src/<pkg>
done
```

`_engines` now globs `*/pyproject.toml` siblings with a `src/` (branch `fix/gtree`,
commit e660401b) instead of a nine-name `ENGINES` tuple that dated from before
pyrootfile was split out of pyrntuple. The venv stays useful only for what the kit
does not carry (xrdclient, which needs a private xrdhttp dependency).

## Gotchas

- A worktree's `.git` is a file, not a directory: untracked-kit exclusions go in
  `$(git rev-parse --git-common-dir)/info/exclude`, not `.git/info/exclude`.
- `git clone`-installed engines under `--target` bring transitive wheels
  (numpy, cffi, cryptography) along; exclude `/py*/`, `/numpy/` and friends in the
  worktree's exclude file so `git status` stays clean.
- The runner also puts the build tree's `bin` first on `PATH` and sets `ROOTSYS`;
  never export `PYTHONPATH` for a rootsuite run — it is silently deleted.
