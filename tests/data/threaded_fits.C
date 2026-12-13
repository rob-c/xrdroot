// Fits under implicit multithreading, whose last digits show the points summed in a piece for
// each thread: data/threaded_fits.txt is what ROOT 6.40.04 printed on arm64.
void threaded_fits()
{
   for (int threads : {0, 1, 2, 3, 4}) {
      if (threads)
         ROOT::EnableImplicitMT(threads);
      TH1D h("h", "", 30, 105, 160);
      for (int i = 1; i <= 30; i++) {
         h.SetBinContent(i, 5400 - 150 * i + (i * 37 % 11) * 9);
         h.SetBinError(i, 60 - i);
      }
      TF1 shape("shape", "[0]+[1]*x+[2]*x^2+[3]*x^3", 105, 160);
      auto r = h.Fit(&shape, "NQS", "", 105, 160);
      printf("%d %.17g %.17g %.17g\n", (int)ROOT::GetThreadPoolSize(), r->Edm(), r->MinFcnValue(), shape.GetParameter(2));
      if (threads)
         ROOT::DisableImplicitMT();
   }
}
