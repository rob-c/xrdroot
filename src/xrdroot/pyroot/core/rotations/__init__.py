"""GenVector's rotations, boosts, motions and planes: ``ROOT::Math``'s classes that move a vector.

Each class holds the numbers ROOT's does and is multiplied, inverted, converted and printed by
ROOT's formulas, which are :mod:`pymaths.rotations`; what is here is the classes, and the
overloads by which they are given their numbers and hand them out.
"""

from __future__ import annotations

from .boosts import *  # noqa: F403
from .boosts import __all__ as _boosts
from .motions import *  # noqa: F403
from .motions import __all__ as _motions
from .oddments import *  # noqa: F403
from .oddments import __all__ as _oddments
from .turns import *  # noqa: F403
from .turns import __all__ as _turns

__all__ = [name for name in (*_boosts, *_motions, *_oddments, *_turns) if name != "throw"]
