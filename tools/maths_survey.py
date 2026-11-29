"""How much of ROOT's maths API xrdroot answers, class by class.

    $ python tools/maths_survey.py                     # the table, per library
    $ python tools/maths_survey.py --missing --top 20  # the biggest gaps first
    $ python tools/maths_survey.py --library GenVector --missing
    $ python tools/maths_survey.py --json tools/maths_baseline.json     # record
    $ python tools/maths_survey.py --ratchet tools/maths_baseline.json  # exit 1 on a loss

ROOT's maths lives in seven libraries - `MathCore`, `MathMore`, `GenVector`,
`Minuit2`, `Minuit`, `Matrix` and `Smatrix` - and ROOT's dictionary knows 668
classes in them, 475 of which this project did not answer when the inventory was
taken. `tools/maths_api.json` is that inventory: each class with the public method
names ROOT declares for it, deduplicated into *shapes* because most of the 668 are
instantiations of a few templates.

The survey asks xrdroot's `ROOT` namespace the same way `tools/tutorials/api_coverage`
does: a name that resolves is present, and each declared method is then looked for
under ROOT's spelling (`operator=` is `_assign`, a constructor `__init__`). So the
two numbers - classes answered, methods answered - stay separate, and a class with
a third of its methods is not counted as done.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if str(Path(__file__).resolve().parents[1]) not in sys.path:  # `python tools/maths_survey.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.tutorials.api_coverage import _attribute, presence

#: The libraries that carry ``ROOT::Math``, ``ROOT::Fit`` and ``ROOT::Minuit2``.
LIBRARIES = ("MathCore", "MathMore", "GenVector", "Minuit2", "Minuit", "Matrix", "Smatrix")

#: Where the inventory is, unless ``--inventory`` names another dump.
SPEC = Path(__file__).with_name("maths_api.json")


@dataclass(frozen=True)
class Entry:
    """One class in the inventory: where it lives, and the methods ROOT declares."""

    name: str
    library: str
    methods: tuple[str, ...]


@dataclass
class Measured:
    """What xrdroot answers for one class, and which of its methods it answers."""

    entry: Entry
    status: str
    reason: str = ""
    present: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def load(path: Path | str = SPEC) -> dict[str, Any]:
    """The inventory spec, whatever shape it is stored in."""
    return json.loads(Path(path).read_text())


def entries(inventory: Mapping[str, Any], libraries: Iterable[str] = LIBRARIES) -> list[Entry]:
    """The maths classes of an inventory, in its own order, with their methods expanded."""
    wanted = set(libraries)
    shapes = inventory.get("shapes")
    found = []
    for item in inventory["classes"]:
        if item["library"] not in wanted:
            continue
        declared = shapes[item["shape"]] if shapes is not None else item["methods"]
        found.append(Entry(str(item["name"]), str(item["library"]), tuple(declared)))
    return found


def _root() -> Any:
    import importlib

    return importlib.import_module("xrdroot.pyroot").ROOT


def measure(entry: Entry, owner: Any | None = None) -> Measured:
    """One class, why it is refused, and the split of the methods it declares."""
    status, reason, value = presence(_root() if owner is None else owner, entry.name)
    if value is None:
        return Measured(entry, status, reason)
    answered, absent = [], []
    for method in entry.methods:
        attribute = _attribute(entry.name, method)
        # A friend function ROOT lists as a member is answered by its own name: ``Unit<T, nullptr>``
        # is ``Unit``, the templated free function the class declares beside itself.
        found = hasattr(value, attribute) or (
            "<" in attribute and hasattr(value, attribute.partition("<")[0]))
        (answered if found else absent).append(method)
    return Measured(entry, status, reason, answered, absent)


def survey(inventory: Mapping[str, Any], libraries: Iterable[str] = LIBRARIES,
           owner: Any | None = None) -> list[Measured]:
    return [measure(entry, owner) for entry in entries(inventory, libraries)]


def totals(measured: Iterable[Measured]) -> dict[str, Any]:
    """Classes and methods by status, overall and per library."""
    classes: Counter[str] = Counter()
    methods: Counter[str] = Counter()
    per: dict[str, Counter[str]] = defaultdict(Counter)
    for one in measured:
        classes[one.status] += 1
        per[one.entry.library][one.status] += 1
        methods["present"] += len(one.present)
        methods["missing"] += len(one.missing)
    return {"classes": dict(classes), "methods": dict(methods),
            "libraries": {name: dict(counts) for name, counts in sorted(per.items())}}


def baseline(measured: Iterable[Measured]) -> dict[str, Any]:
    """What is present now: the methods each present class answers, per library."""
    present = {one.entry.name: sorted(one.present) for one in measured if one.status == "present"}
    counts = totals(measured)
    return {"schema": "xrdroot-maths/1", "present": present,
            "totals": {kind: counts[kind] for kind in ("classes", "methods")}}


def lost(recorded: Mapping[str, Iterable[str]], measured: Iterable[Measured]) -> list[str]:
    """The regressions a baseline refuses: a class gone, or a method it answered gone."""
    now = {one.entry.name: set(one.present) if one.status == "present" else None
           for one in measured}
    gone: list[str] = []
    for name, methods in sorted(recorded.items()):
        if name not in now:
            gone.append(f"{name}: no longer in the inventory")
        elif now[name] is None:
            gone.append(f"{name}: no longer present")
        else:
            answered = set(methods)
            gone.extend(f"{name}::{method}" for method in sorted(answered - now[name]))
    return gone


def report(measured: Iterable[Measured]) -> str:
    """A table per library, worst gap first, and the totals it rests on."""
    measured = list(measured)
    counts = totals(measured)
    lines = ["| library | classes present / refused / missing | methods present / missing |",
             "|---|---|---|"]
    rows = sorted(counts["libraries"].items(), key=lambda item: -item[1].get("missing", 0))
    for library, row in rows:
        mine = [one for one in measured if one.entry.library == library]
        answered = sum(len(one.present) for one in mine)
        absent = sum(len(one.missing) for one in mine)
        cells = [row.get(status, 0) for status in ("present", "refused", "missing")]
        lines.append(f"| {library} | {' / '.join(map(str, cells))} | {answered} / {absent} |")
    classes, methods = counts["classes"], counts["methods"]
    lines += ["",
              f"Total: {classes.get('present', 0)} present, {classes.get('refused', 0)} refused, "
              f"{classes.get('missing', 0)} missing classes; {methods.get('present', 0)} present, "
              f"{methods.get('missing', 0)} missing methods.", ""]
    return "\n".join(lines)


def gaps(measured: Iterable[Measured], limit: int = 0, library: str = "") -> list[str]:
    """The absent names, biggest method gap first - the order to implement them in."""
    absent = [one for one in measured if one.status != "present" or one.missing]
    chosen = [one for one in absent if not library or one.entry.library == library]
    ranked = sorted(chosen, key=lambda one: (-len(one.missing), one.entry.name))
    return [f"{_state(one):7s} {len(one.missing):4d}  {one.entry.name}"
            for one in ranked[:limit] or ranked]


def _state(one: Measured) -> str:
    """Whether the class itself is what is missing, or only some of its methods."""
    return "class" if one.status != "present" else "methods"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--inventory", type=Path, default=SPEC, help="the API spec to read")
    parser.add_argument("--library", action="append", choices=LIBRARIES, dest="libraries",
                        help="only this library; repeat for several")
    parser.add_argument("--missing", action="store_true", help="list the gaps, not the table")
    parser.add_argument("--top", type=int, default=0, help="how many gaps to list")
    parser.add_argument("--json", type=Path, help="write the baseline here")
    parser.add_argument("--ratchet", type=Path, help="fail when a recorded name is gone")
    args = parser.parse_args(argv)
    measured = survey(load(args.inventory), args.libraries or LIBRARIES)
    print("\n".join(gaps(measured, args.top, args.libraries[0] if args.libraries else ""))
          if args.missing else report(measured))
    if args.json is not None:
        args.json.write_text(json.dumps(baseline(measured), indent=1, sort_keys=True) + "\n")
    if args.ratchet is None:
        return 0
    gone = lost(load(args.ratchet).get("present", {}), measured)
    if gone:
        print("\nthe maths surface lost ground:")
        for why in gone:
            print(f"  {why}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
