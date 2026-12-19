"""``cling::printValue`` of a frame: the one sentence ROOT's interpreter prints for it.

ROOT specialises ``cling::printValue`` for an ``RDataFrame``, and a macro that prints a
frame - ``auto said = cling::printValue(&df)`` - reads that sentence. What it says of a
frame is the data source it will read, by the label the source gives itself, and of a
frame of no data source how many entries it will make. Measured on ROOT 6.40.04.
"""

from __future__ import annotations

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.rdf.readers import RTrivialDS


def test_cling_print_value_of_a_frame_over_a_tree_names_the_tree_data_source():
    tree = ROOT.TTree("t", "t")
    assert ROOT.cling.printValue(ROOT.RDataFrame(tree)) == (
        'A data frame associated to the data source "TTree data source"'
    )


def test_cling_print_value_of_a_frame_of_no_data_source_counts_the_entries_it_will_make():
    # ROOT ends this sentence with a newline and the other one with nothing: the test of
    # ROOT's own that reads both compares them as they are.
    assert ROOT.cling.printValue(ROOT.RDataFrame(100)) == (
        "An empty data frame that will create 100 entries\n"
    )


def test_cling_print_value_of_a_frame_over_a_data_source_names_the_sources_own_label():
    source = RTrivialDS(1)
    assert ROOT.cling.printValue(ROOT.RDataFrame(source)) == (
        'A data frame associated to the data source "trivial data source"'
    )
