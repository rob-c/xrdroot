"""The two sums a ``gaus`` fill is built from, fused where the oracle's own compiler fuses them.

``TH1::FillRandom`` does not draw from the function: it integrates it over every bin of the
histogram's axis, and places each ``Rndm()`` on the straight line across the bin it lands in.
Both halves of that are sums a C++ compiler contracts - the edge ``fXmin + (bin-1)*width``
inside ``TAxis::GetBinLowEdge``, and every Horner step of Cephes's ``erf``/``erfc``, which is
what ``ROOT::Math::gaussian_cdf`` is made of - so on a machine whose clang fuses them, ROOT's
edges and ROOT's error function are one rounding apart from the plain sums.

The numbers below are the oracle's, measured on ROOT 6.40.04 on an arm64 Mac: one ``TH1F``
over ``(-3, 3)`` in a thousand bins with ``gRandom`` at seed 1, fifty thousand draws from
``gaus``, which hold ``fTsumw`` 50000, ``fTsumwx/fTsumw`` 4.693837001438147e-05 and
``GetStdDev`` 0.9852804585928453. The plain sums leave 4.6938370013999702e-05, which is a
compressed record's last bytes - the difference a written ``TH1F`` key shows beside ROOT's.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot import Histogram, TRandom3
from xrdroot.cppstd import contraction
from xrdroot.fillrandom import bin_edges
from xrdroot.function import analytic

#: ``fTsumwx/fTsumw`` of the oracle's fifty thousand ``gaus`` draws at seed 1, and its ``std``.
ORACLE_MEAN = 4.693837001438147e-05
ORACLE_STD = 0.9852804585928453
#: ``ROOT::Math::erf(0.7)``, as the oracle answers it and as the plain sums would not.
ORACLE_ERF = 0.67780119383741844

#: The reason a value only a fusing machine's ROOT reaches is not pinned on another.
FUSES = pytest.mark.skipif(
    not contraction.CONTRACTS,
    reason="these are a fusing machine's sums: ROOT rounds them apart where clang does not fuse",
)


def _plain(a, b, c):
    """A multiply and an add rounded separately, which is what a machine that does not fuse has."""
    return a * b + c


def _filled():
    """One ``TH1F`` over ``(-3, 3)`` with fifty thousand ``gaus`` draws at ROOT's seed 1."""
    h = Histogram.book("h", (1000, -3.0, 3.0))
    h.fill_random("gaus", 50000, rng=TRandom3(1))
    return h


def _horner(x, coefficients, step):
    """Cephes's polynomial at ``x``, each ``total*x + coefficient`` added by ``step``."""
    total = coefficients[0]
    for coefficient in coefficients[1:]:
        total = step(total, x, coefficient)
    return total


def _erf(x, step):
    """Cephes's ``erf`` inside one width of its argument, the Horner steps added by ``step``.

    The numerator is ``polevl``, the highest coefficient first; the denominator is ``p1evl``,
    whose leading coefficient is the one it does not write down.
    """
    z = x * x
    denominator = z + analytic.ERF_U[0]
    for coefficient in analytic.ERF_U[1:]:
        denominator = step(denominator, z, coefficient)
    return x * _horner(z, analytic.ERF_T, step) / denominator


@FUSES
def test_an_even_axis_gives_each_edge_as_the_sum_a_compiler_fuses():
    """``fXmin + (bin-1)*width`` with one rounding: the edge ROOT takes its integral over."""
    axis = Histogram.book("h", (1000, -3.0, 3.0)).axes[0]
    bins = np.array([1, 2, 443, 445, 999])
    low, up, width = bin_edges(axis, bins)
    assert low.tolist() == contraction.fma(bins - 1, width, axis.low).tolist()
    assert up.tolist() == contraction.fma(bins, width, axis.low).tolist()
    # Fused or not, the two roundings part company: the edge of bin 443 is one such place.
    assert low[2] != axis.low + (int(bins[2]) - 1) * float(width[0])


def test_a_machine_that_does_not_fuse_rounds_each_edge_s_product_and_sum_apart(monkeypatch):
    """Nothing fuses: each edge is the product rounded, then the sum rounded, as on x86_64."""
    monkeypatch.setattr("xrdroot.fillrandom.fmuladd", _plain)
    axis = Histogram.book("h", (1000, -3.0, 3.0)).axes[0]
    bins = np.array([1, 2, 443, 445, 999])
    low, up, width = bin_edges(axis, bins)
    assert low.tolist() == _plain(bins - 1, width, axis.low).tolist()
    assert up.tolist() == _plain(bins, width, axis.low).tolist()
    assert low.tolist() != contraction.fma(bins - 1, width, axis.low).tolist()


@FUSES
def test_the_error_function_s_horner_steps_are_the_fused_ones():
    """Cephes's ``erf`` is a Horner sum, and ROOT's build contracts every step of it."""
    assert analytic.erf(0.7) == _erf(0.7, contraction.fma)
    assert analytic.erf(0.7) != _erf(0.7, _plain)


def test_a_machine_that_does_not_fuse_rounds_each_horner_step_separately(monkeypatch):
    """Nothing fuses: ``erf`` is the plain Horner sum of the same coefficients."""
    monkeypatch.setattr("xrdroot.function.analytic.fmuladd", _plain)
    assert analytic.erf(0.7) == _erf(0.7, _plain)


@FUSES
def test_the_sums_fifty_thousand_gaussian_draws_leave_are_the_oracle_s_own():
    """The oracle prints these three numbers for this fill, and the fused sums reach them."""
    h = _filled()
    assert h.entries == 50000.0
    assert h.mean() == ORACLE_MEAN
    assert h.std() == ORACLE_STD


@FUSES
def test_the_error_function_is_the_oracle_s_value():
    """``ROOT::Math::erf`` at one argument, as the oracle printed it, to the last bit."""
    assert analytic.erf(0.7) == ORACLE_ERF


def test_a_fill_puts_every_draw_in_the_same_bin_either_way(monkeypatch):
    """The contraction moves the running sums in their last bits, and no entry between bins."""
    fused = _filled()
    monkeypatch.setattr("xrdroot.fillrandom.fmuladd", _plain)
    monkeypatch.setattr("xrdroot.function.analytic.fmuladd", _plain)
    plain = _filled()
    assert fused.values().tolist() == plain.values().tolist()
    assert fused.std() == pytest.approx(plain.std(), rel=1e-12)
    assert (fused.mean() != plain.mean()) is contraction.CONTRACTS
