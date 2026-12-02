"""The demo file: a peak on a falling background, so that the first picture needs no data of
one's own.

A newcomer has nothing to open, and a tutorial that starts with a download starts with a
failure mode. This writes the file with xrdroot's own writer, in a second, out of a fixed seed
so that everyone's first picture is the same picture: a mass peak at 5 on a background that
falls away, a transverse momentum that is harder inside the peak than outside it, a
pseudorapidity spread either side of zero, and a jet multiplicity.

The numbers are chosen to make the first lesson visible rather than to be physics. Cutting on
``pt`` keeps a quarter of the entries and nearly half of the peak, so a drag over the peak
followed by *Cut to this range* visibly cleans it - which is what the workbench is for.
"""

from __future__ import annotations

import pathlib
from typing import Any

import numpy as np

from ...writer import create

#: What the demo file is called, and the tree inside it: the name a status bar shows first.
DEMO_FILE = "demo.root"
DEMO_TREE = "events"

#: How many entries the demo tree holds: enough to fill a histogram of a few hundred bins and
#: few enough that every gesture answers at once.
DEMO_ENTRIES = 20_000

#: How many of them are the peak, the rest being the background it sits on.
DEMO_PEAK = 3_000

#: Where the peak is and how wide: a mass peak of a resonance, in the shape a reader expects.
PEAK_MEAN = 5.0
PEAK_SIGMA = 0.25

#: The background's floor and its falling scale: it starts at one and dies away by about 2.5.
BACKGROUND_FLOOR = 1.0
BACKGROUND_SCALE = 2.5

#: The seed the file is written from, so that every newcomer's first picture is the same one.
DEMO_SEED = 2026

#: The transverse momentum's scale, inside the peak and outside it: the peak is the hard
#: scattering, so its entries are the ones a ``pt`` cut keeps.
PEAK_PT = 25.0
BACKGROUND_PT = 10.0

#: The pseudorapidity's width, and the mean number of jets per entry.
ETA_SIGMA = 1.5
JETS_MEAN = 2.0


def write_demo(folder: Any) -> str:
    """Write the demo file into ``folder`` and return its path - the welcome page's one click."""
    where = pathlib.Path(str(folder))
    where.mkdir(parents=True, exist_ok=True)
    path = where / DEMO_FILE
    with create(str(path)) as held:
        held[DEMO_TREE] = _columns()
    return str(path)


def _columns() -> dict[str, np.ndarray[Any, Any]]:
    """The demo tree's four columns, drawn from one seeded generator and shuffled together.

    The peak's entries are the first :data:`DEMO_PEAK` drawn and then shuffled into the rest,
    so that a page of the tree shows no order at all: an entry's position says nothing about
    whether it is signal, which is what makes cutting on another branch worth watching.
    """
    rng = np.random.default_rng(DEMO_SEED)
    background = DEMO_ENTRIES - DEMO_PEAK
    mass = np.concatenate([
        rng.normal(PEAK_MEAN, PEAK_SIGMA, DEMO_PEAK),
        BACKGROUND_FLOOR + rng.exponential(BACKGROUND_SCALE, background),
    ])
    hard = np.concatenate([
        rng.exponential(PEAK_PT, DEMO_PEAK),
        rng.exponential(BACKGROUND_PT, background),
    ])
    order = rng.permutation(DEMO_ENTRIES)
    return {
        "m": mass[order],
        "pt": hard[order],
        "eta": rng.normal(0.0, ETA_SIGMA, DEMO_ENTRIES),
        "nj": rng.poisson(JETS_MEAN, DEMO_ENTRIES).astype(np.int32),
    }
