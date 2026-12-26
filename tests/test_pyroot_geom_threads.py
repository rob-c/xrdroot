"""``TGeoManager``'s lifetime, thread count and per-thread navigators.

ROOT deletes the geometry already current when another one is made, keeps one navigator
array per thread once ``SetMaxThreads`` has made a geometry multi-threaded, and has the
overlap check follow the implicit-MT pool. The numbers and messages here are ROOT
6.40.04's own.
"""

from __future__ import annotations

import threading
from typing import Any

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401
from xrdroot.pycint.runtime.adapters import delete


def _box(name: str = "g") -> Any:
    """A closed geometry with one top box."""
    geom = ROOT.TGeoManager(name, "threads")
    medium = ROOT.TGeoMedium("air", 1, ROOT.TGeoMaterial("air", 0, 0, 0))
    top = geom.MakeBox("TOP", medium, 10, 10, 10)
    geom.SetTopVolume(top)
    geom.CloseGeometry()
    return geom


def test_making_a_geometry_over_a_current_one_says_which_it_deletes(capsys: Any) -> None:
    first = ROOT.TGeoManager("first", "one")
    second = ROOT.TGeoManager("second", "two")
    assert capsys.readouterr().err == (
        "Info in <TGeoManager::TGeoManager>: Geometry first, one created\n"
        "Warning in <TGeoManager::Init>: Deleting previous geometry: first/one\n"
        "Info in <TGeoManager::TGeoManager>: Geometry second, two created\n"
    )
    assert ROOT.gROOT.GetListOfGeometries().GetEntries() == 1
    assert ROOT.gGeoManager == second
    delete(first)
    assert ROOT.gGeoManager == second
    delete(second)
    assert not ROOT.gGeoManager
    assert ROOT.gROOT.GetListOfGeometries().GetEntries() == 0
    delete(second)


def test_max_threads_needs_a_closed_geometry_and_then_makes_it_threaded(
        capsys: Any) -> None:  # fmt: skip
    geom = ROOT.TGeoManager("g", "g")
    geom.SetMaxThreads(2)
    assert (geom.GetMaxThreads(), geom.IsMultiThread()) == (-1, False)
    assert "Cannot set maximum number of threads before closing the geometry" in (
        capsys.readouterr().err
    )
    medium = ROOT.TGeoMedium("air", 1, ROOT.TGeoMaterial("air", 0, 0, 0))
    top = geom.MakeBox("TOP", medium, 10, 10, 10)
    geom.SetTopVolume(top)
    geom.CloseGeometry()
    capsys.readouterr()
    geom.SetMaxThreads(2)
    assert (geom.GetMaxThreads(), geom.IsMultiThread()) == (2, True)
    geom.SetMaxThreads(-1)
    assert (geom.GetMaxThreads(), geom.IsMultiThread()) == (-1, True)


def test_a_single_threaded_geometries_first_navigator_is_its_guide() -> None:
    geom = _box()
    assert geom.GetListOfNavigators() is None
    first = geom.AddNavigator()
    assert geom.GetCurrentNavigator() is first
    array = geom.GetListOfNavigators()
    assert array is not None
    assert array.GetCurrentNavigator() is first
    assert array.GetEntriesFast() == 1


def test_a_second_navigator_is_made_current_without_changing_the_guide() -> None:
    geom = _box()
    first = geom.AddNavigator()
    second = geom.AddNavigator()
    assert second is not first
    assert geom.GetCurrentNavigator() is first
    assert geom.GetListOfNavigators().GetCurrentNavigator() is second


def test_a_single_threaded_geometry_selects_each_of_its_navigators(capsys: Any) -> None:
    geom = _box()
    first = geom.AddNavigator()
    second = geom.AddNavigator()
    assert geom.SetCurrentNavigator(1) is True
    assert geom.GetCurrentNavigator() is second
    assert geom.SetCurrentNavigator(0) is True
    assert geom.GetCurrentNavigator() is first
    assert geom.SetCurrentNavigator(9) is False
    assert "Navigator 9 not existing for this thread" in capsys.readouterr().err


def test_a_thread_that_never_asked_for_a_navigator_has_none_to_select(capsys: Any) -> None:
    geom = _box()
    geom.GetCurrentNavigator()
    answer: list[Any] = []

    def ask() -> None:
        answer.append(geom.GetListOfNavigators())
        answer.append(geom.SetCurrentNavigator(0))

    worker = threading.Thread(target=ask)
    worker.start()
    worker.join()
    assert answer == [None, False]
    assert "No navigator defined for this thread" in capsys.readouterr().err


def test_workers_get_their_own_navigator_arrays_when_the_geometry_is_multi_threaded() -> None:
    geom = _box()
    geom.SetMaxThreads(4)
    main = geom.GetCurrentNavigator()
    assert geom.GetCurrentNavigator() is main
    main_array = geom.GetListOfNavigators()
    assert main_array is not None and main_array.GetCurrentNavigator() is main
    seen: list[tuple[bool, bool, bool, bool, bool]] = []

    def work() -> None:
        first = geom.AddNavigator()
        current = geom.GetCurrentNavigator()
        second = geom.AddNavigator()
        chosen = geom.SetCurrentNavigator(0)
        seen.append((first is current, second is not current, chosen,
                     geom.GetCurrentNavigator() is first,
                     geom.GetListOfNavigators() is not main_array))  # fmt: skip

    worker = threading.Thread(target=work)
    worker.start()
    worker.join()
    assert seen == [(True, True, True, True, True)]


def test_pushed_paths_are_counted_as_the_navigators_stack_level() -> None:
    geom = _box()
    geom.InitTrack(0, 0, -30, 0, 0, 1)
    assert geom.GetStackLevel() == 0
    assert geom.PushPath() == 1
    assert geom.GetStackLevel() == 1
    geom.PopPath()
    assert geom.GetStackLevel() == 0


def test_an_overlap_check_follows_the_implicit_mt_pool(capsys: Any) -> None:
    geom = _box()
    geom.CheckOverlaps(0.001)
    assert ("--- checking candidates with 1 threads "
            "(use ROOT::EnableImplicitMT(N) to change)...") in capsys.readouterr().err  # fmt: skip
    ROOT.EnableImplicitMT(2)
    try:
        geom.CheckOverlaps(0.001)
        assert "--- checking candidates with 2 threads..." in capsys.readouterr().err
        assert (geom.GetMaxThreads(), geom.IsMultiThread()) == (2, True)
        array = geom.GetListOfNavigators()
        assert array is not None
        assert array.GetCurrentNavigator() is geom.GetCurrentNavigator()
    finally:
        ROOT.DisableImplicitMT()
