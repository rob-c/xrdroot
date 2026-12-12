"""``TParticle``, ``TDatabasePDG`` and their kin, ``TGenPhaseSpace`` and ``TPythia8``.

A ``TParticle`` is one particle of an event - its four-momentum, its production vertex,
the indices of its mothers and daughters - and a ``TParticlePDG`` is what that particle
*is*: the mass, width, charge and name the PDG gives its code.
``TDatabasePDG.Instance()`` is the one table of those, read once from the
``pdg_table.tsv`` beside :mod:`.database` - ROOT 6.40.04's own ``etc/pdg_table.txt``
turned into this package's format - so what a pion weighs is answered without ROOT
installed. :mod:`.particle` is the particle itself, with ROOT's description of how it
streams, :mod:`.phasespace` is GENBOD, and :mod:`.generator` is Pythia 8.
"""

from __future__ import annotations

from .database import TDatabasePDG, TDecayChannel, TParticlePDG
from .generator import TGenerator, TPythia8
from .particle import TParticle
from .phasespace import TGenPhaseSpace

__all__ = [
    "TDecayChannel",
    "TParticlePDG",
    "TDatabasePDG",
    "TParticle",
    "TGenPhaseSpace",
    "TGenerator",
    "TPythia8",
]
