"""An encoding and a column's id are told apart, as ROOT's overloads tell them apart.

``RNTupleInspector::GetPageSizeDistribution`` has one overload taking a column's id and one
taking a column type, and C++ chooses between them by the *static type* of its argument: a
file of six columns makes ``7`` either the id the first must refuse or the encoding
``kReal64``, which the second answers with an empty histogram. Python has the one integer
for both, so the enumeration's members carry a type of their own.
"""

from __future__ import annotations

from xrdroot.pyroot.ntuple.model import ENTupleColumnType, _ColumnType


def test_an_enumerators_value_is_an_integer_that_names_what_it_is():
    assert isinstance(ENTupleColumnType.kReal64, _ColumnType)
    assert ENTupleColumnType.kReal64 == 7
    assert int(ENTupleColumnType.kReal64) == 7
    assert repr(ENTupleColumnType.kReal64) == "7"


def test_a_plain_number_is_a_column_id_and_not_an_encoding():
    assert not isinstance(7, _ColumnType)
    assert not isinstance(ENTupleColumnType.__name__, _ColumnType)
