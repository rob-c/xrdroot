"""Tests for multicore executors, synchronisation primitives, canvas BMP/copy, and 3-D OpenGL."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT


class _CopyTracked:
    """Plain class counting copy constructions for ``TThreadedObject[cls]`` tests."""

    copies = 0

    def __init__(self, other: _CopyTracked | None = None) -> None:
        if isinstance(other, _CopyTracked):
            type(self).copies += 1
        self.value = 7 if other is None else other.value


class _CxxTracked:
    """Fake translated C++ class exposing ``_cxx_methods_`` for copy-ctor dispatch."""

    _cxx_methods_ = (("copy",),)
    copies = 0

    def __init__(self, other: _CxxTracked | None = None) -> None:
        if isinstance(other, _CxxTracked):
            type(self).copies += 1


class _Uninspectable:
    """Callable whose signature inspection raises ``ValueError``."""

    @property
    def __signature__(self) -> Any:
        raise ValueError("no signature")

    def __call__(self, x: int) -> int:
        return x + 1


def test_sequential_thread_and_process_executors_support_nullary_and_reduce():
    seq = ROOT.TSequentialExecutor(4)
    assert (seq.GetPoolSize(), seq.Policy()) == (1, ROOT.EExecutionPolicy.kSequential)
    assert seq.Map(lambda: 3, 4) == [3, 3, 3, 3]
    assert seq.Reduce([1, 2, 3], lambda vec: sum(vec)) == 6
    assert seq.Reduce([2, 3, 4], lambda a, b: a + b) == 9
    assert seq.MapReduce(lambda x: x + 1, [0, 1, 2], lambda vec: sum(vec), 2) == 6
    assert seq.MapReduce(lambda x: x + 1, [0, 1], lambda a, b: a + b, lambda v: sum(v) * 10) == 30
    assert ROOT.TThreadExecutor(2).Policy() == ROOT.EExecutionPolicy.kMultiThread


def test_process_executor_handles_nullary_and_uninspectable_callables():
    proc = ROOT.TProcessExecutor(2)
    assert proc.Policy() == ROOT.EExecutionPolicy.kMultiProcess
    assert proc.Map(lambda: 5, 3) == [5, 5, 5]
    assert proc.Map(_Uninspectable(), 4) == [5]
    h1 = ROOT.TH1F("h_red_1", "h", 4, 0.0, 4.0)
    h2 = ROOT.TH1F("h_red_2", "h", 4, 0.0, 4.0)
    h1.Fill(1.5)
    h2.Fill(2.5)
    merged = proc.Reduce([h1, h2])
    assert merged.GetEntries() == 2.0


def test_executor_foreach_handles_nullary_mutable_refs_and_sequences():
    seq = ROOT.TSequentialExecutor()
    hits: list[int] = []
    seq.Foreach(lambda: hits.append(1), 3, 2)
    assert hits == [1, 1, 1]
    seen: list[int] = []
    seq.Foreach(seen.append, [10, 20])
    assert seen == [10, 20]
    buf = [1, 1, 1]

    def set_two(ref: Any) -> None:
        ref.value = 2

    seq.Foreach(set_two, buf)
    assert buf == [2, 2, 2]
    seq_vals: list[int] = []
    seq.Foreach(seq_vals.append, ROOT.TSeq["int"](0, 3))
    assert seq_vals == [0, 1, 2]


def test_internal_executor_dispatches_all_execution_policies():
    default_ex = ROOT.Internal.TExecutor()
    assert (default_ex.Policy(), default_ex.GetPoolSize()) == (ROOT.EExecutionPolicy.kSequential, 1)
    mt_ex = ROOT.ROOT.Internal.TExecutor(ROOT.EExecutionPolicy.kMultiThread, 2)
    assert (mt_ex.Policy(), mt_ex.GetPoolSize()) == (ROOT.EExecutionPolicy.kMultiThread, 2)
    assert mt_ex.Map(lambda x: x * 2, [1, 2]) == [2, 4]
    mp_ex = ROOT.Internal.TExecutor(ROOT.EExecutionPolicy.kMultiProcess)
    assert mp_ex.Policy() == ROOT.EExecutionPolicy.kMultiProcess
    fallback = ROOT.Internal.TExecutor(99)
    assert fallback.Policy() == ROOT.EExecutionPolicy.kSequential


def test_semaphore_wait_trywait_timeout_and_post():
    sem = ROOT.TSemaphore(1)
    assert sem.ClassName() == "TSemaphore"
    assert sem.TryWait() == 0
    assert sem.TryWait() == 1
    assert sem.Wait(5) == 1
    assert sem.Post() == 0
    assert sem.Wait(50) == 0
    assert sem.Post() == 0
    assert sem.Wait() == 0


def test_threaded_object_copy_construction_and_arrow_forwarding():
    _CopyTracked.copies = 0
    orig = _CopyTracked()
    threaded = ROOT.TThreadedObject[_CopyTracked](orig)
    assert _CopyTracked.copies == 1
    assert threaded.value == 7
    with pytest.raises(AttributeError):
        _ = threaded.__nonexistent__
    _CxxTracked.copies = 0
    ROOT.TThreadedObject["_CxxTracked"](_CxxTracked())
    assert _CxxTracked.copies == 1
    assert ROOT.TThreadedObject[_CopyTracked](None).Get().value == 7
    assert ROOT.TThreadedObject[123] is ROOT.TThreadedObject


def test_interpreter_findsym_and_system_redirect_output(tmp_path: Path):
    assert ROOT.gInterpreter.FindSym("ROOT_TImplicitMT_EnableImplicitMT") is ROOT.EnableImplicitMT
    assert ROOT.gInterpreter.FindSym("ROOT_TImplicitMT_DisableImplicitMT") is ROOT.DisableImplicitMT
    assert ROOT.gInterpreter.FindSym("unknown_symbol_name") is None
    assert ROOT.gSystem.RedirectOutput(None) == 0
    first = tmp_path / "first.log"
    second = tmp_path / "second.log"
    try:
        assert ROOT.gSystem.RedirectOutput(str(first), "w") == 0
        print("hello-first")
        assert ROOT.gSystem.RedirectOutput(str(second), "w") == 0
        print("hello-second")
    finally:
        assert ROOT.gSystem.RedirectOutput(None) == 0
    assert "hello-first" in first.read_text(encoding="utf-8")
    assert "hello-second" in second.read_text(encoding="utf-8")


def test_canvas_saves_bmp_and_ttext_copies_attributes(tmp_path: Path):
    src = ROOT.TText(0.25, 0.75, "copied label")
    src.SetTextSize(0.08)
    dst = ROOT.TText()
    src.Copy(dst)
    assert (dst.GetTitle(), dst.GetX(), dst.GetY()) == ("copied label", 0.25, 0.75)
    canvas = ROOT.TCanvas("c_bmp_test", "bmp", 160, 120)
    dst.Draw()
    bmp = tmp_path / "out.bmp"
    canvas.SaveAs(str(bmp))
    assert bmp.read_bytes().startswith(b"BM")
    canvas.Close()


def test_gl_th3_composition_and_th3_fill_random():
    fn = ROOT.TF3("f3_gl_test", "exp(-(x*x + y*y + z*z))", -1.0, 1.0, -1.0, 1.0, -1.0, 1.0)
    zero = ROOT.TF3("f3_zero_test", "0.0", -1.0, 1.0, -1.0, 1.0, -1.0, 1.0)
    h1 = ROOT.TH3F("h3_gl_1", "h1", 4, -1.0, 1.0, 4, -1.0, 1.0, 4, -1.0, 1.0)
    h1.FillRandom("f3_gl_test", 20)
    h1.FillRandom(fn, 10, ROOT.TRandom3(7))
    h1.FillRandom("missing_tf3", 10)
    h1.FillRandom(fn, 0)
    h1.FillRandom(zero, 10)
    assert h1.GetEntries() == 30.0
    h2 = ROOT.TH3F("h3_gl_2", "h2", 4, -1.0, 1.0, 4, -1.0, 1.0, 4, -1.0, 1.0)
    h2.FillRandom(h1, 15)
    assert h2.GetEntries() == 15.0
    comp = ROOT.TGLTH3Composition("comp", "boxes and spheres")
    comp.AddTH3(h1, ROOT.TGLTH3Composition.kBox)
    comp.AddTH3(h2, ROOT.TGLTH3Composition.kSphere)
    assert len(comp.GetHists()) == 2
    canvas = ROOT.TCanvas("c_gl_comp", "gl", 120, 120)
    comp.Draw()
    canvas.Close()


def test_gl_parametric_equation_formula_and_callable_modes():
    eq = ROOT.TGLParametricEquation("plane", "u", "v", "u + v", 0.0, 1.0, 0.0, 2.0)
    assert (eq.GetURange(), eq.GetVRange()) == ((0.0, 1.0), (0.0, 2.0))
    assert eq.EvalVertex(0.5, 1.5) == pytest.approx((0.5, 1.5, 2.0))
    gx, gy, gz = eq.GetMesh(3, 4)
    assert (gx.shape, gy.shape, gz.shape) == ((3, 4), (3, 4), (3, 4))

    def surface(dst: Any, u: float, v: float) -> None:
        dst.SetX(u)
        dst.SetY(v)
        dst.SetZ(u * v)

    cb = ROOT.TGLParametricEquation("prod", surface, 0.0, 2.0, 0.0, 3.0)
    assert cb.EvalVertex(2.0, 3.0) == pytest.approx((2.0, 3.0, 6.0))
    _, _, cz = cb.GetMesh(2, 2)
    assert np.allclose(cz, np.array([[0.0, 0.0], [0.0, 6.0]]))
    canvas = ROOT.TCanvas("c_gl_param", "gl", 120, 120)
    cb.Draw()
    canvas.Close()
    with pytest.raises(TypeError, match="TGLParametricEquation expects"):
        ROOT.TGLParametricEquation("bad", "u")
