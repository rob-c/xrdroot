"""``xrdroot prepareHistFactory`` and ``xrdroot hist2workspace``, alone and from a macro's shell."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from xrdroot import pyroot as ROOT
from xrdroot.cli import main
from xrdroot.pyroot.core.paths import ETC
from xrdroot.pyroot.xmldom import TDOMParser

#: ``makeExample.C`` in two bins: each file the script moves, the example's with histograms.
MAKE_EXAMPLE = """
void makeExample() {
   for (const char *name : {"ShapeSys", "ShapeSys2D", "StatError", "dataDriven", "example"}) {
      TFile file(TString(name) + ".root", "RECREATE");
      for (const char *one : {"data", "signal", "background"}) {
         TH1F hist(one, one, 2, 1, 2);
         hist.SetBinContent(1, 100);
         hist.SetBinContent(2, 50);
         hist.Write();
      }
      file.Close();
   }
}
"""

DRIVER = """<!DOCTYPE Combination SYSTEM 'HistFactorySchema.dtd'>
<Combination OutputFilePrefix="results/example">
  <Input>config/example_channel.xml</Input>
  <Measurement Name="M" Lumi="1." LumiRelErr="0.1"><POI>mu</POI></Measurement>
</Combination>
"""

CHANNEL = """<!DOCTYPE Channel SYSTEM 'HistFactorySchema.dtd'>
<Channel Name="c" InputFile="data/example.root">
  <Data HistoName="data"/>
  <Sample Name="s" HistoName="signal"><NormFactor Name="mu" Val="1" Low="0" High="3"/></Sample>
</Channel>
"""


@pytest.fixture
def tutorials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """ROOT's tutorials, as far as HistFactory's go - and a working directory beside them."""
    from xrdroot.cli.prepareHistFactory import EXAMPLES

    made = tmp_path / "tutorials"
    examples = made / "roofit" / "histfactory"
    examples.mkdir(parents=True)
    (examples / "makeExample.C").write_text(MAKE_EXAMPLE)
    (examples / "example.xml").write_text(DRIVER)
    (examples / "example_channel.xml").write_text(CHANNEL)
    for name in EXAMPLES:
        (examples / f"{name}.xml").write_text(f"<{name}/>")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setenv("ROOT_TUTORIAL_DIR", str(made))
    return made


def test_a_place_to_work_is_laid_out_as_roots_script_does(tutorials: Path, capsys: Any) -> None:
    assert main(["prepareHistFactory", "there"]) == 0
    assert capsys.readouterr().out == (
        f"Using etcdir {ETC}\nUsing tutorials dir {tutorials}\n"
        "HistFactory workplace will be created in:  there\n"
        "Creating directory structure...\nCopying skeleton configuration files...\n"
        f"Processing {tutorials}/roofit/histfactory/makeExample.C...\nDone!\n"
    )
    there = Path("there")
    assert sorted(one.name for one in (there / "data").iterdir()) == [
        "ShapeSys.root", "ShapeSys2D.root", "StatError.root", "dataDriven.root", "example.root"
    ]  # fmt: skip
    assert (there / "config" / "example.xml").read_text() == DRIVER
    assert len(list((there / "config" / "examples").iterdir())) == 10
    assert (there / "results").is_dir()
    schema = (there / "config" / "HistFactorySchema.dtd").read_text()
    assert schema == (there / "config" / "examples" / "HistFactorySchema.dtd").read_text()
    assert "<!ELEMENT Combination (Function*,Input+,Measurement*)>" in schema
    assert not list(Path().glob("*.root"))


def test_without_a_directory_it_is_the_current_one(tutorials: Path, capsys: Any) -> None:
    assert main(["prepareHistFactory"]) == 0
    said = capsys.readouterr().out
    assert "HistFactory workplace will be created in the current directory\n" in said
    assert Path("data/example.root").is_file()


def test_a_macro_that_fails_ends_it_with_its_status(tutorials: Path, capsys: Any) -> None:
    (tutorials / "roofit" / "histfactory" / "makeExample.C").write_text("void makeExample( {")
    assert main(["prepareHistFactory"]) != 0
    assert "Done!" not in capsys.readouterr().out


def test_without_the_tutorials_it_says_how_to_name_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setenv("ROOT_TUTORIAL_DIR", str(tmp_path))
    assert main(["prepareHistFactory"]) == 2
    assert "set ROOT_TUTORIAL_DIR to the tutorials directory" in capsys.readouterr().err


def test_the_example_prepared_is_made_into_workspaces(tutorials: Path, capsys: Any) -> None:
    main(["prepareHistFactory"])
    assert main(["hist2workspace", "config/example.xml"]) == 0
    assert "Writing combined workspace to file: results/example_combined_M_model.root\n" in (
        capsys.readouterr().out
    )
    file = ROOT.TFile.Open("results/example_combined_M_model.root")
    workspace = file.Get("combined")
    assert workspace.data("obsData").sumEntries() == 150
    assert workspace.obj("ModelConfig").GetParametersOfInterest().first().GetName() == "mu"
    assert file.Get("M").GetName() == "M"
    file.Close()
    assert Path("results/example_c_M_model.root").is_file()


def test_a_configuration_that_is_wrong_aborts_with_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("bad.xml").write_text("<Channel/>")
    assert main(["hist2workspace", "bad.xml"]) == 134
    assert capsys.readouterr().err == (
        "Error in <hist2workspace>: HistFactory - Error: Driver DOCTYPE not equal to "
        "'Combination'\n"
    )


def test_a_macro_runs_both_by_roots_names(
    tutorials: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setenv("PATH", "/usr/bin:/bin")  # a ROOT installed here is not to answer
    ROOT.gROOT.ProcessLine(".! prepareHistFactory .")
    said = capsys.readouterr().out
    assert said.startswith("Using etcdir ") and said.endswith("Done!\n")
    assert ROOT.gSystem.Exec("hist2workspace config/example.xml > made.txt") == 0
    assert "Saved Measurement" in Path("made.txt").read_text()
    assert Path("results/example_combined_M_model.root").is_file()


def test_roots_parser_reads_a_document_or_one_node_of_it(tutorials: Path) -> None:
    place = tutorials / "roofit" / "histfactory"
    parser = ROOT.RooStats.HistFactory.ConfigParser()
    channel = parser.ParseChannelXMLFile(str(place / "example_channel.xml"))
    assert (channel.GetName(), channel.GetInputFile()) == ("c", "data/example.root")
    document = TDOMParser()
    assert document.ParseFile(str(place / "example.xml")) == 0
    node = document.GetXMLDocument().GetRootNode().GetChildren()
    while node.GetNodeName() != "Measurement":
        node = node.GetNextNode()
    made = parser.CreateMeasurementFromDriverNode(node)
    assert (made.GetName(), made.GetPOI()) == ("M", "mu")
    assert type(parser).MakeNormFactor.__doc__.startswith("``<NormFactor>``")


def test_the_etc_directory_is_the_one_the_schema_is_in() -> None:
    assert Path(str(ROOT.gROOT.GetEtcDir())) == ETC
    assert (ETC / "HistFactorySchema.dtd").is_file()
