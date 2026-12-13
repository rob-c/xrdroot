"""``TParticle``, ``TParticlePDG``, ``TDatabasePDG`` and ``TGenPhaseSpace``, by ROOT's numbers.

The table's values are ROOT's own: what ``GetParticle(211).Mass()`` answers here is what it
answers there, and the file ``tests/data/particle-tree-6.40.root`` - which ROOT 6.40.04 wrote
with the macro beside it - reads back particle for particle. The phase space is GENBOD, so
the draws are ``gRandom``'s and the weights are ROOT's too: the numbers below are the 6.40
oracle's for seed 4357, and the tolerances are the last bits of ``pow`` and ``atan2``, which
differ between one C library and another.

Every number here that is not a formula was printed by ``~/.local/root-oracle/bin/root``,
ROOT 6.40.04, running the same momenta and the same seed through its own classes, so a
difference is a difference from ROOT and not from this file.
"""

from __future__ import annotations

import math
import pathlib

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.particles import (
    TDatabasePDG,
    TGenPhaseSpace,
    TParticle,
)
from xrdroot.pyroot.particles import database as table_module
from xrdroot.pyroot.particles.particle import _from_members

DATA = pathlib.Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def _the_one_table() -> None:
    """The first table made is the one ``Instance()`` answers with from then on, as in ROOT:
    made here, it is never one that a test fills with particles of its own."""
    TDatabasePDG.Instance()


#: The four-momentum the PhaseSpace tutorial's beam and target make, and its three masses.
#: In ROOT 6.40 that tutorial is ``legacy/PhaseSpace.C``, where it was ``math/PhaseSpace.C``.
TARGET = (0.0, 0.0, 0.0, 0.938)
BEAM = (0.0, 0.0, 0.65, 0.65)
MASSES = (0.938, 0.139, 0.139)

#: What ROOT 6.40.04's ``TGenPhaseSpace`` gives for that decay at seed 4357: the first three
#: weights, and the first event's three products as ``(px, py, pz, e)``.
ROOT_WEIGHTS = (0.012949615576905424, 0.42001776694347087, 0.3552136514227701)
ROOT_FIRST = (
    (0.22680685247122614, -0.15562368371481655, 0.5527616656307248, 1.122964620213712),
    (-0.22700684155783094, 0.15910125801207456, 0.032961924955831376, 0.3118538197808081),
    (0.0001999890866047982, -0.003477574297258028, 0.06427640941344377, 0.15318156000547964),
)

#: ROOT 6.40.04's ``GetParticle(211)`` as ``Print`` prints it, line for line.
ROOT_PION_PRINT = (
    "pi+                      211\tMass:   0.1396 Width (GeV): Stable\tCharge:   3.0\n"
    " Channel Code BranchingRatio Nd   ...................Daughters.................... \n"
    "      0     0  9.99877e-01     2               mu+(     -13)           nu_mu(      14)\n"
    "      1     0  1.23000e-04     2                e+(     -11)            nu_e(      12)\n"
)


def _beam_and_target() -> ROOT.TLorentzVector:
    """The four-momentum the tutorial decays, as its two legs added."""
    return ROOT.TLorentzVector(*BEAM) + ROOT.TLorentzVector(*TARGET)


def _flat(events: list[list[tuple[float, ...]]]) -> list[float]:
    """Every number of every product of every event, in one row to compare with ``approx``."""
    return [word for event in events for four in event for word in four]


# -- the table --------------------------------------------------------------


def test_the_pion_s_mass_charge_and_width_are_root_s():
    pion = TDatabasePDG.Instance().GetParticle(211)
    assert (pion.GetName(), pion.PdgCode()) == ("pi+", 211)
    assert pion.GetTitle() == "pi+"
    assert pion.Mass() == 0.1395704
    assert pion.Width() == 2.5284e-17
    assert pion.Charge() == 3.0
    assert pion.Stable() == 1 and pion.IsStable()
    assert pion.ParticleClass() == "Meson"


def test_a_particle_is_found_by_its_name_as_well_as_by_its_code():
    database = TDatabasePDG.Instance()
    by_name, by_code = database.GetParticle("pi+"), database.GetParticle(211)
    assert by_name is by_code
    assert database.GetParticle("pi-").PdgCode() == -211


def test_a_code_no_particle_has_is_no_particle_at_all():
    database = TDatabasePDG.Instance()
    assert database.GetParticle(999999) is None
    assert database.GetParticle("no such particle") is None


def test_every_row_of_root_s_table_is_read():
    database = TDatabasePDG.Instance()
    codes = {particle.PdgCode() for particle in database.ParticleList()}
    assert len(codes) == len(database.ParticleList()) == 523
    assert {211, -211, 11, 22, 2212, 2112, 321, 111, 0} <= codes


def test_a_lifetime_is_the_width_s_own_as_tparticlepdg_makes_it():
    muon = TDatabasePDG.Instance().GetParticle(13)
    assert muon.Lifetime() == pytest.approx(6.58211889e-25 / 2.995984e-19)
    assert TDatabasePDG.Instance().GetParticle(11).Lifetime() == 0.0  # a width of nought


def test_the_quantum_numbers_root_does_not_keep_are_nought():
    # ROOT's own parser drops the spin, the isospin and the flavour of a row, so a script
    # that asks a pion for them gets nought there and nought here.
    pion = TDatabasePDG.Instance().GetParticle(211)
    assert (pion.Spin(), pion.Isospin(), pion.I3(), pion.Parity()) == (0.0, 0.0, 0.0, 0)
    assert (pion.Strangeness(), pion.Charm(), pion.Beauty(), pion.Top()) == (0, 0, 0, 0)
    assert (pion.X(), pion.Y(), pion.TrackingCode()) == (0, 0, -1)


def test_an_antiparticle_is_its_particle_s_charge_conjugate_record():
    database = TDatabasePDG.Instance()
    pion, antipion = database.GetParticle(211), database.GetParticle(-211)
    assert antipion.AntiParticle() is pion and pion.AntiParticle() is antipion
    assert antipion.Charge() == -pion.Charge()
    assert antipion.Mass() == pion.Mass() and antipion.Width() == pion.Width()
    assert database.GetParticle(-24).Stable() == 0  # ROOT-6889: the W- is not stable


def test_a_particle_with_no_antiparticle_points_at_nothing():
    # ROOT's ``anti`` column is 0 for a photon, and its record's fAntiParticle is null;
    # one of a particle that has an antiparticle starts out pointing at itself.
    database = TDatabasePDG.Instance()
    assert database.GetParticle(22).AntiParticle() is None
    alone = ROOT.TParticlePDG("alone", "alone", 1.0, True, 0.0, 0.0, "Meson", 9000012, 1, 0)
    assert alone.AntiParticle() is alone
    assert TParticle().fParticlePDG is None


def test_the_decay_channels_are_the_table_s_and_the_antiparticle_s_are_conjugated():
    pion = TDatabasePDG.Instance().GetParticle(211)
    assert pion.NDecayChannels() == 2
    leptonic = pion.DecayChannel(0)
    assert (leptonic.Number(), leptonic.MatrixElementCode(), leptonic.NDaughters()) == (0, 0, 2)
    assert leptonic.BranchingRatio() == 0.999877
    assert [leptonic.DaughterPdgCode(i) for i in range(2)] == [-13, 14]
    antipion = TDatabasePDG.Instance().GetParticle(-211)
    assert antipion.DecayChannel(0).BranchingRatio() == 0.999877
    assert [antipion.DecayChannel(0).DaughterPdgCode(i) for i in range(2)] == [13, -14]
    assert antipion.DecayChannel(1).MatrixElementCode() == 0
    assert TDatabasePDG.Instance().GetParticle(113).NDecayChannels() == 5


def test_a_particle_with_no_channels_has_none_to_ask_for():
    proton = TDatabasePDG.Instance().GetParticle(2212)
    assert proton.NDecayChannels() == 0 and proton.DecayList() is None
    assert proton.DecayChannel(0) is None


def test_a_particle_of_our_own_is_added_to_the_table():
    database = TDatabasePDG.Instance()
    made = database.AddParticle("x_1", "a particle of our own", 1.5, True, 0.0, 2.0,
                                "Meson", 9000001)  # fmt: skip
    assert made is not None and database.GetParticle(9000001) is made
    assert database.GetParticle("x_1") is made and made.Mass() == 1.5
    made.AddDecayChannel(102, 0.5, [211, -211])
    assert made.NDecayChannels() == 1


def test_adding_a_code_twice_is_root_s_warning_and_a_null_pointer(capsys):
    database = TDatabasePDG.Instance()
    assert database.AddParticle("pi+", "pi+", 1.0, True, 0.0, 1.0, "Meson", 211) is None
    assert "Warning in <TDatabasePDG::AddParticle>: Particle with PDGcode=211 already defined" in (
        capsys.readouterr().err
    )


def test_an_antiparticle_added_for_a_particle_the_table_does_not_have_is_refused(capsys):
    database = TDatabasePDG.Instance()
    assert database.AddAntiParticle("y_1", -9000002) is None
    assert "Warning in <TDatabasePDG::AddAntiParticle>: Particle with pdg code 9000002" in (
        capsys.readouterr().err
    )


def test_an_antiparticle_added_twice_is_root_s_warning(capsys):
    # A table of its own, so the codes this one adds are not the singleton's.
    database = TDatabasePDG()
    assert database.AddParticle("w_1", "w_1", 2.0, True, 0.0, 1.0, "Baryon", 9000021) is not None
    assert database.AddAntiParticle("w_1_bar", -9000021) is not None
    assert database.AddAntiParticle("w_1_bar", -9000021) is None
    assert "Warning in <TDatabasePDG::AddAntiParticle>: Can't redefine parameters" in (
        capsys.readouterr().err
    )


def test_an_added_antiparticle_takes_its_particle_s_mass_and_the_opposite_charge():
    database = TDatabasePDG.Instance()
    made = TDatabasePDG()  # a table of its own, so nothing of the singleton's is touched
    assert made.Instance() is database  # the first one made stays the one
    own = made.AddParticle("z_1", "z_1", 2.0, True, 0.0, 1.0, "Baryon", 9000003)
    assert own is not None
    anti = made.AddAntiParticle("z_1_bar", -9000003)
    assert anti is not None and anti.Mass() == 2.0 and anti.Charge() == -1.0


def test_the_whole_table_prints_in_root_s_words(capsys):
    TDatabasePDG.Instance().GetParticle(211).Print()
    assert capsys.readouterr().out == ROOT_PION_PRINT


def test_a_particle_printed_from_the_table_is_root_s_own_line(capsys):
    table = TDatabasePDG()
    table.fParticleList = [
        ROOT.TParticlePDG("a", "a", 1.25, False, 2.0e-3, -1.0, "Meson", 9000010, 0, 0)
    ]
    table.GetParticle(9000010)  # the particle is in the list but not yet in the maps
    table._by_code[9000010] = table.fParticleList[0]
    table._by_name["a"] = table.fParticleList[0]
    table.fParticleList[0].AddDecayChannel(102, 0.5, [211, -211])
    table.Print()
    assert capsys.readouterr().out == (
        "a                     9000010\tMass:   1.2500 Width (GeV): 2.0000e-03\tCharge:  -1.0\n"
        " Channel Code BranchingRatio Nd   ...................Daughters.................... \n"
        "      0   102  5.00000e-01     2               pi+(     211)             pi-(    -211)\n"
    )


def test_a_stable_particle_prints_a_stable_width(capsys):
    ROOT.TParticlePDG("a", "a", 1.25, True, 0.0, 1.0, "Meson", 9000011, 0, 0).Print()
    assert "Width (GeV): Stable" in capsys.readouterr().out


def test_a_decay_channel_prints_as_a_root_object_prints(capsys):
    # ROOT's TDecayChannel has no Print of its own: the one TObject gives prints the line
    # of an object, and the channel's fields are read with Number() and the rest.
    channel = ROOT.TDecayChannel(3, 102, 0.25, [211, -211])
    channel.Print()
    assert capsys.readouterr().out == (
        "OBJ: TDecayChannel\tTDecayChannel\tBasic ROOT object\n"
    )
    assert (channel.Number(), channel.MatrixElementCode()) == (3, 102)
    assert channel.BranchingRatio() == 0.25 and channel.NDaughters() == 2


def test_a_channel_whose_daughter_the_table_has_not_got_prints_its_code(capsys):
    # ROOT dereferences the null pointer its table answers and dies; the line here names
    # the code by the XXX a particle of an unknown code answers with.
    parent = ROOT.TParticlePDG("b", "b", 1.0, True, 0.0, 0.0, "Meson", 9000013, 0, 0)
    parent.AddDecayChannel(102, 0.5, [9000777])
    parent.PrintDecayChannel(parent.DecayChannel(0), "data")
    assert "XXX( 9000777)" in capsys.readouterr().out


def test_an_antiparticle_whose_particle_the_table_never_wrote_keeps_nothing():
    # ROOT's ``if (!ap) continue``: an antiparticle row for a code whose particle is not
    # there is conjured with nothing to conjugate, and its channel list stays empty.
    table = TDatabasePDG()
    table.fParticleList = [
        ROOT.TParticlePDG("ghost_bar", "ghost_bar", 1.0, True, 0.0, -1.0, "Meson",
                          -9000091, 1, 0)
    ]  # fmt: skip
    table._by_code[-9000091] = table.fParticleList[0]
    table._conjugate()
    assert table.fParticleList[0].NDecayChannels() == 0
    assert table.fParticleList[0].AntiParticle() is table.fParticleList[0]


def test_the_table_is_the_package_data_it_ships_with():
    assert table_module.TABLE.name == "pdg_table.tsv"
    assert (
        "#   name  kf  anti  class  charge  mass  width  tracking"
        in table_module.TABLE.read_text()
    )


def test_a_table_read_twice_is_read_once():
    table = TDatabasePDG()
    first = table.ParticleList()
    assert table.ParticleList() is first
    assert len(first) == 523


# -- one particle -----------------------------------------------------------


def test_a_particle_knows_what_it_is_and_where_it_was_made():
    made = TParticle(211, 1, -1, 2, 3, 4, 0.3, -0.4, 0.5, 1.2, 1.5, -2.5, 3.5, 0.25)
    assert (made.GetPdgCode(), made.GetStatusCode(), made.GetName()) == (211, 1, "pi+")
    assert made.GetTitle() == "pi+"
    assert (made.GetMass(), made.GetCalcMass()) == (0.1395704, 0.1395704)
    assert (made.Px(), made.Py(), made.Pz(), made.Energy()) == (0.3, -0.4, 0.5, 1.2)
    assert (made.Vx(), made.Vy(), made.Vz(), made.T()) == (1.5, -2.5, 3.5, 0.25)
    assert made.R() == pytest.approx(math.hypot(1.5, -2.5))
    assert made.Rho() == pytest.approx(math.sqrt(1.5**2 + 2.5**2 + 3.5**2))
    assert made.Ek() == pytest.approx(1.2 - 0.1395704)


def test_a_particle_keeps_its_mothers_and_daughters_by_index():
    made = TParticle(211, 1, -1, 2, 3, 4, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert (made.GetFirstMother(), made.GetSecondMother(), made.GetMother(1)) == (-1, 2, 2)
    assert (made.GetFirstDaughter(), made.GetLastDaughter(), made.GetDaughter(0)) == (3, 4, 3)
    assert made.GetNDaughters() == 2
    # ROOT asks only the first mother: -1 is a primary particle whatever the second is.
    assert made.IsPrimary()
    made.SetFirstMother(7)
    made.SetMother(1, 8)
    made.SetLastMother(9)
    made.SetFirstDaughter(10)
    made.SetDaughter(1, 11)
    made.SetLastDaughter(12)
    assert made.fMother == [7, 9] and made.fDaughter == [10, 12]
    assert not made.IsPrimary()
    assert made.GetMother(1) == 9 and made.GetDaughter(1) == 12
    # ROOT's getter for that slot is ``GetSecondMother``; ``GetLastMother`` is the one whose
    # name pairs with ``SetLastMother``, and answers the same slot.
    assert made.GetSecondMother() == made.GetLastMother() == 9
    assert made.GetNDaughters() == 3


def test_a_particle_with_no_daughters_has_none_to_count():
    made = TParticle(211, 1, -1, -1, -1, -1, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert made.GetNDaughters() == 0 and made.IsPrimary()


def test_a_particle_is_made_from_a_momentum_and_a_vertex():
    momentum = ROOT.TLorentzVector(0.3, -0.4, 0.5, 1.2)
    vertex = ROOT.TLorentzVector(1.5, -2.5, 3.5, 0.25)
    made = TParticle(211, 1, -1, -1, -1, -1, momentum, vertex)
    assert (made.Px(), made.Py(), made.Pz(), made.Energy()) == (0.3, -0.4, 0.5, 1.2)
    assert (made.Vx(), made.Vy(), made.Vz(), made.T()) == (1.5, -2.5, 3.5, 0.25)


def test_a_particle_is_copied_from_another():
    made = TParticle(211, 1, -1, -1, 1, 2, 0.3, -0.4, 0.5, 1.2, 1.5, -2.5, 3.5, 0.25)
    copy = TParticle(made)
    assert (copy.GetPdgCode(), copy.Px(), copy.GetFirstMother()) == (211, 0.3, -1)
    copy.SetFirstMother(5)
    assert made.fMother == [-1, -1]  # the two share no list


def test_momentum_and_production_vertex_fill_the_vectors_they_are_given():
    made = TParticle(211, 1, -1, -1, -1, -1, 0.3, -0.4, 0.5, 1.2, 1.5, -2.5, 3.5, 0.25)
    momentum, vertex = ROOT.TLorentzVector(), ROOT.TLorentzVector()
    made.Momentum(momentum)
    made.ProductionVertex(vertex)
    assert (momentum.Px(), momentum.Py(), momentum.Pz(), momentum.E()) == (0.3, -0.4, 0.5, 1.2)
    assert (vertex.X(), vertex.Y(), vertex.Z(), vertex.T()) == (1.5, -2.5, 3.5, 0.25)
    made.SetMomentum(ROOT.TLorentzVector(1.0, 2.0, 3.0, 4.0))
    made.SetProductionVertex(ROOT.TLorentzVector(5.0, 6.0, 7.0, 8.0))
    assert (made.Px(), made.Py(), made.Pz(), made.Energy()) == (1.0, 2.0, 3.0, 4.0)
    assert (made.Vx(), made.Vy(), made.Vz(), made.T()) == (5.0, 6.0, 7.0, 8.0)
    made.SetMomentum(0.1, 0.2, 0.3, 0.4)
    made.SetProductionVertex(0.5, 0.6, 0.7, 0.8)
    assert made.Px() == 0.1 and made.T() == 0.8


#: ``(px, py, pz, e)`` and ROOT 6.40.04's ``(pt, eta, y, theta, p)`` for each, as the oracle
#: printed them; ``phi`` is ``TLorentzVector::Phi``, which is the angle ``Phi()`` answers, and
#: ROOT's own ``TParticle::Phi`` adds a turn to it - ``PHI_TURN`` is where that was checked.
ROOT_KINEMATICS = (
    ((0.3, -0.4, 0.5, 1.2),
     (0.5, 0.88137358701954283, 0.44365159750045147, 0.78539816339744839, 0.70710678118654757)),
    ((1.5, 2.5, -3.5, 4.5),
     (2.9154759474226504, -1.0162868481837073, -1.0397207708399179, 2.4470551880042382,
      4.5552167895721496)),
    ((-0.6, 0.8, 1.0, 2.0),
     (1.0, 0.88137358701954283, 0.54930614433405489, 0.78539816339744839, 1.4142135623730951)),
    ((0.6, -0.8, 0.0, 2.0), (1.0, 0.0, 0.0, 1.5707963267948966, 1.0)),
    ((0.0, 2.0, 0.0, 3.0), (2.0, 0.0, 0.0, 1.5707963267948966, 2.0)),
    ((1.0, 0.0, 0.0, 2.0), (1.0, 0.0, 0.0, 1.5707963267948966, 1.0)),
)  # fmt: skip


def test_the_kinematics_are_tlorentzvector_s_for_the_same_four_momentum():
    for four, want in ROOT_KINEMATICS:
        made = TParticle(211, 1, -1, -1, -1, -1, *four, 0.0, 0.0, 0.0, 0.0)
        vector = ROOT.TLorentzVector(*four)
        assert made.Pt() == pytest.approx(want[0], rel=1e-15)
        assert made.Eta() == pytest.approx(want[1], abs=1e-15)
        assert made.Y() == pytest.approx(want[2], abs=1e-15)
        assert made.Theta() == pytest.approx(want[3], rel=1e-15)
        assert made.P() == pytest.approx(want[4], rel=1e-15)
        # ... and so does TLorentzVector for the same four-momentum; its Theta is
        # atan2(perp, z) and may differ from acos(z/p) in the last bit.
        assert (made.Pt(), made.Eta(), made.Y(), made.P(), made.Theta()) == pytest.approx(
            (vector.Pt(), vector.Eta(), vector.Rapidity(), vector.P(), vector.Theta()), rel=1e-15
        )
        assert made.Phi() == vector.Phi()
        # ROOT's own TParticle::Phi is that angle in [0, 2 pi), which PhiZ answers.
        assert made.PhiZ() == pytest.approx(vector.Phi() % (2 * math.pi), abs=1e-15)


def test_along_the_beam_root_gives_eta_and_y_their_own_largest_number():
    made = TParticle(211, 1, -1, -1, -1, -1, 0.0, 0.0, 2.0, 3.0, 0.0, 0.0, 0.0, 0.0)
    assert made.Eta() == 1.0e30  # ROOT's own; TLorentzVector's saturates at 1e10 instead
    assert made.Y() == pytest.approx(0.80471895621705014, rel=1e-15)
    assert made.Theta() == 0.0 and made.Phi() == 0.0  # TLorentzVector's azimuth of (0, 0)
    # The azimuth of a particle with no transverse momentum has no sign to it: ROOT's own
    # ``pi + ATan2(-0, -0)`` answers pi on Apple's libm and 0 on glibc's, so nothing is
    # claimed of ``PhiZ`` here; every momentum with a direction in it is compared in the
    # kinematics test above.
    assert made.PhiX() == pytest.approx(math.pi / 2) and made.PhiY() == 0.0
    assert made.ThetaX() == made.ThetaY() == math.pi / 2
    down = TParticle(211, 1, -1, -1, -1, -1, 0.0, 0.0, -2.0, 3.0, 0.0, 0.0, 0.0, 0.0)
    assert down.Y() == pytest.approx(-0.80471895621705014, rel=1e-15)
    assert down.Theta() == math.pi and down.PhiX() == pytest.approx(3 * math.pi / 2)


def test_a_particle_across_the_beam_has_its_angles_from_the_axes_round_it():
    back = TParticle(211, 1, -1, -1, -1, -1, 0.0, 2.0, 0.0, 3.0, 0.0, 0.0, 0.0, 0.0)
    assert back.Theta() == math.pi / 2 and back.ThetaY() == 0.0
    assert back.PhiX() == 0.0 and back.PhiZ() == math.pi / 2
    other = TParticle(211, 1, -1, -1, -1, -1, 1.0, 0.0, 0.0, 2.0, 0.0, 0.0, 0.0, 0.0)
    assert other.ThetaZ() == math.pi / 2 and other.ThetaX() == 0.0


def test_a_massless_particle_has_no_rapidity_to_give():
    # ROOT's Y(): with E == |pz| the logarithm has no answer, and it answers 1e30 instead.
    made = TParticle(22, 1, -1, -1, -1, -1, 0.0, 0.0, 2.0, 2.0, 0.0, 0.0, 0.0, 0.0)
    assert made.Y() == 1.0e30 and made.Eta() == 1.0e30
    assert made.Px() == 0.0 and made.Phi() == 0.0


def test_the_angle_between_two_particles_is_the_cosine_s_own():
    one = TParticle(211, 1, -1, -1, -1, -1, 0.0, 0.0, 1.0, 2.0, 0.0, 0.0, 0.0, 0.0)
    two = TParticle(211, 1, -1, -1, -1, -1, 0.0, 0.0, -1.0, 2.0, 0.0, 0.0, 0.0, 0.0)
    assert one.Theta(two) == pytest.approx(math.pi)
    nothing = TParticle()
    assert one.Theta(nothing) == 0.0  # ROOT makes a null momentum's cosine 1, and acos(1) is 0


def test_a_particle_holds_its_polarisation_as_root_holds_it():
    made = TParticle(211, 1, -1, -1, -1, -1, 0.0, 0.0, 1.0, 2.0, 0.0, 0.0, 0.0, 0.0)
    assert (made.GetPolarTheta(), made.GetPolarPhi()) == (-99.0, -99.0)
    made.SetPolarisation(0.7, 0.2, -0.5)
    assert made.GetPolarTheta() == pytest.approx(2.172610101998155)
    assert made.GetPolarPhi() == pytest.approx(0.27829965900511144)
    vector = ROOT.TVector3()
    made.GetPolarisation(vector)
    assert (vector.X(), vector.Y(), vector.Z()) == pytest.approx(
        (0.79259392390121708, 0.22645540682891924, -0.5661385170722979)
    )
    made.SetPolarisation(ROOT.TVector3(0.0, 0.0, 1.0))
    assert made.GetPolarTheta() == 0.0
    made.SetPolarisation(0.0, 0.0, 0.0)
    made.GetPolarisation(vector)
    assert (vector.X(), vector.Y(), vector.Z()) == (0.0, 0.0, 0.0)
    made.SetPolarTheta(1.5)
    made.SetPolarPhi(2.5)
    assert (made.GetPolarTheta(), made.GetPolarPhi()) == (1.5, 2.5)


def test_a_particle_prints_as_root_prints_one(capsys):
    made = TParticle(211, 1, -1, 2, 3, 4, 0.3, -0.4, 0.5, 1.2, 1.5, -2.5, 3.5, 0.25)
    made.Print()
    assert capsys.readouterr().out == (
        "TParticle: pi+            p: 0.300000 -0.400000 0.500000 "
        "Vertex: 1.500000e+00 -2.500000e+00 3.500000e+00    -1     2\n"
    )


def test_a_code_the_table_has_not_got_warns_and_weighs_what_it_can(capsys, monkeypatch):
    monkeypatch.setattr(TParticle, "_unknown", 0)
    known = TParticle(9000099, 1, -1, -1, -1, -1, 0.0, 0.0, 3.0, 5.0, 0.0, 0.0, 0.0, 0.0)
    assert "Warning in <TParticle::SetPdgCode>: PDG code 9000099 unknown from TDatabasePDG" in (
        capsys.readouterr().err
    )
    assert known.GetCalcMass() == 4.0  # sqrt(25 - 9), the momentum and energy it was given
    assert known.GetName() == "XXX" and known.GetTitle() == "XXX"
    assert known.GetMass() == 0.0
    assert (known.Charm(), known.Beauty(), known.Strangeness()) == (0, 0, 0)
    imaginary = TParticle(9000098, 1, -1, -1, -1, -1, 4.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0)
    assert imaginary.GetCalcMass() == -math.sqrt(15.0)


def test_only_ten_unknown_codes_warn(capsys, monkeypatch):
    monkeypatch.setattr(TParticle, "_unknown", 10)
    TParticle(9000097, 1, -1, -1, -1, -1, 0.0, 0.0, 1.0, 2.0, 0.0, 0.0, 0.0, 0.0)
    assert "unknown from TDatabasePDG" not in capsys.readouterr().err


def test_the_particle_record_is_asked_for_again_or_kept_as_root_asks():
    made = TParticle(211, 1, -1, -1, -1, -1, 0.0, 0.0, 1.0, 2.0, 0.0, 0.0, 0.0, 0.0)
    first = made.GetPDG(1)
    assert first is made.GetPDG(1) and first is not None
    assert made.GetPDG(0) is not None


def test_a_particle_of_its_own_sets_its_code_and_keeps_the_mass_that_goes_with_it():
    made = TParticle()
    made.SetPdgCode(2212)
    assert made.GetPdgCode() == 2212 and made.GetCalcMass() == 0.9382721
    made.SetCalcMass(2.5)
    assert made.GetCalcMass() == 2.5
    made.SetWeight(0.25)
    assert made.GetWeight() == 0.25
    made.SetStatusCode(3)
    assert made.GetStatusCode() == 3
    # The default particle is a Rootino: its code is 0, and the table has a row for it.
    assert (TParticle().GetName(), TParticle().GetPdgCode()) == ("Rootino", 0)


# -- the phase space --------------------------------------------------------


def test_the_phase_space_of_the_tutorial_makes_root_s_events():
    generator = TGenPhaseSpace()
    ROOT.gRandom.SetSeed(4357)
    assert generator.SetDecay(_beam_and_target(), 3, MASSES)
    assert generator.GetNt() == 3
    assert generator.GetWtMax() == pytest.approx(11.276785065049506, rel=1e-12)
    weights, first = [], []
    for _ in range(3):
        weights.append(generator.Generate())
        products = [generator.GetDecay(i) for i in range(3)]
        first.append([(one.Px(), one.Py(), one.Pz(), one.E()) for one in products])
    assert weights == pytest.approx(ROOT_WEIGHTS, rel=1e-12)
    assert _flat(first[:1]) == pytest.approx(_flat([ROOT_FIRST]), rel=1e-12)


def test_every_event_keeps_the_momentum_it_decayed_from():
    generator = TGenPhaseSpace()
    generator.SetDecay(_beam_and_target(), 3, MASSES)
    beam = _beam_and_target()
    for _ in range(20):
        generator.Generate()
        total = generator.GetDecay(0) + generator.GetDecay(1) + generator.GetDecay(2)
        for got, want in ((total.Px(), beam.Px()), (total.Py(), beam.Py()),
                          (total.Pz(), beam.Pz()), (total.E(), beam.E())):  # fmt: skip
            assert got == pytest.approx(want, abs=1e-9)


def test_a_decay_of_two_draws_no_masses_but_two_angles():
    generator = TGenPhaseSpace()
    ROOT.gRandom.SetSeed(1)
    assert generator.SetDecay(_beam_and_target(), 2, (0.938, 0.139), "Fermi")
    assert generator.GetNt() == 2
    assert generator.GetWtMax() == pytest.approx(2.1682947688965664, rel=1e-12)
    assert generator.Generate() == pytest.approx(0.8765249181471213, rel=1e-12)
    assert generator.GetDecay(0).Px() == pytest.approx(-0.3985782191391251, rel=1e-12)
    assert generator.GetDecay(3) is None  # ROOT answers null only past the last slot


def test_a_decay_that_cannot_happen_is_refused_by_the_numbers_it_is_given():
    generator = TGenPhaseSpace()
    assert not generator.SetDecay(_beam_and_target(), 1, (0.938,))
    assert not generator.SetDecay(_beam_and_target(), 19, (0.1,) * 19)
    assert not generator.SetDecay(ROOT.TLorentzVector(0.0, 0.0, 0.0, 1.0), 2, (0.6, 0.6))
    # ROOT's max weight of a constant cross section, as SetDecay computes it.
    assert TGenPhaseSpace().SetDecay(_beam_and_target(), 2, (0.938, 0.139))
    constant = TGenPhaseSpace()
    constant.SetDecay(_beam_and_target(), 2, (0.938, 0.139))
    assert constant.GetWtMax() == pytest.approx(2.4737400203979445, rel=1e-12)
    fermi = TGenPhaseSpace()
    assert fermi.SetDecay(_beam_and_target(), 3, MASSES, "fermi")
    assert fermi.GetWtMax() == pytest.approx(3.1726673825170946, rel=1e-12)


def test_a_decaying_particle_at_rest_boosts_no_product():
    generator = TGenPhaseSpace()
    at_rest = ROOT.TLorentzVector(0.0, 0.0, 0.0, 1.6)
    assert generator.SetDecay(at_rest, 2, (0.4, 0.4))
    assert generator.fBeta == [0.0, 0.0, 0.0]
    generator.Generate()
    assert generator.GetDecay(0).P() > 0.0


# -- what a record of a branch holds ----------------------------------------


def test_a_record_holding_a_base_s_object_is_read_through_its_members():
    # A whole object - a branch of split level 0 - hands over its bases' members as a
    # mapping of their own, and TObject's two are set on the particle rather than on it.
    made = _from_members({
        "TObject": {"fUniqueID": 7, "fBits": 0x1000000},
        "TAttLine": {"fLineColor": 2, "fLineStyle": 3, "fLineWidth": 4},
        "fPdgCode": 211, "fPx": 1.5,
    })  # fmt: skip
    assert made.GetUniqueID() == 7 and made.GetPdgCode() == 211 and made.Px() == 1.5
    assert (made.fLineColor, made.fLineStyle, made.fLineWidth) == (2, 3, 4)


def test_a_fixed_size_array_given_one_element_at_a_time_is_filled_in():
    # ROOT can name a fixed-size array's two numbers as two leaves of their own, which is
    # what a leaf list does; the one element each column holds then goes in its own slot.
    made = _from_members({"fMother[0]": 5, "fDaughter[1]": 6, "fMother[1]": 7})
    assert made.fMother == [5, 7] and made.fDaughter == [0, 6]


def test_a_table_whose_antiparticle_row_has_no_particle_prunes_its_channels(capsys, tmp_path):
    # ROOT's own file never does this, and its parser is written for the row that does: an
    # antiparticle named before its particle is refused, and the decay lines that follow
    # such a row belong to no particle at all.
    table_file = tmp_path / "pdg_table.tsv"
    table_file.write_text(
        "# a table of our own\n"
        "pi+\t211\t1\tMeson\t3\t0.1395704\t2.5284e-17\t-1\n"
        "decay\t0\t0.999877\t-13,14\n"
        "ghost_bar\t-9000090\t1\n"
        "decay\t102\t0.0\t211,-211\n"
    )
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(table_module, "TABLE", table_file)
    try:
        made = TDatabasePDG().ParticleList()
    finally:
        monkeypatch.undo()
    assert [one.PdgCode() for one in made] == [211]
    assert "Particle with pdg code 9000090 not known" in capsys.readouterr().err
    assert [made[0].DecayChannel(i).DaughterPdgCode(0) for i in range(1)] == [-13]


# -- the table's file, and the tree's --------------------------------------


def test_a_tree_of_clones_arrays_is_written_whole_and_read_back_equal(tmp_path):
    path = str(tmp_path / "particles.root")
    _written(path, split=0)
    found = ROOT.TFile.Open(path)
    tree = found.Get("t")
    mine = ROOT.TClonesArray("TParticle")
    tree.SetBranchAddress("particles", mine)
    for entry in range(3):
        tree.GetEntry(entry)
        assert [(one.GetPdgCode(), one.Px(), one.GetFirstMother()) for one in mine] == [
            (211, 0.3 + entry, -1), (211, -0.1, 0), (-211, -0.2 + entry, 0),
        ]  # fmt: skip
        assert [one.GetWeight() for one in mine] == [1.0, 0.5, 1.0]
        assert mine[2].GetPolarTheta() == pytest.approx(2.172610101998155)
    found.Close()


def test_what_root_6_40_wrote_reads_back_with_the_values_its_macro_filled():
    found = ROOT.TFile.Open(str(DATA / "particle-tree-6.40.root"))
    tree = found.Get("t")
    mine = ROOT.TClonesArray("TParticle")
    tree.SetBranchAddress("particles", mine)
    for entry in range(3):
        tree.GetEntry(entry)
        assert [(one.GetPdgCode(), one.Px(), one.GetFirstMother(), one.GetDaughter(1))
                for one in (mine[0], mine[1], mine[2])] == [
            (211, 0.3 + entry, -1, 2), (211, -0.1, 0, -1), (-211, -0.2 + entry, 0, -1),
        ]  # fmt: skip
        assert (mine[0].Vy(), mine[0].Vz(), mine[0].T()) == (-2.5, 3.5, 0.25)
        assert mine[0].GetCalcMass() == 0.1395704
        assert mine[2].GetPolarPhi() == pytest.approx(0.27829965900511144)
        assert mine[2].P() == pytest.approx(math.sqrt((-0.2 + entry) ** 2 + 0.36 + 0.04))
    found.Close()


def test_a_split_tclones_array_of_particles_is_root_s_branches_and_its_values(tmp_path):
    # ROOT splits a TClonesArray of TParticle into a branch per member, and the fixed arrays
    # fMother and fDaughter into two values of every object's row: this writes that shape,
    # reads it back here, and says the branch and the leaf are the ones ROOT's own file has.
    path = str(tmp_path / "split.root")
    out = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TTree("t", "a tree of TParticle clones arrays")
    particles = ROOT.TClonesArray("TParticle", 10)
    tree.Branch("particles", particles)
    for entry in range(2):
        particles.Clear("C")
        particles.AddAt(TParticle(211, 1, -1, -1, 1, 2, 0.3 + entry, -0.4, 0.5, 1.2,
                                  1.5, -2.5, 3.5, 0.25), 0)  # fmt: skip
        particles.AddAt(TParticle(-211, 1, 7, 8, 1, 4, -0.2 + entry, -0.6, 0.2, 0.7,
                                  1.5, -2.5, 3.5, 0.25), 1)  # fmt: skip
        tree.Fill()
    tree.Write()
    out.Close()
    top = tree.GetBranch("particles")
    assert [(one.GetName(), one.GetTitle()) for one in top.GetListOfBranches()] == [
        ("particles.fUniqueID", "fUniqueID[particles_]"),
        ("particles.fBits", "fBits[particles_]"),
        ("particles.fLineColor", "fLineColor[particles_]"),
        ("particles.fLineStyle", "fLineStyle[particles_]"),
        ("particles.fLineWidth", "fLineWidth[particles_]"),
        ("particles.fPdgCode", "fPdgCode[particles_]"),
        ("particles.fStatusCode", "fStatusCode[particles_]"),
        ("particles.fMother[2]", "fMother[particles_]"),
        ("particles.fDaughter[2]", "fDaughter[particles_]"),
        ("particles.fWeight", "fWeight[particles_]"),
        ("particles.fCalcMass", "fCalcMass[particles_]"),
        ("particles.fPx", "fPx[particles_]"),
        ("particles.fPy", "fPy[particles_]"),
        ("particles.fPz", "fPz[particles_]"),
        ("particles.fE", "fE[particles_]"),
        ("particles.fVx", "fVx[particles_]"),
        ("particles.fVy", "fVy[particles_]"),
        ("particles.fVz", "fVz[particles_]"),
        ("particles.fVt", "fVt[particles_]"),
        ("particles.fPolarTheta", "fPolarTheta[particles_]"),
        ("particles.fPolarPhi", "fPolarPhi[particles_]"),
    ]
    assert top.GetListOfBranches()[7].GetListOfLeaves()[0].GetLen() == 2
    back = ROOT.TFile(path).Get("t")
    mine = ROOT.TClonesArray("TParticle")
    back.SetBranchAddress("particles", mine)
    for entry in range(2):
        back.GetEntry(entry)
        assert [(one.GetPdgCode(), one.Px(), one.GetFirstMother(), one.GetSecondMother(),
                 one.GetFirstDaughter(), one.GetLastDaughter()) for one in mine] == [
            (211, 0.3 + entry, -1, -1, 1, 2), (-211, -0.2 + entry, 7, 8, 1, 4),
        ]  # fmt: skip


def test_a_split_collection_of_a_class_it_cannot_split_is_refused_with_the_level_that_works():
    # A histogram's members are arrays of the framework's own, which this writer has no
    # column for: the refusal says which split level writes the array whole instead.
    tree = ROOT.TTree("t", "t")
    held = ROOT.TClonesArray("TH1F")
    with pytest.raises(UnsupportedFeatureError, match="give the branch split level 0"):
        tree.Branch("histograms", held, 32000, 99)
    assert tree.GetListOfBranches() == []


def _written(path: str, split: int) -> None:
    """Three entries of three particles, as ``tests/data/particle-tree.C`` fills them."""
    out = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TTree("t", "a tree of TParticle clones arrays")
    particles = ROOT.TClonesArray("TParticle", 10)
    tree.Branch("particles", particles, 32000, split)
    for entry in range(3):
        particles.Clear("C")
        particles.AddAt(TParticle(211, 1, -1, -1, 1, 2, 0.3 + entry, -0.4, 0.5, 1.2,
                                  1.5, -2.5, 3.5, 0.25), 0)  # fmt: skip
        pion = TParticle(211, 1, 0, 0, -1, -1, -0.1, 0.2, 0.3, 0.6, 1.5, -2.5, 3.5, 0.25)
        pion.SetWeight(0.5)
        particles.AddAt(pion, 1)
        antipion = TParticle(-211, 1, 0, 0, -1, -1, -0.2 + entry, -0.6, 0.2, 0.7,
                             1.5, -2.5, 3.5, 0.25)  # fmt: skip
        antipion.SetPolarisation(0.7, 0.2, -0.5)
        particles.AddAt(antipion, 2)
        tree.Fill()
    tree.Write()
    out.Close()
