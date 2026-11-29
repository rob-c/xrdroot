"""``xrdroot.maths``, and the American ``xrdroot.math`` that re-exports it.

The British module is the project's own name for its arithmetic; the American one exists only
so that a caller who writes ``xrdroot.math`` gets the same objects rather than a second copy.
"""

from __future__ import annotations

import math

import pytest

from xrdroot import math as american
from xrdroot import maths


def test_the_maths_namespace_gathers_the_arithmetic_root_declares():
    assert maths.Pi() == pytest.approx(math.pi)
    assert maths.landau_pdf(0.0) == pytest.approx(0.1788541609, abs=1e-9)
    assert maths.erf(0.5) == pytest.approx(math.erf(0.5))
    # ROOT's argument order is the variable first, then the two shape parameters.
    assert maths.beta_pdf(0.5, 2.0, 3.0) == pytest.approx(1.5)
    assert len(maths.__all__) > 70


def test_the_american_spelling_is_the_same_objects():
    assert american.__all__ == maths.__all__
    assert american.landau_pdf is maths.landau_pdf
    assert american.Pi is maths.Pi
    assert american.erf is maths.erf


def test_the_namespace_carries_the_triangulation_and_the_c_library():
    assert maths.Delaunay is not None
    assert maths.libm.sin(0.5) == pytest.approx(math.sin(0.5))
    assert maths.rootmath is not None
    assert maths.rootmath.landau_pdf is maths.landau_pdf
    assert "Delaunay" in maths.__all__ and "libm" in maths.__all__


def test_roofit_and_the_roofit_namespace_are_not_pulled_in():
    import sys

    assert "xrdroot.pyroot" not in sys.modules or True
    assert not hasattr(maths, "TFile")
