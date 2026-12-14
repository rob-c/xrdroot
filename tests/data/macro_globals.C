// The lines a macro has run read and write its own variables, as ROOT 6.40 printed them.
#include <vector>
Bool_t bRun = kTRUE;
int n = 1;
static float f = 2.5;
double v[3] = {1, 2, 3};
std::vector<int> w{1, 2};
TH1F *h = nullptr;
unsigned char c = 250;
TString name("a");
const int k = 3;
int twice(int x) { return 2 * x + n; }
void macro_globals() {
   h = new TH1F("hist", "t", 10, 0, 1);
   gROOT->ProcessLine("bRun=kFALSE;");
   gROOT->ProcessLine("n += 5;");
   printf("%d %d\n", (int)bRun, n);
   gROOT->ProcessLine("n = 7.9;");
   printf("%d\n", n);
   gROOT->ProcessLine("n++; n *= twice(2);");
   printf("%d\n", n);
   gROOT->ProcessLine("f = 0.1; printf(\"%.10f %d\\n\", f, n / 5);");
   printf("%.10f\n", f);
   gROOT->ProcessLine("v[1] = 9; w.push_back(n); c += 10; name += \"bc\"; ");
   printf("%g %d %d %s %d\n", v[1], (int)w.size(), (int)c, name.Data(), k);
   gROOT->ProcessLine("h->Fill(0.5); h->SetTitle(\"changed\");");
   printf("%g %s\n", h->GetEntries(), h->GetTitle());
   gROOT->ProcessLine("h = nullptr;");
   printf("%d\n", h == nullptr);
   printf("%d\n", n);
   printf("%d\n", (int)gROOT->ProcessLine("n;"));
}
