"""Run the tutorials under ROOT and under xrdroot, and judge each pair of runs.

ROOT's runs do not change while ROOT does not, so each is cached on disk
(``~/.cache/xrdroot-tutorials/oracle/<ROOT version>/<key>/``) under a key
hashing the tutorial, every file beside it, how CI runs it, and its
dependencies' keys - an edit to any of those, or a new ROOT, is a new key.
xrdroot's runs are never cached: they are what is being measured.

Tutorials run in waves, each wave's dependencies all in earlier ones, and
each wave through a pool of workers. A dependent is given the outputs ROOT's
run of its dependency wrote - even on the xrdroot side - so that each
tutorial is judged on its own, not on whether ``hsimple.C`` ran first.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Any

from . import classify
from .catalog import Tutorial, closure, levels
from .compare import (
    Tolerance,
    Writers,
    compare_files,
    compare_streams,
    extra_files,
    strict_comparer,
)
from .environment import Oracle
from .runner import RunResult, Sandbox, run_in_sandbox

__all__ = ["Settings", "Outcome", "Harness", "DEFAULT_CACHE", "oracle_key", "selected"]

#: Where ROOT's cached runs and the latest results live, unless told otherwise.
DEFAULT_CACHE = Path(os.environ.get("XRDROOT_TUTORIALS_CACHE", "~/.cache/xrdroot-tutorials"))

#: What ROOT's installation adds to its tutorials as it is built, which some tutorials read
#: from ``gROOT->GetTutorialDir()``: ``hsimple.root``, made by ``hsimple.C``.
BUILT_TUTORIAL_FILES = ("hsimple.root",)

#: Bumped whenever how an oracle run is made changes, so old cache entries stop matching:
#: ``oracle/3`` is ROOT run from a clean copy of its tutorials (see :mod:`.clean`), not
#: from its installation's, which ``importCode.C`` and its kind print the contents of
#: (``oracle/2`` was taken by an earlier attempt that still ran in the installation).
ORACLE_SCHEMA = "oracle/3"

#: ROOT's own runs of tutorials whose output depends on which way a Python set's
#: iteration order fell in that process: the cached oracle holds one draw, and this
#: directory holds the others ROOT itself was observed to produce.
KNOWN_ORDERS = Path(__file__).resolve().parent / "known_orders" / "index.json"

#: The tutorials whose own ROOT run is not the same twice, each with the draw that says so.
FLAKY = Path(__file__).resolve().parent / "flaky.json"

#: The tutorials whose difference from the ROOT run is a recorded numerical path -
#: a last-bit difference of iminuit against Minuit2, measured once with the tutorial's
#: own data and not to be chased - each with what was measured and why.
PINNED = Path(__file__).resolve().parent / "machine.json"

#: The tutorials whose own seed comes from the clock - a zero seed, which ROOT makes
#: from a fresh ``TUUID``, or a ``time(0)`` a generator is seeded with - each with the
#: seed both sides are given instead, and a sentence saying why.
CLOCK_SEEDS = Path(__file__).resolve().parent / "clock_seeds.json"

#: The reason given for every tutorial ROOT ran when xrdroot was not asked to.
ORACLE_ONLY = "xrdroot not run (--oracle-only)"

#: Programs that are not ROOT's and tutorials run themselves: ``df034_SaveGraph.C`` has graphviz
#: draw the graph it wrote.
PROGRAMS = ("dot",)

#: Packages a macro looks for as it runs, to train a model with the ones it finds.
PACKAGES = ("keras", "tensorflow", "torch")

#: Environment entries of CI's that name its build tree, replaced by the harness's own.
BUILD_TREE_VARIABLES = ("PYTHONPATH", "ROOT_INCLUDE_PATH")

#: What a developer's shell may set to have every program write unbuffered. A script's own
#: ``print`` then leaves before what ROOT printed, where under CI's plain pipe it leaves
#: after: the order of both sides' output would be the shell's and not the tutorial's.
BUFFERING_VARIABLES = ("PYTHONUNBUFFERED", "STDBUF1", "STDBUF2", "NSUnbufferedIO")

#: The xrdroot ``run`` subcommand's presence, asked of the xrdroot under test.
_HAS_RUN = "import sys, xrdroot.cli as c; sys.exit(0 if 'run' in c.COMMANDS else 3)"
_HAS_PYROOT = "import importlib.util as u, sys; sys.exit(0 if u.find_spec('xrdroot.pyroot') else 3)"
#: What runs a ``.py`` tutorial against xrdroot.pyroot when there is no ``run`` yet.
_PY_SHIM = (
    "import sys, runpy, xrdroot.pyroot as R; sys.modules['ROOT'] = R; "
    "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
)


@dataclass(frozen=True)
class Settings:
    """How a run of the harness is to go."""

    tutorials: Path
    cache: Path = DEFAULT_CACHE
    out: Path | None = None
    #: How many run at once: one a core, keeping two back (see ``cli.default_jobs``).
    jobs: int = field(default_factory=lambda: max(1, min((os.cpu_count() or 1) - 2, 8)))
    timeout: float = 300.0
    refresh_oracle: bool = False
    network: bool = False
    xrdroot_python: str = sys.executable
    xrdroot_src: Path | None = None
    tolerance: Tolerance = field(default_factory=Tolerance)
    only: tuple[str, ...] = ()
    run_oracle: bool = True
    run_xrdroot: bool = True
    #: Veto reasons to run anyway - ``("needs a display (GUI)",)`` runs ROOT's headless-drawing
    #: tutorials too. Such a record carries the veto as ``beyond_ctest``: it is a tutorial this
    #: tree has and ROOT can run, but not one of the tests ROOT's CMakeLists declares here, so
    #: it is counted apart and never enters the ratchet's baseline.
    also_vetoed: tuple[str, ...] = ()

    @property
    def results(self) -> Path:
        return self.out if self.out is not None else self.cache / "results"


@dataclass
class Outcome:
    """One side's run of one tutorial, and where its outputs were kept."""

    result: RunResult
    files: Path
    cached: bool = False
    key: str = ""


def selected(paths: Iterable[str], only: Sequence[str]) -> list[str]:
    """The paths under any of the ``--only`` prefixes (a directory, or a file); all if none."""
    prefixes = [prefix.strip("/") for prefix in only if prefix.strip("/")]
    if not prefixes:
        return list(paths)
    return [p for p in paths if any(p == pre or p.startswith(pre + "/") for pre in prefixes)]


# --- keys ------------------------------------------------------------------

_directory_sums: dict[Path, str] = {}
_sums_lock = threading.Lock()


def directory_sum(directory: Path) -> str:
    """A checksum of the files beside a tutorial - its inputs - and the names of its subdirs."""
    with _sums_lock:
        if directory in _directory_sums:
            return _directory_sums[directory]
    digest = hashlib.sha256()
    for entry in sorted(directory.iterdir()):
        digest.update(entry.name.encode())
        if entry.is_file():
            digest.update(hashlib.sha256(entry.read_bytes()).digest())
    found = digest.hexdigest()
    with _sums_lock:
        _directory_sums[directory] = found
    return found


def known_orders(path: str) -> list[tuple[RunResult, Path]]:
    """ROOT's alternative outputs for a tutorial, each with its files, or none.

    A ``.py`` tutorial hands ROOT a Python set, whose iteration order follows the
    wrapped objects' addresses and so differs run to run; for a few tutorials that
    order reaches the output, and ROOT itself has been observed to produce more than
    one. Each recorded order is a whole unchanged tutorial run by the same ROOT the
    oracle is, so xrdroot is accepted only for an output ROOT itself produced.
    """
    if not hasattr(known_orders, "orders"):
        orders: dict[str, list[tuple[RunResult, Path]]] = {}
        try:
            index = json.loads(KNOWN_ORDERS.read_text())
        except (OSError, ValueError):
            index = {}
        for tutorial, entries in index.get("orders", {}).items():
            loaded = []
            for entry in entries:
                where = KNOWN_ORDERS.parent / entry["entry"]
                result = RunResult.load(where / "result.json")
                loaded.append((result, where / "files"))
            orders[tutorial] = loaded
        known_orders.orders = orders  # type: ignore[attr-defined]
    return getattr(known_orders, "orders", {}).get(path, [])


def oracle_key(
    tutorial: Tutorial, tutorials: Path, version: str, dependency_keys: Sequence[str]
) -> str:
    """The cache key of ROOT's run: what is run, how, with what, by which ROOT."""
    source = tutorials / tutorial.path
    digest = hashlib.sha256()
    parts = [ORACLE_SCHEMA, version, tutorial.path, " ".join(tutorial.flags), tutorial.suffix]
    parts += [*tutorial.environment, directory_sum(source.parent), *dependency_keys]
    if tutorial.path.endswith(".py"):
        parts.append("buffered")  # runs kept from before the shell's variables were dropped
    if tutorial.path in FORKING:
        parts.append(LINE_BUFFERED)
    parts += [directory_sum(tutorials / read) for read in READING.get(tutorial.path, ())]
    seed = clock_seed(tutorial.path)
    if seed is not None:
        parts.append(f"seed={seed}")
        parts.append(f"clock={clock_pinned(tutorial.path)}")
    for part in parts:
        digest.update(part.encode() + b"\0")
    return digest.hexdigest()


# --- commands --------------------------------------------------------------


def clock_pinned(path: str) -> bool:
    """Whether this tutorial seeds itself from ``time()``, which the seed must answer too.

    A macro that reads the clock asks the same question as one that calls
    ``gRandom->SetSeed()`` with no argument: which stream to fill from, answerable only
    from the clock. ROOT is told what ``time(0)`` answers by a macro definition run before
    the tutorial's own line, and xrdroot answers it with the seed it was given.
    """
    try:
        rows = json.loads(CLOCK_SEEDS.read_text()).get("seeds", {})
    except (OSError, ValueError):
        return False
    found = rows.get(path)
    return bool(found and found.get("clock"))


def clock_seed(path: str) -> int | None:
    """The seed this tutorial's zero seed stands for, or ``None`` if it seeds itself as it likes.

    The ledger (``clock_seeds.json``) holds the tutorials that ask ROOT for a zero seed -
    ``gRandom->SetSeed()`` with no argument - which ROOT answers with one made from a
    fresh ``TUUID``, out of the clock and the process id: ROOT's own two runs of such a
    tutorial fill different numbers, so comparing xrdroot's with ROOT's compares nothing.
    Each is given one seed instead, both sides alike: ROOT by a line run before the
    macro, xrdroot by ``--seed``. A tutorial that seeds itself with a number it names
    derives its stream from its own code and is not in the ledger.
    """
    try:
        rows = json.loads(CLOCK_SEEDS.read_text()).get("seeds", {})
    except (OSError, ValueError):
        return None
    found = rows.get(path)
    return None if not found else int(found["seed"])


#: How ROOT's run is told the seed a zero seed stands for: ``gRandom`` becomes a
#: ``TRandom3`` whose ``SetSeed(0)`` is that seed rather than one from a ``TUUID``. It is
#: a ``-e`` line, run before the macro, so that ROOT prints nothing extra and leaves
#: nothing in the working directory for the comparison to trip over.
PINNED_SEED = (
    "class XrdrootPinnedRandom3 : public TRandom3 {{ public: using TRandom3::TRandom3; "
    "void SetSeed(ULong_t seed = 0) override {{ TRandom3::SetSeed(seed ? seed : {seed}); }} }}; "
    "gRandom = new XrdrootPinnedRandom3({seed});"
)


#: How ROOT's run is told what ``time(0)`` answers, for a tutorial that seeds a generator
#: from the clock: a macro definition run before the tutorial's own line stands in for the
#: call, so ROOT's run of such a tutorial is one it repeats, as xrdroot's is with ``--seed``.
PINNED_CLOCK = "#define time(timer) {seed}"


#: The tutorials whose output is made of directories other than their own: those that ROOT's
#: build fills with files of its tests, :data:`.clean.BROUGHT`, which a run kept from before
#: that was done never saw.
READING = {"io/importCode.C": ("io/tree",)}

#: The tutorials that fork workers with output still in C's buffer, which each worker then
#: prints again as it ends: what is written to a terminal once is written to a pipe four times.
FORKING = frozenset({"analysis/parallel/mp_processSelector.C",
                     "legacy/multicore/mp104_processH1.C"})  # fmt: skip

#: How ROOT's run of one prints each line as it is made, as it does on a terminal.
LINE_BUFFERED = "setvbuf(stdout, nullptr, _IOLBF, 0);"


def oracle_command(tutorial: Tutorial, oracle: Oracle, seed: int | None = None) -> list[str]:
    """How ROOT runs the tutorial, given the seed its zero seed stands for if it has one."""
    name = PurePosixPath(tutorial.path).name
    if tutorial.path.endswith(".py"):
        if seed is not None:
            raise ValueError(
                "The seed a clock-seeded tutorial is given is installed by a C++ line run "
                f"before its macro, which {tutorial.path} has none of: a Python tutorial needs "
                "a PyROOT one, and this harness has none to give it."
            )
        return [oracle.python or "python3", name]
    flags = list(tutorial.flags) or ["-b", "-q"]
    return [
        oracle.root,
        *flags,
        *([] if "-l" in flags else ["-l"]),
        *(word for line in _prelude(tutorial.path, seed) for word in ("-e", line)),
        name + tutorial.suffix,
    ]


def _prelude(path: str, seed: int | None) -> list[str]:
    """The C++ lines ROOT is given before the macro: how it is to write its output, and the
    clock and generator its seed stands for."""
    lines = [LINE_BUFFERED] if path in FORKING else []
    if seed is None:
        return lines
    if clock_pinned(path):
        lines.append(PINNED_CLOCK.format(seed=seed))
    return [*lines, PINNED_SEED.format(seed=seed)]


def ci_environment(tutorial: Tutorial) -> dict[str, str]:
    """This process's environment with CI's for the tutorial laid over it."""
    dropped = {*BUILD_TREE_VARIABLES, *BUFFERING_VARIABLES}
    env = {key: value for key, value in os.environ.items() if key not in dropped}
    for entry in tutorial.environment:
        key, _, value = entry.partition("=")
        if key and key not in BUILD_TREE_VARIABLES:
            env[key] = value
    env.setdefault("MPLBACKEND", "AGG")
    env.setdefault("ROOT_BATCH", "1")
    return env


def source_trees(src: Path) -> list[Path]:
    """``src`` and the engine projects' source trees beside it - ``pyrandom/src`` and the
    rest, each a directory with its own ``pyproject.toml`` - so a run imports every engine
    from the checkout being measured, not from wherever an editable install points."""
    engines = src.parent.glob("*/src")
    return [src, *sorted(tree for tree in engines if (tree.parent / "pyproject.toml").is_file())]


def oracle_environment(tutorial: Tutorial, oracle: Oracle, tutorials: Path) -> dict[str, str]:
    env = ci_environment(tutorial)
    env["PYTHONPATH"] = oracle.pythonpath
    env["ROOT_INCLUDE_PATH"] = os.pathsep.join(["{workdir}", str(tutorials / "io" / "tree")])
    env["PATH"] = os.pathsep.join([str(Path(oracle.root).parent), env.get("PATH", "")])
    return env


# --- the harness -----------------------------------------------------------


class Harness:
    """One run of the harness over a catalogue: ROOT's side, xrdroot's, the verdicts."""

    def __init__(
        self,
        settings: Settings,
        tutorials: Mapping[str, Tutorial],
        oracle: Oracle | None,
        log: Callable[[str], None] = lambda line: print(line, file=sys.stderr, flush=True),
    ) -> None:
        self.settings = settings
        self.tutorials = dict(tutorials)
        self.oracle = oracle
        self.log = log
        self.oracles: dict[str, Outcome] = {}
        self.xrdroots: dict[str, Outcome] = {}
        self.skips: dict[str, str] = {}
        self._lock = threading.Lock()
        self._done = 0
        self._total = 0
        self.has_run = self._probe(_HAS_RUN)
        self.has_pyroot = self._probe(_HAS_PYROOT)

    @property
    def writers(self) -> Writers | None:
        """What each side says wrote a file it wrote, when both names are known.

        ROOT names itself ``"ROOT v6.40.04"`` where a file records its writer, and
        xrdroot writes the one name and version its own constant holds. Without an
        oracle run there is nothing to compare against, so nothing is masked.
        """
        if self.oracle is None or not self.oracle.version:
            return None
        try:
            from xrdroot.winfo import WRITER
        except Exception:  # a harness without xrdroot on its path compares as it did
            return None
        return Writers(ours=WRITER, theirs=f"ROOT v{self.oracle.version}")

    # probing

    def _xrdroot_env(self, tutorial: Tutorial | None = None) -> dict[str, str]:
        env = ci_environment(tutorial) if tutorial is not None else dict(os.environ)
        if self.settings.xrdroot_src is not None:
            env["PYTHONPATH"] = os.pathsep.join(map(str, source_trees(self.settings.xrdroot_src)))
        # ROOT answers gROOT->GetTutorialDir() with the tutorials it was
        # installed with, which a hundred-odd tutorials read their data from;
        # xrdroot has none of its own, so it is told where the ones being run
        # are, and both sides read the same files.
        env.setdefault("ROOT_TUTORIAL_DIR", self._tutorial_dir())
        # The datasets the tutorials read over the network are mirrored locally, so
        # that a tutorial's verdict says what the code did, not what the link did:
        # each remote file is copied on its first opening and read from the mirror
        # ever after, the oracle's own outputs being cached the same way.
        env.setdefault("XRDROOT_REMOTE_MIRROR", str(self.settings.cache / "mirror"))
        # ``python3`` is the Python of each side, and what one of them cannot import
        # neither does.
        own = Path(self.settings.xrdroot_python).parent
        path = [own, env.get("PATH"), self._lent_programs()]
        env["PATH"] = os.pathsep.join(str(each) for each in path if each)
        sources = [self._withheld_packages(), env.get("PYTHONPATH")]
        env["PYTHONPATH"] = os.pathsep.join(str(each) for each in sources if each)
        return env

    def _withheld_packages(self) -> Path | None:
        """A directory of the :data:`PACKAGES` ROOT's Python has not, each refusing to be
        imported, if there are any.

        A macro trains the Keras and PyTorch models whose packages it finds and says that it
        skips the rest, so the two sides have to find the same ones."""
        oracle = getattr(self, "oracle", None)
        missing = [name for name in PACKAGES if oracle is not None and not oracle.has_module(name)]
        if not missing:
            return None
        refusing = self.settings.cache.expanduser() / "withheld" / "-".join(missing)
        refusing.mkdir(parents=True, exist_ok=True)
        for name in missing:
            said = f"No module named {name!r}"
            (refusing / f"{name}.py").write_text(f"raise ModuleNotFoundError({said!r})\n")
        return refusing

    def _lent_programs(self) -> Path | None:
        """A directory of links to the :data:`PROGRAMS` only ROOT's side would find, if any.

        ROOT's run has the directory its ``root`` is in on ``PATH``, and what was installed
        beside it, graphviz among that; xrdroot's is given those programs and nothing else of
        ROOT's, which it must never find."""
        oracle = getattr(self, "oracle", None)
        if oracle is None:
            return None
        beside = Path(oracle.root).parent
        found = [beside / name for name in PROGRAMS
                 if shutil.which(name) is None and (beside / name).is_file()]  # fmt: skip
        if not found:
            return None
        digest = hashlib.sha256(str(beside.resolve()).encode()).hexdigest()[:16]
        links = self.settings.cache.expanduser() / "programs" / digest
        links.mkdir(parents=True, exist_ok=True)
        for program in found:
            link = links / program.name
            if not link.exists():
                link.symlink_to(program.resolve())
        return links

    def _tutorial_dir(self) -> str:
        """The tutorials xrdroot is told ROOT has: those being run, and beside them what ROOT
        builds into its own tutorials as it is installed - ``hsimple.root``, which a few
        tutorials read from there - as links in a directory of the cache. It is named
        ``tutorials``, as ROOT's is: ``importCode.C`` writes the directory's name to its file."""
        tutorials = self.settings.tutorials
        built = self._built_tutorial_files()
        if not built or all((tutorials / path.name).exists() for path in built):
            return str(tutorials)
        digest = hashlib.sha256(str(tutorials.resolve()).encode()).hexdigest()[:16]
        overlay = self.settings.cache.expanduser() / "tutorial-dirs" / digest / "tutorials"
        overlay.mkdir(parents=True, exist_ok=True)
        for entry in [*tutorials.iterdir(), *built]:
            link = overlay / entry.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(entry.resolve())
        return str(overlay)

    def _built_tutorial_files(self) -> list[Path]:
        """The files of :data:`BUILT_TUTORIAL_FILES` the oracle's installation has."""
        rootsys = getattr(getattr(self, "oracle", None), "rootsys", "")
        if not rootsys:
            return []
        found = [Path(rootsys) / "tutorials" / name for name in BUILT_TUTORIAL_FILES]
        return [path for path in found if path.is_file()]

    def _probe(self, code: str) -> bool:
        try:
            done = subprocess.run(
                [self.settings.xrdroot_python, "-c", code],
                env=self._xrdroot_env(),
                capture_output=True,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return done.returncode == 0

    def xrdroot_commit(self) -> str:
        src = self.settings.xrdroot_src
        if src is None:
            return ""
        try:
            done = subprocess.run(
                ["git", "-C", str(src), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return done.stdout.strip()

    # what runs

    def skip_reason(self, tutorial: Tutorial) -> str | None:
        """Why ROOT itself does not run this tutorial here, or None."""
        if tutorial.vetoed is not None and not self._beyond_ctest(tutorial):
            return tutorial.vetoed
        if "needs_network" in tutorial.labels and not self.settings.network:
            return "needs the network"
        return self._oracle_lacks(tutorial) if self.oracle is not None else None

    def _beyond_ctest(self, tutorial: Tutorial) -> bool:
        """Was this tutorial kept out of ROOT's tests for a reason the run was told to pass?"""
        reason = tutorial.vetoed or ""
        return any(told in reason for told in self.settings.also_vetoed)

    def _oracle_lacks(self, tutorial: Tutorial) -> str | None:
        """What this ROOT's Python lacks for the tutorial: PyROOT, or a package."""
        assert self.oracle is not None
        if tutorial.language == "py" and self.oracle.python is None:
            return "no Python with PyROOT here"
        missing = [name for name in tutorial.python_deps if not self.oracle.has_module(name)]
        return f"needs Python package {', '.join(missing)}" if missing else None

    def xrdroot_command(self, tutorial: Tutorial) -> list[str] | None:
        """How xrdroot runs the tutorial - or None when the xrdroot under test cannot."""
        name = PurePosixPath(tutorial.path).name
        python = self.settings.xrdroot_python
        if self.has_run:  # ROOT's -n, no logon macros, is the one flag a run can differ by
            quiet = ["-n"] if tutorial.language == "cxx" and "-n" in tutorial.flags else []
            seed = clock_seed(tutorial.path)
            pinned = [] if seed is None else ["--seed", str(seed)]
            return [python, "-m", "xrdroot", "run", *quiet, *pinned, name]
        if tutorial.language == "py" and self.has_pyroot:
            return [python, "-c", _PY_SHIM, name]
        return None

    # running

    def _progress(self, side: str, path: str, result: RunResult, cached: bool) -> None:
        with self._lock:
            self._done += 1
            done, total = self._done, self._total
        how = "cached" if cached else f"{result.runtime:.1f}s"
        status = "timeout" if result.timed_out else f"exit {result.exit_code}"
        self.log(f"[{done}/{total}] {side} {path}: {status} ({how})")

    def _inputs(self, path: str, side: dict[str, Outcome]) -> tuple[Path, ...]:
        before = closure(self.tutorials, [path])[:-1]
        return tuple(side[d].files for d in before if d in side)

    def _oracle_one(self, path: str) -> None:
        assert self.oracle is not None
        tutorial = self.tutorials[path]
        before = closure(self.tutorials, [path])[:-1]
        keys = [self.oracles[d].key for d in before if d in self.oracles]
        key = oracle_key(tutorial, self.settings.tutorials, self.oracle.version, keys)
        entry = self.settings.cache / "oracle" / self.oracle.version / key
        if (entry / "result.json").is_file() and not self.settings.refresh_oracle:
            result = RunResult.load(entry / "result.json")
            self.oracles[path] = Outcome(result, entry / "files", True, key)
            self._progress("ROOT", path, result, True)
            return
        sandbox = Sandbox(
            (self.settings.tutorials / path).parent,
            self._inputs(path, self.oracles),
            entry / "files",
        )
        env = oracle_environment(tutorial, self.oracle, self.settings.tutorials)
        result = run_in_sandbox(
            sandbox,
            oracle_command(tutorial, self.oracle, clock_seed(tutorial.path)),
            env,
            self._timeout(tutorial),
        )
        result.rootsys, result.tutorials = self.oracle.rootsys, str(self.settings.tutorials)
        result.save(entry / "result.json")
        self.oracles[path] = Outcome(result, entry / "files", False, key)
        self._progress("ROOT", path, result, False)

    def _timeout(self, tutorial: Tutorial) -> float:
        return min(self.settings.timeout, 300.0)

    def _xrdroot_one(self, path: str) -> None:
        tutorial = self.tutorials[path]
        command = self.xrdroot_command(tutorial)
        if command is None:
            return
        keep = self.settings.results / "xrdroot" / path
        inputs = self._inputs(path, self.oracles) or self._inputs(path, self.xrdroots)
        sandbox = Sandbox((self.settings.tutorials / path).parent, inputs, keep / "files")
        result = run_in_sandbox(
            sandbox, command, self._xrdroot_env(tutorial), self._timeout(tutorial)
        )
        result.save(keep / "result.json")
        self.xrdroots[path] = Outcome(result, keep / "files")
        self._progress("xrdroot", path, result, False)

    def _waves(self, paths: Sequence[str], work: Callable[[str], None]) -> None:
        with self._lock:
            self._done, self._total = 0, len(paths)
        wanted = set(paths)
        with ThreadPoolExecutor(max_workers=max(1, self.settings.jobs)) as pool:
            for wave in levels(self.tutorials, paths):
                list(pool.map(work, [path for path in wave if path in wanted]))

    def run(self) -> list[dict[str, Any]]:
        """Both sides' runs of every selected tutorial, and a verdict on each."""
        self._can_judge()
        chosen = selected(sorted(self.tutorials), self.settings.only)
        needed = self._unskipped(closure(self.tutorials, chosen))
        if self.oracle is not None and self.settings.run_oracle:
            self._waves(needed, self._oracle_one)
        wanted = set(chosen)
        runnable = [p for p in needed if p in wanted and self._worth_running(p)]
        if self.settings.run_xrdroot:
            self._waves(runnable, self._xrdroot_one)
        return [self.verdict(path) for path in chosen]

    def _can_judge(self) -> None:
        """Load what compares pictures now, or stop: the verdicts come hours from here."""
        if self.oracle is not None and self.settings.run_xrdroot:
            strict_comparer()

    def _unskipped(self, paths: Iterable[str]) -> list[str]:
        """The paths ROOT runs here; the others' reasons are kept in :attr:`skips`."""
        kept = []
        for path in paths:
            reason = self.skip_reason(self.tutorials[path])
            if reason is None:
                kept.append(path)
            else:
                self.skips[path] = reason
        return kept

    def _worth_running(self, path: str) -> bool:
        outcome = self.oracles.get(path)
        if outcome is None:
            return self.oracle is None or not self.settings.run_oracle
        tutorial = self.tutorials[path]
        return classify.oracle_failure(outcome.result, tutorial.passrc, tutorial.failregex) is None

    # judging

    def verdict(self, path: str) -> dict[str, Any]:
        tutorial = self.tutorials[path]
        oracle, mine = self.oracles.get(path), self.xrdroots.get(path)
        record: dict[str, Any] = {
            "path": path,
            "area": tutorial.area,
            "language": tutorial.language,
            "test": tutorial.test,
            "labels": [label for label in tutorial.labels if label != "tutorial"],
            "depends": list(tutorial.depends),
            "oracle": _side(oracle, passrc=tutorial.passrc),
            "xrdroot": _side(mine),
            "details": [],
            "images": [],
            "extra_files": [],
        }
        status, reason = self._judged(tutorial, oracle, mine, record)
        record["status"], record["reason"] = status, reason
        if self._beyond_ctest(tutorial):
            record["beyond_ctest"] = tutorial.vetoed
        return record

    def _judged(
        self,
        tutorial: Tutorial,
        oracle: Outcome | None,
        mine: Outcome | None,
        record: dict[str, Any],
    ) -> tuple[str, str]:
        if tutorial.path in self.skips:
            return "SKIP", self.skips[tutorial.path]
        if oracle is not None:
            failed = classify.oracle_failure(oracle.result, tutorial.passrc, tutorial.failregex)
            if failed is not None:
                record["details"].append(_tail(oracle.result.stderr or oracle.result.stdout))
                return "ORACLE-FAIL", failed
        if mine is None:
            if not self.settings.run_xrdroot:
                return "SKIP", ORACLE_ONLY
            if self.xrdroot_command(tutorial) is None:
                return "FAIL", classify.NO_RUN
            return "ORACLE-FAIL", "no ROOT run to compare with"
        crashed = self._crash(tutorial, oracle, mine.result)
        if crashed is not None:
            record["details"].append(_tail(mine.result.stderr))
            return crashed
        if oracle is None:
            return "ORACLE-FAIL", "xrdroot ran; no ROOT run to compare with"
        return self._compared(tutorial, oracle, mine, record)

    def _crash(
        self, tutorial: Tutorial, oracle: Outcome | None, mine: RunResult
    ) -> tuple[str, str] | None:
        expected = oracle.result.exit_code if oracle is not None else tutorial.passrc
        broke = mine.timed_out or mine.exit_code is None or mine.exit_code < 0
        # a traceback ROOT's run ends with too is of a program the tutorial starts, as both do
        theirs = classify.last_exception(oracle.result.stderr) if oracle is not None else None
        traced = classify.last_exception(mine.stderr) not in (None, theirs)
        if broke or traced or mine.exit_code not in (expected, 0):
            return tuple(classify.failure(mine))  # type: ignore[return-value]
        line = classify.matched_failure(mine.stdout + "\n" + mine.stderr, tutorial.failregex)
        if line is not None:
            return "FAIL", f"printed {classify._masked(line)!r}"
        return None

    def _flaky(self, tutorial: Tutorial) -> str | None:
        """Why this tutorial's verdict cannot be a promise, if its own ROOT run varies."""
        try:
            rows = json.loads(FLAKY.read_text()).get("varying", {})
        except (OSError, ValueError):
            return None
        found = rows.get(tutorial.path)
        if not found:
            return None
        return (
            "ROOT's own run of this tutorial is not the same twice, so neither side's output is a "
            f"property of the code: {found[0]['draw']}"
        )

    def _pinned(self, tutorial: Tutorial) -> str | None:
        """Why this tutorial's difference is a recorded numerical path, if it is in the ledger.

        The ledger (``machine.json``) holds the tutorials whose divergence from the
        oracle was measured once with the tutorial's own data and classed as a
        last-bit numerical path - iminuit against Minuit2 on this machine - not a
        defect to fix. Pinned is the truth of that: the run is not a PASS, but it
        is not a promise broken either.
        """
        try:
            rows = json.loads(PINNED.read_text()).get("pinned", {})
        except (OSError, ValueError):
            return None
        found = rows.get(tutorial.path)
        if not found:
            return None
        return (
            f"{found['draw']} - {found['why']}"
        )

    def _compared(
        self, tutorial: Tutorial, oracle: Outcome, mine: Outcome, record: dict[str, Any]
    ) -> tuple[str, str]:
        varying = self._flaky(tutorial)
        if varying is not None:
            record["details"].append(varying)
            record["images"] = []
            return "FLAKY", varying
        found, images, extra = self._one_comparison(tutorial, oracle.result, oracle.files, mine)
        if found:
            for result, files in known_orders(tutorial.path):
                if not result.files:  # kept as what it printed: see ``variance._store``
                    result, files = replace(result, files=oracle.result.files), oracle.files
                if not self._one_comparison(tutorial, result, files, mine)[0]:
                    record["details"].append(
                        "differs from the cached ROOT run only by which way its sets iterate; "
                        "matches ROOT's other recorded order exactly"
                    )
                    return "PASS", ""
        record["images"].extend(images)
        record["extra_files"] = extra
        record["details"].extend(line for _, line in found)
        if not found:
            return "PASS", ""
        pinned = self._pinned(tutorial)
        if pinned is not None:
            record["details"].insert(0, pinned)
            return "PINNED", pinned
        return "DIFF", found[0][0]

    def _one_comparison(
        self, tutorial: Tutorial, theirs: RunResult, theirs_files: Path, mine: Outcome
    ) -> tuple[list[tuple[str, str]], list[dict[str, Any]], list[str]]:
        """One ROOT output against xrdroot's run: what differs, image scores, extras."""
        found: list[tuple[str, str]] = []
        images: list[dict[str, Any]] = []
        ours = mine.result
        if theirs.exit_code != ours.exit_code:
            found.append(("exit code", f"exit code {ours.exit_code}, ROOT {theirs.exit_code}"))
        paths = (self._paths(theirs), self._paths(ours))
        python = tutorial.language == "py"
        stdout = compare_streams(theirs.stdout, ours.stdout, paths, self.settings.tolerance,
                                 python, self.writers)  # fmt: skip
        if stdout is not None:
            found.append(("stdout", f"stdout {stdout}"))
        for compared in compare_files(
            theirs.files, ours.files, (theirs_files, mine.files), self.settings.tolerance,
            paths, self.writers,
        ):  # fmt: skip
            if compared.score is not None:
                images.append({"file": compared.name, "score": compared.score,
                               "method": compared.method})  # fmt: skip
            found.extend((_diff_kind(compared.kind, line), line) for line in compared.differences)
        return found, images, extra_files(theirs.files, ours.files)

    def _paths(self, result: RunResult) -> dict[str, str]:
        """The directories a run's output names, each masked as what it is.

        ROOT's ``gROOT->GetTutorialDir()`` is its installation's own
        ``tutorials`` - not the checkout the harness was given, which is what
        xrdroot answers - so both are masked the same: as the tutorials. What
        ROOT keeps in its installation's ``etc``, xrdroot keeps in its own
        package's, so that is masked as where ROOT is installed.
        """
        paths = {result.workdir: "<workdir>", str(self.settings.tutorials): "<tutorials>"}
        paths[self._tutorial_dir()] = "<tutorials>"  # the links beside them, when there are
        if self.settings.xrdroot_src is not None:
            paths[str(self.settings.xrdroot_src / "xrdroot")] = "<rootsys>"
        if self.oracle is not None and self.oracle.rootsys:
            paths[self.oracle.rootsys] = "<rootsys>"
            paths[str(Path(self.oracle.rootsys) / "tutorials")] = "<tutorials>"
        # A result the cache kept names the clean copies of the run that made it.
        if result.rootsys:
            paths[result.rootsys] = "<rootsys>"
            paths[str(Path(result.rootsys) / "tutorials")] = "<tutorials>"
        if result.tutorials:
            paths[result.tutorials] = "<tutorials>"
        return paths


def _diff_kind(kind: str, line: str) -> str:
    if "ROOT wrote it, xrdroot did not" in line:
        return f"missing output ({kind})"
    return {"root": "ROOT file differs", "image": "image differs"}.get(kind, f"{kind} file differs")


def _side(outcome: Outcome | None, **extra: Any) -> dict[str, Any] | None:
    if outcome is None:
        return None
    result = outcome.result
    return {
        "exit_code": result.exit_code,
        "timed_out": result.timed_out,
        "runtime": result.runtime,
        "cached": outcome.cached,
        "files": sorted(result.files),
        **extra,
    }


def _tail(text: str, lines: int = 12) -> str:
    kept = [line for line in text.splitlines() if line.strip()]
    return "\n".join(kept[-lines:])
