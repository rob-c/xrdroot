"""The house spelling is a rule the repository states, and this test keeps it stated.

The policy is the author's: British spelling throughout, and "maths", never "math", in anything
this project writes. It has to stay *visible* - the docs home page, the README, the site
navigation and the agents' own instructions all point at the rule - and its one exception, the
American shims, has to stay a re-export rather than becoming a second copy.
"""

from __future__ import annotations

from pathlib import Path

import xrdroot
from xrdroot import math as american
from xrdroot import maths

ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / "docs/rules/spell-it-maths-never-math-and-everything-else-british.md"


def test_the_rule_exists_and_says_what_it_is():
    text = RULE.read_text()
    assert text.startswith("---")
    assert 'kind: "rule"' in text
    assert "maths" in text and "never" in text
    for line in ("behaviour", "colour", "centre", "initialise"):
        assert line in text


def test_the_rule_is_linked_from_everywhere_a_reader_starts():
    target = "rules/spell-it-maths-never-math-and-everything-else-british.md"
    assert target in (ROOT / "docs/index.md").read_text()
    assert "docs/" + target in (ROOT / "README.md").read_text()
    assert target in (ROOT / "mkdocs.yml").read_text()


def test_the_agents_instructions_carry_the_rule():
    text = (ROOT / "AGENTS.md").read_text()
    assert "British spelling" in text
    assert "maths" in text and "never \"math\"" in text


def test_the_package_says_it_too():
    assert "maths" in (xrdroot.__doc__ or "")
    assert "xrdroot.maths" in (xrdroot.__doc__ or "")


def test_the_american_spelling_is_the_same_objects_not_a_second_copy():
    assert american.__all__ == maths.__all__
    assert american.landau_pdf is maths.landau_pdf
    assert american.Pi is maths.Pi


def test_the_american_names_are_shims_and_nothing_else():
    """``math``, ``mathcore`` and ``mathmore`` re-export their British counterpart."""
    from xrdroot import mathcore, mathmore, mathscore, mathsmore

    assert american.__all__ == maths.__all__
    assert mathcore.__all__ == mathscore.__all__
    assert mathmore.__all__ == mathsmore.__all__
    assert mathcore.erf is mathscore.erf and mathmore.lambert_W0 is mathsmore.lambert_W0
