// The TH2Poly of th2poly_drawn.root, as ROOT 6.40.04 writes them: run by root -b -q th2poly_drawn.C.
void th2poly_drawn() {
   TFile file("th2poly_drawn.root", "RECREATE", "", 101);
   TH2Poly plain("plain", "t;across;up", 4, 0, 4, 5, 0, 4);
   double x[] = {0, 2, 2, 0}, y[] = {0, 0, 2, 2}, tx[] = {2, 4, 3}, ty[] = {0, 0, 2};
   plain.AddBin(4, x, y);
   plain.AddBin(2, 2, 4, 4);
   TGraph *triangle = new TGraph(3, tx, ty);
   triangle->SetNameTitle("triangle", "three sides");
   plain.AddBin(triangle);
   plain.SetFillColor(3);
   plain.Fill(1, 1); plain.Fill(1, 1.5); plain.Fill(3, 3); plain.Fill(9, 9); plain.Fill(0.5, 3);
   plain.Write();
   TH2Poly islands("islands", "", 0, 10, 0, 10);
   TMultiGraph *pair = new TMultiGraph("pair", "two of them");
   double ax[] = {1, 3, 3, 1}, ay[] = {1, 1, 3, 3}, bx[] = {6, 8, 8, 6}, by[] = {6, 6, 8, 8};
   pair->Add(new TGraph(4, ax, ay)); pair->Add(new TGraph(4, bx, by));
   islands.AddBin(pair);
   islands.AddBin(4, 4, 5, 5);
   islands.Fill(2, 2, 2.5); islands.Fill(7, 7, 1.5); islands.Fill("pair", 2); islands.Fill(-1, 5, 3);
   islands.SetMaximum(20);
   islands.Write();
}
