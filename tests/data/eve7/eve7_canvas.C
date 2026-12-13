void eve7_canvas()
{
   TH1F h("h", "t", 12, 0, 1);
   h.SetDirectory(0);
   h.Fill(0.3);
   h.Fill(0.7, 2.5);
   double x[3] = {1, 2, 3}, y[3] = {2, 4, 7};
   TGraph g(3, x, y);
   TLine l(0, 0, 1, 1);
   TLatex t(0, 0, "abc");
   TCanvas c("c", "c", 400, 300);
   c.Range(0, 0, 2, 2);
   l.Draw();
   t.Draw();
   g.Draw("L");
   THStack s("s", "s");
   s.Add(&h);
   s.Add(&h, "hist");
   c.Add(&s, "nostack");
   printf("%s\n", TBufferJSON::ToJSON(&c, 3).Data());
}
