// The donor of tests/data/sparse-6.40.root: one sparse histogram of every content type, two of
// them with weights or a range, and one dense THn of every content type.
void sparse_donor() {
   TFile f("sparse-6.40.root", "RECREATE");
   Int_t bins[3] = {4, 3, 300};
   Double_t lo[3] = {0., -1., 0.};
   Double_t hi[3] = {4., 2., 30.};
   THnSparseD d("sd", "doubles;x;y;z", 3, bins, lo, hi);
   THnSparseF fl("sf", "floats", 3, bins, lo, hi);
   THnSparseL l("sl", "longs", 3, bins, lo, hi);
   THnSparseI i("si", "ints", 3, bins, lo, hi);
   THnSparseS s("ss", "shorts", 3, bins, lo, hi);
   THnSparseC c("sc", "chars", 3, bins, lo, hi, 4);
   THnSparseD w("sw", "weighted", 3, bins, lo, hi, 4);
   w.Sumw2();
   THnD hd("hd", "dense", 3, bins, lo, hi);
   THnF hf("hf", "dense floats", 3, bins, lo, hi);
   THnL hl("hl", "dense longs", 3, bins, lo, hi);
   THnI hi_("hi", "dense ints", 3, bins, lo, hi);
   THnS hs("hs", "dense shorts", 3, bins, lo, hi);
   THnC hc("hc", "dense chars", 3, bins, lo, hi);
   hd.Sumw2();
   Double_t x[3];
   for (int k = 0; k < 20; ++k) {
      x[0] = k % 5 - 0.5; x[1] = (k * 7 % 11) / 4.0 - 1.2; x[2] = k * 1.7;
      d.Fill(x); fl.Fill(x, 0.5); l.Fill(x); i.Fill(x); s.Fill(x); c.Fill(x); w.Fill(x, 0.25 * k);
      hd.Fill(x, 0.5); hf.Fill(x); hl.Fill(x); hi_.Fill(x); hs.Fill(x); hc.Fill(x);
   }
   d.GetAxis(1)->SetRange(2, 3);
   d.Write(); fl.Write(); l.Write(); i.Write(); s.Write(); c.Write(); w.Write();
   hd.Write(); hf.Write(); hl.Write(); hi_.Write(); hs.Write(); hc.Write();
   f.Close();
}
