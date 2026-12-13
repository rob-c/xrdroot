"""``TGeoUnit``: the constants ROOT works a material's lengths out with, in its own units.

Centimetres, seconds, GeV and the positron's charge are one. Each constant is made from the
others by the arithmetic of ``TGeoSystemOfUnits.h`` and ``TGeoPhysicalConstants.h``, step for
step, as the last figure of a product depends on the order it was taken in.
"""

from __future__ import annotations

import math

__all__ = ["ALPHA_RCL2", "AMU", "AVOGADRO", "FINE_STRUCTURE", "GRAM_PER_CM2"]

_METRE = 1000.0 * 0.1
_MEV = 1.0e-3
_E_SI = 1.602176487e-19
_JOULE = 1.0e-6 * _MEV / _E_SI
_VOLT = 1.0e-6 * _MEV
_AMPERE = 1.0 / _E_SI
#: A gram over a square centimetre: what an interaction length is quoted in.
GRAM_PER_CM2 = 1.0e-3 * (_JOULE / (_METRE * _METRE))

AVOGADRO = 6.02214179e23
_C = 2.99792458e8 * _METRE
_HBARC = 6.62607015e-34 * _JOULE / (2 * math.pi) * _C
#: The atomic mass unit.
AMU = 931.494028 * _MEV / (_C * _C)
_MU0 = 4 * math.pi * 1.0e-7 * (_VOLT / _AMPERE) / _METRE
_COUPLING = 1.0 / (4 * math.pi * (1.0 / (_C * _C * _MU0)))
FINE_STRUCTURE = _COUPLING / _HBARC
_ELECTRON_RADIUS = _COUPLING / (0.510998910 * _MEV)
#: The fine structure constant by the classical electron radius squared.
ALPHA_RCL2 = FINE_STRUCTURE * _ELECTRON_RADIUS * _ELECTRON_RADIUS
