"""The peak models the workbench offers, in plain words first and ROOT's spelling second.

A newcomer chooses "Gaussian + exponential"; the macro says ``gaus(0)+expo(3)``. Only the
numbered spellings are offered for a sum: ROOT's unnumbered ``gaus+expo`` gives both terms the
same p0..p2, so it is three parameters and not a peak on a background at all.
"""

from __future__ import annotations

#: ``(what the menu says, ROOT's formula)``, in the order the menu lists them.
MODELS: tuple[tuple[str, str], ...] = (
    ("Gaussian", "gaus"),
    ("Gaussian + straight line", "gaus(0)+pol1(3)"),
    ("Gaussian + quadratic", "gaus(0)+pol2(3)"),
    ("Gaussian + exponential", "gaus(0)+expo(3)"),
    ("Crystal Ball", "crystalball"),
    ("Landau", "landau"),
)

#: The background shapes a side-band study offers, the same way round.
BACKGROUNDS: tuple[tuple[str, str], ...] = (
    ("Exponential", "expo"),
    ("Straight line", "pol1"),
    ("Quadratic", "pol2"),
)
