"""Every ``std::`` name ROOT's suite uses, and which of them translated code resolves.

    $ python tools/stdlib_survey.py rootsrc-6.40/roottest rootsrc-6.40/test rootsrc-6.40/tutorials
    $ python tools/stdlib_survey.py ROOT --list missing --top 20
    $ python tools/stdlib_survey.py ROOT --min-percent 90   # a ratchet: exits 1 below

The C++ a macro or a test program is translated from names the standard library
gives it, and the translator answers each of those names in one of a few places,
in this order: a scalar typedef it knows (``std::size_t``), a type trait
(``std::is_same_v``), ``std::numeric_limits``, a smart pointer's alias
(``std::unique_ptr``), a name the runtime has (``std::cout``, ``std::sqrt``),
``npos``, a namespace the runtime holds as an object (``std::chrono``,
``std::this_thread``), a free function the call emitter writes itself
(``std::sort``, ``std::begin``), a free function either emitter writes - in an
expression or on a statement line of its own (``std::swap``, ``std::copy``), or - last -
the ROOT host's own ``std``
(``ROOT.std.vector``). A name no layer answers is a gap: translated code would
raise ``AttributeError`` the moment it ran. A name the call emitter answers with
a refusal of its own is *refused*, an honest stop rather than a hole.

The names are read out of the sources given - every ``std::`` token in every
``.C``, ``.cxx``, ``.cpp``, ``cc``, ``.h`` and ``.hpp`` under them, weighted by
how often each appears - and the ones that are the standard library's public API
(``HEADERS`` below) are the survey's subject. The rest are reported as
unlisted, neither gaps nor covered: fixtures that declare a class *inside*
``std``, CINT-era spellings of the old iostream internals, and the
implementation's own inline-namespace spellings (``std::__cxx11::basic_string``)
which the type parser normalises wherever a type is meant.

What this measures is name resolution, the first gate a translated program
passes; whether a resolved name then *behaves* is the matter of the
``pycxx.std`` modules' own tests, and a method a resolved class lacks is
reported as a member, not a gap.
"""

from __future__ import annotations

import argparse
import builtins
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if str(Path(__file__).resolve().parents[1]) not in sys.path:  # `python tools/stdlib_survey.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from xrdroot.pycxx.ctype import STD_TYPEDEFS
from xrdroot.pycxx.emit_calls import FREE_ENDS_NAMES, SMART
from xrdroot.pycxx.emit_calls import CallEmitter as _calls
from xrdroot.pycxx.emit_names import STD, STD_NAMESPACES
from xrdroot.pycxx.emit_stmt import StmtEmitter as _stmts
from xrdroot.pycxx.traits import BINARY as _BINARY
from xrdroot.pycxx.traits import UNARY as _UNARY

#: A ``std::`` name as it is written in C++: ``std::vector<int>::iterator`` gives
#: ``std::vector`` and ``std::iterator``, the bracket not being part of a name.
NAME = re.compile(r"\bstd::(?:[A-Za-z_]\w*::)*[A-Za-z_]\w*")

#: The suffixes of the files whose C++ the suite translates, headers included:
#: a test's own ``cmspair.h`` is translated with the program that includes it.
SUFFIXES = (".C", ".cxx", ".cpp", ".cc", ".h", ".hpp")

#: Names the parser drops where they stand - ``std::enable_if_t<...>`` chooses an
#: overload in a template parameter list and is nothing to translate
#: (`pycxx.parse_decl`), so no run-time layer ever sees them.
PATTERN_ONLY = frozenset({"enable_if", "enable_if_t"})

#: The call emitter's expression-position cases that answer with a refusal of their own.
#: A name the statement emitter also writes (``std::swap(a, b);`` is its writer, not
#: this refusal) resolves, so only a name with no case but the refusal is counted here.
REFUSED = frozenset(
    name for name, case in _calls._LIBRARY.items()
    if case.__name__ == "_unsupported" and name not in _stmts._WRITERS
)

#: The standard library's public API, by the header that declares each name:
#: the survey's subject, and the denominator its percentage is taken over. A
#: name the suite uses that is not here is reported as unlisted for a person to
#: judge - it is either a fixture's own class or a spelling this table missed.
HEADERS: dict[str, str] = {
    # <algorithm>
    "copy": "<algorithm>", "count": "<algorithm>", "count_if": "<algorithm>",
    "fill_n": "<algorithm>",
    "equal": "<algorithm>", "find": "<algorithm>", "find_if": "<algorithm>",
    "for_each": "<algorithm>", "generate": "<algorithm>", "max": "<algorithm>",
    "max_element": "<algorithm>", "min": "<algorithm>", "min_element": "<algorithm>",
    "next_permutation": "<algorithm>", "remove": "<algorithm>",
    "replace": "<algorithm>", "reverse": "<algorithm>", "shuffle": "<algorithm>",
    "is_sorted": "<algorithm>", "sort": "<algorithm>", "stable_sort": "<algorithm>",
    "transform": "<algorithm>",
    # <cmath>
    "acos": "<cmath>", "asin": "<cmath>", "atan": "<cmath>", "atan2": "<cmath>",
    "cbrt": "<cmath>", "copysign": "<cmath>", "cos": "<cmath>", "cosh": "<cmath>",
    "erf": "<cmath>", "erfc": "<cmath>", "exp": "<cmath>", "exp2": "<cmath>",
    "expm1": "<cmath>", "fabs": "<cmath>", "floor": "<cmath>", "ceil": "<cmath>",
    "fmax": "<cmath>", "fmin": "<cmath>", "fmod": "<cmath>", "hypot": "<cmath>",
    "isfinite": "<cmath>", "isinf": "<cmath>", "isnan": "<cmath>", "lgamma": "<cmath>",
    "log": "<cmath>", "log10": "<cmath>", "log1p": "<cmath>", "log2": "<cmath>",
    "pow": "<cmath>", "remainder": "<cmath>", "sin": "<cmath>", "sinh": "<cmath>",
    "sqrt": "<cmath>", "tan": "<cmath>", "tanh": "<cmath>", "tgamma": "<cmath>",
    "trunc": "<cmath>",
    # <chrono> also carries its clock's members and the literal namespace
    "chrono_literals": "<chrono>",
    "chrono::high_resolution_clock::now": "<chrono>",
    "chrono::high_resolution_clock::time_point": "<chrono>",
    # <any>, <optional>, <variant>
    "any": "<any>", "any_cast": "<any>", "make_any": "<any>",
    "optional": "<optional>", "variant": "<variant>",
    # containers
    "array": "<array>", "deque": "<deque>", "forward_list": "<forward_list>",
    "list": "<list>", "map": "<map>", "multimap": "<map>", "queue": "<queue>",
    "priority_queue": "<queue>", "set": "<set>", "multiset": "<set>",
    "stack": "<stack>", "unordered_map": "<unordered_map>",
    "unordered_multimap": "<unordered_map>", "unordered_set": "<unordered_set>",
    "unordered_multiset": "<unordered_set>", "vector": "<vector>",
    "bitset": "<bitset>", "valarray": "<valarray>", "span": "<span>",
    "initializer_list": "<initializer_list>",
    # <chrono>, <ratio>, <thread>
    "chrono::duration": "<chrono>", "chrono::duration_cast": "<chrono>",
    "chrono::high_resolution_clock": "<chrono>", "chrono::microseconds": "<chrono>",
    "chrono::milliseconds": "<chrono>", "chrono::nanoseconds": "<chrono>",
    "chrono::seconds": "<chrono>", "chrono::steady_clock": "<chrono>",
    "chrono::system_clock": "<chrono>", "chrono::time_point": "<chrono>",
    "ratio": "<ratio>", "nano": "<ratio>", "micro": "<ratio>", "milli": "<ratio>",
    "kilo": "<ratio>",
    "thread": "<thread>", "thread::hardware_concurrency": "<thread>",
    "thread::id": "<thread>", "this_thread::get_id": "<thread>",
    "this_thread::sleep_for": "<thread>",
    # <complex>
    "complex": "<complex>", "norm": "<complex>",
    # C's names the standard carries: <cstddef>, <cstdint>, <cstdlib>, <cstring>, <cctype>
    "size_t": "<cstddef>", "ptrdiff_t": "<cstddef>", "max_align_t": "<cstddef>",
    "int8_t": "<cstdint>", "int16_t": "<cstdint>", "int32_t": "<cstdint>",
    "int64_t": "<cstdint>", "uint8_t": "<cstdint>", "uint16_t": "<cstdint>",
    "uint32_t": "<cstdint>", "uint64_t": "<cstdint>", "intptr_t": "<cstdint>",
    "intmax_t": "<cstdint>", "uintmax_t": "<cstdint>",
    "abs": "<cstdlib>", "atoi": "<cstdlib>", "atof": "<cstdlib>", "exit": "<cstdlib>",
    "getenv": "<cstdlib>", "rand": "<cstdlib>", "srand": "<cstdlib>",
    "rename": "<cstdio>", "strcmp": "<cstring>", "strcat": "<cstring>",
    "strcpy": "<cstring>", "strerror": "<cstring>", "strlen": "<cstring>",
    "tolower": "<cctype>", "toupper": "<cctype>",
    # <exception>, <stdexcept>, <new>
    "exception": "<exception>", "terminate": "<exception>",
    "runtime_error": "<stdexcept>", "logic_error": "<stdexcept>",
    "invalid_argument": "<stdexcept>", "out_of_range": "<stdexcept>",
    "bad_alloc": "<new>", "align_val_t": "<new>",
    # streams: <iostream>, <istream>, <ostream>, <sstream>, <fstream>, <streambuf>, <iomanip>
    "cerr": "<iostream>", "cin": "<iostream>", "clog": "<iostream>",
    "cout": "<iostream>", "iostream": "<iostream>", "ios": "<ios>",
    "ios::beg": "<ios>", "ios::end": "<ios>", "ios_base": "<ios>",
    "ios_base::basefield": "<ios>", "ios_base::dec": "<ios>",
    "ios_base::failbit": "<ios>", "ios_base::fmtflags": "<ios>",
    "ios_base::hex": "<ios>", "ios_base::iostate": "<ios>", "streampos": "<ios>",
    "streamsize": "<ios>", "ws": "<istream>", "istream": "<istream>",
    "basic_istream": "<istream>", "ignore": "<istream>",
    "endl": "<ostream>", "ends": "<ostream>", "flush": "<ostream>",
    "ostream": "<ostream>", "basic_ostream": "<ostream>",
    "basic_stringbuf": "<sstream>", "istringstream": "<sstream>",
    "ostringstream": "<sstream>", "stringstream": "<sstream>",
    "fstream": "<fstream>", "ifstream": "<fstream>", "ofstream": "<fstream>",
    "streambuf": "<streambuf>",
    "boolalpha": "<iomanip>", "noboolalpha": "<iomanip>", "dec": "<iomanip>",
    "defaultfloat": "<iomanip>", "fixed": "<iomanip>", "hex": "<iomanip>",
    "hexfloat": "<iomanip>", "left": "<iomanip>", "oct": "<iomanip>",
    "quoted": "<iomanip>", "right": "<iomanip>", "scientific": "<iomanip>",
    "setfill": "<iomanip>", "setprecision": "<iomanip>", "setw": "<iomanip>",
    "showpos": "<iomanip>", "noshowpos": "<iomanip>",
    # <functional>
    "bind": "<functional>", "equal_to": "<functional>", "function": "<functional>",
    "greater": "<functional>", "greater_equal": "<functional>", "hash": "<functional>",
    "less": "<functional>", "less_equal": "<functional>", "minus": "<functional>",
    "multiplies": "<functional>", "not_equal_to": "<functional>", "plus": "<functional>",
    "placeholders": "<functional>", "placeholders::_1": "<functional>",
    "ref": "<functional>", "cref": "<functional>",
    "unary_function": "<functional>", "binary_function": "<functional>",
    # <iterator>
    "advance": "<iterator>", "back_inserter": "<iterator>", "begin": "<iterator>",
    "bidirectional_iterator_tag": "<iterator>", "distance": "<iterator>",
    "end": "<iterator>", "forward_iterator_tag": "<iterator>",
    "input_iterator_tag": "<iterator>", "istreambuf_iterator": "<iterator>",
    "iterator": "<iterator>", "next": "<iterator>", "output_iterator_tag": "<iterator>",
    "prev": "<iterator>", "random_access_iterator": "<iterator>",
    "random_access_iterator_tag": "<iterator>", "reverse_iterator": "<iterator>",
    # <limits>, <type_traits>, <typeinfo>, <typeindex>
    "numeric_limits": "<limits>",
    "false_type": "<type_traits>", "integral_constant": "<type_traits>",
    "true_type": "<type_traits>", "underlying_type": "<type_traits>",
    "underlying_type_t": "<type_traits>", "enable_if": "<type_traits>",
    "enable_if_t": "<type_traits>",
    "is_arithmetic": "<type_traits>", "is_array": "<type_traits>",
    "is_base_of": "<type_traits>", "is_base_of_v": "<type_traits>",
    "is_class": "<type_traits>", "is_const": "<type_traits>", "is_enum": "<type_traits>",
    "is_floating_point": "<type_traits>", "is_fundamental": "<type_traits>",
    "is_integral": "<type_traits>", "is_lvalue_reference": "<type_traits>",
    "is_lvalue_reference_v": "<type_traits>",
    "is_nothrow_copy_constructible": "<type_traits>",
    "is_nothrow_copy_constructible_v": "<type_traits>", "is_pointer": "<type_traits>",
    "is_reference": "<type_traits>", "is_same": "<type_traits>",
    "is_same_v": "<type_traits>", "is_scalar": "<type_traits>", "is_signed": "<type_traits>",
    "is_unsigned": "<type_traits>", "is_void": "<type_traits>",
    "type_info": "<typeinfo>", "type_index": "<typeindex>",
    # <memory>
    "allocator": "<memory>", "auto_ptr": "<memory>",
    "enable_shared_from_this": "<memory>", "make_shared": "<memory>",
    "make_unique": "<memory>", "shared_ptr": "<memory>", "unique_ptr": "<memory>",
    "weak_ptr": "<memory>",
    # <mutex>, <atomic>, <condition_variable>
    "atomic": "<atomic>", "atomic_bool": "<atomic>", "atomic_char": "<atomic>",
    "atomic_int": "<atomic>", "atomic_llong": "<atomic>", "atomic_long": "<atomic>",
    "atomic_uint": "<atomic>", "atomic_ullong": "<atomic>", "atomic_ulong": "<atomic>",
    "condition_variable": "<condition_variable>", "cv_status::timeout": "<condition_variable>",
    "lock_guard": "<mutex>", "mutex": "<mutex>", "recursive_mutex": "<mutex>",
    "unique_lock": "<mutex>",
    # <numeric>
    "accumulate": "<numeric>", "adjacent_difference": "<numeric>",
    "inner_product": "<numeric>", "iota": "<numeric>", "partial_sum": "<numeric>",
    # <random>
    "default_random_engine": "<random>", "exponential_distribution": "<random>",
    "mt19937": "<random>", "normal_distribution": "<random>",
    "poisson_distribution": "<random>", "uniform_int_distribution": "<random>",
    "uniform_real_distribution": "<random>",
    # <regex>
    "regex": "<regex>", "regex_match": "<regex>", "regex_replace": "<regex>",
    "regex_search": "<regex>",
    # <string>, <string_view>
    "basic_string": "<string>", "char_traits": "<string>", "stod": "<string>",
    "stof": "<string>", "stoi": "<string>", "stol": "<string>", "stoll": "<string>",
    "string": "<string>", "string::npos": "<string>", "string::size": "<string>",
    "to_string": "<string>", "getline": "<string>",
    "string_view": "<string_view>",
    # <tuple>, <utility>
    "forward_as_tuple": "<tuple>", "get": "<tuple>", "make_tuple": "<tuple>",
    "tie": "<tuple>", "tuple": "<tuple>",
    "exchange": "<utility>", "forward": "<utility>", "move": "<utility>",
    "pair": "<utility>", "make_pair": "<utility>", "piecewise_construct": "<utility>",
    "swap": "<utility>",
    # <filesystem>
    "filesystem": "<filesystem>",
}


def runtime() -> Any:
    """The namespace a translated program runs in: ``xrdroot.pycint.runtime``."""
    import xrdroot.pycint.runtime

    return xrdroot.pycint.runtime


def std_host() -> Any:
    """The ROOT host's own ``std``: ``ROOT.std``, from ``xrdroot.pyroot.stl``."""
    from xrdroot.pyroot.stl import std

    return std


def uses(roots: tuple[Path, ...]) -> Counter[str]:
    """Every ``std::`` name under the roots, weighted by how often each appears."""
    found: Counter[str] = Counter()
    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.suffix not in SUFFIXES or not path.is_file():
                continue
            for name in NAME.findall(path.read_text(errors="replace")):
                found[name] += 1
    return found


def _has(namespace: Any, name: str) -> bool:
    """A name a module holds, or Python's own builtins give it (``str``)."""
    return hasattr(namespace, name) or hasattr(builtins, name)


def _reaches(start: Any, parts: list[str]) -> bool:
    """Does a getattr walk answer every part, from the host object given?"""
    where: Any = start
    for part in parts:
        try:
            where = getattr(where, part)
        except AttributeError:
            return False
    return True


def _partial(start: Any, parts: list[str]) -> bool:
    """Does every part but the last answer, leaving one member unexplained?"""
    if len(parts) < 2:
        return False
    where: Any = start
    for part in parts[:-1]:
        try:
            where = getattr(where, part)
        except AttributeError:
            return False
    return not hasattr(where, parts[-1])


def _folded(name: str, last: str) -> bool:
    """Is the name answered from the name alone - by the parser's own rules,
    a trait folded to its constant, ``numeric_limits``, a typedef, a smart
    pointer's alias, or ``npos``?"""
    return bool(
        last in PATTERN_ONLY or _trait(last) or last == "numeric_limits"
        or name in STD_TYPEDEFS or last in STD_TYPEDEFS or name in SMART
        or last == "npos"
    )


def _compile_time(name: str, parts: list[str], last: str) -> str | None:
    """The layers that answer before any run-time object is asked."""
    if _folded(name, last):
        return "resolved"
    if len(parts) == 1 and last in STD:
        return "resolved" if _has(runtime(), STD[last]) else "missing"
    return None


def _object_layer(name: str, parts: list[str], last: str) -> str | None:
    """The namespaces the runtime holds as objects, then the emitters' own free
    functions - written by the call emitter in an expression or by the statement
    emitter on a line of their own, either of which resolves the name."""
    del name
    if parts[0] in STD_NAMESPACES:
        return "resolved" if _reaches(runtime(), parts) else "missing"
    written = last in FREE_ENDS_NAMES or last in _calls._LIBRARY or last in _stmts._WRITERS
    if written:
        return "refused" if last in REFUSED else "resolved"
    return None


def classify(name: str) -> str:
    """Which layer answers a ``std::`` name, or the first miss.

    The layers are the translator's own, in its order: the compile-time ones
    first, then the runtime's names and namespaces, the call emitter's free
    functions, and the ROOT host's ``std`` last of all.
    """
    parts = name.split("::")[1:]
    last = parts[-1]
    for layer in (_compile_time, _object_layer):
        found = layer(name, parts, last)
        if found is not None:
            return found
    if _reaches(std_host(), parts):
        return "resolved"
    if _partial(std_host(), parts):
        return "member"
    return "missing"


def _trait(name: str) -> bool:
    """Is the name a type trait the translator folds to a constant?"""
    if name.endswith("_v"):
        name = name.removesuffix("_v")
    return name in _UNARY or name in _BINARY


def survey(roots: tuple[Path, ...]) -> dict[str, list[tuple[str, int]]]:
    """Every name under the roots, by which kind the translator answers it."""
    outcome: dict[str, list[tuple[str, int]]] = {
        kind: [] for kind in ("resolved", "refused", "missing", "member", "unlisted")
    }
    for name, count in sorted(uses(roots).items(), key=lambda item: (-item[1], item[0])):
        if name.removeprefix("std::") not in HEADERS:
            outcome["unlisted"].append((name, count))
            continue
        outcome[classify(name)].append((name, count))
    return outcome


def _counts(outcome: dict[str, list[tuple[str, int]]], listed: int) -> list[str]:
    """The five kinds and their shares of the standard library's names."""
    lines = []
    for kind in ("resolved", "refused", "missing", "member", "unlisted"):
        share = 100 * len(outcome[kind]) / (listed or 1)
        lines.append(f"  {kind:<9} {len(outcome[kind]):>4}  {share:5.1f}%")
    return lines


def _gaps(outcome: dict[str, list[tuple[str, int]]], top: int) -> list[str]:
    """The names that did not resolve, grouped by header and weighted by use."""
    gaps: Counter[str] = Counter()
    for kind in ("missing", "refused"):
        for name, count in outcome[kind]:
            header = HEADERS[name.removeprefix("std::")]
            gaps[f"{header} {name} ({kind})"] += count
    if not gaps:
        return []
    return ["\ngaps, by header and use:"] + [
        f"  {count:>5}  {why}" for why, count in gaps.most_common(top)
    ]


def render(outcome: dict[str, list[tuple[str, int]]], top: int, listing: str | None) -> str:
    """The counts, the gaps by header, and any listing asked for."""
    listed = sum(len(rows) for kind, rows in outcome.items() if kind != "unlisted")
    total = listed + len(outcome["unlisted"])
    lines = [f"{total} std:: names, {listed} of the standard library's public API"]
    lines.extend(_counts(outcome, listed))
    lines.extend(_gaps(outcome, top))
    if listing:
        lines.append(f"\n{listing}:")
        lines.extend(f"  {name} ({count})" for name, count in outcome[listing])
    return "\n".join(lines)


def resolved_percent(outcome: dict[str, list[tuple[str, int]]]) -> float:
    """The percentage of the standard library's names that resolve."""
    covered = len(outcome["resolved"])
    listed = covered + len(outcome["refused"]) + len(outcome["missing"]) + len(outcome["member"])
    return 100 * covered / (listed or 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("roots", type=Path, nargs="+",
                        help="directories of ROOT's C++ sources to read names from")
    parser.add_argument("--top", type=int, default=25, help="gaps to show")
    parser.add_argument(
        "--list",
        choices=("resolved", "refused", "missing", "member", "unlisted"),
        help="also list every name of one kind",
    )
    parser.add_argument(
        "--min-percent",
        type=float,
        help="exit 1 if fewer than this percentage of the names resolve",
    )
    args = parser.parse_args(argv)
    outcome = survey(tuple(args.roots))
    print(render(outcome, args.top, args.list))
    if args.min_percent is None:
        return 0
    percent = resolved_percent(outcome)
    if percent < args.min_percent:
        print(f"\n{percent:.1f}% resolve, and the floor is {args.min_percent:g}%")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
