"""What every test of :mod:`xrdroot.pyroot` starts from: a clean ROOT session.

ROOT's session is global - the current directory, the objects in memory,
the files open, the functions made - so each test gets it emptied before and
after, and runs in a directory of its own for the files it writes.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import directories, files, fitters, hooks, reflection
from xrdroot.pyroot.graphics import pads
from xrdroot.pyroot.trees.branches import TRefTable


def expect(*checks: tuple[Any, Any]) -> None:
    """Each check a ``(found, wanted)`` pair; every one compared, and every failure reported.

    A test of ROOT's API asks many small questions of one object; one call
    with a pair per question keeps them together as a table, and says all
    that is wrong at once rather than the first.
    """
    failed = [f"check {at}: {found!r} != {wanted!r}" for at, (found, wanted) in enumerate(checks)
              if not found == wanted]  # fmt: skip
    if failed:
        raise AssertionError("; ".join(failed))


def fresh(tmp_path: Any) -> Iterator[None]:
    """Run a test in ``tmp_path`` with nothing open, nothing in memory, nothing drawn."""
    here = os.getcwd()
    installed = hooks._installed[0]
    os.chdir(tmp_path)
    _reset()
    try:
        yield
    finally:
        _reset()
        hooks.set_draw_hook(installed)
        os.chdir(here)


def _reset() -> None:
    for opened in list(files._OPEN.values()):
        opened.Close()
    reflection.FILE_INFOS.clear()  # the layouts the session's files described
    # What ROOT's lists hold past its memory: a canvas another test left open - and gPad on
    # it - answers gROOT->FindObject for whatever it drew, a geometry for its volumes, and
    # thread safety makes the current directory one per thread for the rest of the process.
    for canvas in list(pads.CANVASES):
        canvas.Close()
    pads.CANVASES.clear()
    pads.set_current(None)
    ROOT.gROOT.GetListOfGeometries().Clear()
    ROOT.gROOT.GetListOfSpecials().Clear()
    directories._THREADED.clear()
    ROOT.gROOT.Reset()
    ROOT.gROOT.GetListOfFunctions().Clear()
    ROOT.gROOT.GetListOfFiles().Clear()
    ROOT.gROOT.SetBatch(True)
    directories._CURRENT.clear()
    # The tree a reference reads its entry from: one left over from another test is not this one's.
    TRefTable._tree, TRefTable._filed = None, None
    TRefTable._kept.clear()
    hooks.set_draw_hook(None)
    hooks.DRAWN.clear()
    ROOT.TH1.AddDirectory(True)
    ROOT.TH1.SetDefaultSumw2(False)
    ROOT.TH1.SetDefaultBufferSize(1000)  # TH1::fgBufferSize, which a test may have changed
    # TTree::fgMaxTreeSize is the session's too: a test that lowers it would leave the next
    # one reading a limit it never set.
    ROOT.TTree.SetMaxTreeSize(ROOT.TTree.kMaxTreeSize)
    ROOT.gRandom.SetSeed(4357)
    # The include path is the process's: a relative ``-Iinc`` a ``.I inc`` left behind would
    # find the next test's own ``inc/`` files through its working directory.
    ROOT.gSystem.SetIncludePath("")
    ROOT.__dict__.pop("gErrorIgnoreLevel", None)
    ROOT.gErrorIgnoreLevel = ROOT.kUnset
    fitters.LATEST.update(result=None, fitter=None, room=0)
