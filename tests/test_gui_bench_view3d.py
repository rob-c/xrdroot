"""The turning of a lego, as numbers: a projection, a depth, and which faces face the viewer.

A three-dimensional picture is checkable without a painter - a corner of the unit box lands on a
known place at a known angle, a wall is the far side of the corner the eye is beyond, and the
order the columns are drawn in is a permutation that starts at the back - which is the whole
reason the arithmetic lives away from ``QPainter``.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from xrdroot.gui.bench.view3d import (
    AZIMUTH_PER_PIXEL,
    BOX_HEIGHT,
    DEFAULT,
    DEFAULT_PHI,
    DEFAULT_THETA,
    ELEVATION_PER_PIXEL,
    THETA_HIGH,
    THETA_LOW,  # fmt: skip
    View,
)

#: The eight corners of the unit box, which is what a box's picture is made of.
CORNERS = [(x, y, z) for x in (0.0, 1.0) for y in (0.0, 1.0) for z in (0.0, 1.0)]

#: The angle the note starts a turned picture at, and the two axes of the floor it is measured on.
START = View(theta=DEFAULT_THETA, phi=DEFAULT_PHI)


def test_a_view_starts_where_root_starts_one_thirty_degrees_up_and_thirty_round() -> None:
    assert (DEFAULT.theta, DEFAULT.phi) == (30.0, 30.0)
    assert (THETA_LOW, THETA_HIGH) == (4.0, 86.0)
    assert (AZIMUTH_PER_PIXEL, ELEVATION_PER_PIXEL) == (0.45, 0.35)


def test_looking_straight_down_the_azimuth_puts_the_floor_on_the_paper_as_a_square() -> None:
    """At theta 0 and phi 0 the floor is seen edge-on, so x is its own scale and y is depth."""
    flat = View(theta=0.0, phi=0.0)
    for x, _y, z in CORNERS:
        assert flat.project(x, _y, z) == pytest.approx((2.0 * x - 1.0, (z - 0.5) * BOX_HEIGHT))


def test_a_quarter_turn_of_azimuth_swaps_the_floor_s_axes() -> None:
    turned = View(theta=0.0, phi=90.0)
    for _x, y, z in CORNERS:
        assert turned.project(_x, y, z) == pytest.approx((-(2.0 * y - 1.0), (z - 0.5) * BOX_HEIGHT))


def test_looking_from_above_the_floor_the_height_gives_no_offset_at_all() -> None:
    """At theta 90 the box is a plan: the floor's two axes are the picture's two axes."""
    above = View(theta=90.0, phi=0.0)
    for x, y, _z in CORNERS:
        assert above.project(x, y, 0.0) == pytest.approx((2.0 * x - 1.0, 2.0 * y - 1.0))


def test_the_centre_of_the_box_is_drawn_at_the_middle_of_its_picture() -> None:
    assert START.project(0.5, 0.5, 0.5) == pytest.approx((0.0, 0.0))


def test_projecting_many_points_agrees_with_projecting_them_one_at_a_time() -> None:
    across, along, up = zip(*CORNERS, strict=True)
    together = START.project_many(np.array(across), np.array(along), np.array(up))
    apart = [START.project(*corner) for corner in CORNERS]
    assert list(together[0]) == pytest.approx([pair[0] for pair in apart])
    assert list(together[1]) == pytest.approx([pair[1] for pair in apart])


def test_a_point_further_into_the_box_has_the_greater_depth() -> None:
    assert START.depth(1.0, 1.0) > START.depth(0.0, 0.0)
    assert START.depth(0.5, 0.5) == pytest.approx(0.0)
    assert list(START.depths(np.array([1.0, 0.0]), np.array([1.0, 0.0]))) == pytest.approx(
        [START.depth(1.0, 1.0), START.depth(0.0, 0.0)])


def test_the_order_draws_the_far_columns_first_and_every_column_once() -> None:
    across = np.array([0.0, 1.0, 1.0, 0.0])
    along = np.array([0.0, 0.0, 1.0, 1.0])
    order = START.order(across, along)
    assert sorted(int(index) for index in order) == [0, 1, 2, 3]
    depths = [START.depth(across[index], along[index]) for index in order]
    assert depths == sorted(depths, reverse=True)
    assert int(order[0]) == 2  # the far corner, across and along both 1


@pytest.mark.parametrize(("phi", "far"), [
    (30.0, (1.0, 1.0)), (150.0, (1.0, 0.0)), (210.0, (0.0, 0.0)), (330.0, (0.0, 1.0)),
])  # fmt: skip
def test_the_two_walls_drawn_behind_the_data_are_the_far_ones_in_each_quadrant(
        phi: float, far: tuple[float, float]) -> None:
    walls = View(phi=phi).walls()
    assert walls.x_wall[0][0] == far[0]
    assert walls.y_wall[0][1] == far[1]
    assert {corner[0] for corner in walls.x_wall} == {far[0]}
    assert {corner[1] for corner in walls.y_wall} == {far[1]}


@pytest.mark.parametrize(("phi", "faces"), [
    (30.0, (0.0, 0.0)), (150.0, (0.0, 1.0)), (210.0, (1.0, 1.0)), (330.0, (1.0, 0.0)),
])  # fmt: skip
def test_a_column_turns_the_sides_towards_the_viewer_that_the_azimuth_means(
        phi: float, faces: tuple[float, float]) -> None:
    assert View(phi=phi).faces() == faces


def test_the_floor_is_the_whole_unit_square_and_a_wall_stands_a_unit_high() -> None:
    walls = View(phi=30.0).walls()
    assert walls.floor == ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0))
    assert {corner[2] for corner in walls.x_wall} == {0.0, 1.0}
    assert {corner[2] for corner in walls.y_wall} == {0.0, 1.0}
    assert len(walls.x_wall) == len(walls.y_wall) == 4


def test_a_drag_turns_the_azimuth_less_than_half_a_degree_a_pixel() -> None:
    moved = START.turned(10.0, 0.0)
    assert moved.phi == pytest.approx(DEFAULT_PHI + 10.0 * AZIMUTH_PER_PIXEL)
    assert moved.theta == DEFAULT_THETA


def test_a_drag_down_lifts_the_eye_and_a_drag_up_lowers_it() -> None:
    assert START.turned(0.0, 10.0).theta == pytest.approx(DEFAULT_THETA + 3.5)
    assert START.turned(0.0, -10.0).theta == pytest.approx(DEFAULT_THETA - 3.5)


def test_the_elevation_is_held_off_the_floor_and_off_the_top_of_the_box() -> None:
    assert START.turned(0.0, 10_000.0).theta == THETA_HIGH
    assert START.turned(0.0, -10_000.0).theta == THETA_LOW


def test_the_azimuth_wraps_all_the_way_round_instead_of_running_away() -> None:
    assert START.turned(1_000.0, 0.0).phi == pytest.approx((30.0 + 450.0) % 360.0)
    assert 0.0 <= START.turned(-90.0, 0.0).phi < 360.0


def test_a_view_is_a_value_so_two_views_of_the_same_angle_are_the_same_view() -> None:
    assert View(theta=30.0, phi=30.0) == DEFAULT
    assert View(theta=31.0, phi=30.0) != DEFAULT
    assert math.isclose(DEFAULT.sines[0], math.sin(math.radians(30.0)))
