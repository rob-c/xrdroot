"""``TH3::Project3DProfile`` and the bin labels a projection carries with an axis.

A ``TProfile2D`` of a cube is the mean of the axis summed over, in each bin of the two kept: ROOT
sums the contents of the bins it folds together, weights each of that axis' bin centres by them, and
fills the profile at the kept axes' centres. The numbers this file asserts are the 6.40 oracle's for
the same cube - ``cube.Project3DProfile("yx")`` answers 0.5, 1.5 and 0 in the first row of x and 0.5
in the first cell of the second, with six entries in all - and so are the name and the title ROOT
gives it, ``cube_pyx`` and ``a cube profile yx projection``.

A projection copies the kept axes' bin labels with them, as ``DoProjection`` does: a label is a
name for a bin rather than a number in it, so a projection that dropped them would rename every bin
of the histogram it makes.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot import Histogram
from xrdroot.reshaping import projection, projection_profile


def cube() -> Histogram:
    """ROOT's own fixture: five entries, four of them in one cell and one in each of two others."""
    made = Histogram.book("cube", (2, 0, 2), (3, 0, 3), (2, 0, 2), title="a cube")
    made.fill([0.5] * 4, [0.5] * 4, [0.5] * 4)
    made.fill([1.5], [0.5], [0.5])
    made.fill([0.5], [1.5], [1.5])
    return made


def latticed() -> Histogram:
    """The same binning with labels on x and y, as a program names them through ``SetBinLabel``."""
    made = Histogram.book("latticed", (2, 0, 2), (3, 0, 3), (2, 0, 2))
    made._core["fXaxis"]["_labels"] = {"1": "one", "2": "two"}
    made._core["fYaxis"]["_labels"] = {"2": "middle"}
    made.fill([0.5, 1.5], [0.5, 1.5], [0.5, 0.5])
    return made


def test_a_cube_is_profiled_along_two_of_its_axes_as_root_profiles_it():
    """``Project3DProfile("yx")`` of the oracle's cube: named and titled as ROOT names it, binned
    2 by 3, and holding 0.5, 1.5 and 0 in the first row of x and 0.5, 0 and 0 in the second - the
    means of z weighted by what each cell held."""
    made = projection_profile(cube(), "yx", None)
    assert (made.name, made.title) == ("cube_pyx", "a cube profile yx projection")
    assert [axis.nbins for axis in made.axes] == [2, 3]
    assert [axis.root_centers()[1:-1].tolist() for axis in made.axes] == [
        [0.5, 1.5],
        [0.5, 1.5, 2.5],
    ]
    assert np.asarray(made.values()).tolist() == [[0.5, 1.5, 0.0], [0.5, 0.0, 0.0]]
    assert made.entries == 6.0


def test_the_letters_name_the_axis_summed_over_the_way_root_reads_them():
    """ROOT reads a profile's letters from the other end, so ``"yx"`` profiles along z on an x-by-y
    grid (two columns of three) and ``"zx"`` profiles along y on an x-by-z one - which holds 0.5,
    1.5, 0.5 and 0, and counts four entries because two of the five are in its own cell."""
    along_y = projection_profile(cube(), "yx", None)
    along_z = projection_profile(cube(), "zx", None)
    assert [axis.nbins for axis in along_y.axes] == [2, 3]
    assert [axis.nbins for axis in along_z.axes] == [2, 2]
    assert (along_y.entries, along_z.entries) == (6.0, 4.0)
    assert np.asarray(along_z.values()).tolist() == [[0.5, 1.5], [0.5, 0.0]]
    assert along_z.title == "a cube profile zx projection"


def test_a_name_of_its_own_is_kept_and_the_title_is_still_roots():
    """A caller may name the profile - the ``TH3`` wrapper names it after its histogram - and ROOT
    still writes its own title, which says what was profiled along what."""
    made = projection_profile(cube(), "yx", "mine")
    assert (made.name, made.title) == ("mine", "a cube profile yx projection")


def test_a_profile_of_one_axis_is_refused_with_the_count_it_was_given():
    """``Project3DProfile`` takes two letters of three: one is a projection and not a profile, and
    the refusal counts what it was handed."""
    with pytest.raises(ValueError, match=r"'x' names 1: give two letters of 'xyz'"):
        projection_profile(cube(), "x", None)
    with pytest.raises(ValueError, match="name fewer of them than it has, each once"):
        projection_profile(cube(), "zxy", None)


def test_letters_that_are_no_projection_of_the_histogram_are_refused_by_its_axes():
    """All three letters, none of them, or a letter the histogram has not: each is refused with the
    axes the cube really has, which is what makes the message worth reading."""
    for axes in ("xyz", "", "q"):
        with pytest.raises(ValueError, match="is not a projection of 'cube', whose axes are x"):
            projection_profile(cube(), axes, None)


def test_a_profiled_axis_keeps_the_labels_of_the_axis_it_came_from():
    """A label names a bin, so the profile of a labelled cube has the names on both of its axes -
    x's two labels in the order they were given and y's one, on the axis each belongs to."""
    made = projection_profile(latticed(), "yx", None)
    assert [axis.labels for axis in made.axes] == [{1: "one", 2: "two"}, {2: "middle"}]
    assert np.asarray(made.values()).tolist() == [[0.5, 0.0, 0.0], [0.0, 0.5, 0.0]]


def test_a_projection_keeps_the_labels_too_and_names_itself_after_its_axes():
    """``Project3D("yx")`` is a ``TH2D`` of the sums, and its kept axes carry the labels with them;
    the name is the histogram's with the letters after it, as ROOT makes it."""
    made = projection(latticed(), "yx", None, None)
    assert made.name == "latticed_yx"
    # a *projection* keeps the letters the way ROOT's Project3D does: the first is the y axis
    assert [axis.nbins for axis in made.axes] == [3, 2]
    assert [axis.labels for axis in made.axes] == [{2: "middle"}, {1: "one", 2: "two"}]
    assert np.asarray(made.values()).tolist() == [[1.0, 0.0], [0.0, 1.0], [0.0, 0.0]]


def test_an_unlabelled_axis_keeps_no_labels_at_all():
    """A projection of a histogram nobody named bins in answers no labels rather than an empty
    dictionary, so a reader can tell the two apart."""
    made = projection_profile(cube(), "yx", None)
    assert [axis.labels for axis in made.axes] == [{}, {}]
