"""GenVector's four-vectors made from what a file holds, and asked by the column."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core.genvector import COLUMNAR_4D, FourVectorColumns, four_vector

#: How a file spells a four-vector of each coordinate system.
SPELLED = "ROOT::Math::LorentzVector<ROOT::Math::{}<double> >"


def test_a_four_vectors_pt_is_the_root_of_its_perp2_as_genvector_works_it_out():
    # GenVector's PxPyPzE4D::Pt() is sqrt(fX*fX + fY*fY); hypot rounds these one way lower.
    x, y = -7.312715117751976, 6.9486747387446535
    vector = ROOT.Math.PxPyPzEVector(x, y, 0.0, 11.0)
    assert vector.Pt().hex() == (10.087610372048793).hex()
    assert vector.Perp2() == x * x + y * y


@pytest.mark.parametrize(("system", "made"), [
    ("PxPyPzE4D", "PxPyPzEVector"), ("PxPyPzM4D", "PxPyPzMVector"),
    ("PtEtaPhiE4D", "PtEtaPhiEVector"), ("PtEtaPhiM4D", "PtEtaPhiMVector"),
])
def test_a_four_vector_read_from_a_file_is_made_in_its_own_coordinates(system, made):
    members = {"fCoordinates.fA": 1.5, "fCoordinates.fB": -2.0, "fCoordinates.fC": 0.25,
               "fCoordinates.fD": 4.0, "fOther": 9.0}
    vector = four_vector(SPELLED.format(system), members)
    assert type(vector).__name__ == made
    assert vector.GetCoordinates() == (1.5, -2.0, 0.25, 4.0)


@pytest.mark.parametrize(("classname", "members"), [
    ("TLorentzVector", {"fCoordinates.fX": 1.0, "fCoordinates.fY": 2.0,
                        "fCoordinates.fZ": 3.0, "fCoordinates.fT": 4.0}),
    (SPELLED.format("Polar4D"), {"fCoordinates.fX": 1.0, "fCoordinates.fY": 2.0,
                                 "fCoordinates.fZ": 3.0, "fCoordinates.fT": 4.0}),
    (SPELLED.format("PxPyPzE4D"), {"fCoordinates.fX": 1.0, "fCoordinates.fY": 2.0}),
])
def test_what_is_not_a_four_vector_of_four_coordinates_is_not_made_one(classname, members):
    assert four_vector(classname, members) is None


def test_a_column_of_four_vectors_answers_each_question_as_each_vector_does_to_the_last_bit():
    rng = np.random.default_rng(7)
    columns = tuple(np.concatenate([rng.normal(0.0, 3.0, 500), [0.0, -0.0, 1e-300, 1e300]])
                    for _ in range(4))
    vectors = [ROOT.Math.PxPyPzEVector(*row) for row in zip(*columns, strict=True)]
    asked = FourVectorColumns(columns)
    for name in COLUMNAR_4D:
        each = np.array([getattr(vector, name)() for vector in vectors])
        with np.errstate(over="ignore"):  # 1e300 squared is infinite, in C as in NumPy
            assert getattr(asked, name)().tobytes() == each.tobytes(), name


def test_a_column_of_four_vectors_is_not_asked_what_no_column_answers():
    asked = FourVectorColumns((np.zeros(2), np.zeros(2), np.zeros(2), np.ones(2)))
    with pytest.raises(AttributeError, match="not asked 'M' all at once"):
        asked.M()
