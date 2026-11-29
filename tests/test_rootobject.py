"""``TObjectBase``: the bookkeeping half of ``TObject``, which lives below ``pyroot``."""

from __future__ import annotations

import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.rootobject import BITS, TObjectBase


def test_the_base_answers_root_s_bookkeeping_without_needing_anything_above_it():
    made = TObjectBase()
    assert (made.ClassName(), made.Class_Name(), made.Class_Version()) == (
        "TObjectBase", "TObjectBase", 1)
    assert made.InheritsFrom("TObject") is True
    assert made.InheritsFrom("TPad") is False
    assert made.DistancetoPrimitive(1, 1) == 9999
    assert made.Read() == 0
    assert (made.IsDestructed(), made.IsOnHeap(), made.IsSortable()) == (False, True, False)
    assert made.HandleTimer() is False


def test_the_hash_is_the_name_s_and_nothing_here_is_inconsistent():
    made = TObjectBase()
    assert made.Hash() == hash("TObjectBase")
    assert made.CheckedHash() == made.Hash()
    assert made.HasInconsistentHash() is False
    assert made.Dictionary() is None


def test_the_files_a_class_came_from_are_not_known_to_a_translation():
    made = TObjectBase()
    assert (made.DeclFileName(), made.ImplFileName()) == ("", "")
    assert (made.DeclFileLine(), made.ImplFileLine()) == (0, 0)


def test_the_drawing_option_and_the_destructor_flag_are_remembered():
    made = TObjectBase()
    assert (made.GetOption(), made.GetDrawOption()) == ("", "")
    made.SetOption("hist")
    assert made.GetOption() == "hist"
    made.SetDrawOption("e1")
    assert made.GetDrawOption() == "e1"
    assert made.GetDtorOnly() is False
    made.SetDtorOnly(1)
    assert made.GetDtorOnly() is True


def test_the_no_ops_answer_nothing_as_root_s_do_without_a_window():
    made = TObjectBase()
    for quiet in (made.Browse, made.Inspect, made.DrawClass, made.UseCurrentStyle,
                  made.Execute, made.ExecuteEvent, made.Notify, made.Clear,
                  made.ShowMembers, made.StreamerNVirtual):  # fmt: skip
        assert quiet() is None
    assert made.MayNotUse("Paint") is None
    assert made.Obsolete("Paint") is None


def test_a_fatal_abstract_or_system_call_refuses_in_a_sentence():
    made = TObjectBase()
    with pytest.raises(UnsupportedFeatureError, match="is fatal in ROOT"):
        made.Fatal("Paint", "no canvas")
    with pytest.raises(UnsupportedFeatureError, match="is fatal in ROOT"):
        made.Fatal("Paint", "no %s", "canvas")
    with pytest.raises(UnsupportedFeatureError, match="is abstract in ROOT"):
        made.AbstractMethod("Paint")
    with pytest.raises(UnsupportedFeatureError, match="reports a system error"):
        made.SysError("Paint", "no display")
    with pytest.raises(UnsupportedFeatureError, match="reports a system error"):
        made.SysError("Paint", "no %s", "display")


def test_a_hash_follows_the_name_a_class_gives_itself():
    class Named(TObjectBase):
        def GetName(self) -> str:
            return "named"

    assert Named().Hash() == hash("named")


def test_the_status_bits_are_root_s_own_numbers():
    assert BITS["kCanDelete"] == 1
    assert BITS["kZombie"] == 0x04000000
    assert BITS["kIsOnHeap"] == 0x01000000
