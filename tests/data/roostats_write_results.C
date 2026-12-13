// Donor for xrdroot's writer of RooStats' results: root -b -q roostats_write_results.C
// Writes roostats-write-results-6.40.root, next to this file.

using namespace RooStats;

HypoTestResult *tested(const char *name, double value, double shift)
{
   std::vector<double> null{0.1, 0.4, 1.2, 2.5, 0.3 + shift}, alt{1.1, 1.9 + shift, 2.8}, weights{1, 0.5, 2, 1, 1};
   auto *made = new HypoTestResult(name);
   made->SetNullDistribution(new SamplingDistribution("null", "null toys", null, weights, "q"));
   made->SetAltDistribution(new SamplingDistribution("alt", "alternate toys", alt, "q"));
   made->SetTestStatisticData(value);
   return made;
}

void roostats_write_results()
{
   TFile file("roostats-write-results-6.40.root", "RECREATE");
   RooRealVar mu("mu", "strength", 1, 0, 5), q("q", "q", 1.5, -10, 10);

   std::vector<double> values{3, 1, 2};
   SamplingDistribution("sampled", "sampled", values, "x").Write();

   HypoTestResult("bare", 0.05, 0.4).Write();

   HypoTestResult *toys = tested("toys", 1.5, 0);
   toys->SetTitle("from toys");
   RooArgList data(q);
   toys->SetAllTestStatisticsData(&data);
   RooDataSet info("info", "fits", RooArgSet(mu));
   info.add(RooArgSet(mu));
   toys->SetFitInfo(&info);
   toys->SetBackgroundAsAlt(true);
   toys->Write();

   HypoTestInverterResult scan("scan", mu, 0.95);
   scan.UseCLs();
   for (int i = 0; i < 4; ++i) {
      auto *each = new HypoTestResult("", 0.5 / (i + 1), 0.9 / (i + 1));
      each->SetBackgroundAsAlt(true);
      scan.Add(i + 0.5, *each);
   }
   auto *last = tested("last", 1.9, 0.25);
   last->SetBackgroundAsAlt(true);
   scan.Add(4.5, *last);
   scan.UpperLimit();
   scan.Write();
}
