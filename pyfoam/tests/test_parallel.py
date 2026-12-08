"""The parallel build: ROOT's quality, a fixed foam for a fixed seed, every core."""

import numpy as np
import pytest

from pyfoam import Foam, TRandom3
from pyfoam.densities import GaussianMixture

#: The mixture the whole suite samples: two bumps in the unit square.
MIX = GaussianMixture([[0.3, 0.4], [0.7, 0.6]], [0.08, 0.12])


def _cells_table(foam: Foam) -> tuple:
    return tuple(
        (cell.serial, cell.best, round(cell.xdiv, 12), round(cell.intg, 12),
         round(cell.driv, 12), round(cell.prim, 12))
        for cell in foam.cells
    )


def test_workers_one_is_the_exact_serial_build() -> None:
    exact = Foam(MIX, 2, TRandom3(4357), n_cells=300)
    exact.initialize()
    serial = Foam(MIX, 2, TRandom3(4357), n_cells=300, workers=1)
    serial.initialize()
    assert _cells_table(serial) == _cells_table(exact)


def test_a_parallel_build_is_deterministic_for_a_fixed_seed() -> None:
    first = Foam(MIX, 2, TRandom3(4357), n_cells=400, workers=4)
    first.initialize()
    second = Foam(MIX, 2, TRandom3(4357), n_cells=400, workers=4)
    second.initialize()
    assert _cells_table(first) == _cells_table(second)
    one, _ = first.make_events(100)
    two, _ = second.make_events(100)
    assert np.array_equal(one, two)


@pytest.mark.parametrize("workers", [2, 5])
def test_a_parallel_build_makes_root_s_quality_foam(workers: int) -> None:
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=400, workers=workers)
    foam.initialize()
    assert foam.build_integral() == pytest.approx(MIX.integral(), rel=0.02)
    points, _weights = foam.make_events(100000)
    assert np.all(points >= 0.0) and np.all(points <= 1.0)
    ordered = np.sort(points[:, 0])
    cdf = MIX.marginal_cdf(0, ordered)
    below = np.arange(0, len(ordered)) / len(ordered)
    above = np.arange(1, len(ordered) + 1) / len(ordered)
    distance = max(np.max(np.abs(cdf - below)), np.max(np.abs(cdf - above)))
    assert distance < 1.95 / np.sqrt(len(ordered))


def test_a_parallel_build_runs_on_processes() -> None:
    # The density must be picklable, and defined at a module's top level so a
    # spawned worker can import it — GaussianMixture is both.
    foam = Foam(MIX, 2, TRandom3(4357), n_cells=200, workers=2, executor="processes")
    foam.initialize()
    assert foam.build_integral() == pytest.approx(MIX.integral(), rel=0.03)
    points, _ = foam.make_events(20000)
    assert np.all(points >= 0.0) and np.all(points <= 1.0)


def test_a_parallel_build_on_a_plain_python_density_runs_on_threads() -> None:
    def scalar_density(points: np.ndarray) -> np.ndarray:
        # one line of Python per point: a density with no vectorised batch
        # arithmetic for the engines to lean on, only pointwise math.exp
        import math

        out = np.empty(len(points))
        for i, (x, y) in enumerate(points):
            out[i] = math.exp(-40.0 * ((x - 0.4) ** 2 + (y - 0.55) ** 2))
        return out

    foam = Foam(scalar_density, 2, TRandom3(4357), n_cells=200, workers=4)
    foam.initialize()
    points, weights = foam.make_events(20000)
    # a coarse foam on a sharp peak emits some overflow events, weight > 1,
    # as ROOT's OptRej = 1 does too — the weighted mean is the unbiased one
    mean_x = float(points[:, 0] @ weights) / float(np.sum(weights))
    mean_y = float(points[:, 1] @ weights) / float(np.sum(weights))
    assert mean_x == pytest.approx(0.4, abs=0.005)
    assert mean_y == pytest.approx(0.55, abs=0.005)


def test_parallel_builds_in_more_dimensions() -> None:
    tall = GaussianMixture([[0.2, 0.8, 0.5], [0.8, 0.2, 0.5]], 0.15)
    foam = Foam(tall, 3, TRandom3(4357), n_cells=400, workers=3)
    foam.initialize()
    assert foam.build_integral() == pytest.approx(tall.integral(), rel=0.02)
