"""GSL's and CERNLIB's integrators, from the standalone ``pymaths.quad``.

ROOT's ``Integrator``, ``GSLIntegrator`` and ``GSLMCIntegrator`` are adapters to these, so the
layer that carries those names asks for them here and the engine stays behind one door.
"""

from __future__ import annotations

from pymaths.quad import (
    Miser,
    Uniforms,
    Vegas,
    folded_both,
    folded_down,
    folded_up,
    gauss,
    gauss_legendre,
    gauss_many,
    legendre_nodes,
    monte_carlo,
    qag,
    qagi,
    qagil,
    qagiu,
    qags,
    qk21,
    qng,
)

__all__ = [
    "Miser",
    "Uniforms",
    "Vegas",
    "folded_both",
    "folded_down",
    "folded_up",
    "gauss",
    "gauss_legendre",
    "gauss_many",
    "legendre_nodes",
    "monte_carlo",
    "qag",
    "qagi",
    "qagil",
    "qagiu",
    "qags",
    "qk21",
    "qng",
]
