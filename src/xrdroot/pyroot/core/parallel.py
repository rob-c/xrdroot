"""``TThreadExecutor``, ``TProcessExecutor`` and the shared pool machinery ROOT runs work on.

ROOT's executors take a callable and a sequence and hand the answers back in the
order the sequence had them, whatever order the work finished in. ``Map`` gives
that list, ``MapReduce`` folds it with a reducer, ``Foreach`` discards it, and
``Submit`` returns a handle with ``.get()``. ``TThreadExecutor`` runs the work on
threads of this process; ``TProcessExecutor`` gives every worker its own
process, so what it runs sees no shared state - and its callable and arguments
must therefore be picklable, which the tutorials' free functions are.

``ExecutorUtils.ReduceObjects`` is subscripted by a type name and called, as the
translator writes it (``ROOT.ExecutorUtils.ReduceObjects['TH1F*']()``), and
answers a reducer for two of those objects: histograms add, numbers add,
collections extend.
"""

from __future__ import annotations

import concurrent.futures as _futures
import errno as _errno
import multiprocessing as _multiprocessing
import os
import pickle
import threading as _threading
import time as _time
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any, ClassVar

from ...cppstd.cells import Cell
from .directories import enable_thread_local_directories
from .messages import message
from .refs import store

__all__ = [
    "EExecutionPolicy",
    "TExecutor",
    "TSequentialExecutor",
    "TThreadExecutor",
    "TProcessExecutor",
    "TNumSlots",
    "TThreadedObject",
    "TSemaphore",
    "TThread",
    "TThreadPool",
    "TTask",
    "TThreadPoolTaskImp",
    "TTaskGroup",
    "ExecutorUtils",
]


class EExecutionPolicy:
    """``ROOT::EExecutionPolicy``: sequential, multi-thread, or multi-process execution."""

    kSequential = 0
    kMultiThread = 1
    kMultiProcess = 2


def _items(args: Any) -> list[Any]:
    """What to work through: anything iterable, which a string is not, or one argument."""
    if isinstance(args, (str, bytes)) or not hasattr(args, "__iter__"):
        return [args]
    return list(args)


def _is_single(fn: Callable[..., Any]) -> bool:
    """Whether the callable takes the item itself rather than a tuple of arguments."""
    try:
        import inspect

        parameters = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return True
    positional = [
        p for p in parameters.values()
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
    ]
    if any(p.kind == p.VAR_POSITIONAL for p in positional):
        return False
    return len(positional) <= 1


def _is_nullary(fn: Callable[..., Any]) -> bool:
    """Whether ``fn`` can be called with zero arguments (e.g. ``std::bind`` or ``[](){}``)."""
    try:
        import inspect

        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return False
    return not any(
        p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty
        for p in params
    )


def _call(fn: Callable[..., Any], item: Any) -> Any:
    """ROOT calls the work with the element; a tuple element is its arguments."""
    if isinstance(item, tuple) and not _is_single(fn):
        return fn(*item)
    return fn(item)


def _is_repeat_count(fn: Callable[..., Any], args: Any) -> bool:
    """Whether ``(fn, args)`` is ROOT's ``nTimes`` form (integer count and nullary callable)."""
    return isinstance(args, int) and not isinstance(args, bool) and _is_nullary(fn)


def _foreach_mutable(fn: Callable[..., Any], args: Any) -> None:
    """Apply ``fn`` to a mutable sequence, supplying an ``ItemRef`` on ``.value`` writes."""
    from ...cppstd.cells import ItemRef

    for idx in range(len(args)):
        try:
            fn(args[idx])
        except AttributeError:
            fn(ItemRef(args, idx))


def _reduce(red: Callable[..., Any], values: Sequence[Any]) -> Any:
    """Fold ``values`` via 2-arg ``red(a, b)`` or 1-arg ROOT vector reducer ``red(vec)``."""
    if not values:
        return None
    if _is_single(red):
        from ...cppstd.containers import std

        return red(std.vector(values))
    total = values[0]
    for value in values[1:]:
        total = red(total, value)
    return total


class _Submitted:
    """A pending answer, with the ``.get()`` a C++ ``std::future`` has."""

    def __init__(self, future: Any) -> None:
        self._future = future

    def get(self, timeout: float | None = None) -> Any:
        """``get``: the answer, waiting for it if it is not there yet."""
        return self._future.result(timeout)

    def wait(self, timeout: float | None = None) -> bool:
        import concurrent.futures as futures

        done, _ = futures.wait([self._future], timeout)
        return self._future in done

    def __repr__(self) -> str:
        return f"<submitted {self._future}>"


def _threads(workers: int) -> Any:
    """A pool of threads, each in a directory of its own from now on.

    ROOT's pools turn thread safety on as they are made, so that work which opens a file and
    writes into it is not moved out of it by another worker's file.
    """
    enable_thread_local_directories()
    return _futures.ThreadPoolExecutor(max_workers=workers)


class TExecutor:
    """The machinery both executors share: the pool, and the four ways to use it."""

    def __init__(self, nWorkers: int = 0) -> None:
        self._workers = int(nWorkers) if nWorkers else (os.cpu_count() or 1)
        self._pool: Any = None

    #: How this executor runs one piece of work: overridden by each kind of pool.
    def _make_pool(self, workers: int) -> Any:
        raise NotImplementedError

    def _ensure(self) -> Any:
        if self._pool is None:
            self._pool = self._make_pool(self._workers)
        return self._pool

    def GetPoolSize(self) -> int:
        """``GetPoolSize()``: number of worker threads/processes configured for this executor."""
        return self._workers

    def Policy(self) -> int:
        """``Policy()``: execution policy enum value."""
        return EExecutionPolicy.kSequential

    def Map(self, fn: Callable[..., Any], args: Any) -> list[Any]:
        """``Map``: every answer, in the order the arguments were given."""
        if _is_repeat_count(fn, args):
            return [fn() for _ in range(args)]
        items = _items(args)
        pool = self._ensure()
        if self._workers == 1 or len(items) <= 1:
            return [_call(fn, item) for item in items]
        return list(pool.map(lambda item: _call(fn, item), items))

    def Reduce(self, objects: Any, red: Callable[..., Any] | None = None) -> Any:
        """``Reduce(objs[, red])``: fold a sequence with ``red`` or default object merging."""
        values = _items(objects)
        if red is not None:
            return _reduce(red, values)
        return _reduce(_Reducer(), values)

    def MapReduce(
        self,
        fn: Callable[..., Any],
        args: Any,
        red: Callable[[Any, Any], Any],
        red2: Callable[[Any, Any], Any] | int | None = None,
    ) -> Any:
        """``MapReduce``: ``Map`` then fold with ``red``, or with ``red`` and ``red2`` in turn.

        ``red2`` is ROOT's two-stage form: the first folds each worker's answers,
        the second folds those - with one worker's answers that is the same fold.
        An integer fourth argument is ROOT's ``nChunks`` hint.
        """
        values = self.Map(fn, args)
        first = _reduce(red, values)
        if red2 is None or not callable(red2):
            return first
        return _reduce(red2, [first])

    def Foreach(self, fn: Callable[..., Any], args: Any, n_chunks: int = 0) -> None:
        """``Foreach``: run ``fn`` ``n`` times or over ``args`` (in-place for references)."""
        del n_chunks
        if _is_repeat_count(fn, args):
            for _ in range(args):
                fn()
            return None
        mutable = hasattr(args, "__len__") and hasattr(args, "__setitem__")
        if mutable and not isinstance(args, (str, bytes)):
            _foreach_mutable(fn, args)
            return None
        self.Map(fn, args)
        return None

    def Submit(self, fn: Callable[..., Any], *args: Any) -> Any:
        """``Submit``: start the work and hand back a handle whose ``.get()`` is its answer."""
        pool = self._ensure()
        if self._workers == 1:
            done: Any = _futures.Future()
            done.set_result(fn(*args))
            return _Submitted(done)
        return _Submitted(pool.submit(fn, *args))

    def __enter__(self) -> TExecutor:
        return self

    def __exit__(self, *why: Any) -> None:
        self.Close()

    def Close(self) -> None:
        """``Close``: stop the workers; a later use starts new ones, as a re-opened pool."""
        if self._pool is not None:
            self._pool.shutdown(wait=True)
            self._pool = None

class TSequentialExecutor(TExecutor):
    """``ROOT::TSequentialExecutor``: single-threaded sequential executor."""

    def __init__(self, nWorkers: int = 1) -> None:
        del nWorkers
        super().__init__(1)

    def _make_pool(self, workers: int) -> Any:
        del workers
        return None


class TThreadExecutor(TExecutor):
    """``TThreadExecutor``: the work runs on threads of this process, sharing its memory."""

    def Policy(self) -> int:
        return EExecutionPolicy.kMultiThread

    def _make_pool(self, workers: int) -> Any:
        return _threads(workers)


def _picklable(fn: Callable[..., Any], items: Sequence[Any]) -> bool:
    try:
        pickle.dumps((fn, items[:1]))
    except Exception:
        return False
    return True


class TProcessExecutor(TExecutor):
    """``TProcessExecutor``: every worker is a process, so nothing is shared between them.

    Work that cannot be pickled to a worker - a lambda, a bound method of an
    object holding a lock - runs on threads instead of failing: the answers the
    tutorials ask for are the same, and ROOT's own ``TProcessExecutor`` would
    refuse such a call outright.
    """

    def Policy(self) -> int:
        return EExecutionPolicy.kMultiProcess

    def _make_pool(self, workers: int) -> Any:
        return _threads(workers)

    def Map(self, fn: Callable[..., Any], args: Any) -> list[Any]:
        if _is_repeat_count(fn, args):
            return [fn() for _ in range(args)]
        items = _items(args)
        if self._workers == 1 or len(items) <= 1 or not _picklable(fn, items):
            return super().Map(fn, items)
        context = _multiprocessing.get_context("fork" if hasattr(os, "fork") else "spawn")
        with _futures.ProcessPoolExecutor(max_workers=self._workers, mp_context=context) as pool:
            return list(pool.map(_spawn_call, [(fn, item) for item in items]))


class InternalExecutor:
    """``ROOT::Internal::TExecutor``: policy-dispatching executor facade."""

    def __init__(self, *args: Any) -> None:
        policy, workers = _parse_internal_args(args)
        self._policy = policy
        if policy == EExecutionPolicy.kMultiProcess:
            self._inner: TExecutor = TProcessExecutor(workers)
        elif policy == EExecutionPolicy.kMultiThread:
            self._inner = TThreadExecutor(workers)
        else:
            self._inner = TSequentialExecutor()

    def Policy(self) -> int:
        return self._policy

    def GetPoolSize(self) -> int:
        return self._inner.GetPoolSize()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _parse_internal_args(args: tuple[Any, ...]) -> tuple[int, int]:
    """Decode ``Internal::TExecutor([policy[, nWorkers]] | [nWorkers])`` arguments."""
    if not args:
        return EExecutionPolicy.kSequential, 1
    if len(args) == 1:
        return (
            int(args[0]) if int(args[0]) in (0, 1, 2) else EExecutionPolicy.kSequential
        ), 0
    return int(args[0]), int(args[1])


class TSemaphore:
    """``TSemaphore``: counting semaphore wrapping ``threading.Semaphore``."""

    def __init__(self, initial: int = 1) -> None:
        import threading

        self._sem = threading.Semaphore(int(initial))

    def Wait(self, millisec: int = 0) -> int:
        """``Wait([millisec])``: acquire semaphore; returns 0 on success, 1 on timeout."""
        ms = int(millisec)
        if ms <= 0:
            self._sem.acquire()
            return 0
        return 0 if self._sem.acquire(timeout=ms / 1000.0) else 1

    def TryWait(self) -> int:
        """``TryWait()``: non-blocking acquire; returns 0 on success, 1 otherwise."""
        return 0 if self._sem.acquire(blocking=False) else 1

    def Post(self) -> int:
        """``Post()``: release one permit; returns 0."""
        self._sem.release()
        return 0

    def ClassName(self) -> str:
        return "TSemaphore"


def _spawn_call(pair: tuple[Callable[..., Any], Any]) -> Any:
    """One worker process's piece: the callable and its argument, sent together."""
    fn, item = pair
    return _call(fn, item)


class _Reducer:
    """A reducer for one type of object, as ``ReduceObjects['T*']()`` gives."""

    def __init__(self, type_name: str = "") -> None:
        self.type_name = type_name

    def __call__(self, one: Any, other: Any) -> Any:
        if one is None:
            return other
        if other is None:
            return one
        add = getattr(one, "Add", None)
        if callable(add):
            add(other)
            return one
        if isinstance(one, list):
            one.extend(other if isinstance(other, (list, tuple)) else [other])
            return one
        return one + other

    def __repr__(self) -> str:
        return f"<ReduceObjects {self.type_name or 'default'}>"


class _ReducerFactory:
    """One ``ReduceObjects<T>``: called, it makes the reducer for two ``T``."""

    def __init__(self, type_name: str = "") -> None:
        self.type_name = type_name

    def __call__(self) -> _Reducer:
        return _Reducer(self.type_name)


class _ReduceObjects:
    """``ExecutorUtils::ReduceObjects<T>`` as the translator writes it: subscript, then call."""

    def __getitem__(self, type_name: str) -> _ReducerFactory:
        return _ReducerFactory(str(type_name))

    def __call__(self) -> _ReducerFactory:
        return _ReducerFactory()


class ExecutorUtils:
    """``ROOT::ExecutorUtils``: the reducers and helpers ROOT's executors are used with."""

    ReduceObjects = _ReduceObjects()

    @staticmethod
    def ReduceVectors() -> _Reducer:
        """``ReduceVectors``: a reducer for two collections of the same kind."""
        return _Reducer("vector")


def _make_scalar_cell(owner: Any, ctype: str) -> Cell:
    """A slot's cell for an arithmetic ``T``, seeded with the model's value."""
    value = owner._arguments[0] if owner._arguments else 0
    return Cell(value, ctype)


def _root_class(name: str) -> Any:
    """The ROOT class called ``name``, looked up when a threaded object is first used."""
    import xrdroot.pyroot as ROOT

    try:
        return getattr(ROOT, name)
    except AttributeError as why:
        raise AttributeError(
            f"ROOT has no class {name!r}, so a TThreadedObject of it cannot be made; "
            "name one of the classes this library provides."
        ) from why


#: The C++ arithmetic type names a ``TThreadedObject`` can hold as a cell.
_SCALAR_CTYPES = frozenset(
    {
        "bool",
        "char",
        "double",
        "float",
        "int",
        "long",
        "long long",
        "short",
        "signed char",
        "size_t",
        "std::size_t",
        "uint",
        "unsigned char",
        "unsigned int",
        "unsigned long",
        "unsigned long long",
        "unsigned short",
    }
)


class TNumSlots:
    """``ROOT::TNumSlots``: the number of slots a threaded object starts with."""

    def __init__(self, fVal: int = 0) -> None:
        self.fVal = int(fVal)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TNumSlots):
            return NotImplemented
        return self.fVal == other.fVal

    def __repr__(self) -> str:
        return f"TNumSlots({self.fVal})"


class _MaxSlots:
    """``TThreadedObject<T>::fgMaxSlots``: ROOT's default number of slots."""

    def __init__(self, value: int) -> None:
        self._value = value

    @property
    def fVal(self) -> int:
        return self._value

    def __getitem__(self, type_name: Any) -> TNumSlots:
        """``fgMaxSlots`` reached through a template argument."""
        return TNumSlots(self._value)


class TThreadedObject:
    """``TThreadedObject<T>``: one ``T`` per thread, made when that thread first asks.

    ``Get()`` gives this thread's own instance - the tutorials copy it onto the
    stack and fill it in a tight loop, which is why ROOT makes the instance
    per thread rather than handing out a shared one. ``GetAtSlot`` and
    ``SetAtSlot`` name a slot explicitly, ``GetNSlots`` counts the slots and
    ``GetAtSlotUnchecked`` and ``GetAtSlotRaw`` read one without making it.
    ``SnapshotMerge()`` sums what every thread has so far into a fresh object,
    leaving the copies in place, and ``Merge()`` sums them into the first one
    and returns it. What sum means is the class's own: histograms ``Add``, and
    a class without ``Add`` is added with ``+``.
    """

    #: ``TThreadedObject<T>::fgMaxSlots``: ROOT starts every object with 64 slots.
    fgMaxSlots = _MaxSlots(64)

    def __init__(self, *arguments: Any) -> None:
        self._slots: list[Any] = []
        self._thread_slots: dict[Any, int] = {}
        self._merged: Any = None
        self._lock = _threading.RLock()
        model = arguments
        if model and isinstance(model[0], TNumSlots):
            self._slots = [None] * int(model[0].fVal)
            model = model[1:]
        else:
            self._slots = [None] * self.fgMaxSlots.fVal
        self._arguments = self._copy_arguments(model)

    def _copy_arguments(self, arguments: tuple[Any, ...]) -> tuple[Any, ...]:
        """Copy a single model object passed to the constructor, as ROOT's copy does."""
        if len(arguments) != 1:
            return arguments
        target = getattr(type(self), "_target_cls", None)
        arg = arguments[0]
        if target is not None and isinstance(arg, target):
            return (target(arg),)
        if hasattr(type(arg), "_cxx_methods_"):
            return (type(arg)(arg),)
        return arguments

    def __getattr__(self, name: str) -> Any:
        """``operator->()``: forward attribute access to this thread's instance."""
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(self.Get(), name)

    def _make(self) -> Any:
        raise AttributeError(
            "TThreadedObject needs the class it holds, written TThreadedObject<TH1F>; "
            "made without one there is no object to give each thread."
        )

    def _fill_slot(self, slot: int) -> Any:
        found = self._slots[slot]
        if found is None:
            found = self._make()
            self._slots[slot] = found
        return found

    def GetAtSlot(self, slot: int) -> Any:
        """``GetAtSlot``: one slot's object, made from the model if it is empty."""
        index = int(slot)
        with self._lock:
            if index < 0 or index >= len(self._slots):
                message("Warning", "TThreadedObject::GetAtSlot", "This slot does not exist.")
                return None
            return self._fill_slot(index)

    def GetAtSlotUnchecked(self, slot: int) -> Any:
        """``GetAtSlotUnchecked``: a slot's object without making it."""
        return self._slots[int(slot)]

    def GetAtSlotRaw(self, slot: int) -> Any:
        """``GetAtSlotRaw``: the raw pointer a slot holds."""
        return self._slots[int(slot)]

    def SetAtSlot(self, slot: int, value: Any) -> None:
        """``SetAtSlot``: replace one slot's object, ignoring a missing slot."""
        index = int(slot)
        if index < 0 or index >= len(self._slots):
            message(
                "Warning",
                "TThreadedObject::SetAtSlot",
                "This slot does not exist, doing nothing.",
            )
            return
        with self._lock:
            self._slots[index] = value

    def GetNSlots(self) -> int:
        """``GetNSlots``: the number of slots the object currently has."""
        with self._lock:
            return len(self._slots)

    def Get(self) -> Any:
        """``Get``: this thread's instance, made on first use."""
        ident = _threading.current_thread()
        with self._lock:
            slot = self._thread_slots.get(ident)
            if slot is None:
                slot = len(self._thread_slots)
                self._thread_slots[ident] = slot
                if slot == len(self._slots):
                    self._slots.append(None)
            return self._fill_slot(slot)

    def _sum(self) -> Any:
        """One object holding every used slot's contribution, made fresh.

        With no slot used ROOT still answers with an object - an empty one,
        which is what a monitoring thread prints before any worker has filled
        anything.
        """
        instances = [slot for slot in self._slots if slot is not None]
        if not instances:
            return self._make()
        first = instances[0]
        copyable = hasattr(first, "Clone")
        total = first.Clone(first.GetName()) if copyable else first
        for instance in instances[1:]:
            total = _Reducer()(total, instance)
        return total

    def _merge_custom(self, merge_function: Callable[..., Any]) -> Any:
        """``Merge`` with a caller's merge function: the first slot, folded with all slots."""
        with self._lock:
            first = self._slots[0] if self._slots else None
            slots = list(self._slots)
        merge_function(first, slots)
        return first

    def SnapshotMerge(self, merge_function: Any = None) -> Any:
        """``SnapshotMerge``: the sum so far, in a new object, the copies untouched."""
        if merge_function is not None:
            target = self._make()
            with self._lock:
                slots = list(self._slots)
            merge_function(target, slots)
            self._merged = target
            return target
        self._merged = self._sum()
        return self._merged

    def Merge(self, merge_function: Any = None) -> Any:
        """``Merge``: the sum so far, returned; a second call sums again from the copies."""
        if merge_function is not None:
            return self._merge_custom(merge_function)
        self._merged = self._sum()
        return self._merged

    def __repr__(self) -> str:
        used = sum(1 for slot in self._slots if slot is not None)
        return f"<TThreadedObject of {used} thread(s)>"

    @classmethod
    def __class_getitem__(cls, type_name: Any) -> Any:
        """``TThreadedObject<TH1F>``: the same machinery for the class named there."""
        if isinstance(type_name, type):
            return type(
                f"TThreadedObject[{type_name.__name__}]",
                (cls,),
                {
                    "_target_cls": type_name,
                    "_make": lambda self: type_name(*self._arguments),
                    "__doc__": TThreadedObject.__doc__,
                },
            )
        if not isinstance(type_name, str):
            return cls
        if type_name in _SCALAR_CTYPES:
            return type(
                f"TThreadedObject[{type_name}]",
                (cls,),
                {
                    "_scalar_ctype": type_name,
                    "_make": lambda self: _make_scalar_cell(self, type_name),
                    "__doc__": TThreadedObject.__doc__,
                },
            )
        return type(
            f"TThreadedObject[{type_name}]",
            (cls,),
            {"_make": lambda self: _root_class(type_name)(*self._arguments),
             "__doc__": TThreadedObject.__doc__},
        )


class TTask:
    """``TTask``: a named unit of work ROOT can queue under another task.

    ``Add`` hangs a subtask off this one, ``ExecuteTask`` runs a task with this
    one as its parent, and ``Run`` does this task's own work - nothing, for a
    task that only groups others, which is how the ``TTask`` tutorials use it.
    """

    def __init__(self, name: str = "", title: str = "") -> None:
        self.name = name
        self.title = title
        self._subtasks: list[TTask] = []
        self._parent: TTask | None = None

    def GetName(self) -> str:
        return self.name

    def GetTitle(self) -> str:
        return self.title

    def SetName(self, name: str) -> None:
        self.name = name

    def SetTitle(self, title: str) -> None:
        self.title = title

    def Add(self, task: TTask) -> None:
        """``Add``: a subtask, which this task then owns."""
        task._parent = self
        self._subtasks.append(task)

    def GetListOfTasks(self) -> list[TTask]:
        return list(self._subtasks)

    def GetParent(self) -> TTask | None:
        return self._parent

    def Run(self, option: str = "") -> None:
        """``Run``: do this task's work, then every subtask's, in the order added."""
        self.ExecuteTask(self, option)
        for task in self._subtasks:
            task.Run(option)

    def ExecuteTask(self, task: TTask, option: str = "") -> None:
        """``ExecuteTask``: run one task with this one as its parent; nothing, by default."""

    def CleanTasks(self, option: str = "") -> None:
        """``CleanTasks``: forget the subtasks once they have run, as ROOT does."""
        self._subtasks.clear()

    def GetOption(self) -> str:
        return ""

    def __repr__(self) -> str:
        return f"<TTask {self.name!r} with {len(self._subtasks)} subtask(s)>"


class TThreadPoolTaskImp:
    """``TThreadPoolTaskImp<task, argument>``: the base a pool task is written against.

    The pool calls :meth:`run`, which ROOT's base hands on to the task's own ``runTask``; a
    task written in Python may override :meth:`Process` in its place.
    """

    def __init__(self, *arguments: Any) -> None:
        self._arguments = arguments

    def run(self, argument: Any) -> bool:
        """``run(argument)``: the task's ``runTask``, and whether it did what it was to."""
        return bool(self.runTask(argument))

    def runTask(self, argument: Any) -> Any:
        """``runTask(argument)``: the work; a task in C++ replaces this."""
        self.Process(argument)
        return True

    def Process(self, *arguments: Any) -> Any:
        """``Process``: the work, of a task written in Python."""
        return None

    def GetTaskName(self) -> str:
        return type(self).__name__

    @classmethod
    def __class_getitem__(cls, names: Any) -> Any:
        """``TThreadPoolTaskImp<Task, Int_t>``: the base itself, keeping the names for ``repr``."""
        label = names if isinstance(names, str) else ", ".join(str(n) for n in names)
        return type(f"TThreadPoolTaskImp[{label}]", (cls,), {"__doc__": TThreadPoolTaskImp.__doc__})


#: The mutex ``TThread::Lock`` takes.
_MUTEX = _threading.RLock()
#: What ROOT answers when it is asked to kill a thread that is not running.
NOT_RUNNING = 13


class _OfOneOrAny:
    """A name ``TThread`` has twice: a method of one thread, and a static function given which.
    Python keeps one of the two, so this answers for both by how it is reached."""

    def __init__(self, of_one: Callable[[Any], Any], of_any: Callable[[Any], Any]) -> None:
        self._of_one, self._of_any = of_one, of_any

    def __get__(self, held: Any, owner: Any) -> Callable[..., Any]:
        return self._of_any if held is None else partial(self._of_one, held)


#: The states a cancel point ends a thread in: ``TThread``'s canceling and deleting.
ENDING = (5, 7)


class _Cancelled(BaseException):
    """What a cancel point raises in a thread that has been killed, to end its work there."""


class TThread:
    """``TThread(name, function, argument)``: one of ROOT's threads, started by ``Run``.

    ``Kill`` asks a thread to stop, which it does at its next ``CancelPoint`` - Python has no
    way to stop one anywhere else. ``Ps`` lists the threads there are, the newest first, as
    ROOT's own list has them, and a thread whose function has returned is ``Canceled`` there.
    """

    kInvalidState, kNewState, kRunningState, kTerminatedState = 0, 1, 2, 3
    kFinishedState, kCancelingState, kCanceledState, kDeletingState = 4, 5, 6, 7

    #: How ``Ps`` spells each state.
    _STATES = ("Invalid", "Idle", "Running", "Terminated", "Finished", "Canceling",
               "Canceled", "Deleting")  # fmt: skip
    #: The threads there are, as ``Ps`` lists them: the newest first.
    _known: ClassVar[list[TThread]] = []

    def __init__(self, name: Any = "", work: Any = None, *arguments: Any) -> None:
        if callable(name):  # TThread(function, argument): one with no name
            name, work, arguments = "<anon>", name, (*(() if work is None else (work,)), *arguments)
        self._name = str(name)
        self._state = self.kNewState
        self._cancels = True
        self._error: BaseException | None = None
        self._returned: Any = None
        self._thread: Any = None
        self._work, self._arguments = work, arguments
        TThread._known.insert(0, self)

    def Run(self, arg: Any = None, affinity: int = -1) -> int:
        """``Run(arg)``: start the work - again, if it has ended - with ``arg`` in place of the
        argument the thread was made with, when one is given."""
        if self.IsRunning() or self._work is None:
            return 0
        arguments = self._arguments if arg is None else (arg,)
        self._state = self.kRunningState
        self._thread = _threading.Thread(target=self._ran, args=arguments, daemon=True)
        self._thread.start()
        return 0

    def _ran(self, *arguments: Any) -> None:
        """The thread itself: the work, and what became of it."""
        enable_thread_local_directories()
        try:
            self._returned = self._work(*arguments)
        except _Cancelled:
            return
        except BaseException as why:  # kept, and raised by Join, as there is nobody else to tell
            self._error = why
        self._state = self.kCanceledState

    def Join(self, ret: Any = None) -> int:
        """``Join(&ret)``: wait for the work to finish; what it gave is put in ``ret``, and what
        it raised is raised again here. A thread never started is ROOT's error, and -1."""
        if self._thread is None:
            message("Error", f"Join {self._name}:0x{self.GetId() & 0xFFFFFFFFFFFFFFFF:x}",
                    "thread not running")  # fmt: skip
            return -1
        self._thread.join()
        if self._error is not None:
            why, self._error = self._error, None
            raise why
        if ret is not None:
            store(ret, self._returned)
        return 0

    @staticmethod
    def _kill(which: Any) -> int:
        """Ask a thread, or the one of that name or id, to end at its next cancel point."""
        thread = which if isinstance(which, TThread) else TThread.GetThread(which)
        if thread is None or thread._state != thread.kRunningState:
            return NOT_RUNNING
        thread._state = thread.kCancelingState
        return 0

    @staticmethod
    def _delete(thread: TThread | None) -> int:
        """Have a thread that is running end, which is -1. It stays on ROOT's list."""
        if thread is None or thread._state != thread.kRunningState:
            return 0
        thread._state = thread.kDeletingState
        return -1

    #: ``t->Kill()`` of a thread, and ``TThread::Kill(name)`` or ``Kill(id)`` of any.
    Kill = _OfOneOrAny(_kill, _kill)
    #: ``t->Delete()``, which is ``delete t``, and ``TThread::Delete(t)``, which stops it.
    Delete = _OfOneOrAny(lambda held: held._destruct(), _delete)

    def _destruct(self) -> None:
        """``~TThread``: ROOT's list of threads no longer has it."""
        TThread._known[:] = [each for each in TThread._known if each is not self]

    def IsRunning(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def GetName(self) -> str:
        return self._name

    def GetState(self) -> int:
        return self._state

    def GetId(self) -> int:
        return -1 if self._thread is None else int(self._thread.ident)

    @staticmethod
    def Exists() -> int:
        """``Exists``: how many threads there are."""
        return len(TThread._known)

    @staticmethod
    def GetThread(which: Any) -> Any:
        """``GetThread(name)`` or ``GetThread(id)``: the thread, or ``None``."""
        asked = TThread.GetName if isinstance(which, str) else TThread.GetId
        return next((each for each in TThread._known if asked(each) == which), None)

    @staticmethod
    def Self() -> Any:
        """``Self``: the thread asking, or ``None`` of one ROOT did not start."""
        return TThread.GetThread(TThread.SelfId())

    @staticmethod
    def SelfId() -> int:
        """``SelfId``: the id of the thread asking."""
        return _threading.get_ident()

    @staticmethod
    def SetCancelOn() -> int:
        return TThread._set_cancels(True)

    @staticmethod
    def SetCancelOff() -> int:
        return TThread._set_cancels(False)

    @staticmethod
    def _set_cancels(wanted: bool) -> int:
        asking = TThread.Self()
        if asking is not None:
            asking._cancels = wanted
        return 0

    @staticmethod
    def SetCancelDeferred() -> int:
        """``SetCancelDeferred``: stop at a cancel point only, which is how it is here anyway."""
        return 0

    SetCancelAsynchronous = SetCancelDeferred

    @staticmethod
    def CancelPoint() -> int:
        """``CancelPoint``: where a thread that has been killed, and lets itself be, ends."""
        asking = TThread.Self()
        if asking is not None and asking._cancels and asking._state in ENDING:
            raise _Cancelled
        return 0

    @staticmethod
    def Lock() -> int:
        """``Lock``: ROOT's one mutex of its own, taken; the thread holding it may again."""
        _MUTEX.acquire()
        return 0

    @staticmethod
    def TryLock() -> int:
        """``TryLock``: the mutex if it is free, which is 0, or ``EBUSY``."""
        return 0 if _MUTEX.acquire(blocking=False) else _errno.EBUSY

    @staticmethod
    def UnLock() -> int:
        _MUTEX.release()
        return 0

    @staticmethod
    def Sleep(secs: int, nanos: int = 0) -> int:
        """``Sleep(secs, nanos)``: wait that long."""
        _time.sleep(int(secs) + int(nanos) / 1e9)
        return 0

    @staticmethod
    def Printf(format_string: str, *arguments: Any) -> None:
        """``Printf``: ROOT's own printf - the C format, thread-safely, to standard output."""
        from .cformat import c_format

        print(c_format(format_string, *arguments))

    @staticmethod
    def Ps() -> None:
        """``Ps``: ROOT's table of its threads, each in thirty columns and then its state."""
        print("     Thread                   State")
        for number, thread in zip(range(TThread.Exists(), 0, -1), TThread._known, strict=True):
            called = f"{number:3d}  {thread.GetName()}:0x{thread.GetId() & 0xFFFFFFFFFFFFFFFF:x}"
            print(f"{called[:30]:<30s}{TThread._STATES[thread._state]:<11s}")

    ps = Ps

    def __repr__(self) -> str:
        return f"<TThread {self._name!r} running={self.IsRunning()}>"


class TThreadPool:
    """``TThreadPool<T, A>``: tasks pushed onto a pool, which its threads then process.

    ``PushTask(task, argument)`` queues one; ``Drain`` runs everything queued on
    the pool's threads and waits; ``Stop`` drains and shuts the pool down.
    """

    def __init__(self, nThreads: int = 0, needDbg: bool = False) -> None:
        self._threads = int(nThreads) if nThreads else (os.cpu_count() or 1)
        self._debug = bool(needDbg)
        self._queued: list[tuple[Any, Any]] = []
        self._pool: Any = None

    def PushTask(self, task: Any, argument: Any = None) -> None:
        """``PushTask``: queue one task with the argument its ``Process`` takes."""
        self._queued.append((task, argument))

    def Drain(self) -> None:
        """``Drain``: run what is queued, on the pool's threads, and wait for all of it."""
        if not self._queued:
            return
        if self._pool is None:
            self._pool = _threads(self._threads)
        work, self._queued = self._queued, []
        futures = [self._pool.submit(getattr(task, "run", None) or task.Process, argument)
                   for task, argument in work]  # fmt: skip
        for future in futures:
            future.result()

    def Stop(self, wait: bool = True) -> None:
        """``Stop``: drain what is queued, then shut the threads down."""
        self.Drain()
        if self._pool is not None and wait:
            self._pool.shutdown(wait=True)
            self._pool = None

    def GetPoolSize(self) -> int:
        return self._threads

    @classmethod
    def __class_getitem__(cls, names: Any) -> Any:
        """``TThreadPool<T, A>``: the pool, keeping the names for ``repr``."""
        label = names if isinstance(names, str) else ", ".join(str(n) for n in names)
        return type(f"TThreadPool[{label}]", (cls,), {"__doc__": TThreadPool.__doc__})

    def __repr__(self) -> str:
        return f"<TThreadPool of {self._threads} thread(s), {len(self._queued)} queued>"


class TTaskGroup:
    """``ROOT::Experimental::TTaskGroup``: work items run together and waited for.

    ROOT's is a ``tbb::task_group``: ``Run`` puts an item on the calling thread's own stack
    of work, and ``Wait`` has that thread take items off it - the last put on first - until
    none is left. That is what is done here, on the calling thread, so the items of a group
    run in the order ROOT's own thread runs them; an item may add others to its group.
    """

    def __init__(self, other: TTaskGroup | None = None) -> None:
        from ...rdf.frame import IsImplicitMTEnabled

        if not IsImplicitMTEnabled():
            raise RuntimeError(
                "Implicit parallelism not enabled. Cannot instantiate a TTaskGroup."
            )
        self._waiting: list[Callable[[], Any]] = []
        if other is not None:  # the move constructor: the items go with it
            self._waiting, other._waiting = other._waiting, []

    def Run(self, closure: Callable[[], Any]) -> None:
        """``Run``: add one item to the group; it has run by the end of ``Wait``."""
        self._waiting.append(closure)

    def Wait(self) -> None:
        """``Wait``: return once every item, and every item those added, has run."""
        while self._waiting:
            self._waiting.pop()()

    def Cancel(self) -> None:
        """``Cancel``: forget the items that have not begun."""
        self._waiting.clear()

    def _destruct(self) -> None:
        """``~TTaskGroup``: ROOT waits for the items before the group goes."""
        self.Wait()

    def __repr__(self) -> str:
        return f"<TTaskGroup of {len(self._waiting)} waiting item(s)>"
