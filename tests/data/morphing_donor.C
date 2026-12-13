// Writes morphing-6.40.root: samples of a distribution at known couplings, a folder each.
void sample(TFile &file, const char *name, double sm, double bsm, std::vector<double> contents)
{
   TFolder folder(name, name);
   TH1F card("param_card", "param_card", 2, 0, 2);
   card.GetXaxis()->SetBinLabel(1, "sm");
   card.GetXaxis()->SetBinLabel(2, "bsm");
   card.SetBinContent(1, sm);
   card.SetBinContent(2, bsm);
   TH1F pt("pt", "pt", 4, 0, 8);
   for (int i = 0; i < 4; ++i) {
      pt.SetBinContent(i + 1, contents[i]);
      pt.SetBinError(i + 1, 0.1 * contents[i]);
   }
   TH2F plane("plane", "plane", 2, 0, 1, 2, 0, 1);
   folder.Add(&card);
   folder.Add(&pt);
   folder.Add(&plane);
   file.cd();
   folder.Write();
}

void morphing_donor()
{
   TH1::AddDirectory(false);
   TFile file("morphing-6.40.root", "RECREATE");
   sample(file, "only_sm", 1, 0, {10, 20, 30, 40});
   sample(file, "only_bsm", 0, 1, {4, 3, 2, 1});
   sample(file, "both", 1, 1, {25, 30, 35, 50});
   sample(file, "far", 1, 2, {50, 55, 60, 70});
}
