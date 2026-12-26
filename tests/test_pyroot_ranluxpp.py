"""``ROOT::Math``'s RANLUX++ engines, held to ROOT 6.40.04's own test numbers."""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cli import main

#: ROOT 6.40.04's ``math/mathcore/test/RanluxppEngine.cxx`` cases, run directly.
CASES = [
    (
        "RanluxppEngine.random2048",
        "RanluxppEngine2048",
        314159265,
        (
            ("int", 39378223178113),
            ("float", 0.5707224114657627),
            ("skip", 8),
            ("int", 52221857391813),
            ("float", 0.16812543081078957),
            ("int", 185005245121693),
            ("float", 0.28403302782895423),
            ("skip", 10),
            ("int", 89237874214503),
            ("float", 0.7996984249580592),
            ("skip", 42),
            ("int", 49145148745150),
            ("float", 0.7467066128408248),
        ),
    ),
    (
        "RanluxppCompatEngineJames.P3",
        "RanluxppCompatEngineJamesP3",
        314159265,
        (
            ("float", 0.5398181676864624),
            ("float", 0.7615504264831543),
            ("float", 0.06029939651489258),
            ("float", 0.7960026264190674),
            ("float", 0.3063122034072876),
            ("skip", 18),
            ("float", 0.20569473505020142),
            ("float", 0.7672750949859619),
            ("skip", 75),
            ("float", 0.4315674304962158),
            ("float", 0.03774416446685791),
            ("float", 0.2489711046218872),
            ("float", 0.0014778375625610352),
            ("float", 0.9027445316314697),
        ),
    ),
    (
        "RanluxppCompatEngineJames.P4",
        "RanluxppCompatEngineJamesP4",
        314159265,
        (
            ("float", 0.5398181676864624),
            ("float", 0.7615504264831543),
            ("float", 0.06029939651489258),
            ("float", 0.7960026264190674),
            ("float", 0.3063122034072876),
            ("skip", 18),
            ("float", 0.20569473505020142),
            ("float", 0.8453460335731506),
            ("skip", 75),
            ("float", 0.6757602691650391),
            ("float", 0.9039534330368042),
            ("float", 0.3141484260559082),
            ("float", 0.9880173206329346),
            ("float", 0.9322119951248169),
        ),
    ),
    (
        "RanluxppCompatEngineGslRanlxs.ranlxs0",
        "RanluxppCompatEngineGslRanlxs0",
        314159265,
        (
            ("float", 0.9547653198242188),
            ("float", 0.10175001621246338),
            ("float", 0.039235472679138184),
            ("float", 0.23141473531723022),
            ("float", 0.5654568076133728),
            ("skip", 18),
            ("float", 0.6659420132637024),
            ("float", 0.0808112621307373),
            ("skip", 75),
            ("float", 0.7432858347892761),
            ("float", 0.7935023903846741),
            ("float", 0.09384918212890625),
            ("float", 0.008777976036071777),
            ("float", 0.8128689527511597),
        ),
    ),
    (
        "RanluxppCompatEngineGslRanlxs.ranlxs0_default",
        "RanluxppCompatEngineGslRanlxs0",
        None,
        (("float", 0.3208589553833008), ("set", 0), ("float", 0.3208589553833008)),
    ),
    (
        "RanluxppCompatEngineGslRanlxs.ranlxs1",
        "RanluxppCompatEngineGslRanlxs1",
        314159265,
        (
            ("float", 0.6436885595321655),
            ("float", 0.6766957640647888),
            ("float", 0.2100130319595337),
            ("float", 0.27618223428726196),
            ("float", 0.046991705894470215),
            ("skip", 18),
            ("float", 0.8162496089935303),
            ("float", 0.5285761952400208),
            ("skip", 75),
            ("float", 0.7667679190635681),
            ("float", 0.2853889465332031),
            ("float", 0.30258500576019287),
            ("float", 0.38395434617996216),
            ("float", 0.5030564069747925),
        ),
    ),
    (
        "RanluxppCompatEngineGslRanlxs.ranlxs1_default",
        "RanluxppCompatEngineGslRanlxs1",
        None,
        (("float", 0.06963491439819336), ("set", 0), ("float", 0.06963491439819336)),
    ),
    (
        "RanluxppCompatEngineGslRanlxs.ranlxs2",
        "RanluxppCompatEngineGslRanlxs2",
        314159265,
        (
            ("float", 0.8482497930526733),
            ("float", 0.7523224353790283),
            ("float", 0.12018418312072754),
            ("float", 0.0553286075592041),
            ("float", 0.05795300006866455),
            ("skip", 18),
            ("float", 0.13871461153030396),
            ("float", 0.97801673412323),
            ("skip", 75),
            ("float", 0.9274664521217346),
            ("float", 0.8262666463851929),
            ("float", 0.7776395082473755),
            ("float", 0.4900151491165161),
            ("float", 0.8877068758010864),
        ),
    ),
    (
        "RanluxppCompatEngineGslRanlxs.ranlxs2_default",
        "RanluxppCompatEngineGslRanlxs2",
        None,
        (("float", 0.5300882458686829), ("set", 0), ("float", 0.5300882458686829)),
    ),
    (
        "RanluxppCompatEngineGslRanlxd.ranlxd1",
        "RanluxppCompatEngineGslRanlxd1",
        314159265,
        (
            ("float", 0.32330420393203596),
            ("float", 0.7238177607856073),
            ("float", 0.8881751243953531),
            ("float", 0.04598644245910677),
            ("float", 0.7611044726811116),
            ("skip", 6),
            ("float", 0.18375035143688478),
            ("float", 0.8331293179285311),
            ("skip", 87),
            ("float", 0.4932943741511977),
            ("float", 0.37550852748539754),
            ("float", 0.9354325443639624),
            ("float", 0.43517686324045),
            ("float", 0.7775177612298236),
        ),
    ),
    (
        "RanluxppCompatEngineGslRanlxd.ranlxd1_default",
        "RanluxppCompatEngineGslRanlxd1",
        None,
        (("float", 0.8345187924581445), ("set", 0), ("float", 0.8345187924581445)),
    ),
    (
        "RanluxppCompatEngineGslRanlxd.ranlxd2",
        "RanluxppCompatEngineGslRanlxd2",
        314159265,
        (
            ("float", 0.2899456041282953),
            ("float", 0.06729010717305428),
            ("float", 0.6940448203986058),
            ("float", 0.5628556636274773),
            ("float", 0.3465550544013709),
            ("skip", 6),
            ("float", 0.12507187350916738),
            ("float", 0.975524526985744),
            ("skip", 87),
            ("float", 0.8511839172754634),
            ("float", 0.9450986345776755),
            ("float", 0.2938415501706615),
            ("float", 0.4868349524447346),
            ("float", 0.7012555830675673),
        ),
    ),
    (
        "RanluxppCompatEngineGslRanlxd.ranlxd2_default",
        "RanluxppCompatEngineGslRanlxd2",
        None,
        (("float", 0.07725383918716844), ("set", 0), ("float", 0.07725383918716844)),
    ),
    (
        "RanluxppCompatEngineLuescherRanlxs.ranlxs0",
        "RanluxppCompatEngineLuescherRanlxs0",
        314159265,
        (
            ("float", 0.6540448069572449),
            ("float", 0.08226150274276733),
            ("float", 0.2921316623687744),
            ("float", 0.5053550004959106),
            ("float", 0.9547593593597412),
            ("skip", 87),
            ("float", 0.6303714513778687),
            ("float", 0.8280091285705566),
            ("float", 0.3165172338485718),
            ("float", 0.0905754566192627),
            ("float", 0.06262010335922241),
            ("float", 0.3943638801574707),
            ("float", 0.61765056848526),
            ("float", 0.14016568660736084),
            ("skip", 300),
            ("float", 0.2122495174407959),
            ("float", 0.2863706946372986),
            ("float", 0.011299729347229004),
            ("float", 0.6223666071891785),
            ("float", 0.11493819952011108),
        ),
    ),
    (
        "RanluxppCompatEngineLuescherRanlxs.ranlxs1",
        "RanluxppCompatEngineLuescherRanlxs1",
        314159265,
        (
            ("float", 0.9009940028190613),
            ("float", 0.7676586508750916),
            ("float", 0.2253040075302124),
            ("float", 0.8399210572242737),
            ("float", 0.598160445690155),
            ("skip", 87),
            ("float", 0.6466911435127258),
            ("float", 0.46657902002334595),
            ("float", 0.12610912322998047),
            ("float", 0.10862994194030762),
            ("float", 0.014165639877319336),
            ("float", 0.5808271169662476),
            ("float", 0.38216590881347656),
            ("float", 0.9165341258049011),
            ("skip", 300),
            ("float", 0.7653942704200745),
            ("float", 0.11502689123153687),
            ("float", 0.4049135446548462),
            ("float", 0.9609344601631165),
            ("float", 0.3881908655166626),
        ),
    ),
    (
        "RanluxppCompatEngineLuescherRanlxs.ranlxs2",
        "RanluxppCompatEngineLuescherRanlxs2",
        314159265,
        (
            ("float", 0.6073254346847534),
            ("float", 0.7421256899833679),
            ("float", 0.7677866816520691),
            ("float", 0.5645904541015625),
            ("float", 0.5152421593666077),
            ("skip", 87),
            ("float", 0.07774782180786133),
            ("float", 0.12600058317184448),
            ("float", 0.5613459348678589),
            ("float", 0.36321890354156494),
            ("float", 0.2344679832458496),
            ("float", 0.4284799098968506),
            ("float", 0.21235740184783936),
            ("float", 0.30497443675994873),
            ("skip", 300),
            ("float", 0.17799735069274902),
            ("float", 0.23861807584762573),
            ("float", 0.656866192817688),
            ("float", 0.39222949743270874),
            ("float", 0.4521793723106384),
        ),
    ),
    (
        "RanluxppCompatEngineLuescherRanlxd.ranlxd1",
        "RanluxppCompatEngineLuescherRanlxd1",
        314159265,
        (
            ("float", 0.4018395069700702),
            ("float", 0.7572918140355185),
            ("float", 0.4429303933060389),
            ("float", 0.27412463825007194),
            ("float", 0.9054340747113123),
            ("skip", 39),
            ("float", 0.3533088491804257),
            ("float", 0.5334209624683979),
            ("float", 0.8738908464922908),
            ("float", 0.8913700473527584),
            ("float", 0.9200564645069953),
            ("float", 0.8343727869134412),
            ("float", 0.9600240391033878),
            ("float", 0.19537819235692666),
            ("skip", 348),
            ("float", 0.7448270451605232),
            ("float", 0.3693052393333822),
            ("float", 0.36572707642276825),
            ("float", 0.9154809896858538),
            ("float", 0.5581462394152759),
        ),
    ),
    (
        "RanluxppCompatEngineLuescherRanlxd.ranlxd2",
        "RanluxppCompatEngineLuescherRanlxd2",
        314159265,
        (
            ("float", 0.5270258945009267),
            ("float", 0.14545363991469173),
            ("float", 0.7918041413530119),
            ("float", 0.07733853533090596),
            ("float", 0.14180497711929263),
            ("skip", 39),
            ("float", 0.18603867668678475),
            ("float", 0.1377858785830277),
            ("float", 0.7024405538993541),
            ("float", 0.9005675714990105),
            ("float", 0.9304415253452305),
            ("float", 0.9933036716028703),
            ("float", 0.6352883856413918),
            ("float", 0.6127686128365966),
            ("skip", 348),
            ("float", 0.3777425783707855),
            ("float", 0.20167640311612445),
            ("float", 0.3410114122881147),
            ("float", 0.35947589472738883),
            ("float", 0.511608373228448),
        ),
    ),
    (
        "RanluxppCompatEngineStdRanlux24.compare",
        "RanluxppCompatEngineStdRanlux24",
        314159265,
        (
            ("int", 6389521),
            ("int", 1245860),
            ("int", 9047089),
            ("int", 5613314),
            ("int", 15388463),
            ("skip", 17),
            ("int", 14135596),
            ("int", 1842057),
            ("skip", 76),
            ("int", 7894321),
            ("int", 2634015),
            ("int", 12134196),
            ("int", 15231589),
            ("int", 11032869),
        ),
    ),
    (
        "RanluxppCompatEngineStdRanlux24.default",
        "RanluxppCompatEngineStdRanlux24",
        None,
        (("skip", 9999), ("int", 9901578)),
    ),
    (
        "RanluxppCompatEngineStdRanlux48.compare",
        "RanluxppCompatEngineStdRanlux48",
        314159265,
        (
            ("int", 2902733192977),
            ("int", 183625379875889),
            ("int", 164401649471280),
            ("int", 158572192479531),
            ("int", 227024878504710),
            ("skip", 5),
            ("int", 137631957902972),
            ("int", 122438241205867),
            ("skip", 88),
            ("int", 155713325118081),
            ("int", 75203262258561),
            ("int", 164155826303104),
            ("int", 58159697115827),
            ("int", 89006261856016),
        ),
    ),
    (
        "RanluxppCompatEngineStdRanlux48.default",
        "RanluxppCompatEngineStdRanlux48",
        None,
        (("skip", 9999), ("int", 249142670248501)),
    ),
]

#: The compact GoogleTest source; every class name is resolved by the translator.
DATA = Path(__file__).parent / "data" / "ranluxpp_engines.cxx"


def _check_case(name, seed, steps):
    cls = getattr(ROOT.Math, name)
    rng = cls() if seed is None else cls(seed)
    for kind, value in steps:
        if kind == "skip":
            rng.Skip(value)
        elif kind == "set":
            rng.SetSeed(value)
        elif kind == "int":
            assert rng.IntRndm() == value
        else:
            assert rng.Rndm() == value


@pytest.mark.parametrize(("_label", "name", "seed", "steps"), CASES, ids=[c[0] for c in CASES])
def test_ranluxpp_matches_roots_pinned_numbers(_label, name, seed, steps):
    _check_case(name, seed, steps)


def test_roots_compact_ranluxpp_google_test_passes(capsys):
    assert main(["run", "--no-cache", str(DATA)]) == 0
    assert "[  PASSED  ] 2 tests." in capsys.readouterr().out


def test_a_ranluxpp_engine_is_callable_and_names_itself():
    engine = ROOT.Math.RanluxppEngine2048()
    assert engine.IntRndm() == 39378223178113
    assert engine.Rndm() == 0.57072241146576274673
    assert engine.Name() == "RANLUX++"
    james = ROOT.Math.RanluxppCompatEngineJamesP3()
    assert james() == 0.53981816768646240234
    assert james.Rndm() == 0.76155042648315429688
    assert james.Name() == "RanluxppCompatJames"
    assert james.InheritsFrom("TRandomEngine")
    assert james.InheritsFrom("TObject")
