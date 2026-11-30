"""Densities to try PyFoam against: vectorised, analytic, and picklable.

A foam is only as good as the check on it, and a check needs a density whose
integral and moments are known exactly. :class:`GaussianMixture` is one: a
sum of axis-aligned Gaussians over the unit hypercube, evaluated for a whole
array of points in one NumPy call, whose integral over the box and whose
marginals are error functions. It is defined at the top level of its module
and holds only numbers and lists, so a parallel build on processes can send
it to its workers unchanged.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

__all__ = ["GaussianMixture"]

#: ``1 / sqrt(2 * pi)``, the Gaussian's normalisation.
_INV_sqrt2PI = 1.0 / math.sqrt(2.0 * math.pi)
#: ``math.erf`` over arrays, exact: the same function the scalar answers are.
_erf = np.vectorize(math.erf, otypes=[np.float64])


class GaussianMixture:
    """A sum of axis-aligned Gaussians on the unit hypercube, with weights summing to one.

    ``means`` is one centre per component, ``sigmas`` one width per component
    — one number for every dimension, or one number for them all — and
    ``weights`` one weight per component, uniform by default. The density is
    evaluated for an array of points, shape ``(n, dim)``, in one vectorised
    pass: a mixture of a few components costs a handful of ufunc calls, so
    it is the right thing to profile a foam with.

    The foam samples the density as it stands, normalised or not; the
    analytic answers (:meth:`integral`, :meth:`marginal_cdf`,
    :meth:`expected_x`) are for the density renormalised over the unit box,
    which is what the events of a foam over that box are distributed as.
    """

    def __init__(self, means: Any, sigmas: Any, weights: Any = None) -> None:
        self.means = np.asarray(means, dtype=np.float64)
        if self.means.ndim == 1:
            self.means = self.means.reshape(1, -1)
        self.dim = int(self.means.shape[1])
        sigmas = np.asarray(sigmas, dtype=np.float64)
        if sigmas.ndim == 0:
            sigmas = np.full((len(self.means), self.dim), float(sigmas))
        elif sigmas.ndim == 1:
            if len(sigmas) == len(self.means):
                sigmas = np.repeat(sigmas.reshape(-1, 1), self.dim, axis=1)
            elif len(sigmas) == self.dim:
                sigmas = np.repeat(sigmas.reshape(1, -1), len(self.means), axis=0)
            else:
                raise ValueError(
                    "GaussianMixture needs one sigma per component per dimension, or one "
                    f"per component, or one per dimension; {sigmas.shape} does not go with "
                    f"{self.means.shape} centres."
                )
        if sigmas.shape != (len(self.means), self.dim):
            raise ValueError(
                "GaussianMixture needs one sigma per component per dimension, or one "
                f"per component, or one for all; {sigmas.shape} does not go "
                f"with {self.means.shape} centres."
            )
        self.sigmas = sigmas
        count = len(self.means)
        weights = np.ones(count) if weights is None else np.asarray(weights, dtype=np.float64)
        if weights.shape != (count,):
            raise ValueError(
                f"GaussianMixture needs one weight per component, not {weights.shape}."
            )
        self.weights = weights / float(np.sum(weights))

    def __call__(self, points: Any) -> Any:
        """The density at each point of ``(n, dim)``: every component, every dimension, at once."""
        held = np.asarray(points, dtype=np.float64)
        if held.ndim == 1:
            held = held.reshape(1, -1)
        total = np.zeros(len(held))
        norm = _INV_sqrt2PI**self.dim
        for weight, centre, widths in zip(self.weights, self.means, self.sigmas, strict=True):
            z = (held - centre) / widths
            total += weight * norm * np.exp(-0.5 * np.sum(z * z, axis=1)) / float(
                np.prod(widths))
        return total

    # -- ROOT's integrand shape ---------------------------------------------------------

    def Density(self, ndim: int, x: Any) -> float:
        """``TFoamIntegrand``'s spelling, for the ROOT-compatible facade."""
        return float(self(np.asarray(x, dtype=np.float64).reshape(1, int(ndim)))[0])

    def DensityBatch(self, points: Any) -> Any:
        """The vectorised spelling, which the facade picks up on its own."""
        return self(points)

    # -- the analytic answers -------------------------------------------------------------

    def integral(self) -> float:
        """The density's integral over the unit box, exactly, by the error function."""
        total = 0.0
        for weight, centre, widths in zip(self.weights, self.means, self.sigmas, strict=True):
            per_dim = 1.0
            for m, s in zip(centre, widths, strict=True):
                per_dim *= 0.5 * (math.erf((1.0 - m) / (s * math.sqrt(2.0)))
                                  - math.erf(-m / (s * math.sqrt(2.0))))
            total += float(weight) * per_dim
        return total

    def marginal_cdf(self, axis: int, x: Any) -> Any:
        """The marginal density's CDF along ``axis``, renormalised over the box.

        The marginal of a mixture is the mixture of the marginals with the
        same weights; renormalised over the unit box each component's CDF is
        the error function between the box's edges, so the answer is exact.
        """
        grid = np.atleast_1d(np.asarray(x, dtype=np.float64))
        cdf = np.zeros_like(grid)
        integral = self.integral()
        for weight, centre, widths in zip(self.weights, self.means, self.sigmas, strict=True):
            m, s = float(centre[axis]), float(widths[axis])
            root2 = s * math.sqrt(2.0)
            component = 0.5 * (_erf((grid - m) / root2) - _erf((0.0 - m) / root2))
            others = 1.0
            for other, (mo, so) in enumerate(zip(centre, widths, strict=True)):
                if other != axis:
                    others *= 0.5 * (math.erf((1.0 - mo) / (so * math.sqrt(2.0)))
                                     - math.erf(-mo / (so * math.sqrt(2.0))))
            cdf += float(weight) * others * component
        return cdf / integral

    def expected_x(self, axis: int) -> float:
        """The mean of ``x[axis]`` under the density renormalised over the box."""
        total = 0.0
        for weight, centre, widths in zip(self.weights, self.means, self.sigmas, strict=True):
            m, s = float(centre[axis]), float(widths[axis])
            root2 = s * math.sqrt(2.0)
            # the mean of a Gaussian truncated to [0, 1] is m plus the tails'
            # pull, integrated by parts: m times the kept mass, minus the
            # boundary term s**2 * (N(0) - N(1)).
            kept = 0.5 * (math.erf((1.0 - m) / root2) - math.erf((0.0 - m) / root2))
            edges = (math.exp(-((0.0 - m) ** 2) / (2.0 * s * s))
                     - math.exp(-((1.0 - m) ** 2) / (2.0 * s * s)))
            inside = m * kept + s / math.sqrt(2.0 * math.pi) * edges
            others = 1.0
            for other, (mo, so) in enumerate(zip(centre, widths, strict=True)):
                if other != axis:
                    others *= 0.5 * (math.erf((1.0 - mo) / (so * math.sqrt(2.0)))
                                     - math.erf(-mo / (so * math.sqrt(2.0))))
            total += float(weight) * others * inside
        return total / self.integral()
