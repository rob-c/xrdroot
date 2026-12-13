"""FOAM, the cellular sampler behind ROOT's ``TFoam``, from the standalone ``pyfoam`` project.

The engine is S. Jadach's FOAM as ROOT ships it, choice for choice: the same cells from the
same draws, the same events, the same reports. It knows nothing of this library, so it reads
a random generator through one method, ``rndm(n)`` - which is what every generator of
:mod:`xrdroot.random` answers - and prints through ``sys.stdout``, which is where a
translated macro's ``cout`` writes too.

Each name is read off the engine and assigned here, so a re-export is exact - the class a
caller here has is the class the engine has - and a type checker sees a definition rather
than an unchecked import.
"""

from __future__ import annotations

from pyfoam import Foam as Foam
from pyfoam import TFoam as TFoam
from pyfoam import TFoamIntegrand as TFoamIntegrand
from pyfoam.cells import Cell as Cell
from pyfoam.monitor import WeightMonitor as WeightMonitor
from pyfoam.tally import Tally as Tally

__all__ = ["Cell", "Foam", "Tally", "TFoam", "TFoamIntegrand", "WeightMonitor"]
