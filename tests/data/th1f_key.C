// A container whose items are histograms, written as a file's KEY by ROOT 6.40.04, for
// tests/test_root_collection_keys.py - the map<int,TH1F>, set<TH1F> and
// map<int,vector<TH1F>> that roottest's io/cpp11Containers tests write, with two-bin
// histograms so the bytes stay readable.
//
//   root -l -b -q tests/data/th1f_key.C     # writes tests/data/th1f-key-6.40.root
#include "th1f_key.h"

#include <TFile.h>
#include <TH1F.h>

#include <map>
#include <set>
#include <vector>

void th1f_key()
{
   TH1F h1("h1", "one", 2, 0.0, 1.0);
   h1.Fill(0.25, 3.0);
   TH1F h2("h2", "two", 2, 0.0, 1.0);
   h2.Fill(0.75, 4.0);
   TH1F h3("h3", "three", 2, 0.0, 1.0);
   h3.Fill(0.5, 5.0);

   TFile f("th1f-key-6.40.root", "RECREATE");
   std::map<int, TH1F> m;
   m[1] = h1;
   m[2] = h2;
   f.WriteObject(&m, "m");

   std::map<int, std::vector<TH1F>> mv;
   mv[7] = std::vector<TH1F>{h1, h2};
   f.WriteObject(&mv, "mv");
}
