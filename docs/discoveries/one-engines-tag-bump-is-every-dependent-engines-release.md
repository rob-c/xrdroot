# One engine's tag bump is every dependent engine's release

Bumping a shared engine's tag in `pyproject.toml` is not a one-line change: each engine names
its siblings by **exact git ref**, and pip allows exactly one candidate per distribution name,
so two engines naming different tags of the same package make the whole graph unresolvable
before a single test runs.

## What the failure looks like

CI's `pip install -e ".[dev,zstd]"` step fails in about eighty seconds, in every job, with the
real cause three lines above the footer:

```
ERROR: Cannot install None and xrdroot because these package versions have conflicting dependencies.
The conflict is caused by:
    xrdroot 0.1.0 depends on pyrootfile 2.6.3 (from git+https://github.com/rob-c/pyrootfile@v2.6.3)
    pycanvas 1.4.2 depends on pyrootfile 2.6.1 (from git+https://github.com/rob-c/pyrootfile@v2.6.1)
```

The `None` in the first line is pip's own confusion; the two refs are the bug. `pycanvas 1.4.2`
is the *version it declares in its `pyproject.toml`*, which lags its tag: tag `v1.4.5` still
says `version = "1.4.2"`, so the resolver's name for it is the stale one.

## The order a bump has to go in

`pyrootfile v2.6.3` (the ntuple-pages fix) had to reach xrdroot, and three engines name
pyrootfile: `pycanvas`, `pyrdf`, `pyroofit[root]`. `pycanvas` is itself named by `pyrdf` and
`pytmva`. So the release order is the dependency order, and each step is a tag:

```mermaid
flowchart LR
    rf[pyrootfile v2.6.3] --> cv[pycanvas v1.4.6]
    cv --> rd[pyrdf v2.9.8]
    cv --> tm[pytmva v1.3.4]
    rf --> rof[pyroofit v2.3.7]
    rd --> xr[xrdroot pins]
    tm --> xr
    rof --> xr
    cv --> xr
    rf --> xr
```

Releasing `pycanvas` alone is not enough: `pyrdf v2.9.7` still names `pycanvas v1.4.5`, and the
resolver then answers with the *next* conflict rather than the last one:

```
error: Failed to resolve dependencies for package `pyrdf==2.9.8`
  cause: Requirements contain conflicting URLs for package `pycanvas`
         - git+https://github.com/rob-c/pycanvas@v1.4.5
         - git+https://github.com/rob-c/pycanvas@v1.4.6
```

## How to check the graph without running CI

`uv pip install --dry-run` inside a throwaway venv resolves the same PEP 508 graph in about two
seconds, and it names the exact conflicting URL pair. `git` must be the **system** one on
`PATH` - uv shells out to `git fetch --force`, which busybox git refuses.

```bash
cd /tmp && uv venv -q --python 3.11 .venv
PATH=/usr/bin:$PATH uv pip install --dry-run --python .venv/bin/python -e "/path/to/xrdroot[dev]"
```

To find every engine whose pinned tag names a ref that no longer matches the pins, read each
pinned tag's `pyproject.toml` out of the local engine checkout with
`git -C <engine> show <tag>:pyproject.toml` and compare its `py@vX.Y.Z` refs against
xrdroot's own. A stale edge is a release to make; the engines that name *that* engine are two
more.

## Why not a version range

`pyrootfile>=2.6.3` would end the ripple, but pyrootfile is not on an index: an engine's own CI
installs `-e ".[test]"` and would have no candidate at all. Until the engines are published as
wheels, an exact ref is the only installable spelling, and the cascade is the price.

## Sources

- `.github/workflows/ci.yml` - the `pip install -e ".[dev,zstd]"` step that fails first
- `pyproject.toml` - the engine pins, all `@ git+https://github.com/rob-c/<name>@vX.Y.Z`
- pycanvas `ef73af5` (v1.4.6), pyrdf `934ca74` (v2.9.8), pytmva `4bc152a` (v1.3.4),
  pyroofit `3e11171` (v2.3.7)
- CI run 51717809253 - all eight jobs failed inside `pip install`, 1m20s in
