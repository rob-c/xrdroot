"""The tutorial harness's own logic, on fixtures: no ROOT is needed or run here."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from tools.tutorials import catalog as cat
from tools.tutorials import classify, cli, compare, ratchet, report, runner
from tools.tutorials import harness as harnessing
from tools.tutorials import variance as variances
from tools.tutorials.cmake import Interpreter, Token, commands, glob_regex, tokens
from tools.tutorials.environment import Oracle, cmake_variables, targets
from tools.tutorials.harness import Harness, Settings, oracle_command, oracle_key, selected

from xrdroot import Histogram, create

TOLERANCE = compare.Tolerance()


@pytest.fixture(autouse=True)
def no_probes(monkeypatch):
    """Asking the xrdroot under test what it has starts a Python each time: say it has nothing."""
    monkeypatch.setattr(Harness, "_probe", lambda self, code: False)


def interpreted(source: str, tmp_path: Path, **options) -> Interpreter:
    return Interpreter(tmp_path, **options).run(source)


def result(**fields) -> runner.RunResult:
    base = {"command": ["x"], "exit_code": 0, "timed_out": False, "runtime": 0.1}
    base.update(stdout="", stderr="")
    return runner.RunResult(**{**base, **fields})


# --- CMake -----------------------------------------------------------------


def test_tokens_keep_quoting_and_drop_comments():
    found = list(tokens('set(a "b c" d) # e\nif(NOT (x))'))
    assert Token("b c", True) in found
    assert Token("e") not in found
    assert [t.text for t in found].count("(") == 3


def test_commands_are_named_in_lower_case_with_their_arguments():
    (first, second) = commands('SET(x 1 2)\nmessage(STATUS "hi")')
    assert first.name == "set" and [t.text for t in first.args] == ["x", "1", "2"]
    assert second.args[1] == Token("hi", True)


def test_set_and_list_build_semicolon_lists(tmp_path):
    it = interpreted(
        "set(a x y)\nlist(APPEND a z)\nlist(REMOVE_ITEM a y)\nlist(LENGTH a n)\n"
        "list(FIND a z at)\nlist(FILTER a EXCLUDE REGEX ^x)\nset(b)\nunset(a)",
        tmp_path,
    )
    assert it.variables["n"] == "2" and it.variables["at"] == "1"
    assert "a" not in it.variables and "b" not in it.variables


def test_list_filter_keeps_what_the_regex_includes(tmp_path):
    it = interpreted("set(a MPI1 x MPI2)\nlist(FILTER a INCLUDE REGEX MPI)", tmp_path)
    assert it.values("a") == ["MPI1", "MPI2"]


def test_if_follows_the_build_options_with_not_and_or(tmp_path):
    source = (
        "if(NOT roofit)\nset(r off)\nelseif(MSVC OR (xml AND NOT fitsio))\nset(r mid)\n"
        "else()\nset(r on)\nendif()"
    )
    assert interpreted(source, tmp_path).variables["r"] == "off"
    assert interpreted(source, tmp_path, variables={"roofit": "ON"}).variables["r"] == "on"
    both = {"roofit": "ON", "xml": "ON"}
    assert interpreted(source, tmp_path, variables=both).variables["r"] == "mid"


def test_if_compares_strings_numbers_versions_and_lists(tmp_path):
    source = (
        "set(l a b)\nif(b IN_LIST l)\nset(in 1)\nendif()\n"
        'if("x" STREQUAL "x")\nset(eq 1)\nendif()\n'
        "if(3 GREATER_EQUAL 2)\nset(ge 1)\nendif()\n"
        "if(1.10 VERSION_GREATER 1.9)\nset(v 1)\nendif()\n"
        "if(TARGET Gui)\nset(t 1)\nendif()\nif(DEFINED l)\nset(d 1)\nendif()\n"
        "if(abc MATCHES ^a)\nset(m 1)\nendif()\nif(ON)\nset(on 1)\nendif()"
    )
    found = interpreted(source, tmp_path, targets={"Gui"}).variables
    assert all(found.get(name) == "1" for name in ("in", "eq", "ge", "v", "t", "d", "m", "on"))


def test_foreach_sets_variables_named_by_its_items(tmp_path):
    source = "set(xs p q)\nforeach(t ${xs})\nset(${t}-depends dep-${t})\nendforeach()\n"
    source += (
        "foreach(u IN LISTS xs)\nset(last ${u})\nendforeach()\nforeach(w IN ITEMS k)\nendforeach()"
    )
    found = interpreted(source, tmp_path).variables
    assert found["p-depends"] == "dep-p" and found["last"] == "q" and found["w"] == "k"


def test_string_replace_and_environment_expansion(tmp_path):
    it = interpreted(
        'string(REPLACE ".C" "" n a/b.C)\nset(e "$ENV{HOME_X}")', tmp_path, environ={"HOME_X": "h"}
    )
    assert it.variables["n"] == "a/b" and it.variables["e"] == "h"


def test_glob_stars_stay_within_a_directory():
    assert glob_regex("a/*.C") == r"a/[^/]*\.C"
    assert glob_regex("df10[2-7]*") == r"df10[2-7][^/]*"
    assert glob_regex("x[!ab]?") == r"x[^ab][^/]"


def test_file_glob_finds_files_and_recurse_finds_them_deeper(tmp_path):
    for name in ("a/x.C", "a/b/y.C", "z.py"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("")
    it = interpreted(
        "file(GLOB flat RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} a/*.C)\n"
        "file(GLOB_RECURSE deep RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} *.C)\nfile(WRITE f x)",
        tmp_path,
    )
    assert it.values("flat") == ["a/x.C"]
    assert it.values("deep") == ["a/b/y.C", "a/x.C"]


def test_root_add_test_is_recorded_with_its_sections(tmp_path):
    it = interpreted(
        'ROOT_ADD_TEST(tutorial-x COMMAND root -b -q /s/x.C PASSRC 255 FAILREGEX "Error in <" '
        "LABELS tutorial longtest DEPENDS tutorial-h ENVIRONMENT A=1 TIMEOUT 60 PYTHON_DEPS numpy "
        "WILLFAIL)",
        tmp_path,
    )
    (test,) = it.tests
    assert test.passrc == 255 and test.failregex == ("Error in <",)
    assert test.depends == ("tutorial-h",) and test.timeout == 60.0 and test.will_fail
    assert test.python_deps == ("numpy",) and test.labels == ("tutorial", "longtest")


def test_python_modules_and_processes_set_their_result_variables(tmp_path):
    it = interpreted(
        "ROOT_FIND_PYTHON_MODULE(torch)\nROOT_FIND_PYTHON_MODULE(numpy)\n"
        "execute_process(COMMAND x RESULT_VARIABLE rc)\n"
        'cmake_path(CONVERT "a;b" TO_NATIVE_PATH_LIST o)',
        tmp_path,
        module=lambda name: name == "numpy",
    )
    assert it.variables["ROOT_TORCH_FOUND"] == "FALSE"
    assert it.variables["ROOT_NUMPY_FOUND"] == "TRUE"
    assert it.variables["rc"] == "1" and it.variables["o"] == "a;b"


# --- the catalogue ---------------------------------------------------------

#: A tutorials CMakeLists shaped like ROOT's: vetoes, dependencies, a return code, a loop.
MINI_CMAKE = """
set(gui_veto gui/*.C)
if(NOT roofit)
  set(roofit_veto roofit/*.C)
endif()
set(odd_veto odd/*.C)
set(all_veto hsimple.C ${gui_veto} ${roofit_veto} ${odd_veto})
set(returncode_1 hist/rc.C)
set(hist-reader-depends tutorial-hist-writer)
file(GLOB_RECURSE tutorials RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} *.C)
file(GLOB tutorials_veto RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} ${all_veto})
list(REMOVE_ITEM tutorials ${tutorials_veto})
ROOT_ADD_TEST(tutorial-hsimple COMMAND ${ROOT_root_CMD} -b -n -q
    ${CMAKE_CURRENT_SOURCE_DIR}/hsimple.C
    PASSRC 255)
foreach(t ${tutorials})
  list(FIND returncode_1 ${t} index)
  if(index EQUAL -1)
    set(rc 0)
  else()
    set(rc 255)
  endif()
  string(REPLACE ".C" "" tname ${t})
  string(REPLACE "/" "-" tname ${tname})
  ROOT_ADD_TEST(tutorial-${tname} COMMAND root -b -q ${CMAKE_CURRENT_SOURCE_DIR}/${t}
    PASSRC ${rc} FAILREGEX "Error in <" DEPENDS tutorial-hsimple ${${tname}-depends})
endforeach()
"""

#: The files of that fixture tree.
MINI_FILES = (
    "hsimple.C", "hist/writer.C", "hist/reader.C", "hist/rc.C", "gui/g.C", "roofit/r.C",
    "odd/o.C", "hist/helper.py", "hist/.hidden/x.C",
)  # fmt: skip


@pytest.fixture
def tree(tmp_path):
    for name in MINI_FILES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("{}\n")
    (tmp_path / "CMakeLists.txt").write_text(MINI_CMAKE)
    return tmp_path


def test_discovery_finds_every_tutorial_language_but_hidden_files(tree):
    found = cat.discover(tree)
    assert "hist/helper.py" in found and "hsimple.C" in found
    assert not any(".hidden" in path for path in found)


def test_the_catalogue_says_why_each_file_is_not_run(tree):
    found = cat.catalog(tree, {"ROOT_root_CMD": "root"})
    assert found["gui/g.C"].vetoed == "needs a display (GUI)"
    assert found["roofit/r.C"].vetoed == "needs ROOT built with roofit"
    assert found["odd/o.C"].vetoed == "needs ROOT built with odd"
    assert found["hist/helper.py"].vetoed == cat.NOT_A_TEST
    assert cat.catalog(tree, {"roofit": "ON"})["roofit/r.C"].vetoed is None


def test_the_catalogue_keeps_ci_return_codes_flags_and_dependencies(tree):
    found = cat.catalog(tree, {})
    assert found["hsimple.C"].passrc == 255 and found["hsimple.C"].flags == ("-b", "-n", "-q")
    assert found["hist/rc.C"].passrc == 255
    assert found["hist/reader.C"].depends == ("hsimple.C", "hist/writer.C")
    assert found["hist/reader.C"].area == "hist" and found["hsimple.C"].area == "(top)"
    assert found["hist/reader.C"].language == "cxx" and found["hist/helper.py"].language == "py"


def test_a_vetoed_tutorial_still_comes_after_those_whose_files_it_reads(tree):
    """ROOT declares no test for ``tree110_copy.C``, but says that it would read what
    ``tree108_tree.C`` writes: run on its own it would fail for want of the file."""
    (tree / "CMakeLists.txt").write_text(
        MINI_CMAKE + "set(gui-g-depends tutorial-hist-writer tutorial-odd-o tutorial-gui-g gone)\n"
        "set(odd-o-depends tutorial-hist-helper-py)\n"
    )
    found = cat.catalog(tree, {})
    assert found["gui/g.C"].vetoed == "needs a display (GUI)"
    assert found["gui/g.C"].depends == ("hist/writer.C", "odd/o.C")
    assert found["odd/o.C"].depends == ("hist/helper.py",)
    assert found["roofit/r.C"].depends == ()


def test_a_directory_without_cmakelists_is_all_tutorials(tree):
    (tree / "CMakeLists.txt").unlink()
    assert all(t.vetoed is None for t in cat.catalog(tree, {}).values())


def test_dependencies_come_first_and_waves_respect_them(tree):
    found = cat.catalog(tree, {})
    assert cat.closure(found, ["hist/reader.C"]) == ["hsimple.C", "hist/writer.C", "hist/reader.C"]
    waves = cat.levels(found, ["hist/reader.C", "hist/rc.C"])
    assert waves[0] == ["hsimple.C"] and "hist/reader.C" in waves[2]


def test_selection_is_by_directory_or_file_prefix():
    paths = ["hist/a.C", "histv/b.C", "io/c.C"]
    assert selected(paths, ["hist/"]) == ["hist/a.C"]
    assert selected(paths, ["io/c.C"]) == ["io/c.C"]
    assert selected(paths, []) == paths


def test_cmake_variables_derive_the_names_cmake_tests():
    variables = cmake_variables(frozenset({"imt", "roofit"}), Path("/x/tutorials"), "py")
    assert variables["TBB_FOUND"] == "ON" and variables["roofit"] == "ON"
    assert variables["Python3_EXECUTABLE"] == "py" and "GRAPHVIZ_FOUND" not in variables
    assert targets(frozenset({"cocoa"})) == {"Gui"} and targets(frozenset()) == set()


# --- comparison ------------------------------------------------------------


def test_normalising_drops_what_differs_between_runs():
    text = (
        "Processing /tmp/x/hsimple.C...\nobject at 0x7ffe12ab\nReal time 0:00:01, CP time 0.5\n"
        "made on Mon Jan  5 10:11:12 2026\n\n  a    b  \n/w/dir/file"
    )
    lines = compare.normalise(text, {"/w/dir": "<workdir>"})
    assert lines == ["object at 0x<addr>", "made on <date>", "a b", "<workdir>/file"]


def test_where_a_member_points_is_masked_with_no_0x_before_it():
    lines = compare.normalise("fHigh = (TRefArray*)6000024e0a50\nf = (x*)2a")
    assert lines == ["fHigh = (TRefArray*)0x<addr>", "f = (x*)2a"]


def test_an_address_printed_straight_after_text_is_masked_and_a_short_hex_number_is_not():
    """tree131_clones_event's constructor prints ``"ctor TMrbSubevent_Caen" << this``: the
    address follows a letter, with no word boundary before it, and still differs run to run."""
    lines = compare.normalise("ctor TMrbSubevent_Caen0x60000a389b00\nmask0x1f\nid 0x2a")
    assert lines == ["ctor TMrbSubevent_Caen0x<addr>", "mask0x1f", "id 0x<addr>"]


def test_the_day_pythias_banner_was_printed_is_masked_and_no_other_date_in_words_is():
    lines = compare.normalise(
        "Now is 08 Dec 2026 at 21:14:05 |\nThe first run was taken on 08 Dec 2026"
    )
    assert lines == ["Now is <date> at <time> |", "The first run was taken on 08 Dec 2026"]


def test_a_stopwatchs_times_are_masked_and_the_rest_of_its_line_kept():
    """minuit2FitBench2D.C prints each fitter's real and CPU time, which differ run to run."""
    lines = compare.normalise("Fumili, npass=0  : RT=  2.013 s, Cpu=  0.110 s\nRT= 1 s")
    assert lines == ["Fumili, npass=0 : RT=<time>, Cpu=<time>", "RT= 1 s"]


def test_an_rntuple_readers_times_and_bandwidths_are_masked_and_its_counts_kept():
    """ntpl005_introspection prints the reader's metrics: two runs of ROOT's read the same
    bytes in different times."""
    lines = compare.normalise(
        "R.timeWallRead|ns|wall clock time spent reading|903917\n"
        "R.bwRead|MB/s|bandwidth compressed bytes read per second|7660.725487\n"
        "R.nRead||number of byte ranges read|2"
    )
    assert lines == ["R.timeWallRead|ns|wall clock time spent reading|<time>",
                     "R.bwRead|MB/s|bandwidth compressed bytes read per second|<time>",
                     "R.nRead||number of byte ranges read|2"]  # fmt: skip


@pytest.mark.parametrize("duration", ["0", "82.593169", "5e+2"])
def test_split_execution_timings_keep_the_benchmark_results(duration):
    """The Python Bayesian tutorial prints its execution time on the following line."""
    text = (
        f"Algorithm 2 was performed in :\n{duration} seconds. \ninterval = [1.2, 2.3]"
    )
    assert compare.normalise(text) == [
        "Algorithm 2 was performed in :", "<time> seconds.", "interval = [1.2, 2.3]"
    ]


@pytest.mark.parametrize("text", [
    "82.593169 seconds.",
    "Decay lifetime:\n82.593169 seconds.",
    "Algorithm was performed in :\ninterval = 12\n82.593169 seconds.",
    "Algorithm was performed in :\n-82.593169 seconds.",
    "Algorithm was performed in :\n82.593169 counts.",
])
def test_physical_values_and_other_lines_are_not_masked(text):
    assert "<time>" not in "\n".join(compare.normalise(text))


def test_different_intervals_still_fail_after_execution_times_are_normalized():
    expected = "Algorithm was performed in :\n82.593169 seconds.\ninterval = [1.2, 2.3]"
    actual = "Algorithm was performed in :\n103.591667 seconds.\ninterval = [1.2, 2.4]"
    assert compare.compare_streams(expected, actual, ({}, {}), TOLERANCE) is not None
    assert compare.compare_streams(
        expected, actual.replace("2.4", "2.3"), ({}, {}), TOLERANCE
    ) is None


def test_a_changed_benchmark_title_is_still_a_difference():
    expected = "Algorithm 2 was performed in :\n82.593169 seconds."
    actual = "Algorithm 3 was performed in :\n103.591667 seconds."
    assert compare.compare_streams(expected, actual, ({}, {}), TOLERANCE) is not None


def test_numbers_are_equal_within_the_relative_tolerance():
    assert compare.same_line("mean = 1.0000001", "mean = 1.0", TOLERANCE)
    assert not compare.same_line("mean = 1.1", "mean = 1.0", TOLERANCE)
    assert not compare.same_line("mean = 1", "median = 1", TOLERANCE)
    assert compare.same_line("x nan", "x nan", TOLERANCE)
    assert not compare.same_line("x nan", "x 1", TOLERANCE)


def test_printed_decimals_one_unit_apart_in_their_last_digit_are_equal():
    assert compare.same_line("Fval = 8.44652e-07", "Fval = 8.44653e-07", TOLERANCE)
    assert compare.same_line("nbkg = 504.206 +/- 39.3066", "nbkg = 504.206 +/- 39.3065", TOLERANCE)
    assert not compare.same_line("Fval = 8.44652e-07", "Fval = 8.44654e-07", TOLERANCE)
    assert not compare.same_line("p = 0.1", "p = 0.2", TOLERANCE)  # one unit, but 100%
    assert not compare.same_line("entries = 100001", "entries = 100002", TOLERANCE)  # a count


def test_minuits_estimated_distance_to_minimum_is_compared_within_a_percent():
    assert compare.same_line("Edm = 2.04915e-05", "Edm = 2.04909e-05", TOLERANCE)
    assert compare.same_line(
        "FCN value: 19.9696, estimated distance to minimum: 7.31602e-08",
        "FCN value: 19.9696, estimated distance to minimum: 7.3256e-08",
        TOLERANCE,
    )
    assert not compare.same_line("Edm = 2.04915e-05", "Edm = 2.2e-05", TOLERANCE)
    assert not compare.same_line("Edm = 1e-07, Fval = 2.04915", "Edm = 1e-07, Fval = 2.04909",
                                 TOLERANCE)  # only Edm itself is loosened


def test_compressed_sizes_are_masked_and_uncompressed_totals_kept():
    one = "*Entries : 10000 : Total = 243106 bytes  File  Size =     224028 *"
    two = "*Entries : 10000 : Total = 243106 bytes  File  Size =     223671 *"
    assert compare.normalise(one) == compare.normalise(two)
    assert compare.normalise("*Baskets : 3 : Basket Size= 32000 bytes  Compression=   1.08 *") == [
        "*Baskets : 3 : Basket Size= 32000 bytes Compression = <ratio> *"
    ]
    assert compare.normalise("* : : Tree compression factor =   1.08 *") == [
        "* : : Tree compression factor = <ratio> *"
    ]
    assert compare.normalise(one.replace("243106", "243107")) != compare.normalise(two)


def test_a_benchmarks_speed_is_masked_as_its_timings_are():
    one = "*  ROOTMARKS =3334.5   *  Root6.40.04   20260827/0"
    two = "*  ROOTMARKS = 153.9   *  Root6.40.04   20260827/0"
    assert compare.normalise(one) == compare.normalise(two)
    assert compare.normalise(one) != compare.normalise(two.replace("20260827", "20250417"))


@pytest.mark.parametrize(("one", "two", "other"), [
    ("KEY: TProcessID\tProcessID0;1\t75ffc25d-f325-11f1-aaf9-1b01a8c0beef",
     "KEY: TProcessID\tProcessID0;1\tb0938fd7-5d1b-4189-ac48-8dee8c0f087b",
     "KEY: TProcessID\tProcessID1;1\tb0938fd7-5d1b-4189-ac48-8dee8c0f087b"),
    ('<Info name="Host" value="Darwin a.local 24.6.0 arm64"/>',
     '<Info name="Host" value="xrdroot"/>',
     '<Info name="Dir" value="xrdroot"/>'),
    ('<Info name="TrainingTime" value="1.97601318e-03"/>',
     '<Info name="TrainingTime" value="8.00792011e-04"/>',
     '<Info name="Creator" value="8.00792011e-04"/>'),
    ("Host           : Darwin a.local 24.6.0 arm64", "Host           : xrdroot",
     "Training events: xrdroot"),
    ('<Info name="TrainingTime" value="5.2e-02"/>', '<Info name="TrainingTime" value="3.9e-01"/>',
     '<Info name="TrainingEvents" value="5.2e-02"/>'),
    (" Time for new Vector 0.246163  0.23", " Time for new Vector 1.70679  1.69896",
     " Time for old Vector 1.70679  1.69896"),
    ("Time using TF1::Integral :\t\t\t0.209013", "Time using TF1::Integral :\t\t\t9.09989e-05",
     "Time using TF2::Integral :\t\t\t0.209013"),
    ("Best path found with tau = 0.0800 after 0.913 sec      ",
     "Best path found with tau = 0.0800 after 2 sec      ",
     "Best path found with tau = 0.0900 after 2 sec      "),
    ("          : 1 |     0.668007    0.627344     0.07449    0.007047      165117           0",
     "          : 1 |     0.668007    0.627344   0.0626641  0.00369092      188832           0",
     "          : 1 |     0.668007    0.627344   0.0626641  0.00369092      188832           1"),
    ("          : 1 |     0.668007    0.627344     0.07449    0.007047      165117           0",
     "          : 1 |     0.668007    0.627344   0.0626641  0.00369092      188832           0",
     "          : 1 |     0.668007    0.627345   0.0626641  0.00369092      188832           0"),
])  # fmt: skip
def test_what_is_one_machines_or_one_moments_is_masked_and_what_it_is_of_is_not(one, two, other):
    assert compare.normalise(one) == compare.normalise(two) != compare.normalise(other)


#: The program each side says wrote the file: ROOT names itself in 13 bytes, and xrdroot's own
#: name and version happen to take 13 as well, so a file's header measures the same either way.
WRITERS = compare.Writers(ours="xrdroot 0.1.0", theirs="ROOT v6.40.04")

#: The pair ntpl005_introspection was measured with, before xrdroot's name carried a version:
#: thirteen bytes of ROOT's name against seven, which is what moved its header by ten bytes.
BEFORE = compare.Writers(ours="xrdroot", theirs="ROOT v6.40.04")


def test_the_program_a_file_says_wrote_it_is_masked_on_both_sides():
    """ntpl005_introspection prints the writer a reader finds in the file's header."""
    root = "writer: ROOT v6.40.04"
    mine = "writer: xrdroot 0.1.0"
    assert compare.normalise(root, (), WRITERS) == compare.normalise(mine, (), WRITERS)
    assert compare.compare_streams(root, mine, ({}, {}), TOLERANCE, False, WRITERS) is None
    # Without the writers there is nothing to mask, and the two names are a difference.
    assert compare.compare_streams(root, mine, ({}, {}), TOLERANCE) is not None


def test_a_header_size_moved_by_the_writer_names_length_is_the_same_header():
    """The header counts the writer's name's bytes, so ROOT's 159 B and xrdroot's 149 B are one.

    149 is what xrdroot printed while it called itself ``"xrdroot"``: thirteen bytes of ROOT's
    name against seven, and ten bytes of header once the block was compressed.
    """
    assert BEFORE.shift == len("ROOT v6.40.04") - len("xrdroot")
    assert compare.compare_streams(
        "  Header size:      159 B", "  Header size:      149 B", ({}, {}), TOLERANCE, False, BEFORE
    ) is None
    assert compare.compare_streams(  # a header size further out than the name can move it
        "  Header size:      159 B", "  Header size:      145 B", ({}, {}), TOLERANCE, False, BEFORE
    ) is not None


@pytest.mark.parametrize("root,mine", [
    ("  Footer size:      286 B", "  Footer size:      275 B"),  # a footer holds no name
    ("  # Fields:         5", "  # Fields:         6"),
    ("  # Entries:        500000", "  # Entries:        499999"),
    ("  Size on storage:  9993918 B", "  Size on storage:  9993000 B"),  # not the header
    ("  Header size:      159.5 B", "  Header size:      158.5 B"),  # a header, but not bytes
])
def test_a_line_that_differs_in_anything_but_the_writer_is_still_a_difference(root, mine):
    assert compare.compare_streams(root, mine, ({}, {}), TOLERANCE, False, BEFORE) is not None
    assert compare.compare_streams(root, mine, ({}, {}), TOLERANCE, False, WRITERS) is not None


def test_two_names_of_one_length_shift_nothing_so_a_moved_header_size_is_another_header():
    assert WRITERS.shift == 0
    assert compare.compare_streams(
        "  Header size:      159 B", "  Header size:      158 B", ({}, {}), TOLERANCE, False,
        WRITERS,
    ) is not None  # fmt: skip


def test_the_first_differing_line_is_reported_with_both_sides():
    found = compare.first_difference(["a 1", "b 2"], ["a 1", "b 3"], TOLERANCE)
    assert found == "line 2: ROOT 'b 2', xrdroot 'b 3'"
    shorter = compare.first_difference(["a", "b"], ["a"], TOLERANCE)
    assert shorter is not None and shorter.startswith("line 2: only ROOT goes on")
    assert compare.first_difference(["a"], ["a"], TOLERANCE) is None


def test_streams_are_compared_each_by_its_own_paths():
    paths = ({"/r": "<workdir>"}, {"/x": "<workdir>"})
    assert compare.compare_streams("in /r/f", "in /x/f", paths, TOLERANCE) is None


def _clip(text: str) -> str:
    """A stream as a run keeps it: ``runner``'s clipping, with a small limit."""
    return f"{text[:60]}\n[... {len(text) - 120} characters elided ...]\n{text[-60:]}"


def test_clipped_streams_are_compared_on_the_whole_lines_both_kept():
    """ROOT's stream has the driver's line, so the two are clipped at different lines."""
    body = "".join(f"row {n}\n" for n in range(40))
    paths = ({}, {})
    root, mine = _clip("Processing t.C...\n" + body), _clip(body)
    assert compare.compare_streams(root, mine, paths, TOLERANCE) is None
    assert compare.compare_streams(root, body, paths, TOLERANCE) is None
    wrong_head = _clip(body.replace("row 1\n", "row X\n"))
    assert compare.compare_streams(root, wrong_head, paths, TOLERANCE).startswith("line 2")
    wrong_tail = _clip(body.replace("row 38\n", "row X\n"))
    found = compare.compare_streams(root, wrong_tail, paths, TOLERANCE)
    assert found.startswith("in the last 8 lines kept, line 7")


def _histogram_file(path: Path, counts: list[float]) -> Path:
    h = Histogram.book("h", (len(counts), 0.0, float(len(counts))))
    h.fill(np.arange(len(counts)) + 0.5, weight=np.asarray(counts, dtype=float))
    with create(str(path)) as out:
        out["h"] = h
    return path


def test_root_files_are_compared_key_by_key(tmp_path):
    one = _histogram_file(tmp_path / "a.root", [1, 2, 3])
    two = _histogram_file(tmp_path / "b.root", [1, 2, 4])
    assert compare.compare_root_files(one, one, TOLERANCE) == []
    assert "contents differ" in compare.compare_root_files(one, two, TOLERANCE)[0]
    (tmp_path / "bad.root").write_bytes(b"nope")
    unread = compare.compare_root_files(one, tmp_path / "bad.root", TOLERANCE)
    assert unread[0].startswith("cannot read:")


def _png(path: Path, pixels) -> Path:
    from matplotlib import image

    image.imsave(str(path), np.asarray(pixels, dtype=float), cmap="gray", vmin=0, vmax=1)
    return path


def test_images_score_near_one_alike_and_lower_apart(tmp_path):
    white = _png(tmp_path / "w.png", np.ones((50, 70)))
    black = _png(tmp_path / "b.png", np.zeros((50, 70)))
    other = _png(tmp_path / "o.png", np.ones((40, 60)))
    assert compare.image_similarity(white, white).score == 1.0
    assert compare.image_similarity(white, black).score < 0.1
    assert "sizes" in compare.image_similarity(white, other).note
    (tmp_path / "junk.png").write_bytes(b"not a png")
    assert "cannot decode" in compare.image_similarity(white, tmp_path / "junk.png").note


def test_no_gentler_score_stands_in_for_the_comparer_that_is_missing(tmp_path, monkeypatch):
    white = _png(tmp_path / "w.png", np.ones((5, 5)))
    assert compare.image_similarity(white, white).method == compare.COMPARER
    monkeypatch.setitem(sys.modules, "xrdroot.pyroot.graphics", None)
    with pytest.raises(ValueError, match="Pictures cannot be compared, so nothing was judged"):
        compare.image_similarity(white, white)
    monkeypatch.setattr(compare, "COMPARER", "xrdroot.pyroot.core.no_such_comparer")
    with pytest.raises(ValueError, match="no_such_comparer could not be loaded"):
        compare.strict_comparer()


def _files(tmp_path: Path, side: str, contents: dict) -> tuple[Path, dict]:
    root = tmp_path / side
    root.mkdir()
    for name, text in contents.items():
        (root / name).write_bytes(text)
    return root, {name: runner.checksum(root / name) for name in contents}


def test_outputs_are_compared_by_kind_and_missing_ones_said(tmp_path):
    left, ours = _files(
        tmp_path, "l", {"a.txt": b"v 1\n", "b.pdf": b"1", "c.bin": b"1", "d.txt": b"x"}
    )
    right, theirs = _files(tmp_path, "r", {"a.txt": b"v 2\n", "b.pdf": b"2", "c.bin": b"2"})
    found = {c.name: c for c in compare.compare_files(ours, theirs, (left, right), TOLERANCE)}
    assert found["a.txt"].differences and not found["b.pdf"].differences
    assert found["c.bin"].differences == ["c.bin: contents differ"]
    assert found["d.txt"].differences == ["d.txt: ROOT wrote it, xrdroot did not"]
    assert compare.extra_files(theirs, ours) == ["d.txt"]


def test_a_dot_graph_is_the_same_lines_in_any_order(tmp_path):
    """RooFit orders a graph's edges by the objects' addresses: the lines matter, not the order."""
    left, ours = _files(tmp_path, "l", {"g.dot": b'"a" -> "b";\n"a" -> "c";\n'})
    right, theirs = _files(tmp_path, "r", {"g.dot": b'"a" -> "c";\n"a" -> "b";\n'})
    found = next(compare.compare_files(ours, theirs, (left, right), TOLERANCE))
    assert (found.kind, found.differences) == ("unordered", [])
    (right / "g.dot").write_bytes(b'"a" -> "d";\n"a" -> "b";\n')
    again = next(compare.compare_files(ours, {"g.dot": "x"}, (left, right), TOLERANCE))
    assert again.differences[0].startswith("g.dot: line 2")


def test_image_outputs_carry_their_score(tmp_path):
    (tmp_path / "l").mkdir()
    (tmp_path / "r").mkdir()
    _png(tmp_path / "l" / "c.png", np.ones((20, 20)))
    _png(tmp_path / "r" / "c.png", np.zeros((20, 20)))
    sums = ("1", "2")
    found = compare.compare_file(
        "c.png", tmp_path / "l/c.png", tmp_path / "r/c.png", sums, TOLERANCE
    )
    assert found.score is not None and found.differences[0].startswith("c.png: similarity")
    assert found.method == compare.COMPARER
    gone = compare.compare_file("c.png", tmp_path / "x.png", tmp_path / "y.png", sums, TOLERANCE)
    assert "too large" in gone.differences[0]


# --- classification --------------------------------------------------------


def _traceback(last: str) -> str:
    return f'Traceback (most recent call last):\n  File "x.py", line 3, in <module>\n{last}\n'


def test_a_missing_pyroot_name_is_unsupported_by_name():
    stderr = _traceback("AttributeError: ROOT has TLorentzVector; xrdroot.pyroot does not yet")
    assert classify.failure(result(exit_code=1, stderr=stderr)) == (
        "UNSUPPORTED",
        "missing ROOT.TLorentzVector",
    )


def test_a_coloured_traceback_is_classified_as_its_plain_self():
    """Python 3.13 and later colour a traceback when ``FORCE_COLOR`` is set, as CI sets it."""
    coloured = (
        "\x1b[1;35mTraceback (most recent call last)\x1b[0m:\n"
        '  File \x1b[35m"x.py"\x1b[0m, line \x1b[35m3\x1b[0m, in \x1b[35m<module>\x1b[0m\n'
        "\x1b[1;35mAttributeError\x1b[0m: \x1b[35mROOT has TLorentzVector; xrdroot.pyroot does"
        " not yet\x1b[0m\n"
    )
    assert classify.failure(result(exit_code=1, stderr=coloured)) == (
        "UNSUPPORTED",
        "missing ROOT.TLorentzVector",
    )
    said = classify.failure(result(exit_code=2, stderr="\x1b[31mxrdroot run: no such file\x1b[0m"))
    assert said == ("FAIL", "no such file")
    assert classify.failure(result(exit_code=3, stderr="\x1b[31mboom\x1b[0m")).reason == (
        "exit 3: boom"
    )


def test_a_missing_method_is_named_by_its_class():
    stderr = _traceback("AttributeError: 'TLorentzVector' object has no attribute 'Boost'")
    assert classify.failure(result(exit_code=1, stderr=stderr)).reason == (
        "missing ROOT.TLorentzVector.Boost"
    )
    module = _traceback("AttributeError: module 'xrdroot.pyroot' has no attribute 'TF1'")
    assert classify.failure(result(exit_code=1, stderr=module)).reason == "missing ROOT.TF1"


def test_refusals_by_name_are_unsupported_and_crashes_fail_masked():
    refused = _traceback("xrdroot.errors.UnsupportedFeatureError: TTree::Draw with option 'x'")
    assert classify.failure(result(exit_code=1, stderr=refused)).status == "UNSUPPORTED"
    crashed = _traceback("ValueError: bad value 3.5 at /some/where/file.py line 12")
    assert classify.failure(result(exit_code=1, stderr=crashed)) == (
        "FAIL",
        "ValueError: bad value <n> at <path> line <n>",
    )
    module = _traceback("ModuleNotFoundError: No module named 'xrdroot.pyroot'")
    assert classify.failure(result(exit_code=1, stderr=module)).reason.startswith("ModuleNotFound")


def test_timeouts_signals_and_cli_refusals_have_reasons():
    assert classify.failure(result(exit_code=None, timed_out=True)).reason == "timeout"
    assert classify.failure(result(exit_code=-11)).reason == "killed by signal 11"
    assert classify.failure(result(exit_code=None, stderr="cannot start")).reason.startswith("did")
    said = classify.failure(result(exit_code=2, stderr="xrdroot run: goto is not supported"))
    assert said == ("UNSUPPORTED", "goto is not supported")
    named = classify.failure(
        result(exit_code=2, stderr="xrdroot run: ROOT has TF3; xrdroot.pyroot does not yet")
    )
    assert named.reason == "missing ROOT.TF3"
    assert (
        classify.failure(result(exit_code=2, stderr="xrdroot run: no such file")).status == "FAIL"
    )
    assert classify.failure(result(exit_code=3, stderr="")).reason == "exit 3: no message"


def test_the_oracle_fails_by_its_own_ci_rules():
    assert classify.oracle_failure(result(exit_code=255), 255, ()) is None
    assert classify.oracle_failure(result(exit_code=0), 255, ()) == "ROOT exited 0, CI expects 255"
    printed = classify.oracle_failure(
        result(stderr="Error in <TFile::Open>: no"), 0, ["Error in <"]
    )
    assert printed is not None and printed.startswith("ROOT printed")
    assert classify.oracle_failure(result(timed_out=True), 0, ()) == "ROOT timed out"


# --- running ---------------------------------------------------------------


def test_a_run_is_stopped_at_its_timeout(tmp_path):
    done = runner.execute([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, {}, 0.5)
    assert done.timed_out and done.exit_code is None and done.runtime < 10
    missing = runner.execute([str(tmp_path / "nothing")], tmp_path, {}, 5)
    assert missing.exit_code is None and missing.stderr.startswith("cannot start")


def test_long_streams_keep_their_head_and_tail():
    clipped = runner._clipped("a" * runner.STREAM_LIMIT + "b" * 10)
    assert "elided" in clipped and clipped.endswith("b" * 10)


def test_a_sandbox_holds_neighbours_and_inputs_and_keeps_only_outputs(tmp_path):
    source = tmp_path / "src"
    (source / "data").mkdir(parents=True)
    (source / "t.py").write_text("x")
    (source / "data" / "in.txt").write_text("in")
    inputs = tmp_path / "dep"
    inputs.mkdir()
    (inputs / "hsimple.root").write_text("h")
    code = (
        "import os; assert os.path.exists('hsimple.root') and os.path.exists('data/in.txt');"
        "open('out.txt','w').write('o'); open('lib.so','w').write('');"
        "os.makedirs('sub'); open('sub/deep.txt','w').write('d'); print(os.getcwd())"
    )
    sandbox = runner.Sandbox(source, (inputs,), tmp_path / "keep", tmp_path / "scratch")
    done = runner.run_in_sandbox(sandbox, [sys.executable, "-c", code], {}, 60)
    assert done.exit_code == 0, done.stderr
    assert sorted(done.files) == ["out.txt", "sub/deep.txt"]
    assert (tmp_path / "keep" / "sub" / "deep.txt").read_text() == "d"
    assert done.stdout.strip() == done.workdir


def test_run_results_round_trip_through_json(tmp_path):
    first = result(files={"a": "1"}, note="n")
    first.save(tmp_path / "r.json")
    assert runner.RunResult.load(tmp_path / "r.json") == first


# --- the harness, end to end with stand-ins ----------------------------------


def _script(path: Path, body: str) -> Path:
    path.write_text(f"#!{sys.executable}\nimport sys, os\n{body}\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


FAKE_ROOT = """
name = sys.argv[-1]
if 'hsimple' in name:
    open('hsimple.root', 'w').write('h')
    sys.exit(255)
if 'broken' in name:
    print('Error in <TFile::Open>: gone'); sys.exit(0)
assert os.path.exists('hsimple.root')
print('Processing', name, '...'); print('mean', 1.0)
open('out.txt', 'w').write('same')
"""

FAKE_XRDROOT = """
name = sys.argv[-1]
if 'reader' in name:
    raise AttributeError('ROOT has TLorentzVector; xrdroot.pyroot does not yet')
if 'rc' in name:
    print('mean', 2.0)
else:
    print('mean', 1.0000000001)
open('out.txt', 'w').write('same')
"""


@pytest.fixture
def harness(tree, tmp_path):
    (tree / "hist" / "broken.C").write_text("{}")
    (tree / "CMakeLists.txt").write_text(MINI_CMAKE)
    found = cat.catalog(tree, {"ROOT_root_CMD": "root"})
    fake_root = _script(tmp_path / "root", FAKE_ROOT)
    fake_xrd = _script(tmp_path / "xrd", FAKE_XRDROOT)
    oracle = Oracle(root=str(fake_root), version="6.0-test", python=sys.executable)
    settings = Settings(
        tutorials=tree, cache=tmp_path / "cache", jobs=2, timeout=60, only=("hist/",)
    )
    made = Harness(settings, found, oracle, log=lambda line: None)
    made.has_run = True
    made.xrdroot_command = lambda tutorial: [str(fake_xrd), Path(tutorial.path).name]
    return made


def test_the_harness_judges_every_selected_tutorial(harness):
    records = {record["path"]: record for record in harness.run()}
    assert records["hist/writer.C"]["status"] == "PASS"
    assert records["hist/reader.C"]["status"] == "UNSUPPORTED"
    assert records["hist/reader.C"]["reason"] == "missing ROOT.TLorentzVector"
    assert records["hist/rc.C"]["status"] == "ORACLE-FAIL"
    assert records["hist/broken.C"]["reason"].startswith("ROOT printed")
    assert records["hist/helper.py"]["status"] == "SKIP"
    assert "hsimple.C" not in records


def test_oracle_runs_are_cached_by_their_key(harness):
    harness.run()
    again = Harness(harness.settings, harness.tutorials, harness.oracle, log=lambda line: None)
    again.has_run, again.xrdroot_command = True, harness.xrdroot_command
    records = {record["path"]: record for record in again.run()}
    assert records["hist/writer.C"]["oracle"]["cached"] is True
    tutorial = harness.tutorials["hist/writer.C"]
    assert oracle_key(tutorial, harness.settings.tutorials, "a", []) != oracle_key(
        tutorial, harness.settings.tutorials, "b", []
    )


def test_output_differences_make_a_diff(harness):
    harness.tutorials["hist/rc.C"] = cat.Tutorial("hist/rc.C", test="t", depends=("hsimple.C",))
    records = {record["path"]: record for record in harness.run()}
    assert records["hist/rc.C"]["status"] == "DIFF"
    assert records["hist/rc.C"]["reason"] == "stdout"


def test_xrdroot_runs_a_macro_without_logon_macros_when_root_does(tree, tmp_path):
    made = Harness(Settings(tutorials=tree), {}, None, log=lambda line: None)
    made.has_run = True
    quiet = made.xrdroot_command(cat.Tutorial("hsimple.C", flags=("-b", "-n", "-q")))
    assert quiet is not None and quiet[-2:] == ["-n", "hsimple.C"]
    loud = made.xrdroot_command(cat.Tutorial("demoshelp.C"))
    assert loud is not None and loud[-2:] == ["run", "demoshelp.C"]


def test_a_tutorial_that_seeds_from_the_clock_is_given_one_seed_on_both_sides(tree, tmp_path):
    """``gRandom->SetSeed()`` with no argument takes ROOT's seed from the clock, so ROOT's
    own run and xrdroot's are told one number, as a line before the macro and as ``--seed``."""
    tutorial = cat.Tutorial("io/tree/tree121_hvector.C")
    seed = harnessing.clock_seed(tutorial.path)
    assert seed == 12345
    oracle = Oracle(root="/opt/root/bin/root", version="v")
    told = oracle_command(tutorial, oracle, seed)
    assert told[told.index("-e") + 1] == harnessing.PINNED_SEED.format(seed=seed)
    assert told[:3] == ["/opt/root/bin/root", "-b", "-q"] and told[-1] == "tree121_hvector.C"
    made = Harness(Settings(tutorials=tree), {}, None, log=lambda line: None)
    made.has_run = True
    assert made.xrdroot_command(tutorial)[-3:] == ["--seed", "12345", "tree121_hvector.C"]


def test_a_tutorial_that_seeds_itself_from_time_is_told_what_the_clock_answers(tree):
    """A macro seeded from ``time(0)`` reads the clock rather than ``gRandom``'s zero seed, so
    ROOT's line before it stands in for the call, and xrdroot's ``--seed`` answers it too."""
    tutorial = cat.Tutorial("hist/hist101_TH1_autobinning.C")
    seed = harnessing.clock_seed(tutorial.path)
    assert seed == 1234567 and harnessing.clock_pinned(tutorial.path)
    told = oracle_command(tutorial, Oracle(root="/opt/root/bin/root", version="v"), seed)
    quiet = [told[at + 1] for at, word in enumerate(told) if word == "-e"]
    assert quiet[0] == "#define time(timer) 1234567"
    assert quiet[1] == harnessing.PINNED_SEED.format(seed=seed)
    made = Harness(Settings(tutorials=tree), {}, None, log=lambda line: None)
    made.has_run = True
    assert made.xrdroot_command(tutorial)[-3:] == ["--seed", "1234567", "hist101_TH1_autobinning.C"]


def test_root_prints_line_by_line_where_it_forks_with_text_in_its_buffer(tmp_path):
    """Each of mp_processSelector.C's three workers printed its first line again, as they do
    only where the output is no terminal: what they were forked with was still unwritten."""
    oracle = Oracle(root="/opt/root/bin/root", version="v")
    forking = cat.Tutorial("analysis/parallel/mp_processSelector.C")
    told = oracle_command(forking, oracle)
    assert told[told.index("-e") + 1] == harnessing.LINE_BUFFERED
    (tmp_path / "analysis" / "parallel").mkdir(parents=True)
    (tmp_path / forking.path).write_text("void mp_processSelector() {}")
    key = oracle_key(forking, tmp_path, "v", [])
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(harnessing, "FORKING", frozenset())
        assert "-e" not in oracle_command(forking, oracle)
        assert oracle_key(forking, tmp_path, "v", []) != key  # a run kept from before is not one


def test_a_tutorial_seeded_from_g_random_s_zero_seed_is_not_told_about_the_clock():
    assert not harnessing.clock_pinned("io/tree/tree121_hvector.C")
    assert not harnessing.clock_pinned("hist/writer.C")
    assert not harnessing.clock_pinned("hist/nowhere.C")


def test_whether_the_clock_is_pinned_is_part_of_roots_cached_run(tmp_path, monkeypatch):
    """A tutorial told what ``time()`` answers is another run, so the key it is cached under
    names that as well as the seed."""
    (tmp_path / "hist").mkdir()
    (tmp_path / "hist" / "writer.C").write_text("void writer() {}")
    ledger = tmp_path / "clock_seeds.json"
    monkeypatch.setattr(harnessing, "CLOCK_SEEDS", ledger)
    tutorial = cat.Tutorial("hist/writer.C")
    ledger.write_text(json.dumps({"seeds": {"hist/writer.C": {"seed": 1, "why": ""}}}))
    plain = oracle_key(tutorial, tmp_path, "a", [])
    pinned = {"seeds": {"hist/writer.C": {"seed": 1, "clock": True, "why": ""}}}
    ledger.write_text(json.dumps(pinned))
    assert oracle_key(tutorial, tmp_path, "a", []) != plain


def test_a_tutorial_that_names_its_own_seed_is_run_as_it_is(tree):
    tutorial = cat.Tutorial("hist/writer.C")
    assert harnessing.clock_seed(tutorial.path) is None
    assert "-e" not in oracle_command(tutorial, Oracle(root="root", version="v"))
    made = Harness(Settings(tutorials=tree), {}, None, log=lambda line: None)
    made.has_run = True
    assert "--seed" not in made.xrdroot_command(tutorial)


def test_the_seed_a_tutorial_is_given_is_part_of_roots_cached_run(tmp_path, monkeypatch):
    """ROOT's run of a clock-seeded tutorial is a different run by another seed, so the
    ledger's seed is part of the key its output is cached under."""
    (tmp_path / "hist").mkdir()
    (tmp_path / "hist" / "writer.C").write_text("void writer() {}")
    ledger = tmp_path / "clock_seeds.json"
    monkeypatch.setattr(harnessing, "CLOCK_SEEDS", ledger)
    tutorial = cat.Tutorial("hist/writer.C")
    clock = oracle_key(tutorial, tmp_path, "a", [])
    ledger.write_text(json.dumps({"seeds": {"hist/writer.C": {"seed": 12345, "why": ""}}}))
    picked = oracle_key(tutorial, tmp_path, "a", [])
    ledger.write_text(json.dumps({"seeds": {"hist/writer.C": {"seed": 999, "why": ""}}}))
    assert clock != picked and picked != oracle_key(tutorial, tmp_path, "a", [])


def test_a_python_tutorial_cannot_be_given_a_clock_seed(tmp_path):
    with pytest.raises(ValueError, match="needs a PyROOT one"):
        oracle_command(cat.Tutorial("hist/helper.py"), Oracle(root="root", version="v"), 12345)


def test_a_ledger_that_is_missing_or_unreadable_leaves_every_seed_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(harnessing, "CLOCK_SEEDS", tmp_path / "nothing.json")
    assert harnessing.clock_seed("io/tree/tree121_hvector.C") is None
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    monkeypatch.setattr(harnessing, "CLOCK_SEEDS", broken)
    assert harnessing.clock_seed("io/tree/tree121_hvector.C") is None
    assert not harnessing.clock_pinned("io/tree/tree121_hvector.C")
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"seeds": {}}))
    monkeypatch.setattr(harnessing, "CLOCK_SEEDS", empty)
    assert harnessing.clock_seed("io/tree/tree121_hvector.C") is None


def test_a_pyroot_scripts_plotted_variables_are_compared_whatever_their_order():
    # rf108_plotbinning.py's line under ROOT 6.40, and xrdroot's, from the same Python set.
    root = (
        "[#1] INFO:Plotting -- RooAbsReal::plotOn(bmix) plot on dt integrates over variables "
        "(tagFlav,mixState)"
    )
    mine = root.replace("(tagFlav,mixState)", "(mixState,tagFlav)")
    paths: tuple[dict[str, str], dict[str, str]] = ({}, {})
    assert compare.compare_streams(root, mine, paths, TOLERANCE, python=True) is None
    assert compare.compare_streams(root, mine, paths, TOLERANCE) is not None
    other = mine.replace("tagFlav", "dt")
    assert compare.compare_streams(root, other, paths, TOLERANCE, python=True) is not None


@pytest.mark.parametrize("line", [
    "[#1] INFO:Plotting -- RooAbsReal::plotOn(model) plot on x averages using data variables (z,y)",
    "[#1] INFO:Plotting -- RooAbsReal::plotOn(model) only the following components of the "
    "projection data will be used: (z,y)",
])  # fmt: skip
def test_the_variables_a_pyroot_script_averages_over_have_no_order_either(line):
    """rf316_llratioplot.py: of six runs of ROOT 6.40 five said (z,y), and one (y,z)."""
    paths: tuple[dict[str, str], dict[str, str]] = ({}, {})
    other = line.replace("(z,y)", "(y,z)")
    assert compare.compare_streams(line, other, paths, TOLERANCE, python=True) is None
    assert compare.compare_streams(line, other, paths, TOLERANCE) is not None


def test_xrdroot_is_lent_the_programs_tutorials_run_and_nothing_else_of_roots(
    harness, tmp_path, monkeypatch
):
    beside = tmp_path / "oracle" / "bin"
    beside.mkdir(parents=True)
    (beside / "root").write_text("")
    harness.oracle = Oracle(root=str(beside / "root"), version="v", rootsys="/opt/root")
    monkeypatch.setattr(harnessing.shutil, "which", lambda name: None)
    assert harness._lent_programs() is None  # this ROOT has no graphviz beside it
    (beside / "dot").write_text("")
    for _ in range(2):  # the links are made once, and kept
        path = harness._xrdroot_env()["PATH"].split(os.pathsep)
        assert [one.name for one in Path(path[-1]).iterdir()] == ["dot"]
        assert str(beside) not in path
    monkeypatch.setattr(harnessing.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert harness._lent_programs() is None  # the machine's own is found
    harness.oracle = None
    assert harness._lent_programs() is None


def test_a_traceback_both_sides_print_is_not_a_failure_of_xrdroots(harness):
    """TMVA_Higgs_Classification.C starts a Python that has no tensorflow, and goes on."""
    def ended(last, code=0):
        told = f"Traceback (most recent call last):\n{last}\n"
        return runner.RunResult([], code, False, 0.0, "", told)

    absent = "ModuleNotFoundError: No module named 'tensorflow'"
    theirs = harnessing.Outcome(ended(absent), "key")
    tutorial = harness.tutorials["hist/writer.C"]
    assert harness._crash(tutorial, theirs, ended(absent)) is None
    assert harness._crash(tutorial, None, ended(absent)) == ("FAIL", absent)
    assert harness._crash(tutorial, theirs, ended("ValueError: 3")) == ("FAIL", "ValueError: <n>")
    assert harness._crash(tutorial, theirs, ended(absent, 3)) == ("FAIL", absent)


def test_xrdroot_is_without_the_packages_roots_python_has_not(harness, monkeypatch):
    has = {"keras": False, "tensorflow": False, "torch": True}
    harness.oracle = Oracle(root="root", version="v", python=sys.executable, modules=has)
    env = harness._xrdroot_env()
    tried = "import sys; import tensorflow"
    done = subprocess.run(
        [sys.executable, "-c", tried],
        env=env | {"PYTHON_COLORS": "0"},
        capture_output=True,
        text=True,
    )
    assert done.stderr.endswith("ModuleNotFoundError: No module named 'tensorflow'\n")
    withheld = harness._withheld_packages()
    assert sorted(one.name for one in withheld.glob("*.py")) == ["keras.py", "tensorflow.py"]
    assert env["PATH"].split(os.pathsep)[0] == str(Path(sys.executable).parent)
    has.update(keras=True, tensorflow=True)
    assert harness._withheld_packages() is None
    harness.oracle = None
    assert harness._withheld_packages() is None


def test_the_writer_each_side_names_is_taken_from_the_oracle_and_this_library(harness, monkeypatch):
    from xrdroot.winfo import WRITER

    harness.oracle = Oracle(root="root", version="6.40.04", rootsys="/opt/root")
    assert harness.writers == compare.Writers(ours=WRITER, theirs="ROOT v6.40.04")
    harness.oracle = None
    assert harness.writers is None  # nothing to compare against, so nothing masked
    harness.oracle = Oracle(root="root", version="6.40.04", rootsys="/opt/root")
    monkeypatch.setitem(sys.modules, "xrdroot.winfo", None)  # a harness without this library
    assert harness.writers is None


def test_roots_own_tutorial_directory_is_masked_as_the_tutorials(harness):
    harness.oracle = Oracle(root="root", version="v", rootsys="/opt/root")
    paths = harness._paths(runner.RunResult([], 0, False, 0.0, "", "", workdir="/w"))
    line = "Current directory: '/opt/root/tutorials/io/tcontext_2.root'."
    assert compare.normalise(line, paths) == [
        "Current directory: '<tutorials>/io/tcontext_2.root'."
    ]
    assert compare.normalise("/opt/root/lib", paths) == ["<rootsys>/lib"]


def test_what_root_keeps_in_its_etc_is_masked_as_what_this_library_keeps_in_its_own(harness):
    """``CreateExampleFile.C`` prints where ``HistFactorySchema.dtd`` is, on either side."""
    harness.oracle = Oracle(root="root", version="v", rootsys="/opt/root")
    harness.settings = replace(harness.settings, xrdroot_src=Path("/work/src"))
    paths = harness._paths(runner.RunResult([], 0, False, 0.0, "", "", workdir="/w"))
    name = "etc/HistFactorySchema.dtd"
    assert compare.normalise(f"/work/src/xrdroot/{name}", paths) == [f"<rootsys>/{name}"]
    assert compare.normalise(f"/opt/root/{name}", paths) == [f"<rootsys>/{name}"]


def test_a_cached_result_is_masked_by_the_clean_copies_of_the_run_that_made_it(harness):
    """Each run makes its own clean copies, so ROOT's output kept from an earlier run names
    that run's: it is masked by them, as this run's own are by this run's."""
    harness.oracle = Oracle(root="root", version="v", rootsys="/run2/clean/root")
    kept = runner.RunResult(
        [], 0, False, 0.0, "", "", workdir="/w", rootsys="/run1/clean/root",
        tutorials="/run1/clean/xrdroot/tutorials",
    )
    paths = harness._paths(kept)
    assert compare.normalise("processing dir /run1/clean/root/tutorials/io", paths) == [
        "processing dir <tutorials>/io"
    ]
    assert compare.normalise("/run1/clean/xrdroot/tutorials/hsimple.root", paths) == [
        "<tutorials>/hsimple.root"
    ]
    assert compare.normalise("/run1/clean/root/lib/libCore.so", paths) == [
        "<rootsys>/lib/libCore.so"
    ]
    again = runner.RunResult.from_json(kept.to_json())
    assert (again.rootsys, again.tutorials) == (kept.rootsys, kept.tutorials)


def test_without_run_or_oracle_the_reasons_say_so(tree, tmp_path):
    found = cat.catalog(tree, {})
    settings = Settings(
        tutorials=tree, cache=tmp_path / "c", only=("hist/writer.C",), xrdroot_python="/no/python"
    )
    made = Harness(settings, found, None, log=lambda line: None)
    (record,) = made.run()
    assert (record["status"], record["reason"]) == ("FAIL", classify.NO_RUN)
    assert made.skip_reason(cat.Tutorial("n.C", labels=("needs_network",))) == "needs the network"


def test_the_oracle_lacking_python_packages_skips(tmp_path):
    oracle = Oracle(root="root", version="v", python=None)
    made = Harness(Settings(tutorials=tmp_path), {}, oracle, log=lambda line: None)
    assert made.skip_reason(cat.Tutorial("a.py")) == "no Python with PyROOT here"
    oracle.modules["torch"] = False
    rich = Oracle(root="root", version="v", python=sys.executable, modules={"torch": False})
    made.oracle = rich
    assert made.skip_reason(cat.Tutorial("a.py", python_deps=("torch",))) == (
        "needs Python package torch"
    )


# --- reports and the command line ------------------------------------------


def _records():
    return [
        {"path": "a/x.C", "area": "a", "status": "FAIL", "reason": "missing ROOT.TF1"},
        {"path": "a/y.C", "area": "a", "status": "UNSUPPORTED", "reason": "missing ROOT.TF1"},
        {"path": "b/z.C", "area": "b", "status": "FAIL", "reason": "timeout", "details": ["t"]},
        {"path": "b/p.C", "area": "b", "status": "PASS", "reason": "", "xrdroot": {"runtime": 1.0}},
    ]


def test_reasons_are_ranked_by_how_many_tutorials_they_block():
    rows = report.ranked(_records(), report.BLOCKING)
    assert [(row["reason"], row["count"]) for row in rows] == [
        ("missing ROOT.TF1", 2),
        ("timeout", 1),
    ]
    assert rows[0]["statuses"] == {"FAIL": 1, "UNSUPPORTED": 1}


def test_the_document_counts_overall_and_per_area():
    doc = report.document(_records(), {"root_version": "6"})
    assert doc["schema"] == report.SCHEMA and doc["counts"]["FAIL"] == 2
    assert doc["areas"]["b"]["PASS"] == 1 and len(doc["tutorials"]) == 4


def test_markdown_and_html_are_drawn_from_the_document(tmp_path):
    doc = report.document(_records(), {"root_version": "6", "xrdroot_commit": "abc"})
    text = report.markdown(doc)
    assert "| 1 | missing ROOT.TF1 | 2 | a/x.C, a/y.C |" in text
    page = report.page(doc)
    assert "<title>Tutorial conformance</title>" in page and "missing ROOT.TF1" in page
    written = report.write(doc, tmp_path / "out")
    assert [path.name for path in written] == ["results.json", "summary.md", "report.html"]
    assert report._examples(["a", "b", "c", "d"]) == "a, b, c (+1 more)"


def test_the_cli_lists_the_catalogue_and_redraws_reports(tree, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "find_oracle", lambda *args: None)
    assert cli.main(["list", "--tutorials", str(tree), "--only", "hist/"]) == 0
    assert "hist/reader.C\ttutorial-hist-reader" in capsys.readouterr().out
    doc = report.document(_records(), {})
    report.write(doc, tmp_path / "r")
    assert cli.main(["report", "--results", str(tmp_path / "r" / "results.json")]) == 0
    (tmp_path / "old.json").write_text(json.dumps({"schema": "other"}))
    assert cli.main(["report", "--results", str(tmp_path / "old.json")]) == 2
    assert "cannot be redrawn" in capsys.readouterr().err


def test_a_run_compared_with_root_stops_before_its_first_tutorial_without_the_comparer(
    tree, tmp_path, capsys, monkeypatch
):
    ran = []
    monkeypatch.setattr(Harness, "_waves", lambda self, paths, work: ran.append(paths))
    monkeypatch.setitem(sys.modules, "xrdroot.pyroot.graphics", None)
    oracle = Oracle(root="root", version="6.40.04")
    made = Harness(Settings(tutorials=tree, cache=tmp_path / "c"), {}, oracle, log=print)
    with pytest.raises(ValueError, match="Pictures cannot be compared"):
        made.run()
    assert ran == []
    made.settings = Settings(tutorials=tree, cache=tmp_path / "c", run_xrdroot=False)
    assert made.run() == [] and ran == [[]]  # ROOT's own runs, to be kept, are compared with none

    monkeypatch.setattr(cli, "find_oracle", lambda *args: oracle)
    argv = ["run", "--tutorials", str(tree), "--only", "hist/writer.C"]
    assert cli.main([*argv, "--out", str(tmp_path / "o")]) == 2
    assert "Pictures cannot be compared" in capsys.readouterr().err
    assert not (tmp_path / "o" / "results.json").exists()


def test_the_cli_runs_uncompared_without_root(tree, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "find_oracle", lambda *args: None)
    argv = [
        "run",
        "--tutorials",
        str(tree),
        "--only",
        "hist/writer.C",
        "--out",
        str(tmp_path / "o"),
    ]
    assert cli.main([*argv, "--python", "/no/python"]) == 0
    doc = json.loads((tmp_path / "o" / "results.json").read_text())
    assert doc["counts"]["FAIL"] == 1 and doc["meta"]["xrdroot_has_run"] is False


def test_the_cli_can_assume_the_build_options_of_a_root_not_here(tree, capsys, monkeypatch):
    monkeypatch.setattr(cli, "find_oracle", lambda *args: None)
    assert cli.main(["list", "--tutorials", str(tree), "--features", "roofit,xml"]) == 0
    assert "roofit/r.C\ttutorial-roofit-r\trc=0" in capsys.readouterr().out


def test_imports_from_root_that_find_nothing_are_missing_names():
    named = _traceback("ImportError: cannot import name 'TCanvas' from 'xrdroot.pyroot' (/x.py)")
    assert classify.failure(result(exit_code=1, stderr=named)).reason == "missing ROOT.TCanvas"
    module = _traceback("ModuleNotFoundError: No module named 'ROOT.VecOps'")
    assert classify.failure(result(exit_code=1, stderr=module)).reason == "missing ROOT.VecOps"


def test_the_cpp_each_tutorial_hands_over_is_masked_from_its_reason():
    stderr = _traceback(
        "xrdroot.errors.UnsupportedFeatureError: gROOT.ProcessLine('.! x') runs C++"
    )
    assert classify.failure(result(exit_code=1, stderr=stderr)).reason == (
        "UnsupportedFeatureError: gROOT.ProcessLine(...) runs C++"
    )


def test_the_oracle_prefix_supplies_root_config_and_its_own_python(tmp_path, monkeypatch):
    from tools.tutorials import environment

    monkeypatch.setattr(environment, "DEFAULT_PREFIX", tmp_path / "absent")
    assert environment.root_config(None) == "root-config"
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "root-config").write_text("")
    (tmp_path / "bin" / "python").write_text("")
    assert environment.root_config(tmp_path) == str(tmp_path / "bin" / "root-config")
    assert environment.python_for("3.99", str(tmp_path / "bin")) == str(tmp_path / "bin" / "python")
    assert environment.python_for("", "") is None
    assert environment.find_oracle(str(tmp_path / "bin" / "nothing")) is None


def test_an_oracle_only_run_does_not_blame_xrdroot(harness):
    from dataclasses import replace

    harness.settings = replace(harness.settings, run_xrdroot=False)
    records = {record["path"]: record for record in harness.run()}
    assert records["hist/writer.C"]["status"] == "SKIP"
    assert records["hist/writer.C"]["oracle"]["exit_code"] == 0


def test_xrdroot_is_told_where_the_tutorials_are_as_root_knows_its_own(tmp_path, monkeypatch):
    monkeypatch.delenv("ROOT_TUTORIAL_DIR", raising=False)
    made = harnessing.Harness.__new__(harnessing.Harness)
    made.settings = harnessing.Settings(tutorials=tmp_path)
    assert made._xrdroot_env()["ROOT_TUTORIAL_DIR"] == str(tmp_path)
    monkeypatch.setenv("ROOT_TUTORIAL_DIR", "/elsewhere")
    assert made._xrdroot_env()["ROOT_TUTORIAL_DIR"] == "/elsewhere"


def test_xrdroot_imports_the_engines_of_the_checkout_being_measured(tmp_path):
    """An editable install elsewhere must not lend a run its engines: each engine project
    beside ``src`` goes on the path after it, and a directory with no project does not."""
    for name in ("pyrandom", "pyquaf"):
        (tmp_path / name / "src").mkdir(parents=True)
        (tmp_path / name / "pyproject.toml").write_text("")
    (tmp_path / "docs" / "src").mkdir(parents=True)
    src = tmp_path / "src"
    made = harnessing.Harness.__new__(harnessing.Harness)
    made.settings = harnessing.Settings(tutorials=tmp_path, xrdroot_src=src)
    assert made._xrdroot_env()["PYTHONPATH"].split(os.pathsep) == [
        str(src), str(tmp_path / "pyquaf" / "src"), str(tmp_path / "pyrandom" / "src")]


def test_what_root_builds_into_its_tutorials_is_put_beside_the_ones_run(tmp_path, monkeypatch):
    """ROOT installs ``hsimple.root`` among its tutorials: xrdroot is shown the same file, in a
    directory of links to the tutorials being run and to it."""
    monkeypatch.delenv("ROOT_TUTORIAL_DIR", raising=False)
    tutorials, rootsys = tmp_path / "tutorials", tmp_path / "root"
    (tutorials / "hist").mkdir(parents=True)
    (rootsys / "tutorials").mkdir(parents=True)
    (rootsys / "tutorials" / "hsimple.root").write_bytes(b"root")
    made = harnessing.Harness.__new__(harnessing.Harness)
    made.settings = harnessing.Settings(tutorials=tutorials, cache=tmp_path / "cache")
    made.oracle = Oracle(root="root", version="6.40.04", rootsys=str(rootsys))
    shown = Path(made._xrdroot_env()["ROOT_TUTORIAL_DIR"])
    assert (shown / "hsimple.root").read_bytes() == b"root" and (shown / "hist").is_dir()
    assert shown.name == "tutorials" and shown.parent.parent == tmp_path / "cache" / "tutorial-dirs"
    assert Path(made._tutorial_dir()) == shown  # made once, found again
    (tutorials / "hsimple.root").write_bytes(b"own")
    assert made._tutorial_dir() == str(tutorials)
    made.oracle = None
    assert made._tutorial_dir() == str(tutorials)


def test_the_recorded_root_orders_load_with_their_files(tmp_path):
    orders = harnessing.known_orders("roofit/roofit/rf404_categories.py")
    draws = [entry[0].note.split("draw: ", 1)[1] for entry in orders]
    assert draws == [
        "the generate set iterates b0flav before tagCat, the table set tagCat first",
        "the generate set iterates tagCat before b0flav, the table set tagCat first",
        "the generate set iterates tagCat before b0flav, the table set b0flav first",
        "the generate set iterates b0flav before tagCat, the table set b0flav first "
        "(drawn from a ROOT run in a working directory of a different length, as "
        "the harness's own sandbox names differ in length too)",
    ]
    # stdout-only captures write nothing, and git keeps no empty directories
    assert all(entry[0].files == {} or entry[1].is_dir() for entry in orders)
    rf102 = harnessing.known_orders("roofit/roofit/rf102_dataimport.py")
    assert [sorted(entry[0].files) for entry in rf102] == [
        ["rf102_dataimport.png", "rf102_testData.txt"],
        ["rf102_dataimport.png", "rf102_testData.txt"],
    ]
    assert harnessing.known_orders("hist/nothing.C") == []


# --- a tutorial whose own ROOT run is not the same twice --------------------


def test_two_runs_are_the_same_draw_whatever_order_their_lines_came_in():
    """A ``.py`` tutorial's two streams interleave differently; what a draw *is* is its lines."""
    one = result(stdout="Reading data\n1) x = 1\n2) y = 2\n")
    same = result(stdout="1) x = 1\nReading data\n2) y = 2\n")
    other = result(stdout="Reading data\n1) y = 2\n2) x = 1\n")
    assert variances.same_output(one, same)
    assert not variances.same_output(one, other)


def test_a_run_that_drew_a_different_picture_is_never_the_same_draw():
    one = result(stdout="x\n", files={"a.png": "aa"})
    other = result(stdout="x\n", files={"a.png": "bb"})
    assert not variances.same_output(one, other)
    assert not variances.same_output(one, result(stdout="x\n", exit_code=1))


def test_the_sentence_quotes_what_one_draw_has_and_the_other_does_not():
    one = result(stdout="1) x = 9.46654 L(-10 - 10)\n2) y = 0.0174204\n")
    other = result(stdout="1) x = 0.0174204 L(-10 - 10)\n2) y = 9.46654\n")
    said = variances.distinctive_line(one, other)
    assert said.startswith("'1) x = 9.46654 L(-10 - 10)'")
    assert "where the other run has '1) x = 0.0174204 L(-10 - 10)'" in said


def test_a_draw_of_the_same_lines_and_a_clean_one_say_so():
    one = result(stdout="a\n", files={"f.root": "aa"})
    assert variances.distinctive_line(one, result(stdout="a\n", files={"f.root": "bb"})) == (
        "a different file"
    )
    assert "no line of its own" in variances.distinctive_line(
        result(stdout=""), result(stdout="extra\n")
    )


def test_outputs_that_differ_only_in_their_bytes_are_the_same_draw_when_both_were_kept(tmp_path):
    """A ROOT file carries when it was written, so two writings of the same values differ in
    their bytes: where the runs' outputs were kept, they are compared as the judge compares
    them, and only a difference in what they hold makes another draw."""
    places = (tmp_path / "one", tmp_path / "other")
    for place, text in zip(places, ("x = 1\n", "x =  1\n"), strict=True):
        place.mkdir()
        (place / "out.txt").write_text(text)
    one = result(stdout="a\n", files={"out.txt": "aa"})
    other = result(stdout="a\n", files={"out.txt": "bb"})
    assert variances.same_output(one, other, places)
    assert not variances.same_output(one, result(stdout="a\n", files={"b.txt": "aa"}), places)
    (places[1] / "out.txt").write_text("x = 2\n")
    assert not variances.same_output(one, other, places)
    said = variances.distinctive_line(other, one, places[::-1])
    assert said.startswith("a different file: out.txt: line 1: ROOT 'x = 2', xrdroot 'x = 1'")
    assert variances.file_difference(one, one, places) is None


def test_a_tutorial_whose_outputs_hold_other_values_is_recorded_by_the_first_difference(
    tmp_path, monkeypatch
):
    """``varying`` keeps each run's outputs where it ran, so the row says what differs in
    them - ROOT's own ``ntpl007_mtFill`` writes another random RNTuple every time."""
    tutorial = cat.Tutorial("io/ntuple/ntpl007_mtFill.C", test="t", labels=("tutorial",))
    texts = ["n = 1\n", "n = 1\n", "n = 2\n"]

    def run(tutorial, settings, oracle, keep):
        (keep / "files").mkdir(parents=True)
        text = texts.pop(0)
        (keep / "files" / "out.txt").write_text(text)
        return result(stdout="done\n", files={"out.txt": text})

    monkeypatch.setattr(variances, "_one", run)
    rows = variances.varying(tutorial, Settings(tutorials=tmp_path), None, 3, tmp_path)
    assert [row["draw"] for row in rows] == [
        "a different file: out.txt: line 1: ROOT 'n = 2', xrdroot 'n = 1'"
    ]


def test_a_tutorial_whose_root_runs_agree_is_not_recorded(tmp_path, monkeypatch):
    """``varying`` asks ROOT ``runs`` times and says nothing when every run is the same."""
    tutorial = cat.Tutorial("roofit/roofit/rf102_dataimport.py", test="t", labels=("tutorial",))
    steady = result(stdout="1) x = 1\n")
    monkeypatch.setattr(variances, "_one", lambda *args: steady)
    assert variances.varying(tutorial, Settings(tutorials=tmp_path), None, 3, tmp_path) == []


def test_a_tutorial_whose_root_runs_differ_is_recorded_once_per_other_draw(tmp_path, monkeypatch):
    tutorial = cat.Tutorial("roofit/roofit/rf102_dataimport.py", test="t", labels=("tutorial",))
    draws = [result(stdout="1) x = 1\n"), result(stdout="1) x = 2\n"), result(stdout="1) x = 1\n")]
    monkeypatch.setattr(variances, "_one", lambda *args: draws.pop(0))
    rows = variances.varying(tutorial, Settings(tutorials=tmp_path), None, 3, tmp_path)
    assert [row["path"] for row in rows] == [tutorial.path]
    assert rows[0]["draw"].startswith("'1) x = 2'")
    index = tmp_path / "flaky.json"
    assert variances.keep(rows, index) == 1
    assert variances.keep(rows, index) == 0  # recorded twice is still recorded once
    assert variances.recorded(index) == {tutorial.path: [rows[0]]}


def test_a_recorded_varying_tutorial_is_flaky_and_the_ratchet_stops_promising_it(
    harness, tmp_path, monkeypatch
):
    tutorial = cat.Tutorial("roofit/roofit/rf404_categories.py", test="t", labels=("tutorial",))
    index = tmp_path / "flaky.json"
    rows = {"varying": {tutorial.path: [{"path": tutorial.path, "draw": "1) x = 2"}]}}
    index.write_text(json.dumps(rows))
    monkeypatch.setattr(harnessing, "FLAKY", index)
    oracle = harnessing.Outcome(result(stdout="-1\n"), tmp_path / "oracle")
    mine = harnessing.Outcome(result(stdout="1\n"), tmp_path / "mine")
    record = {"details": [], "images": [], "extra_files": []}
    status, reason = harness._compared(tutorial, oracle, mine, record)
    assert status == "FLAKY"
    assert "not the same twice" in reason and "1) x = 2" in reason
    # and a FLAKY row is neither a promise nor a regression for the ratchet
    assert ratchet.regressions({"x.py": "PASS"}, {"tutorials": [
        {"path": "x.py", "status": "FLAKY", "reason": "ROOT's own run varies"}], "meta": {}}) == []


def test_root_s_other_draw_of_a_tutorial_is_recorded_when_only_the_order_differs(
    tmp_path, monkeypatch
):
    """ROOT interleaves its message stream and a script's prints differently run to run, and the
    harness compares positionally - so a draw whose *lines* are the same in another order is
    kept as one more of ``known_orders``' entries, which is what a match is tested against."""
    path = "roofit/roofit/rf110_normintegration.py"
    tutorial = cat.Tutorial(path, test="t", labels=("tutorial",))
    cached = result(stdout="message\nvalue = 1 (a,b)\n")
    monkeypatch.setattr(harnessing, "known_orders", lambda path: [(cached, tmp_path / "cached")])
    index = tmp_path / "index.json"
    index.write_text(json.dumps({"orders": {}}))
    draws = [
        result(stdout="value = 1 (a,b)\nmessage\n"),
        result(stdout="message\nvalue = 1 (b,a)\n"),  # a set listed the other way round
        result(stdout="message\nvalue = 2 (a,b)\n"),  # another number: another finding
    ]
    monkeypatch.setattr(
        variances, "_runs", lambda *args: [(one, tmp_path / "files") for one in draws]
    )
    added = variances.record_order(
        tutorial, Settings(tutorials=tmp_path), None, 2, tmp_path / "work", index
    )
    assert added == 2  # the permutations; the run whose number differs is not this finding
    rows = json.loads(index.read_text())["orders"][tutorial.path]
    assert rows[0]["entry"] == "rf110_normintegration.py/1"
    assert "the same words and numbers, in another order" in rows[0]["draw"]
    kept = index.parent / rows[0]["entry"] / "result.json"
    assert json.loads(kept.read_text())["stdout"] == "value = 1 (a,b)\nmessage\n"
    assert "<lambda>" == harnessing.known_orders.__name__  # the real index is never written here


def test_an_order_that_leaves_directories_is_kept_as_its_print_and_held_to_the_cached_files(
    harness, tmp_path, monkeypatch
):
    """TMVA's trainings end in any order and leave megabytes of weights: what was printed is
    the only thing that differs, so the files xrdroot writes must still be the cached run's."""
    tutorial = cat.Tutorial("machine_learning/x.C", test="t", labels=("tutorial",))
    for side, text in (("cached", "1"), ("drawn", "1"), ("same", "1"), ("other", "2")):
        (tmp_path / side / "dataset").mkdir(parents=True)
        (tmp_path / side / "dataset" / "w.txt").write_text(f"{text}\n")
    files = {"dataset/w.txt": "digest"}
    cached = runner.RunResult([], 0, False, 1.0, "SVM\nBDT\n", "", files=files, workdir="/a")
    drawn = runner.RunResult([], 0, False, 1.0, "BDT\nSVM\n", "", files=files, workdir="/b")
    index = tmp_path / "index.json"
    variances._store(tutorial, drawn, tmp_path / "drawn", index, "another order")
    entry = tmp_path / "x.C" / "1"
    kept = runner.RunResult.load(entry / "result.json")
    assert (kept.files, [one.name for one in entry.iterdir()]) == ({}, ["result.json"])

    monkeypatch.setattr(harnessing, "known_orders", lambda path: [(kept, entry / "files")])
    oracle = harnessing.Outcome(cached, tmp_path / "cached")
    found = {}
    for side in ("same", "other"):
        wrote = {"dataset/w.txt": side}  # a digest of its own, so the files themselves are read
        mine = runner.RunResult([], 0, False, 1.0, drawn.stdout, "", files=wrote, workdir="/c")
        record = {"details": [], "images": [], "extra_files": []}
        found[side] = harness._compared(
            tutorial, oracle, harnessing.Outcome(mine, tmp_path / side), record
        )[0]
    assert found == {"same": "PASS", "other": "DIFF"}


def test_a_tutorial_whose_sets_iterate_the_other_way_passes_against_its_recorded_order(
    harness, tmp_path
):
    tutorial = cat.Tutorial("roofit/roofit/rf406_cattocatfuncs.py", test="t", labels=("tutorial",))
    assert tutorial.language == "py"
    orders = harnessing.known_orders(tutorial.path)
    cached = runner.RunResult([], 0, False, 1.0, orders[0][0].stdout, "", workdir="/oracle")
    oracle = harnessing.Outcome(cached, tmp_path / "oracle")
    mine = harnessing.Outcome(
        runner.RunResult(
            [], 0, False, 1.0, "RooCategory::tagCat = Kaon(idx = 3)\n", "", workdir="/mine"
        ),
        tmp_path / "mine",
    )
    record = {"details": [], "images": [], "extra_files": []}
    status, reason = harness._compared(tutorial, oracle, mine, record)
    assert (status, reason) == ("DIFF", "stdout")

    # xrdroot's draw, and ROOT's recorded draw of the same order: identical output.
    mine.result.stdout = orders[1][0].stdout
    status, reason = harness._compared(tutorial, oracle, mine, record)
    assert status == "PASS"
    assert "matches ROOT's other recorded order exactly" in record["details"][-1]


def test_output_matching_no_recorded_order_is_still_a_diff(harness, tmp_path):
    tutorial = cat.Tutorial("roofit/roofit/rf406_cattocatfuncs.py", test="t", labels=("tutorial",))
    orders = harnessing.known_orders(tutorial.path)
    cached = runner.RunResult([], 0, False, 1.0, orders[0][0].stdout, "", workdir="/oracle")
    oracle = harnessing.Outcome(cached, tmp_path / "oracle")
    refused = runner.RunResult(
        [], 0, False, 1.0, "RooCategory::tagCat = Kaon(idx = 3)\n", "", workdir="/mine"
    )
    mine = harnessing.Outcome(refused, tmp_path / "mine")
    record = {"details": [], "images": [], "extra_files": []}
    status, reason = harness._compared(tutorial, oracle, mine, record)
    assert (status, reason) == ("DIFF", "stdout")
    assert record["details"] == ["stdout line 1: ROOT 'RooCategory::tagCat = Lepton(idx = 0)', "
                                "xrdroot 'RooCategory::tagCat = Kaon(idx = 3)'"]


def test_the_width_of_a_run_comes_from_the_machine_and_keeps_two_cores_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fixed width of four left a third of the tutorial run in a queue: measured on roottest's
    roostats tutorials, the same selection took 322.8 s at four and 233.8 s at eight."""
    monkeypatch.setattr(cli.os, "cpu_count", lambda: 18)
    assert cli.default_jobs() == 8  # two cores back for the oracle half, and capped at eight
    monkeypatch.setattr(cli.os, "cpu_count", lambda: 6)
    assert cli.default_jobs() == 4
    monkeypatch.setattr(cli.os, "cpu_count", lambda: 2)
    assert cli.default_jobs() == 1  # nothing left to keep back, but never no workers
    monkeypatch.setattr(cli.os, "cpu_count", lambda: None)
    assert cli.default_jobs() == 1  # a machine that will not say
    assert Settings(tutorials=harnessing.Path(".")).jobs >= 1


def test_a_veto_the_run_was_told_to_pass_runs_anyway_and_says_so(tmp_path):
    """ROOT vetoes its drawing tutorials for a build with no display, yet the canvas ones run
    headless and ROOT compares them; ``--also-vetoed`` runs them, marks them beyond ROOT's test
    set, and a baseline - which is ROOT's own test set - refuses such a run."""
    drawn = cat.Tutorial("vis/flower.C", vetoed="needs a display (GUI)")
    helper = cat.Tutorial("vis/helper.C", vetoed="not a standalone tutorial")
    plain = Harness(Settings(tutorials=tmp_path), {}, None, log=lambda line: None)
    assert plain.skip_reason(drawn) == "needs a display (GUI)"
    told = Harness(
        Settings(tutorials=tmp_path, also_vetoed=("needs a display (GUI)",)),
        {},
        None,
        log=lambda line: None,
    )
    assert told.skip_reason(drawn) is None and told.skip_reason(helper) == (
        "not a standalone tutorial"
    )
    assert told._beyond_ctest(drawn) and not told._beyond_ctest(helper)
    with pytest.raises(ValueError, match=r"ran beyond it"):
        ratchet.write_baseline(
            {
                "meta": {"root_version": "6.40.04", "only": [], "counts": {}},
                "tutorials": [
                    {"path": "vis/flower.C", "status": "PASS", "beyond_ctest": "GUI", "runtime": 1}
                ],
            },
            tmp_path / "baseline.json",
        )


def test_neither_side_is_told_to_write_unbuffered_by_the_shell_that_runs_the_harness(monkeypatch):
    """A script's own ``print`` leaves after what ROOT printed under a plain pipe, and before
    it where a developer's shell exports ``PYTHONUNBUFFERED``."""
    for name in harnessing.BUFFERING_VARIABLES:
        monkeypatch.setenv(name, "1")
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    found = harnessing.ci_environment(cat.Tutorial("hist/plain.py"))
    assert not set(harnessing.BUFFERING_VARIABLES) & set(found)
    assert found["PYTHONHASHSEED"] == "0"


def test_a_script_roots_run_of_which_was_kept_unbuffered_is_run_again(tmp_path, monkeypatch):
    """Runs kept before the shell's variables were dropped may be in either order, so a
    ``.py`` tutorial's key is another one now; a macro has no ``print`` to reorder."""
    seen: list[list[str]] = []

    class Digest:
        def update(self, part: bytes) -> None:
            seen[-1].append(part.decode().rstrip("\0"))

        def hexdigest(self) -> str:
            return ""

    monkeypatch.setattr(harnessing, "directory_sum", lambda directory: "sum")
    monkeypatch.setattr(harnessing.hashlib, "sha256", Digest)
    for name in ("hist/plain.py", "hist/plain.C"):
        seen.append([])
        oracle_key(cat.Tutorial(name), tmp_path, "a", [])
    assert ["buffered" in parts for parts in seen] == [True, False]
