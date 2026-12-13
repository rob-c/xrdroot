void eve7_objects()
{
   TH1F h("h", "t", 12, 0, 1);
   h.SetDirectory(0);
   h.Fill(0.3);
   h.Fill(0.7, 2.5);
   printf("%s\n", TBufferJSON::ToJSON(&h).Data());
   double x[3] = {1, 2, 3}, y[3] = {2, 4, 7};
   TGraph g(3, x, y);
   printf("%s\n", TBufferJSON::ToJSON(&g).Data());
   TH2D k("k", "t", 3, 0, 1, 3, 0, 1);
   k.SetDirectory(0);
   k.Fill(.1, .1);
   k.Sumw2();
   printf("%s\n", TBufferJSON::ToJSON(&k).Data());
   TGraphErrors e(3, x, y, x, y);
   printf("%s\n", TBufferJSON::ToJSON(&e).Data());

   TProfile p("p", "t", 3, 0, 1);
   p.SetDirectory(0);
   p.Fill(.2, 3);
   printf("%s\n", TBufferJSON::ToJSON(&p).Data());
}
