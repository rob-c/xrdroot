"""``TThread``, against what ROOT 6.40.04 prints and answers for the same calls."""

from __future__ import annotations

import re
import threading

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source

TThread = ROOT.TThread
NEW, RUNNING, CANCELLING, CANCELLED, DELETING = 1, 2, 5, 6, 7


@pytest.fixture(autouse=True)
def no_threads_of_before():
    """ROOT's list of threads, empty as a program finds it."""
    TThread._known.clear()
    yield
    TThread._known.clear()


def _waiting(name: str = "held") -> tuple[ROOT.TThread, threading.Event]:
    """A thread that runs until it is let go."""
    let_go = threading.Event()
    return TThread(name, lambda _: let_go.wait(10), None), let_go


def test_a_thread_is_idle_until_it_is_run_and_join_waits_for_it():
    done: list[int] = []
    thread = TThread("h1", done.append, 1)
    assert (thread.GetName(), thread.GetState(), thread.GetId(), done) == ("h1", NEW, -1, [])
    assert thread.Run() == 0
    assert thread.Join() == 0
    assert (done, thread.GetState(), thread.IsRunning()) == ([1], CANCELLED, False)
    assert thread.GetId() > 0
    assert "h1" in repr(thread)


def test_a_thread_that_has_ended_runs_again_and_one_that_is_running_does_not():
    done: list[int] = []
    thread = TThread("h1", done.append, 1)
    thread.Run()
    thread.Join()
    thread.Run(5)  # with another argument than it was made with
    thread.Join()
    assert done == [1, 5]
    held, let_go = _waiting()
    held.Run()
    first = held.GetId()
    assert held.Run() == 0 and held.GetId() == first
    let_go.set()
    held.Join()
    assert TThread("idle").Run() == 0  # nothing to run


def test_join_hands_over_what_the_work_gave_and_is_an_error_of_an_idle_thread(capsys):
    thread = TThread(lambda given: given + 6, 1)  # a thread may have no name
    assert thread.GetName() == "<anon>"
    assert TThread(lambda: None).GetName() == "<anon>"
    assert thread.Join() == -1
    said = capsys.readouterr().err
    assert said == "Error in <Join <anon>:0xffffffffffffffff>: thread not running\n"
    thread.Run()
    given = ROOT.std.vector("int")([0])
    assert thread.Join(given) == 0
    assert given[0] == 7


def test_a_thread_that_raised_raises_it_from_join_once():
    def explode() -> None:
        raise RuntimeError("the work failed")

    thread = TThread("bad", explode)
    thread.Run()
    with pytest.raises(RuntimeError, match="the work failed"):
        thread.Join()
    assert thread.Join() == 0


def test_ps_lists_the_newest_first_in_roots_columns(capsys):
    held, let_go = _waiting("aa")
    TThread("b" * 27, print, None)
    held.Run()
    TThread.ps()
    let_go.set()
    held.Join()
    TThread.Ps()
    printed = re.sub("0x[0-9a-f]+", "0xN", capsys.readouterr().out).splitlines()
    heading = "     Thread                   State"
    idle = "  2  bbbbbbbbbbbbbbbbbbbbbbbbbIdle       "
    assert printed[:3] == [heading, idle, printed[2]]
    assert re.fullmatch(r"  1  aa:0xN +Running    ", printed[2])
    assert printed[3:5] == [heading, idle]
    assert re.fullmatch(r"  1  aa:0xN +Canceled   ", printed[5])


def test_a_killed_thread_ends_at_its_next_cancel_point():
    reached, let_go, past = threading.Event(), threading.Event(), []

    def work() -> None:
        TThread.SetCancelDeferred()
        TThread.SetCancelOff()
        reached.set()
        let_go.wait(10)
        TThread.CancelPoint()  # not while it is off
        past.append("off")
        TThread.SetCancelOn()
        TThread.CancelPoint()
        past.append("on")

    thread = TThread("cc", work)
    thread.Run()
    reached.wait(10)
    assert TThread.Kill("cc") == 0
    let_go.set()
    thread.Join()
    assert (past, thread.GetState()) == (["off"], CANCELLING)
    assert TThread.CancelPoint() == 0  # the main thread is none of ROOT's
    assert TThread.SetCancelOn() == 0


def test_killing_a_thread_that_is_not_running_is_thirteen():
    idle = TThread("idle", print)
    assert (idle.Kill(), TThread.Kill("nobody"), TThread.Kill(12)) == (13, 13, 13)


def test_deleting_a_running_thread_asks_it_to_stop_and_an_idle_one_is_let_be():
    held, let_go = _waiting()
    held.Run()
    assert (TThread.Delete(held), held.GetState()) == (-1, DELETING)
    let_go.set()
    held.Join()
    assert (TThread.Delete(TThread("idle")), TThread.Delete(None), TThread.Exists()) == (0, 0, 2)
    held.Delete()  # the method is C++'s ``delete``, and takes it off the list
    assert TThread.Exists() == 1


def test_a_thread_is_found_by_its_name_and_by_its_id_and_knows_itself():
    found: list[object] = []
    thread = TThread("me", lambda: found.append(TThread.Self()))
    thread.Run()
    thread.Join()
    assert found == [thread]
    assert TThread.GetThread("me") is thread
    assert TThread.GetThread(thread.GetId()) is thread
    assert TThread.GetThread("nobody") is None
    assert TThread.Self() is None


def test_the_mutex_is_the_holders_until_it_gives_it_back():
    tried: list[int] = []
    assert (TThread.Lock(), TThread.Lock(), TThread.UnLock()) == (0, 0, 0)
    other = TThread("other", lambda: tried.append(TThread.TryLock()))
    other.Run()
    other.Join()
    assert tried[0] != 0
    TThread.UnLock()
    assert TThread.TryLock() == 0
    TThread.UnLock()


def test_sleep_is_in_seconds_and_nanoseconds_and_printf_is_roots(capsys):
    watch = ROOT.TStopwatch()
    assert TThread.Sleep(0, 20_000_000) == 0
    assert 0.015 < watch.RealTime() < 5
    TThread.Printf("thread %ld here", 3)
    assert capsys.readouterr().out == "thread 3 here\n"


def test_a_thread_of_a_block_is_gone_from_the_list_as_the_block_ends(capsys):
    run_source(
        """
        void *work(void *p) { printf("got %ld\\n", (long)p); return nullptr; }
        void threads() {
            {
                TThread t("t", work, (void *)3);
                t.Run();
                t.Join();
                printf("%d\\n", TThread::Exists());
            }
            printf("%d\\n", TThread::Exists());
        }
        """,
        "threads.C",
    )
    assert capsys.readouterr().out == "got 3\n1\n0\n"


def test_a_pool_runs_the_run_task_a_program_wrote(capsys):
    run_source(
        """
        enum EProc {start, clean};
        class Task : public TThreadPoolTaskImp<Task, EProc> {
        public:
            int ran = -1;
            bool runTask(EProc what) { ran = what; return true; }
        };
        void pool() {
            TThreadPool<Task, EProc> threads(2);
            vector<Task> tasks(3);
            for (auto &task : tasks) threads.PushTask(task, clean);
            threads.Stop(true);
            for (auto &task : tasks) printf("%d\\n", task.ran);
        }
        """,
        "pool.C",
    )
    assert capsys.readouterr().out == "1\n1\n1\n"


def test_a_pool_task_written_in_python_may_give_process_alone():
    done: list[int] = []

    class Task(ROOT.TThreadPoolTaskImp["Task", "int"]):
        def Process(self, given: int) -> None:
            done.append(given)

    assert Task().run(4) is True
    assert done == [4]


def test_a_lock_guard_takes_its_mutex_and_releases_it_when_dropped():
    calls: list[str] = []

    class Held:
        def Lock(self) -> None:
            calls.append("Lock")

        def ReadLock(self) -> None:
            calls.append("ReadLock")

        def WriteLock(self) -> None:
            calls.append("WriteLock")

        def UnLock(self) -> None:
            calls.append("UnLock")

    for macro, lock in (
        (ROOT.R__LOCKGUARD, "Lock"),
        (ROOT.R__READ_LOCKGUARD, "ReadLock"),
        (ROOT.R__WRITE_LOCKGUARD, "WriteLock"),
    ):
        calls.clear()
        guard = macro(Held())
        assert calls == [lock]
        del guard
        assert calls == [lock, "UnLock"]
    assert ROOT.gGlobalMutex is ROOT.gCoreMutex
