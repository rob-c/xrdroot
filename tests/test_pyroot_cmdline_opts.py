"""``ROOT.RCmdLineOpts`` and the command-line parsing ROOT's own option tests pin."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.containers import std

Opts = ROOT.RCmdLineOpts
Switch = ROOT.RCmdLineOpts.EFlagType.kSwitch
WithArg = ROOT.RCmdLineOpts.EFlagType.kWithArg
Multiple = ROOT.RCmdLineOpts.kFlagAllowMultiple
Prefix = ROOT.RCmdLineOpts.kFlagPrefixArg


def test_the_namespace_exposes_roofs_option_parser_with_its_flag_types() -> None:
    assert ROOT.RCmdLineOpts is Opts
    assert (int(Switch), int(WithArg)) == (0, 1)
    assert (Opts.kFlagAllowMultiple, Opts.kFlagPrefixArg) == (1, 2)


def test_a_flag_takes_its_short_and_long_aliases_and_parses_long_equals() -> None:
    opts = Opts()
    opts.AddFlag(["-f", "--foo"], WithArg)
    assert opts.Parse(["--foo=bar"], 1) is None
    assert opts.GetErrors().empty()
    assert opts.GetFlagValue("foo") == "bar"
    assert opts.GetFlagValue("f") == "bar"
    with pytest.raises(ValueError):
        opts.GetSwitch("foo")


def test_switches_group_only_while_no_flag_needs_a_prefix_or_longer_short_name() -> None:
    opts = Opts()
    opts.AddFlag(["-a"], Switch)
    opts.AddFlag(["-b"], Switch)
    opts.AddFlag(["-c"], WithArg)
    opts.Parse(["-abc", "d"], 2)
    assert not opts.GetErrors()
    assert opts.GetSwitch("a") == 1
    assert opts.GetSwitch("b") == 1
    assert opts.GetFlagValue("c") == "d"
    opts.AddFlag(["-D"], WithArg, "", Prefix)
    opts.Parse(["-efDfoo"], 1)
    assert list(opts.GetErrors()) == ["Unknown flag: -efDfoo"]
    assert not opts.GetFlagValues("D")


def test_a_longer_single_dash_flag_disables_grouping() -> None:
    opts = Opts()
    opts.AddFlag(["-a"], Switch)
    opts.AddFlag(["-wf"], Switch)
    opts.Parse(["-abc"], 1)
    assert list(opts.GetErrors()) == ["Unknown flag: -abc"]


def test_a_grouped_value_flag_must_be_last_and_takes_the_next_word() -> None:
    opts = Opts()
    opts.AddFlag(["-a"], Switch)
    opts.AddFlag(["-b"], Switch)
    opts.AddFlag(["-c"], WithArg)
    opts.Parse(["-cab", "d"], 2)
    assert list(opts.GetErrors()) == ["Missing argument for flag -c"]
    opts.Parse(["-abc", "d"], 2)
    assert opts.GetFlagValue("c") == "d"


def test_a_grouped_value_flag_that_is_not_last_names_the_flag_that_needs_a_value() -> None:
    opts = Opts()
    opts.AddFlag(["-a"], Switch)
    opts.AddFlag(["-b"], WithArg)
    opts.AddFlag(["-c"], WithArg)
    opts.Parse(["-abc", "d"], 2)
    assert list(opts.GetErrors()) == ["Missing argument for flag -b"]


def test_positional_words_and_the_separator_are_kept_in_order() -> None:
    opts = Opts()
    opts.AddFlag(["-a"], Switch)
    opts.AddFlag(["-b"], WithArg)
    opts.Parse(["somename", "-a", "--", "-b", "d"], 5)
    assert not opts.GetErrors()
    assert opts.GetSwitch("a") == 1
    assert list(opts.GetArgs()) == ["somename", "-b", "d"]
    opts.Parse(["--", "--"], 2)
    assert list(opts.GetArgs()) == ["--"]


def test_a_null_argv_and_an_empty_word_produce_no_errors() -> None:
    opts = Opts()
    opts.Parse(None, 0)
    assert opts.GetErrors().empty()
    opts.Parse([""], 1)
    assert opts.GetErrors().empty()
    assert list(opts.GetArgs()) == [""]


def test_a_missing_value_stops_at_the_flag_and_leaves_earlier_values() -> None:
    opts = Opts()
    opts.AddFlag(["--foo"], WithArg)
    opts.AddFlag(["-b"], Switch)
    opts.Parse(["--foo", "-b"], 2)
    assert list(opts.GetErrors()) == ["Missing argument for flag --foo"]
    assert opts.GetFlagValue("foo") == ""
    assert opts.GetSwitch("b") == 0
    opts.Parse(["--foo="], 1)
    assert list(opts.GetErrors()) == ["Missing argument for flag --foo"]


def test_a_switch_refuses_an_equals_value_and_repeats_are_refused() -> None:
    opts = Opts()
    opts.AddFlag(["--foo"], Switch)
    opts.Parse(["--foo=bar"], 1)
    assert list(opts.GetErrors()) == ["Flag --foo does not expect an argument"]
    assert opts.GetSwitch("foo") == 0
    opts.Parse(["--foo", "bar", "--foo"], 3)
    assert list(opts.GetErrors()) == ["Flag --foo appeared more than once"]


def test_a_repeated_value_flag_reports_the_value_it_already_has() -> None:
    opts = Opts()
    opts.AddFlag(["--foo", "-f"], WithArg)
    opts.Parse(["--foo", "bar", "-f", "baz"], 4)
    assert list(opts.GetErrors()) == ["Flag -f appeared more than once with the value: bar"]


def test_an_unknown_short_or_long_flag_stops_the_parse() -> None:
    opts = Opts()
    opts.AddFlag(["-foo"], WithArg)
    opts.Parse(["-foo=bar"], 1)
    assert list(opts.GetErrors()) == ["Unknown flag: -foo=bar"]
    assert opts.GetFlagValue("foo") == ""
    opts.Parse(["--nothing"], 1)
    assert list(opts.GetErrors()) == ["Unknown flag: --nothing"]


def test_a_grouped_word_with_an_unknown_letter_reports_that_letter() -> None:
    opts = Opts()
    opts.AddFlag(["-a"], Switch)
    opts.Parse(["-az"], 1)
    assert list(opts.GetErrors()) == ["Unknown flag: -z"]


def test_repeatable_switches_count_and_repeatable_values_keep_every_value() -> None:
    opts = Opts()
    opts.AddFlag(["-v"], Switch, "", Multiple)
    opts.AddFlag(["-a"], Switch)
    opts.AddFlag(["-m", "--module"], WithArg, "", Multiple)
    opts.Parse(["somename", "-vav", "-m", "foo", "--module", "bar"], 6)
    assert not opts.GetErrors()
    assert opts.GetSwitch("v") == 2
    assert list(opts.GetFlagValues("m")) == ["foo", "bar"]
    assert opts.GetFlagValue("m") == "bar"


def test_a_prefix_flag_takes_an_attached_or_separate_value() -> None:
    opts = Opts()
    opts.AddFlag(["--D"], WithArg, "", Multiple | Prefix)
    opts.Parse(["somename", "--D", "name", "--D=name", "--Dname"], 5)
    assert not opts.GetErrors()
    assert list(opts.GetFlagValues("D")) == ["name", "=name", "name"]
    opts.Parse(["--D"], 1)
    assert list(opts.GetErrors()) == ["Missing argument for flag --D"]
    opts.Parse(["--D", "-x"], 2)
    assert list(opts.GetErrors()) == ["Missing argument for flag --D"]


def test_a_short_prefix_flag_takes_the_rest_of_its_word_or_the_next_word() -> None:
    opts = Opts()
    opts.AddFlag(["-includeI"], WithArg, "", Multiple | Prefix)
    opts.Parse(["somename", "-includeI/foo/bar", "-includeI", "/foo/bar"], 4)
    assert not opts.GetErrors()
    assert list(opts.GetFlagValues("includeI")) == ["/foo/bar", "/foo/bar"]
    opts.Parse(["-x"], 1)
    assert list(opts.GetErrors()) == ["Unknown flag: -x"]


def test_a_short_value_flag_takes_the_next_word_and_a_grouped_value_word_fails() -> None:
    opts = Opts()
    opts.AddFlag(["-f", "--foo"], WithArg)
    opts.Parse(["-f", "bar"], 2)
    assert opts.GetFlagValue("f") == "bar"
    opts.Parse(["-f=bar"], 1)
    assert list(opts.GetErrors()) == ["Missing argument for flag -f"]
    opts.Parse(["-"], 1)
    assert list(opts.GetErrors()) == ["Unknown flag: -"]


def test_a_repeated_short_switch_in_one_group_is_refused() -> None:
    opts = Opts()
    opts.AddFlag(["--foo", "-f"], Switch)
    opts.Parse(["-ff"], 1)
    assert list(opts.GetErrors()) == ["Flag -f appeared more than once"]


def test_add_flag_refuses_empty_aliases_duplicates_and_prefix_switches() -> None:
    opts = Opts()
    with pytest.raises(ValueError, match="at least 1 name"):
        opts.AddFlag([], Switch)
    with pytest.raises(ValueError, match="The same flag `--a`"):
        opts.AddFlag(["--a", "--a"], Switch)
    opts.AddFlag(["-a"], Switch)
    with pytest.raises(ValueError, match="Flag `a` was added multiple times"):
        opts.AddFlag(["--a"], Switch)
    with pytest.raises(ValueError, match="kFlagPrefixArg but it's a Switch"):
        opts.AddFlag(["-D"], Switch, "", Prefix)


def test_add_flag_refuses_prefix_ambiguity_in_either_direction() -> None:
    opts = Opts()
    opts.AddFlag(["-f"], WithArg, "", Prefix)
    with pytest.raises(ValueError, match="ambiguous with the prefix flag"):
        opts.AddFlag(["-foo"], Switch)
    other = Opts()
    other.AddFlag(["-f22"], WithArg, "", Prefix)
    with pytest.raises(ValueError, match="ambiguous with the prefix flag"):
        other.AddFlag(["-f2"], WithArg, "", Prefix)
    third = Opts()
    third.AddFlag(["-f22"], Switch)
    with pytest.raises(ValueError, match="ambiguous with the prefix flag"):
        third.AddFlag(["-f2"], WithArg, "", Prefix)


def test_add_flag_allows_aliases_that_share_a_bare_name_and_shorter_non_prefixes() -> None:
    opts = Opts()
    opts.AddFlag(["-foo", "--foo"], WithArg)
    assert opts.GetFlagValue("foo") == ""
    other = Opts()
    other.AddFlag(["-f22"], WithArg, "", Prefix)
    other.AddFlag(["-f2"], Switch)
    other.Parse(["-f2"], 1)
    assert other.GetSwitch("f2") == 1


def test_results_refuse_unknown_flags_dashed_names_and_wrong_flag_kinds() -> None:
    opts = Opts()
    opts.AddFlag(["-v"], Switch)
    opts.AddFlag(["-b"], WithArg)
    for name in ("-v", "--v", "missing"):
        with pytest.raises(ValueError):
            opts.GetSwitch(name)
    with pytest.raises(ValueError):
        opts.GetSwitch("b")
    with pytest.raises(ValueError):
        opts.GetFlagValue("v")
    with pytest.raises(ValueError):
        opts.GetFlagValues("v")
    with pytest.raises(ValueError):
        opts.GetFlagValues("missing")


def test_typed_reads_parse_numbers_and_report_absent_values() -> None:
    opts = Opts()
    opts.AddFlag(["-b"], WithArg, "", Multiple)
    opts.Parse(["-b", "42"], 2)
    assert opts.GetFlagValueAs["int"]("b") == 42
    assert opts.GetFlagValueAs["float"]("b").value() == 42.0
    assert opts.GetFlagValueAs["double"]("b").value() == 42.0
    assert list(opts.GetFlagValuesAs["int"]("b")) == [42]
    opts.Parse(["bb"], 1)
    assert not opts.GetFlagValueAs["int"]("b").has_value()
    assert opts.GetFlagValueAs["int"]("b") == ROOT.std.nullopt
    assert opts.GetFlagValue("b") == ""


def test_typed_reads_refuse_bad_numbers_overflow_and_unknown_types() -> None:
    opts = Opts()
    opts.AddFlag(["-b"], WithArg, "", Multiple)
    for text in ("42a", "4.2", "1_0", " 1"):
        opts.Parse(["-b", text], 2)
        with pytest.raises(ValueError):
            opts.GetFlagValueAs["int"]("b")
    opts.Parse(["-b", "42as"], 2)
    with pytest.raises(ValueError):
        opts.GetFlagValueAs["float"]("b")
    opts.Parse(["-b", "2000000"], 2)
    with pytest.raises(IndexError):
        opts.GetFlagValueAs["unsigned char"]("b")
    with pytest.raises(ValueError):
        opts.GetFlagValueAs["not-a-cpp-type"]("b")
    opts.Parse(["-b", "1", "-b", "2a"], 4)
    with pytest.raises(ValueError):
        opts.GetFlagValuesAs["int"]("b")


def test_the_typed_read_descriptors_belong_to_an_instance() -> None:
    with pytest.raises(AttributeError):
        Opts.GetFlagValueAs  # noqa: B018 - class access is refused on purpose


def test_the_parsed_vectors_are_the_standard_library_vectors_roofs_tests_compare() -> None:
    opts = Opts()
    opts.AddFlag(["-a"], Switch)
    opts.Parse(["-a"], 1)
    assert opts.GetErrors() == std.vector["std::string"]([])
    opts.AddFlag(["-b"], WithArg, "", Multiple)
    opts.Parse(["-b", "x", "-b", "y"], 4)
    assert opts.GetFlagValues("b") == std.vector["std::string_view"](["x", "y"])
    assert opts.GetArgs() == std.vector["std::string"]([])
