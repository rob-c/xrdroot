"""``ROOT::RRealField<T>``: ROOT 7's name for the field of one real number.

``ntuple_exporter``'s ``ExportUncompresLowPrecisionFloats`` casts a model's ``float``
field to ``RRealField<float> &`` and tells it to keep twelve bits of the mantissa, so the
name has to exist, and the cast has to answer the field that holds a float - and no field
of any other type, as ROOT's own cast answers none.
"""

from __future__ import annotations

import xrdroot.pyroot as ROOT
from xrdroot.pycint import runtime as rt

#: The column type of a float kept in twelve bits, as ROOT numbers it: ``kReal32Trunc``.
TRUNCATED_FLOAT = 28


def test_the_cast_to_a_real_field_answers_the_field_of_that_number() -> None:
    model = ROOT.RNTupleModel.Create()
    model.MakeField['float']("flt")
    model.MakeField['int']("n")
    model.MakeField['double']("dbl")
    flt, number, dbl = (model.GetMutableField(name) for name in ("flt", "n", "dbl"))
    assert rt.dynamic_cast(ROOT.RRealField['float'], flt) is flt
    assert rt.dynamic_cast(ROOT.RRealField['double'], dbl) is dbl
    assert rt.dynamic_cast(ROOT.RRealField['double'], flt) is None
    assert rt.dynamic_cast(ROOT.RRealField['float'], number) is None
    assert not isinstance(number, ROOT.RRealField['float'])


def test_a_real_field_told_to_keep_fewer_bits_writes_a_truncated_column(tmp_path) -> None:
    """The cast is how ROOT's exporter test reaches ``SetTruncated``: the field keeps the
    top twelve bits of every float, and the column says so to a reader."""
    path = f"{tmp_path}/real.root"
    model = ROOT.RNTupleModel.Create()
    pt = model.MakeField['float']("pt")
    rt.dynamic_cast(ROOT.RRealField['float'], model.GetMutableField("pt")).SetTruncated(12)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntuple", path)
    for i in range(3):
        pt.value = i + 0.1234
        writer.Fill()
    writer.reset()
    reader = ROOT.RNTupleReader.Open("ntuple", path)
    assert reader.GetDescriptor().GetColumnDescriptor(0).GetType() == TRUNCATED_FLOAT
    view = reader.GetView['float']("pt")
    values = [view(i) for i in range(3)]
    # Twelve bits of mantissa is a coarser grid than these values sit on, so every one of
    # them comes back off it - and the exporter test pins the very bytes the column holds.
    assert values != [i + 0.1234 for i in range(3)]
    assert all(abs(got - (i + 0.1234)) < 0.13 for i, got in enumerate(values))
