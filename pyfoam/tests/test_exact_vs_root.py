"""PyFoam's exact mode against real ROOT's TFoam, run through the ROOT oracle.

Where the ROOT 6.40.04 oracle is installed, these tests build the very same
foam in ROOT's own C++ — a ``TFoam`` with a ``TFoamIntegrand`` — and in
PyFoam, from the same ``TRandom3`` seed, and require the same events to the
last bit: every coordinate, every weight, and the primary integral.

The density is a product of coordinates only, so that C++ and NumPy evaluate
it to the same bits: no transcendental function, and nothing a compiler
could contract into a fused multiply-add. The foam arithmetic around it is
ROOT's own either way, and it is that arithmetic the events test.

The oracle lives where the project's instructions put it,
``~/.local/root-oracle``; elsewhere these tests skip.
"""

import os
import subprocess
import tempfile

import numpy as np
import pytest

from pyfoam import Foam, TRandom3

#: Where the project keeps the ROOT 6.40.04 oracle.
ORACLE = os.path.expanduser("~/.local/root-oracle/bin/root")

#: The macro that builds the foam in real ROOT, next to this file.
MACRO = os.path.join(os.path.dirname(__file__), "root_macro", "buildfoam.C")

pytestmark = pytest.mark.skipif(
    not os.path.exists(ORACLE), reason="the ROOT oracle is not installed here"
)


def _root_events(seed: int) -> tuple[float, list[tuple[float, float, float]]]:
    """What real ROOT's TFoam printed: the primary, and 100 events with weights."""
    with tempfile.TemporaryDirectory() as work:
        out = os.path.join(work, "events.txt")
        subprocess.run(
            [ORACLE, "-b", "-q", f'{MACRO}("{out}", {seed})'],
            check=True, cwd=work, capture_output=True, timeout=120,
        )
        lines = open(out).read().splitlines()
    prime = float(lines[0].split()[1])
    events = [tuple(float(v) for v in line.split()[1:]) for line in lines[1:-1]]
    return prime, events


@pytest.mark.parametrize("seed", [4357, 2024])
def test_exact_mode_is_real_root_s_foam_event_for_event(seed: int) -> None:
    prime, root_events = _root_events(seed)

    def density(points: np.ndarray) -> np.ndarray:
        # the macro's integrand, in the same multiplication order
        return points[:, 0] * points[:, 0] * points[:, 1]

    foam = Foam(density, 2, TRandom3(seed), n_cells=200, n_sampl=200, n_bin=8,
                ev_per_bin=25, opt_drive=2, opt_rej=1, max_wt_rej=1.1)
    foam.initialize()
    assert foam.get_primary() == prime
    for expected in root_events:
        foam.make_event()
        vector, weight = foam.mc_vect, foam.mc_wt
        assert (vector[0], vector[1], weight) == expected
