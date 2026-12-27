"""The suite's fixtures put ROOT's shared process state back after every test.

``gStyle``, the current directory and file, the list of open files and the PDG
table are singletons in a session, as they are in ROOT; a test that changes one
must not change what the next one sees.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT


def _conftest(name: str) -> Any:
    """The suite's fixture called ``name``, loaded from this tree's ``conftest.py``."""
    spec = importlib.util.spec_from_file_location(
        "_shared_state_conftest", Path(__file__).with_name("conftest.py")
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, name).__wrapped__


def _finish(restored: Any) -> None:
    """Run the fixture's teardown to the end."""
    with pytest.raises(StopIteration):
        next(restored)


def test_a_style_a_test_changes_is_put_back() -> None:
    """Both the current style and every field a test changed are what they were."""
    from xrdroot.pyroot.graphics import style

    restored = _conftest("_fresh_graphics_style")()
    next(restored)
    current = style.current_style()
    was_fill = style.gStyle.GetFrameFillStyle()
    try:
        style.gStyle.SetFrameFillStyle(0)
        style.set_style("Plain")
        style.gStyle.SetOptStat(0)
    finally:
        _finish(restored)
    assert style.current_style() is current
    assert style.gStyle.GetFrameFillStyle() == was_fill


def test_a_histogram_buffer_size_a_test_sets_is_put_back() -> None:
    """``TH1::SetDefaultBufferSize`` is process-wide: each test starts at a thousand again."""
    from xrdroot import extending
    from xrdroot.pyroot.core import histgrowth

    restored = _conftest("_fresh_histogram_buffer")()
    next(restored)
    try:
        histgrowth.set_default_buffer(400)
        assert extending.DEFAULT_BUFFER == [400]
    finally:
        _finish(restored)
    assert extending.DEFAULT_BUFFER == [1000]


def test_the_histogram_buffer_fixture_ignores_a_process_without_extending(monkeypatch: Any) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "xrdroot.extending", None)
    restored = _conftest("_fresh_histogram_buffer")()
    next(restored)
    _finish(restored)


def test_a_file_a_test_leaves_open_is_closed_and_no_longer_gfile(tmp_path: Path) -> None:
    """An unclosed file is closed, taken out of ``gROOT``'s list and no longer ``gFile``."""
    from xrdroot.pyroot.core import directories
    from xrdroot.pyroot.core.troot import gROOT

    restored = _conftest("_no_directory_objects")()
    next(restored)
    file = ROOT.TFile(str(tmp_path / "left-open.root"), "RECREATE")
    try:
        assert directories.current_file() is file
        assert any(held is file for held in gROOT.GetListOfFiles())
    finally:
        _finish(restored)
    try:
        assert directories.current_file() is None
        assert not any(held is file for held in gROOT.GetListOfFiles())
    finally:
        file.Close()


def test_the_line_processor_fixture_starts_and_ends_each_test_without_one() -> None:
    from xrdroot.pyroot.core import troot

    troot.set_line_processor(lambda line: 1)
    try:
        restored = _conftest("_no_installed_line_processor")()
        next(restored)
        assert troot._PROCESSOR == []
        troot.set_line_processor(lambda line: 2)
        _finish(restored)
        assert troot._PROCESSOR == []
    finally:
        troot.set_line_processor(None)


def test_the_line_processor_fixture_ignores_a_process_without_troot(monkeypatch: Any) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "xrdroot.pyroot.core.troot", None)
    restored = _conftest("_no_installed_line_processor")()
    next(restored)
    _finish(restored)


def test_a_particle_a_test_adds_is_taken_out_of_the_one_table() -> None:
    """A particle added to ``TDatabasePDG::Instance()`` is not there for the next test."""
    from xrdroot.pyroot.particles import TDatabasePDG

    restored = _conftest("_fresh_particle_table")()
    next(restored)
    table = TDatabasePDG.Instance()
    try:
        assert table.GetParticle(9000123) is None
        table.AddParticle("leak", "leak", 1.0, True, 0.0, 0.0, "Meson", 9000123)
        assert table.GetParticle(9000123) is not None
    finally:
        _finish(restored)
    fresh = TDatabasePDG.Instance()
    assert fresh.GetParticle(9000123) is None
    assert len(fresh.ParticleList()) == 523


def test_a_session_unit_a_test_used_is_emptied_for_the_next() -> None:
    from xrdroot.pycint.interactive import lines

    lines._UNITS[:] = [object()]
    try:
        restored = _conftest("_no_session_unit")()
        next(restored)
        _finish(restored)
        assert lines._UNITS == []
    finally:
        lines._UNITS.clear()


def test_the_session_unit_fixture_ignores_a_process_without_the_prompt_module(
    monkeypatch: Any,
) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "xrdroot.pycint.interactive.lines", None)
    restored = _conftest("_no_session_unit")()
    next(restored)
    _finish(restored)


def test_a_fitter_a_test_left_is_forgotten_for_the_next() -> None:
    """The latest fit and the minimiser named are a fresh session's for the next test."""
    from xrdroot.pyroot.core import fitters

    saved, saved_default = dict(fitters.LATEST), fitters.TVirtualFitter._default
    try:
        fitters.LATEST.update(result=object(), fitter=fitters.TBackCompFitter(object()), room=25)
        fitters.TVirtualFitter._default = "Minuit2"
        restored = _conftest("_fresh_fitter_state")()
        next(restored)
        assert fitters.LATEST == {"result": None, "fitter": None, "room": 0}
        assert fitters.TVirtualFitter._default == ""
        assert fitters.TVirtualFitter.GetFitter() is None
        fitters.LATEST.update(result=object(), fitter=object(), room=4)
        fitters.TVirtualFitter._default = "Minuit"
        _finish(restored)
        assert fitters.LATEST == {"result": None, "fitter": None, "room": 0}
        assert fitters.TVirtualFitter._default == ""
        assert isinstance(fitters.TVirtualFitter.Fitter(None, 3), fitters.TFitter)
    finally:
        fitters.LATEST.clear()
        fitters.LATEST.update(saved)
        fitters.TVirtualFitter._default = saved_default


def test_the_fitter_fixture_ignores_a_process_without_the_fitting_module(monkeypatch: Any) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "xrdroot.pyroot.core.fitters", None)
    restored = _conftest("_fresh_fitter_state")()
    next(restored)
    _finish(restored)
