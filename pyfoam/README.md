# PyFoam

CERN-ROOT's FOAM sampler — `TFoam`, the adaptive, self-organising,
fully automatic multi-dimensional Monte Carlo event generator of
S. Jadach (Comput. Phys. Commun. 152 (2003) 55) — as a standalone,
parallel, NumPy-backed Python package. No ROOT, no C++, no compiled
dependency: `pip install` and draw.

PyFoam began as the TFoam library of
[xrdroot](https://github.com/rob-c/xrdroot) and now runs on its own.
It is consistent with the foam implementation in CERN-ROOT in the
strongest sense available: **in its exact mode it *is* ROOT's `TFoam`
to the last bit** — the same cells, the same events, the same weights,
from the same `TRandom3` stream — and this is tested against real ROOT
6.40.04 itself wherever the ROOT oracle is installed
(`pyfoam/tests/test_exact_vs_root.py`), and against xrdroot's
oracle-validated foam everywhere else (`test_exact_vs_xrdroot.py`).

## What it does

FOAM samples a positive density over the unit hypercube. It first builds a
*foam*: the cube is split into cells, one cut at a time, always cutting the
cell whose short Monte Carlo exploration says it is the worst fit to the
density, until there are as many cells as asked for. An event is then a cell
chosen in proportion to its share of the primary integral, a uniform point
inside it, and a rejection against the density there. Unweighted events come
out with weight 1 (`OptRej=1`), or weighted ones without rejection
(`OptRej=0`).

```python
import numpy as np
from pyfoam import Foam, TRandom3

def density(points):                       # (n, dim) in, n values out
    x, y = points[:, 0], points[:, 1]
    return np.exp(-0.5 * ((x - 0.3) ** 2 + (y - 0.6) ** 2) / 0.01)

foam = Foam(density, 2, TRandom3(4357), n_cells=500)
foam.initialize()                          # ROOT's build, draw for draw
points, weights = foam.make_events(100000) # a whole batch, vectorised
print(foam.get_integ_mc())                 # the integral and its error
```

Code written against ROOT runs unchanged through the facade:

```python
from pyfoam import TFoam, TFoamIntegrand, TRandom3

class TFDISTR(TFoamIntegrand):
    def Density(self, ndim, x):
        return x[0] * x[0] * x[1]

foam = TFoam("FoamX")
foam.SetkDim(2)
foam.SetnCells(1000)
foam.SetRho(TFDISTR())
foam.SetPseRan(TRandom3())
foam.Initialize()
foam.MakeEvent()
vector, weight = foam.GetMCvect(), foam.GetMCwt()
```

Every ROOT name the tutorials use is there — `SetkDim`, `SetnCells`,
`SetnSampl`, `SetnBin`, `SetEvPerBin`, `SetOptDrive`, `SetOptRej`,
`SetMaxWtRej`, `SetChat`, `SetRho`, `SetPseRan`, `Initialize`,
`MakeEvent`, `GetMCvect`, `GetMCwt`, `GetPrimary`, `GetIntegMC`,
`Finalize`, `GetWtParams` — with ROOT's defaults (`nCells` 1000,
`nSampl` 200, `nBin` 8, `EvPerBin` 25, `OptDrive` 2, `OptRej` 1,
`MaxWtRej` 1.1) and ROOT's `SetChat` banners.

## The three speeds

- **Exact** (`workers=0`, the default): ROOT's serial build and ROOT's
  event-at-a-time stream, bit for bit. Use it to reproduce ROOT, or when
  you only need modest statistics.
- **Parallel build** (`workers=N`, `executor="threads"` or
  `"processes"`): the build still cuts the cells with the largest driver
  integrals, but a round of them at once, their daughters explored
  concurrently. Each daughter runs on its own MT19937 stream spawned
  deterministically from the main one, and the results fold back in a
  fixed order, so **the same seed builds the same foam every time**.
  Threads when the density is NumPy with heavy array work; processes
  when it is plain Python (then it must be picklable, and on macOS your
  script needs the usual `if __name__ == "__main__":` guard).
  `SetWidth(n)` widens the frontier — more cells per round, fewer
  rounds — which pays when each exploration is expensive.
- **Batched generation** (`make_events(n)`): a whole batch of events in
  a handful of NumPy calls — cells chosen through one `searchsorted`,
  the density evaluated once for every candidate, the rejection done in
  place, and the surplus of the last batch kept for the next call. The
  events have exactly the distribution `MakeEvent` gives; only the order
  of the draws in the stream differs, so don't mix a batch into a stream
  that must stay ROOT's. `make_events(n, exact=True)` keeps the stream
  at the batch's cost in speed.

## Numbers

Apple M-series, Python 3.11, NumPy 1.26. The `product` density is
`x0²·x1·x2` (trivially cheap); `mixture` is three 3-D Gaussians; `heavy`
is 150 four-dimensional Gaussians, tens of microseconds per point — the
shape of a RooFit pdf. `ROOT` is real `TFoam` 6.40.04 compiled by ACLiC
with the same density.

| Task | ROOT (compiled) | PyFoam exact | PyFoam optimised |
|---|---|---|---|
| build 5000 cells, 3-D, `product` | 0.05 s | 0.19 s | 1.1 s (threads/processes don't pay here — the work per exploration is µs) |
| 100 k events, `product` | 0.028 s (0.3 µs/event) | 0.93 s (9.3 µs/event) | **0.020 s (0.20 µs/event)**, batched |
| build 5000 cells, 3-D, `mixture` | — | 0.38 s | 1.2 s (processes ×8) |
| 100 k events, `mixture` | — | 3.6 s (36 µs/event) | **0.028 s (0.28 µs/event)**, batched |
| build 2000 cells, 4-D, `heavy` | — | 3.6 s | **1.6 s**, processes ×8 (2.2×); threads don't pay on GIL-bound densities |

What the table says, honestly:

- **Batched generation beats compiled C++ ROOT per event** even on a
  trivial density, and beats PyFoam's own exact stream by 45×. When you
  draw many events — the usual case — PyFoam is faster than ROOT's
  `TFoam` at its best.
- The exact serial build costs ~4× compiled ROOT for cheap densities.
  That is the price of bit-for-bit ROOT reproduction in Python; the
  parallel build recovers it when the density is expensive, which in a
  real analysis it always is — the foam spends its time in *your* pdf,
  and there PyFoam evaluates it vectorised and on many cores where ROOT
  evaluates it point by point on one.
- Threads only pay for densities whose NumPy work releases the GIL;
  processes pay for plain-Python ones. Neither pays for a density that
  costs less than the round-trip to a worker; keep those serial.
- ROOT's `TFoam` has no parallel mode and no batch mode at all.

Run your own: `python -m pyfoam.bench` (also `pyfoam-bench` when
installed) takes `--density product|mixture --dim --cells --events
--workers`.

## Consistency with CERN-ROOT, and its limits

- The exact mode is ROOT's `TFoam` 1.02M line for line: the same
  defaults, the same `Explore`/`Carver`/`Varedu` cut search, the same
  `GenerCel2` cell choice, the same rejection, the same `TRandom3`
  stream — verified event-for-event against real ROOT, and
  cell-for-cell against xrdroot's foam, which the ROOT oracle validated.
- `TRandom3` here is MT19937 exactly as ROOT runs it, checked against the
  published reference implementation in the tests. A seed of 0 asks for
  an unrepeatable stream, as in ROOT; it cannot match ROOT's (ROOT's is
  unrepeatable too — it comes from a `TUUID`).
- The `TFoamMaxwt` weight monitor, ROOT's debug histograms, and the
  predefined/inhibited divisions (`SetInhiDiv`, `SetOptPRD`) are not
  implemented: they touch neither the foam nor the events.
- The Monte-Carlo integral summary (`GetIntegMC`) agrees with ROOT to
  the last few bits — ROOT factors the same sums slightly differently —
  and the tests check it against analytic integrals instead.

## Installation

```bash
pip install .          # from this directory
pip install .[test]
pytest                 # 68 tests; the ROOT-oracle ones skip without the oracle
```

Python ≥ 3.10, NumPy ≥ 1.24 — nothing else.

## Layout

| Module | What it is |
|---|---|
| `pyfoam/random.py` | `TRandom3`, ROOT's Mersenne Twister, standalone |
| `pyfoam/cells.py` | `TFoamCell` — the hyper-rectangles and where each one is |
| `pyfoam/engine.py` | `Foam` — the build (exact and parallel) and the generation (stream and batch) |
| `pyfoam/compat.py` | `TFoam` and `TFoamIntegrand` — ROOT's names over the engine |
| `pyfoam/densities.py` | `GaussianMixture` — a vectorised, analytic, picklable density to try it with |
| `pyfoam/bench.py` | the benchmark CLI |
