"""``TTree::Draw`` of strings: ROOT's alphanumeric, label-binned histograms.

The numbers are the oracle's, on cases small enough to check by hand: a draw
of a string branch makes one bin per distinct value, in the order the tree met
them, over an axis that runs zero to the count (``TTreePlayer``'s alphanumeric
histogram), a fill lands at its label's bin *centre* - the moments are taken
over the centres, as ``TH1::Fill(label)`` takes them - and a draw into an
existing labelled histogram fills by label, an unknown one overflowing.
"""

from __future__ import annotations

import pathlib
import tempfile

import numpy as np
import pytest

from xrdroot import Histogram, Profile, create, open_root
from xrdroot.treedraw import draw

#: Seven staff rows: two string branches and a cost, nation order DE CH FR first.
NATIONS = ["DE", "CH", "FR", "DE", "CH", "FR", "IT"]
COSTS = [100.0, 200.0, 300.0, 150.0, 250.0, 350.0, 50.0]
DIVISIONS = ["PS", "EP", "ST", "SPS", "LEP", "EF", "FI"]


@pytest.fixture(scope="module")
def staff():
    """A tree of seven rows, Nation and Division strings and a Cost, as cernstaff is."""
    path = pathlib.Path(tempfile.mkdtemp()) / "staff.root"
    with create(str(path)) as f:
        f["T"] = {
            "Nation": np.array(NATIONS),
            "Division": np.array(DIVISIONS),
            "Cost": np.array(COSTS),
        }
    with open_root(str(path)) as f:
        yield f["T"]


def test_the_labels_axis_runs_zero_to_the_label_count(staff):
    found = draw(staff, "Nation")
    assert list(found.axes[0].labels.values()) == ["DE", "CH", "FR", "IT"]
    assert found.axes[0].nbins == 4
    assert (found.axes[0].low, found.axes[0].high) == (0.0, 4.0)
    assert found.values().astype(int).tolist() == [2, 2, 2, 1]
    assert found.entries == 7.0
    # The fills sit at the bin centres - the moment is over them, as ROOT's is.
    assert found.mean() == pytest.approx((0.5 * 2 + 1.5 * 2 + 2.5 * 2 + 3.5) / 7)


def test_a_selection_keeps_only_the_rows_it_picks(staff):
    found = draw(staff, "Nation", 'Nation=="FR"')
    assert list(found.axes[0].labels.values()) == ["FR"]
    assert found.values().astype(int).tolist() == [2]


def test_two_string_axes_draw_a_two_dimensional_label_histogram(staff):
    found = draw(staff, "Nation:Division")
    assert found.axes[0].nbins == 7 and found.axes[1].nbins == 4
    assert list(found.axes[0].labels.values()) == DIVISIONS
    assert list(found.axes[1].labels.values()) == ["DE", "CH", "FR", "IT"]
    assert found.entries == 7.0
    assert found.values().sum() == 7.0
    assert found.values()[0, 0] == 1.0  # PS x DE, one row each way


def test_a_profile_against_a_label_axis_holds_the_means(staff):
    found = draw(staff, "Cost:Nation", option="prof")
    assert isinstance(found, Profile)
    assert list(found.axes[0].labels.values()) == ["DE", "CH", "FR", "IT"]
    means = found.values()
    assert means[0] == pytest.approx((100.0 + 150.0) / 2)  # DE
    assert means[1] == pytest.approx((200.0 + 250.0) / 2)  # CH
    assert means[2] == pytest.approx((300.0 + 350.0) / 2)  # FR
    assert means[3] == pytest.approx(50.0)  # IT


def test_an_existing_label_histogram_takes_the_fills_by_label(staff):
    registry: dict[str, object] = {}
    whole = draw(staff, "Division>>hAll", histograms=registry)
    assert isinstance(whole, Histogram)
    clone = whole.copy("hSome")
    registry["hSome"] = clone
    part = draw(staff, 'Division>>hSome', 'Nation=="DE"', histograms=registry)
    # ROOT fills the object the caller holds: its labels stay, its bins refill.
    assert part is clone
    assert list(clone.axes[0].labels.values()) == DIVISIONS
    assert clone.values().astype(int).tolist() == [1, 0, 0, 1, 0, 0, 0]  # PS and SPS
    assert clone.entries == 2.0


def test_a_label_the_existing_axis_does_not_have_goes_to_the_overflow(staff):
    registry: dict[str, object] = {}
    whole = draw(staff, "Division>>hAll", histograms=registry)
    assert isinstance(whole, Histogram)
    clone = whole.copy("hOther")
    registry["hOther"] = clone
    draw(staff, 'Nation>>hOther', histograms=registry)
    assert list(clone.axes[0].labels.values()) == DIVISIONS
    # None of the nations name a division bin, so all seven overflow.
    assert clone.values(flow=True)[-1] == 7.0


def test_an_existing_histogram_with_no_labels_is_refused(staff):
    plain = Histogram.book("plain", (8, 0.0, 10.0))
    with pytest.raises(ValueError, match="has no labels"):
        draw(staff, "Nation>>plain", histograms={"plain": plain})


def test_a_graph_of_strings_is_refused(staff):
    with pytest.raises(ValueError, match="a graph does not"):
        draw(staff, "Nation:Cost", option="p*")


def test_a_string_weight_is_still_refused(staff):
    with pytest.raises(ValueError, match="expression is strings"):
        draw(staff, "Cost", weight="Nation")


def test_a_clone_of_a_drawn_histogram_keeps_its_extendability(staff):
    found = draw(staff, "Nation")
    assert found.extendable
    assert found.copy("later").extendable


def test_a_selection_that_takes_nothing_leaves_the_histogram_empty(staff):
    found = draw(staff, "Nation", 'Nation=="ZZ"')
    assert found.axes[0].nbins == 100  # ROOT's default, nothing met to bin
    assert found.entries == 0.0
    assert not found.axes[0].labels


def test_one_string_and_one_number_draw_a_labelled_two_axis_histogram(staff):
    found = draw(staff, "Cost:Division")
    assert found.axes[0].nbins == 7 and list(found.axes[0].labels.values()) == DIVISIONS
    assert found.axes[1].nbins == 40  # the numeric axis, ROOT's default 2-D width
    assert found.entries == 7.0


def test_an_existing_labelled_two_axis_histogram_takes_mixed_fills(staff):
    registry: dict[str, object] = {}
    whole = draw(staff, "Cost:Division>>hMixed", histograms=registry)
    assert isinstance(whole, Histogram)
    part = draw(staff, 'Cost:Division>>hMixed', 'Nation=="DE"', histograms=registry)
    assert part is whole
    assert list(whole.axes[0].labels.values()) == DIVISIONS
    assert whole.entries == 2.0


def test_an_alternate_expression_takes_whichever_branch_reads_strings(staff):
    found = draw(staff, "Alt$(Nation, Cost)")
    assert list(found.axes[0].labels.values()) == ["DE", "CH", "FR", "IT"]


def test_a_plain_booked_histogram_with_labels_takes_the_fills(staff):
    plain = Histogram.book("labelled", (7, 0.0, 7.0))
    plain._core["fXaxis"]["_labels"] = {
        str(at + 1): division for at, division in enumerate(DIVISIONS)
    }
    out = draw(staff, "Nation>>labelled", histograms={"labelled": plain})
    assert out is plain  # a draw into an existing histogram, drawn or booked alike
    # None of the nations name a division, so all seven overflow.
    assert plain.values(flow=True)[-1] == 7.0
