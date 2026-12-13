"""``TGeoNavigator``, physical nodes, parallel worlds and ``RandomRays``, against ROOT's answers.

``tests/data/geonavigation.C`` follows rays through two small detectors while their volumes are
aligned and prioritised; ``tests/data/geoquestions.C`` asks one thing at a time of a row of slabs.
ROOT 6.40.04 printed the numbers of both on an arm64 Mac, where a product and its sum are
rounded once.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from pyrootsupport import expect
from refmachine import ORACLES_MACHINE
from xrdroot import cint
from xrdroot.errors import UnsupportedFeatureError

#: A number that is not part of a name.
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?(?![\w.])")


def printed(macro: str, capsys: Any) -> tuple[str, str]:
    """What xrdroot prints for a macro of ``tests/data``, and what ROOT did, whose first line
    says which macro it is running."""
    cint.run(DATA / f"{macro}.C", use_cache=False)
    roots = (DATA / f"{macro}-6.40.txt").read_text().partition("\n")[2]
    return capsys.readouterr().out.lstrip("\n"), roots.lstrip("\n")


def agree(ours: str, roots: str) -> None:
    """The same words, and numbers within 1e-11: a ray of a dozen steps through turned volumes
    adds up some hundred roundings of 1e-16 of numbers no greater than 100."""
    assert NUMBER.sub("#", ours) == NUMBER.sub("#", roots)
    mine, theirs = ([float(one) for one in NUMBER.findall(text)] for text in (ours, roots))
    assert mine == pytest.approx(theirs, rel=1e-11, abs=1e-11)


@pytest.mark.usefixtures("fused")
@pytest.mark.parametrize("macro", ["geoquestions", "geonavigation"])
def test_points_rays_and_aligned_volumes_are_where_root_has_them(macro: str, capsys: Any) -> None:
    """To the last digit on the kind of machine ROOT ran on; another's C library may round the
    sine of a turn the other way."""
    ours, roots = printed(macro, capsys)
    if ORACLES_MACHINE:
        assert ours == roots
    agree(ours, roots)


@pytest.mark.usefixtures("unfused")
@pytest.mark.parametrize("macro", ["geoquestions", "geonavigation"])
def test_rounding_twice_as_x86_does_finds_the_same_volumes(macro: str, capsys: Any) -> None:
    agree(*printed(macro, capsys))


def cube() -> Any:
    """A cube of side 20 with a smaller one in the middle."""
    geom = ROOT.TGeoManager("g", "g")
    medium = ROOT.TGeoMedium("air", 1, ROOT.TGeoMaterial("air", 0, 0, 0))
    top = geom.MakeBox("TOP", medium, 10, 10, 10)
    geom.SetTopVolume(top)
    top.AddNode(geom.MakeBox("core", medium, 4, 4, 4), 1)
    geom.CloseGeometry()
    return geom


def test_a_point_and_a_direction_are_given_as_arrays_or_one_by_one() -> None:
    geom = cube()
    navigator = geom.GetCurrentNavigator()
    assert geom.InitTrack([-8, 0, 0], [1, 0, 0]).GetName() == "TOP_1"
    geom.SetCurrentPoint(1, 2, 3)
    geom.SetCurrentDirection([0, 0, 1])
    expect((geom.FindNode().GetName(), "core_1"), (geom.GetCurrentPoint(), [1, 2, 3]),
           (geom.GetCurrentDirection(), [0, 0, 1]),
           (geom.FindNextBoundary().GetName(), "core_1"), (navigator.GetNextNode().GetName(),
           "core_1"), (geom.GetSafeDistance(), 0))  # fmt: skip
    geom.SetStep(0.5)
    geom.SetOutside()
    assert (geom.GetStep(), geom.GetPath()) == (0.5, " ")
    geom.SetOutside(False)
    geom.CdTop()
    geom.CdDown(geom.GetTopVolume().GetNode(0))
    assert geom.GetPath() == "/TOP_1/core_1"


def test_the_node_met_next_is_gone_to_without_moving_the_point() -> None:
    geom = cube()
    geom.InitTrack(-8, 0, 0, 1, 0, 0)
    geom.FindNextBoundary()
    geom.CdNext()
    assert (geom.GetPath(), geom.GetCurrentPoint()) == ("/TOP_1/core_1", [-8, 0, 0])


@pytest.mark.parametrize(
    ("call", "said"),
    [(lambda g: g.AddNavigator(), "one track at a time"),
     (lambda g: g.IsSameLocation(1, 2, 3), "compare what FindNode"),
     (lambda g: g.Step(), "call FindNextBoundaryAndStep"),
     (lambda g: g.FindNormal(), "gives the point it is met at"),
     (lambda g: g.FindNormalFast(), "TGeoManager::FindNormal"),
     (lambda g: g.RandomRays(10, 0, 0, 0, None, True), "leave check_norm false")],
)  # fmt: skip
def test_what_the_navigator_does_not_do_is_refused_by_name(call: Any, said: str) -> None:
    with pytest.raises(UnsupportedFeatureError, match=said):
        call(cube())


def test_a_geometry_without_a_top_volume_has_nowhere_to_navigate() -> None:
    with pytest.raises(UnsupportedFeatureError, match="call TGeoManager::SetTopVolume first"):
        ROOT.TGeoManager("g", "g").FindNode(0, 0, 0)


def test_points_in_stretched_or_divided_volumes_are_refused_and_paths_are_not() -> None:
    geom = cube()
    geom.GetVolume("core").SetFinder(object())
    with pytest.raises(UnsupportedFeatureError, match="The volume core is divided"):
        geom.FindNode(0, 0, 0)
    geom = cube()
    geom.GetTopVolume().AddNode(geom.GetVolume("core"), 2, ROOT.TGeoScale(2, 1, 1))
    with pytest.raises(UnsupportedFeatureError, match="core_2 is placed by a TGeoMatrix that"):
        geom.InitTrack(0, 0, 0, 1, 0, 0)
    assert (geom.cd("/TOP_1/core_2"), geom.GetPath()) == (True, "/TOP_1/core_2")


def test_rays_from_anywhere_are_drawn_where_they_cross_what_is_on_the_screen(
        capsys: Any, monkeypatch: Any) -> None:  # fmt: skip
    """The first two counts were printed by ROOT 6.40.04 from a macro with the loop of
    ``TGeoChecker::RandomRays`` written out for 50 rays, where its own sends 100,000: each start
    is drawn from ``gRandom``, then its direction."""
    from xrdroot.pyroot.geom import rays

    monkeypatch.setattr(rays, "MANY", 50)
    geom = cube()
    ROOT.gRandom.SetSeed(4357)
    geom.RandomRays(0)
    geom.RandomRays(0, 0, 0, 0, "TOP")
    medium = geom.GetVolume("core").GetMedium()
    geom.GetTopVolume().AddNode(geom.MakeBox("rim", medium, 1, 9, 9), 1,
                                ROOT.TGeoTranslation(9, 0, 0))  # fmt: skip
    geom.SetMaxVisNodes(1)  # fewer than there are at the first level, so nothing is painted
    geom.RandomRays(5)
    said = [line for line in capsys.readouterr().out.splitlines() if "segments" in line]
    assert said == [f"number of segments : {count}" for count in (8, 53, 0)]


class Stuck:
    """A navigator whose every step is of no length."""

    def __init__(self) -> None:
        self.steps = 0

    def InitTrack(self, *track: float) -> Any:
        return None

    def GetCurrentPoint(self) -> list[float]:
        return [0.0, 0.0, 0.0]

    def FindNextBoundaryAndStep(self) -> Any:
        self.steps += 1
        return "somewhere"

    def GetStep(self) -> float:
        return 0.0


def test_a_ray_that_goes_nowhere_is_given_up_after_five_steps() -> None:
    from xrdroot.pyroot.geom.rays import _segments

    navigator, drawn = Stuck(), []
    _segments(navigator, (0, 0, 0), (0, 0, 1), lambda node: False, lambda *line: drawn.append(line))
    assert (navigator.steps, drawn) == (6, [])


def test_the_distance_of_what_is_never_met_and_of_what_touches_are_the_shapes_own() -> None:
    assert (ROOT.TGeoShape.Big(), ROOT.TGeoShape.Tolerance()) == (1e30, 1e-10)
