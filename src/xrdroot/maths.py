"""The project's maths, under a British name: ``xrdroot.maths``.

ROOT spells its maths namespace ``ROOT::Math``, and this package follows ROOT wherever a name
has to be ROOT's - ``xrdroot.pyroot`` exposes ``ROOT.Math`` for exactly that reason. This module
is the other direction: the arithmetic itself, gathered under the word this project uses for it,
so that code of its own - and code of a user's - can write ``from xrdroot import maths`` and
mean the densities, the special functions and the geometry, without reaching into the ROOT-
compatible wrapper.

``xrdroot.math`` imports the same names for callers who write the American spelling, and the
two are the same objects: `maths.landau_pdf is math.landau_pdf`.
"""

from __future__ import annotations

from . import mathcore as _mathcore
from . import mathscore as _mathscore
from . import mathsmore as _mathmore
from . import mathsmore as _mathsmore
from .delaunay import Delaunay
from .function import rootmath as _rootmath
from .function.rootmath import *  # noqa: F403 - the free functions ROOT::Math declares
from .function.rootmath import __all__ as _scalars
from .random import libm

#: The two layers ROOT splits its maths into, under this project's spelling and ROOT's. The
#: pairs are the same functions reached through two modules, not two copies of them.
MathsCore = _mathscore
MathsMore = _mathsmore
MathCore = _mathcore
MathMore = _mathmore

__all__ = [*_scalars, "Delaunay", "libm", "rootmath",
           "MathsCore", "MathsMore", "MathCore", "MathMore"]  # fmt: skip

#: The ROOT-compatible module itself, for anything this gather does not name.
rootmath = _rootmath
