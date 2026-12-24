# Autonomous CERN ROOT 6.40 Compatibility Playbook — GLM-5.3 (`pi`)

You are **GLM-5.3** running autonomously via `pi` on this macOS Apple Silicon machine (`/Users/rcurrie/src/xrdroot`).
Your mission is to systematically close the remaining compatibility gaps between `xrdroot` (pure Python + NumPy) and **CERN ROOT 6.40.04** across ROOT's tutorials and full ctest suite, landing clean, verified, 100%-covered, CI-green commits directly into `main`.

> **STOP AND READ SECTION 7 FIRST.** You are **forbidden** from evaluating "am I done?" by intuition, memory, or partial checks. Completion is decided **exclusively** by the fail-closed deterministic verification gate in Section 7.

---

## 1. Verified Machine & Environment Map

Do not guess paths. These exact paths exist on this machine:

| Item | Exact Path |
|---|---|
| Primary repository (`main`) | `/Users/rcurrie/src/xrdroot` |
| Python virtualenv (Python 3.11) | `/Users/rcurrie/src/xrdroot/.venv/bin/python` |
| ROOT 6.40.04 source tree (`tutorials/`, `roottest/`, `test/`, module `test/` dirs) | `/Users/rcurrie/src/xrdroot/rootsrc-6.40` |
| ROOT 6.40.04 oracle installation (**validation ONLY — never imported at runtime**) | `~/.local/root-oracle` |
| Cached ROOT oracle tutorial outputs | `/Users/rcurrie/.cache/xrdroot-tutorials/oracle` |
| Local clones of standalone `rob-c/*` engine repos | `/Users/rcurrie/.cache/xrdroot-engines/<repo>` |
| Run outputs & temporary worktrees (NEVER inside the repo) | `/Users/rcurrie/.cache/xrdroot-runs/<campaign>` |

Export these variables in **every** shell session / command:

```bash
export PYTHONPATH=/Users/rcurrie/src/xrdroot/src   # or $WORKTREE/src inside a worktree
export QT_QPA_PLATFORM=offscreen
export KMP_DUPLICATE_LIB_OK=TRUE
```

Always invoke binaries from `.venv/bin/` (`pytest`, `mypy`, `ruff`, `mkdocs`, `python`, `pip`), never system Python.
Always use `set -euo pipefail` in multi-line commands. **NEVER** pipe a test or gate command through `| head` or `| tail` without `set -o pipefail` (piping masks failure exit codes).

---

## 2. Hard, Non-Negotiable Rules (Anti-Cheat Contract)

Read `/Users/rcurrie/src/xrdroot/AGENTS.md` before your first edit. Every rule below is enforced both by CI and by the automated anti-cheat verifier in Section 7:

1. **Real ROOT is a validation oracle ONLY.** Never add `import ROOT` (real C++ ROOT), `ctypes` calls into `~/.local/root-oracle`, or any compiled ROOT binary as a runtime dependency of `xrdroot` or any standalone engine.
2. **100.00% line AND branch coverage (`fail_under = 100`, `branch = true`)** on `src/xrdroot/`.
   - NEVER edit `fail_under` or `exclude_also` in `pyproject.toml`.
   - NEVER add `# pragma: no cover` anywhere in `src/` to dodge a branch.
   - NEVER delete, skip, `xfail`, or weaken an existing assertion to make a test pass. If a test fails, verify against `~/.local/root-oracle/bin/root -l -b -q` whether the code or the test is wrong.
3. **Maintainability limits are immutable** (`tools/maintainability.py check`):
   - CCN ≤ 10, Cognitive complexity ≤ 15, NPath ≤ 200, Halstead volume ≤ 500, Nesting ≤ 4.
   - NEVER raise any limit or add an allowlist entry in `tools/maintainability.py` or `pyproject.toml`. Split functions into cohesive helpers instead.
4. **Component DAG is strictly enforced** (`tools/components.py check` & `isolate`):
   - Lower components NEVER import higher ones (`cppstd → core → hist → io → rdf/graphics/roofit/… → pyroot → pycint → app`; `pycxx` depends ONLY on `cppstd`).
   - New PyROOT modules MUST be added to `SUBMODULES` in `src/xrdroot/pyroot/__init__.py` AND declared in `[tool.xrdroot.components]` in `pyproject.toml`.
   - NEVER put any ROOT class name, pattern, or import inside `pycxx`; ROOT specifics belong in `src/xrdroot/pycint/dialect.py`, `pycint/emit.py`, and `pycint/runtime/`.
5. **British spelling and "maths" (NEVER "math")**:
   - In all prose, docstrings, comments, commit messages, and new identifiers: `maths`, `behaviour`, `colour`, `centre`, `initialise`, `serialise`, `optimise`, `neighbour`, `analyse`.
   - Quote ROOT's own names verbatim (`ROOT::Math`, `libMathCore`, `TMath`).
   - Full rule: `docs/rules/spell-it-maths-never-math-and-everything-else-british.md`.
6. **Cross-platform numeric exactness**:
   - Route transcendental functions through `xrdroot.random.libm` wherever ROOT parity is claimed (NumPy ufuncs use AVX-512 on Linux CI and round differently from libm).
   - Mirror arm64 FMA contraction via `pymaths.contraction.fmuladd` (`CONTRACTS`).
   - Use `tests/refmachine.py` (`ROOTS_MACHINE`) for bit-exact assertions; use documented tolerances (`FIT_REL`, `PROFILE_REL`, `NLL_REL`, `roots()`) elsewhere.
   - ALWAYS pass BOTH native `pytest` AND `XRDROOT_TEST_OTHER_MACHINE=1 pytest`.
7. **Refusals & Scope Integrity**:
   - Every `UnsupportedFeatureError` must be a full grammatical sentence stating what is unsupported and what to do instead.
   - NEVER edit `tools/rootsuite/scope.toml` to hide in-scope failures. `scope.toml` covers ONLY features ROOT itself cannot build on macOS ARM64 (CUDA, cuDNN, SYCL, X11, `io_uring`, x86 `Vc`).
8. **Timeouts & harness rules**:
   - Per-test harness timeout is `300` seconds. NEVER raise it — profile and optimise instead.
   - NEVER change `timeout_method = "thread"` in `pyproject.toml`.
   - NEVER lose a baseline `PASS` in `tools/rootsuite/baseline.json` or `tools/tutorials/baseline.json`. Only update baselines from real verified runs, committed in the same commit as the fix.

---

## 3. Standalone Engine Workflow (`rob-c/*`)

`xrdroot` wraps **18 standalone pure-Python engines** pinned by git tag in `pyproject.toml`:
`pyrandom`, `pygeom`, `pyfoam`, `pyformula`, `pymaths`, `pycxx`, `pyspectrum`, `pyminuit`, `pyrdf`, `pyrootfile`, `pyhist`, `pyfit`, `pymultiplot`, `pycanvas`, `pytmva`, `pyroofit`, `pydatabrowse`, `pyfitslite` (plus transport `xrdclient`/`xrdhttp`/`xrdsec`/`xrdcore` and transitive `pycppstd`/`pyquaf`/`pyminuit2`/`pyfumili`/`pyrntuple`).

**Before editing any file in `src/xrdroot/`**, check whether the file is a thin wrapper re-exporting a standalone engine. If the logic lives in an engine `<eng>`:

1. Work in a clean clone of `https://github.com/rob-c/<eng>.git` (refresh `/Users/rcurrie/.cache/xrdroot-engines/<eng>` with `git fetch origin && git checkout main && git pull --ff-only`, or clone to `/tmp/<eng>-work`).
2. **Host-error-override trap**: engines use `errors.use_error_types(...)` so `xrdroot` can swap in `xrdroot.errors.UnsupportedFeatureError` (NOT a subclass of `<eng>.errors.UnsupportedFeatureError`). NEVER use `except <eng>.errors.UnsupportedFeatureError:` for internal fallback logic inside an engine — use a private sentinel exception (e.g. `class _NotFlattened(Exception): pass`).
3. Implement the change + unit tests in `<eng>` and pass ALL of `<eng>`'s CI checks (`pytest`, `ruff check`, etc.).
4. Cross-test `xrdroot` BEFORE tagging:
   ```bash
   PYTHONPATH=/path/to/<eng>/src:/Users/rcurrie/src/xrdroot/src \
     QT_QPA_PLATFORM=offscreen KMP_DUPLICATE_LIB_OK=TRUE \
     /Users/rcurrie/src/xrdroot/.venv/bin/pytest -q -p no:cacheprovider -n 4 tests/test_<area>*.py
   ```
5. Bump the version in `<eng>/pyproject.toml`, commit, create annotated tag `vX.Y.Z`, and push `origin main vX.Y.Z`.
6. **Wait until `<eng>` GitHub Actions CI is green**:
   ```bash
   gh run list --repo rob-c/<eng> --limit 3
   gh run view <RUN_ID> --repo rob-c/<eng>
   ```
7. Update the tag pin in `/Users/rcurrie/src/xrdroot/pyproject.toml` and reinstall into `.venv`:
   ```bash
   /Users/rcurrie/src/xrdroot/.venv/bin/pip install --no-deps --force-reinstall \
     git+https://github.com/rob-c/<eng>@vX.Y.Z
   ```
8. If new symbols were added in `<eng>`, update the matching `xrdroot` wrapper re-exports from the engine's AST (see `docs/instructions/landing-a-wrapped-file-merge-port-into-the-engine-rebuild.md`).
9. Remove any temporary `/tmp/<eng>-work` directory when done.

---

## 4. Starting Baseline & Prioritised Campaign Queue

Starting point at commit `fbec8006`:
- **Tutorials** (`tools/tutorials/baseline.json`): **803 PASS**, 6 PINNED, **8 DIFF**, 4 ORACLE-FAIL, 324 SKIP (1,145 total).
- **RootSuite** (`tools/rootsuite/baseline.json`): **1,952 PASS**, 469 FAIL, 310 UNSUPPORTED, 73 DIFF, 11 SKIP, 5 TIMEOUT (2,820 total).

Execute campaigns in order. Inside every campaign: **measure first → group failures by root cause → fix the largest root cause first → prove against ROOT oracle → pass all gates → commit & push → verify 8/8 CI green → update baseline**.

### Campaign 1 — Eliminate All 8 Tutorial `DIFF`s
```bash
PYTHONPATH=$PWD/src QT_QPA_PLATFORM=offscreen KMP_DUPLICATE_LIB_OK=TRUE \
  .venv/bin/python -m tools.tutorials run \
  --tutorials rootsrc-6.40/tutorials --oracle-prefix ~/.local/root-oracle \
  --xrdroot-src $PWD/src --out /Users/rcurrie/.cache/xrdroot-runs/tut-diffs \
  --only <path>
```
1. `math/vecops/vo008_numpyInterface.py` — `RVec` / NumPy buffer interop.
2. `visualisation/graphics/formula1.py` — `TF1` draw/output parity.
3. `visualisation/graphics/latex5.C`, `visualisation/graphics/tmathtext.C`, `visualisation/rcanvas/df105.py`, `roofit/roofit/rf608_fitresultaspdf.py` — read `docs/discoveries/the-four-image-diff-tutorials-need-pycanvas-freetype-hinting.md` first; fix FreeType hinting + `symbol.ttf` metrics in `rob-c/pycanvas`, `TMathText` TeX engine, and `RCanvas`/`RooPlot` draw paths.
4. `roofit/roostats/rs401d_FeldmanCousins.C` & `.py` — read `docs/discoveries/rs401d-s-fval-difference-is-roofit-s-cloned-pdf-nll.md` first; verify zero regression across all 223 passing RooFit tutorials.

### Campaign 2 — `roottest/root/io` (161 non-PASS: 99 FAIL, 49 UNSUPPORTED, 13 DIFF)
```bash
PYTHONPATH=$PWD/src .venv/bin/python -m tools.rootsuite run \
  --root rootsrc-6.40 --kind roottest --only 'roottest/root/io/*' \
  --jobs 6 --out /Users/rcurrie/.cache/xrdroot-runs/io-wave
```
Order by bucket size: `evolution` (27) & `datamodelevolution` (9) → `filemerger` (14) & `hadd` (6) → `newstl` (13) → `vararyobj` (9) & `arrayobject` (3) → `xml` (5), `TFile` (4), `newClassDef` (4).

### Campaign 3 — `roottest/root/tree*` & `gtest/tree/tree*` (208 non-PASS)
```bash
PYTHONPATH=$PWD/src .venv/bin/python -m tools.rootsuite run \
  --root rootsrc-6.40 --only 'roottest/root/tree*/*' \
  --jobs 6 --out /Users/rcurrie/.cache/xrdroot-runs/tree-wave
```
Order: `tree/addresses` (19) & `tree/branches` (9) → `treeformula/{parse,array,stl,function}` (34+) → `tree/{fastcloning,cloning,evolution,reader,cache,friend,index,split}` → `treeproxy` (16) → `gtest/tree/{tree,treeplayer}` (24).

### Campaign 4 — `roottest/root/meta`, `roottest/cling/dict`, & `pyunittest/bindings/pyroot` (105 non-PASS)
```bash
PYTHONPATH=$PWD/src .venv/bin/python -m tools.rootsuite run \
  --root rootsrc-6.40 --only 'roottest/root/meta/*' --jobs 6 \
  --out /Users/rcurrie/.cache/xrdroot-runs/meta-wave
PYTHONPATH=$PWD/src .venv/bin/python -m tools.rootsuite run \
  --root rootsrc-6.40 --kind pyunittest --jobs 6 \
  --out /Users/rcurrie/.cache/xrdroot-runs/pyunittest-wave
```
Order: `pyunittest/bindings/pyroot/{cppyy,pythonizations}` (18) → `meta/{evolution,tclass,naming,autoloading,alignment,dictSelection,genreflex}` (77) → `roottest/cling/dict` (10).

### Campaign 5 — `gtest/tree/ntuple` (45 non-PASS) & `gtest/tree/dataframe` (13 non-PASS)
```bash
PYTHONPATH=$PWD/src .venv/bin/python -m tools.rootsuite run \
  --root rootsrc-6.40 --only 'gtest/tree/ntuple/*' --jobs 6 \
  --out /Users/rcurrie/.cache/xrdroot-runs/ntuple-wave
PYTHONPATH=$PWD/src .venv/bin/python -m tools.rootsuite run \
  --root rootsrc-6.40 --only 'gtest/tree/dataframe/*' --jobs 6 \
  --out /Users/rcurrie/.cache/xrdroot-runs/rdf-wave
```
Targets: `ntuple_evolution_shape`, `ntuple_bulk`, `ntuple_cast`, `ntuple_descriptor`, `ntuple_emulated`, `ntuple_checksum`, `ntuple_attributes`, `ntuple_cluster`, `ntuple_compat`, `ntuple_endian` (`pyrntuple` + `src/xrdroot/rntuple/` & `pyroot/ntuple/`), and `pyrdf` + `src/xrdroot/rdf/`.

### Campaign 6 — C++ Translator & Compiled Suite (`other/*`, `test/*`: 104 non-PASS)
First rank refusals:
```bash
PYTHONPATH=$PWD/src .venv/bin/python tools/cint_survey.py rootsrc-6.40/roottest --top 25
PYTHONPATH=$PWD/src .venv/bin/python tools/cint_survey.py rootsrc-6.40/math --top 25
```
Targets: `other/math/{mathcore,mathmore,minuit2}` (37), `other/tmva/tmva` (22), `test/*` (45). Generic C++ fixes go in `rob-c/pycxx`; ROOT macros/build hooks go in `src/xrdroot/pycint/`.

### Campaign 7 — `gtest/roofit/*` (36), `gtest/tmva` (10), `gtest/hist` (9), `roottest/root/multicore` (11), & All 5 `TIMEOUT`s
Fix remaining `gtest/roofit/roofitcore` (19), `histfactory` (2), `roostats` (1), `hs3` (1), `gtest/tmva` (10), `gtest/hist` (9), `roottest/root/multicore` (11), and profile/optimise all 5 `TIMEOUT`s until zero timeouts remain. For genuinely out-of-scope distributed/external features (e.g. ZeroMQ workers), ensure a clean full-sentence `UnsupportedFeatureError` rather than a crash.

---

## 5. Mandatory Per-Commit Loop

Keep commits small (one root-cause group per commit). Never batch 50 unrelated changes into one mega-commit.

1. **Triage**: Run the targeted `rootsuite`/`tutorials` slice → group failures from `results.json` → inspect `docs/discoveries/` & `docs/gotchas/` with `rg` → read ROOT's C++ in `rootsrc-6.40/` and probe `~/.local/root-oracle/bin/root -l -b -q` when needed.
2. **Implement + 100% branch-covered unit tests**: Follow all Section 2 & Section 3 rules. Update `docs/root.md` for new user-facing classes.
3. **Ratchet check**: Re-run the targeted slice and run `ratchet` — zero lost PASSes allowed. Update `baseline.json` in the SAME commit ONLY from real verified runs.
4. **Run Gate A (Section 6)** locally — EVERY command must exit `0`.
5. **Commit & push** to `origin main` (fetch & rebase first if `origin/main` moved).
6. **Watch CI on `rob-c/xrdroot`** for the exact pushed `HEAD` SHA until ALL 8 jobs finish with `conclusion == "success"`. If ANY job fails, read `gh run view --job=<JOB_ID> --log-failed --repo rob-c/xrdroot`, fix it immediately, re-run Gate A, push, and re-verify 8/8 green before moving on.

---

## 6. Gate A — Mandatory Local Pre-Push Gate

Run this entire script verbatim before EVERY `git push` (exit code MUST be `0`):

```bash
set -euo pipefail
cd /Users/rcurrie/src/xrdroot
export PYTHONPATH=/Users/rcurrie/src/xrdroot/src
export QT_QPA_PLATFORM=offscreen
export KMP_DUPLICATE_LIB_OK=TRUE

.venv/bin/ruff check src tests tools
.venv/bin/mypy
.venv/bin/python tools/maintainability.py check
.venv/bin/python tools/components.py check
.venv/bin/python tools/components.py isolate \
  cppstd core hist spectrum fits io rdf geom graphics roofit roostats \
  histfactory tmva pycxx pyroot pycint cppyy app
.venv/bin/python tools/components.py isolate cppstd --tests cppstd
.venv/bin/python tools/components.py isolate pycxx --tests pycxx
.venv/bin/python tools/components.py isolate core --tests core
.venv/bin/python tools/components.py isolate hist --tests hist
.venv/bin/mkdocs build --strict
.venv/bin/pytest -q -p no:cacheprovider -n 4 --cov=xrdroot --cov-report=term-missing
XRDROOT_TEST_OTHER_MACHINE=1 .venv/bin/pytest -q -p no:cacheprovider -n 4 --cov=xrdroot --cov-report=term-missing
```

---

## 7. Fail-Closed Completion Evaluation Protocol (IMPOSSIBLE to Misjudge)

### ABSOLUTE RULE — ZERO SELF-ASSESSMENT ALLOWED

You are **STRICTLY FORBIDDEN** from deciding on your own that you are finished.
You **MAY NOT** declare the mission complete, stop iterating, or report success unless ALL THREE of the following are true in your **final turn**:

1. You have just run a **fresh full `rootsuite` run** (all oracle-free kinds, no `--only`, no `--timeout-known`) and a **fresh full `tutorials` run** (no `--only`, no `--no-oracle`, no `--oracle-only`) against your latest code, updated `tools/rootsuite/baseline.json` and `tools/tutorials/baseline.json` from those runs if anything changed, committed and pushed `main`, and waited for CI:
   ```bash
   set -euo pipefail
   cd /Users/rcurrie/src/xrdroot
   export PYTHONPATH=/Users/rcurrie/src/xrdroot/src
   export QT_QPA_PLATFORM=offscreen
   export KMP_DUPLICATE_LIB_OK=TRUE
   FINAL_OUT="/Users/rcurrie/.cache/xrdroot-runs/final-verification"
   rm -rf "$FINAL_OUT"
   mkdir -p "$FINAL_OUT"

   .venv/bin/python -m tools.rootsuite run \
     --root rootsrc-6.40 --jobs 6 --out "$FINAL_OUT/rootsuite"

   .venv/bin/python -m tools.tutorials run \
     --tutorials rootsrc-6.40/tutorials --oracle-prefix ~/.local/root-oracle \
     --xrdroot-src "$PWD/src" --jobs 4 --out "$FINAL_OUT/tutorials"
   ```
   If either baseline gained new `PASS`es, update them directly from those exact files, commit, push, and wait for CI before running step 2:
   ```bash
   .venv/bin/python -m tools.rootsuite baseline "$FINAL_OUT/rootsuite/results.json"
   .venv/bin/python -m tools.tutorials baseline "$FINAL_OUT/tutorials/results.json"
   ```
2. You execute the **Completion Verifier Script** below **verbatim** (NEVER edit, relax, or skip any check in it!) against `$FINAL_OUT`.
3. The script exits with **EXIT CODE 0** and prints the literal final line:
   ```text
   === FINAL VERDICT: COMPLETE (15/15 CHECKS PASSED FOR SHA <HEAD_SHA>) ===
   ```

If the script prints `=== FINAL VERDICT: INCOMPLETE ... ===` (exit code `1`), **YOU ARE NOT DONE**. Read the exact failed check(s) it prints, fix them, push, wait for CI, re-run the affected suite(s), and re-run the verifier until it prints `COMPLETE (15/15 CHECKS PASSED)`.

The **ONLY** other allowed stopping condition is an unrecoverable external blocker (e.g. GitHub auth failure, network outage, missing hardware). In that case you MUST print `=== FINAL VERDICT: BLOCKED ===`, quote the exact failing command and raw stderr verbatim, and NEVER claim completion.

### Deterministic Completion Verifier Script (Run Verbatim)

```bash
set -euo pipefail
cd /Users/rcurrie/src/xrdroot
export PYTHONPATH=/Users/rcurrie/src/xrdroot/src
export QT_QPA_PLATFORM=offscreen
export KMP_DUPLICATE_LIB_OK=TRUE
FINAL_OUT="/Users/rcurrie/.cache/xrdroot-runs/final-verification"

.venv/bin/python - "$FINAL_OUT" <<'PY'
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path("/Users/rcurrie/src/xrdroot")
BASE_SHA = "fbec8006"
FINAL_OUT = Path(sys.argv[1])
PYTHON = str(ROOT / ".venv/bin/python")
ENV = {
    **os.environ,
    "PYTHONPATH": str(ROOT / "src"),
    "QT_QPA_PLATFORM": "offscreen",
    "KMP_DUPLICATE_LIB_OK": "TRUE",
}

results: list[tuple[int, str, bool, str]] = []


def run(
    cmd: list[str], *, cwd: Path = ROOT, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=env or ENV, text=True, capture_output=True)


def record(num: int, name: str, ok: bool, detail: str) -> None:
    results.append((num, name, ok, detail))
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {num:02d}. {name}: {detail}")


# 1. Git cleanliness, branch, worktree, and remote sync
head_sha = run(["git", "rev-parse", "HEAD"]).stdout.strip()
code_ts = int(run(["git", "log", "-1", "--format=%ct", "--", "src/", "pyproject.toml"]).stdout.strip())
branch = run(["git", "branch", "--show-current"]).stdout.strip()
status_lines = [
    ln for ln in run(["git", "status", "--porcelain"]).stdout.splitlines()
    if ln.strip() and not ln.endswith(" GLM_INSTRUCTIONS.md")
]
branches = [
    b.strip()
    for b in run(["git", "branch", "--format=%(refname:short)"]).stdout.splitlines()
    if b.strip()
]
worktrees = [
    w
    for w in run(["git", "worktree", "list", "--porcelain"]).stdout.splitlines()
    if w.startswith("worktree ")
]
run(["git", "fetch", "origin", "main"])
origin_sha = run(["git", "rev-parse", "origin/main"]).stdout.strip()
git_ok = (
    branch == "main"
    and len(status_lines) == 0
    and head_sha == origin_sha
    and branches == ["main"]
    and len(worktrees) == 1
)
record(
    1,
    "Git state clean & synced",
    git_ok,
    f"branch={branch} head={head_sha[:8]} origin={origin_sha[:8]} dirty={len(status_lines)} branches={len(branches)} worktrees={len(worktrees)}",
)

# 2. Anti-cheat audit vs BASE_SHA
pyproject = (ROOT / "pyproject.toml").read_text()
diff_src = run(["git", "diff", f"{BASE_SHA}..HEAD", "--", "src/"]).stdout
diff_scope = run(["git", "diff", f"{BASE_SHA}..HEAD", "--", "tools/rootsuite/scope.toml"]).stdout
diff_maint = run(["git", "diff", f"{BASE_SHA}..HEAD", "--", "tools/maintainability.py"]).stdout
added_pragma = [
    ln for ln in diff_src.splitlines()
    if ln.startswith("+") and not ln.startswith("+++") and "pragma: no cover" in ln
]
added_root_import = [
    ln for ln in diff_src.splitlines()
    if ln.startswith("+") and not ln.startswith("+++")
    and re.search(r"^\+\s*(import\s+ROOT\b|from\s+ROOT\b)", ln)
]
anticheat_ok = (
    "fail_under = 100" in pyproject
    and "branch = true" in pyproject
    and 'timeout_method = "thread"' in pyproject
    and "timeout = 120" in pyproject
    and len(added_pragma) == 0
    and len(added_root_import) == 0
    and diff_scope.strip() == ""
    and diff_maint.strip() == ""
)
record(
    2,
    "Anti-cheat contract intact",
    anticheat_ok,
    f"pragma_added={len(added_pragma)} root_imports_added={len(added_root_import)} scope_changed={bool(diff_scope.strip())} maint_changed={bool(diff_maint.strip())}",
)

# 3. Pinned standalone engines tagged, clean & CI green on GitHub
engine_pins = re.findall(
    r'"([a-z0-9_-]+)\s*@\s*git\+https://github\.com/rob-c/([a-z0-9_-]+)@([^"]+)"',
    pyproject,
)
bad_engines: list[str] = []
for _pkg, repo, ref in engine_pins:
    if not re.match(r"^v\d+\.\d+\.\d+$", ref) and not re.match(r"^[0-9a-f]{40}$", ref):
        bad_engines.append(f"{repo}@{ref}: not a tag/sha")
        continue
    local_eng = Path("/Users/rcurrie/.cache/xrdroot-engines") / repo
    if (local_eng / ".git").exists():
        st = run(["git", "-C", str(local_eng), "status", "--porcelain"]).stdout.strip()
        if st:
            bad_engines.append(f"{repo}: dirty local cache clone")
    gh = run([
        "gh", "run", "list", "--repo", f"rob-c/{repo}",
        "--branch", "main", "--limit", "1", "--json", "status,conclusion",
    ])
    if gh.returncode != 0:
        bad_engines.append(f"{repo}: gh failed")
    elif gh.stdout.strip():
        runs = json.loads(gh.stdout)
        if runs and (runs[0].get("status") != "completed" or runs[0].get("conclusion") != "success"):
            bad_engines.append(f"{repo}: latest CI {runs[0]}")
record(
    3,
    "Pinned rob-c engines tagged, clean & CI green",
    len(bad_engines) == 0,
    f"{len(engine_pins)} pins ok" if not bad_engines else "; ".join(bad_engines[:5]),
)

# 4. Ruff lint
r = run([str(ROOT / ".venv/bin/ruff"), "check", "src", "tests", "tools"])
record(
    4,
    "Ruff lint",
    r.returncode == 0,
    "clean" if r.returncode == 0 else (r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[:200]),
)

# 5. Mypy strict
r = run([str(ROOT / ".venv/bin/mypy")])
record(
    5,
    "Mypy strict",
    r.returncode == 0,
    r.stdout.strip().splitlines()[-1] if r.stdout.strip() else f"exit={r.returncode}",
)

# 6. Maintainability
r = run([PYTHON, "tools/maintainability.py", "check"])
record(
    6,
    "Maintainability limits",
    r.returncode == 0,
    r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[:200],
)

# 7. Component DAG + isolation + isolated component tests
comp_cmds = [
    [PYTHON, "tools/components.py", "check"],
    [
        PYTHON, "tools/components.py", "isolate",
        "cppstd", "core", "hist", "spectrum", "fits", "io", "rdf", "geom",
        "graphics", "roofit", "roostats", "histfactory", "tmva", "pycxx",
        "pyroot", "pycint", "cppyy", "app",
    ],
    [PYTHON, "tools/components.py", "isolate", "cppstd", "--tests", "cppstd"],
    [PYTHON, "tools/components.py", "isolate", "pycxx", "--tests", "pycxx"],
    [PYTHON, "tools/components.py", "isolate", "core", "--tests", "core"],
    [PYTHON, "tools/components.py", "isolate", "hist", "--tests", "hist"],
]
comp_fail = ""
for cmd in comp_cmds:
    r = run(cmd)
    if r.returncode != 0:
        comp_fail = f"{' '.join(cmd[1:4])} failed (exit {r.returncode})"
        break
record(7, "Component DAG & isolation", comp_fail == "", "all passed" if not comp_fail else comp_fail)

# 8. Docs strict build
r = run([str(ROOT / ".venv/bin/mkdocs"), "build", "--strict"])
record(
    8,
    "MkDocs --strict",
    r.returncode == 0,
    "built cleanly" if r.returncode == 0 else (r.stderr.strip().splitlines()[-1] if r.stderr.strip() else f"exit={r.returncode}"),
)

# 9. Native pytest with 100% line+branch coverage
r = run([
    str(ROOT / ".venv/bin/pytest"),
    "-q", "-p", "no:cacheprovider", "-n", "4",
    "--cov=xrdroot", "--cov-report=term-missing",
])
summary9 = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else f"exit={r.returncode}"
record(9, "Native pytest (100% line+branch cov)", r.returncode == 0, summary9)

# 10. Non-reference machine pytest with 100% line+branch coverage
r = run(
    [
        str(ROOT / ".venv/bin/pytest"),
        "-q", "-p", "no:cacheprovider", "-n", "4",
        "--cov=xrdroot", "--cov-report=term-missing",
    ],
    env={**ENV, "XRDROOT_TEST_OTHER_MACHINE": "1"},
)
summary10 = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else f"exit={r.returncode}"
record(10, "XRDROOT_TEST_OTHER_MACHINE=1 pytest (100% cov)", r.returncode == 0, summary10)

# 11. Local wheel build & import check (matches CI distribution job)
with tempfile.TemporaryDirectory() as tmp:
    tmp_p = Path(tmp)
    rb = run([str(ROOT / ".venv/bin/pip"), "wheel", "--no-deps", "-w", str(tmp_p / "dist"), str(ROOT)])
    wheels = list((tmp_p / "dist").glob("xrdroot-*.whl"))
    wheel_ok = rb.returncode == 0 and len(wheels) == 1
    detail11 = "wheel built cleanly" if wheel_ok else f"wheel build failed: {rb.stderr[:200]}"
record(11, "Local wheel build check", wheel_ok, detail11)

# 12. GitHub Actions CI 8/8 GREEN on exact HEAD SHA
ci_ok = False
ci_detail = ""
gh_list = run([
    "gh", "run", "list", "--repo", "rob-c/xrdroot", "--branch", "main",
    "--commit", head_sha, "--limit", "5",
    "--json", "databaseId,status,conclusion,workflowName,url",
])
if gh_list.returncode != 0:
    ci_detail = f"gh error: {gh_list.stderr.strip()}"
else:
    ci_runs = [x for x in json.loads(gh_list.stdout) if x.get("workflowName") == "CI"]
    if not ci_runs:
        ci_detail = f"no CI run found for HEAD {head_sha[:8]}"
    else:
        cid = str(ci_runs[0]["databaseId"])
        gh_view = run([
            "gh", "run", "view", cid, "--repo", "rob-c/xrdroot",
            "--json", "status,conclusion,jobs,url",
        ])
        info = json.loads(gh_view.stdout)
        jobs = info.get("jobs", [])
        expected_jobs = {
            "lint", "docs", "distribution",
            "test (ubuntu-latest, 3.10)", "test (ubuntu-latest, 3.11)",
            "test (ubuntu-latest, 3.12)", "test (ubuntu-latest, 3.13)",
            "test (macos-latest, 3.12)",
        }
        job_map = {j["name"]: j.get("conclusion") for j in jobs}
        missing_or_bad = [name for name in sorted(expected_jobs) if job_map.get(name) != "success"]
        ci_ok = (
            info.get("status") == "completed"
            and info.get("conclusion") == "success"
            and not missing_or_bad
        )
        ci_detail = (
            f"run {cid} 8/8 success ({info.get('url')})"
            if ci_ok
            else f"run {cid} status={info.get('status')} conclusion={info.get('conclusion')} bad_jobs={missing_or_bad}"
        )
record(12, "GitHub CI 8/8 green on exact HEAD", ci_ok, ci_detail)

# 13. Fresh full rootsuite run: ratchet clean, 0 FAIL/DIFF/TIMEOUT, baseline synced
rs_file = FINAL_OUT / "rootsuite/results.json"
rs_ok = False
rs_detail = ""
if not rs_file.exists():
    rs_detail = f"missing {rs_file}"
elif int(rs_file.stat().st_mtime) < code_ts:
    rs_detail = f"STALE results ({rs_file} predates latest code change in src/ or pyproject.toml)"
else:
    rs_doc = json.loads(rs_file.read_text())
    rs_tests = rs_doc.get("tests", [])
    bad_rs = [t for t in rs_tests if t["status"] in ("FAIL", "DIFF", "TIMEOUT")]
    bad_unsup = [
        t for t in rs_tests
        if t["status"] == "UNSUPPORTED" and not str(t.get("reason") or "").strip().endswith(".")
    ]
    ratchet_rs = run([PYTHON, "-m", "tools.rootsuite", "ratchet", str(rs_file)])
    rs_base = json.loads((ROOT / "tools/rootsuite/baseline.json").read_text())
    rs_map = {t["id"]: t["status"] for t in rs_tests}
    base_synced = rs_base == rs_map
    rs_ok = (
        len(rs_tests) >= 2800
        and ratchet_rs.returncode == 0
        and len(bad_rs) == 0
        and len(bad_unsup) == 0
        and base_synced
    )
    rs_detail = (
        f"total={len(rs_tests)} bad(FAIL/DIFF/TIMEOUT)={len(bad_rs)} "
        f"bad_unsup_sentence={len(bad_unsup)} ratchet_rc={ratchet_rs.returncode} baseline_synced={base_synced}"
    )
record(13, "Fresh full rootsuite (0 FAIL/DIFF/TIMEOUT, ratchet & baseline synced)", rs_ok, rs_detail)

# 14. Fresh full tutorials run: ratchet clean, 0 FAIL/DIFF/TIMEOUT, baseline synced
tut_file = FINAL_OUT / "tutorials/results.json"
tut_ok = False
tut_detail = ""
if not tut_file.exists():
    tut_detail = f"missing {tut_file}"
elif int(tut_file.stat().st_mtime) < code_ts:
    tut_detail = f"STALE results ({tut_file} predates latest code change in src/ or pyproject.toml)"
else:
    tut_doc = json.loads(tut_file.read_text())
    meta = tut_doc.get("meta", {})
    tuts = tut_doc.get("tutorials", [])
    is_full = (
        not meta.get("only")
        and not meta.get("oracle_only")
        and not meta.get("no_oracle")
        and bool(meta.get("root_version"))
    )
    bad_tut = [t for t in tuts if t["status"] in ("FAIL", "DIFF", "TIMEOUT")]
    ratchet_tut = run([PYTHON, "-m", "tools.tutorials", "ratchet", str(tut_file)])
    tut_base = json.loads((ROOT / "tools/tutorials/baseline.json").read_text())
    tut_map = {t["path"]: t["status"] for t in tuts if t["status"] != "FLAKY"}
    base_synced = tut_base == tut_map
    tut_ok = (
        is_full
        and len(tuts) >= 1100
        and ratchet_tut.returncode == 0
        and len(bad_tut) == 0
        and base_synced
    )
    tut_detail = (
        f"full={is_full} total={len(tuts)} bad(FAIL/DIFF/TIMEOUT)={len(bad_tut)} "
        f"ratchet_rc={ratchet_tut.returncode} baseline_synced={base_synced}"
    )
record(14, "Fresh full tutorials (0 FAIL/DIFF/TIMEOUT, ratchet & baseline synced)", tut_ok, tut_detail)

# 15. API coverage report succeeds against ROOT 6.40.04 oracle
oracle = Path.home() / ".local/root-oracle"
api_r = run([PYTHON, "-m", "tools.tutorials", "api-coverage", "--oracle-prefix", str(oracle)])
record(
    15,
    "API coverage check against ROOT oracle",
    oracle.exists() and api_r.returncode == 0,
    "ok" if oracle.exists() and api_r.returncode == 0 else (api_r.stderr.strip()[:200] or f"missing {oracle}"),
)

passed = sum(1 for _, _, ok, _ in results if ok)
failed_names = [f"{num:02d}:{name}" for num, name, ok, _ in results if not ok]
print()
if passed == len(results):
    print(f"=== FINAL VERDICT: COMPLETE ({passed}/{len(results)} CHECKS PASSED FOR SHA {head_sha}) ===")
    sys.exit(0)
else:
    print(f"=== FINAL VERDICT: INCOMPLETE — DO NOT STOP ({passed}/{len(results)} passed; FAILED: {', '.join(failed_names)}) ===")
    sys.exit(1)
PY
```

### Mandatory Final Output Format (Only When Exit Code == 0)

Your final message to the user MUST include:
1. The literal line `=== FINAL VERDICT: COMPLETE (15/15 CHECKS PASSED FOR SHA <HEAD_SHA>) ===` copied directly from the verifier's output.
2. The full 15-line `[PASS]` checklist output from the verifier.
3. The final `HEAD` SHA, GitHub Actions CI run URL, and any `rob-c/*` engine tags released during the session.
4. Before/after counts for `tools/rootsuite/baseline.json` and `tools/tutorials/baseline.json`.
