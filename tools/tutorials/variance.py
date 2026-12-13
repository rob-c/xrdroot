"""Measuring whether ROOT's own run of a tutorial is the same twice.

A ``.py`` tutorial that hands RooFit a Python ``set`` - ``RooDataSet("ds", "ds", {x, y},
Import=tree)`` - has as many outputs as the set has orders, and PyROOT picks one by where
the process happens to put the objects: measured on ``rf102_dataimport.py``, ROOT prints
``1) x = 0.0174204`` seven times in ten and ``1) x = 9.46654`` three times, and the PNG it
draws differs with them. Nothing this tree does can make such a tutorial the same twice, so
the harness cannot promise it: a tutorial whose own oracle is not reproducible is recorded
as ``FLAKY`` (``harness.FLAKY``) and the ratchet treats it as neither a gain nor a loss.

This module is the measurement behind that record: repeat ROOT's run, compare each with the
first, and say in one sentence how they differ.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import Any

from .catalog import Tutorial
from .compare import Tolerance, compare_files, normalise
from .environment import Oracle
from .harness import FLAKY, Settings, clock_seed, oracle_command, oracle_environment
from .runner import RunResult, Sandbox, run_in_sandbox

__all__ = [
    "distinct",
    "distinctive_line",
    "file_difference",
    "record_order",
    "same_order",
    "same_output",
    "tutorial_named",
    "varying",
]

#: How much of a contrasting line the recorded sentence quotes.
QUOTE = 60

#: A word or a number of an output, apart from what a list is written with.
WORD = re.compile(r"[^\s,()\[\]{}]+")

#: Where two runs' outputs were kept, one directory each, in the order the runs are named.
Places = tuple[Path, Path]


def same_output(one: RunResult, other: RunResult, places: Places | None = None) -> bool:
    """Whether two runs of one tutorial produced the same thing, in whatever order.

    A ``.py`` tutorial's ``print`` and RooFit's message stream are two streams into one
    file, so even two unchanged runs interleave them differently; what a draw *is* is which
    lines it has, so the streams are compared as sorted normalised lines, and the outputs'
    checksums, so a run that drew a different picture is never the same draw. Given the
    directories the two runs' outputs were kept in, ``places``, outputs whose checksums
    differ are compared as the judge compares them instead: a ROOT file carries the time it
    was written and an identifier of its own, so two writings of the same values are never
    the same bytes.
    """
    if one.exit_code != other.exit_code or sorted(one.files) != sorted(other.files):
        return False
    if one.files != other.files and (places is None or file_difference(one, other, places)):
        return False
    theirs = sorted(normalise(other.stdout)), sorted(normalise(other.stderr))
    mine = sorted(normalise(one.stdout)), sorted(normalise(one.stderr))
    return mine == theirs


def same_order(one: RunResult, other: RunResult) -> bool:
    """Whether two runs printed their lines in the same order, as the judge compares them."""
    if one.exit_code != other.exit_code:
        return False
    return normalise(one.stdout) == normalise(other.stdout)


def distinctive_line(one: RunResult, other: RunResult, places: Places | None = None) -> str:
    """How one run's output differs from another's, in one sentence.

    A draw differs from another by *which lines* it has, so the sentence quotes the first
    line one has and the other does not, and the first the other has and this one does not -
    for a tutorial whose order varies, that is the observable it lists where the other names
    the other one. A draw whose lines are the same differs in an output: given where the
    outputs were kept, the sentence is the judge's first difference between them.
    """
    mine, theirs = normalise(one.stdout), normalise(other.stdout)
    extra = Counter(mine) - Counter(theirs)
    missing = Counter(theirs) - Counter(mine)
    if not extra and not missing:
        found = None if places is None else file_difference(one, other, places)
        return "a different file" if found is None else f"a different file: {found}"
    head = next(iter(extra), None)
    absent = next(iter(missing), None)
    said = f"{head.strip()[:QUOTE]!r}" if head is not None else "no line of its own"
    return said + (f" where the other run has {absent.strip()[:QUOTE]!r}" if absent else "")


def _one(tutorial: Tutorial, settings: Settings, oracle: Oracle, keep: Path) -> RunResult:
    sandbox = Sandbox((settings.tutorials / tutorial.path).parent, (), keep / "files")
    env = oracle_environment(tutorial, oracle, settings.tutorials)
    return run_in_sandbox(
        sandbox, oracle_command(tutorial, oracle, clock_seed(tutorial.path)), env, settings.timeout
    )


def file_difference(one: RunResult, other: RunResult, places: Places) -> str | None:
    """The first way two runs' outputs differ in what they hold, as the judge compares them -
    values within its tolerance, pictures by their likeness - or ``None`` if they do not."""
    for found in compare_files(one.files, other.files, places, Tolerance()):
        if found.differences:
            return found.differences[0]
    return None


def distinct(
    tutorial: Tutorial, settings: Settings, oracle: Oracle, runs: int, work: Path
) -> list[tuple[RunResult, Path]]:
    """ROOT's own runs of one tutorial, one per distinct draw, in the order they came, each
    with the directory its outputs were kept in."""
    found: list[tuple[RunResult, Path]] = []
    for number in range(1, max(1, runs) + 1):
        keep = work / tutorial.path / str(number)
        result = _one(tutorial, settings, oracle, keep)
        if not any(same_output(result, one, (keep / "files", kept)) for one, kept in found):
            found.append((result, keep / "files"))
    return found


def varying(
    tutorial: Tutorial, settings: Settings, oracle: Oracle, runs: int, work: Path
) -> list[dict[str, Any]]:
    """The rows a tutorial's own variance is recorded as, or none when ROOT is repeatable.

    One row per draw after the first: what it has that the first does not, and what the first
    has that it does not - the sentence a reader needs to see that this tutorial is not the
    tree's to make repeatable.
    """
    found = distinct(tutorial, settings, oracle, runs, work)
    if len(found) < 2:
        return []
    first, kept = found[0]
    return [
        {"path": tutorial.path, "draw": distinctive_line(one, first, (place, kept)), "runs": runs}
        for one, place in found[1:]
    ]


def recorded(index: Path = FLAKY) -> dict[str, list[dict[str, Any]]]:
    """The tutorials already recorded as varying, by path."""
    try:
        found: dict[str, list[dict[str, Any]]] = json.loads(index.read_text()).get("varying", {})
    except (OSError, ValueError):
        return {}
    return found


def keep(rows: Sequence[dict[str, Any]], index: Path = FLAKY) -> int:
    """Add ``rows`` to the record, one per path, and say how many are new."""
    known = recorded(index)
    added = 0
    for row in rows:
        entries = known.setdefault(str(row["path"]), [])
        if any(one["draw"] == row["draw"] for one in entries):
            continue
        entries.append(dict(row))
        added += 1
    index.write_text(json.dumps({"varying": known}, indent=1) + "\n")
    return added


def tutorial_named(catalogue: dict[str, Tutorial], wanted: str) -> Tutorial:
    """The catalogue's tutorial called ``wanted`` - its path, or a unique end of it."""
    if wanted in catalogue:
        return catalogue[wanted]
    matches = [one for path, one in catalogue.items() if path.endswith(wanted)]
    if len(matches) != 1:
        raise KeyError(f"{wanted!r} names {len(matches)} tutorials; give a path the catalogue has")
    return matches[0]


def paths(catalogue: dict[str, Tutorial], wanted: Sequence[str]) -> list[Tutorial]:
    """The tutorials ``wanted`` names, each resolved against the catalogue."""
    return [tutorial_named(catalogue, one) for one in wanted]


def _runs(
    tutorial: Tutorial, settings: Settings, oracle: Oracle, runs: int, work: Path
) -> list[tuple[RunResult, Path]]:
    """ROOT's own runs of one tutorial, each with the directory its outputs were kept in."""
    found: list[tuple[RunResult, Path]] = []
    for number in range(1, max(1, runs) + 1):
        keep = work / tutorial.path / str(number)
        sandbox = Sandbox((settings.tutorials / tutorial.path).parent, (), keep / "files")
        env = oracle_environment(tutorial, oracle, settings.tutorials)
        run = run_in_sandbox(
            sandbox,
            oracle_command(tutorial, oracle, clock_seed(tutorial.path)),
            env,
            settings.timeout,
        )
        found.append((run, keep / "files"))
    return found


def _store(tutorial: Tutorial, result: RunResult, files: Path, index: Path, draw: str) -> None:
    """One whole ROOT run kept as a ``known_orders`` entry: its ``result.json`` and its outputs.

    A run that leaves directories - TMVA's weights are megabytes of them - is kept as what it
    printed alone, and what is matched with it has its files held to the cached run's.
    """
    rows = json.loads(index.read_text()) if index.is_file() else {"orders": {}}
    known = rows.setdefault("orders", {}).setdefault(tutorial.path, [])
    target = index.parent / PurePosixPath(tutorial.path).name / str(len(known) + 1)
    target.mkdir(parents=True, exist_ok=True)
    if files.is_dir() and any(one.is_dir() for one in files.iterdir()):
        result = replace(result, files={})
        files = target / "none"
    result.save(target / "result.json")
    if files.is_dir():
        (target / "files").mkdir(exist_ok=True)
        for one in files.iterdir():
            (target / "files" / one.name).write_bytes(one.read_bytes())
    known.append({"draw": draw, "entry": str(target.relative_to(index.parent))})
    index.write_text(json.dumps(rows, indent=1) + "\n")


def _said(result: RunResult) -> Counter[str]:
    """The words and numbers a run printed, whatever order and list each was printed in."""
    return Counter(WORD.findall("\n".join(normalise(result.stdout))))


def record_order(
    tutorial: Tutorial,
    settings: Settings,
    oracle: Oracle,
    runs: int,
    work: Path,
    index: Path | None = None,
) -> int:
    """Record ROOT's own other draws of a tutorial where only their *order* differs.

    RooFit's message stream and a script's ``print`` are two buffers into one file, and ROOT
    interleaves them differently run to run - so the harness, which compares positionally,
    fails an output ROOT itself produced against the one draw it has cached. Such a run is
    not a difference in *content*: its words and numbers are the same, in another order - of
    lines, or within one that lists a Python set, as ``(hc_bkg,hc_sig)`` does. Each is kept as
    one more of ``known_orders``' entries, which is what a match is tested against, and the
    recording says so in its own sentence. A run with a word or a number the first has not is
    a different finding - that is ``varying``', and the two are never mixed.
    """
    from .harness import KNOWN_ORDERS, known_orders

    index = index if index is not None else KNOWN_ORDERS
    recorded = [one for one, _ in known_orders(tutorial.path)]
    reference: Counter[str] | None = None
    for one in recorded:
        reference = _said(one)
        break
    added = 0
    draws = _runs(tutorial, settings, oracle, runs, work)
    for number, (result, files) in enumerate(draws, start=1):
        said = _said(result)
        if reference is None:
            reference = said
            continue
        if said != reference or any(same_order(result, one) for one in recorded):
            continue
        _store(tutorial, result, files, index,
               f"ROOT's own other draw of this tutorial, run {number}: the same words "
               "and numbers, in another order")  # fmt: skip
        recorded.append(result)
        added += 1
    return added
