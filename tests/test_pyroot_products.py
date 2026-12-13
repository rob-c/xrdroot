"""Products of matrices and vectors, added up in the order ROOT's loops add them."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.cppstd.contraction import CONTRACTS, fmuladd
from xrdroot.pyroot import products

#: ROOT 6.40.04's answers on darwin arm64 to ``test_the_products_are_those_root_makes``.
REFERENCE = Path(__file__).parent / "data" / "linalg_products.txt"


def _sum(a: list[float], b: list[float]) -> float:
    total = 0.0
    for one, other in zip(a, b, strict=True):
        total = fmuladd(one, other, total)
    return total


def test_every_element_is_summed_from_the_first_term_to_the_last() -> None:
    rng = np.random.default_rng(4)
    a, b, v = rng.normal(size=(4, 6)), rng.normal(size=(6, 3)), rng.normal(size=6)
    whole = products.multiplied(a, b)
    assert whole.tolist() == [[_sum(row, col) for col in b.T.tolist()] for row in a.tolist()]
    assert products.multiplied(a, v).tolist() == [_sum(row, v.tolist()) for row in a.tolist()]
    assert products.multiplied(v, b).tolist() == [_sum(v.tolist(), col) for col in b.T.tolist()]
    assert products.multiplied(v, v) == _sum(v.tolist(), v.tolist())


def test_a_large_product_is_left_to_blas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(products, "IN_ORDER", 10)
    a = np.arange(9.0).reshape(3, 3)
    assert np.array_equal(products.multiplied(a, a), a @ a)


def test_shapes_that_do_not_fit_are_refused_by_numpy() -> None:
    with pytest.raises(ValueError, match="mismatch"):
        products.multiplied(np.zeros((2, 3)), np.zeros((2, 3)))
    with pytest.raises(ValueError, match="mismatch"):
        products.multiplied(np.zeros(2), np.zeros(3))


#: ROOT 6.40.04's answers on darwin arm64 to ``test_long_sums_are_taken_in_eights_as_roots_are``.
LONG = [
    -1.4540350137066098,
    7.795086307419226,
    -1.4540350137066091,
    0.3662411796858531,
    -1.8564651228287892,
    -12.051437380548494,
    10.94641116964014,
    -9.622292464745602,
    -934.8815731445161,
    -845.9077572287856,
    812.8144666353755,
    8.181460748997871,
    5.738294383033236,
    -7.978751643753408,
]


def _element(x: int, y: int) -> float:
    """A number that is not a round one, as the macro made it that ROOT's answers are of."""
    return math.sin(fmuladd(0.7 * y, y, fmuladd(3.0, x, 1.0)))


def _answers() -> list[float]:
    a = ROOT.TMatrixD(3, 4, [_element(i, j) for i in range(3) for j in range(4)])
    s = ROOT.TMatrixDSym(4, [_element(min(i, j), max(i, j)) for i in range(4) for j in range(4)])
    v = ROOT.TVectorD(4, [_element(i, i) for i in range(4)])
    turned = ROOT.TMatrixDSym(s)
    turned.Similarity(a)
    back = ROOT.TMatrixDSym(turned)
    back.SimilarityT(a)
    return [s.Similarity(v), v.Norm2Sqr(), a.E2Norm(), v * (s * v), *turned.values.ravel(),
            *back.values.ravel(), *np.asarray(a * v)]  # fmt: skip


def test_the_products_are_those_root_makes() -> None:
    expected = [float(line) for line in REFERENCE.read_text().split()]
    # Elsewhere than on a processor that fuses, as the one ROOT's answers came from does, each
    # term may round the other way: some units in the last place of sums of a few numbers.
    tolerance = 0.0 if CONTRACTS else 1e-13
    assert _answers() == pytest.approx(expected, rel=tolerance, abs=tolerance)


def test_long_sums_are_taken_in_eights_as_roots_are() -> None:
    """Seventeen terms: where two rows are multiplied ROOT's compiler takes eight at a time and
    fuses the last one only, and where a row meets a column it fuses them all."""
    a = ROOT.TMatrixD(19, 17, [_element(i, j) for i in range(19) for j in range(17)])
    every = [_element(min(i, j), max(i, j)) for i in range(17) for j in range(17)]
    s, v = ROOT.TMatrixDSym(17, every), ROOT.TVectorD(17, [_element(i, i) for i in range(17)])
    turned, along = ROOT.TMatrixDSym(s), ROOT.TVectorD(v)
    turned.Similarity(a)
    back = ROOT.TMatrixDSym(turned)
    back.SimilarityT(a)
    along *= s
    square = ROOT.TMatrixDSym(ROOT.TMatrixDSym.kAtA, a)
    found = [s.Similarity(v), v.Norm2Sqr(), v * (s * v), (s * v)(3), along(16),
             *turned.values[0, :3], *back.values[0, :3], *square.values[0, :3]]  # fmt: skip
    tolerance = 0.0 if CONTRACTS else 1e-11
    assert found == pytest.approx(LONG, rel=tolerance, abs=tolerance)


def test_floats_are_multiplied_as_floats() -> None:
    made = products.multiplied(np.full((2, 2), 0.1, dtype=np.float32), np.ones(2))
    assert made.tolist() == [0.20000000298023224] * 2


def test_a_similarity_takes_its_bounds_from_the_matrix_it_is_by() -> None:
    by = ROOT.TMatrixD(1, 2, 1, 2, [1.0, 2.0, 0.0, 1.0])
    made = ROOT.TMatrixDSym(2, [2.0, 1.0, 1.0, 3.0])
    assert made.Similarity(by) is made
    assert ROOT.TMatrixD().E2Norm() == 0.0
    assert (made.GetRowLwb(), made(1, 1), made(1, 2), made(2, 1)) == (1, 18.0, 7.0, 7.0)
