// Writes tests/data/map-branches-6.40.root: one branch of every shape this round's
// writer lays out, both ways ROOT writes one, so the kit's own bytes are pinned to it.
#include "map_branches.h"

void map_branches() {
   gSystem->Load("libmapbranches.so");
   TFile f("map-branches-6.40.root", "RECREATE");
   TTree t("t", "map branches");
   std::map<int,double> m {{1,1.5},{2,2.5},{3,3.5}};
   std::map<float,double> mf {{1.5f,10.5},{2.5f,20.5}};
   std::map<Long64_t,double> mq {{7,7.5},{9,9.5}};
   std::unordered_map<int,double> um {{4,4.5},{5,5.5}};
   std::forward_list<std::complex<double>> fld {{1,2},{3,4}};
   std::forward_list<std::complex<float>> flf {{5,6},{7,8}};
   std::vector<std::pair<int,double>> vp {{10,1.5},{20,3.0}};
   t.Branch("m_split", &m, 16000, 99);
   t.Branch("m", &m, 16000, 0);
   t.Branch("mf_split", &mf, 16000, 99);
   t.Branch("mf", &mf, 16000, 0);
   t.Branch("mq_split", &mq, 16000, 99);
   t.Branch("mq", &mq, 16000, 0);
   t.Branch("um_split", &um, 16000, 99);
   t.Branch("um", &um, 16000, 0);
   t.Branch("fld_split", &fld, 16000, 99);
   t.Branch("fld", &fld, 16000, 0);
   t.Branch("flf_split", &flf, 16000, 99);
   t.Branch("flf", &flf, 16000, 0);
   t.Branch("vp_split", &vp, 16000, 99);
   t.Branch("vp", &vp, 16000, 0);
   t.Fill();
   t.Write();
}
