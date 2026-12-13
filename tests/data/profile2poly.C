// What a TProfile2Poly answers: its bins and regions, shown as means and as spreads, and merged.
void shown(TProfile2Poly &p)
{
   for (int bin : {1, 2, 3, -4, -5})
      printf("%g(%g) ", p.GetBinContent(bin), p.GetBinError(bin));
   printf("\n");
}

void moments(TProfile2Poly &p)
{
   double s[9];
   p.GetStats(s);
   for (int i = 0; i < 9; i++)
      printf("%g ", s[i]);
   printf("| %g %g %g\n", p.GetEntries(), p.GetMean(1), p.GetMean(2));
}

void boxes(TH2Poly &p)
{
   for (int i = 0; i < 3; i++)
      p.AddBin(i * 2., 0., i * 2. + 2, 2.);
}

void merging(TProfile2Poly &p)
{
   TProfile2Poly q, other;
   boxes(q);
   other.AddBin(0., 0., 1., 1.);
   std::vector<TProfile2Poly *> twice{&p, &p}, none, odd{&p, &other};
   printf("%lld\n", q.Merge(twice));
   shown(q);
   moments(q);
   q.SetContentToError();
   shown(q);
   q.SetContentToAverage();
   shown(q);
   printf("%lld\n", q.Merge(none));
   printf("%lld\n", q.Merge(odd));
}

void profile2poly()
{
   TProfile2Poly p;
   TH2Poly h;
   boxes(p);
   boxes(h);
   for (int i = -1; i < 4; i++)
      printf("%d %d %d\n", i, h.IsInsideBin(i, 2.5, 1), p.IsInsideBin(i, 2.5, 1));
   for (int i = 0; i < 6; i++)
      printf("%d ", p.Fill(i % 3 * 2 + 1, 1, 1 << i));
   printf("%d %d %d\n", p.Fill(1, 1, 3, .5), p.Fill(-5, 1, 7), p.Fill(-5, 1, 9));
   shown(p);
   moments(p);
   p.SetContentToError();
   shown(p);
   p.Fill(3, 1, 5);
   shown(p);
   merging(p);
   printf("%g %g %g %g\n", p.GetBinEntriesW2(1), p.GetBinEntriesVW(1), p.GetBinEntriesWV2(1), p.GetBinEntries(1));
   p.PrintOverflowRegions();
   p.Reset();
   printf("%g %g %g\n", p.GetBinContent(1), p.GetBinEntries(1), p.GetBinContent(-5));
   moments(p);
   TProfile2Poly bare("bare", "bare", 0, 1, 0, 1);
   printf("%d ", bare.Fill(.5, .5, 2));
   moments(bare);
   bare.PrintOverflowRegions();
   h.Fill(3, 1, 2);
   h.Fill(5, 1.5);
   double s[7];
   h.GetStats(s);
   printf("%g %g %g\n", s[0], s[1], s[6]);
}
