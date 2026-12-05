"""``THttpServer``'s JSON of an object: ROOT's ``TBufferJSON`` text, member for member.

The text ``tests/data/httpserver-*`` holds is what ROOT 6.40.04's own ``THttpServer``
answered, captured from the oracle with the same objects these tests build - the
hierarchy, a four-bin ``TH1F`` at two compact levels, a ``TH2F``, a ``TProfile`` and a
``TNamed``. A difference here is this library's, and a test that only checked the
field names would not notice one.
"""

from __future__ import annotations

import copy
import json
import pathlib
import socket
import urllib.request
from types import SimpleNamespace
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.web.rootjson import object_json

DATA = pathlib.Path(__file__).parent / "data"

#: The host the end-to-end test below serves on and asks: a server on the loopback can be
#: reached from no other machine, and the port is the free one the system names.
LOOPBACK = "127.0.0.1"


def _free_port() -> int:
    """A port on the loopback that nothing is bound to, which is the only kind of port a
    test may name: a fixed one is a race with every other test on the machine."""
    sock = socket.socket()
    try:
        sock.bind((LOOPBACK, 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _oracle(name: str) -> str:
    return (DATA / name).read_text()


def _filled_histogram() -> Any:
    """The ``TH1F`` the oracle's answers were captured for, carrying the bit ROOT sets on
    an object it has registered."""
    histogram = ROOT.TH1F("hpx", "px dist", 4, -2, 2)
    for index in range(6):
        histogram.Fill(0.1 * index)
    histogram.SetBit(ROOT.TObject.kMustCleanup)
    return histogram


def _filled_second_axis() -> Any:
    histogram = ROOT.TH2F("h2", "a 2-d histogram", 2, 0, 2, 3, 0, 3)
    histogram.Fill(0.5, 0.5)
    histogram.Fill(1.5, 2.5)
    histogram.SetBit(ROOT.TObject.kMustCleanup)
    return histogram


def _filled_profile() -> Any:
    profile = ROOT.TProfile("prof", "a profile", 3, 0, 3)
    profile.Fill(0.5, 2.0)
    profile.Fill(1.5, 4.0, 2.0)
    profile.SetBit(ROOT.TObject.kMustCleanup)
    return profile


class _Declared:
    """An object that says what class it is and where its members are, as one a macro
    declared looks to the writer: ROOT describes those from the declaration."""

    def __init__(self, classname: str, members: Any, name: Any = None) -> None:
        self._classname = classname
        self._xrd = SimpleNamespace(members=members)
        self._name = name

    def ClassName(self) -> str:
        return self._classname

    def GetUniqueID(self) -> int:
        return 0

    GetName = property(lambda self: self._name)
    GetTitle = property(lambda self: self._name)


class _Bare:
    """An object with nothing but a class name: no name, no title, no members."""

    def ClassName(self) -> str:
        return "TH1F"

    def GetUniqueID(self) -> int:
        return 0


def test_root_writes_a_four_bin_histogram_and_this_writer_reproduces_it_member_for_member():
    assert object_json(_filled_histogram()) == _oracle("httpserver-th1f-6.40-compact0.json")


def test_the_same_histogram_at_the_single_line_level_is_root_s_own_text():
    assert object_json(_filled_histogram(), 3) == _oracle(
        "httpserver-th1f-6.40-compact3.json"
    )


def test_a_second_axis_histogram_carries_its_own_binning_and_sums():
    assert object_json(_filled_second_axis(), 3) == _oracle(
        "httpserver-th2f-6.40-compact3.json"
    )


def test_a_profile_writes_the_entries_and_weight_sums_its_bins_keep():
    assert object_json(_filled_profile(), 3) == _oracle(
        "httpserver-tprofile-6.40-compact3.json"
    )


def test_a_named_object_writes_its_name_and_title_and_nothing_else():
    named = ROOT.TNamed("named", "a named object")
    named.SetBit(ROOT.TObject.kMustCleanup)
    assert object_json(named, 3) == _oracle("httpserver-tnamed-6.40-compact3.json")


def test_a_bare_object_writes_only_what_tobject_declares():
    assert object_json(ROOT.TObject(), 3) == (
        '{"_typename":"TObject","fUniqueID":0,"fBits":0}'
    )


def test_an_object_string_writes_its_characters_as_one_string():
    assert object_json(ROOT.TObjString("a string"), 3) == (
        '{"_typename":"TObjString","fUniqueID":0,"fBits":0,"fString":"a string"}'
    )


def test_a_title_with_a_slash_is_escaped_the_way_root_escapes_it():
    histogram = ROOT.TH1F("h", "px/py", 2, 0, 1)
    histogram.SetBit(ROOT.TObject.kMustCleanup)
    assert '"fTitle":"px\\/py"' in object_json(histogram, 3)


@pytest.mark.parametrize(
    ("kind", "written"),
    [("TH1C", "1"), ("TH1S", "1"), ("TH1I", "1"), ("TH1L", "1"),
     ("TH1F", "1"), ("TH1D", "1")],
)  # fmt: skip
def test_every_storage_kind_writes_its_bins_and_names_its_class(kind: str, written: str):
    histogram = getattr(ROOT, kind)("h", "a histogram", 2, 0, 2)
    histogram.Fill(0.5)
    histogram.Fill(1.5)
    histogram.SetBit(ROOT.TObject.kMustCleanup)
    text = object_json(histogram, 3)
    assert f'"_typename":"{kind}"' in text
    assert f'"fArray":[0,{written},{written},0]' in text


def test_a_float_histogram_writes_a_third_the_way_a_float_holds_it():
    single = ROOT.TH1F("f", "a histogram", 2, 0, 2)
    double = ROOT.TH1D("d", "a histogram", 2, 0, 2)
    for histogram in (single, double):
        histogram.Fill(1 / 3)
    assert '"fTsumwx":0.3333333' in object_json(single, 3)
    assert '"fTsumwx":0.333333333333333' in object_json(double, 3)


def test_the_type_may_be_left_out_at_the_level_that_asks_for_it():
    text = object_json(_filled_histogram(), 100)
    assert '"_typename"' not in text
    assert text.startswith('{\n  "fUniqueID" : 0,')


def test_the_unindented_level_breaks_the_lines_without_indenting_them():
    lines = object_json(_filled_histogram(), 1).splitlines()
    assert lines[0] == "{"
    assert lines[1] == '"_typename" : "TH1F",'
    assert lines[-1] == "}"


def test_the_single_line_level_keeps_the_spaces_round_the_colon():
    text = object_json(_filled_histogram(), 2)
    assert "\n" not in text
    assert text.startswith('{"_typename" : "TH1F","fUniqueID" : 0,')
    assert '"fArray" : [0, 0, 0, 6, 0, 0]' in text


def test_a_class_the_writer_has_no_members_for_is_refused_by_name():
    histogram = ROOT.TH3F("h3", "three axes", 2, 0, 2, 2, 0, 2, 2, 0, 2)
    with pytest.raises(UnsupportedFeatureError) as refused:
        object_json(histogram)
    assert "TH3F" in str(refused.value)
    assert "not one of the classes it serves" in str(refused.value)


def _without(name: str) -> _Declared:
    """A ``TH1F`` whose members are a real one's with ``name`` taken out, which is what an
    object read back from a form the server does not serve whole looks like."""
    members = copy.deepcopy(_filled_histogram()._xrd.members)
    _drop(members, name)
    return _Declared("TH1F", members)


def _drop(members: Any, name: str) -> None:
    for key, value in list(members.items()):
        if key == name or (name == "fArray" and key.startswith("TArray")):
            del members[key]
        elif isinstance(value, dict):
            _drop(value, name)


def test_an_object_whose_members_are_missing_one_is_refused_with_its_name():
    with pytest.raises(UnsupportedFeatureError) as refused:
        object_json(_without("fXaxis"))
    assert "its members hold no fXaxis" in str(refused.value)


def test_an_object_with_no_bins_of_its_kind_is_refused_rather_than_written_empty():
    with pytest.raises(UnsupportedFeatureError) as refused:
        object_json(_without("fArray"))
    assert "its members hold no fArray" in str(refused.value)


def test_an_object_with_no_members_at_all_is_refused_rather_than_guessed_at():
    with pytest.raises(UnsupportedFeatureError) as refused:
        object_json(_Bare())
    assert "its members hold no fLineColor" in str(refused.value)


def test_a_histogram_that_holds_a_fitted_function_is_refused_rather_than_written_short():
    histogram = _filled_histogram()
    function = ROOT.TF1("f1", "gaus", -4, 4)
    histogram.FillRandom("gaus", 10)
    histogram.Fit(function, "Q")
    with pytest.raises(UnsupportedFeatureError) as refused:
        object_json(histogram, 3)
    assert "fitted TF1" in str(refused.value)
    assert "GetListOfFunctions()->Clear()" in str(refused.value)


def test_the_json_of_a_histogram_is_one_the_json_reader_takes_apart():
    """The text is JSON a client parses, not merely JSON-shaped: ROOT's own members come
    back as the object holds them."""
    document = json.loads(object_json(_filled_histogram(), 3))
    assert document["_typename"] == "TH1F"
    assert document["fName"] == "hpx"
    assert document["fEntries"] == 6
    assert document["fArray"] == [0, 0, 0, 6, 0, 0]
    assert document["fXaxis"]["fNbins"] == 4
    assert document["fXaxis"]["fXmin"] == -2
    assert document["fXaxis"]["fLabels"] is None
    assert document["fFunctions"] == {"_typename": "TList", "name": "TList",
                                      "arr": [], "opt": []}  # fmt: skip


def test_the_text_a_server_sends_is_the_text_root_sends_for_the_same_object():
    """The writer and the socket agree: what ``/<name>/root.json`` answers over a
    connection on the loopback is the document ROOT 6.40's own server answered for the
    same histogram, byte for byte."""
    from xrdroot.pyroot.web.httpserver import THttpServer

    port = _free_port()
    server = THttpServer(f"http:{LOOPBACK}:{port}")
    try:
        server.Register("/", _filled_histogram())
        url = f"http://{LOOPBACK}:{port}/hpx/root.json?compact=3"
        with urllib.request.urlopen(url, timeout=20) as reply:
            assert reply.status == 200
            served = reply.read()
    finally:
        server.SetTerminate()
    assert served.decode() == _oracle("httpserver-th1f-6.40-compact3.json")
