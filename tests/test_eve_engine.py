"""The event display's arithmetic on its own, where no macro of ROOT's shows it: what is refused,
what has no answer, and the paths whose answer is known without ROOT."""

import math

import numpy as np
import pytest

from xrdroot.eve import rungekutta, trans
from xrdroot.eve.algebra import length, minus
from xrdroot.eve.meshes import Mesh, from_faces
from xrdroot.eve.polygons import flatten
from xrdroot.eve.project import Projection
from xrdroot.eve.propagate import Limits, Propagator
from xrdroot.eve.rungekutta import Flight
from xrdroot.eve.tess import TangledFace, cut, triangulate

SQUARE = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)]


def _everywhere(*field):
    """A field that is the same everywhere."""
    return lambda place: field


# -- solids


def test_a_face_with_a_corner_said_twice_has_one_edge_less_and_one_of_two_corners_is_none():
    mesh = from_faces(SQUARE, [[0, 1, 1, 2, 3], [0, 1, 1]])
    assert mesh.edges == [(0, 1), (1, 2), (2, 3), (3, 0)]
    assert mesh.faces == [[3, 2, 1, 0]]


def test_a_face_that_crosses_itself_is_not_cut_and_the_others_are():
    with pytest.raises(TangledFace, match="touches or crosses itself"):
        cut([SQUARE[0], SQUARE[2], SQUARE[1], SQUARE[3]])
    arrow = [(0, 0, 0), (4, 0, 0), (4, 4, 0), (3, 1, 0)]
    twice = [(0, 0, 0), (4, 0, 0), (3, 1, 0), (4, 4, 0), (3, 1, 0), (0, 4, 0)]
    points = [tuple(map(float, p)) for p in arrow + twice]
    triangles, refused = triangulate(points, [range(4), range(4, 10)])
    assert refused == 1
    assert sorted(sorted(one) for one in triangles) == [[0, 1, 3], [1, 2, 3]]


# -- planes


def test_a_point_a_hair_over_the_beam_is_brought_back_to_it():
    """A face on the plane along the beam may not have points on both sides of it, unless one is
    there by rounding alone."""
    beam = Projection("RhoZ")
    mesh = Mesh([(0.0, 5.0, 0.0), (0.0, 5.0, 10.0), (0.0, -1e-5, 10.0), (0.0, -1e-5, 0.0)],
                [(0, 1), (1, 2), (2, 3), (3, 0)], [[0, 1, 2, 3]])  # fmt: skip
    flat = flatten(mesh, beam, 0.0)
    assert [p[:2] for p in flat.points] == [(0, 5), (10, 5), (10, 0), (0, 0)]
    assert [sorted(one) for one in flat.polygons] == [[0, 1, 2, 3]]


def test_space_itself_is_no_plane_and_its_points_stay():
    space = Projection("3D", center=(1.0, 0.0, 0.0))
    assert space.flat((4.0, 5.0, 6.0)) == (4.0, 5.0, 6.0)
    assert space.project((4.0, 5.0, 6.0)) == (3.0, 5.0, 6.0)


def test_the_factors_of_an_axis_go_from_low_to_high_and_belong_to_one_there_is():
    plane = Projection("RPhi", prescaled=True)
    assert plane.prescale(0, 7.0) == 7.0
    plane.add_scale(0, 10.0, 2.0)
    assert (plane.prescale(0, 5.0), plane.prescale(0, -12.0)) == (5.0, -14.0)
    plane.change_scale(0, 0, 3.0)
    assert plane.prescale(0, 12.0) == 34.0
    for wrong in (lambda: plane.add_scale(3, 1.0, 1.0), lambda: plane.change_scale(-1, 0, 1.0)):
        with pytest.raises(ValueError, match="coordinate out of range"):
            wrong()
    with pytest.raises(ValueError, match="minimum value not larger than previous one"):
        plane.add_scale(0, 10.0, 1.0)
    with pytest.raises(ValueError, match="entry out of range"):
        plane.change_scale(0, 2, 1.0)


def test_a_line_over_the_beam_is_cut_where_it_meets_it():
    beam = Projection("RhoZ")
    assert beam.bisect((0.0, 4.0, 1.0), (0.0, -4.0, 1.0)) == ((0.0, 0.0, 1.0),) * 2
    above, below = beam.bisect((0.0, 4.0, 1.0), (0.0, -3.0, 1.0))
    assert above[1] > 0 > below[1]
    assert length(minus(above, below)) < 1e-5


# -- placements


def test_the_angles_of_a_turn_are_those_it_was_made_from():
    assert trans.angles(trans.from_angles(0.3, 0.4, 0.5)) == pytest.approx((0.3, 0.4, 0.5))
    assert np.array_equal(trans.rotation(2, 2, 0.7), np.eye(4))


# -- tracks


def _track(limits, charge=1, field=(0.0, 0.0, 3.8)):
    return Propagator(_everywhere(*field), True, limits, charge, (0.0, 0.0, 0.0))


def test_a_track_that_leaves_the_cylinder_first_does_not_get_to_its_vertex():
    track = _track(Limits(radius=50.0, depth=60.0))
    _, there = track.to_vertex((1.0, 1.0, 400.0), (1.0, 0.0, 2.0))
    assert not there
    assert abs(track.place[2]) <= 60


def test_a_track_of_few_points_ends_where_it_was_to_go_all_the_same():
    """The points run out on the way, and what is missed is shared out over those there are."""
    track = _track(Limits(points=3))
    _, there = track.to_vertex((1.0, 1.0, 400.0), (1.0, 0.0, 2.0))
    assert there
    assert track.points[-1] == pytest.approx((1.0, 1.0, 400.0))


def test_a_plane_further_off_than_the_points_go_is_not_crossed():
    track = _track(Limits(points=2, step=1.0))
    far = (0.0, 0.0, 400.0), (0.0, 0.0, 1.0)
    assert track.to_crossing(*far, (1.0, 0.0, 2.0)) is None


# -- steps through a field


def _flown(step, field=(0.0, 0.0, 1.0), bend=1.0, way=(0.6, 0.0, 0.8)):
    flight = Flight(_everywhere(*field), (1.0, 2.0, 3.0), way, field, bend)
    flight.step(step)
    return flight


def _on_the_helix(step, way=(0.6, 0.0, 0.8)):
    """Where a unit field along z and a unit bend take it: round a circle of radius 0.6."""
    s, c = math.sin(step), math.cos(step)
    return ((1 + way[0] * s, 2 + way[0] * (1 - c), 3 + way[2] * step),
            (way[0] * c, way[0] * s, way[2]))  # fmt: skip


@pytest.mark.parametrize("step", [0.1, 2.0, 7.0])
def test_a_step_goes_along_the_helix(step):
    flight = _flown(step)
    place, way = _on_the_helix(step)
    assert flight.place == pytest.approx(place, abs=2e-3)
    assert flight.way == pytest.approx(way, abs=2e-3)


def test_a_step_too_long_to_know_is_made_along_the_helix_exactly():
    """Where a part of it would turn by more than half a turn."""
    flight = _flown(20.0)
    place, way = _on_the_helix(20.0)
    assert flight.place == pytest.approx(place, rel=1e-12)
    assert flight.way == pytest.approx(way, rel=1e-12)
    assert flight.turned == pytest.approx(20.0)


def test_a_step_that_no_number_of_parts_is_enough_for_is_made_along_the_helix():
    """A field that turns round and grows each time it is asked for, so that the shorter part is
    known no better than the longer one before it."""
    met = []

    def jumping(place):
        met.append((0.0, 0.0, 4.0 * (-math.sqrt(2)) ** len(met)))
        return met[-1]

    flight = Flight(jumping, (0.0, 0.0, 0.0), (0.6, 0.0, 0.8), (0.0, 0.0, 1.0), 1.0)
    flight.step(1.0)
    assert len(met) > rungekutta.HALVINGS
    assert flight.turned == abs(met[-1][2])
    assert flight.place[2] == pytest.approx(0.8)
    assert math.hypot(*flight.way) == pytest.approx(1.0)
