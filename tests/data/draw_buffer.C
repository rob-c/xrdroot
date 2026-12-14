// Draws past the axis TTree::Draw found from its estimate: which of them move it, and how far.
void say(const char *what)
{
   auto h = (TH1 *)gDirectory->Get("h");
   auto x = h->GetXaxis();
   auto y = h->GetYaxis();
   printf("%-20s x %d %.6g %.6g", what, x->GetNbins(), x->GetXmin(), x->GetXmax());
   if (h->GetDimension() > 1)
      printf(" y %d %.6g %.6g", y->GetNbins(), y->GetXmin(), y->GetXmax());
   else
      printf(" under %g over %g", h->GetBinContent(0), h->GetBinContent(x->GetNbins() + 1));
   printf(" entries %g mean %.6g\n", h->GetEntries(), h->GetMean());
}

void draw(TTree &t, const char *what, const char *expression, const char *cut, const char *option = "goff")
{
   t.Draw(expression, cut, option);
   say(what);
}

void draw_buffer()
{
   TTree t("t", "t");
   double x, r;
   t.Branch("x", &x);
   t.Branch("r", &r);
   for (int i = 0; i < 3000; i++) {
      x = i;
      r = i < 10 ? i : (i * 7919 % 1013 - 506) * (1 + i / 500);
      t.Fill();
   }
   draw(t, "first", "x>>h", "x<100");
   draw(t, "then added", "x>>+h", "x>=100");
   gDirectory->Get("h")->Delete();
   t.SetEstimate(10);
   for (int size : {1000, 100, 7, 0}) {
      TH1::SetDefaultBufferSize(size);
      for (int n : {12, 66, 67, 100, 101, 666, 667, 1000, 1001}) {
         const char *cut = Form("x<%d", n);
         TString what = Form("%d of %d", n, size);
         draw(t, what + " 1d", "x>>h", cut);
         gDirectory->Get("h")->Delete();
         draw(t, what + " 2d", "r:x>>h", cut);
         gDirectory->Get("h")->Delete();
         draw(t, what + " prof", "x:x>>h", cut, "prof goff");
         gDirectory->Get("h")->Delete();
         draw(t, what + " prof2d", "x:r:x>>h", cut, "prof goff");
         gDirectory->Get("h")->Delete();
      }
   }
   TH1::SetDefaultBufferSize(1000);
   const char *odd[] = {"r", "x==3 ? TMath::Sqrt(-1) : x", "x==20 ? TMath::Sqrt(-1) : x", "x==1200 ? TMath::Sqrt(-1) : x",
                        "x==20 ? pow(0,-1) : r", "x<10 ? x : TMath::Sqrt(-1)"};
   for (auto expression : odd)
      for (int n : {1000, 1001, 1500, 3000}) {
         draw(t, Form("%d", n), Form("%s>>h", expression), Form("x<%d", n));
         gDirectory->Get("h")->Delete();
      }
}
