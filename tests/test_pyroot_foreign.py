"""Names that stand on somebody else's program say what they would need."""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot import UnsupportedFeatureError


def test_roots_r_interface_says_that_it_needs_an_r_interpreter() -> None:
    with pytest.raises(UnsupportedFeatureError, match="TRInterface runs an R interpreter"):
        ROOT.R.TRInterface.Instance()
    assert not hasattr(ROOT.R, "__len__")


def test_an_mpi_file_says_how_to_do_without_one() -> None:
    with pytest.raises(UnsupportedFeatureError, match=r"no MPI .*hadd"):
        ROOT.TMPIFile("all.root", "RECREATE", 2)


def test_there_is_no_converter_to_vecgeom_as_in_a_root_built_without_it(capfd: Any) -> None:
    assert ROOT.TVirtualGeoConverter.Instance(ROOT.gGeoManager) is None
    assert "VecGeom is not here" in capfd.readouterr().err
