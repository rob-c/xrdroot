"""Writer descriptions can be regenerated from the committed native donors."""

from pathlib import Path

from tools import roofit_write_schema

from xrdroot.roofit.io import layouts

DATA = Path(__file__).parent / "data/roofit-write-workspace-6.40.root"
#: The second donor, for the classes ROOT writes only for a Bernstein model and its
#: wrapper, the third, for a formula and the density around it, and the last three, for the
#: objects ``roofit_write_objects.C`` writes on their own, the workspace HistFactory makes of
#: a channel, and RooStats' results from ``roostats_write_results.C``: the layouts
#: are the files' descriptions together, and nothing else.
EXTRA = Path(__file__).parent / "data/roofit-bernstein.root"
FORMULA = Path(__file__).parent / "data/roofit-formulavar.root"
OBJECTS = Path(__file__).parent / "data/roofit-write-objects-6.40.root"
CHANNEL = Path(__file__).parent / "data/roofit-write-histfactory-6.40.root"
RESULTS = Path(__file__).parent / "data/roostats-write-results-6.40.root"
DONORS = [DATA, EXTRA, FORMULA, OBJECTS, CHANNEL, RESULTS]


def test_the_committed_writer_layouts_are_exactly_the_native_donors_descriptions(tmp_path):
    output = tmp_path / "layouts.py"
    assert roofit_write_schema.main([*(str(donor) for donor in DONORS), str(output)]) == 0
    assert output.read_bytes() == Path(layouts.__file__).read_bytes()
    descriptors, entries = roofit_write_schema.harvest_all(DONORS)
    assert descriptors == layouts.LAYOUTS
    assert entries == layouts.descriptions()
