"""``TGenerator`` and ``TPythia8``: events made by Pythia 8 itself, as ROOT reads them.

The numbers are ROOT 6.40.04's, whose Pythia is 8.312; with another, or with none, the tests of
its events are left out, and a stand-in for it tests what is this package's own.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.particles import generator


class Record:
    """One of Pythia's records: its code, whether it is final, and numbers to tell it by."""

    def __init__(self, code: int, final: bool, number: int) -> None:
        self.code, self.final, self.number = code, final, number

    def id(self) -> int:
        return self.code

    def isFinal(self) -> bool:
        return self.final

    def __getattr__(self, name: str):
        places = ("mother1", "mother2", "daughter1", "daughter2", "px", "py", "pz", "e",
                  "xProd", "yProd", "zProd", "tProd")  # fmt: skip
        return lambda: 100 * self.number + places.index(name)


class Event(list):
    """``Pythia8::Event``: its records."""

    def size(self) -> int:
        return len(self)

    def list(self) -> None:
        print("the event")


class Pythia:
    """What ``TPythia8`` asks of Pythia, written down."""

    def __init__(self, directory: str, banner: bool) -> None:
        self.asked = [(directory, banner)]
        self.event = Event()
        note = SimpleNamespace(**{name: self._noting(name) for name in
                                  ("mode", "parm", "listAll", "listChanged", "list")})  # fmt: skip
        self.settings = self.particleData = note
        self.readString, self.readFile = self._noting("readString"), self._noting("readFile")
        self.init, self.stat = self._noting("init"), self._noting("stat")

    def _noting(self, name: str):
        def noted(*args) -> bool:
            self.asked.append((name, *args))
            return True

        return noted

    def next(self) -> None:
        first = [] if self.event else [Record(90, False, 0)]
        self.event[:] = [*first, Record(2212, False, 1), Record(211, True, 2), Record(22, True, 3)]


@pytest.fixture(autouse=True)
def table(monkeypatch):
    """A table of its own to add states to, which is not the one the other tests count."""
    monkeypatch.setattr(ROOT.TDatabasePDG, "_instance", None)


@pytest.fixture
def pythia(monkeypatch):
    monkeypatch.setitem(sys.modules, "pythia8mc", SimpleNamespace(Pythia=Pythia))
    monkeypatch.setattr(generator.TPythia8, "_instance", None)


def test_pythia_missing_is_refused_with_what_installs_it(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pythia8mc", None)
    with pytest.raises(UnsupportedFeatureError, match=r"pip install xrdroot\[pythia\]"):
        ROOT.TPythia8()


def test_the_events_particles_are_numbered_as_root_numbers_them(pythia) -> None:
    """The record of the whole event is left out, and every mother and daughter is one less."""
    made = ROOT.TPythia8(False)
    assert made.Pythia8().asked == [("", False)] and made.GetN() == 0
    made.GenerateEvent()
    assert made.GetN() == 3 and made.GetNumberOfParticles() == 4
    particles = ROOT.TClonesArray("TParticle", 10)
    assert made.ImportParticles(particles, "All") == 3 and made.GetN() == 3
    first = particles.At(0)
    assert (first.GetPdgCode(), first.GetStatusCode()) == (2212, 0)
    assert (first.GetFirstMother(), first.GetDaughter(1)) == (99, 102)
    assert (first.Px(), first.Energy(), first.Vx(), first.T()) == (104, 107, 108, 111)
    assert made.ImportParticles(particles) == 2 and particles.At(0).GetPdgCode() == 211
    assert made.ImportParticles(particles, "Final") == 2
    assert made.ImportParticles(particles, "Some") == 0 and particles.GetEntries() == 0


def test_its_own_particles_are_all_of_them_from_one(pythia) -> None:
    made = ROOT.TPythia8("somewhere/xmldoc")
    assert made.Pythia8().asked == [("somewhere/xmldoc", True)]
    made.GenerateEvent()
    own = made.ImportParticles("All")
    assert own is made.GetListOfParticles() and own.At(0) is None
    assert [own.At(at).GetPdgCode() for at in (1, 2, 3)] == [2212, 211, 22]
    made.GenerateEvent()  # with no record of the whole, nothing is taken off a place
    assert made.GetN() == 2 and made.GetParticle(1).GetFirstMother() == 100


def test_beams_are_given_by_their_energy_together_or_each_by_its_own(pythia) -> None:
    made = ROOT.TPythia8.Instance()
    assert ROOT.TPythia8.Instance() is made
    assert made.Initialize(2212, -2212, 14000.0)
    made.Initialize(2212, 11, 7000, 27.5)
    modes = [word[1:] for word in made.Pythia8().asked if word[0] in ("mode", "parm")]
    assert modes[2:4] == [("Beams:frameType", 1), ("Beams:eCM", 14000.0)]
    assert modes[6:] == [("Beams:frameType", 2), ("Beams:eA", 7000.0), ("Beams:eB", 27.5)]
    assert ROOT.TDatabasePDG.Instance().GetParticle(9902210).GetName() == "p_diffr+"


def test_everything_else_is_asked_of_pythia_itself(pythia, capsys) -> None:
    made = ROOT.TPythia8()
    made.ReadString("HardQCD:all = on")
    made.ReadConfigFile("some.cmnd")
    for name in ("ListAll", "ListChanged", "PlistAll", "PlistChanged", "PrintStatistics"):
        getattr(made, name)()
    made.Plist(211)
    made.EventListing()
    assert made.Pythia8().asked[1:] == [
        ("readString", "HardQCD:all = on"), ("readFile", "some.cmnd"), ("listAll",),
        ("listChanged",), ("listAll",), ("listChanged",), ("stat",), ("list", 211),
    ]  # fmt: skip
    assert capsys.readouterr().out == "the event\n"


def test_a_generator_of_ones_own_starts_with_no_particles() -> None:
    made = ROOT.TGenerator("mine", "My generator")
    made.GenerateEvent()
    made.SetParameter("PARU", 1.0)
    made.SetPtCut(0.5)
    made.ShowNeutrons(False)
    assert (made.GetParameter("PARU"), made.GetPtCut(), made.fShowNeutrons) == (0, 0.5, False)
    assert made.ImportParticles(ROOT.TClonesArray("TParticle", 5), "All") == 0
    assert made.GetPrimaries() is made.GetListOfParticles()
    assert made.GetNumberOfParticles() == 0 and made.GetParticle(0) is None


def test_a_seed_gives_the_events_it_gives_root(capfd) -> None:
    library = pytest.importorskip("pythia8mc")
    made = ROOT.TPythia8(False)
    if library.Pythia("", False).settings.parm("Pythia:versionNumber") != 8.312:
        pytest.skip("another Pythia's events are others")
    for setting in ("HardQCD:all = on", "Random:setSeed = on", "Random:seed = 42",
                    "Print:quiet = on"):  # fmt: skip
        made.ReadString(setting)
    assert made.Initialize(2212, 2212, 14000.0)
    particles = ROOT.TClonesArray("TParticle", 1000)
    sizes = []
    for _event in range(5):
        made.GenerateEvent()
        sizes.append((made.ImportParticles(particles, "All"), made.ImportParticles(particles)))
    assert sizes == [(201, 100), (162, 84), (284, 165), (161, 94), (243, 118)]
    made.ImportParticles(particles, "All")
    last = particles.At(242)
    assert (last.GetPdgCode(), last.GetFirstMother()) == (22, 219)
    # the generator's own arithmetic, rounded by another machine's C library
    assert last.Energy() == pytest.approx(2.6885718388272619, rel=1e-9)
    print("after", end="")
    made.Plist(22)
    assert capfd.readouterr().out.startswith("after")
