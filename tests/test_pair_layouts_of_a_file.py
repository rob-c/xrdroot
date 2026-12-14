"""A pair's layout is the one its name spells, whatever file describes another.

ROOT emulates ``pair<A,B>`` from its two types as it meets the name, so the pair in memory is that
one even where a file met first describes its pair otherwise: ``roottest/root/io/stdpair`` opens
files whose pairs hold an enumeration, or the number an older ROOT had for one, in either order.
A class of no ``ClassDef`` met in a file before anything here described it keeps the file's.
"""

from __future__ import annotations

from typing import Any

import pytest

from xrdroot.pycint.execute import run_source
from xrdroot.pyroot.core import reflection


@pytest.mark.parametrize(
    ("name", "keeps"), [("pair<int,FileOnlyEnum>", False), ("FileOnlyClass", True)]
)
def test_only_a_class_keeps_the_layout_of_the_file_that_first_described_it(
    name: str, keeps: bool, monkeypatch: Any
) -> None:
    run_source("class FileOnlyClass { public: int a; };", "file_only.C")
    monkeypatch.setitem(reflection.FILE_INFOS, name, {})
    assert reflection.TClass(name)._keeps_records() is keeps
