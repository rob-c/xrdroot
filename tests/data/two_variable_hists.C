/// The three histograms the two-variable fits are held to ROOT's numbers on.
///
/// Run in this directory with ROOT 6.40.04, interpreted:
///
///     root -b -q two_variable_hists.C
///
/// Each histogram is filled from `TRandom3` at its first seed, so the same
/// macro run again - or the same fills made through `xrdroot.TRandom3`, whose
/// stream is ROOT's to the bit - makes the same bins. The three are the
/// workbench's own case: 40,000 entries of a correlated Gaussian in a 40 by 40
/// histogram; a narrow peak on a flat floor, whose twenty-odd per cent of
/// cells are empty; and a wide one with no correlation at all, whose mean sits
/// off the centre of its axes.
void two_variable_hists()
{
   TRandom3 rng(7);
   TFile * out = new TFile("two-variable-fits-6.40.root", "RECREATE");

   // Correlated: sigma_x 1, sigma_y 0.8944, correlation 0.5590, means (0.3, -0.2).
   TH2D * corr = new TH2D("h_corr", "a correlated Gaussian", 40, -4, 4, 40, -4, 4);
   for (int i = 0; i < 40000; ++i) {
      double g1 = rng.Gaus(0, 1);
      double g2 = 0.5590169943749475 * g1 + 0.8291561975888475 * rng.Gaus(0, 1);
      corr->Fill(0.3 + g1, -0.2 + 0.8944271909999159 * g2);
   }

   // A narrow peak of sigma 0.4 on a floor drawn evenly over the whole axes:
   // the corners and the edges are empty, and the peak sits off the centre.
   TH2D * peak = new TH2D("h_peak", "a narrow peak on a flat floor", 50, -5, 5, 50, -5, 5);
   for (int i = 0; i < 30000; ++i) {
      peak->Fill(0.5 + 0.4 * rng.Gaus(0, 1), -0.5 + 0.4 * rng.Gaus(0, 1));
   }
   for (int i = 0; i < 3000; ++i) {
      peak->Fill(rng.Uniform(-5, 5), rng.Uniform(-5, 5));
   }

   // Wide and uncorrelated: sigma_x 3, sigma_y 3.464, means (-1, 1.5).
   TH2D * wide = new TH2D("h_wide", "a wide uncorrelated one", 30, -10, 10, 30, -10, 10);
   for (int i = 0; i < 20000; ++i) {
      wide->Fill(-1.0 + 3.0 * rng.Gaus(0, 1), 1.5 + 3.4641016151377544 * rng.Gaus(0, 1));
   }

   TH2D * all[3] = {corr, peak, wide};
   for (int i = 0; i < 3; ++i) {
      int empty = 0;
      for (int x = 1; x <= all[i]->GetNbinsX(); ++x)
         for (int y = 1; y <= all[i]->GetNbinsY(); ++y)
            if (all[i]->GetBinContent(x, y) == 0) ++empty;
      printf("%s %d x %d bins, %g entries, %g integral, %d empty\n", all[i]->GetName(),
             all[i]->GetNbinsX(), all[i]->GetNbinsY(), all[i]->GetEntries(), all[i]->Integral(), empty);
      all[i]->Write();
   }
   out->Close();
}
