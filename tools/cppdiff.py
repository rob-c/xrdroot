"""Differential conformance: a C++ program compiled by clang++ against the same one translated.

    $ python tools/cppdiff.py tests/cppstd/cases                  # every case
    $ python tools/cppdiff.py tests/cppstd/cases --only string_   # cases whose name matches
    $ python tools/cppdiff.py tests/cppstd/cases --keep out.txt   # write what differed

Each case is a whole C++17 program that prints to standard output and nothing else, so the
comparison is the only thing a case has to get right: the same bytes from clang++'s binary and
from the translated program. The compiler is the oracle - libc++ on macOS, which is what ROOT
is built against - and a case that does not compile there is reported as broken, never skipped
silently.

A case is the unit of a standard-library feature: one file per facility group, so a gap's size
is how many cases go from failing to passing when it is filled.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

#: The extensions a case is written with.
EXTENSIONS = frozenset({".cpp", ".cc", ".cxx", ".C"})

#: C++17, warnings off: a case is about behaviour, and ROOT is built with `-std=c++17`.
COMPILE = ("-std=c++17", "-O0", "-w")


@dataclass(frozen=True)
class Outcome:
    """What one program said: its standard output, its standard error, and its status."""

    out: str
    err: str
    status: int


def compiler() -> str | None:
    """The C++ compiler to compare against - clang++ where there is one, then c++."""
    for name in ("clang++", "c++", "g++"):
        found = shutil.which(name)
        if found is not None:
            return found
    return None


def compiled(program: str, source: Path) -> Outcome:
    """``source`` built by ``program`` and run - or the compiler's own refusal as the error."""
    with tempfile.TemporaryDirectory() as where:
        binary = Path(where) / "case"
        build = subprocess.run(
            [program, *COMPILE, "-o", str(binary), str(source)],
            capture_output=True, text=True, check=False, timeout=180,
        )
        if build.returncode != 0:
            return Outcome("", "COMPILE ERROR:\n" + build.stderr, build.returncode)
        run = subprocess.run([str(binary)], capture_output=True, text=True, check=False,
                             timeout=180, errors="replace")  # fmt: skip
    return Outcome(run.stdout, run.stderr, run.returncode)


def translated(source: Path) -> Outcome:
    """``source`` run by this project, as ``xrdroot run`` runs a program."""
    run = subprocess.run(
        [sys.executable, "-m", "xrdroot", "run", str(source)],
        capture_output=True, text=True, check=False, timeout=300, errors="replace",
    )  # fmt: skip
    return Outcome(run.stdout, run.stderr, run.returncode)


def differs(wanted: Outcome, got: Outcome) -> bool:
    """Is what the translated program said different from what the compiler's said?"""
    return wanted.err.startswith("COMPILE ERROR:") or wanted.out != got.out


def cases(roots: list[Path], only: str | None = None) -> list[Path]:
    """Every case under ``roots``, in path order, whose name contains ``only``."""
    found: list[Path] = []
    for root in roots:
        if root.is_file():
            found.append(root)
            continue
        found.extend(p for p in root.rglob("*") if p.suffix in EXTENSIONS and p.is_file())
    return sorted(p for p in set(found) if only is None or only in str(p))


def difference(name: Path, wanted: Outcome, got: Outcome) -> str:
    """What to print for a case the translated program did not reproduce."""
    head = f"### {name}"
    if wanted.err.startswith("COMPILE ERROR:"):
        return f"{head}\n  the compiler refused the case itself:\n{wanted.err[:800]}"
    lines = [head, f"  clang++  {wanted.out!r}"]
    lines.append(f"  xrdroot  {got.out!r}")
    if got.err:
        lines.append(f"  xrdroot's stderr: {got.err[:600]}")
    return "\n".join(lines)


def checked(name: Path, program: str) -> str | None:
    """The difference for one case, or ``None`` when the two agree."""
    wanted = compiled(program, name)
    got = translated(name)
    return difference(name, wanted, got) if differs(wanted, got) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("roots", nargs="+", type=Path, help="case files, or directories of them")
    parser.add_argument("--only", help="run the cases whose path contains this")
    parser.add_argument("--keep", type=Path, help="write every difference here")
    args = parser.parse_args(argv)
    program = compiler()
    if program is None:
        print("no C++ compiler to compare against (clang++, c++, g++)", file=sys.stderr)
        return 2
    chosen = cases(args.roots, args.only)
    failures = [why for name in chosen if (why := checked(name, program)) is not None]
    for why in failures:
        print(why)
    print(f"\n{len(chosen) - len(failures)}/{len(chosen)} cases identical")
    if args.keep is not None and failures:
        args.keep.write_text("\n\n".join(failures) + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
