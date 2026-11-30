"""The PyFoam benchmark: every mode, one problem, honest numbers.

The two densities are deliberately simple, so that the engine's own cost is
what is measured, not the user's arithmetic:

* ``product`` — ``x0**2 * x1 * x2 ...``, the one the ROOT comparison runs
  with (a product needs no libm and fuses nothing, so C++ and NumPy agree
  bit for bit).
* ``mixture`` — a few axis-aligned Gaussians, a NumPy density of the shape
  a real analysis evaluates: one vectorised pass over all points.

What it shows, run for run: the exact serial build (ROOT's, draw for draw),
the parallel build on threads and processes, event generation one at a time
(ROOT's stream) and a batch at a time (the vectorised way).
"""

from __future__ import annotations

import argparse
import time
from typing import Any

import numpy as np

from pyfoam import Foam, TRandom3
from pyfoam.densities import GaussianMixture

__all__ = ["main"]


def _product(points: Any) -> Any:
    value = points[:, 0] * points[:, 0] * points[:, 1]
    for axis in range(2, points.shape[1]):
        value = value * points[:, axis]
    return value


def _mixture(dim: int) -> GaussianMixture:
    centres = [[0.2, 0.5, 0.8, 0.35, 0.65][:dim]]
    centres += [[0.8] * dim, [0.5] * dim]
    return GaussianMixture(centres, 0.09)


def _build(density: Any, dim: int, cells: int, workers: int, executor: str,
           seed: int) -> tuple[Foam, float]:
    foam = Foam(density, dim, TRandom3(seed), n_cells=cells, workers=workers,
                executor=executor)
    start = time.perf_counter()
    foam.initialize()
    return foam, time.perf_counter() - start


def _generate(foam: Foam, events: int, batched: bool) -> tuple[Any, float]:
    start = time.perf_counter()
    if batched:
        foam.make_events(events)
    else:
        for _ in range(events):
            foam.make_event()
    return None, time.perf_counter() - start


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="benchmark PyFoam's modes")
    parser.add_argument("--dim", type=int, default=3)
    parser.add_argument("--cells", type=int, default=5000)
    parser.add_argument("--events", type=int, default=100000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--density", choices=("product", "mixture"), default="product")
    parser.add_argument("--seed", type=int, default=4357)
    args = parser.parse_args(argv)

    density = _product if args.density == "product" else _mixture(args.dim)
    print(f"{args.density} density, {args.dim} dimensions, {args.cells} cells, "
          f"{args.events} events, seed {args.seed}")

    foam, seconds = _build(density, args.dim, args.cells, 0, "threads", args.seed)
    print(f"build, exact serial         {seconds:8.3f} s")
    exact_foam = foam

    _, seconds = _generate(exact_foam, args.events, batched=False)
    print(f"events, one at a time       {seconds:8.3f} s  "
          f"({1e6 * seconds / args.events:6.2f} us/event)")

    batched = Foam(density, args.dim, TRandom3(args.seed), n_cells=args.cells)
    batched.initialize()
    _, seconds = _generate(batched, args.events, batched=True)
    print(f"events, batched             {seconds:8.3f} s  "
          f"({1e6 * seconds / args.events:6.2f} us/event)")
    same = np.allclose(batched.build_integral(), exact_foam.build_integral(),
                       rtol=1e-3)
    print(f"  both builds' integral agree: {same}")

    for executor in ("threads", "processes"):
        foam, seconds = _build(density, args.dim, args.cells, args.workers,
                               executor, args.seed)
        _, generating = _generate(foam, args.events, batched=True)
        print(f"build, {executor:9s} x{args.workers}     {seconds:8.3f} s, "
              f"batched events {generating:6.3f} s")


if __name__ == "__main__":
    main()
