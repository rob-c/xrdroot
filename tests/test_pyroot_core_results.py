"""``ROOT::RResult<T>`` and its error: what a maker that may fail hands back, and how it says so.

ROOT's foundation layer answers a call that can refuse with a result rather than an exception:
the value, or the :class:`~xrdroot.errors.RError` saying why there is none. A caller takes the
value out with ``Unwrap()`` or ``Inspect()`` and either of them throws over an error; a caller
that reads nothing at all is told so at the ``;`` that destroys the temporary, because
``~RResultBase`` throws there - and only warns while another exception unwinds the stack, since
an exception out of a destructor ends the program.

The texts pinned here are ROOT's own, and so is the shape of the report: the message, then
``At:``, then one indented ``function [file:line]`` line per frame and a newline after the last.
``core/foundation/test/testException.cxx`` is what the whole of it is for, so the end-to-end
test at the bottom runs that file's own constructs through the translator.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cli import main
from xrdroot.errors import RError, RException, RLocation
from xrdroot.pyroot.core.results import UNCHECKED, UNFORWARDED, UNWINDING, RResult

#: The two frames ROOT's ``testException.cxx`` ends up with, innermost first.
SYSCALL = RLocation("ROOT::RResult<int> TestSyscall(bool)", "testException.cxx", 45)
CHAIN = RLocation("ROOT::RResult<int> TestChain(bool)", "testException.cxx", 51)


def failed(message: str = "failure") -> RResult:
    """A result that is an error rather than a value, as ``R__FAIL`` makes one."""
    return RResult(error=RError(message, SYSCALL))


def test_a_report_lists_every_frame_from_the_inside_out() -> None:
    error = RError("failure", SYSCALL)
    error.AddFrame(CHAIN)
    assert error.GetReport() == (
        "failure\nAt:\n"
        "  ROOT::RResult<int> TestSyscall(bool) [testException.cxx:45]\n"
        "  ROOT::RResult<int> TestChain(bool) [testException.cxx:51]\n"
    )
    assert list(error.GetStackTrace()) == [SYSCALL, CHAIN]
    assert error.GetStackTrace().at(1) == CHAIN
    assert str(error) == "failure"
    assert repr(error) == "<RError 'failure'>"


def test_an_error_with_no_frame_reports_its_message_alone() -> None:
    error = RError("plain")
    assert error.GetReport() == "plain"
    assert error.GetStackTrace() == []
    error.AppendToMessage(UNCHECKED)
    assert error.GetReport() == "plain (unchecked RResult access!)"


def test_the_foundation_names_are_the_ones_the_root_namespace_hands_out() -> None:
    assert ROOT.RResult is RResult
    assert ROOT.RError is RError
    assert ROOT.RException is RException
    assert ROOT.RLocation is RLocation


def test_a_result_hands_its_value_over_and_nothing_for_a_void_one() -> None:
    good = RResult(42)
    assert good.IsValid()
    assert good.Unwrap() == 42
    assert good.Inspect() == 42
    assert good.GetError() is None
    assert repr(good) == "<RResult 42>"
    nothing = ROOT.RResult.Success["void"]()
    assert nothing.IsValid()
    assert nothing.Unwrap() is None
    assert repr(nothing) == "<RResult void>"


def test_a_result_named_with_its_type_is_the_same_class() -> None:
    assert RResult["std::unique_ptr<int>"] is RResult
    assert ROOT.RResult.Success["int"]().IsValid()


def test_a_failed_result_throws_over_its_error_when_it_is_read() -> None:
    bad = failed()
    assert not bad.IsValid()
    assert bad.GetError() is not None
    assert repr(bad) == "<RResult <RError 'failure'>>"
    with pytest.raises(RException) as inspected:
        bad.Inspect()
    with pytest.raises(RException) as unwrapped:
        bad.Unwrap()
    assert inspected.value.what() == (
        "failure (unchecked RResult access!)\n"
        "At:\n"
        "  ROOT::RResult<int> TestSyscall(bool) [testException.cxx:45]\n"
    )
    assert unwrapped.value.what() == inspected.value.what()


def test_a_result_read_the_wrong_way_says_so_once_in_its_error() -> None:
    bad = failed()
    with pytest.raises(RException) as read:
        bad.ThrowOnError()
    assert read.value.what().startswith(f"failure{UNCHECKED}\n")
    with pytest.raises(RException) as again:
        bad.Unwrap()
    assert again.value.what() == read.value.what()


def test_a_result_nobody_looked_at_throws_as_the_statement_that_made_it_ends() -> None:
    with pytest.raises(RException, match="failure"):
        failed()._destruct()
    looked_at = failed()
    assert not bool(looked_at)
    looked_at._destruct()
    good = RResult(1)
    good._destruct()
    assert good.Unwrap() == 1


def test_a_result_let_go_while_another_exception_unwinds_only_warns(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def unwinding() -> None:
        result = failed()
        try:
            raise RuntimeError("from elsewhere")
        finally:
            result._destruct()

    with pytest.raises(RuntimeError, match="from elsewhere"):
        unwinding()
    warned = capsys.readouterr().err
    assert f"Warning in <ROOT::RResultBase::~RResultBase()>: {UNWINDING}\n" in warned


def test_forwarding_an_error_adds_the_frame_that_forwards_it() -> None:
    bad = failed()
    assert bad.Forward(CHAIN) is bad
    assert len(bad.GetError().GetStackTrace()) == 2  # type: ignore[union-attr]
    good = RResult(1)
    assert good.Forward(CHAIN) is good
    assert good.GetError() is None


def test_a_forwarded_error_is_answered_with_the_frame_that_forwards_it() -> None:
    inner = failed()
    assert not bool(inner)
    outer = RResult[int]()
    answered = outer.ForwardError(inner, CHAIN)
    # ROOT's is static: the error comes from the argument and is answered back, the object it
    # was asked on keeping whatever it held.
    assert answered is inner
    assert outer.GetError() is None
    assert len(inner.GetError().GetStackTrace()) == 2  # type: ignore[union-attr]
    inner._destruct()  # read, so the destructor leaves it alone


def test_forwarding_the_error_of_a_successful_operation_is_an_internal_error() -> None:
    good = RResult(1)
    assert good.ForwardError(good, CHAIN) is good
    assert good.GetError().GetReport() == (  # type: ignore[union-attr]
        f"{UNFORWARDED}\nAt:\n  ROOT::RResult<int> TestChain(bool) [testException.cxx:51]\n"
    )
    other = RResult()
    assert other.ForwardError(other, SYSCALL) is other
    assert str(other.GetError()) == UNFORWARDED


def test_a_result_is_built_from_what_an_inner_one_holds() -> None:
    copied = RResult(RResult(42))
    assert copied.Unwrap() == 42
    carried = RResult(RResult(error=RError("failure", SYSCALL)))
    assert carried.GetError() is not None
    named = RResult(error="text")
    assert str(named.GetError()) == "text"


def test_a_result_built_from_a_read_one_is_a_new_one_nobody_has_read() -> None:
    inner = failed()
    assert not bool(inner)
    with pytest.raises(RException):
        RResult(inner)._destruct()


#: ROOT's ``core/foundation/test/testException.cxx``, cut to the constructs this area carries:
#: the macro-made error, the frame ``R__FORWARD_RESULT`` adds, and a result thrown from the
#: ``;`` that destroys it. ROOT's own file is what the shapes were taken from.
PROGRAM = """
#include "gtest/gtest.h"

static ROOT::RResult<void> TestFailure()
{
   return R__FAIL("test failure");
}

static ROOT::RResult<void> TestSuccess()
{
   return ROOT::RResult<void>::Success();
}

static ROOT::RResult<void> TestSuccessOrFailure(bool succeed)
{
   if (succeed)
      return R__FORWARD_RESULT(TestSuccess());
   return R__FORWARD_RESULT(TestFailure());
}

static ROOT::RResult<int> TestSyscall(bool succeed)
{
   if (succeed)
      return 42;
   return R__FAIL("failure");
}

static ROOT::RResult<int> TestChain(bool succeed)
{
   auto rv = TestSyscall(succeed);
   return R__FORWARD_RESULT(rv);
}

static ROOT::RResult<int> TestChainMultiTypes(bool succeed)
{
   auto rv = TestSuccessOrFailure(succeed);
   if (!rv)
      return R__FORWARD_ERROR(rv);
   return 0;
}

TEST(Exception, Report)
{
   try {
      TestChain(false);
      EXPECT_TRUE(false) << "Above line should have thrown!";
   } catch (const ROOT::RException &e) {
      ASSERT_EQ(2U, e.GetError().GetStackTrace().size());
      EXPECT_THAT(e.GetError().GetStackTrace().at(0).fFunction,
                  ::testing::HasSubstr("TestSyscall(bool)"));
      EXPECT_THAT(e.GetError().GetStackTrace().at(1).fFunction,
                  ::testing::HasSubstr("TestChain(bool)"));
   }
}

TEST(Exception, ForwardResult)
{
   auto res = TestChain(true);
   ASSERT_TRUE(static_cast<bool>(res));
   EXPECT_EQ(42, res.Inspect());
}

TEST(Exception, ForwardError)
{
   EXPECT_THROW(TestSuccessOrFailure(false), ROOT::RException);
   EXPECT_NO_THROW(TestSuccessOrFailure(true));

   auto res = TestChainMultiTypes(true);
   ASSERT_TRUE(static_cast<bool>(res));
   EXPECT_EQ(0, res.Inspect());

   EXPECT_THROW(TestChainMultiTypes(false), ROOT::RException);
}

TEST(Exception, DiscardReturnValue)
{
   EXPECT_THROW(TestFailure(), ROOT::RException);
   EXPECT_NO_THROW(TestSuccess());
}

TEST(Exception, CheckReturnValue)
{
   auto rv = TestFailure();
   EXPECT_FALSE(rv);
   // No exception / crash when the scope closes
}

TEST(Exception, VoidThrowOnError)
{
   // no throw on success
   TestSuccess().ThrowOnError();
   // throw on failure
   EXPECT_THROW(TestFailure().ThrowOnError(), ROOT::RException);
}

TEST(Exception, MoveOnlyReturnType)
{
   auto TestMoveOnly = []() -> ROOT::RResult<std::unique_ptr<int>> {
      return std::make_unique<int>(1);
   };
   auto res = TestMoveOnly();

   // This will compile, but we only have read-only access
   const auto &copy_inner = res.Inspect();
   EXPECT_EQ(1, *copy_inner);

   // Instead, Unwrap is required to get ownership of the move-only type
   auto move_inner = res.Unwrap();
   EXPECT_EQ(1, *move_inner);
   move_inner.reset();
   move_inner = std::make_unique<int>(2);
   EXPECT_EQ(2, *move_inner);
}
"""


def test_roots_own_exception_tests_pass_end_to_end(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Seven of ``testException.cxx``'s bodies against the real ``xrdroot.pyroot``.

    The throw out of a discarded temporary, the frame forwarding adds, and the value read back
    out of a result whose type the translation cannot name.
    """
    source = tmp_path / "results.cxx"
    source.write_text(PROGRAM)
    status = main(["run", "-n", str(source)])
    printed = capsys.readouterr()
    assert status == 0, printed.out + printed.err
    assert "[  PASSED  ] 7 tests." in printed.out
