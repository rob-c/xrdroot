// Writes data/treeviewer.root: run with root -b -q -l.
void treeviewermake()
{
   TFile f("treeviewer.root", "RECREATE");
   auto t = new TTree("T", "a tree");
   Float_t px, py; Int_t n;
   t->Branch("px", &px, "px/F"); t->Branch("py", &py, "py/F"); t->Branch("n", &n, "n/I");
   auto more = new TTree("more", "a tree of every kind of branch");
   struct { Float_t x, y; Int_t hits; } pos;
   Int_t size; Float_t v[8], m[2][3];
   more->Branch("pos", &pos, "x/F:y/F:hits/I");
   more->Branch("size", &size, "size/I");
   more->Branch("v", v, "v[size]/F");
   more->Branch("m", m, "m[2][3]/F");
   for (int i = 0; i < 50; ++i) {
      px = (i % 7) - 3; py = (i % 5) - 2; n = i;
      pos.x = px; pos.y = py; pos.hits = n; size = i % 8;
      for (int j = 0; j < 8; ++j) v[j] = j;
      for (int j = 0; j < 6; ++j) m[j / 3][j % 3] = j;
      t->Fill(); more->Fill();
   }
   f.Write();
}
