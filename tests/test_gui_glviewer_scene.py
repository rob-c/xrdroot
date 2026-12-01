"""The 3-D viewer's scene as plain data: pieces packed for the page, ROOT's cameras, the
panel's clips, and the page's console events - everything that needs no window."""

from __future__ import annotations

import base64
import json

import numpy as np
import pytest

from xrdroot.geom.mesh import Mesh
from xrdroot.gui.glviewer import CAMERAS, Piece, camera_data, scene_data
from xrdroot.gui.glviewer.bridge import PREFIX, parsed
from xrdroot.gui.glviewer.panel import (
    AXES_NAMES,
    CAMERA_NAMES,
    CLIP_NAMES,
    STYLE_NAMES,
    _dark,
    clip_of,
)


def _cube(centre: tuple[float, float, float] = (0.0, 0.0, 0.0), half: float = 1.0) -> Mesh:
    corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return Mesh(corners * half + np.asarray(centre), faces)


def _unpacked(text: str, kind: object) -> np.ndarray:
    return np.frombuffer(base64.b64decode(text), dtype=kind)


def test_a_piece_goes_to_the_page_as_packed_points_triangles_and_edges() -> None:
    cube = _cube((10.0, 0.0, 0.0))
    data = scene_data([Piece("TOP/BOX_1", cube, (1.0, 0.5, 0.0), 0.4, 2, {"volume": "BOX"})])
    piece = data["pieces"][0]
    assert (piece["id"], piece["path"], piece["colour"]) == (0, "TOP/BOX_1", "#ff8000")
    assert (piece["opacity"], piece["depth"], piece["details"]) == (0.4, 2, {"volume": "BOX"})
    assert piece["centre"] == [10.0, 0.0, 0.0]
    assert np.allclose(_unpacked(piece["p"], np.float32).reshape(-1, 3), cube.points)
    assert np.array_equal(_unpacked(piece["t"], np.int32).reshape(-1, 3), cube.triangles())
    assert np.array_equal(_unpacked(piece["e"], np.int32).reshape(-1, 2), cube.edges())
    assert (data["lo"], data["hi"]) == ([9.0, -1.0, -1.0], [11.0, 1.0, 1.0])
    json.dumps(data)  # the page is sent it as JSON


def test_a_scene_takes_in_every_piece_and_leaves_out_empty_ones() -> None:
    empty = Mesh(np.zeros((0, 3)), [])
    grey = (0.5, 0.5, 0.5)
    data = scene_data([Piece("A", _cube((-5.0, 0, 0)), grey), Piece("E", empty, grey),
                       Piece("B", _cube((5.0, 0, 0), 2.0), grey)])  # fmt: skip
    assert [piece["path"] for piece in data["pieces"]] == ["A", "B"]
    assert [piece["id"] for piece in data["pieces"]] == [0, 1]
    assert (data["lo"], data["hi"]) == ([-6.0, -2.0, -2.0], [7.0, 2.0, 2.0])


def test_an_empty_scene_fills_a_unit_box() -> None:
    assert scene_data([]) == {"pieces": [], "lo": [-1.0] * 3, "hi": [1.0] * 3}


def test_a_colour_out_of_range_is_held_to_it() -> None:
    assert scene_data([Piece("A", _cube(), (1.5, -0.2, 0.5))])["pieces"][0]["colour"] == "#ff0080"


def test_the_cameras_are_rooted_in_tglviewers_eleven_in_their_order() -> None:
    names = [name for name, *_rest in CAMERAS]
    assert names[0] == "kCameraPerspXOZ" and names[3] == "kCameraOrthoXOY"
    assert names[-1] == "kCameraOrthoZnOX" and len(names) == 11 == len(CAMERA_NAMES)
    assert [ortho for *_rest, ortho in CAMERAS] == [False] * 3 + [True] * 8


def test_the_floor_xoz_camera_looks_from_minus_x_with_y_up() -> None:
    camera = camera_data(0)
    assert camera["eye"] == {"x": -2.05, "y": 0.0, "z": 0.0}
    assert camera["up"] == {"x": 0.0, "y": 1.0, "z": 0.0}
    assert camera["projection"] == {"type": "perspective"}
    assert camera["center"] == {"x": 0.0, "y": 0.0, "z": 0.0}


def test_the_xoy_camera_looks_down_z_orthographically() -> None:
    camera = camera_data(3)
    assert camera["eye"] == {"x": 0.0, "y": 0.0, "z": 2.05}
    assert camera["projection"] == {"type": "orthographic"}


def test_the_panel_names_roots_styles_axes_and_its_clips() -> None:
    assert STYLE_NAMES == ("Fill", "Outline", "Wireframe")
    assert len(AXES_NAMES) == 3 and len(CLIP_NAMES) == 5
    assert CAMERA_NAMES[2] == "Perspective (Floor XOY)"


def test_a_plane_across_an_axis_cuts_beyond_the_fraction_of_the_scene_chosen() -> None:
    extent = ([0.0, -10.0, 100.0], [10.0, 10.0, 200.0])
    assert clip_of(1, 0.5, extent) == {"type": 1, "data": [1.0, 0.0, 0.0, -5.0, 0, 0]}
    assert clip_of(2, 0.25, extent) == {"type": 1, "data": [0.0, 1.0, 0.0, 5.0, 0, 0]}
    assert clip_of(3, 1.0, extent) == {"type": 1, "data": [0.0, 0.0, 1.0, -200.0, 0, 0]}


def test_a_box_clip_is_cut_from_the_middle_of_the_scene() -> None:
    clip = clip_of(4, 0.5, ([0.0, 0.0, 0.0], [10.0, 20.0, 40.0]))
    assert clip == {"type": 2, "data": [5.0, 10.0, 20.0, 5.0, 10.0, 20.0]}


def test_no_clip_is_the_plane_kept_aside() -> None:
    assert clip_of(0, 0.5, ([0.0] * 3, [1.0] * 3)) == {"type": 0, "data": [1.0, 0, 0, 0, 0, 0]}


@pytest.mark.parametrize(("colour", "dark"), [("#000000", True), ("#ffffff", False),
                                               ("#203040", True), ("#c0c0c0", False)])  # fmt: skip
def test_a_background_is_dark_by_its_brightness(colour: str, dark: bool) -> None:
    assert _dark(colour) is dark


def test_the_page_speaks_in_lines_that_start_with_its_prefix() -> None:
    assert parsed(PREFIX + '{"event": "picked", "path": "A/B_1"}') == {"event": "picked",
                                                                         "path": "A/B_1"}
    assert parsed("plotly says hello") is None
    assert parsed(PREFIX + "{not json") is None
    assert parsed(PREFIX + "[1, 2]") is None
