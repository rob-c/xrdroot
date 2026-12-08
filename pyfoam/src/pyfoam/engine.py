"""The FOAM engine: ROOT's build, a parallel build, and vectorised generation.

A foam is built by splitting the unit hypercube into cells, one cut at a
time, always cutting the cell whose short Monte Carlo exploration says it is
the worst fit to the density, until there are as many cells as were asked
for. An event is then a cell chosen in proportion to its share of the
primary integral, a uniform point inside it, and a rejection against the
density there. That is S. Jadach's FOAM (Comput. Phys. Commun. 152 (2003)
55), and it is what ROOT's ``TFoam`` does; this module is that algorithm,
with the arithmetic written to match ROOT's expression for expression.

Three speeds are on offer, and they trade exactness for none of the
algorithm's content:

* **Exact** — ``workers=0`` (the default). Every choice — which cell to cut,
  along which edge, where; which cell an event lands in, which point, accept
  or reject — is made from the same draws from the same ``TRandom3`` in the
  same order as ROOT's ``TFoam``, so the cells are ROOT's cells and the
  events ROOT's events, to the last bit. One event at a time.
* **Parallel build** — ``workers=N`` with ``executor="threads"`` or
  ``"processes"``. The build still cuts the cell with the largest driver
  integral, but a round of up to ``N`` of them at once: their daughters are
  explored concurrently, each from its own ``TRandom3`` stream spawned
  deterministically from the main one, and the results are applied in the
  order the cells were picked, so the same seed always builds the same foam.
  The greedy invariant of the algorithm — never cut a cell while a worse one
  is known — is kept up to the width of the round; the foam is ROOT's foam
  in structure and quality, built with N cores instead of one.
* **Batched generation** — :meth:`Foam.make_events`. A whole batch of events
  is drawn in a handful of NumPy calls: the cells chosen at once through the
  cumulative shares, the points evaluated by the density in one vectorised
  call, the rejection done in place. The events have exactly the
  distribution ``MakeEvent`` gives (the accepted candidates are exact
  samples of the density), but the draws come in blocks rather than one
  event at a time, so the stream — and only the stream — differs.

Left out, because they touch neither the algorithm nor the events: the
weight histogram and ``TFoamMaxwt`` monitor, the debug histograms, and the
predefined and inhibited divisions ROOT's tutorials never set. Where ROOT
only prints an error and carries on into undefined behaviour — a density
with no positive value, a cell with no edge to cut — this refuses instead.
"""

from __future__ import annotations

import heapq
import math
import pickle
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import numpy as np

from .cells import Cell
from .random import TRandom3

__all__ = ["Foam"]

#: ``gHigh`` and ``gVlow`` in ``TFoam.cxx``: the starting minimum and maximum.
HIGH = 1.0e150
VLOW = -1.0e150
#: The most candidates one batch of generation looks at at once, to bound memory.
BATCH = 1 << 20
#: The 64-bit mask of the mixing function that spawns a cell's random stream.
_MASK64 = (1 << 64) - 1

#: A density over the unit hypercube: points ``(n, dim)`` in, ``n`` values out.
Density = Any


@dataclass(frozen=True)
class _Settings:
    """The exploration's knobs, in the form a worker process can be sent."""

    dim: int
    n_sampl: int
    n_bin: int
    ev_per_bin: int
    opt_drive: int


def _mix64(x: int) -> int:
    """One round of SplitMix64: decorrelating, invertible, cheap."""
    x = (x + 0x9E3779B97F4A7C15) & _MASK64
    z = x
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
    return (z ^ (z >> 31)) & _MASK64


def _cell_stream(entropy: int, serial: int) -> TRandom3:
    """The MT19937 stream a cell's exploration runs on in a parallel build.

    ROOT's seeding of ``TRandom3`` walks a 624-step recurrence in Python,
    which would cost more than the exploration itself; and the parallel
    build's streams are not ROOT's stream anyway — they only have to be
    deterministic from the main stream and independent of one another. So
    the state here is 624 decorrelated words made in one vectorised pass,
    each the SplitMix64 mixing of the build's entropy, the cell's place in
    the list, and the word's own index. Any non-zero 624 words are a valid
    Mersenne Twister state, and the generator twists from it as usual.
    """
    index = np.arange(624, dtype=np.uint64)
    x = (np.uint64(_mix64(entropy + serial)) + index * np.uint64(0x94D049BB133111EB))
    z = x ^ (x >> 30)
    z = (z * np.uint64(0xBF58476D1CE4E5B9)) & _MASK64
    z = z ^ (z >> 27)
    words = ((z * np.uint64(0x94D049BB133111EB)) & _MASK64 ^ (z >> 31)).astype(np.uint32)
    words = np.where(words == 0, np.uint32(0x9E3779B9), words)
    stream = TRandom3.__new__(TRandom3)  # no seeding recurrence: the state is the words
    stream._twister = np.random.MT19937(0)
    stream.set_state({"fMt": words, "fCount624": 624})
    return stream


#: What a worker process holds after it is initialised: the settings and the density.
_WORKER: tuple[_Settings, Density] | None = None


def _init_worker(settings: _Settings, density: Density) -> None:
    global _WORKER
    _WORKER = (settings, density)


def _explore_worker(task: tuple[Any, Any, float, int, int]) -> Any:
    assert _WORKER is not None  # set by _init_worker, in this process only
    settings, density = _WORKER
    posi, size, volume, entropy, serial = task
    return _explore_core(settings, density, _cell_stream(entropy, serial), posi, size, volume)


def _check_options(dim: int, n_sampl: int, n_bin: int, opt_drive: int) -> None:
    """Refuse the settings ``TFoam`` cannot build a foam with."""
    if dim < 1:
        raise ValueError(f"FOAM needs at least one dimension, not {dim}.")
    if n_sampl < 1 or n_bin < 1:
        raise ValueError(
            "FOAM needs at least one exploration point and one histogram bin per cell, "
            f"not {n_sampl} and {n_bin}."
        )
    if opt_drive not in (1, 2):
        raise ValueError(
            "FOAM's driver is 1 (reduce the variance) or 2 (reduce the maximum weight), "
            f"not {opt_drive}."
        )


def _picklable(density: Density) -> bool:
    """Whether a parallel build on processes can send the density to a worker."""
    try:
        pickle.dumps(density)
    except Exception:
        return False
    return True


class Foam:
    """``TFoam``: a foam of cells over the unit hypercube, and events drawn from it.

    ``density`` takes an array of points, shape ``(n, dim)``, in the unit
    hypercube and returns their ``n`` values. Only ratios of values decide
    anything, so the density need not be normalised; but for ROOT's events
    to the last bit it must be the numbers ROOT's integrand returns, since a
    rescaled density rounds differently. The keyword options are
    ``TFoam``'s setters, with ``TFoam``'s defaults: ``n_cells``
    (``SetnCells``), ``n_sampl`` (``SetnSampl``), ``n_bin`` (``SetnBin``),
    ``ev_per_bin`` (``SetEvPerBin``), ``opt_drive`` (1 to reduce the
    variance, 2 the maximum weight), ``opt_rej`` (1 for unweighted events)
    and ``max_wt_rej``.

    ``rng`` is any generator answering ``rndm(n)`` with ``n`` numbers in
    ]0, 1[ — :class:`~pyfoam.random.TRandom3` for ROOT's stream.
    ``workers`` is how many cells a parallel build round cuts at once (0 for
    the exact, one-at-a-time build); ``executor`` picks threads or processes
    for it — threads when the density is NumPy and lets go of the GIL,
    processes when it is plain Python, in which case it must be picklable.

    :meth:`initialize` builds the foam and :meth:`make_event` then makes one
    event, left in :attr:`mc_vect` with its weight in :attr:`mc_wt`;
    :meth:`make_events` makes a whole batch of them at once.
    """

    def __init__(
        self,
        density: Density,
        dim: int,
        rng: Any,
        *,
        n_cells: int = 1000,
        n_sampl: int = 200,
        n_bin: int = 8,
        ev_per_bin: int = 25,
        opt_drive: int = 2,
        opt_rej: int = 1,
        max_wt_rej: float = 1.1,
        chat_level: int = 0,
        workers: int = 0,
        executor: str = "threads",
        width: int = 0,
    ) -> None:
        _check_options(dim, n_sampl, n_bin, opt_drive)
        if workers < 0:
            raise ValueError(
                f"workers is how many cells a build round cuts at once, not {workers}.")
        if executor not in ("threads", "processes"):
            raise ValueError(
                f'The executor of a parallel build is "threads" or "processes", '
                f"not {executor!r}.")
        if workers > 0 and executor == "processes" and not _picklable(density):
            raise ValueError(
                "A parallel build on processes sends the density to its workers, so it "
                "must be picklable; define it at the top level of a module, or use "
                'executor="threads".'
            )
        self.density = density
        self.dim = dim
        self.rng = rng
        self.n_cells = n_cells
        self.n_sampl = n_sampl
        self.n_bin = n_bin
        self.ev_per_bin = ev_per_bin
        self.opt_drive = opt_drive
        self.opt_rej = opt_rej
        self.max_wt_rej = max_wt_rej
        self.chat_level = chat_level
        self.workers = workers
        if width < 0:
            raise ValueError(
                f"width is how many cells one parallel round cuts at once, not {width}.")
        self.executor = executor
        #: How many cells one round of a parallel build cuts at once. The
        #: default, ``workers``, is the most faithful to ROOT's one-cut-at-
        #: a-time greed; a wider frontier means fewer, fatter rounds, which
        #: pays when each exploration is expensive or the workers are
        #: processes and every round costs a message.
        self.width = width or max(workers, 1)
        self._settings = _Settings(dim, n_sampl, n_bin, ev_per_bin, opt_drive)
        self.cells: list[Cell] = []
        self._drivers: list[tuple[float, int]] = []
        self.active: list[Cell] = []
        self.prim_acu: list[float] = []
        self.prime = 0.0
        self.n_calls = 0
        self.mc_vect: Any = np.zeros(dim)
        self.mc_wt = 0.0
        self._reset_sums()
        self._spare: tuple[Any, Any] | None = None
        self._accept_rate = 0.5

    def _reset_sums(self) -> None:
        """Zero the sums of the generation's weights, as ``Initialize`` ends by doing."""
        self.sum_wt = 0.0
        self.sum_wt2 = 0.0
        self.sum_ove = 0.0
        self.nev_gen = 0.0
        self.wt_max = VLOW
        self.wt_min = HIGH

    # -- the build-up -------------------------------------------------------------------

    def initialize(self) -> None:
        """``Initialize``: explore the root cell, grow the foam, and list the active cells."""
        if self.chat_level > 0:
            from . import verbosity

            verbosity.header(self)
        root = Cell(None, 0)
        self.cells = [root]
        self._drivers = []
        self._explore(root)
        if self.workers > 1:
            self._grow_parallel()
        else:
            self._grow()
        self._make_active_list()
        self._reset_sums()
        if self.chat_level > 0:
            from . import verbosity

            verbosity.summary(self)
        if self.chat_level == 2:
            from . import verbosity

            verbosity.cells(self)

    def _grow(self) -> None:
        """``Grow``: cut the cell with the largest driver integral until the cells run out.

        ``PeekMax`` looks through every cell each time in ROOT; an active
        cell's driver integral never changes once it is explored, so a heap
        keyed on its size and then its place in the list picks the same cell
        — the first of the largest — without the search. Each cell's entry
        is consumed by the cut of that cell, so only active cells are ever
        in it. A NaN is never the largest, and never enters the heap.
        """
        while len(self.cells) + 1 < self.n_cells:
            if not self._drivers:
                raise ValueError(
                    "No cell of the foam has a driver integral to choose it by; "
                    "the density must be finite."
                )
            if self.chat_level > 0:
                from . import verbosity

                verbosity.progress(self)
            self._divide(self.cells[heapq.heappop(self._drivers)[1]])
        if self.chat_level > 0:
            from . import verbosity

            verbosity.line()

    def _grow_parallel(self) -> None:
        """``Grow`` on several cores: cut a round of the worst cells, explore the daughters at once.

        One round pops the ``workers`` largest driver integrals, makes the
        two daughters of each, and explores all of them concurrently — each
        on its own ``TRandom3``, seeded from the main stream's entropy and
        the daughter's place in the list. The results are folded back in
        the order the cells were picked, daughter after daughter, so the
        ancestor updates add in one fixed order and the same seed builds
        the same foam every time.
        """
        if self.executor == "threads":
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                self._grow_rounds(lambda tasks: list(pool.map(self._explore_task, tasks)))
        else:
            with ProcessPoolExecutor(
                max_workers=self.workers, initializer=_init_worker,
                initargs=(self._settings, self.density),
            ) as pool:
                # a round holds two explorations per cut cell, one message per
                # worker keeps the workers busy without handing a whole round
                # to one of them
                self._grow_rounds(
                    lambda tasks: list(pool.map(_explore_worker, tasks, chunksize=2)))

    def _grow_rounds(self, run: Any) -> None:
        """The rounds of a parallel build, on a pool that already exists.

        A round of explorations is far too short a unit of work to pay for
        starting a process, and on macOS even a thread, every time — so the
        pool is made once for the whole build and this walks the rounds on
        it, in the order the cells were picked, so the same seed always
        builds the same foam.
        """
        entropy = int(self.rng.rndm() * 2.0**53)
        while len(self.cells) + 1 < self.n_cells:
            if not self._drivers:
                raise ValueError(
                    "No cell of the foam has a driver integral to choose it by; "
                    "the density must be finite."
                )
            if self.chat_level > 0:
                from . import verbosity

                verbosity.progress(self)
            width = min(self.width, (self.n_cells - 1 - len(self.cells)) // 2,
                        len(self._drivers))
            daughters: list[Cell] = []
            for _ in range(width):
                daughters += self._divide_geometry(self.cells[heapq.heappop(self._drivers)[1]])
            tasks = [
                (daughter.posi, daughter.size, daughter.volume,
                 entropy, daughter.serial)
                for daughter in daughters
            ]
            results = run(tasks)
            for daughter, result in zip(daughters, results, strict=True):
                self._apply_exploration(daughter, result)
        if self.chat_level > 0:
            from . import verbosity

            verbosity.line()

    def _explore_task(self, task: tuple[Any, Any, float, int, int]) -> Any:
        posi, size, volume, entropy, serial = task
        return _explore_core(
            self._settings, self.density, _cell_stream(entropy, serial), posi, size, volume)

    def _offer(self, cell: Cell) -> None:
        """Put an explored active cell among those ``PeekMax`` may choose."""
        if not math.isnan(cell.driv):
            heapq.heappush(self._drivers, (-abs(cell.driv), cell.serial))

    def _divide_geometry(self, cell: Cell) -> list[Cell]:
        """``Divide`` up to the geometry: retire the cell, place its two daughters.

        The daughters' integrals start at half the parent's, as
        ``CellFill`` has it, and their places are fixed by the parent's cut
        before any exploration runs — so a parallel round can make and
        explore them in any order.
        """
        if not 0 <= cell.best < self.dim:
            raise ValueError(
                "A cell of the foam has no edge to cut along, which happens only "
                "when the density is negative; FOAM needs a density of at least zero."
            )
        cell.active = False
        cell.dau0 = Cell(cell, len(self.cells))
        cell.dau1 = Cell(cell, len(self.cells) + 1)
        self.cells += [cell.dau0, cell.dau1]
        for daughter in (cell.dau0, cell.dau1):
            daughter.place(self.dim)
        return [cell.dau0, cell.dau1]

    def _divide(self, cell: Cell) -> None:
        """``Divide``: retire the cell and explore its two daughters, first then second."""
        for daughter in self._divide_geometry(cell):
            self._explore(daughter)

    def _make_active_list(self) -> None:
        """``MakeActiveList``: the active cells, their cumulative share of the primary, in tables.

        The tables are what a batch of events is drawn from: one row per
        active cell of its corner, size, volume and primary integral.
        """
        self.active = [cell for cell in self.cells if cell.active]
        prime = 0.0
        for cell in self.active:
            prime += cell.prim
        if prime == 0.0:
            raise ValueError(
                "The density is zero everywhere FOAM looked, so there is nothing to generate from."
            )
        self.prime = prime
        total = 0.0
        self.prim_acu = []
        for cell in self.active:
            total = total + cell.prim / prime
            self.prim_acu.append(total)
        self._active_posi = np.array([cell.posi for cell in self.active])
        self._active_size = np.array([cell.size for cell in self.active])
        self._active_volume = np.array([cell.volume for cell in self.active])
        self._active_prim = np.array([cell.prim for cell in self.active])

    # -- exploring a cell ---------------------------------------------------------------

    def _explore(self, cell: Cell) -> None:
        """``Explore``: sample the cell, choose its cut, set its and its ancestors' integrals."""
        cell.place(self.dim)
        result = _explore_core(
            self._settings, self.density, self.rng, cell.posi, cell.size, cell.volume)
        self._apply_exploration(cell, result)

    def _apply_exploration(self, cell: Cell, result: Any) -> None:
        """Set an explored cell's cut and integrals, and carry its change up the tree.

        ``int_old`` and ``dri_old`` are what the cell's estimates were before
        the exploration — half its parent's at birth — and every ancestor
        takes the difference back out, as ROOT does, so the integrals up the
        tree are always the sums of the active leaves below.
        """
        best, xdiv, int_true, int_driv, int_prim, calls = result
        int_old, dri_old = cell.intg, cell.driv
        cell.best, cell.xdiv = best, xdiv
        cell.intg, cell.driv, cell.prim = int_true, int_driv, int_prim
        parent = cell.parent
        while parent is not None:
            parent.intg = parent.intg + int_true - int_old
            parent.driv = parent.driv + int_driv - dri_old
            parent = parent.parent
        self.n_calls += calls
        self._offer(cell)

    # -- generation ---------------------------------------------------------------------

    def make_event(self) -> Any:
        """``MakeEvent``: the next event, kept in :attr:`mc_vect`, its weight in :attr:`mc_wt`.

        The draws are ROOT's: one for the cell, one per dimension for the
        point, one for the rejection.
        """
        while True:
            cell = self._gener_cel2()
            alpha = np.asarray(self.rng.rndm(self.dim))
            vect = cell.posi + alpha * cell.size
            value = float(np.asarray(self.density(vect.reshape(1, self.dim)),
                                    dtype=np.float64).reshape(1)[0])
            mcwt = cell.volume * value / cell.prim
            self._count(vect, mcwt)
            if self.opt_rej != 1 or self._accept(mcwt):
                return self.mc_vect.copy()

    def make_events(self, count: int, *, exact: bool = False) -> tuple[Any, Any]:
        """The next ``count`` events and their weights, a whole batch at once.

        Each batch draws its cells through the cumulative shares in one
        ``searchsorted``, evaluates the density of every candidate point in
        one call, and does the rejection in place — so a batch costs a
        handful of NumPy calls where ``MakeEvent`` costs a Python loop per
        event. The events have exactly the distribution
        :meth:`make_event` gives; only the order of the draws in the stream
        differs, so the batch is not for mixing into a stream that must stay
        ROOT's. Candidates a batch accepts past the ``count`` asked for are
        kept for the next call rather than thrown away.

        ``exact=True`` makes the events one by one by :meth:`make_event`
        instead: the ROOT stream, at the batch's cost in speed.
        """
        wanted = int(count)
        if wanted < 0:
            raise ValueError(f"count is how many events to make, which cannot be {count}.")
        if wanted == 0:
            return np.empty((0, self.dim)), np.empty(0)
        if exact:
            rows = [self.make_event() for _ in range(wanted)]
            return (np.array(rows).reshape(wanted, self.dim),
                    np.array([float(self.mc_wt)] * wanted))
        points = np.empty((wanted, self.dim))
        weights = np.empty(wanted)
        filled = 0
        while filled < wanted:
            if self._spare is not None:
                spare_points, spare_wts = self._spare
                take = min(len(spare_wts), wanted - filled)
                points[filled : filled + take] = spare_points[:take]
                weights[filled : filled + take] = spare_wts[:take]
                filled += take
                self._spare = (
                    (spare_points[take:], spare_wts[take:]) if take < len(spare_wts) else None
                )
                continue
            self._fill_batch(max(int((wanted - filled) / self._accept_rate) + 16, 16))
        self.mc_vect = points[-1].copy()
        self.mc_wt = float(weights[-1])
        return points, weights

    def _fill_batch(self, chunk: int) -> None:
        """Evaluate one batch of event candidates, accept by rejection, and bank the surplus.

        Every candidate counts its weight in the generation's sums, accepted
        or not, as ``MakeEvent`` counts before its rejection test.
        """
        chunk = min(chunk, BATCH)
        u = np.asarray(self.rng.rndm(chunk))
        index = np.searchsorted(self.prim_acu, u, side="right")
        index[index >= len(self.active)] = len(self.active) - 1
        alphas = np.asarray(self.rng.rndm(chunk * self.dim)).reshape(chunk, self.dim)
        vects = self._active_posi[index] + alphas * self._active_size[index]
        values = np.asarray(self.density(vects), dtype=np.float64).reshape(chunk)
        mcwts = self._active_volume[index] * values / self._active_prim[index]
        self.n_calls += chunk
        self.sum_wt += float(np.sum(mcwts))
        self.sum_wt2 += float(np.sum(mcwts * mcwts))
        self.nev_gen += chunk
        self.wt_max = max(self.wt_max, float(mcwts.max()))
        self.wt_min = min(self.wt_min, float(mcwts.min()))
        if self.opt_rej != 1:
            self._accept_rate = 1.0
            self._spare = (vects, mcwts)
            return
        reject = np.asarray(self.rng.rndm(chunk))
        accept = ~(self.max_wt_rej * reject > mcwts)
        wts = np.where(mcwts < self.max_wt_rej, 1.0, mcwts / self.max_wt_rej)
        overflow = accept & (mcwts >= self.max_wt_rej)
        if overflow.any():
            self.sum_ove += float(np.sum(wts[overflow] - self.max_wt_rej))
        self._accept_rate = max(float(np.count_nonzero(accept)) / chunk, 0.01)
        self._spare = (vects[accept], wts[accept]) if accept.any() else None

    def _count(self, vect: Any, mcwt: float) -> None:
        """Keep the event and add its weight to the sums, as ``MakeEvent`` does before rejecting."""
        self.mc_vect = vect
        self.mc_wt = mcwt
        self.n_calls += 1
        self.sum_wt += mcwt
        self.sum_wt2 += mcwt * mcwt
        self.nev_gen += 1
        self.wt_max = max(self.wt_max, mcwt)
        self.wt_min = min(self.wt_min, mcwt)

    def _accept(self, mcwt: float) -> bool:
        """The rejection that makes events of weight one, drawing one number."""
        if self.max_wt_rej * self.rng.rndm() > mcwt:
            return False
        if mcwt < self.max_wt_rej:
            self.mc_wt = 1.0
        else:
            self.mc_wt = mcwt / self.max_wt_rej
            self.sum_ove += self.mc_wt - self.max_wt_rej
        return True

    def _gener_cel2(self) -> Cell:
        """``GenerCel2``: an active cell by its share of the primary, by interpolation search."""
        acu = self.prim_acu
        random = self.rng.rndm()
        lo, hi = 0, len(acu) - 1
        flo, fhi = acu[lo], acu[hi]
        while lo + 1 < hi:
            hit = lo + int((hi - lo) * (random - flo) / (fhi - flo) + 0.5)
            hit = min(max(hit, lo + 1), hi - 1)
            if acu[hit] > random:
                hi, fhi = hit, acu[hit]
            else:
                lo, flo = hit, acu[hit]
        return self.active[lo] if acu[lo] > random else self.active[hi]

    # -- what the foam says about the density -------------------------------------------

    def build_integral(self) -> float:
        """The root cell's estimate of the integral, as ``Initialize``'s summary prints it."""
        return float(self.cells[0].intg)

    def get_primary(self) -> float:
        """``GetPrimary``: the primary total integral, the sum of the active cells' shares."""
        return float(self.prime)

    def get_integ_mc(self) -> tuple[float, float]:
        """``GetIntegMC``: the Monte-Carlo integral of the events made, and its error.

        An event's weight has mean ``integral / primary`` — the cell's share
        of the primary against the density's share of the integral — so the
        integral is the primary times the mean weight, and its error the
        primary times the standard error of the mean.
        """
        if self.nev_gen <= 0.0:
            return 0.0, 0.0
        mean = self.sum_wt / self.nev_gen
        spread = math.sqrt(max(self.sum_wt2 / self.nev_gen - mean * mean, 0.0))
        return (self.prime * mean,
                self.prime * spread / math.sqrt(self.nev_gen))

    def get_wt_params(self) -> tuple[float, float, float, float]:
        """``GetWtParams``: how many events, the mean weight, the largest, and their spread."""
        if self.nev_gen <= 0.0:
            return 0.0, 0.0, 0.0, 0.0
        mean = self.sum_wt / self.nev_gen
        spread = math.sqrt(max(self.sum_wt2 / self.nev_gen - mean * mean, 0.0))
        return (self.nev_gen, mean, self.wt_max, spread)

    def finalize(self) -> tuple[float, float]:
        """``Finalize``: the Monte-Carlo integral and its error, as ``GetIntegMC`` gives them."""
        return self.get_integ_mc()


# -- the exploration of one cell, shared by every way of running it ---------------------


def _explore_core(
    settings: _Settings, density: Density, rng: Any, posi: Any, size: Any, volume: float,
) -> tuple[int, float, float, float, float, int]:
    """``Explore`` of a cell whose geometry is known: its cut, and its three integrals.

    Everything the caller needs to bookkeep — and nothing it already knows —
    so the same code explores in the serial build, on a thread, and in a
    worker process.
    """
    alpha, wt, sums = _sample(settings, density, rng, posi, size, volume)
    nev_mc = float(len(wt))
    int_true = sums[0] / (nev_mc + 0.000001)
    content = _edge_histogram(alpha, wt, settings.n_bin)
    if settings.opt_drive == 1:
        sumw2 = _edge_histogram(alpha, wt * wt, settings.n_bin)
        best, xdiv = _varedu(sums, nev_mc, content, sumw2)
        int_prim = math.sqrt(sums[1] / nev_mc)
        int_driv = int_prim - int_true
    else:
        best, xdiv = _carver(content)
        int_prim = float(np.fmax.reduce(wt, initial=VLOW))
        int_driv = int_prim - int_true
    return best, xdiv, int_true, int_driv, int_prim, int(alpha.shape[0])


def _sample(
    settings: _Settings, density: Density, rng: Any, posi: Any, size: Any, volume: float,
) -> tuple[Any, Any, list[float]]:
    """The exploration's points (as fractions of the cell), their weights, and their sums.

    ``Explore`` stops early once the effective number of events reaches
    ``n_bin * ev_per_bin``. That cannot happen before that many points have
    been drawn, so those are drawn at once; from there on it is one point at
    a time, as ROOT goes, so that no draw is taken that ROOT would have left
    for the next cell.
    """
    n_sampl, n_bin, ev_per_bin = settings.n_sampl, settings.n_bin, settings.ev_per_bin
    threshold = n_bin * ev_per_bin
    first = min(n_sampl, max(threshold - 1, 1))
    alpha, wt = _weights(density, rng, posi, size, volume, first, settings.dim)
    sums = [float(np.cumsum(wt)[-1]), float(np.cumsum(wt * wt)[-1])]
    alphas, wts = [alpha], [wt]
    for _ in range(first, n_sampl):
        if _nev_eff(sums) >= threshold:
            break
        alpha, wt = _weights(density, rng, posi, size, volume, 1, settings.dim)
        one = float(wt[0])
        sums[0] += one
        sums[1] += one * one
        alphas.append(alpha)
        wts.append(wt)
    return np.concatenate(alphas), np.concatenate(wts), sums


def _weights(
    density: Density, rng: Any, posi: Any, size: Any, volume: float, count: int, dim: int,
) -> tuple[Any, Any]:
    """``count`` uniform points in the cell and their weights, ``volume * density``."""
    alpha = np.asarray(rng.rndm(count * dim)).reshape(count, dim)
    points = posi + alpha * size
    values = np.asarray(density(points), dtype=np.float64).reshape(count)
    return alpha, volume * values


def _nev_eff(sums: list[float]) -> float:
    """The effective number of events of an exploration so far, ``(sum w)**2 / sum w**2``."""
    return 0.0 if sums[1] == 0.0 else sums[0] * sums[0] / sums[1]


def _edge_histogram(alpha: Any, weights: Any, n_bin: int) -> Any:
    """``fHistEdg``: for each edge, the weights binned by where along it the points fell.

    Row ``k`` is edge ``k``'s ``TH1D`` over [0, 1] with ``n_bin`` bins,
    filled point by point as ``Explore`` fills it. ``bincount`` adds each
    weight to its bin in the order of the points, starting from zero, which
    is the order and the arithmetic of the ``Fill`` calls.
    """
    dim = alpha.shape[1]
    bins = (n_bin * alpha).astype(np.int64) + np.arange(dim) * n_bin
    spread = np.repeat(weights, dim)
    return np.bincount(bins.ravel(), weights=spread, minlength=dim * n_bin).reshape(dim, n_bin)


# -- the two cut searches ---------------------------------------------------------------


def _carver(content: Any) -> tuple[int, float]:
    """``Carver``: the edge and cut that carve away the most of the maximum weight.

    For each edge, the carve is how far the bins fall below the highest one;
    the edge with the largest total is cut at the lower end of its deepest
    valley (or its upper end, when the valley starts at the edge). An edge
    whose every bin is negative stops the search where it is, as in ROOT.
    """
    k_best, x_best = -1, 0.5
    carv_max = VLOW
    n_bin = content.shape[1]
    for k, row in enumerate(content):
        bins = [float(b) for b in row]
        bin_max, carv_tot = _carve_total(bins)
        if bin_max < 0:
            return k_best, x_best
        if carv_tot > carv_max:
            carv_max = carv_tot
            j_low, j_up = _deepest_valley(bins, bin_max)
            k_best = k
            x_best = j_low / n_bin if j_low != 0 else (j_up + 1) / n_bin
    return k_best, x_best


def _carve_total(bins: list[float]) -> tuple[float, float]:
    """The highest bin (``TMath::Max`` from ``gVlow``) and how far all bins fall below it."""
    bin_max = VLOW
    for b in bins:
        bin_max = bin_max if bin_max >= b else b
    carv_tot = 0.0
    for b in bins:
        carv_tot = carv_tot + (bin_max - b)
    return bin_max, carv_tot


def _deepest_valley(bins: list[float], bin_max: float) -> tuple[int, int]:
    """The first and last bin of the run carving most below ``bin_max``, first found first."""
    j_low, j_up = 0, len(bins) - 1
    carv_one = VLOW
    for i, the_bin in enumerate(bins):
        i_low = _walk(bins, the_bin, range(i, -1, -1))
        i_up = _walk(bins, the_bin, range(i, len(bins)))
        carve = (i_up - i_low + 1) * (bin_max - the_bin)
        if carve > carv_one:
            carv_one, j_low, j_up = carve, i_low, i_up
    return j_low, j_up


def _walk(bins: list[float], level: float, steps: range) -> int:
    """How far from its start ``steps`` goes before reaching a bin above ``level``."""
    reached = steps[0]
    for j in steps:
        if level < bins[j]:
            break
        reached = j
    return reached


def _varedu(sums: list[float], nent: float, content: Any, sumw2: Any) -> tuple[int, float]:
    """``Varedu``: the edge and cut that most reduce the spread of the weights.

    For each edge, every run of bins is tried as the inside of a cut; the
    edge whose best run gains most over the uncut cell wins, cut at the
    run's lower end (or upper end, when the run starts at the edge). Its
    arithmetic is ROOT's, square roots of NaN and all: the runs are summed
    left to right exactly as ROOT's ``for`` loops add them (``cumsum``, not
    ``sum``), each bin's error is the square of the square root of its
    entry, and the spreads are ROOT's expression evaluated elementwise, so
    the answer is the same to the last bit as the loops ROOT wrote.

    ROOT records an improvement with ``>=``, so of equal gains the last edge
    wins, and inside an edge the first run of the smallest spread; both are
    kept here.
    """
    n_bin = content.shape[1]
    with np.errstate(all="ignore"):
        ssw = np.sqrt(np.float64(sums[1])) / np.sqrt(np.float64(nent))
        bests, x_mins, x_maxs = _best_runs(sums[1], content, sumw2, float(nent), n_bin)
        gains = np.where(bests < HIGH, ssw - bests, 0.0)
        if np.any(gains >= 0.0):
            k_best = int(np.flatnonzero(gains == gains.max())[-1])
            x_min, x_max = float(x_mins[k_best]), float(x_maxs[k_best])
            return k_best, (x_max if int(n_bin * x_min) == 0 else x_min)
    return -1, 0.5


def _best_runs(
    sums_all: float, content: Any, sumw2: Any, nent: float, n_bin: int,
) -> tuple[Any, Any, Any]:
    """Every edge's best run of bins: the smallest spread, and the run, first found first.

    A row of the triangle for edge ``k`` is ``cumsum`` of the bins from
    ``j_lo`` up — ROOT's running sum, in its order — so the values are the
    ones its loop computes, not the differences of a total. The runs a row
    never reaches are NaN, which no comparison in ROOT ever selects and
    ``nanargmin`` passes over here; the first of the smallest wins there as
    the first strict improvement wins in the loop. An edge whose runs are
    all NaN keeps ROOT's starting answers: the spread ``gHigh`` and a cut at
    zero.
    """
    dims = content.shape[0]
    bests = np.full(dims, HIGH)
    x_mins = np.zeros(dims)
    x_maxs = np.zeros(dims)
    steps = np.arange(n_bin)
    with np.errstate(all="ignore"):
        for k in range(dims):
            errors = np.square(np.sqrt(np.asarray(sumw2[k], dtype=np.float64)))
            row = np.asarray(content[k], dtype=np.float64)
            asw = np.full((n_bin, n_bin), np.nan)
            assw = np.full((n_bin, n_bin), np.nan)
            for start in range(n_bin):
                length = n_bin - start
                asw[start, :length] = np.cumsum(row[start:])
                assw[start, :length] = np.cumsum(errors[start:])
            x_lo = (np.arange(1, n_bin + 1) - 1.0) / n_bin
            x_up = (np.arange(1, n_bin + 1)[:, None] + steps) * 1.0 / n_bin
            widths = x_up - x_lo[:, None]
            inside = np.sqrt(assw) / np.sqrt(nent * widths) * widths
            rest = 1.0 - x_up + x_lo[:, None]
            outside = np.sqrt(sums_all - assw) / np.sqrt(nent * rest) * rest
            spread = (inside + outside).ravel()
            if not np.all(np.isnan(spread)):
                at = int(np.nanargmin(spread))
                start, step = at // n_bin, at % n_bin
                bests[k] = spread[at]
                x_mins[k] = x_lo[start]
                x_maxs[k] = (start + 1 + step) * 1.0 / n_bin
    return bests, x_mins, x_maxs
