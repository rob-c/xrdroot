"""Judging runs as ctest and RootTestDriver.cmake do, on synthetic results and .ref files."""

from __future__ import annotations

from pathlib import Path

import pytest
from tools.rootsuite import cases, refdiff
from tools.rootsuite.judge import Verdict, declared_failure, judge, refusal
from tools.rootsuite.model import Test
from tools.rootsuite.process import Result


def result(stdout: str = "", stderr: str = "", code: int | None = 0, **fields) -> Result:
    base = {"command": ["x"], "exit_code": code, "timed_out": False, "runtime": 0.5}
    return Result(**{**base, "stdout": stdout, "stderr": stderr, **fields})


def roottest(**fields) -> Test:
    base = {"id": "roottest/a/t", "ctest": "roottest-a-t", "kind": "roottest", "directory": "a",
            "runner": "macro", "custom_diff": True}
    return Test(**{**base, **fields})


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "a").mkdir()
    (tmp_path / "a/t.ref").write_text("Processing t.C...\nvalue = 1\n\nptr @0x1234 ok\n")
    (tmp_path / "a/t.err").write_text("Warning: careful\n")
    (tmp_path / "a/cnv.sh").write_text("sed -e 's/[0-9]/N/g'\n")
    return tmp_path


def status(test: Test, run: Result, root: Path) -> str:
    return judge(test, run, root, root).status


# --- the reference diff ----------------------------------------------------


def test_custom_diff_ignores_processing_lines_blank_lines_pointers_and_spaces():
    assert refdiff.custom_diff("Processing x.C...\na = 1\n\nptr @0xdead\n", "a=1\nptr\n") == ""


def test_custom_diff_shows_a_unified_diff_when_the_outputs_differ():
    shown = refdiff.custom_diff("a = 1\n", "a = 2\n")
    assert "-a = 1" in shown and "+a = 2" in shown


def test_custom_diff_keeps_its_space_class_quirk_dropping_lines_of_those_letters_only():
    assert refdiff.filtered(["pace\n", "  \n", "x\n"], ignore_spaces=False) == ["  \n", "x\n"]


def test_custom_diff_canonicalises_input_lines_and_libcxx_namespaces():
    ref, out = "input_line_12 std::__1::vector\n", "input_line_9 std::vector\n"
    assert refdiff.custom_diff(ref, out) == ""


def test_exact_diff_counts_any_difference():
    assert refdiff.exact("a\n", "a\n") == "" and refdiff.exact("a\n", "a \n")


def test_unexpected_errors_forgive_aclic_and_auto_registration_lines():
    errors = "Info in <TUnixSystem::ACLiC>: creating shared library x.so\nError: bad\n"
    assert refdiff.unexpected_errors(errors) == ["Error: bad"]


def test_streams_splits_root_s_diagnostics_from_what_the_program_printed():
    text = 'one\nError in <TTreeFormula::Compile>:  Bad numerical expression : "run2"\ntwo\n'
    printed, diagnosed = refdiff.streams(text)
    assert printed == ["one\n", "two\n"]
    assert diagnosed == ['Error in <TTreeFormula::Compile>:  Bad numerical expression : "run2"\n']


def test_a_merged_reference_passes_when_only_the_two_streams_interleave_differently():
    ref = "Error in <A::B>: bad\nError in <C::D>: worse\nnot yet found: 0\nfound: 1\n"
    out = "not yet found: 0\nError in <A::B>: bad\nError in <C::D>: worse\nfound: 1\n"
    assert refdiff.custom_diff(ref, out) != ""  # the same lines, in another order
    assert refdiff.custom_diff_merged(ref, out) == ""


def test_a_merged_reference_still_differs_when_a_diagnostic_is_missing():
    ref = "Error in <A::B>: bad\nError in <C::D>: worse\nfound: 1\n"
    out = "Error in <A::B>: bad\nfound: 2\n"
    assert refdiff.custom_diff_merged(ref, out) != ""


def test_a_merged_reference_still_differs_when_the_diagnostics_swap_places():
    ref = "Error in <A::B>: bad\nError in <C::D>: worse\n"
    out = "Error in <C::D>: worse\nError in <A::B>: bad\n"
    assert refdiff.custom_diff_merged(ref, out) != ""


def test_a_test_whose_reference_holds_both_streams_is_judged_merged():
    assert roottest(outref="a/t.ref").merged
    assert not roottest(outref="a/t.ref", errref="a/t.err").merged
    assert not roottest(outref="a/t.ref", check_err=False).merged


def test_the_judge_compares_a_merged_reference_stream_by_stream(root):
    (root / "a/m.ref").write_text("Error in <A::B>: bad\nnot yet found: 0\nfound: 1\n")
    out = "not yet found: 0\nError in <A::B>: bad\nfound: 1\n"
    assert status(roottest(outref="a/m.ref"), result(out), root) == "PASS"
    assert status(roottest(outref="a/m.ref"), result("not yet found: 9\n"), root) == "DIFF"


# --- the driver and ctest ----------------------------------------------------


def test_a_roottest_with_an_outref_passes_when_stdout_matches_after_filtering(root):
    assert status(roottest(outref="a/t.ref"), result("value=1\nptr ok\n"), root) == "PASS"


def test_a_roottest_with_an_outref_is_a_diff_when_stdout_differs(root):
    verdict = judge(roottest(outref="a/t.ref"), result("value = 2\nptr ok\n"), root, root)
    assert verdict.status == "DIFF" and "+value = 2" in verdict.diff


def test_an_errref_compares_the_error_stream_separately(root):
    test = roottest(errref="a/t.err")
    assert status(test, result("", "Warning: careful\n"), root) == "PASS"
    assert status(test, result("", "Warning: other\n"), root) == "DIFF"


def test_an_outcnv_script_converts_the_output_before_the_diff(root):
    (root / "a/n.ref").write_text("value = N\n")
    test = roottest(outref="a/n.ref", outcnv="a/cnv.sh")
    assert status(test, result("value = 7\n"), root) == "PASS"


def test_an_outcnvcmd_runs_on_the_file_holding_the_output(root):
    (root / "a/n.ref").write_text("kept\n")
    test = roottest(outref="a/n.ref", outcnvcmd=("sed", "-e", "/(int) 0/d"))
    assert status(test, result("kept\n(int) 0\n"), root) == "PASS"


def test_a_wrong_exit_code_fails_before_any_diff_and_passrc_sets_the_expected_one(root):
    assert status(roottest(outref="a/t.ref"), result("value = 1\n", code=1), root) == "FAIL"
    assert status(roottest(passrc=3), result(code=3), root) == "PASS"


def test_an_assert_macro_fails_on_unexpected_standard_error(root):
    test = roottest(check_out=False, check_err=True)
    assert status(test, result("anything", "Error in <X>: bad\n"), root) == "FAIL"
    assert status(test, result("anything", ""), root) == "PASS"


def test_willfail_passes_either_outcome_and_keeps_the_raw_status_in_the_reason(root):
    passed = judge(roottest(will_fail=True), result(), root, root)
    assert passed.status == "PASS"
    assert passed.reason == "passed, where CMake declares it WILLFAIL"
    failed = judge(roottest(will_fail=True), result(code=1), root, root)
    assert failed.status == "PASS"
    assert failed.reason.startswith("failed as WILLFAIL expects: FAIL (exit 1, expected 0")


def test_a_willfail_verdict_with_nothing_to_quote_says_only_how_it_went():
    assert declared_failure(Verdict("FAIL", "")).reason == "failed as WILLFAIL expects: FAIL"
    assert declared_failure(Verdict("PASS")).reason == "passed, where CMake declares it WILLFAIL"


def test_willfail_a_timeout_or_a_refusal_is_still_xrdroot_failing(root):
    hung = result(code=None, **{"timed_out": True})
    assert status(roottest(will_fail=True), hung, root) == "TIMEOUT"
    refused = result("", "UnsupportedFeatureError: no fscanf\n", 1)
    assert status(roottest(will_fail=True), refused, root) == "UNSUPPORTED"
    verdict = cases.judge_pyunittest(roottest(will_fail=True), refused, root / "nowhere.xml")
    assert verdict.status == "UNSUPPORTED"


def test_willfail_keeps_the_diff_and_the_cases_of_a_run_that_failed(root):
    found = judge(roottest(will_fail=True, outref="a/t.ref"), result("value = 2\n"), root, root)
    assert found.status == "PASS" and "-value = 1" in found.diff
    assert found.reason.startswith("failed as WILLFAIL expects: DIFF")
    counted = cases.judge_pyunittest(roottest(will_fail=True), result(code=1), root / "none.xml")
    assert counted.status == "PASS" and counted.reason.startswith("failed as WILLFAIL expects")
    good = cases.judge_pyunittest(roottest(will_fail=True), result(), root / "none.xml")
    assert (good.status, good.reason) == ("PASS", "passed, where CMake declares it WILLFAIL")


def test_a_failregex_match_fails_even_a_clean_exit(root):
    test = roottest(failregex=("FAILED|Error in",))
    assert status(test, result("Test 3 ... FAILED\n"), root) == "FAIL"
    assert status(test, result("all OK\n"), root) == "PASS"


def test_a_passregex_decides_the_verdict_instead_of_the_exit_code(root):
    test = roottest(passregex=("dereference null pointer",))
    assert status(test, result("", "dereference null pointer\n", code=1), root) == "PASS"
    assert status(test, result("fine\n"), root) == "FAIL"


def test_a_signal_is_a_failure_that_says_so(root):
    verdict = judge(roottest(), result("", "Segmentation fault\n", code=-11), root, root)
    assert verdict.status == "FAIL" and "signal 11" in verdict.reason


def test_a_timeout_is_its_own_status(root):
    assert status(roottest(), result(code=None, timed_out=True), root) == "TIMEOUT"


def test_a_translator_refusal_exiting_two_is_unsupported(root):
    run = result("", "xrdroot run: x.C:3: typeid is not something this translator turns\n", 2)
    verdict = judge(roottest(), run, root, root)
    assert verdict.status == "UNSUPPORTED" and "typeid" in verdict.reason


def test_an_unsupported_feature_traceback_is_unsupported_whatever_the_exit(root):
    run = result("", "Traceback...\nxrdroot.errors.UnsupportedFeatureError: no TRef yet\n", 1)
    assert refusal(run) == "no TRef yet"


def test_a_cling_style_error_saying_xrdroot_lacks_something_is_unsupported(root):
    lacking = result("", "/w/x.C:7:1: error: AttributeError: ROOT has TRef; xrdroot.pyroot "
                         "does not yet\n", 1)
    assert refusal(lacking) == "/w/x.C:7:1: AttributeError: ROOT has TRef; xrdroot.pyroot " \
                               "does not yet"
    refused = result("", "/w/x.C:2:1: error: UnsupportedFeatureError: no geometry\n", 1)
    assert judge(roottest(), refused, root, root).status == "UNSUPPORTED"
    wrong = result("", "/w/x.C:3:1: error: AttributeError: 'TClass' has no attribute 'X'\n", 1)
    assert status(roottest(), wrong, root) == "FAIL"


def test_an_assert_macros_reference_is_compared_with_nothing_as_the_driver_writes_it(root):
    (root / "a/empty.ref").write_text("")
    test = roottest(outref="a/empty.ref", check_out=False)
    assert status(test, result("printed but not checked\n"), root) == "PASS"


def test_a_test_importing_roots_cmdlineutils_is_unsupported_with_the_reason(root):
    run = result("", "ModuleNotFoundError: No module named 'cmdLineUtils'\n", 1)
    verdict = judge(roottest(), run, root, root)
    assert verdict.status == "UNSUPPORTED" and "cmdLineUtils" in verdict.reason
    other = result("", "ModuleNotFoundError: No module named 'numpyx'\n", 1)
    assert status(roottest(), other, root) == "FAIL"


def test_a_failed_post_command_fails_the_test_before_the_diff(root):
    post = result("", "", 3)
    verdict = judge(roottest(outref="a/t.ref"), result("other\n"), root, root, post)
    assert verdict.status == "FAIL" and verdict.reason.startswith("the post-command exit 3")
    assert judge(roottest(), result(), root, root, result()).status == "PASS"


def test_converters_that_cannot_run_leave_the_output_as_it_was(root):
    run = result("Processing t.C...\nvalue = 1\n\nptr @0x1234 ok\n")
    test = roottest(outref="a/t.ref", outcnvcmd=("/no/such/converter",))
    assert judge(test, run, root, root).status == "PASS"
    test = roottest(outref="a/t.ref", outcnv="a/cnv.sh")
    assert judge(test, run, root, root / "missing").status == "PASS"


def test_a_regex_matches_across_newlines_as_cmakes_does(root):
    """CMake's ``.`` is every character including a newline, so a ``PASS_REGULAR_EXPRESSION``
    written against three lines of output - ROOT's three-line ``root: unrecognized option``
    message - matches; Python's ``.`` stops at the newline unless it is told not to."""
    said = result("", "root: unrecognized option '-e invalid'\n"
                      "root: unrecognized option '--no_exist'\n"
                      "Try 'root --help' for more information.\n")  # fmt: skip
    test = roottest(passregex=("root: unrecognized option '-e invalid'"
                               ".*--no_exist.*Try 'root --help'",))
    assert status(test, said, root) == "PASS"
    assert status(test, result("", "root: unrecognized option '-e invalid'\n"), root) == "FAIL"


def test_a_regex_cmake_takes_but_python_does_not_is_matched_literally(root):
    assert status(roottest(passregex=("a[",)), result("x a[ y"), root) == "PASS"


def test_willfail_leaves_a_refusal_as_it_is_and_passes_a_difference(root):
    refused = result("", "UnsupportedFeatureError: no\n", 1)
    assert status(roottest(will_fail=True), refused, root) == "UNSUPPORTED"
    assert status(roottest(will_fail=True, outref="a/t.ref"), result("x\n"), root) == "PASS"


def test_a_usage_error_or_a_missing_file_is_a_failure_not_a_refusal(root):
    usage = result("", "usage: xrdroot\nxrdroot: error: unrecognized arguments: b.C\n", 2)
    missing = result("", "xrdroot ls: [Errno 2] No such file or directory: '-1'\n", 2)
    assert judge(roottest(), usage, root, root).reason.startswith("exit 2, expected 0: xrdroot")
    assert status(roottest(), missing, root) == "FAIL"


def test_a_gtest_failure_names_the_failing_case(root):
    run = result("[  FAILED  ] TH1.Fill\n[  PASSED  ] 3 tests.\n[  FAILED  ] 1 test, listed\n", "",
                 1)
    verdict = judge(roottest(runner="gtest", custom_diff=False), run, root, root)
    assert "TH1.Fill" in verdict.reason
    assert cases.gtest_counts(run.stdout) == {"passed": 3, "failed": 1}


GTEST_RUN = """[ RUN      ] TH1.Fill
t.cxx:3: Failure
Expected equality of these values:
  h.GetEntries()
[  FAILED  ] TH1.Fill (0 ms)
[ RUN      ] TH1.Add
[       OK ] TH1.Add (0 ms)
[ RUN      ] TH1.Draw
AttributeError thrown in the test body.
[  FAILED  ] TH1.Draw (0 ms)
[ RUN      ] TH1.Silent
[  FAILED  ] TH1.Silent (0 ms)
"""


def test_each_failed_gtest_case_is_given_with_the_first_line_saying_why():
    assert cases.gtest_failures(GTEST_RUN) == [
        "TH1.Fill: Expected equality of these values: h.GetEntries()",
        "TH1.Draw: AttributeError thrown in the test body.", "TH1.Silent: ?"]


# --- pyunittests ----------------------------------------------------------------

JUNIT = """<testsuites><testsuite>
<testcase name="test_ok"/>
<testcase name="test_skip"><skipped/></testcase>
<testcase name="test_bad"><failure message="AssertionError: 1 != 2">tb</failure></testcase>
<testcase name="test_refused"><error message="errors.UnsupportedFeatureError: no"/></testcase>
</testsuite></testsuites>"""


def test_junit_xml_gives_case_counts_and_first_lines_of_failures(tmp_path):
    (tmp_path / "j.xml").write_text(JUNIT)
    counts, messages = cases.junit(tmp_path / "j.xml")
    assert counts == {"passed": 1, "failed": 1, "errors": 1, "skipped": 1}
    assert messages[0] == "test_bad: AssertionError: 1 != 2"


def test_a_pyunittest_fails_with_its_case_counts_and_first_failure(tmp_path):
    (tmp_path / "j.xml").write_text(JUNIT)
    test = roottest(runner="pyunittest", kind="pyunittest")
    verdict = cases.judge_pyunittest(test, result(code=1), tmp_path / "j.xml")
    assert verdict.status == "FAIL" and verdict.cases["failed"] == 1
    assert verdict.reason.startswith("2 of 4 cases failed; first test_bad")


def test_a_pyunittest_failing_only_on_refusals_is_unsupported(tmp_path):
    xml = '<testsuite><testcase name="t"><failure message="UnsupportedFeatureError: x"/>'
    (tmp_path / "j.xml").write_text(xml + "</testcase></testsuite>")
    test = roottest(runner="pyunittest", kind="pyunittest")
    assert cases.judge_pyunittest(test, result(code=1), tmp_path / "j.xml").status == "UNSUPPORTED"


def test_a_pyunittest_passes_on_a_clean_exit_and_fails_when_nothing_was_collected(tmp_path):
    test = roottest(runner="pyunittest", kind="pyunittest")
    assert cases.judge_pyunittest(test, result(), tmp_path / "none.xml").status == "PASS"
    verdict = cases.judge_pyunittest(test, result(code=5), tmp_path / "none.xml")
    assert verdict.status == "FAIL" and "no tests" in verdict.reason


def test_the_reason_quotes_a_diagnosis_rather_than_clings_echo_of_the_return_value(root):
    """``(int) 4`` is the last line of a great many failing runs and says nothing; the line
    that names what went wrong is what a reason should quote."""
    from tools.rootsuite.judge import first_failure

    assert first_failure(result("Test Done!\n(int) 0")) == "Test Done!"
    assert first_failure(result("(int) 4")) == "(int) 4"  # nothing else to quote
    assert first_failure(result("a\nError in <Draw>: no branch\n(int) 1")) == (
        "Error in <Draw>: no branch")
    assert first_failure(result("all fine\n(TFile *) 0x7f8a")) == "all fine"
    assert first_failure(result("xrdroot run: not supported here\n(int) 2")) == (
        "xrdroot run: not supported here")
    assert status(roottest(outref="a/t.ref"), result("(int) 1", code=1), root) == "FAIL"
    assert judge(roottest(outref="a/t.ref"), result("(int) 1", code=1), root, root).reason == (
        "exit 1, expected 0: (int) 1")


def test_a_test_whose_own_script_lacks_an_optional_package_is_skipped(root):
    """ROOT's PyMVA tests import their training framework in the test's own Python, so a checkout
    with the extra uninstalled cannot run them: that is a skip naming the package, not a failure of
    xrdroot - which is what the tutorials harness already says ("needs Python package torch")."""
    from tools.rootsuite.judge import OPTIONAL, missing_package

    assert "tensorflow" in OPTIONAL and "torch" in OPTIONAL and "sklearn" in OPTIONAL
    assert "numpy" not in OPTIONAL  # a hard dependency is never an excuse to skip
    missing = result(stderr="ModuleNotFoundError: No module named 'tensorflow'", code=1)
    assert missing_package(missing) == "needs Python package tensorflow"
    assert judge(roottest(), missing, root, Path(".")) == Verdict(
        "SKIP", "needs Python package tensorflow")
    # a package the project does not declare is a real failure, and no import error is no skip
    assert missing_package(result(stderr="ModuleNotFoundError: No module named 'zuper'" )) == ""
    assert missing_package(result(stdout="all good")) == ""


def test_a_reference_in_the_build_tree_is_read_from_the_working_copy(root):
    """``OUTREF ${CMAKE_CURRENT_BINARY_DIR}/reference.log`` names a file a previous test wrote
    there — ROOT's driver stores every test's output as ``<build>/<name>.log`` — so the judge
    reads it from the working copy rather than looking for it in ROOT's source tree."""
    from tools.rootsuite.judge import _expected

    (root / "a").mkdir(parents=True, exist_ok=True)
    (root / "a/source.ref").write_text("from the source tree\n")
    work = root / "work"
    work.mkdir()
    (work / "reference.log").write_text("633554432\n")
    assert _expected(root, "a/source.ref", work) == "from the source tree\n"
    assert _expected(root, "${CMAKE_CURRENT_BINARY_DIR}/reference.log", work) == "633554432\n"
    # neither place: the source path is what raises, naming the reference the test declared
    with pytest.raises(FileNotFoundError):
        _expected(root, "a/missing.ref", work)
