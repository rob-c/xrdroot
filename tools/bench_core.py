"""Throughput of `core`'s hot primitives, so an optimisation can be argued with numbers.

    $ python tools/bench_core.py                # every case, three passes, best of three
    $ python tools/bench_core.py --only vavilov --calls 200000

Each case is one call of a primitive a macro or an engine makes in a loop: ``TMath``'s special
functions, the Vavilov table that a scan of ``x`` rebuilds, the random engines, and the buffer
codecs. The numbers are calls per second on the machine that runs it; they are here to compare
two revisions, not to claim a portable figure.
"""

from __future__ import annotations

import argparse
import statistics
import time
from collections.abc import Callable
from typing import Any

#: ``(name, call, calls per pass)`` - the call counts keep a pass near a tenth of a second.
CASES: tuple[tuple[str, Callable[[], Any], int], ...] = (
    ("vavilov_i", lambda: _root().TMath.VavilovI(0.0, 0.29, 0.05), 20000),
    ("vavilov", lambda: _root().TMath.Vavilov(0.0, 0.29, 0.05), 20000),
    ("voigt", lambda: _root().TMath.Voigt(0.0, 1.0, 0.5), 20000),
    ("landau_i", lambda: _root().TMath.LandauI(0.0), 50000),
    ("dilog", lambda: _root().TMath.DiLog(0.5), 50000),
    ("bessel_i0", lambda: _root().TMath.BesselI0(2.0), 50000),
    ("bessel_j0", lambda: _root().TMath.BesselJ0(2.0), 50000),
    ("gaus", lambda: _root().TMath.Gaus(0.5, 0.0, 1.0, True), 50000),
    ("hash", lambda: _root().TMath.Hash("abcdefghijklmnopqrstuvwxyz0123456789ABCD"), 20000),
    ("rndm3", lambda: _trandom3(), 100000),
    ("rndm1", lambda: _trandom1(), 100000),
    ("gauss_legendre", lambda: _node(21), 100000),
    ("snprintf_text", lambda: _format(), 20000),
    ("stats_prob", lambda: _prob(), 20000),
    ("landau_quantile", lambda: _landau_quantile(), 20000),
    ("negative_binomial", lambda: _negative_binomial(), 20000),
    ("buffer_numbers", lambda: _numbers(), 20000),
    ("buffer_gather", lambda: _gather(), 20000),
    ("jagged_rows", lambda: _jagged(), 2000),
)


def _root() -> Any:
    """The ROOT namespace, imported once: importing it is not part of what is measured."""
    global _ROOT
    if _ROOT is None:
        import xrdroot.pyroot as root

        _ROOT = root
    return _ROOT


_ROOT: Any = None
_GENERATOR: Any = None


def _trandom3() -> float:
    global _GENERATOR
    if _GENERATOR is None:
        _GENERATOR = _root().TRandom3(12345)
    return float(_GENERATOR.Rndm())


def _trandom1() -> float:
    global _GENERATOR1
    if _GENERATOR1 is None:
        _GENERATOR1 = _root().TRandom1(12345)
    return float(_GENERATOR1.Rndm())


_GENERATOR1: Any = None


def _node(order: int) -> tuple[Any, Any]:
    from xrdroot.numerics.gauss import nodes

    return nodes(order)


def _format() -> str:
    from xrdroot.cppstd.printf import cformat

    return cformat("%d %.3f %s", 3, 1.5, "abc")


def _rate(call: Callable[[], Any], calls: int, passes: int) -> float:
    """Calls per second: the best pass, so a scheduling hiccup does not become the answer."""
    best = []
    for _ in range(passes):
        start = time.perf_counter()
        for _ in range(calls):
            call()
        best.append(time.perf_counter() - start)
    return calls / min(best)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="", help="run the cases whose name contains this")
    parser.add_argument("--calls", type=int, default=0, help="override the calls per pass")
    parser.add_argument("--passes", type=int, default=3, help="passes per case (best counts)")
    parser.add_argument("--json", default="", help="write the rates to this file as JSON")
    arguments = parser.parse_args()
    rows = []
    for name, call, calls in CASES:
        if arguments.only and arguments.only not in name:
            continue
        rate = _rate(call, arguments.calls or calls, arguments.passes)
        rows.append((name, rate))
        print(f"{name:16s} {rate:14,.0f} calls/s")
    if arguments.json:
        import json

        with open(arguments.json, "w", encoding="utf-8") as handle:
            json.dump(dict(rows), handle, indent=1, sort_keys=True)
            handle.write("\n")
    if rows:
        print(f"{'median':16s} {statistics.median(rate for _, rate in rows):14,.0f} calls/s")
    return 0


def _prob() -> float:
    from xrdroot.stats import prob

    return prob(3.5, 4)


def _landau_quantile() -> float:
    from xrdroot import special_vavilov

    return special_vavilov.landau_quantile(0.37)


def _negative_binomial() -> float:
    from xrdroot.function.rootmath import negative_binomial_pdf

    return negative_binomial_pdf(3, 0.5, 2.0)


def _payload() -> bytes:
    """A 4096-element ``vector<int>`` payload as a basket holds it: the values, packed."""
    import struct

    global _PAYLOAD
    if _PAYLOAD is None:
        _PAYLOAD = struct.pack("<4096i", *range(4096))
    return _PAYLOAD


_PAYLOAD: bytes | None = None


def _numbers() -> object:
    from xrdroot.buffer import numbers

    return numbers(_payload(), "int")


def _gather() -> bytes:
    """One basket's worth of runs, built once: what is measured is ``gather``, not the lists."""
    from xrdroot.buffer import gather

    global _RUNS
    if _RUNS is None:
        _RUNS = (b"x" * 4096, list(range(0, 4096, 4)), [4] * 1024)
    return gather(*_RUNS)


_RUNS: tuple[bytes, list[int], list[int]] | None = None


def _jagged() -> object:
    from xrdroot.jagged import Jagged

    return Jagged(_array(), _starts())


def _array() -> object:
    global _FLAT
    if _FLAT is None:
        import numpy as np

        _FLAT = np.arange(4096, dtype=float)
    return _FLAT


_FLAT: object = None


def _starts() -> list[int]:
    global _STARTS
    if _STARTS is None:
        _STARTS = list(range(0, 4096, 4))
    return _STARTS


_STARTS: list[int] | None = None

if __name__ == "__main__":
    raise SystemExit(main())
