"""The file's ``StreamerInfo`` record, worked out once for a set of classes.

A file states what its classes look like at ``Write`` and again at its close, and a program
that writes a thousand files of the same branches states the very same record a thousand
times over. The bytes are kept, then - which is only safe because what decides them is
entirely in the key: the classes and the order they were met in, which of them a tree
branches, the length of the key in front of the record, the descriptions carried from other
files, and how many classes ROOT's own tables describe at the time.
"""

from __future__ import annotations

import pytest

from xrdroot import writer
from xrdroot.winfo import INFOS


@pytest.fixture(autouse=True)
def _an_empty_cache(monkeypatch):
    """Each test starts with no record kept and a budget big enough to keep one."""
    monkeypatch.setattr(writer, "_STREAMER_RECORDS", {})
    monkeypatch.setattr(writer, "_streamer_record_size", 0)


def _record(used: dict[str, None], **rest) -> bytes:
    return writer._streamers(used, **rest)


def test_a_record_of_the_same_classes_is_worked_out_once_and_handed_out_twice(monkeypatch):
    walked: list[int] = []
    real = writer._closure

    def counted(*args):
        walked.append(1)
        return real(*args)

    monkeypatch.setattr(writer, "_closure", counted)
    first = _record({"TH1F": None})
    second = _record({"TH1F": None})
    assert first == second
    assert len(walked) == 1


def test_a_record_worked_out_without_the_cache_is_the_one_it_hands_out(monkeypatch):
    """The bytes a cache hit answers with are the bytes the work itself answers with."""
    used = {"TH1F": None, "TNamed": None}
    built = _record(used)
    monkeypatch.setattr(writer, "_STREAMER_RECORDS", {})
    assert _record(used) == built


def test_a_class_new_to_root_s_tables_is_described_by_the_next_record(monkeypatch):
    """A part of the kit adds its own class to ``INFOS`` when it is imported, and a record
    built before that names fewer classes than the same call would name now."""
    walked: list[int] = []
    real = writer._closure

    def counted(*args):
        walked.append(1)
        return real(*args)

    monkeypatch.setattr(writer, "_closure", counted)
    assert b"C6::Later" not in _record({"TH1F": None})
    monkeypatch.setitem(INFOS, "C6::Later", (0x12345678, 1, ()))
    assert b"C6::Later" in _record({"TH1F": None, "C6::Later": None})
    assert len(walked) == 2


def test_two_vintages_carried_from_other_files_do_not_share_one_record():
    """A record names the classes carried into it, so two descriptions of one class at one
    version are two records however alike their lengths are."""
    first = _record({"TH1F": None}, carried={("C6::Carried", 1): b"\x01\x02\x03\x04"})
    second = _record({"TH1F": None}, carried={("C6::Carried", 1): b"\x01\x02\x03\x05"})
    assert first != second


def test_a_record_too_big_for_the_budget_is_handed_out_and_never_kept(monkeypatch):
    monkeypatch.setattr(writer, "STREAMER_RECORD_BYTES", 0)
    first = _record({"TH1F": None})
    assert writer._STREAMER_RECORDS == {}
    assert first == _record({"TH1F": None})


def test_the_oldest_record_leaves_when_the_budget_is_spent():
    """A spent budget loses the record first met, and never the one just worked out."""
    three = sum(len(_record({name: None})) for name in ("TH1F", "TH2F", "TH3F"))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(writer, "STREAMER_RECORD_BYTES", three)
        writer._STREAMER_RECORDS.clear()
        writer._streamer_record_size = 0
        for name in ("TH1F", "TH2F", "TH3F"):
            _record({name: None})
        assert len(writer._STREAMER_RECORDS) == 3
        _record({"TProfile": None})
    met = [key[1] for key in writer._STREAMER_RECORDS]
    assert ("TH1F",) not in met
    assert met[-1] == ("TProfile",)
    assert writer._streamer_record_size <= three
