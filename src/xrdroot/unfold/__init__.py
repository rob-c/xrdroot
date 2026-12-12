"""Unfolding: the truth behind a measurement, given how the detector smears it.

A measured histogram is the true one seen through a response matrix, with noise on top, and
undoing the matrix amplifies the noise. Each method here holds the answer back in its own way:

- :mod:`.solution` - least squares with a penalty on the truth's size, slope or curvature, whose
  strength :mod:`.scan` chooses, and whose other errors :mod:`.systematics` follows through;
- :mod:`.measurement` - a response matrix and its data, unfolded that way as often as asked;
- :mod:`.svd` - singular values, the small ones damped;
- :mod:`.iterative` - expectation maximisation, stopped early.

:mod:`.binning` lays distributions of several variables end to end in the one vector they all
work on. Everything is arrays in and arrays out; what is ROOT's - ``TUnfold``, ``TUnfoldSys``,
``TUnfoldDensity``, ``TUnfoldBinning``, ``TUnfoldIterativeEM`` and ``TSVDUnfold``, with their
histograms - is :mod:`xrdroot.pyroot.unfold`.
"""

from __future__ import annotations

from .binning import Axis, Scheme
from .inversion import Inverse, invert
from .iterative import Iteration
from .measurement import Measurement
from .response import Conditions, Response
from .scan import scan_lcurve, scan_sure, scan_tau
from .solution import Problem, Solution
from .svd import SvdProblem, SvdResult
from .systematics import Background, MatrixErrors

__all__ = [
    "Axis",
    "Background",
    "Conditions",
    "Inverse",
    "Iteration",
    "MatrixErrors",
    "Measurement",
    "Problem",
    "Response",
    "Scheme",
    "Solution",
    "SvdProblem",
    "SvdResult",
    "invert",
    "scan_lcurve",
    "scan_sure",
    "scan_tau",
]
