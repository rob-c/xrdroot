"""The Anderson-Darling and Kolmogorov-Smirnov statistics, from the standalone ``pymaths``."""

from __future__ import annotations

from pymaths.goodness import (
    anderson_darling,
    anderson_darling_binned,
    anderson_darling_p,
    anderson_darling_two,
    anderson_darling_two_p,
    kolmogorov_distance,
)

__all__ = [
    "anderson_darling",
    "anderson_darling_binned",
    "anderson_darling_p",
    "anderson_darling_two",
    "anderson_darling_two_p",
    "kolmogorov_distance",
]
