"""``std::shared_ptr``'s count: the object it holds, and how many pointers own it.

A ``shared_ptr`` of a class is the object itself here - a class instance is shared by every
Python name holding it - so the count is kept for the one thing that has somewhere to keep
it: a value (a number or a string), which is what a ``shared_ptr``'s control block would
hold in C++.
"""

from __future__ import annotations

from xrdroot.cppstd import cells, stdlib


def test_a_shared_value_counts_the_pointers_that_were_copied_from_it() -> None:
    held = stdlib.shared(7)
    assert (stdlib.use_count(held), held.value) == (1, 7)
    assert stdlib.alias(held) is held
    assert stdlib.use_count(held) == 2


def test_giving_a_share_back_leaves_nothing_where_the_pointer_was() -> None:
    held = stdlib.shared("word")
    stdlib.alias(held)
    assert stdlib.release_shared(held) is None
    assert stdlib.use_count(held) == 1


def test_a_cell_counts_too_since_it_is_where_a_shared_number_lives() -> None:
    cell = cells.Cell(3, "int")
    assert stdlib.use_count(cell) == 1
    assert (cell == cells.Cell(3, "int"), cell != cells.Cell(4, "int")) == (True, True)
    stdlib.alias(cell)
    assert stdlib.use_count(cell) == 2
    stdlib.release_shared(cell)
    assert stdlib.use_count(cell) == 1


def test_a_pointer_that_is_the_object_reports_the_one_owner_this_kit_knows() -> None:
    class Point:
        x = 1

    assert stdlib.use_count(Point()) == 1
    assert stdlib.use_count(None) == 0
    assert stdlib.alias(Point()).x == 1  # an object: nothing to count, handed back


def test_a_shared_value_reads_as_the_value_it_holds() -> None:
    held = stdlib.shared(2.5)
    assert (float(held), int(held), int(stdlib.shared(3))) == (2.5, 2, 3)
    assert (held.__index__(), list.__class__.__name__) == (2, "type")
    assert str(held) == "2.5" and repr(held) == "shared_ptr(2.5, 1 owners)"
    assert bool(held) and not bool(stdlib.shared(None))
    assert held == 2.5 and held != 3 and held.__ne__(2.5) is False


def test_a_shared_object_hands_every_attribute_to_the_object_it_holds() -> None:
    class Point:
        x = 1

        def double(self) -> int:
            return 2 * self.x

    point = Point()
    held = stdlib.shared(point)
    assert (held.x, held.double(), held.__deref__().x) == (1, 2, 1)
    assert held == point  # two pointers to one object are equal, as C++'s are


def test_the_pointer_template_wraps_a_value_and_passes_an_object_through() -> None:
    shared = stdlib.smart_pointer("shared_ptr")
    unique = stdlib.smart_pointer("unique_ptr")
    assert stdlib.use_count(shared(4)) == 1
    assert isinstance(shared("text"), stdlib.Shared)

    class Point:
        x = 1

    point = Point()
    assert shared(point) is point and unique(4) == 4
    assert shared(shared(4)).value == 4  # already a pointer: the same one
    assert shared[float] is shared and repr(shared).startswith("<std.shared_ptr")
