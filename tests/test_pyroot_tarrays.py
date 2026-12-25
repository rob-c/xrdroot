"""ROOT's arrays, one value per element: read back as the array the key names.

``TArray``'s ``Streamer`` writes a count and then its numbers, and the description a file
carries of it is not what reads it - so a ``TArrayD`` read out of a file comes back as a run
of numbers, and only the key's class name says which array it is and how wide its numbers
are. The same face - ``At``, ``GetArray``, ``GetSize``, ``GetSum`` - is what a ``TH1`` has of
its cells, since ROOT's histograms derive from ``TArrayD``.
"""

from __future__ import annotations

import numpy as np
import pytest

ROOT = pytest.importorskip("xrdroot.pyroot")

from xrdroot.pyroot import vectors  # noqa: E402  - after the guard, which needs the kit
from xrdroot.pyroot.vectors import TARRAYS, array_from  # noqa: E402


@pytest.mark.parametrize(
    ("classname", "values", "dtype"),
    [
        ("TArrayD", [1.5, -2.25, 3.0], np.float64),
        ("TArrayF", [0.5, 1.25], np.float32),
        ("TArrayI", [7, -9], np.int32),
    ],
)
def test_an_array_rootholds_is_read_back_as_the_array_of_that_class(
    tmp_path, classname, values, dtype
):
    path = tmp_path / "arrays.root"
    made = getattr(ROOT, classname)(np.array(values, dtype=dtype))
    written = ROOT.TFile(str(path), "RECREATE")
    written.WriteObjectAny(made, classname, "a")
    written.Close()

    read = ROOT.TFile.Open(str(path))
    back = read.Get("a")

    assert type(back).__name__ == classname
    assert list(back) == pytest.approx(values)
    assert np.asarray(back.GetArray()).dtype == np.dtype(dtype)
    assert back.GetSize() == len(values)
    assert back.GetSum() == pytest.approx(float(sum(values)))


def test_the_arrays_root_has_are_one_class_each_and_every_one_of_them_is_here():
    assert TARRAYS == {
        name: getattr(vectors, name)
        for name in (
            "TArrayC",
            "TArrayS",
            "TArrayI",
            "TArrayL",
            "TArrayL64",
            "TArrayF",
            "TArrayD",
        )
    }


def test_a_class_that_is_no_array_is_left_to_the_class_it_is():
    assert array_from("TGraph", [1.0, 2.0]) is None


@pytest.mark.parametrize("members", [None, {"fArray": [1.0]}, "12", b"12"])
def test_a_record_of_an_array_that_reads_as_no_run_of_numbers_makes_no_array(members):
    assert array_from("TArrayD", members) is None


def test_an_array_of_no_values_answers_no_pointer_where_root_answers_null():
    empty = ROOT.TArrayS()
    assert empty.GetArray() is None
    assert (empty.GetSize(), empty.GetSum()) == (0, 0)
    assert list(ROOT.TArrayS([3, 4])) == [3, 4]
    assert np.asarray(ROOT.TArrayS([3, 4]).GetArray()).tolist() == [3, 4]


def test_an_array_adopts_the_numbers_it_is_given_and_counts_them_from_there():
    adopted = ROOT.TArrayL64(3)
    adopted.Adopt(2, [5, 6])
    assert list(adopted) == [5, 6]
    assert adopted.GetSize() == 2


def test_a_histogram_answers_the_cells_it_is_an_array_of():
    hd = ROOT.TH2D("hd", "hd", 30, -2, 5, 10, 0, 1)
    hd.SetBinContent(300, 1e9)

    assert hd.GetSize() == hd.GetNcells() == 32 * 12
    assert hd.GetAt(300) == hd.GetBinContent(300) == 1e9
    assert hd.At(300) == 1e9
    assert hd.GetSum() == 1e9


def test_the_flow_bins_are_cells_of_the_array_they_are_apart_from_the_integral():
    hs = ROOT.TH1D("hs", "hs", 4, 0.0, 4.0)
    hs.SetBinContent(0, 12)
    hs.AddBinContent(0, -35)

    assert hs.GetAt(0) == -23
    assert hs.GetSum() == -23
    assert hs.Integral() == 0.0
