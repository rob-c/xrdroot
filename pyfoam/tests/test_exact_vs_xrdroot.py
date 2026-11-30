"""PyFoam's exact mode against xrdroot's foam, which the ROOT oracle has validated.

xrdroot's ``roofit.generation.foam.Foam`` is ``TFoam.cxx`` line for line and
is checked against real ROOT's outputs (it is what regenerates RooFit's
foam-driven tutorials identically). If PyFoam's exact mode builds the same
cells and makes the same events from the same seed — bit for bit, not
approximately — then PyFoam is consistent with CERN-ROOT's foam in the
strongest sense there is. These tests run only where xrdroot is importable.
"""

import numpy as np
import pytest

pyroot = pytest.importorskip("xrdroot.roofit.generation.foam")
xrdroot_random = pytest.importorskip("xrdroot.random")

from pyfoam import Foam as PyFoamEngine  # noqa: E402
from pyfoam import TRandom3 as PyRandom  # noqa: E402

#: The density both engines evaluate: the same numbers, so the same foams.
from pyfoam.densities import GaussianMixture  # noqa: E402

MIX = GaussianMixture([[0.3, 0.4], [0.7, 0.6]], [0.08, 0.12])


def _compare(pyfoam, xrd, events: int) -> None:
    assert len(pyfoam.cells) == len(xrd.cells)
    for mine, theirs in zip(pyfoam.cells, xrd.cells, strict=True):
        assert mine.serial == theirs.serial
        assert mine.active == theirs.active
        assert mine.best == theirs.best
        assert mine.xdiv == theirs.xdiv
        assert mine.intg == theirs.intg
        assert mine.driv == theirs.driv
        assert mine.prim == theirs.prim
        assert np.array_equal(mine.posi, theirs.posi)
        assert np.array_equal(mine.size, theirs.size)
        assert mine.volume == theirs.volume
    for _ in range(events):
        mine = pyfoam.make_event()
        theirs = xrd.make_event()
        assert np.array_equal(mine, theirs)
        assert pyfoam.mc_wt == xrd.mc_wt


@pytest.mark.parametrize("seed", [4357, 12345])
def test_exact_mode_is_xrdroot_s_foam_cell_for_cell(seed: int) -> None:
    mine = PyFoamEngine(MIX, 2, PyRandom(seed), n_cells=300, opt_drive=2)
    mine.initialize()
    theirs = pyroot.Foam(MIX, 2, xrdroot_random.TRandom3(seed), n_cells=300, opt_drive=2)
    theirs.initialize()
    _compare(mine, theirs, events=200)


def test_exact_mode_matches_with_the_variance_driver_too() -> None:
    mine = PyFoamEngine(MIX, 2, PyRandom(777), n_cells=200, opt_drive=1, n_sampl=64, n_bin=5)
    mine.initialize()
    theirs = pyroot.Foam(MIX, 2, xrdroot_random.TRandom3(777), n_cells=200, opt_drive=1,
                         n_sampl=64, n_bin=5)
    theirs.initialize()
    _compare(mine, theirs, events=100)


def test_pyfoam_s_trandom3_is_xrdroot_s_trandom3() -> None:
    assert np.array_equal(PyRandom(4357).rndm(2000), xrdroot_random.TRandom3(4357).rndm(2000))


def test_a_foam_built_on_xrdroot_s_generator_is_still_the_same_foam() -> None:
    shared = xrdroot_random.TRandom3(999)
    mine = PyFoamEngine(MIX, 2, shared, n_cells=200)
    mine.initialize()
    theirs = pyroot.Foam(MIX, 2, xrdroot_random.TRandom3(999), n_cells=200)
    theirs.initialize()
    _compare(mine, theirs, events=50)
