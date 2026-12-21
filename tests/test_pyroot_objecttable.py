"""``gObjectTable`` prints ROOT's own session census, and counts it.

The census is ROOT 6.40.04's, measured on the reference machine (darwin arm64) in
the tutorials harness's environment: two independent oracle runs of ``formula1``
printed the same table, and a canvas and a function made before the print left
every count where it was, which is why the table can be a constant. The expected
bytes below are copied from that measurement - the oracle's cached stdout for
``formula1``, which the harness compares a run against line by line.
"""

from __future__ import annotations

import io
from contextlib import redirect_stdout

import xrdroot.pyroot as ROOT

#: ROOT 6.40.04's printed census: the oracle's stdout for ``formula1``, minus the
#: blank line ``Print`` starts with and the one it ends with, kept here as measured.
CENSUS = """\
class                         cnt    on heap     size    total size    heap size
================================================================================
TList                         127        127      104         13208        13208
TObjectTable                    1          1       32            32           32
TROOT                           1          0      720           720            0
TPluginManager                  1          1       40            40           40
THashTable                      2          2       72           144          144
TClassTable                     1          1       16            16           16
THashList                       1          1      112           112          112
TObjString                      4          4       40           160          160
TEnv                            1          1       56            56           56
TEnvRec                       141        141       96         13536        13536
TObjArray                       1          1       64            64           64
TOrdCollection                  4          4       72           288          288
TMacOSXSystem                   1          1      688           688          688
--------------------------------------------------------------------------------
Total:                        286        285     2112         29064        28344
================================================================================
"""


def test_the_table_prints_roots_own_session_census():
    """``gObjectTable.Print()`` writes the table the oracle prints, byte for byte."""
    out = io.StringIO()
    with redirect_stdout(out):
        ROOT.gObjectTable.Print()
    printed = out.getvalue()
    assert printed.startswith("\nObject statistics\n")
    assert printed.endswith(
        "================================================================================\n\n"
    )
    body = printed.strip("\n").splitlines()
    assert body[1:] == CENSUS.splitlines()


def test_a_macro_sees_the_table_and_does_not_skip_past_it():
    """``if (gObjectTable):`` is true, so ``formula1`` goes on to the print."""
    assert ROOT.gObjectTable


def test_a_leak_belt_counts_the_same_census_before_and_after_its_work():
    """``Instances()`` is the census's total, which a macro's own work does not move."""
    before = ROOT.gObjectTable.Instances()
    canvas = ROOT.TCanvas("census_probe", "census probe", 10, 10, 100, 100)
    canvas.Update()
    after = ROOT.gObjectTable.Instances()
    assert before == after == 286


def test_the_table_is_also_reachable_by_roots_own_class_name():
    """``ROOT.TObjectTable`` is the class, as the census's own first-but-one row names."""
    assert ROOT.TObjectTable is type(ROOT.gObjectTable)
