// A tree's entries as the rows of a table, against what ROOT 6.40 printed.
void shown(TTreeTableInterface &t) {
   printf("%u x %u\n", t.GetNRows(), t.GetNColumns());
   for (unsigned c = 0; c < t.GetNColumns(); c++) printf("[%s] ", t.GetColumnHeader(c));
   printf("\n");
   for (unsigned r = 0; r < 4 && r < t.GetNRows(); r++) {
      for (unsigned c = 0; c < t.GetNColumns(); c++) printf("%s ", t.GetValueAsString(r, c));
      printf("\n");
   }
   for (unsigned r = 0; r < 4 && r < t.GetNRows(); r++) printf("%s: ", t.GetRowHeader(r));
   printf("\n");
}
void tree_table() {
   TFile out("tree_table.root", "RECREATE");
   TTree tree("t", "t");
   float px; double py; int n; int v[4]; TString *s = new TString("a"); Long64_t big;
   tree.Branch("px", &px); tree.Branch("py", &py); tree.Branch("n", &n); tree.Branch("v", v, "v[n]/I"); tree.Branch("big", &big);
   for (int i = 0; i < 10; i++) { px = i * 1.1; py = -i * 1e7 / 3; n = i % 3 + 1; big = 1LL << (5 * i); for (int j = 0; j < 4; j++) v[j] = 10 * i + j; tree.Fill(); }
   TTreeTableInterface a(&tree, "px:py:n:sin(px):big");
   shown(a);
   printf("%g %g\n", a.GetValue(2, 0), a.GetValue(3, 3));
   TTreeTableInterface b(&tree, "px:n", "n>1");
   shown(b);
   TTreeTableInterface c(&tree);
   shown(c);
   TTreeTableInterface d(&tree, "px", "", "", 5, 3);
   shown(d);
   d.AddColumn("n*2", 0);
   d.AddColumn("py", 99);
   shown(d);
   d.RemoveColumn(1);
   shown(d);
   d.SetSelection("n==2");
   shown(d);
   printf("%s %s\n", d.GetRowHeader(99), d.GetColumnHeader(99));
   printf("%g %g\n", d.GetValue(99, 0), d.GetValue(0, 99));
   printf("%s\n", d.GetValueAsString(99, 0));
   printf("%s\n", d.GetValueAsString(0, 99));
   TTreeTableInterface e(&tree, "v:n:px", "");
   shown(e);
   TTreeTableInterface bad(&tree, "nope:px", "");
   shown(bad);
}
