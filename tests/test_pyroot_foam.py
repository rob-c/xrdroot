"""``TFoam`` under ROOT's names: ROOT's cells, events and reports, references and all.

``tests/data/foam-report-6.40.txt`` is what ROOT 6.40.04 printed for
``tests/data/foam_report.C``, a macro that builds, samples and finalizes a foam the way
``foam_kanwa.C`` and ``foam_demo.C`` do. Its density is a product of coordinates, so nothing
in it depends on a machine's ``libm`` and the text is the same everywhere.
"""

from __future__ import annotations

import ctypes
import importlib
from pathlib import Path

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.cppstd.streams import cout
from xrdroot.pycint.execute import run
from xrdroot.streamers import read_infos

DATA = Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def _the_stream_as_it_was():
    """``cout``'s precision is the process's; a banner's eight digits must not outlive a test."""
    before = cout.precision()
    yield
    cout.precision(before)


class Slope(ROOT.TFoamIntegrand):
    """The macro's density, as a ``TFoamIntegrand``: ``x*x*y`` over the unit square."""

    def Density(self, ndim, x):
        return x[0] * x[0] * x[1]


def _foam(chat=0, random=None):
    foam = ROOT.TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(200)
    foam.SetChat(chat)
    foam.SetRho(Slope())
    foam.SetPseRan(random if random is not None else ROOT.TRandom3(4357))
    return foam


def _events(foam, count):
    made = []
    vector = np.zeros(2)
    for _ in range(count):
        foam.MakeEvent()
        foam.GetMCvect(vector)
        made.append((float(vector[0]), float(vector[1]), foam.GetMCwt()))
    return made


def test_a_macro_s_foam_prints_what_root_prints(capsys):
    """Banners, events at the banner's eight digits, references filled: the whole of it."""
    run(DATA / "foam_report.C", use_cache=False)
    assert capsys.readouterr().out == (DATA / "foam-report-6.40.txt").read_text()


def test_the_banners_leave_cout_at_eight_digits_and_a_quiet_foam_leaves_it_alone(capsys):
    """``std::setprecision(8)`` in ROOT's banner macros is a setting of the stream: it stays."""
    cout.precision(6)
    quiet = _foam(chat=0)
    quiet.Initialize()
    quiet.MakeEvent()
    quiet.Finalize()
    assert cout.precision() == 6
    chatty = _foam(chat=1)
    chatty.Initialize()
    assert cout.precision() == 8
    cout.precision(6)
    chatty.MakeEvent()
    chatty.Finalize()
    assert cout.precision() == 8
    assert "TFoam::Finalize" in capsys.readouterr().out


def test_references_are_filled_and_the_same_numbers_handed_back(capsys):
    """``GetIntegMC(MCresult, MCerror)`` and its kin write where they are told."""
    foam = _foam()
    foam.Initialize()
    _events(foam, 2000)
    cells = [ctypes.c_double() for _ in range(9)]
    assert foam.Finalize(cells[0], cells[1]) == (cells[0].value, cells[1].value)
    assert foam.GetIntegMC(cells[2], cells[3]) == (cells[2].value, cells[3].value)
    assert foam.GetIntNorm() == (cells[0].value, cells[1].value)
    weights = foam.GetWtParams(0.0005, cells[4], cells[5], cells[6])
    assert weights == tuple(cell.value for cell in cells[4:7])
    assert foam.GetMCwt(cells[7]) == cells[7].value == 1.0
    assert foam.GetPrimary(cells[8]) == cells[8].value
    # ROOT 6.40.04's own, to seventeen digits: the last line of foam-report-6.40.txt
    assert (cells[2].value, cells[3].value) == (0.16719742825074474, 0.00057736409574372959)
    assert weights == (0.80958170030303078, 0.97499999999999998, 0.14540003051284717)
    capsys.readouterr()


def test_weight_parameters_asked_without_eps_are_the_engine_s_own_summary(capsys):
    foam = _foam()
    foam.Initialize()
    _events(foam, 100)
    count, mean, largest, spread = foam.GetWtParams()
    assert count >= 100.0 and 0.0 < mean <= largest and spread >= 0.0
    assert capsys.readouterr().out == ""


def test_a_generator_with_only_root_s_names_gives_the_events_its_numbers_give():
    """A script's own ``TRandom`` has no engine beneath it: ``Rndm`` is asked, number by number."""

    class Mine:
        def __init__(self):
            self.inner = ROOT.TRandom3(4357)
            self.asked = 0

        def Rndm(self):
            self.asked += 1
            return self.inner.Rndm()

    mine = Mine()
    by_names, by_engine = _foam(random=mine), _foam()
    by_names.Initialize()
    by_engine.Initialize()
    assert _events(by_names, 20) == _events(by_engine, 20)
    assert mine.asked > 0


def test_initialize_takes_a_generator_and_an_integrand_as_root_s_older_form_does():
    """``Initialize(PseRan, rho)`` builds the foam ``SetPseRan`` and ``SetRho`` would have."""
    older = ROOT.TFoam("FoamX")
    older.SetkDim(2)
    older.SetnCells(200)
    older.SetChat(0)
    older.Initialize(ROOT.TRandom3(4357), Slope())
    newer = _foam()
    newer.Initialize()
    assert _events(older, 20) == _events(newer, 20)


def test_a_foam_keeps_the_integrand_it_was_made_with():
    """``TFoam(integrand)`` already has one, so ``Initialize(random)`` need not name it."""
    foam = ROOT.TFoam(Slope())
    foam.SetkDim(2)
    foam.SetChat(0)
    foam.Initialize(ROOT.TRandom3(5))
    foam.MakeEvent()
    assert foam.GetMCwt() == 1.0  # rejection is on by default: events of weight one


def test_events_lie_in_the_unit_hypercube_and_the_build_s_calls_are_counted():
    """ROOT's foam is over ``[0, 1]`` in each dimension; the integrand maps it elsewhere."""
    foam = _foam()
    foam.Initialize()
    built = foam.GetnCalls()
    # 199 cells explored with 200 samples each, as the banner's nCalls reports for this foam
    assert built == 39800
    assert all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y, _ in _events(foam, 200))
    assert foam.GetnCalls() > built


def test_a_foam_hands_back_what_it_was_given_and_makes_an_event_in_one_call():
    """``GetPseRan`` and ``GetRho`` are the script's own objects; ``MCgenerate`` is ROOT's
    ``MakeEvent``, ``GetMCvect`` and ``GetMCwt`` together."""
    random, rho = ROOT.TRandom3(4357), Slope()
    foam = ROOT.TFoam("FoamX")
    assert (foam.GetPseRan(), foam.GetRho()) == (None, None)
    foam.SetkDim(2)
    foam.SetnCells(200)
    foam.SetChat(0)
    foam.Initialize(random, rho)
    foam.LinkCells()
    assert (foam.GetPseRan(), foam.GetRho(), foam.GetTotDim()) == (random, rho, 2)
    apart = _foam()
    assert apart.GetPseRan() is not None
    apart.Initialize()
    vector = np.zeros(2)
    assert foam.MCgenerate(vector) == 1.0
    assert [(float(vector[0]), float(vector[1]), 1.0)] == _events(apart, 1)


def test_a_foam_refuses_to_build_without_a_generator_or_a_density():
    foam = ROOT.TFoam("FoamX")
    foam.SetkDim(1)
    with pytest.raises(ValueError, match="needs a random generator"):
        foam.Initialize()
    foam.SetPseRan(ROOT.TRandom3(2))
    with pytest.raises(ValueError, match="needs a TFoamIntegrand"):
        foam.Initialize()
    with pytest.raises(ValueError, match="call Initialize"):
        foam.GetWtParams()


def test_a_foam_answers_the_object_questions_a_directory_asks():
    """``TFoam`` is a ``TObject`` and no ``TNamed``: ROOT 6.40.04 answers ``GetName()`` with
    the class and ``GetTitle()`` with the class's title, and keeps ``FoamX`` in ``fName``."""
    foam = ROOT.TFoam("FoamX")
    assert foam.ClassName() == "TFoam"
    assert foam.GetName() == "TFoam"
    assert foam.GetTitle() == "General purpose self-adapting Monte Carlo event generator"
    assert foam.GetVersion() == "1.02M"
    assert foam.members["fName"] == "FoamX"


def test_a_foam_s_members_are_its_settings_until_it_is_built():
    """``Initialize`` is what allocates a foam's arrays and counts its random numbers: before
    it ROOT's ``fRNmax`` is nought, ``fLastCe`` is -1 and there is no array to speak of."""
    before = _foam(chat=0).members
    assert (before["fName"], before["fVersion"]) == ("FoamX", "1.02M")
    assert before["fDate"] == "  Release date:  2005.04.10"
    assert (before["fDim"], before["fNCells"], before["fRNmax"]) == (2, 200, 0)
    assert (before["fOptDrive"], before["fOptRej"], before["fChat"]) == (2, 1, 0)
    assert (before["fNBin"], before["fNSampl"], before["fEvPerBin"]) == (8, 200, 25)
    assert (before["fMaxWtRej"], before["fWtMax"], before["fWtMin"]) == (1.1, -1.0e150, 1.0e150)
    assert before["fLastCe"] == -1
    assert not {"fNoAct", "fCells", "fMCvect", "fRvec", "fAlpha", "fPrimAcu"} & set(before)


def test_a_built_foam_s_members_are_what_initialize_and_its_events_made_of_it():
    foam = _foam(chat=0)
    foam.Initialize()
    built = foam.members
    # cells are made in pairs from the root: 199 of the 200 asked for, 100 of them active
    assert (built["fNoAct"], built["fLastCe"], built["fNCalls"]) == (100, 198, 39800)
    # the last numbers drawn stay where ``MakeAlpha`` put them, one slot of ``fRvec`` unused
    assert (built["fRNmax"], built["fRvec"]) == (3, [*built["fAlpha"], 0.0])
    assert (len(built["fCells"]), len(built["fPrimAcu"])) == (200, 100)
    assert built["fPrimAcu"][-1] == pytest.approx(1.0)
    assert built["fPrime"] == foam.GetPrimary()
    # ``Initialize`` ends by giving both the root cell's estimate, as ROOT's does
    assert built["fMCresult"] == built["fMCerror"] == pytest.approx(0.16662285, rel=1e-7)
    assert (built["fSumWt"], built["fNevGen"], built["fWtMax"]) == (0.0, 0.0, -1.0e150)
    foam.MakeEvent()
    assert foam.members["fNevGen"] >= 1.0
    assert foam.members["fMCwt"] == 1.0


def _find(held, key):
    """``key`` wherever the record keeps it: a member, or a member of a base."""
    if key in held:
        return held[key]
    for value in held.values():
        if isinstance(value, dict):
            found = _find(value, key)
            if found is not None:
                return found
    return None


@pytest.fixture
def written(tmp_path):
    """A built foam, and what a file it wrote itself into twice holds under ``FoamX``."""
    path = tmp_path / "foam-write.root"
    opened = ROOT.TFile(str(path), "RECREATE")
    foam = _foam()
    foam.Initialize()
    wrote = (foam.Write("FoamX"), foam.Write())
    opened.Close()
    with xrdroot.open_root(str(path)) as handle:
        return foam, wrote, handle.classnames(), handle["FoamX"]


def test_a_foam_writes_itself_through_the_current_directory(written):
    """``FoamX->Write("FoamX")`` puts the foam in whatever file is open, as ROOT's does, and
    ``Write()`` under the name a ``TObject`` answers to: its class. Its cells' references are
    of this process, which the file then has a record of, as ROOT's ``foam-6.40.root`` has."""
    foam, wrote, classnames, read = written
    assert wrote == (1, 1)
    assert classnames == {"FoamX": "TFoam", "TFoam": "TFoam", "ProcessID0": "TProcessID"}
    assert (_find(read, "fName"), _find(read, "fVersion")) == ("FoamX", "1.02M")
    assert (_find(read, "fNoAct"), _find(read, "fNCalls")) == (100, 39800)
    assert _find(read, "fPrime") == foam.GetPrimary()


def test_a_written_foam_s_arrays_are_read_back_as_long_as_their_counters_say(written):
    foam, _wrote, _classnames, read = written
    held = foam.members
    # the two arrays ``fNoAct`` counts: which cells are active, and their cumulative shares
    assert len(held["fCellsAct"]) == 100
    assert list(_find(read, "fCellsAct")) == held["fCellsAct"]
    assert list(_find(read, "fPrimAcu")) == held["fPrimAcu"]
    assert (list(_find(read, "fMCvect")), list(_find(read, "fRvec"))) == ([0.0] * 2, held["fRvec"])
    # two hundred slots for cells, the last of them one ROOT made and nothing used
    cells = _find(read, "fCells")
    assert [cell["fSerial"] for cell in cells] == list(range(200))
    assert (cells[199]["fStatus"], cells[199]["fVolume"], cells[199]["fParentIdx"]) == (1, 0.0, -1)


def _payload(path, name):
    """The bytes of one object as the file holds them, past its key."""
    with xrdroot.open_root(str(path)) as handle:
        return handle.key(name).payload(handle._source)


#: The record ROOT 6.40.04 writes an empty ``fCellsAct`` in: six bytes follow, at version 10.
ROOTS_EMPTY_VECTOR = bytes.fromhex("40000006000a00000000")


def test_a_foam_never_built_is_written_as_root_writes_it_to_the_byte(tmp_path):
    """``foam-unbuilt-6.40.root`` is ROOT 6.40.04's ``TFoam("FoamX")`` with ``SetkDim(2)``,
    ``SetnCells(50)`` and ``SetChat(0)``, written before ``Initialize``: no array is there yet,
    so each is the one byte that says so and the loop over the cells a record of nothing.

    One byte is not ROOT 6.40's. The record round an STL member carries ``TStreamerInfo``'s
    class version, which is 10 there; the writer gives the 9 of the ROOT that wrote the
    donors its functions and graphs are held to, byte for byte, in their own tests.
    """
    path = tmp_path / "foam-unbuilt.root"
    opened = ROOT.TFile(str(path), "RECREATE")
    foam = ROOT.TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(50)
    foam.SetChat(0)
    assert foam.Write("FoamX") == 1
    opened.Close()
    theirs = _payload(DATA / "foam-unbuilt-6.40.root", "FoamX")
    assert theirs.count(ROOTS_EMPTY_VECTOR) == 1
    as_written_here = ROOTS_EMPTY_VECTOR.replace(b"\x00\x0a", b"\x00\x09", 1)
    assert _payload(path, "FoamX") == theirs.replace(ROOTS_EMPTY_VECTOR, as_written_here)


def test_a_foam_is_put_into_a_file_made_here_as_any_object_is(tmp_path):
    path = tmp_path / "foam-roundtrip.root"
    with xrdroot.create(str(path)) as handle:
        foam = ROOT.TFoam("FoamX")
        foam.SetkDim(2)
        foam.SetnCells(50)
        handle["FoamX"] = foam
    with xrdroot.open_root(str(path)) as handle:
        read = handle["FoamX"]
    assert (read["fNCells"], read["fDim"], read["fLastCe"], read["fCells"]) == (50, 2, -1, [])


def test_root_s_own_foam_that_was_never_built_is_read_with_no_cells():
    with xrdroot.open_root(str(DATA / "foam-unbuilt-6.40.root")) as handle:
        never = handle["FoamX"]
    assert (never["fDim"], never["fNCells"], never["fRNmax"], never["fLastCe"]) == (2, 50, 0, -1)
    assert (never["fCells"], never["fMCMonit"], len(never["fMCvect"])) == ([], None, 0)


@pytest.fixture
def roots():
    """``foam-6.40.root``: a foam of six cells ROOT 6.40.04 built, sampled and wrote."""
    with xrdroot.open_root(str(DATA / "foam-6.40.root")) as handle:
        return handle.classnames(), handle["FoamX"]


def test_root_s_own_built_foam_is_read_with_its_cells(roots):
    """The cells are in the loop ``fNCells`` counts, each naming its parent and daughters."""
    classnames, built = roots
    cells = built["fCells"]
    root, split = cells[0], cells[2]
    assert classnames == {"FoamX": "TFoam", "ProcessID0": "TProcessID"}
    assert [(cell["fSerial"], cell["fStatus"]) for cell in cells] == [
        (0, 0), (1, 1), (2, 0), (3, 1), (4, 1), (5, 1)
    ]  # fmt: skip
    assert (root["fDaught0Idx"], root["fDaught1Idx"], root["fXdiv"]) == (1, 2, 0.625)
    assert (split["fParentIdx"], split["fDaught0Idx"], split["fDaught1Idx"]) == (0, 3, 4)
    assert (built["fNoAct"], built["fLastCe"], list(built["fCellsAct"])) == (3, 4, [1, 3, 4])
    assert list(built["fPrimAcu"])[:2] == [0.4389610891766323, 0.6622514917961427]


def test_root_s_own_built_foam_is_read_with_the_objects_its_pointers_lead_to(roots):
    _classnames, built = roots
    monitor = built["fMCMonit"]
    assert (built["fNCalls"], built["fNEffev"], built["fNevGen"]) == (114, 51, 14.0)
    assert (monitor["fNent"], monitor["fnBin"], monitor["fwmax"]) == (14.0, 1000, 5.0)
    assert (monitor["fWtHst1"].name, monitor["fWtHst1"].entries) == ("TFoamMaxwt_hst_Wt1", 14.0)
    assert (len(built["fHistEdg"]), list(built["fAlpha"])) == (2, list(built["fRvec"])[:2])


# -- written as ROOT writes one, and read back to go on --------------------------------------


def _cubic(ndim, x):
    """``foam_donor.C``'s density, its square stored before it is multiplied, as it is there."""
    square = x[0] * x[0]
    return square * x[1]


def _donor(events=5):
    """The foam ``foam_donor.C`` has ROOT build, sample and write into ``foam-6.40.root``."""
    foam = ROOT.TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(6)
    foam.SetnSampl(20)
    foam.SetChat(0)
    foam.SetRhoInt(_cubic)
    foam.SetPseRan(ROOT.TRandom3(4357))
    foam.Initialize()
    for _ in range(events):
        foam.MakeEvent()
    return foam


def _numbers(value, path=""):
    """Every number and string of a record, however deep, each with the way to it."""
    value = getattr(value, "members", value)
    if isinstance(value, dict):
        for key, held in value.items():
            yield from _numbers(held, f"{path}.{key}")
    elif isinstance(value, (list, tuple, np.ndarray)):
        for at, held in enumerate(value):
            yield from _numbers(held, f"{path}[{at}]")
    else:
        yield path, value


def _written_foam(foam, path):
    opened = ROOT.TFile(str(path), "RECREATE")
    foam.Write("FoamX")
    listed = [(key.GetName(), key.GetClassName()) for key in opened.GetListOfKeys()]
    opened.Close()
    return listed


@pytest.fixture
def arm64(monkeypatch, fused):
    """Every multiply-add of the foam, its histograms and its generator fused, as in the ROOT that
    wrote ``foam-6.40.root``: each engine decides for itself, by the machine it runs on."""
    for engine in ("pyfoam", "pymaths", "pyrandom"):
        monkeypatch.setattr(importlib.import_module(f"{engine}.contraction"), "CONTRACTS", True)


def test_a_written_foam_holds_every_number_of_root_s_to_the_bit(tmp_path, roots, arm64):
    """Cells, monitor, histograms, generator: three and a half thousand values, of a ROOT that
    was built for an arm64 Mac."""
    _written_foam(_donor(), tmp_path / "ours.root")
    with xrdroot.open_root(str(tmp_path / "ours.root")) as handle:
        ours = dict(_numbers(handle["FoamX"]))
    theirs = dict(_numbers(roots[1]))
    assert len(theirs) > 3500
    assert ours == theirs


def test_the_process_a_foam_s_cells_are_of_is_listed_behind_the_foam(tmp_path):
    """ROOT makes the foam's key and then streams the foam, which is when the file turns out to
    need a ``ProcessID0``: so says ``foam_demo.C``'s ``RootFile.ls()``."""
    listed = _written_foam(_donor(0), tmp_path / "ours.root")
    assert listed == [("FoamX", "TFoam"), ("ProcessID0", "TProcessID")]
    again = ROOT.TFile(str(tmp_path / "ours.root"))
    assert [(key.GetName(), key.GetClassName()) for key in again.GetListOfKeys()] == listed
    # and the file says how it is laid out, as ROOT's does, for a reader to have all of it
    with xrdroot.open_root(str(tmp_path / "ours.root")) as ours:
        assert "TProcessID" in dict(read_infos(ours._source))
        assert ours["ProcessID0"]["TNamed"]["fBits"] == 0


def _next_events(foam, count=3):
    foam.SetRhoInt(_cubic)
    drawn = []
    for _ in range(count):
        point = np.zeros(2)
        foam.MakeEvent()
        foam.GetMCvect(point)
        drawn.append((*point.tolist(), foam.GetMCwt()))
    return drawn


#: What ROOT 6.40.04 makes next of ``foam-6.40.root``, read back with ``Get`` and given its
#: density: three times ``MakeEvent``, printed with ``%.17g``.
NEXT = [
    (0.24234830518253148, 0.70786008148570545, 1.0),
    (0.73670072131790221, 0.62498288680217229, 1.3065508711133953),
    (0.73907738924026489, 0.2351101374370046, 1.0),
]


def test_root_s_own_foam_goes_on_from_where_root_left_it():
    """``foam_demopers.C``: read, checked, told its density, and sampled again."""
    foam = ROOT.TFile(str(DATA / "foam-6.40.root")).Get("FoamX")
    assert isinstance(foam, ROOT.TFoam)
    assert (foam.CheckAll(1), foam.GetnCalls()) == (0, 114)
    assert foam.GetPseRan().ClassName() == "TRandom3"
    assert _next_events(foam) == NEXT
    assert foam.members["fNevGen"] == foam.members["fMCMonit"].members["fNent"] == 29.0


def test_a_foam_of_our_own_goes_on_the_same_and_is_written_again_unchanged(tmp_path):
    first, second = tmp_path / "first.root", tmp_path / "second.root"
    _written_foam(_donor(), first)
    foam = ROOT.TFile(str(first)).Get("FoamX")
    _written_foam(foam, second)
    with xrdroot.open_root(str(first)) as one, xrdroot.open_root(str(second)) as two:
        assert dict(_numbers(one["FoamX"])) == dict(_numbers(two["FoamX"]))
    assert _next_events(foam) == NEXT


def test_a_foam_read_back_has_no_density_until_it_is_given_one(capsys):
    foam = ROOT.TFile(str(DATA / "foam-6.40.root")).Get("FoamX")
    with pytest.raises(ValueError, match="has no density"):
        foam.MakeEvent()
    foam.SetRho(None)
    assert capsys.readouterr().err == "Error in <TFoam::SetRho>: Bad function \n\n"
    assert foam.GetRho() is None


def test_a_foam_never_built_is_read_back_ready_to_be():
    foam = ROOT.TFile(str(DATA / "foam-unbuilt-6.40.root")).Get("FoamX")
    assert (foam.GetTotDim(), foam.GetPseRan(), foam.members["fLastCe"]) == (2, None, -1)
    foam.Initialize(ROOT.TRandom3(1), Slope())
    assert foam.members["fLastCe"] == 48


def test_a_generator_with_no_record_here_is_left_out_of_a_written_foam():
    """Only a ``TRandom3``'s state has a layout to be written by; ROOT would write any other."""
    foam = _foam(chat=0)
    foam.SetPseRan(ROOT.TRandom1(3))
    assert foam.members["fPseRan"] is None
