"""``TGeoNavigator``: where a point is in the geometry, and where a ray from it goes.

    >>> geom.InitTrack(0, 0, -30, 0, 0, 1)                           # doctest: +SKIP
    >>> while geom.FindNextBoundaryAndStep():                        # doctest: +SKIP
    ...     print(geom.GetPath(), geom.GetStep())

The search is :mod:`xrdroot.geom.navigate`'s, over a copy of the geometry
(:mod:`.layout`) made when it is first asked anything and again whenever the geometry has
changed; here are ROOT's names for it, what it prints, and the nodes themselves as its
answers. ``TGeoManager`` has the same methods, which are its navigator's.
"""

from __future__ import annotations

import threading
from typing import Any

from ...cppstd import contraction
from ...errors import UnsupportedFeatureError
from ...geom.navigate import BIG, Frame, Navigator, Place, Priority, Track
from ..core.collections import TObjArray
from ..core.objects import TObject
from .layout import Layout, frame_of, matrix_of, numbered

__all__ = ["Navigating", "TGeoNavigator", "TGeoNavigatorArray"]

#: What a navigator keeps when the geometry it goes about is laid out again.
KEPT = ("point", "direction", "last_point", "last_safety", "safe", "outside", "on_boundary",
        "step_entering", "step_exiting", "same_location")  # fmt: skip


def _three(values: tuple[Any, ...]) -> list[float]:
    """Three numbers, given as an array or one by one."""
    given = values[0] if len(values) == 1 else values
    return [float(given[at]) for at in range(3)]


class TGeoNavigator(TObject):
    """``TGeoNavigator``: one place in the geometry, a direction, and the way on from there."""

    def __init__(self, manager: Any) -> None:
        super().__init__()
        self._manager = manager
        self._track = Track(contraction.fma if contraction.CONTRACTS else None)
        self._layout = Layout(self._track)
        self._engine: Navigator | None = None
        #: The parallel world gone about with, its prioritised places, and whether it is used.
        self._world: tuple[Any, Any, bool] = (None, None, False)
        self._priority: Priority | None = None
        #: Why that world cannot be gone about with, if it cannot.
        self._unready = ""

    # -- the geometry it goes about --------------------------------------------

    @property
    def _way(self) -> Navigator:
        """The engine's navigator, of the geometry as it is now, at the place it had got to."""
        top, old = self._manager.GetTopNode(), self._engine
        if top is None:
            raise UnsupportedFeatureError(
                "A geometry without a top volume has nowhere to navigate; call "
                "TGeoManager::SetTopVolume first."
            )
        world = self._manager._world_state()
        if old is not None and self._layout.is_current():
            if old.top.tag is top and world == self._world:
                return old
        else:
            self._layout = Layout(self._track)
        self._engine = self._laid(top, world, old)
        return self._engine

    def _laid(self, top: Any, world: tuple[Any, Any, bool], old: Navigator | None) -> Navigator:
        volume = self._layout.volume(top.GetVolume())
        made = Navigator(self._track, Place(volume, Frame(self._track), top.GetName(), tag=top))
        self._world, self._priority, self._unready = world, None, ""
        if world[1]:
            self._unready = world[0]._unready(made)
            self._priority = None if self._unready else world[0]._entered(made)
            made.priority = self._priority if world[2] else None
            made.to_top()
        if old is not None:
            for name in KEPT:
                setattr(made, name, getattr(old, name))
            self._resume(made, old)
        return made

    @staticmethod
    def _resume(made: Navigator, old: Navigator) -> None:
        """Back down the branch the old one was in, as far as it is still there - and where it
        was, whatever has moved since: ROOT works a branch out only as it goes down it."""
        branch = old.places[: old.level + 1]
        if branch[0].tag is not made.top.tag:
            return
        for level, place in enumerate(branch[1:], 1):
            tags = [at for at, one in enumerate(made.current.volume.places)
                    if one.tag is place.tag]  # fmt: skip
            if not tags:
                return
            made.down(tags[0], old.frames[level])

    @property
    def _asked(self) -> Navigator:
        """As :attr:`_way`, to be asked about a point or a ray: refused if it cannot answer."""
        way = self._way
        why = self._layout.refusal() or (self._world[2] and self._unready)
        if why:
            raise UnsupportedFeatureError(why)
        return way

    def _prioritised(self) -> Priority:
        """The parallel world's places, to be asked about a point."""
        self._way  # noqa: B018 - laid out again if anything has changed
        why = self._layout.refusal() or self._unready
        if why or self._priority is None:
            raise UnsupportedFeatureError(why)
        return self._priority

    # -- the point and the direction -------------------------------------------

    def GetCurrentPoint(self) -> list[float]:
        """``GetCurrentPoint``: the point itself, which moves as the navigator does."""
        return self._way.point

    def GetCurrentDirection(self) -> list[float]:
        return self._way.direction

    def SetCurrentPoint(self, *point: Any) -> None:
        self._way.point[:] = _three(point)

    def SetCurrentDirection(self, *direction: Any) -> None:
        self._way.direction[:] = _three(direction)

    # -- where the point is ----------------------------------------------------

    def FindNode(self, *point: Any) -> Any:
        """``FindNode()``, or ``FindNode(x, y, z)``: the deepest node that holds the point, and
        none outside. ROOT's one argument, whether the last answer may be trusted, changes
        nothing but how soon it answers."""
        way = self._asked
        if len(point) == 3:
            self.SetCurrentPoint(*point)
        return self._node(way.find())

    def InitTrack(self, *track: Any) -> Any:
        """``InitTrack(point, direction)``, or the six numbers of both."""
        half = len(track) // 2
        self.SetCurrentPoint(*track[:half])
        self.SetCurrentDirection(*track[half:])
        return self.FindNode()

    @staticmethod
    def _node(place: Place | None) -> Any:
        return None if place is None else place.tag

    def IsOutside(self) -> bool:
        return self._way.outside

    def SetOutside(self, flag: bool = True) -> None:
        self._way.outside = bool(flag)

    def IsOnBoundary(self) -> bool:
        return self._way.on_boundary

    def IsSameLocation(self, *point: Any) -> bool:
        """``IsSameLocation()``: whether the last search ended where the one before it did."""
        if point:
            raise UnsupportedFeatureError(
                "TGeoNavigator::IsSameLocation(x, y, z) - whether another point is in the same "
                "node - is not supported by xrdroot.pyroot; compare what FindNode(x, y, z) "
                "returns with GetCurrentNode() instead."
            )
        return self._way.same_location

    def Safety(self, inside: bool = False) -> float:
        """``Safety``: how far the point may move in any direction and meet nothing."""
        return self._asked.safety(bool(inside))

    def GetSafeDistance(self) -> float:
        return self._way.safe

    # -- along a ray -----------------------------------------------------------

    def FindNextBoundary(self, stepmax: float = BIG, path: str = "", frombdr: bool = False) -> Any:
        """``FindNextBoundary``: the node met next, and in ``GetStep()`` how far it is; the point
        stays. With ``path``, the way to that node alone, whatever lies between."""
        found = self._asked.look(float(stepmax), bool(frombdr), str(path))
        if path and found is None:
            self.Error("cd", f"Path {path} not valid")
        return self._node(found)

    def FindNextBoundaryAndStep(self, stepmax: float = BIG, compsafe: bool = False) -> Any:
        """``FindNextBoundaryAndStep``: the point moved to the next boundary, or by ``stepmax``
        if that is nearer, and the node it is then in; none when that is outside."""
        return self._node(self._asked.step(float(stepmax), bool(compsafe)))

    def GetStep(self) -> float:
        return self._track.step

    def SetStep(self, step: float) -> None:
        self._track.step = float(step)

    def IsStepEntering(self) -> bool:
        return self._way.step_entering

    def IsStepExiting(self) -> bool:
        return self._way.step_exiting

    def GetNextNode(self) -> Any:
        return self._node(self._way.next)

    # -- about the tree --------------------------------------------------------

    def GetPath(self) -> str:
        """``GetPath``: ``/TOP_1/chip_1/sensor_1``, and one blank outside the geometry."""
        return self._way.path()

    def CheckPath(self, path: str) -> bool:
        return self._way.route(str(path))[1]

    def cd(self, path: str = "") -> bool:
        """``cd``: to the node at ``path``, or as far towards it as there are nodes."""
        route, whole = self._way.route(str(path))
        self._way.follow(route)
        if not whole:
            self.Error("cd", f"Path {path} not valid")
        return whole

    def CdTop(self) -> None:
        self._way.to_top()

    def CdUp(self) -> None:
        self._way.up()

    def CdDown(self, which: Any) -> None:
        """``CdDown``: to a daughter of the current node, by its index or the node itself."""
        places = self._way.current.volume.places
        tags = [place.tag for place in places]
        self._way.down(which if isinstance(which, int) else tags.index(which))

    def CdNext(self) -> None:
        """``CdNext``: to the node ``FindNextBoundary`` met; the point stays where it is."""
        self._way.go_to_next()

    def PushPath(self, start: int = 0) -> int:
        return self._way.push(int(start))

    def PopPath(self) -> bool:
        return self._way.pop()

    def GetLevel(self) -> int:
        return self._way.level

    def GetStackLevel(self) -> int:
        """``GetStackLevel``: how many pushed paths are waiting to be popped."""
        return len(self._way.stack)

    def GetCurrentNode(self) -> Any:
        return self._way.current.tag

    def GetCurrentVolume(self) -> Any:
        return self.GetCurrentNode().GetVolume()

    def GetMother(self, up: int = 1) -> Any:
        return self._node(self._way.mother(int(up)))

    # -- its matrices ----------------------------------------------------------

    def GetCurrentMatrix(self) -> Any:
        """``GetCurrentMatrix``: where the current node is in the world."""
        _nodes, frames = self._branch()
        return matrix_of(frames[-1], numbered(frames)[-1])

    def _branch(self) -> tuple[list[Any], list[Frame]]:
        """The nodes down to the current one, and where each is in the world."""
        way = self._way
        return ([place.tag for place in way.places[: way.level + 1]],
                way.frames[: way.level + 1])  # fmt: skip

    def _below(self, frame: Frame, matrix: Any) -> Frame:
        """Where ``matrix`` puts something in what ``frame`` places."""
        return frame.then(frame_of(self._track, matrix))

    def MasterToLocal(self, master: Any, local: Any) -> None:
        local[:3] = self._way.frame.to_local(_three((master,)))

    def LocalToMaster(self, local: Any, master: Any) -> None:
        master[:3] = self._way.frame.to_master(_three((local,)))

    def MasterToLocalVect(self, master: Any, local: Any) -> None:
        local[:3] = self._way.frame.to_local_direction(_three((master,)))

    def LocalToMasterVect(self, local: Any, master: Any) -> None:
        master[:3] = self._way.frame.to_master_direction(_three((local,)))


class TGeoNavigatorArray(TObjArray):
    """``TGeoNavigatorArray``: one thread's navigators, and the one that thread is using."""

    def __init__(self, manager: Any) -> None:
        super().__init__()
        self._manager = manager
        self._current: TGeoNavigator | None = None

    def AddNavigator(self) -> TGeoNavigator:
        """``AddNavigator``: a navigator for this array's manager, made the thread's current."""
        navigator = TGeoNavigator(self._manager)
        self.Add(navigator)
        self._current = navigator
        return navigator

    def GetCurrentNavigator(self) -> TGeoNavigator | None:
        return self._current

    def SetCurrentNavigator(self, index: int) -> TGeoNavigator | None:
        found = self.At(int(index))
        current = found if isinstance(found, TGeoNavigator) else None
        self._current = current
        return current


class Navigating:
    """What ``TGeoManager`` does by its navigator: each of these is that one's method.

    ROOT keeps one array per thread, and each thread's current navigator inside it. A
    single-threaded geometry keeps its one navigator in ``_guide``; once
    ``SetMaxThreads`` has made the geometry multi-threaded, every thread that asks for
    a navigator gets its own, so concurrent tracks do not share a stack or a place."""

    #: Supplied by the ``TObject`` the manager composes this half into.
    Error: Any
    _closed: bool

    _guide: TGeoNavigator | None = None
    _navigators: dict[int, TGeoNavigatorArray]
    _navigator_lock: threading.Lock
    _multi_thread: bool = False
    _max_threads: int = 0

    def GetCurrentNavigator(self) -> TGeoNavigator:
        """``GetCurrentNavigator``: the navigator this thread is using, made if it has none."""
        ident = threading.get_ident()
        with self._navigator_lock:
            array = self._array(ident)
            if not self._multi_thread:
                if self._guide is None:
                    self._guide = array.AddNavigator()
                return self._guide
            current = array.GetCurrentNavigator()
            if current is None:
                current = array.AddNavigator()
            return current

    def AddNavigator(self) -> TGeoNavigator:
        """``AddNavigator``: a new navigator for this thread, and that thread's current one.

        The first navigator a single-threaded geometry makes is also its guide, so
        ``GetCurrentNavigator`` and the array's current navigator stay the same unless a
        caller asks for a second one explicitly."""
        with self._navigator_lock:
            array = self._array(threading.get_ident())
            navigator = array.AddNavigator()
            if not self._multi_thread and self._guide is None:
                self._guide = navigator
            return navigator

    def _array(self, ident: int) -> TGeoNavigatorArray:
        array = self._navigators.get(ident)
        if array is None:
            array = TGeoNavigatorArray(self)
            self._navigators[ident] = array
        return array

    def GetListOfNavigators(self) -> TGeoNavigatorArray | None:
        """``GetListOfNavigators``: this thread's navigators, or nothing before its first."""
        with self._navigator_lock:
            return self._navigators.get(threading.get_ident())

    def SetCurrentNavigator(self, index: int) -> bool:
        """``SetCurrentNavigator``: pick this thread's navigator by its place in its array."""
        with self._navigator_lock:
            array = self._navigators.get(threading.get_ident())
            if array is None:
                self.Error("SetCurrentNavigator", "No navigator defined for this thread")
                return False
            navigator = array.SetCurrentNavigator(index)
            if navigator is None:
                self.Error("SetCurrentNavigator",
                           f"Navigator {index} not existing for this thread")  # fmt: skip
                return False
            if not self._multi_thread:
                self._guide = navigator
            return True

    def SetMaxThreads(self, nthreads: int) -> None:
        """``SetMaxThreads``: allow ``nthreads`` tracks, once the geometry is closed."""
        if not self._closed:
            self.Error(
                "SetMaxThreads",
                "Cannot set maximum number of threads before closing the geometry",
            )
            return
        with self._navigator_lock:
            self._max_threads = int(nthreads) + 1
            if self._max_threads > 0:
                self._multi_thread = True

    def GetMaxThreads(self) -> int:
        """``GetMaxThreads``: how many threads the geometry allows."""
        return self._max_threads - 1

    def IsMultiThread(self) -> bool:
        """``IsMultiThread``: whether ``SetMaxThreads`` has made the geometry multi-threaded."""
        return self._multi_thread


def _forwarded(name: str) -> Any:
    def call(self: Navigating, *args: Any) -> Any:
        return getattr(self.GetCurrentNavigator(), name)(*args)

    method = getattr(TGeoNavigator, name)
    call.__name__, call.__doc__ = name, method.__doc__
    return call


for _name, _method in list(vars(TGeoNavigator).items()):
    if callable(_method) and not _name.startswith("_"):
        setattr(Navigating, _name, _forwarded(_name))
