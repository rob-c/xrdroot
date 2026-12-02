"""The turning of a lego, a surface or a cloud of points, as plain maths.

A three-dimensional picture in the pad is one projection and one sort order: where each corner
of the unit box lands on the paper, how far into the box each column stands, and therefore
which of a column's two sides is turned to the viewer and which column is painted first. All of
that is arithmetic over floats and NumPy arrays, so it lives here, away from the painter: it can
be checked as numbers - a corner at a known angle, an order that is a permutation - instead of
by looking at a picture, and the day a second backend draws the same box it will draw the same
one. No Qt.

The box is the unit cube: ``x`` and ``y`` run 0 to 1 across the floor, ``z`` 0 to 1 up it. The
view is ROOT's - ``theta`` the elevation above the floor, ``phi`` the azimuth round it - so that
the lego a reader turns with the mouse starts where ``TView3D`` starts it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np

__all__ = ["AZIMUTH_PER_PIXEL", "BOX_HEIGHT", "DEFAULT", "DEFAULT_PHI", "DEFAULT_THETA",
           "ELEVATION_PER_PIXEL", "THETA_HIGH", "THETA_LOW", "View", "Walls"]  # fmt: skip

#: ROOT's own starting view of a lego: 30 degrees up and 30 degrees round, which shows three of
#: the box's faces and makes both floor axes readable.
DEFAULT_THETA, DEFAULT_PHI = 30.0, 30.0

#: The elevation a turn may reach. At 0 the box is a line and at 90 it is a plan, and a reader
#: who has dragged past either cannot tell how far round they are: keep a few degrees off both.
THETA_LOW, THETA_HIGH = 4.0, 86.0

#: What a drag turns: degrees of azimuth per pixel across, degrees of elevation per pixel down.
AZIMUTH_PER_PIXEL, ELEVATION_PER_PIXEL = 0.45, 0.35

#: How tall the box stands beside its floor. ROOT's boxes are a little taller than they are
#: wide, so a column of middling height reads as a column and not as a smudge on the floor.
BOX_HEIGHT = 1.15


class Walls(NamedTuple):
    """The three surfaces a lego is drawn inside: the floor, and the two walls behind it.

    Each is a polygon's four corners in the unit box, in the order a painter draws them.
    """

    floor: tuple[tuple[float, float, float], ...]
    x_wall: tuple[tuple[float, float, float], ...]
    y_wall: tuple[tuple[float, float, float], ...]


@dataclass(frozen=True)
class View:
    """Where the eye is: ``theta`` degrees above the floor, ``phi`` degrees round from the front.

    The trigonometry is worked out once, when the view is made, because a lego of nine hundred
    columns asks for it ten thousand times a frame and ``sin`` is the whole cost of the frame.
    """

    theta: float = DEFAULT_THETA
    phi: float = DEFAULT_PHI
    #: ``(sin φ, cos φ, sin θ, cos θ)``, filled in by :meth:`__post_init__`.
    sines: tuple[float, float, float, float] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Work the view's four numbers out, once, on a frozen dataclass."""
        azimuth, elevation = math.radians(self.phi), math.radians(self.theta)
        object.__setattr__(self, "sines", (math.sin(azimuth), math.cos(azimuth),
                                          math.sin(elevation), math.cos(elevation)))  # fmt: skip

    def project(self, x: float, y: float, z: float) -> tuple[float, float]:
        """Where a point of the box is drawn, in units of the floor's half-side, y up.

        The painter multiplies the pair by its own scale and reflects it into pixels, so a
        picture of the same box at two sizes is the same picture at two sizes.
        """
        sin_phi, cos_phi, sin_theta, cos_theta = self.sines
        across, along = 2.0 * float(x) - 1.0, 2.0 * float(y) - 1.0
        return (across * cos_phi - along * sin_phi,
                (float(z) - 0.5) * BOX_HEIGHT * cos_theta
                + (across * sin_phi + along * cos_phi) * sin_theta)  # fmt: skip

    def project_many(self, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> tuple[np.ndarray, ...]:
        """:meth:`project` over arrays: a scatter of thousands is one call, not thousands."""
        sin_phi, cos_phi, sin_theta, cos_theta = self.sines
        across = 2.0 * np.asarray(x, dtype=float) - 1.0
        along = 2.0 * np.asarray(y, dtype=float) - 1.0
        up = (np.asarray(z, dtype=float) - 0.5) * BOX_HEIGHT
        return (across * cos_phi - along * sin_phi,
                up * cos_theta + (across * sin_phi + along * cos_phi) * sin_theta)  # fmt: skip

    def depth(self, x: float, y: float) -> float:
        """How far into the box a floor point stands: larger is farther from the viewer.

        A column's two visible faces and the order the columns are painted in both come from
        this one number, which is why it is a direction along the floor and not a distance.
        """
        return (2.0 * float(x) - 1.0) * self.sines[0] + (2.0 * float(y) - 1.0) * self.sines[1]

    def order(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """The indices of floor points, farthest first: the order a painter draws them in.

        Painting is a stack, so what is far must go down before what is near or the near thing
        is painted over by the thing behind it - the one way a turned picture can look wrong
        while every polygon in it is in the right place.
        """
        return np.argsort(-self.depths(x, y), kind="stable")

    def depths(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """:meth:`depth` over arrays, which is what :meth:`order` sorts."""
        return ((2.0 * np.asarray(x, dtype=float) - 1.0) * self.sines[0]
                + (2.0 * np.asarray(y, dtype=float) - 1.0) * self.sines[1])  # fmt: skip

    def walls(self) -> Walls:
        """The floor and the two walls *behind* the data, as ROOT draws them.

        Which two walls are behind depends on the azimuth: the viewer is beyond whichever
        corner ``phi`` points at, so the walls on the far sides of that corner are the ones
        seen from inside the box.
        """
        far_x = self._far_side(self.sines[0])
        far_y = self._far_side(self.sines[1])
        return Walls(
            floor=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)),
            x_wall=((far_x, 0.0, 0.0), (far_x, 1.0, 0.0), (far_x, 1.0, 1.0), (far_x, 0.0, 1.0)),
            y_wall=((0.0, far_y, 0.0), (1.0, far_y, 0.0), (1.0, far_y, 1.0), (0.0, far_y, 1.0)),
        )

    def faces(self) -> tuple[float, float]:
        """The x and the y of each column's sides that are turned to the viewer.

        With the azimuth in the first quadrant the eye looks along +x and +y, so the sides at
        x = 0 and y = 0 face it; a quarter turn past that and the far sides do instead.
        """
        return (self._near_side(self.sines[0]), self._near_side(self.sines[1]))

    def turned(self, across: float, down: float) -> View:
        """The view a drag of ``across`` pixels right and ``down`` pixels down leaves behind."""
        return View(theta=self._clamped(self.theta + down * ELEVATION_PER_PIXEL),
                    phi=(self.phi + across * AZIMUTH_PER_PIXEL) % 360.0)  # fmt: skip

    @staticmethod
    def _clamped(theta: float) -> float:
        """An elevation the box can still be read at."""
        return min(max(theta, THETA_LOW), THETA_HIGH)

    @staticmethod
    def _far_side(sine: float) -> float:
        """The wall behind the data along one axis, given that axis's sine of the azimuth."""
        return 1.0 if sine > 0.0 else 0.0

    @staticmethod
    def _near_side(sine: float) -> float:
        """The side of a column turned to the viewer along one axis."""
        return 0.0 if sine >= 0.0 else 1.0


#: The view a lego starts in, and the one a double click puts it back to.
DEFAULT = View()
