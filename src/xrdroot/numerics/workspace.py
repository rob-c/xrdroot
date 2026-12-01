"""GSL's integration workspace: :mod:`pyquaf.workspace`.

``gsl_integration_workspace`` with its helpers - ``update``, ``qpsrt``,
``increase_nrmax``, ``large_interval`` - as QUADPACK keeps them: the list of
intervals, each's estimate, error and bisection level, and ``order``, the
indices by decreasing error that the next bisection is picked from.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.workspace import (  # noqa: F401 - every name the engine module has
    Workspace,
)
from pyquaf.workspace import __all__ as _names

__all__ = list(_names)
