"""``THttpServer``: ROOT's REST endpoints, answered over a socket of the loopback.

Every server here listens on a port the system picks on ``127.0.0.1`` and is stopped
before its test ends, so a port is never taken twice and nothing is left running. The
hierarchy and an object's JSON are compared with what ROOT 6.40.04's own server
answered for the same registrations - ``tests/data/httpserver-hierarchy-6.40.json`` and
its neighbours - and the other endpoints with what that run was seen to answer.
"""

from __future__ import annotations

import errno
import gc
import json
import pathlib
import socket
import threading
import urllib.error
import urllib.request
from types import SimpleNamespace
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.web import httpserver
from xrdroot.pyroot.web.httpserver import (
    NO_CACHE,
    ROOT_VERSION,
    THttpServer,
    _argument,
    _compact,
    _Engine,
    _engine,
    _kind_of,
    _object_name,
    _options,
    _quoted,
    _split,
    _title_of,
    _value_json,
    _write,
)

DATA = pathlib.Path(__file__).parent / "data"

#: The host every server here listens on and every request here is sent to. A test names
#: it once, and the ports it uses are the ones the system says nothing is bound to.
LOOPBACK = "127.0.0.1"

#: The port that asks the system for a free one, written as the number it is: nothing
#: is fixed, so nothing is raced for.
SYSTEM_CHOSEN = 0


def _oracle(name: str) -> Any:
    """One document ROOT 6.40's server answered, parsed."""
    return json.loads((DATA / f"httpserver-{name}-6.40.json").read_text())


def _free_port() -> int:
    """A port on the loopback that nothing is bound to, which is the only kind of port a
    test may name: a fixed one is a race with every other test on the machine."""
    sock = socket.socket()
    try:
        sock.bind((LOOPBACK, SYSTEM_CHOSEN))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _serve() -> THttpServer:
    """A server on a free port of the loopback, stopped however the test ends."""
    return THttpServer(f"http:{LOOPBACK}:{_free_port()}")


def _histogram() -> Any:
    """The four-bin histogram the oracle's answers were captured for."""
    histogram = ROOT.TH1F("hpx", "px dist", 4, -2, 2)
    for index in range(6):
        histogram.Fill(0.1 * index)
    return histogram


def _full_set(server: THttpServer) -> dict[str, Any]:
    """The objects, folder, commands and text item the oracle's hierarchy was captured
    for, registered the way ROOT's capture registered them."""
    named = ROOT.TNamed("named", "a named object")
    second = ROOT.TH2F("h2", "a 2-d histogram", 2, 0, 2, 3, 0, 3)
    second.Fill(0.5, 0.5)
    big = ROOT.TH1D("big", "twenty bins", 20, 0, 20)
    for index in range(20):
        big.Fill(index + 0.5)
    profile = ROOT.TProfile("prof", "a profile", 3, 0, 3)
    profile.Fill(0.5, 2.0)
    histogram = _histogram()
    for obj in (histogram, second, big, profile, named):
        server.Register("/", obj)
    server.Register("/sub", ROOT.TNamed("subnamed", "in a folder"))
    server.RegisterCommand("/Start", "/hpx/->Reset()", "button")
    server.RegisterCommand("/Seed", "gRandom->SetSeed(7);", "button;rootsys/icons/ed_execute.png")
    server.SetItemField("/", "_monitoring", "2000")
    server.Hide("/Start")
    server.CreateItem("/Debug", "debug output")
    server.SetItemField("/Debug", "_kind", "Text")
    server.SetItemField("/Debug", "value", "x+1")
    server.SetItemField("/Debug", "mathjax", "true")
    return {"hpx": histogram, "h2": second, "big": big, "prof": profile, "named": named}


@pytest.fixture
def server() -> Any:
    """A server on a free port of the loopback, closed however the test ends."""
    made = _serve()
    try:
        yield made
    finally:
        made.SetTerminate()


def _fetch(server: THttpServer, path: str, method: str = "GET") -> tuple[int, Any, bytes]:
    """One request over the socket, as the browser makes it."""
    url = f"http://{LOOPBACK}:{server.GetPort()}{path}"
    request = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return reply.status, reply.headers, reply.read()
    except urllib.error.HTTPError as refused:
        return refused.code, refused.headers, refused.read()


def _document(server: THttpServer, path: str) -> Any:
    """One JSON answer, parsed."""
    status, headers, body = _fetch(server, path)
    assert status == 200
    assert headers["Content-Type"] == "application/json"
    assert headers["Cache-Control"] == NO_CACHE
    return json.loads(body)


def _listed(server: THttpServer, path: str = "/h.json") -> dict[str, Any]:
    """The items the hierarchy at ``path`` holds, by name, which an empty folder has none
    of."""
    return {child["_name"]: child for child in _document(server, path).get("_childs", [])}


class _Plain:
    """An object of a class this kit has no file layout for, which a macro declared."""

    def __init__(self, classname: str, members: Any = None) -> None:
        self._classname = classname
        self._xrd = SimpleNamespace(members=members)

    def ClassName(self) -> str:
        return self._classname

    def GetName(self) -> str:
        return "thing"

    def GetTitle(self) -> str:
        return "a thing"


# -- the shape of what ROOT answers ---------------------------------------------------


def test_the_hierarchy_is_the_one_root_writes_for_the_same_registrations(server: THttpServer):
    """Every item ROOT 6.40's own server listed for these registrations, less the two
    it adds for its own use - its streamer-info listing and its list of canvases."""
    _full_set(server)
    oracle = _oracle("hierarchy")
    ours = _listed(server)
    theirs = {child["_name"]: child for child in oracle["_childs"]}
    for name in ("hpx", "h2", "big", "prof", "named", "Start", "Seed", "Debug"):
        assert ours[name] == theirs[name]
    assert ours["sub"]["_kind"] == theirs["sub"]["_kind"] == "ROOT.TFolder"
    assert ours["sub"]["_title"] == theirs["sub"]["_title"] == "sub-folder"


def test_the_root_of_the_hierarchy_carries_root_s_own_fields(server: THttpServer):
    """ROOT names the session's root after the job, says which ROOT version wrote the
    tree, and writes the monitoring interval the program asked for."""
    _full_set(server)
    server.SetTopName("job1")
    document = _document(server, "/h.json")
    assert {key: value for key, value in document.items() if key != "_childs"} == {
        key: value for key, value in _oracle("hierarchy").items() if key != "_childs"
    }
    assert document["_root_version"] == ROOT_VERSION


def test_a_registered_histogram_is_answered_as_root_writes_it(server: THttpServer):
    """The criterion the browser rests on: ROOT's ``TBufferJSON`` text, field for field,
    for a histogram the server registered."""
    histogram = _histogram()
    server.Register("/", histogram)
    status, headers, body = _fetch(server, "/hpx/root.json")
    assert status == 200
    assert headers["Content-Type"] == "application/json"
    assert body.decode() == (DATA / "httpserver-th1f-6.40-compact0.json").read_text()
    document = json.loads(body)
    assert document["_typename"] == "TH1F"
    assert document["fName"] == "hpx"
    assert document["fTitle"] == "px dist"
    assert document["fEntries"] == 6
    assert document["fArray"] == [0, 0, 0, 6, 0, 0]


def test_an_object_asked_for_at_the_single_line_level_is_one_line(server: THttpServer):
    server.Register("/", _histogram())
    status, _, body = _fetch(server, "/hpx/root.json?compact=3")
    assert status == 200
    assert body.decode() == (DATA / "httpserver-th1f-6.40-compact3.json").read_text()
    assert b"\n" not in body


def test_the_hierarchy_lists_every_object_registered_with_it(server: THttpServer):
    _full_set(server)
    items = _listed(server)
    assert list(items) == ["hpx", "h2", "big", "prof", "named", "sub", "Start", "Seed", "Debug"]
    assert items["hpx"] == {"_name": "hpx", "_kind": "ROOT.TH1F", "_title": "px dist"}
    assert _listed(server, "/sub/h.json")["subnamed"]["_kind"] == "ROOT.TNamed"


def test_a_registered_command_is_a_command_item_and_not_a_method_field(server: THttpServer):
    """ROOT keeps a command's method to itself: a browser is told the title and the
    icon, and asks the command's own URL to run it."""
    server.RegisterCommand("/ResetHPX", "/hpx/->Reset()", "button;rootsys/icons/ed_delete.png")
    item = _listed(server)["ResetHPX"]
    assert item["_kind"] == "Command"
    assert item["_title"] == "command /hpx/->Reset()"
    assert item["_fastcmd"] == "true"
    assert item["_icon"] == "rootsys/icons/ed_delete.png"
    assert "method" not in item


# -- a request's options and values ---------------------------------------------------


def test_an_engine_url_is_the_scheme_where_to_listen_and_its_options():
    port = _free_port()
    engine = _engine(f"http:{LOOPBACK}:{port}?thrds=2&rw&top=job1")
    assert (engine.host, engine.port) == (LOOPBACK, port)
    assert engine.options["thrds"] == "2"
    assert "rw" in engine.options
    assert engine.options["top"] == "job1"


def test_an_engine_url_naming_only_a_port_listens_on_the_loopback():
    port = _free_port()
    assert _engine(f"http:{port}").host == LOOPBACK
    assert _engine(f"http:{port}").port == port
    assert _engine(f"http::{port}").port == port


def test_an_engine_url_written_the_way_a_browser_writes_it_is_the_same_url():
    """``http://host:port``, and the trailing slash of a URL copied out of a browser's
    address bar, name the same socket as ROOT's ``http:host:port``."""
    port = _free_port()
    assert _engine(f"http://{LOOPBACK}:{port}") == _Engine(LOOPBACK, port, {})
    assert _engine(f"http://{LOOPBACK}:{port}/").port == port
    assert _engine(f"http://example.invalid:{port}").host == "example.invalid"
    assert _engine(f"http://{LOOPBACK}:{port}/?rw").options == {"rw": ""}


@pytest.mark.parametrize("url", ["fastcgi:9000", "https:8443", "ws:8090"])
def test_an_engine_that_is_not_plain_http_is_refused_by_name(url: str):
    with pytest.raises(UnsupportedFeatureError) as refused:
        _engine(url)
    assert url.split(":")[0] in str(refused.value)
    assert "http:port" in str(refused.value)


@pytest.mark.parametrize("url", ["http:http", "http:", f"http:{LOOPBACK}:x"])
def test_a_port_that_is_not_a_number_is_refused_with_the_url(url: str):
    with pytest.raises(UnsupportedFeatureError) as refused:
        _engine(url)
    assert "the port is a number" in str(refused.value)


def test_a_port_of_zero_asks_the_system_for_one():
    """A port written as the number that asks for one - nothing is fixed, so nothing can
    be raced for - is answered with a free port of the loopback."""
    with THttpServer(f"http:{LOOPBACK}:{SYSTEM_CHOSEN}") as made:
        assert made.GetPort() > 0
        assert made.GetBindAddr() == LOOPBACK


def test_the_options_of_a_request_are_the_pairs_it_carries():
    assert _options("a=1;b=2&&c") == {"a": "1", "b": "2", "c": ""}
    assert _options("name=a%20b") == {"name": "a b"}
    assert _options("") == {}


def test_a_compact_level_is_the_number_asked_for_or_the_indented_one():
    assert _compact({"compact": "3"}) == 3
    assert _compact({}) == 0
    assert _compact({"compact": "compact"}) == 0


def test_an_argument_is_read_as_the_number_or_the_text_it_looks_like():
    assert _argument("12") == 12
    assert _argument("-2") == -2
    assert _argument("1.5") == 1.5
    assert _argument("hpx") == "hpx"


def test_a_value_is_answered_as_root_prints_one():
    assert _value_json(None) == "null"
    assert _value_json(True) == "true"
    assert _value_json(False) == "false"
    assert _value_json(7) == "7"
    assert _value_json(0.5) == "5.000000e-01"
    assert _value_json("hpx") == '"hpx"'
    assert _value_json(ROOT.TString("hpx")) == '"hpx"'


def test_a_value_of_a_type_json_has_no_form_for_is_refused_with_its_name():
    with pytest.raises(UnsupportedFeatureError) as refused:
        _value_json([1, 2])
    assert "a list" in str(refused.value)
    assert "exe.json" in str(refused.value)


def test_a_document_is_written_at_either_of_the_four_levels():
    document = {"_name": "hpx", "value": "px/py"}
    assert _write(document, 0) == '{\n  "_name" : "hpx",\n  "value" : "px\\/py"\n}'
    assert _write(document, 1) == '{\n"_name" : "hpx",\n"value" : "px\\/py"\n}'
    assert _write(document, 2) == '{"_name" : "hpx","value" : "px\\/py"}'
    assert _write(document, 3) == '{"_name":"hpx","value":"px\\/py"}'


def test_a_path_is_split_into_the_names_it_walks_through():
    assert _split("/sub/hpx/") == ["sub", "hpx"]
    assert _split("/") == []
    assert _split("/a%20b") == ["a b"]
    assert _quoted("a/b") == '"a\\/b"'


def test_an_object_is_named_listed_and_titled_as_root_names_it():
    histogram = ROOT.TH1F("hpx", "px dist", 2, 0, 2)
    assert _object_name(histogram) == "hpx"
    assert _kind_of(histogram) == "ROOT.TH1F"
    assert _title_of(histogram) == "px dist"
    assert _object_name(ROOT.TObject()) == "TObject"
    unnamed = _Plain("TFoo")
    assert _kind_of(unnamed) == "ROOT.TFoo"


# -- what is published ----------------------------------------------------------------


def test_an_object_is_found_by_the_path_it_was_registered_at(server: THttpServer):
    histogram = _histogram()
    assert server.Register("/", histogram) is True
    sniffer = server.GetSniffer()
    assert sniffer.find("/hpx") is not None
    assert sniffer.find("/hpx").obj is histogram
    assert sniffer.find("/nope") is None


def test_the_folders_on_the_way_to_an_object_are_made(server: THttpServer):
    server.Register("/a/b", ROOT.TNamed("named", "a named object"))
    items = _listed(server, "/h.json")
    assert items["a"]["_kind"] == "ROOT.TFolder"
    assert items["a"]["_title"] == "a-folder"
    assert _listed(server, "/a/b/h.json")["named"]["_kind"] == "ROOT.TNamed"


def test_a_registration_sets_the_bit_root_sets_on_an_object_in_a_folder(server: THttpServer):
    """ROOT adds a registered object to a folder's list, which sets ``kMustCleanup``,
    and ROOT writes that bit in the JSON and in the streamed record alike."""
    histogram = _histogram()
    assert not histogram.TestBit(ROOT.TObject.kMustCleanup)
    server.Register("/", histogram)
    assert histogram.TestBit(ROOT.TObject.kMustCleanup) is True
    assert _document(server, "/hpx/item.json")["_name"] == "hpx"


def test_unregistering_takes_an_object_out_and_answers_whether_it_was_there(
    server: THttpServer,
):
    histogram = _histogram()
    server.Register("/", histogram)
    assert server.Unregister(histogram) is True
    assert _fetch(server, "/hpx/root.json")[0] == 404
    assert server.Unregister(histogram) is False
    assert server.Unregister(_histogram()) is False


def test_an_object_is_taken_out_of_a_folder_under_another_one(server: THttpServer):
    """The search for an object is the whole tree's, not the root folder's."""
    deep = ROOT.TNamed("deep", "in a folder in a folder")
    server.Register("/a/b", deep)
    server.Register("/a/c", ROOT.TNamed("other", "elsewhere"))
    assert server.Unregister(deep) is True
    assert _listed(server, "/a/b/h.json") == {}


def test_a_folder_already_in_the_tree_is_registered_into_again(server: THttpServer):
    server.Register("/sub", ROOT.TNamed("first", "one"))
    server.Register("/sub", ROOT.TNamed("second", "another"))
    assert list(_listed(server, "/sub/h.json")) == ["first", "second"]


def test_an_object_that_cannot_be_told_to_set_a_bit_is_still_published(server: THttpServer):
    plain = _Plain("TFoo")
    assert server.Register("/", plain) is True
    assert _listed(server)["thing"]["_kind"] == "ROOT.TFoo"


def test_a_command_without_an_icon_is_still_a_command(server: THttpServer):
    assert server.RegisterCommand("/Start", "bFillHist=kTRUE;") is True
    assert _listed(server)["Start"] == {
        "_name": "Start", "_kind": "Command", "_title": "command bFillHist=kTRUE;"
    }  # fmt: skip


def test_a_command_that_names_no_item_is_not_published(server: THttpServer):
    assert server.RegisterCommand("/", "bFillHist=kTRUE;", "button") is False
    assert server.RegisterCommand("/Start/Stop", "bFillHist=kTRUE;", "button") is True
    assert _listed(server, "/Start/h.json")["Stop"]["_kind"] == "Command"


def test_a_command_with_an_argument_for_the_browser_is_refused_in_a_sentence(
    server: THttpServer,
):
    with pytest.raises(UnsupportedFeatureError) as refused:
        server.RegisterCommand("/Set", "/hpx/->SetTitle(%arg1%)", "button")
    assert "%arg" in str(refused.value)
    assert "written out" in str(refused.value)


def test_an_item_a_program_fills_with_fields_is_not_an_object(server: THttpServer):
    assert server.CreateItem("/Debug", "debug output") is True
    assert server.CreateItem("", "nothing") is False
    assert server.SetItemField("/Debug", "_kind", "Text") is True
    assert server.GetItemField("/Debug", "_kind") == "Text"
    assert _listed(server)["Debug"] == {
        "_name": "Debug", "_kind": "Text", "_title": "debug output"
    }  # fmt: skip


def test_hiding_an_item_keeps_it_in_the_hierarchy_and_marks_it(server: THttpServer):
    server.CreateItem("/Debug", "debug output")
    assert server.Hide("/Debug") is True
    assert server.GetItemField("/Debug", "_hidden") == "true"
    assert server.Hide("/Debug", False) is True
    assert server.GetItemField("/Debug", "_hidden") is None
    assert server.Hide("/nope") is False


def test_a_field_of_an_item_that_is_not_there_answers_that_it_is_not(server: THttpServer):
    assert server.SetItemField("/nope", "_kind", "Text") is False
    assert server.GetItemField("/nope", "_kind") is None


def test_reading_and_writing_the_servers_own_settings(server: THttpServer):
    assert server.IsReadOnly() is True
    server.SetReadOnly(False)
    assert server.IsReadOnly() is False
    assert server.GetTopName() == "ROOT"
    server.SetTopName("job1")
    assert server.GetTopName() == "job1"
    assert server.ProcessRequests() == 0
    assert server.IsAnyEngine() is True


def test_a_url_of_resources_on_the_disk_is_refused_in_a_sentence(server: THttpServer):
    with pytest.raises(UnsupportedFeatureError) as refused:
        server.AddLocation("/files", "/tmp")
    assert "AddLocation" in str(refused.value)
    assert "only the objects registered with it" in str(refused.value)


# -- the endpoints --------------------------------------------------------------------


def test_an_object_s_item_json_is_its_fields_and_none_of_its_children(server: THttpServer):
    server.Register("/", _histogram())
    document = _document(server, "/hpx/item.json")
    assert document == {
        "_name": "hpx", "_root_version": ROOT_VERSION,
        "_kind": "ROOT.TH1F", "_title": "px dist",
    }  # fmt: skip


def test_an_object_streams_as_the_record_root_s_file_writer_lays_out(server: THttpServer):
    server.Register("/", _histogram())
    status, headers, body = _fetch(server, "/hpx/root.bin")
    assert status == 200
    assert headers["RootClassName"] == "TH1F"
    assert headers["Content-Type"] == "application/x-binary"
    # ROOT's TBufferFile: the record's byte count, then the class's version.
    assert body[:4] == b"\x40\x00\x02\x2a"
    assert len(body) == 558


def test_a_class_root_streams_but_this_writer_cannot_is_refused_by_name(server: THttpServer):
    server.Register("/", ROOT.TObject())
    status, _, body = _fetch(server, "/TObject/root.bin")
    assert status == 501
    assert b"cannot stream a TObject as root.bin" in body


def test_a_method_runs_only_on_a_writable_server(server: THttpServer):
    server.Register("/", _histogram())
    status, _, body = _fetch(server, "/hpx/exe.json?method=GetEntries")
    assert status == 403
    assert b"SetReadOnly(kFALSE)" in body


def test_a_method_s_value_is_answered_as_root_prints_it(server: THttpServer):
    server.SetReadOnly(False)
    server.Register("/", _histogram())
    assert _fetch(server, "/hpx/exe.json?method=GetEntries")[2] == b"6.000000e+00"
    assert _fetch(server, "/hpx/exe.json?method=GetName")[2] == b'"hpx"'


def test_a_methods_arguments_are_the_values_after_it_in_order(server: THttpServer):
    server.SetReadOnly(False)
    histogram = _histogram()
    server.Register("/", histogram)
    assert _fetch(server, "/hpx/exe.json?method=GetBinContent&binx=3")[2] == b"6.000000e+00"
    assert _fetch(server, "/hpx/exe.json?method=GetBinContent&binx=3&compact=3")[2] == (
        b"6.000000e+00"
    )


def test_a_method_that_is_not_named_or_not_there_is_not_answered(server: THttpServer):
    server.SetReadOnly(False)
    server.Register("/", _histogram())
    assert _fetch(server, "/hpx/exe.json")[0] == 404
    assert _fetch(server, "/hpx/exe.json?method=NoSuchMethod")[0] == 404
    assert _fetch(server, "/nope/exe.json?method=GetName")[0] == 404


def test_a_binary_answer_for_a_method_is_refused_with_the_json_to_ask_for(
    server: THttpServer,
):
    server.Register("/", _histogram())
    status, _, body = _fetch(server, "/hpx/exe.bin")
    assert status == 501
    assert b"exe.bin" in body
    assert b"Ask for exe.json" in body


def test_a_registered_command_runs_when_its_own_url_is_fetched(server: THttpServer):
    """The command names a method of a published object, and the histogram it names is
    emptied by the request - which is what a browser's button does."""
    histogram = _histogram()
    server.Register("/", histogram)
    server.RegisterCommand("/ResetHPX", "/hpx/->Reset()", "button")
    assert histogram.GetEntries() == 6
    status, _, body = _fetch(server, "/ResetHPX/cmd.json")
    assert status == 200
    assert body == b"0"
    assert histogram.GetEntries() == 0


def test_a_command_that_is_a_cxx_statement_runs_through_the_interpreter(server: THttpServer):
    server.RegisterCommand("/Seed", "gRandom->SetSeed(7);", "button")
    assert _fetch(server, "/Seed/cmd.json")[2] == b"0"
    assert ROOT.gRandom.GetSeed() == 7


def test_a_command_with_nothing_to_run_it_is_refused_in_a_sentence(
    server: THttpServer, monkeypatch: Any
):
    """A kit with no translator installed cannot run a C++ statement, and says so
    rather than pretending the command ran."""
    monkeypatch.setattr(httpserver, "provider", lambda point: None)
    server.RegisterCommand("/Seed", "gRandom->SetSeed(7);", "button")
    status, _, body = _fetch(server, "/Seed/cmd.json")
    assert status == 501
    assert b"nothing here has registered an interpreter" in body


def test_a_statement_command_goes_to_the_interpreter_as_it_is(
    server: THttpServer, monkeypatch: Any
):
    seen: list[str] = []

    def record(line: str, echo: bool = True) -> None:
        seen.append(line)

    monkeypatch.setattr(httpserver, "provider", lambda point: record)
    server.RegisterCommand("/Fill", "hpx->Fill(1);", "button")
    assert _fetch(server, "/Fill/cmd.json")[2] == b"0"
    assert seen == ["hpx->Fill(1);"]


def test_a_command_whose_object_or_method_is_not_there_did_not_run(server: THttpServer):
    server.RegisterCommand("/Nothing", "/nope/->Reset()", "button")
    server.Register("/", _histogram())
    server.RegisterCommand("/Wrong", "/hpx/->NoSuchMethod()", "button")
    assert _fetch(server, "/Nothing/cmd.json")[2] == b"false"
    assert _fetch(server, "/Wrong/cmd.json")[2] == b"false"


def test_an_item_that_is_not_a_command_is_answered_as_root_answers_it(server: THttpServer):
    server.Register("/", _histogram())
    assert _fetch(server, "/hpx/cmd.json")[2] == b"false"
    assert _fetch(server, "/nope/cmd.json")[2] == b"false"


def test_a_path_that_is_no_endpoint_and_no_object_is_not_found(server: THttpServer):
    server.Register("/", _histogram())
    assert _fetch(server, "/hpx/root.xml")[0] == 404
    assert _fetch(server, "/nope/root.json")[0] == 404
    assert _fetch(server, "/nope/item.json")[0] == 404
    assert _fetch(server, "/nope/h.json")[0] == 404


def test_a_folder_has_no_object_to_write_or_to_stream(server: THttpServer):
    server.Register("/sub", ROOT.TNamed("named", "a named object"))
    assert _fetch(server, "/sub/root.json")[0] == 404
    assert _fetch(server, "/sub/root.bin")[0] == 404


def test_a_method_on_a_folder_is_not_found_either(server: THttpServer):
    server.SetReadOnly(False)
    server.CreateItem("/Debug", "debug output")
    assert _fetch(server, "/Debug/exe.json?method=GetName")[0] == 404


def test_a_request_the_server_answers_without_a_socket_is_the_body_it_would_send(
    server: THttpServer,
):
    server.Register("/", _histogram())
    body = server.ExecuteHttp("/hpx/item.json")
    assert body is not None
    assert json.loads(str(body))["_kind"] == "ROOT.TH1F"
    assert server.ExecuteHttp("/nope/root.json") is None


def test_the_options_a_macro_passes_join_the_ones_in_the_url(server: THttpServer):
    """A macro asks for an object with the options it hands the call, and they are read
    as if they had been in the URL - the later of two of a name winning."""
    server.Register("/", _histogram())
    assert b"\n" not in server.answer("/hpx/root.json", "compact=3").body
    assert server.answer("/hpx/root.json?compact=3", "compact=0").body.startswith(b"{\n")


# -- the page -------------------------------------------------------------------------


def test_the_page_draws_the_hierarchy_from_the_cdn_s_jsroot(server: THttpServer):
    server.SetTopName("job1")
    server.Register("/", _histogram())
    status, headers, body = _fetch(server, "/")
    assert status == 200
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    page = body.decode()
    assert httpserver.JSROOT_DEFAULT in page
    assert '"jsroot": "https://root.cern/js/latest/modules/main.mjs"' in page
    assert '"_name":"job1"' in page


def test_a_newer_jsroot_can_be_named(server: THttpServer):
    server.SetJSROOT("https://jsroot.example.org/latest/")
    assert "https://jsroot.example.org/latest/modules/main.mjs" in _fetch(server, "/")[2].decode()


def test_a_jsroot_location_that_is_not_a_url_is_refused_in_a_sentence(server: THttpServer):
    with pytest.raises(UnsupportedFeatureError) as refused:
        server.SetJSROOT("jsroot.js")
    assert "http or https" in str(refused.value)


def test_a_server_with_no_jsroot_refuses_the_page_rather_than_serving_a_blank_one(
    server: THttpServer,
):
    server.SetJSROOT("")
    status, _, body = _fetch(server, "/")
    assert status == 501
    assert b"SetJSROOT" in body
    assert b"SetDefaultPage" in body


def test_a_page_the_program_wrote_is_served_in_its_place(server: THttpServer, tmp_path: Any):
    page = tmp_path / "online.html"
    page.write_text("<html><body>hello</body></html>")
    server.SetDefaultPage(str(page))
    status, headers, body = _fetch(server, "/")
    assert status == 200
    assert headers["Content-Type"] == "text/html"
    assert body == b"<html><body>hello</body></html>"


def test_a_default_page_that_is_not_there_is_refused_with_its_name(
    server: THttpServer, tmp_path: Any
):
    server.SetDefaultPage(str(tmp_path / "absent.html"))
    status, _, body = _fetch(server, "/")
    assert status == 501
    assert b"absent.html" in body


# -- the socket, and stopping ---------------------------------------------------------


def test_only_get_is_served(server: THttpServer):
    status, _, body = _fetch(server, "/h.json", "POST")
    assert status == 405
    assert b"Only GET" in body


def test_a_head_request_answers_the_headers_and_no_body(server: THttpServer):
    status, headers, body = _fetch(server, "/h.json", "HEAD")
    assert status == 200
    assert int(headers["Content-Length"]) > 0
    assert body == b""


def test_a_stopped_server_is_no_longer_listening(server: THttpServer):
    port = server.GetPort()
    assert server.IsAnyEngine() is True
    server.SetTerminate()
    assert server.IsAnyEngine() is False
    assert server.IsTerminated() is True
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=5).close()


def test_stopping_a_server_twice_is_harmless(server: THttpServer):
    server.SetTerminate()
    server.SetTerminate()
    assert server.IsTerminated() is True


def test_a_port_that_is_already_taken_leaves_the_program_running(
    capsys: pytest.CaptureFixture[str],
):
    """ROOT's own two lines - the engine starting, and the port it could not have - and
    then a server with no engine, whose objects are still registered and still answered
    by hand. A macro that fills histograms publishes them and runs to its end either
    way, which is what a demo with the browser port taken has always done."""
    held = socket.socket()
    try:
        held.bind((LOOPBACK, SYSTEM_CHOSEN))
        held.listen(1)
        port = int(held.getsockname()[1])
        made = THttpServer(f"http:{LOOPBACK}:{port}")
        try:
            said = capsys.readouterr().err
            assert f"Info in <THttpEngine::Create>: Starting HTTP server on port {port}" in said
            # The number ROOT prints there is the C library's EADDRINUSE, which is 48 on a Mac
            # and 98 on Linux, so the platform's own is asserted rather than one machine's.
            assert f"Error in <THttpEngine::Log>: cannot bind to {port}: {errno.EADDRINUSE}" in said
            assert "Address already in use" in said
            assert made.IsAnyEngine() is False
            assert made.GetPort() == 0
            assert made.GetBindAddr() == ""
            assert made.Register("/", _histogram()) is True
            assert json.loads(str(made.ExecuteHttp("/hpx/item.json")))["_kind"] == "ROOT.TH1F"
        finally:
            made.SetTerminate()
        assert made.IsTerminated() is True
    finally:
        held.close()


def test_a_server_that_starts_says_which_port_it_said_it_would_use(
    capsys: pytest.CaptureFixture[str],
):
    with _serve() as made:
        assert f"Starting HTTP server on port {made.GetPort()}" in capsys.readouterr().err


def test_the_loop_ends_when_the_socket_goes_away_under_it():
    """A loop that is asked for a request from a socket something closed answers nothing
    and ends, rather than spinning on a socket that is no longer there."""
    made = _serve()
    httpd = made._httpd
    httpd.server_close()
    httpd.serve()
    made.SetTerminate()


def test_the_interpreter_stops_every_server_that_is_still_listening():
    """A daemon thread cannot be waited for once the interpreter is going, so the socket
    is closed while it is still whole: ``atexit`` stops every server still in the tab."""
    made = _serve()
    port = made.GetPort()
    httpserver._stop_live_servers()
    assert made.IsTerminated() is True
    with pytest.raises(OSError):
        socket.create_connection((LOOPBACK, port), timeout=5).close()


def test_a_server_the_interpreter_is_stopping_does_not_wait_for_its_thread(
    server: THttpServer, monkeypatch: Any
):
    """At exit the waiting is skipped rather than attempted: the thread may not be
    scheduled again, and a join that never ends would hold the program open."""
    waited: list[Any] = []
    monkeypatch.setattr(httpserver.sys, "is_finalizing", lambda: True)
    monkeypatch.setattr(threading.Thread, "join", lambda self, timeout=None: waited.append(timeout))
    server.SetTerminate()
    assert waited == []
    assert server.IsTerminated() is True


def test_a_server_in_a_with_block_is_stopped_at_its_end():
    with _serve() as made:
        assert made.IsAnyEngine() is True
    assert made.IsTerminated() is True


def test_a_server_nobody_holds_any_more_takes_its_socket_with_it():
    """A program that drops its server - ``del serv``, or the end of the function that
    made it - must not leave a port listening."""
    made = _serve()
    port = made.GetPort()
    del made
    gc.collect()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=5).close()


def test_a_request_carried_by_a_thread_whose_server_has_gone_is_answered_no():
    """The socket can hand over one last request between the close and the thread's end,
    and there is no tree to answer it from then."""
    made = _serve()
    httpd = made._httpd
    made.SetTerminate()
    del made
    gc.collect()
    stale = httpd.owner.answer("/h.json")
    assert stale.status == 503
    assert b"has stopped" in stale.body


def test_a_server_that_cannot_stop_again_says_nothing_when_it_is_dropped(monkeypatch: Any):
    """The interpreter is taking modules apart when a program's server is dropped at the
    end of it, so a stop that cannot run there says nothing rather than a traceback."""

    def explode(self: Any) -> None:
        raise RuntimeError("the interpreter is closing")

    made = _serve()
    made.SetTerminate()
    monkeypatch.setattr(THttpServer, "SetTerminate", explode)
    del made
    gc.collect()


def test_two_servers_on_two_ports_answer_each_their_own(server: THttpServer):
    other = _serve()
    try:
        server.Register("/", ROOT.TNamed("here", "this server"))
        other.Register("/", ROOT.TNamed("there", "that server"))
        assert list(_listed(server)) == ["here"]
        assert list(_listed(other)) == ["there"]
    finally:
        other.SetTerminate()
