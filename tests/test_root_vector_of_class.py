"""A branch whose entry is a ``std::vector`` of a class a macro declares.

ROOT writes one of those two ways, and ``vector-of-class-6.40.root`` holds both,
made by ROOT 6.40.04 from ``vector_of_class.C``. At the default split level the
branch holds nothing itself: a count leaf named after it with a trailing
underscore, and then one leaf per member, titled ``member[count]``. At split
level 0 it holds one leaf of the container's own type, and each entry is the
container - its byte count, its version, how long it is - and then every
member's values across all the items, ``fInt`` for all three and then
``fDouble`` for all three.

The second shape is the one that needs a reader of its own: the file describes
the class the items are of and nothing about the container, so a reader that
looks for the container's own layout finds none. What it does have is the
member-wise column reader a container held inside a described class already
uses, which is what ``_whole_container`` hands the name to.
"""

from __future__ import annotations

import pathlib

import pytest

from xrdroot.file import open_root
from xrdroot.interp import Refused, Values, _whole, _whole_container

DATA = pathlib.Path(__file__).parent / "data"
FILE = "vector-of-class-6.40.root"


@pytest.fixture
def source():
    """The fixture's own source, which is what a reader is handed."""
    with open_root(str(DATA / FILE)) as root:
        yield root._source


@pytest.fixture
def tree():
    with open_root(str(DATA / FILE)) as root:
        yield root["tree"]


def test_a_container_written_whole_reads_one_dict_per_item_of_every_entry(tree):
    assert tree.unreadable == {}
    assert tree["whole"].array(0, 1) == [
        [
            {"fInt": 0, "fDouble": 0.0},
            {"fInt": 10, "fDouble": 1.5},
            {"fInt": 20, "fDouble": 3.0},
        ]
    ]


def test_the_container_written_split_is_a_group_of_one_variable_column_per_member(tree):
    assert tree.groups() == ["split"]
    assert tree["split.fInt"].array(0, 1).tolist() == [[0, 10, 20]]
    assert tree["split.fDouble"].array(0, 1).tolist() == [[0.0, 1.5, 3.0]]


def test_a_container_name_is_read_as_a_container_and_a_class_name_is_not(source):
    assert isinstance(_whole_container("vector<VectorItem>", source), Values)
    assert _whole_container("VectorItem", source) is None  # the class the items are of


def test_a_container_of_a_class_the_file_does_not_describe_keeps_the_refusal_by_class(source):
    refused = _whole("vector<NotInThisFile>", source)

    assert isinstance(refused, Refused)
    assert refused.reason.startswith(
        "vector<NotInThisFile>, which is a C++ type this reader does not decode"
    )
