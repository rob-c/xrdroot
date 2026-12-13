"""Confidence limits on a small signal: Feldman-Cousins, Rolke's likelihood and CLs.

The methods are the ``pymaths`` project's (``pymaths.limits``), which knows nothing of ROOT or
of histograms; :mod:`xrdroot.pyroot.limits` puts the names of ``TFeldmanCousins``, ``TRolke``
and ``TLimit`` on them. Each name is assigned here, so a re-export is the engine's own object.
"""

from __future__ import annotations

from pymaths.limits import Channel as Channel
from pymaths.limits import ConfidenceLevel as ConfidenceLevel
from pymaths.limits import FeldmanCousins as FeldmanCousins
from pymaths.limits import Rolke as Rolke
from pymaths.limits import Setup as Setup
from pymaths.limits import observed_statistic as observed_statistic
from pymaths.limits import pseudo_experiments as pseudo_experiments
from pymaths.limits.levels import DISCOVERY_ONE_SIDED as DISCOVERY_ONE_SIDED
from pymaths.limits.levels import DISCOVERY_TWO_SIDED as DISCOVERY_TWO_SIDED
from pymaths.limits.rolke import MODELS as MODELS

__all__ = [
    "Channel",
    "ConfidenceLevel",
    "DISCOVERY_ONE_SIDED",
    "DISCOVERY_TWO_SIDED",
    "FeldmanCousins",
    "MODELS",
    "Rolke",
    "Setup",
    "observed_statistic",
    "pseudo_experiments",
]
