"""``TParallelMergingFile``: a file in memory, uploaded to the server that merges it.

The server here is a ``TServerSocket`` on a loopback port the system chose, served in a
thread as ROOT's ``testParallelMergingFile.cxx`` serves it; ``parallelMergeClient.C`` was
run against ROOT 6.40's own ``parallelMergeServer.C`` besides.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.pyroot.core.mergingfile import server_named
from xrdroot.pyroot.core.net import ESocketBindOption, TServerSocket


class _Server:
    """Takes one client, and what it uploads: each file merged into ``out`` as it arrives."""

    def __init__(self, greet: Callable[[Any], None], out: str) -> None:
        self.listening = TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
        self.url = f"part.root?pmerge=localhost:{self.listening.GetLocalPort()}"
        self.greet, self.out = greet, out
        self.said: list[Any] = []
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        client = self.listening.Accept(timeout=20)
        self.greet(client)
        while (message := client.Recv()) is not None:
            if message.What() == ROOT.kMESS_STRING:
                self.said.append(message.ReadString())
                continue
            self.said.append((message.ReadInt(), str(message.ReadTString())))
            data = message.Buffer() + (message.Length() + 8)
            assert message.ReadLong64() == len(data)
            with open(f"{self.out}.{len(self.said)}", "wb") as file:
                file.write(data)
        client.Close()

    def done(self) -> list[Any]:
        self._thread.join(20)
        self.listening.Close()
        return self.said


def _greeted(client: Any) -> None:
    client.Send(3, 0)
    client.Send(1, 1)


@pytest.fixture
def server(tmp_path) -> Iterator[_Server]:
    made = _Server(_greeted, str(tmp_path / "got"))
    yield made
    made.listening.Close()


@pytest.mark.parametrize(
    ("options", "server"),
    [
        ("", ("localhost", "1095")),
        ("pmerge", ("localhost", "1095")),
        ("filetype=x&pmerge=there:12", ("there", "12")),
        ("pmerge=there", ("there", "1095")),
        ("pmerge=/tmp/socket", ("/tmp/socket",)),
    ],
)
def test_the_files_name_says_where_the_server_is_and_roots_port_is_the_default(options, server):
    assert server_named(options) == server


def test_each_write_sends_the_file_and_begins_it_again_with_its_trees_emptied(
    server, tmp_path, capfd
):
    file = ROOT.TFile.Open(server.url, "RECREATE")
    expect(
        ((file.ClassName(), file.GetName()), ("TParallelMergingFile", "part.root")),
        (file.GetServerIdx(), -1),
    )
    histogram = ROOT.TH1F("h", "h", 4, 0, 4)
    value = np.zeros(1, dtype=np.int32)
    tree = ROOT.TTree("t", "t")
    tree.Branch("x", value, "x/I")
    for value[0] in range(3):
        histogram.Fill(value[0])
        tree.Fill()
        assert file.Write() > 0
    expect((file.GetServerIdx(), 3), (tree.GetEntries(), 0), (file.OpenConnection(), True))
    file.Close()
    expect((file.GetServerIdx(), -1), (server.done(), [(3, "part.root")] * 3 + ["Finished"]))
    for at in range(3):
        with xrdroot.open_root(str(tmp_path / f"got.{at + 1}")) as sent:
            # the tree's entries once each, and the histogram whole every time, as ROOT's are
            expect((sent["t"]["x"].array().tolist(), [at]), (sent["h"].values().sum(), at + 1))
    assert "Connected to fastMergeServer version 1 with index 3" in capfd.readouterr().err


def test_an_rntuple_finished_in_the_file_is_sent_then_and_there(server, tmp_path):
    file = ROOT.TFile.Open(server.url, "RECREATE")
    for at in range(2):
        model = ROOT.RNTupleModel.Create()
        field = model.MakeField["int"]("n")
        writer = ROOT.RNTupleWriter.Append(model, "ntpl", file)
        field.value = at
        writer.Fill()
        writer.reset()
    file.Close()
    server.done()
    merger = ROOT.TFileMerger(False, False)
    merger.SetMergeOptions(ROOT.TString("rntuple.MergingMode=Union"))
    assert merger.GetMergeOptions() == "rntuple.MergingMode=Union"
    merger.OutputFile(str(tmp_path / "all.root"), "RECREATE")
    for at in range(2):
        merger.AddFile(str(tmp_path / f"got.{at + 1}"))
        assert merger.PartialMerge(merger.kAllIncremental)
    with xrdroot.open_root(str(tmp_path / "all.root")) as merged:
        assert merged["ntpl"]["n"].array().tolist() == [0, 1]


def test_a_server_that_is_not_there_is_roots_error_and_nothing_is_lost(capfd):
    closed = TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    port = closed.GetLocalPort()
    closed.Close()
    file = ROOT.TFile.Open(f"part.root?pmerge=127.0.0.1:{port}", "RECREATE")
    ROOT.TH1F("h", "h", 4, 0, 4).Write()
    expect((file.UploadAndReset(), False), (file.GetListOfKeys().GetSize(), 1))
    file.Close()
    assert f"Could not contact the server 127.0.0.1:{port}" in capfd.readouterr().err


def test_a_server_that_greets_a_client_some_other_way_is_left(tmp_path, capfd):
    other = _Server(lambda client: (client.Send("hello"), client.Close()), str(tmp_path / "got"))
    file = ROOT.TFile.Open(other.url, "RECREATE")
    expect((file.UploadAndReset(), False), (file.GetServerIdx(), -1))
    file.Close()
    assert "Unexpected server message from localhost:" in capfd.readouterr().err
    other.done()


def test_an_upload_to_a_server_that_has_gone_fails_and_keeps_what_was_written(
    server, monkeypatch, capfd
):
    file = ROOT.TFile.Open(server.url, "RECREATE")
    assert file.OpenConnection() is True
    ROOT.TH1F("h", "h", 4, 0, 4).Write()
    monkeypatch.setattr(type(file._socket), "Send", lambda *_: -1)
    expect((file.UploadAndReset(), False), (file.GetListOfKeys().GetSize(), 1))
    assert "Upload to the merging server failed with -1" in capfd.readouterr().err
    file.Close()
