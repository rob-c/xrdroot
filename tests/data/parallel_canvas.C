// The donor of tests/data/parallel-canvas-6.40.root: a canvas of two pads, parallel coordinates
// of a small tree with a range on one axis in the first, a TH3D drawn as a lego in the second.
void parallel_canvas() {
   TFile f("parallel-canvas-6.40.root", "RECREATE");
   TTree t("t", "a few points");
   Double_t x[3];
   t.Branch("p", x, "a/D:b/D:c/D");
   for (int i = 0; i < 12; ++i) {
      x[0] = i % 4; x[1] = i * 0.5; x[2] = (i * 7) % 5;
      t.Fill();
   }
   TCanvas c("c", "two pads");
   c.Divide(2);
   c.cd(1);
   t.Draw("a:b:c", "", "para");
   auto para = (TParallelCoord*)gPad->GetListOfPrimitives()->FindObject("ParaCoord");
   auto var = (TParallelCoordVar*)para->GetVarList()->First();
   var->AddRange(new TParallelCoordRange(var, 1., 2.));
   c.cd(2);
   TH3D h("h3", "a cube", 3, 0., 1., 3, 0., 1., 3, 0., 1.);
   h.Fill(0.5, 0.5, 0.5);
   h.Draw("lego1");
   c.Write();
   f.Close();
}
