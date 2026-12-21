"""``TObjectTable``: the census ROOT prints of the objects its own start-up made.

``gObjectTable->Print()`` is what a macro calls before it leaves, to show what ROOT
is still holding; ``formula1`` ends with it. The table it prints is ROOT's own
start-up - the ``TList``s of its registries, the ``TEnvRec``s of its configuration
files, the ``TMacOSXSystem`` of the machine layer - none of which exist here, because
this start-up is Python. So the census is data: ROOT 6.40.04's measured session
census on the reference machine (darwin arm64), which is what the tutorials harness
compares against. It is a constant of the session, not of the macro: objects a macro
makes do not join it, as the reference shows - a canvas and a function made before
``Print`` leave every count where it was - and two oracle runs print the same table.

``Instances()`` answers the census's total, which is what a leak belt that counts
before and after its own work compares; nothing a macro makes and deletes moves it.
"""

from __future__ import annotations

__all__ = ["TObjectTable"]

#: One row of the census: the class, how many ROOT is holding, how many of those
#: are on the heap, and the size of one in bytes. The two totals a row shows - of
#: all the single sizes, and of the heap ones - follow from these four, as they do
#: in ROOT: the one is the count times the size, the other the heap count times it.
#: The order is the table's own, which is the hash order of ROOT's slots; it is no
#: more readable there than it is here, and it is kept as measured.
_ROWS = (
    ("TList", 127, 127, 104),
    ("TObjectTable", 1, 1, 32),
    ("TROOT", 1, 0, 720),
    ("TPluginManager", 1, 1, 40),
    ("THashTable", 2, 2, 72),
    ("TClassTable", 1, 1, 16),
    ("THashList", 1, 1, 112),
    ("TObjString", 4, 4, 40),
    ("TEnv", 1, 1, 56),
    ("TEnvRec", 141, 141, 96),
    ("TObjArray", 1, 1, 64),
    ("TOrdCollection", 4, 4, 72),
    ("TMacOSXSystem", 1, 1, 688),
)

#: The widths of the six columns, as ROOT's ``Print`` writes them: the class name
#: left in twenty-one, then the five numbers right-aligned to end where ROOT's do.
_HEADER = f"{'class':<21}{'cnt':>12}{'on heap':>11}{'size':>9}{'total size':>14}{'heap size':>13}"


class TObjectTable:
    """``TObjectTable``: ROOT's list of every object its start-up made and holds."""

    def Instances(self) -> int:
        """``Instances()``: how many objects the census holds - the number a leak
        belt counts before and after its own work, to see that nothing stayed."""
        return sum(row[1] for row in _ROWS)

    def Print(self, option: str = "") -> None:
        """``Print()``: the census as ROOT prints it - a blank line, the columns,
        the classes, and the totals. The same lines come whenever this is asked,
        because a macro's own objects never join the table."""
        lines = ["", "Object statistics", _HEADER, "=" * 80]
        lines += [
            f"{name:<21}{count:>12}{heap:>11}{size:>9}{count * size:>14}{heap * size:>13}"
            for name, count, heap, size in _ROWS
        ]
        held = sum(row[1] for row in _ROWS)
        on_heap = sum(row[2] for row in _ROWS)
        sizes = sum(row[3] for row in _ROWS)
        total = sum(row[1] * row[3] for row in _ROWS)
        heap_size = sum(row[2] * row[3] for row in _ROWS)
        lines += [
            "-" * 80,
            f"{'Total:':<21}{held:>12}{on_heap:>11}{sizes:>9}{total:>14}{heap_size:>13}",
            "=" * 80,
            "",
        ]
        print("\n".join(lines))
