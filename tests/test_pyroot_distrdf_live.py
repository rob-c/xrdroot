"""``LiveVisualize``: which results it draws as a distributed graph runs, and with what.

The rules and the words are those of ROOT 6.40's ``DistRDF/LiveVisualize.py``. The cluster is
one worker thread of this process, whose tasks end one after another.
"""

from __future__ import annotations

from functools import partial
from types import SimpleNamespace
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot._distrdf import LiveVisualize, _live
from xrdroot.pyroot._distrdf.Backends.Base import BaseBackend
from xrdroot.pyroot.graphics.pads import current

distributed = pytest.importorskip("distributed")

#: The entries each drawable had when a callback was given it, in order.
SEEN: list[tuple[str, float]] = []


@pytest.fixture(scope="module")
def client() -> Any:
    cluster = distributed.LocalCluster(n_workers=1, threads_per_worker=1, processes=False,
                                       dashboard_address=None)  # fmt: skip
    made = distributed.Client(cluster)
    yield made
    made.close()
    cluster.close()


@pytest.fixture(autouse=True)
def _nothing_seen() -> None:
    SEEN.clear()


def look(drawn: Any) -> None:
    SEEN.append((drawn.ClassName(), drawn.GetEntries() if hasattr(drawn, "GetEntries") else 0))


def fit(drawn: Any) -> None:
    drawn.Fit("pol0", "Q")


def emptied(drawn: Any) -> None:
    drawn.Reset()


def both(drawn: Any, other: Any) -> None:
    """Takes one more than a drawable."""


def _frame(client: Any) -> Any:
    return ROOT.RDataFrame(40, executor=client, npartitions=4).Define("x", "double(rdfentry_)")


def test_results_are_drawn_each_time_more_of_them_come_and_are_whole_at_the_end(
    client: Any,
) -> None:
    before = ROOT.TCanvas("mine", "mine")
    frame = _frame(client)
    h = frame.Histo1D(("h", "h", 4, 0, 40), "x")
    count = frame.Count()
    g = frame.Graph("x", "x")
    LiveVisualize({h: fit, g: None}, look)
    assert not SEEN  # nothing runs, and nothing is drawn, until a value is asked for
    assert count.GetValue() == 40
    entries = [found for kind, found in SEEN if kind == "TH1D"]
    assert entries == sorted(entries) and entries[-1] == 40 and 1 <= len(entries) <= 4
    assert len(SEEN) == 2 * len(entries) and SEEN[-1][0] == "TGraph"
    assert [h.GetBinContent(i) for i in range(1, 5)] == [10] * 4 and g.GetN() == 40
    assert h.GetFunction("pol0").GetParameter(0) == pytest.approx(10)  # the callback's fit
    assert current() is before and not ROOT.gROOT.GetListOfCanvases().FindObject("distrdf_backend")


def test_a_list_is_given_one_callback_for_all(client: Any) -> None:
    frame = _frame(client)
    h, p = frame.Histo1D(("h", "", 4, 0, 40), "x"), frame.Profile1D(("p", "", 4, 0, 40), "x", "x")
    LiveVisualize([h, p], look)
    h.GetValue()
    assert {kind for kind, _entries in SEEN} == {"TH1D", "TProfile"}


def test_a_graph_that_has_run_is_left_alone_with_a_warning(client: Any) -> None:
    h = _frame(client).Histo1D(("h", "", 4, 0, 40), "x")
    h.GetValue()
    with pytest.warns(UserWarning, match="before triggering the computation graph"):
        LiveVisualize([h])
    assert not h.proxied_node.get_head().drawables


def test_what_cannot_be_drawn_is_refused_in_roots_words(client: Any) -> None:
    frame = _frame(client)
    with pytest.raises(ValueError, match=r"Allowed operations are: \['Histo1D', 'Histo2D'"):
        LiveVisualize([frame.Count()])
    with pytest.raises(ValueError, match="belonging to different RDataFrame graphs"):
        LiveVisualize([each.Histo1D(("h", "", 4, 0, 40), "x") for each in
                       (frame, _frame(client))])  # fmt: skip
    LiveVisualize([])  # nothing to draw


@pytest.mark.parametrize(("callback", "words"), [
    (3, "is not callable"), (both, "exactly one parameter"), (emptied, "blocked actions"),
    (partial(emptied), "blocked actions"),
])  # fmt: skip
def test_a_callback_that_cannot_be_used_is_skipped_with_a_warning(
    callback: Any, words: str
) -> None:
    with pytest.warns(UserWarning, match=f"{words}.* Skipping callback"):
        assert _live._usable(callback) is None


def test_a_backend_with_nothing_to_give_before_the_end_says_so() -> None:
    with pytest.raises(UnsupportedFeatureError, match="run the graph on Dask"):
        BaseBackend.ProcessAndMergeLive(SimpleNamespace(), [], None, None, [])  # type: ignore[arg-type]
