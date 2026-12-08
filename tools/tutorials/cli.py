"""``python -m tools.tutorials``: the harness's command line.

python -m tools.tutorials run --tutorials DIR [--only hist/ --jobs N --timeout S]
                              [--refresh-oracle] [--oracle-only | --no-oracle]
python -m tools.tutorials report [--results DIR/results.json]
python -m tools.tutorials list --tutorials DIR [--only ...]
python -m tools.tutorials ratchet RESULTS.json [--rerun-timeouts]
python -m tools.tutorials baseline RESULTS.json
python -m tools.tutorials record-flaky PATH... [--runs N] [--index tools/tutorials/flaky.json]
python -m tools.tutorials record-order PATH... [--runs N]
python -m tools.tutorials api-coverage [--oracle-prefix PREFIX | --inventory JSON]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import api_coverage, ratchet, report, unsupported
from .catalog import catalog
from .clean import clean_copy, oracle_prefix
from .compare import Tolerance
from .environment import cmake_variables, find_oracle, root_config, targets
from .harness import (
    BUILT_TUTORIAL_FILES,
    DEFAULT_CACHE,
    FLAKY,
    KNOWN_ORDERS,
    Harness,
    Settings,
    selected,
)

__all__ = ["main", "parser"]

#: The repository this harness is in, whose ``src`` is the xrdroot measured by default.
REPOSITORY = Path(__file__).resolve().parents[2]


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog="python -m tools.tutorials",
        description="Run ROOT's tutorials under ROOT and under xrdroot, and compare.",
    )
    commands = top.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run the tutorials and write the reports")
    _common(run)
    run.add_argument(
        "--jobs", "-j", type=int, default=default_jobs(), help=f"parallel runs ({default_jobs()})"
    )
    run.add_argument("--timeout", type=float, default=300.0, help="seconds per run (300)")
    run.add_argument("--refresh-oracle", action="store_true", help="rerun ROOT, ignoring the cache")
    run.add_argument("--network", action="store_true", help="run tutorials that need the network")
    run.add_argument(
        "--in-place",
        action="store_true",
        help="run in --tutorials and in ROOT's own installation, not in clean copies of them",
    )
    run.add_argument("--oracle-only", action="store_true", help="run ROOT only: fill the cache")
    run.add_argument("--no-oracle", action="store_true", help="run xrdroot only, uncompared")
    run.add_argument("--out", type=Path, help="where results go (CACHE/results)")
    run.add_argument(
        "--also-vetoed", action="append", default=[], metavar="REASON",
        help="run the tutorials ROOT's CMakeLists vetoes for REASON (a substring, e.g. "
        "'needs a display (GUI)'): counted apart, never in the ratchet's baseline",
    )
    run.add_argument("--python", default=sys.executable, help="the Python that runs xrdroot")
    run.add_argument(
        "--xrdroot-src", type=Path, default=REPOSITORY / "src", help="put on PYTHONPATH"
    )
    run.add_argument("--rtol", type=float, default=1e-6, help="relative tolerance for numbers")
    run.add_argument("--atol", type=float, default=1e-12, help="absolute tolerance for numbers")
    run.add_argument("--image-threshold", type=float, default=0.95, help="least image similarity")
    listing = commands.add_parser("list", help="the tutorials and how ROOT's CMakeLists runs them")
    _common(listing)
    again = commands.add_parser("report", help="redraw summary.md and report.html from results")
    again.add_argument(
        "--results", type=Path, default=DEFAULT_CACHE.expanduser() / "results" / "results.json"
    )
    check = commands.add_parser("ratchet", help="fail if a formerly passing tutorial regresses")
    check.add_argument("results", type=Path)
    check.add_argument("--baseline", type=Path, default=ratchet.BASELINE)
    check.add_argument("--rerun-timeouts", action="store_true", help="recheck timeouts alone")
    baseline = commands.add_parser("baseline", help="record statuses from a full run")
    baseline.add_argument("results", type=Path)
    baseline.add_argument("--output", type=Path, default=ratchet.BASELINE)
    order = commands.add_parser(
        "record-order",
        help="record ROOT's own other draw of a tutorial, where only the order differs",
    )
    _common(order)
    order.add_argument(
        "tutorials_to_record", nargs="+", metavar="TUTORIAL", help="a path, or an end of one"
    )
    order.add_argument("--runs", "-n", type=int, default=6, help="ROOT runs to draw from (6)")
    order.add_argument("--index", type=Path, default=KNOWN_ORDERS, help="the recorded draws' index")
    flaky = commands.add_parser(
        "record-flaky", help="record a tutorial whose own ROOT run is not the same twice"
    )
    _common(flaky)
    flaky.add_argument(
        "tutorials_to_record", nargs="+", metavar="TUTORIAL", help="a path, or an end of one"
    )
    flaky.add_argument("--runs", "-n", type=int, default=5, help="ROOT runs to draw from (5)")
    flaky.add_argument("--index", type=Path, default=FLAKY, help="the record of varying tutorials")
    refused = commands.add_parser(
        "unsupported", help="group a run's refusals by cause, biggest first"
    )
    refused.add_argument("results", type=Path, help="a run's results.json")
    api = commands.add_parser("api-coverage", help="compare ROOT's public API by library")
    api.add_argument("--oracle-prefix", type=Path)
    api.add_argument("--root-python")
    api.add_argument("--inventory", type=Path, help="reuse a previously exported api-oracle.json")
    api.add_argument("--libraries", nargs="+", default=list(api_coverage.LIBRARIES))
    api.add_argument("--out", type=Path, default=Path("/tmp/harness/api"))
    return top


def default_jobs() -> int:
    """How many tutorials run at once when none is asked for: one a core.

    Two cores are kept back for the ROOT oracle half of each pair and for whatever else the
    machine is doing, and the width is capped so a many-core runner does not open a hundred
    turtles.
    """
    cores = os.cpu_count() or 1
    return max(1, min(cores - 2, 8))


def _common(command: argparse.ArgumentParser) -> None:
    command.add_argument("--tutorials", type=Path, required=True, help="ROOT's tutorials directory")
    command.add_argument("--only", action="append", default=[], help="a directory or file prefix")
    command.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="the oracle cache")
    command.add_argument(
        "--oracle-prefix",
        type=Path,
        help="the ROOT installation to compare with ($XRDROOT_ORACLE_PREFIX, "
        "~/.local/root-oracle, else root-config on PATH)",
    )
    command.add_argument("--root-python", help="the Python whose PyROOT runs .py tutorials")
    command.add_argument(
        "--features",
        help="ROOT build options to assume, space-separated, instead of root-config's "
        "(with no ROOT here: which tutorials a ROOT built so would run)",
    )


def _catalogue(args: argparse.Namespace) -> tuple[dict[str, Any], Any]:
    oracle = find_oracle(root_config(args.oracle_prefix), args.root_python)
    tutorials = args.tutorials.resolve()
    features = oracle.features if oracle is not None else frozenset()
    if args.features is not None:
        features = frozenset(args.features.replace(",", " ").split())
    python = (oracle.python if oracle is not None else None) or ""
    module = oracle.has_module if oracle is not None else (lambda name: False)
    found = catalog(
        tutorials, cmake_variables(features, tutorials, python), targets(features), module
    )
    return found, oracle


def _clean(args: argparse.Namespace) -> None:
    """Point the run at two fresh, clean copies of the tutorials (see :mod:`.clean`).

    xrdroot runs in the first; ROOT is installed again around the second, so that its
    ``GetTutorialDir`` - which it takes from where it is installed - names the same files
    xrdroot's does. Both are made under the run's results, afresh each run.
    """
    source = args.tutorials.resolve()
    args.tutorials_source = source
    oracle = find_oracle(root_config(args.oracle_prefix), args.root_python)
    base = (args.out or args.cache.expanduser() / "results") / "clean"
    rootsys = Path(oracle.rootsys) if oracle is not None and oracle.rootsys else None
    built = [rootsys / "tutorials" / name for name in BUILT_TUTORIAL_FILES] if rootsys else []
    args.tutorials = clean_copy(source, base / "xrdroot", built)
    if rootsys is None:
        return
    prefix = oracle_prefix(rootsys, base / "root", source, BUILT_TUTORIAL_FILES)
    args.oracle_prefix = prefix
    if args.root_python and Path(args.root_python).is_relative_to(rootsys):
        args.root_python = str(prefix / Path(args.root_python).relative_to(rootsys))


def _run(args: argparse.Namespace) -> int:
    if not args.in_place:
        _clean(args)
    found, oracle = _catalogue(args)
    if oracle is None:
        print("no ROOT found: xrdroot is run uncompared", file=sys.stderr)
    settings = Settings(
        tutorials=args.tutorials.resolve(),
        cache=args.cache.expanduser(),
        out=args.out,
        jobs=args.jobs,
        timeout=args.timeout,
        refresh_oracle=args.refresh_oracle,
        network=args.network,
        xrdroot_python=args.python,
        xrdroot_src=args.xrdroot_src,
        tolerance=Tolerance(args.rtol, args.atol, args.image_threshold),
        only=tuple(args.only),
        run_oracle=not args.no_oracle,
        run_xrdroot=not args.oracle_only,
        also_vetoed=tuple(args.also_vetoed),
    )
    harness = Harness(settings, found, oracle)
    records = harness.run()
    meta = {
        "root_version": oracle.version if oracle else None,
        "root_features": sorted(oracle.features) if oracle else [],
        "root_python": oracle.python if oracle else None,
        "oracle_prefix": oracle.rootsys if oracle else None,
        "cache": str(settings.cache),
        "network": settings.network,
        "tutorials_dir": str(settings.tutorials),
        "tutorials_source": str(getattr(args, "tutorials_source", settings.tutorials)),
        "xrdroot_python": settings.xrdroot_python,
        "xrdroot_src": str(settings.xrdroot_src),
        "xrdroot_commit": harness.xrdroot_commit(),
        "xrdroot_has_run": harness.has_run,
        "xrdroot_has_pyroot": harness.has_pyroot,
        "only": list(settings.only),
        "jobs": settings.jobs,
        "timeout": settings.timeout,
        "tolerance": asdict(settings.tolerance),
        "oracle_only": args.oracle_only,
        "no_oracle": args.no_oracle,
        "also_vetoed": list(args.also_vetoed),
    }
    doc = report.document(records, meta)
    for path in report.write(doc, settings.results):
        print(path)
    print(json.dumps(doc["counts"]))
    return 0


def _list(args: argparse.Namespace) -> int:
    found, _ = _catalogue(args)
    for path in selected(sorted(found), args.only):
        tutorial = found[path]
        why = tutorial.vetoed or f"rc={tutorial.passrc} deps={','.join(tutorial.depends) or '-'}"
        print(f"{path}\t{tutorial.test or '-'}\t{why}")
    return 0


def _report(args: argparse.Namespace) -> int:
    doc = json.loads(args.results.read_text())
    if doc.get("schema") != report.SCHEMA:
        print(
            f"{args.results}: schema {doc.get('schema')!r}, not {report.SCHEMA!r}: a run "
            f"recorded before ROOT's wall times stopped being compared with xrdroot's "
            f"cannot be redrawn, so run the tutorials again",
            file=sys.stderr,
        )
        return 2
    doc = {**report.document(doc["tutorials"], doc["meta"]), **doc}
    for path in report.write(doc, args.results.parent):
        print(path)
    return 0


def _ratchet(args: argparse.Namespace) -> int:
    doc = json.loads(args.results.read_text())
    baseline = json.loads(args.baseline.read_text())
    failed = ratchet.regressions(baseline, doc)
    retries = ratchet.recheck(doc, failed, args.results.parent / "timeout-rechecks") \
        if args.rerun_timeouts else {}
    failures = 0
    for record in failed:
        path = record["path"]
        if retries.get(path, {}).get("status") == "PASS":
            print(f"{path}: timeout passed when rerun alone")
        else:
            failures += 1
            print(f"{path}: PASS -> {record['status']}: {record.get('reason', '')}")
    print(f"{failures} tutorial regressions")
    return int(bool(failures))


def _baseline(args: argparse.Namespace) -> int:
    ratchet.write_baseline(json.loads(args.results.read_text()), args.output)
    print(args.output)
    return 0


def _record_order(args: argparse.Namespace) -> int:
    """Record ROOT's own other draws of the tutorials named, where only their order differs."""
    from . import variance

    found, oracle = _catalogue(args)
    if oracle is None:
        raise ValueError("no ROOT oracle to draw from: pass --oracle-prefix")
    settings = Settings(tutorials=args.tutorials.resolve(), cache=args.cache.expanduser())
    total = 0
    for tutorial in variance.paths(found, args.tutorials_to_record):
        added = variance.record_order(
            tutorial, settings, oracle, args.runs, settings.cache / "orders", index=args.index
        )
        print(f"{tutorial.path}: {added} other draw(s) recorded")
        total += added
    return 0


def _record_flaky(args: argparse.Namespace) -> int:
    """Repeat ROOT's own runs and record the tutorials whose output is not the same twice."""
    from . import variance

    found, oracle = _catalogue(args)
    if oracle is None:
        raise ValueError("no ROOT oracle to compare runs of: pass --oracle-prefix")
    settings = Settings(tutorials=args.tutorials.resolve(), cache=args.cache.expanduser())
    rows: list[dict[str, Any]] = []
    for tutorial in variance.paths(found, args.tutorials_to_record):
        work = settings.cache / "varying"
        rows.extend(variance.varying(tutorial, settings, oracle, args.runs, work))
    added = variance.keep(rows, args.index)
    print(f"{added} draw(s) recorded across {len({row['path'] for row in rows})} tutorial(s)")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    commands = {"run": _run, "list": _list, "report": _report, "ratchet": _ratchet,
                "baseline": _baseline, "record-flaky": _record_flaky,
                "record-order": _record_order, "api-coverage": api_coverage.run,
                "unsupported": unsupported.run}  # fmt: skip
    try:
        return commands[args.command](args)
    except (OSError, ValueError) as why:
        print(str(why), file=sys.stderr)
        return 2
