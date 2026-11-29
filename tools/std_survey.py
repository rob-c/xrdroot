"""How much of C++'s standard library a corpus of C++ uses, and whether this project has it.

    $ python tools/std_survey.py ROOT/tutorials ROOT/roottest ROOT/test
    $ python tools/std_survey.py ROOT --top 60 --missing
    $ python tools/std_survey.py ROOT --ratchet tools/std_baseline.json   # exits 1 on a loss

Every ``.C``, ``.cxx``, ``.cpp``, ``.cc``, ``.h``, ``.hxx`` and ``.hpp`` under each
directory is read, and two things are counted: the standard headers it includes -
``#include <vector>`` - and every ``std::NAME`` it names. Each name is *provided*
or *missing*: provided when the translated program has it, which is one of

  * a name ``ROOT.std`` answers - the containers, the streams, ``std::optional``;
  * a name the translator writes as the runtime's - ``std::cout``, ``std::sqrt``,
    ``std::stoi``, the traits (``pycxx.traits``) and the typdefs (``int32_t``);
  * a name of the ``<chrono>``/``<thread>`` namespaces, whose members the runtime
    holds as objects.

A name is counted once per *file* that uses it, which is how many programs a gap
blocks, and once per use. The survey is a ratchet with ``--ratchet``: the JSON it
writes is the baseline of what is missing, and a later run fails when a name the
baseline holds grew, or when one it did not hold appears in as many files.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

#: The file types a C++ project writes.
EXTENSIONS = frozenset({".C", ".cxx", ".cpp", ".cc", ".c++", ".h", ".hxx", ".hpp", ".hh", ".h++"})

#: C++'s standard headers: what a name in one of them may be, and the ones a survey counts.
HEADERS = frozenset(
    """
    algorithm any array atomic bitset cassert ccomplex cctype cerrno cfenv cfloat
    cinttypes climits clocale cmath complex condition_variable csetjmp csignal cstdarg
    cstddef cstdint cstdio cstdlib cstring ctime cuchar cwchar cwctype deque exception
    execution filesystem format forward_list fstream functional future initializer_list
    iomanip ios iosfwd iostream istream iterator limits list locale map memory
    memory_resource mutex new numbers numeric optional ostream queue random ranges ratio
    regex scoped_allocator set shared_mutex source_location span sstream stack stdexcept
    streambuf string string_view strstream system_error thread tuple type_traits
    typeindex typeinfo unordered_map unordered_set utility valarray variant vector version
    """.split()
)

#: ``#include <name>`` of a standard header, however the line is spaced.
INCLUDED = re.compile(r"#\s*include\s*<([A-Za-z0-9_]+)>")

#: ``std::NAME``: the first part of a qualified name, which is what a gap is counted by.
NAMED = re.compile(r"\bstd::([A-Za-z_][A-Za-z0-9_]*)")

#: A name used in at most this many files is not worth failing a ratchet over: a comment, a
#: ``#if`` branch, a single experiment - where two files mean the corpus really uses it.
QUIET = 1


def scan(roots: list[Path]) -> tuple[Counter[str], Counter[str], Counter[str], Counter[str]]:
    """The names and headers a corpus uses: ``(names, name_files, headers, header_files)``.

    ``name_files`` and ``header_files`` count the files each appears in - how many programs a
    gap blocks - where the other two count every use.
    """
    names: Counter[str] = Counter()
    name_files: Counter[str] = Counter()
    headers: Counter[str] = Counter()
    header_files: Counter[str] = Counter()
    for path in _sources(roots):
        text = path.read_bytes().decode("utf-8", "replace")
        found = NAMED.findall(text)
        names.update(found)
        name_files.update(set(found))
        included = [each for each in INCLUDED.findall(text) if each in HEADERS]
        headers.update(included)
        header_files.update(set(included))
    return names, name_files, headers, header_files


def _sources(roots: list[Path]) -> list[Path]:
    """Every C++ file under ``roots``, once each, in path order."""
    found: list[Path] = []
    for root in roots:
        if root.is_file():
            found.append(root)
            continue
        found.extend(p for p in root.rglob("*") if p.suffix in EXTENSIONS and p.is_file())
    return sorted(set(found))


#: The standard's compile-time facilities this project answers, which are the translator's.
TRAITS = frozenset(
    """
    is_arithmetic is_array is_base_of is_class is_const is_enum is_floating_point is_fundamental
    is_integral is_lvalue_reference is_pointer is_reference is_same is_scalar is_signed is_unsigned
    is_void
    """.split()
)


def provided_names() -> set[str]:
    """Every ``std::`` name a translated program has, as this project answers them today."""
    from xrdroot.cppstd.containers import std
    from xrdroot.pycxx import emit_names, infer
    from xrdroot.pycxx.ctype import STD_TYPEDEFS
    from xrdroot.pycxx.emit_calls import CallEmitter
    from xrdroot.pycxx.traits import BINARY, UNARY

    names = set(emit_names.STD) | set(emit_names.STD_NAMESPACES) | set(infer.RETURNS)
    #: A free function the emitter writes as a range over an iterator pair - ``std::sort``,
    #: ``std::transform``, ``std::getline`` - is one a translated program has.
    names |= set(CallEmitter._LIBRARY) | set(infer.SMART_MAKERS)
    names |= {name.split("::")[-1] for name in STD_TYPEDEFS}
    names |= {name.split("::")[-1] for name in emit_names.C_NAMES}
    names |= set(UNARY) | set(BINARY) | {f"{each}_v" for each in UNARY | BINARY}
    #: Names the translator writes itself rather than reading from ``ROOT.std``: the traits,
    #: ``std::function``'s callable wrapper, and ``enable_if``'s type - which is the type it
    #: enables - and ``type_info``, which is what ``typeid`` makes.
    names |= {"declval", "move", "forward", "swap", "get", "numeric_limits", "npos",
              "function", "enable_if", "enable_if_t", "type_info"}  # fmt: skip
    names |= _std_members(std)
    return names


def _std_members(std: object) -> set[str]:
    """``ROOT.std``'s own names: its class attributes and what it serves lazily."""
    found = {name for name in dir(std) if not name.startswith("_")}
    for name in _LAZY_STD:
        try:
            getattr(std, name)
        except AttributeError:
            continue
        found.add(name)
    return found


#: The ``std::`` names ``ROOT.std`` answers through ``__getattr__``: the streams and the
#: ``<random>`` engines. Asked one by one; the ones it refuses are not added.
_LAZY_STD = (
    "ostream ostringstream ofstream ifstream istringstream stringstream setw setprecision setfill "
    "fixed scientific left right internal boolalpha noboolalpha hex dec oct showpos noshowpos "
    "showbase noshowbase uppercase nouppercase showpoint noshowpoint defaultfloat ios flush"
).split()


def report(
    names: Counter[str],
    name_files: Counter[str],
    headers: Counter[str],
    header_files: Counter[str],
    provided: set[str],
    top: int,
    missing_only: bool,
) -> str:
    """The survey as a table, worst first: the names used in the most files a gap blocks."""
    lines = [
        f"{'files':>6} {'uses':>6}  {'state':<10} name",
        f"{'-----':>6} {'-----':>6}  {'-' * 10} ----",
    ]
    rows = sorted(name_files.items(), key=lambda row: (-row[1], row[0]))
    shown = 0
    for name, files in rows:
        state = "provided" if name in provided else "MISSING"
        if missing_only and state == "provided":
            continue
        if shown >= top:
            break
        lines.append(f"{files:6d} {names[name]:6d}  {state:<10} {name}")
        shown += 1
    names_missing = [name for name in name_files if name not in provided]
    header_rows = [f"{count:6d} {header_files[header]:6d}  {header}"
                   for header, count in headers.most_common(top)]  # fmt: skip
    lines.append("")
    lines.append(f"names: {len(name_files)} distinct, {len(names_missing)} missing")
    used = sum(header_files.values())
    lines.append(f"headers included: {len(header_files)} distinct, {used} files")
    lines.append("")
    lines.append(f"{'files':>6} {'uses':>6}  header")
    lines.extend(header_rows)
    return "\n".join(lines)


def baseline(
    name_files: Counter[str], provided: set[str]
) -> dict[str, dict[str, int]]:
    """What is missing, as the file counts a later run may not grow.

    A name that starts with an underscore is left out: it is libc++'s own spelling - ``std::__1``,
    ``std::__unwrap_iter`` - which a program never names, and which no stand-in can answer.
    """
    return {
        name: {"files": files}
        for name, files in sorted(name_files.items())
        if name not in provided and files > QUIET and not name.startswith("_")
    }


def lost(before: dict[str, dict[str, int]], after: dict[str, dict[str, int]]) -> list[str]:
    """The names a baseline holds that are now used in more files, or missing and new."""
    reasons = []
    for name, counts in before.items():
        now = after.get(name)
        if now is None:
            reasons.append(f"{name}: no longer missing - drop it from the baseline")
        elif now["files"] > counts["files"]:
            reasons.append(f"{name}: used in {now['files']} files, was {counts['files']}")
    for name in after:
        if name not in before:
            reasons.append(f"{name}: missing and new, used in {after[name]['files']} files")
    return reasons


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("roots", nargs="+", type=Path, help="directories of C++ to survey")
    parser.add_argument("--top", type=int, default=40, help="how many names and headers to show")
    parser.add_argument("--missing", action="store_true", help="list only the names to add")
    parser.add_argument("--json", type=Path, help="write the survey here")
    parser.add_argument(
        "--ratchet",
        type=Path,
        help="compare against this baseline: fail when a missing name grew or a new one appears",
    )
    args = parser.parse_args(argv)
    names, name_files, headers, header_files = scan(args.roots)
    provided = provided_names()
    print(report(names, name_files, headers, header_files, provided, args.top, args.missing))
    now = baseline(name_files, provided)
    if args.json is not None:
        args.json.write_text(json.dumps(now, indent=1, sort_keys=True) + "\n")
    if args.ratchet is None:
        return 0
    before = json.loads(args.ratchet.read_text())
    reasons = lost(before, now)
    if reasons:
        print("\nthe standard library lost ground:")
        for why in reasons:
            print(f"  {why}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
