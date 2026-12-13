double gap(double *x, double *p) { if (x[0] > 1 && x[0] < 2) { TF1::RejectPoint(); return 0; } return p[0] * x[0]; }
double plane(double *x, double *p) { return x[0] + 10 * x[1]; }
void show(const char *what, TH1 &h) {
   printf("%s", what); for (int i = 0; i < h.GetNcells(); i++) printf(" %.9g", h.GetBinContent(i));
   double s[11] = {0}; h.GetStats(s); printf(" | %g %.6g %.6g %g %g\n", s[0], s[1], s[2], h.GetEntries(), h.GetMaximumStored());
}
void addf() {
   TF1 line("line", "x*x/7", 0.6, 3.4); TF1 code("code", gap, 0, 4, 1); code.SetParameter(0, 3);
   TH1F f("f", "", 4, 0, 4); f.Fill(1.5, 0.1); f.SetMaximum(5); f.Add(&line, 0.3); show("f", f); f.Add(&line, 0.3, "I"); show("fI", f);
   f.Add(&code, 1.1); show("code", f);
   TH1D d("d", "", 4, 0, 4); d.Add(&line); show("d", d);
   TH1C c("c", "", 4, 0, 4); c.Add(&code, 20.); show("c", c); c.AddBinContent(4, 300.7); c.AddBinContent(1, -2.9); show("c", c);
   TH1I n("n", "", 4, 0, 4); n.Add(&code, 1.9); show("n", n);
   TF2 p("p", plane, 0, 3, 0, 1.2, 0); TF2 q("q", "x*y/3", 0.6, 3, 0, 2);
   TH2F two("two", "", 3, 0, 3, 2, 0, 2); two.Add(&p, 0.1); show("two", two); two.Add(&q, 0.1, "I"); show("two", two);
   TF1 g("g", "gaus", 0, 4); g.SetParameters(2, 2, 0.5); g.SetNormalized(true); TH1D u("u", "", 4, 0, 4); u.Add(&g); show("u", u);
   f.Eval(&line, "a"); show("eval", f);
   TF3 r("r", "x+y*z", 0, 1, 0, 2, 0, 2); TH3F three("three", "", 1, 0, 1, 2, 0, 2, 2, 0, 2); three.Add(&r, 0.1); show("three", three);
}
