"""``TStopwatch``, ``TBenchmark`` and ``TDatime``: clocks and dates, printed as ROOT prints them."""

from __future__ import annotations

import calendar
import datetime
import re
import time
from collections.abc import Callable
from typing import Any

from ...stdio import unflushed_call
from . import events
from .cformat import c_format
from .messages import Error
from .objects import TNamed, TObject

__all__ = ["TStopwatch", "TBenchmark", "gBenchmark", "TDatime", "TTimeStamp", "TTimer"]


class TStopwatch(TObject):
    """``TStopwatch``: real and CPU time, started when made, as ROOT's is."""

    kUndefined, kStopped, kRunning = 0, 1, 2

    def __init__(self) -> None:
        super().__init__()
        self._real = self._cpu = 0.0
        self._counter = 0
        self._state = self.kUndefined
        self.Start()

    def Start(self, reset: bool = True) -> None:
        """``Start``: from zero, or with ``reset`` false carrying on from what was kept."""
        if reset:
            self._real = self._cpu = 0.0
            self._counter = 0
        if self._state != self.kRunning:
            self._real_start, self._cpu_start = time.perf_counter(), time.process_time()
        self._state = self.kRunning
        self._counter += 1

    def Stop(self) -> None:
        if self._state == self.kRunning:
            self._real += time.perf_counter() - self._real_start
            self._cpu += time.process_time() - self._cpu_start
        self._state = self.kStopped

    def Continue(self) -> None:
        """``Continue``: start again without losing the time kept."""
        if self._state == self.kUndefined:
            return
        if self._state == self.kStopped:
            self._real_start, self._cpu_start = time.perf_counter(), time.process_time()
        self._state = self.kRunning

    def Reset(self) -> None:
        self.ResetCpuTime()
        self.ResetRealTime()

    def ResetCpuTime(self, time: float = 0.0) -> None:
        self.Stop()
        self._cpu = float(time)

    def ResetRealTime(self, time: float = 0.0) -> None:
        self.Stop()
        self._real = float(time)

    def RealTime(self) -> float:
        """``RealTime``: the seconds on the clock, stopping it first if it is running."""
        self.Stop()
        return self._real

    def CpuTime(self) -> float:
        """``CpuTime``: the processor seconds, stopping the clock first if it is running."""
        self.Stop()
        return self._cpu

    def Counter(self) -> int:
        return self._counter

    def Print(self, option: str = "") -> None:
        """``Print``: ``Real time 0:00:01, CP time 0.990``, with ``m`` or ``u`` finer."""
        real, cpu = max(self.RealTime(), 0.0), max(self.CpuTime(), 0.0)
        hours = int(real / 3600)
        real -= hours * 3600
        minutes = int(real / 60)
        real -= minutes * 60
        seconds = {"m": "%06.3f", "u": "%09.6f"}.get(str(option)[:1], "%02d")
        text = c_format(f"Real time %d:%02d:{seconds}, CP time %.3f", hours, minutes, real, cpu)
        if self._counter > 1:
            text += f", {self._counter} slices"
        print(text)


class TBenchmark(TNamed):
    """``TBenchmark``: stopwatches by name, and their times printed as ROOT prints them."""

    LINE = "%-10s: Real Time = %6.2f seconds Cpu Time = %6.2f seconds"

    def __init__(self) -> None:
        super().__init__("Benchmark", "ROOT benchmark")
        self._watches: dict[str, TStopwatch] = {}

    def Start(self, name: Any) -> None:
        self._watches[str(name)] = TStopwatch()

    def Stop(self, name: Any) -> None:
        watch = self._watches.get(str(name))
        if watch is not None:
            watch.Stop()

    def Reset(self) -> None:
        self._watches.clear()

    def GetBench(self, name: Any) -> int:
        """``GetBench``: where the stopwatch ``name`` is among those started, or -1."""
        return next((i for i, one in enumerate(self._watches) if one == str(name)), -1)

    def GetRealTime(self, name: Any) -> float:
        watch = self._watches.get(str(name))
        return 0.0 if watch is None else watch.RealTime()

    def GetCpuTime(self, name: Any) -> float:
        watch = self._watches.get(str(name))
        return 0.0 if watch is None else watch.CpuTime()

    def Show(self, name: Any) -> None:
        """``Show``: one stopwatch's times, stopping it."""
        self.Stop(name)
        self.Print(name)

    def Print(self, name: Any = "") -> None:
        """``Print``: one stopwatch's times; nothing of one never started, as in ROOT."""
        if self.GetBench(name) >= 0:
            print(c_format(self.LINE, str(name), self.GetRealTime(name), self.GetCpuTime(name)))

    def Summary(self, *totals: Any) -> tuple[float, float]:
        """``Summary``: every stopwatch's times, then their total."""
        real = cpu = 0.0
        for called, watch in self._watches.items():
            real, cpu = real + watch.RealTime(), cpu + watch.CpuTime()
            print(c_format(self.LINE, called, watch.RealTime(), watch.CpuTime()))
        print(c_format(self.LINE, "TOTAL", real, cpu))
        return real, cpu


#: ``gBenchmark``.
gBenchmark = TBenchmark()

#: ``EDayOfWeek``'s names as ``ctime`` spells them.
_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

#: The SQL date and time ``TDatime`` reads a string as, which is ROOT's own ``sscanf``
#: format ``"%d-%d-%d %d:%d:%d"``: the ``-`` and ``:`` literal, the space any whitespace
#: or none, each field a signed integer, and whatever follows the seconds passed over.
_SQL_TIME = re.compile(r"\s*([-+]?\d+)-([-+]?\d+)-([-+]?\d+)\s*([-+]?\d+):([-+]?\d+):([-+]?\d+)")


class TDatime(TObject):
    """``TDatime``: a date and time to the second, local, as ROOT keeps it."""

    classname = "TDatime"

    @property
    def members(self) -> dict[str, Any]:
        """The member ROOT writes: ``fDatime``, the date and time in one word.

        Its packing is ROOT's own, read off ``TDatime.h``'s getters: the year since 1995 in
        the top six bits, then month (4), day (5), hour (5), minute (6) and second (6).
        """
        at = self._t
        packed = (
            ((at.tm_year - 1995) << 26)
            | (at.tm_mon << 22)
            | (at.tm_mday << 17)
            | (at.tm_hour << 12)
            | (at.tm_min << 6)
            | at.tm_sec
        )
        return {"fDatime": packed}

    def __init__(self, *args: Any) -> None:
        super().__init__()
        self.Set(*args)

    def Set(self, *args: Any) -> None:
        """``Set()``: now; ``Set(date, time)`` as ``YYYYMMDD`` and ``HHMMSS``; six numbers;
        a moment in seconds; or ROOT's SQL date and time, ``"2017-07-03 01:00:00"``."""
        if not args:
            self._t = time.localtime()
        elif len(args) == 2:
            date, clock = int(args[0]), int(args[1])
            self._set_parts(date // 10000, date // 100 % 100, date % 100, clock // 10000,
                            clock // 100 % 100, clock % 100)  # fmt: skip
        elif len(args) == 1 and isinstance(args[0], str):
            self._set_sql(args[0])
        elif len(args) == 1:
            self._t = time.localtime(int(args[0]))
        else:
            self._set_parts(*(int(value) for value in args))

    def _set_sql(self, text: str) -> None:
        """The moment an SQL date and time stands for; one in another format is now, with
        ROOT's error, as ``TDatime`` says so rather than refusing."""
        found = _SQL_TIME.match(text)
        if found is None:
            Error("TDatime(sqlDatTime)",
                  "input string not in right format, set to current date/time")
            self._t = time.localtime()
            return
        self._set_parts(*(int(field) for field in found.groups()))

    def _set_parts(self, *parts: int) -> None:
        full = (*parts, 0, 0, 0, 0, 0, 0)[:6]
        stamp: Any = (*full, 0, 0, -1)
        self._t = time.localtime(time.mktime(stamp))

    def Convert(self, toGMT: bool = False) -> int:
        return int(time.mktime(self._t))

    def Get(self) -> int:
        """``Get``: the moment in one whole number, as a file keeps it - six fields of bits,
        the years counted from 1995."""
        fields = self._t
        packed = fields.tm_year - 1995
        for value, bits in zip(fields[1:6], (4, 5, 5, 6, 6), strict=True):
            packed = packed << bits | value
        return packed

    def GetDate(self) -> int:
        return self._t.tm_year * 10000 + self._t.tm_mon * 100 + self._t.tm_mday

    def GetTime(self) -> int:
        return self._t.tm_hour * 10000 + self._t.tm_min * 100 + self._t.tm_sec

    def GetYear(self) -> int:
        return self._t.tm_year

    def GetMonth(self) -> int:
        return self._t.tm_mon

    def GetDay(self) -> int:
        return self._t.tm_mday

    def GetHour(self) -> int:
        return self._t.tm_hour

    def GetMinute(self) -> int:
        return self._t.tm_min

    def GetSecond(self) -> int:
        return self._t.tm_sec

    def GetDayOfWeek(self) -> int:
        """``GetDayOfWeek``: 1 for Monday to 7 for Sunday."""
        return self._t.tm_wday + 1

    def AsString(self) -> str:
        """``AsString``: as ``ctime`` writes it, ``Thu Sep 25 12:00:00 2026``."""
        return time.asctime(self._t)

    def __str__(self) -> str:
        return self.AsString()

    def AsSQLString(self) -> str:
        return time.strftime("%Y-%m-%d %H:%M:%S", self._t)

    @unflushed_call
    def Print(self, option: str = "") -> None:
        print(f"Date/Time = {self.AsString()}")

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TDatime) and self.Convert() == other.Convert()

    def __hash__(self) -> int:
        return self.Convert()


class _Calendar:
    """A member function of ``TTimeStamp`` that is of the calendar: asked of the class it is
    given a date, ``(day, month, year)``, and asked of a moment it is of that one's, in UTC or
    the local time zone, so many seconds on."""

    def __init__(self, of: Callable[[datetime.date], int], title: str) -> None:
        self._of, self.__doc__ = of, title

    def __get__(self, moment: Any, owner: Any = None) -> Callable[..., int]:
        def asked(*given: Any) -> int:
            if len(given) == 3:
                day, month, year = given
                return self._of(datetime.date(year, month, day))
            return self._of(_day_of(moment, *given))

        return asked


def _day_of(moment: Any, utc: bool = True, later: int = 0) -> datetime.date:
    """The day ``moment`` is in, ``later`` seconds on."""
    zone = time.gmtime if utc else time.localtime
    return datetime.date(*zone(moment.GetSec() + later)[:3])


def _week(day: datetime.date) -> int:
    year, week, _ = day.isocalendar()
    return 100 * year + week


class TTimeStamp(TDatime):
    """``TTimeStamp``: a moment, which is a date and time here, to the second."""

    GetDayOfYear = _Calendar(lambda day: day.timetuple().tm_yday, "``GetDayOfYear``: from 1.")
    GetDayOfWeek = _Calendar(datetime.date.isoweekday, "``GetDayOfWeek``: from 1 for Monday to 7.")
    GetWeek = _Calendar(_week, "``GetWeek``: the year and its week, 202653, as ISO 8601's.")

    @staticmethod
    def IsLeapYear(year: int) -> bool:
        return calendar.isleap(year)

    def AsDouble(self) -> float:
        return float(self.Convert())

    def GetSec(self) -> int:
        return self.Convert()


class TTimer(TObject):
    """``TTimer([command | object,] ms[, synchronous])``: something to do every ``ms``.

    ROOT runs a timer from its event loop, between the commands typed at its
    prompt and whenever the program calls ``gSystem->ProcessEvents()``. A macro run
    in batch and ended (``root -b -q``) never gets back to that loop, so its timer
    never fires; here the program's own calls are all the loop there is, so one that
    makes them sees its timers fire, each when it is due and at most once a call.
    """

    def __init__(self, *args: Any) -> None:
        super().__init__()
        given = list(args)
        self._command = str(given.pop(0)) if given and isinstance(given[0], str) else ""
        self._object = given.pop(0) if given and isinstance(given[0], TObject) else None
        self._time = int(given[0]) if given else 0
        self._running = self._notifying = self._once = False
        self.Reset()

    def SetCommand(self, command: str) -> None:
        self._command = str(command)

    def GetCommand(self) -> str:
        return self._command

    def SetObject(self, obj: Any) -> None:
        self._object = obj

    def SetTime(self, ms: int) -> None:
        self._time = int(ms)

    def GetTime(self) -> int:
        return self._time

    def TurnOn(self) -> None:
        self._running = True
        events.join(self, self._turn)

    def TurnOff(self) -> None:
        self._running = False
        events.leave(self)

    _destruct = TurnOff

    def Start(self, ms: int = -1, single_shot: bool = False) -> None:
        """``Start``: fire ``ms`` from now, and every ``ms`` after unless ``single_shot``."""
        if int(ms) >= 0:
            self._time = int(ms)
        self._once = bool(single_shot)
        self.Reset()
        self.TurnOn()

    def Reset(self) -> None:
        """``Reset``: count the time from now."""
        self._timed_out = False
        self._due = time.monotonic() + self._time / 1000

    def HasTimedOut(self) -> bool:
        return self._timed_out

    def Timeout(self) -> None:
        """``Timeout``: a signal, which a class made from this one may answer."""

    def Notify(self) -> bool:
        """``Notify``: what is done when the time is up - the object told, the command run -
        and the count begun again."""
        self.Timeout()
        if self._object is not None:
            self._object.HandleTimer(self)
        if self._command:
            from .troot import gROOT

            gROOT.ProcessLine(self._command)
        self.Reset()
        return True

    def CheckTimer(self, now: Any = None) -> bool:
        """``CheckTimer``: fire if it is due; ``now`` is the clock's to say."""
        del now
        if time.monotonic() < self._due:
            return False
        self._timed_out = True
        if self._once:
            self.TurnOff()
        self.Notify()
        return True

    def _turn(self) -> None:
        """This timer's part of the event loop's round, which is none while it is firing: what
        it does may well call ``ProcessEvents`` itself."""
        if self._notifying:
            return
        self._notifying = True
        try:
            self.CheckTimer()
        finally:
            self._notifying = False

    def Stop(self) -> None:
        self.TurnOff()

    def IsRunning(self) -> bool:
        return self._running
