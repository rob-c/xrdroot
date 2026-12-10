"""Adding to a file that is already there, when what is added holds a container."""

from __future__ import annotations

import xrdroot
from xrdroot.pycint.execute import run

#: A file made with a histogram in it, then opened again to take a tree of a ``std::list``.
MACRO = """
#include <list>
#include "TFile.h"
#include "TH1F.h"
#include "TTree.h"

void update_list(const char *path)
{
   {
      TFile made(path, "RECREATE");
      TH1F h("h", "h", 2, 0., 1.);
      h.Write();
   }
   std::list<double> held = {1.5, 2.5};
   {
      TFile again(path, "UPDATE");
      TTree t("t", "a tree added to a file that was there");
      t.Branch("held", &held);
      t.Fill();
      t.Write();
   }
}
"""


def test_a_tree_of_a_container_is_added_to_a_file_that_was_already_there(tmp_path):
    """``std::list<double>`` has no layout to write - no container has - so the classes an
    updated file goes on to describe are the ones with one, as in a file made from nothing.
    ``roottest/root/io/cpp11Containers`` adds a tree of each container to one file this way."""
    macro = tmp_path / "update_list.C"
    macro.write_text(MACRO)
    path = tmp_path / "updated.root"
    run(macro, (str(path),), use_cache=False)
    with xrdroot.open_root(str(path)) as handle:
        assert handle.classnames() == {"h": "TH1F", "t": "TTree"}
        held = handle["t"].arrays()["held"]
    assert held.tolist() == [[1.5, 2.5]]
