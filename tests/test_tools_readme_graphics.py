"""The README's figures are drawn from the repository's evidence, and these hold them to it."""

from __future__ import annotations

import json
from xml.etree import ElementTree

import pytest
from tools import readme_graphics as graphics


def test_every_figure_is_drawn_for_both_pages_and_is_well_formed(tmp_path):
    written = graphics.draw(tmp_path)
    assert {path.name for path in written} == {
        f"{name}-{page}.svg" for name in graphics.FIGURES for page in ("light", "dark")}
    for path in written:
        root = ElementTree.parse(path).getroot()
        assert root.tag.endswith("svg")
        assert root[0].tag.endswith("title") and root[0].text


def test_the_parity_figure_counts_only_what_the_baselines_call_a_pass():
    suite = json.loads(graphics.SUITE.read_text())
    tutorials = json.loads(graphics.TUTORIALS.read_text())
    rows = graphics.tallies()
    assert sum(tally.total() for *_, tally in rows) == len(suite) + len(tutorials)
    passes = [status for found in (suite, tutorials) for status in found.values()
              if status == "PASS"]
    assert sum(tally["pass"] for *_, tally in rows) == len(passes)


def test_the_engines_drawn_are_the_engines_the_package_pins():
    tomllib = pytest.importorskip("tomllib")
    project = tomllib.loads((graphics.ROOT / "pyproject.toml").read_text())["project"]
    pinned = {line.split(" @ ")[0] for line in project["dependencies"] if line.startswith("py")}
    drawn = {engine[0] for _, members in json.loads(graphics.FACTS.read_text())["engines"]
             for engine in members}
    assert drawn == pinned


def test_the_command_line_says_which_files_it_wrote(tmp_path, capsys):
    assert graphics.main(["--out", str(tmp_path)]) == 0
    assert str(tmp_path / "hero-light.svg") in capsys.readouterr().out
