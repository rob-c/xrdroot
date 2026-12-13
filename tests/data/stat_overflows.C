// The moments of histograms that count what fell off their axes, and of ones that do not.
void told(TH1 &h)
{
   double s[13] = {0};
   h.GetStats(s);
   for (int i = 0; i < 11; i++)
      printf("%g ", s[i]);
   printf("| %g %g %g %g\n", h.GetMean(), h.GetStdDev(), h.GetSkewness(), h.GetEntries());
}

void stat_overflows()
{
   TH1::StatOverflows(true);
   TH1D one("one", "", 4, 0, 4);
   TH2D two("two", "", 4, 0, 4, 4, 0, 4);
   TH3D three("three", "", 4, 0, 4, 4, 0, 4, 4, 0, 4);
   TProfile p1("p1", "", 4, 0, 4);
   TProfile2D p2("p2", "", 4, 0, 4, 4, 0, 4);
   TProfile3D p3("p3", "", 4, 0, 4, 4, 0, 4, 4, 0, 4);
   one.Fill(1, 2);
   one.Fill(9, 3);
   one.Fill(-5);
   two.Fill(1, 1, 2);
   two.Fill(9, 1, 3);
   three.Fill(1, 1, 1, 2);
   three.Fill(1, 9, 1, 2);
   p1.Fill(1, 2);
   p1.Fill(9, 3, 2);
   p2.Fill(1, 1, 2);
   p2.Fill(9, 1, 3, 2);
   p3.Fill(1, 1, 1, 2);
   p3.Fill(9, 1, 1, 3, 2);
   std::vector<TH1 *> all{&one, &two, &three, &p1, &p2, &p3};
   for (auto h : all)
      told(*h);
   for (auto h : all) { // made again from the bins, the flow bins among them
      h->ResetStats();
      told(*h);
   }
   one.GetXaxis()->SetRange(1, 3); // a range leaves the flow bins out
   told(one);
   one.GetXaxis()->SetRange();

   TH1::StatOverflows(false);
   for (auto h : all) {
      h->SetStatOverflows(TH1::kConsider); // whatever the flag for all of them says
      told(*h);
   }
   TH1F many("many", "", 4, 0, 4), none("none", "", 4, 0, 4);
   double x[] = {1, 9, -3}, w[] = {1, 1, 2};
   many.SetStatOverflows(TH1::kConsider);
   many.FillN(3, x, w);
   none.FillN(3, x, w);
   told(many);
   told(none);
   TH1::StatOverflows();
   none.SetStatOverflows(TH1::kIgnore);
   none.Fill(8);
   told(none);
   TH1::StatOverflows(false);
}
