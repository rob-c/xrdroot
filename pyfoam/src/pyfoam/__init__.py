"""PyFoam: CERN-ROOT's FOAM sampler as a standalone, parallel Python package.

PyFoam is TFoam — the adaptive, self-organising, fully automatic
multi-dimensional general-purpose Monte Carlo event generator of
S. Jadach (Comput. Phys. Commun. 152 (2003) 55), the one behind ROOT's
``TFoam``, RooFit's default ``RooFoamGenerator`` and TMVA's ``PDEFoam`` —
with three things ROOT's does not have: it is a pure-Python, NumPy-backed
package that runs anywhere without ROOT, its event generation is
vectorised, and its build can use every core of the machine.

The foam build is ROOT's own, choice for choice: the same defaults
(``nCells`` 1000, ``nSampl`` 200, ``nBin`` 8, ``EvPerBin`` 25, ``OptDrive``
2, ``OptRej`` 1, ``MaxWtRej`` 1.1), the same driving weights, the same cut
search (``Carver`` and ``Varedu``), the same rejection.  In the exact mode
(``workers=0``, one event at a time) it is ROOT's foam to the last bit: the
same draws from the same ``TRandom3`` in the same order, the same
comparisons, the same floating-point expressions in the same order, so the
cells are ROOT's cells and the events ROOT's events.

:class:`Foam` is the Python engine over the unit hypercube;
:class:`~pyfoam.compat.TFoam` is ROOT's own class under the same names
(``SetkDim``, ``SetRho``, ``SetPseRan``, ``Initialize``, ``MakeEvent``,
``GetMCvect``, ``GetMCwt`` …) for code written against ROOT.
:class:`~pyfoam.random.TRandom3` is ROOT's Mersenne Twister, standalone.
"""

from .cells import Cell
from .compat import TFoam, TFoamIntegrand
from .densities import GaussianMixture
from .engine import Foam
from .random import TRandom3

#: The version of this package.
__version__ = "1.0.0"

__all__ = [
    "Cell",
    "Foam",
    "GaussianMixture",
    "TFoam",
    "TFoamIntegrand",
    "TRandom3",
    "__version__",
]
