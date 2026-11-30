// Builds a real ROOT TFoam and prints its events exactly, for PyFoam to match.
// The density is a product of coordinates only: no libm call, nothing a
// compiler can fuse, so the numbers are the same bits in C++ and in NumPy.
#include "TFoam.h"
#include "TRandom3.h"
#include <cstdio>

class ProdDistr : public TFoamIntegrand {
public:
   Double_t Density(Int_t /*ndim*/, Double_t *x) override
   {
      return x[0] * x[0] * x[1];
   }
};

void buildfoam(const char *outname, int seed)
{
   auto *foam = new TFoam("FoamX");
   foam->SetkDim(2);
   foam->SetnCells(200);
   foam->SetnSampl(200);
   foam->SetnBin(8);
   foam->SetEvPerBin(25);
   foam->SetOptDrive(2);
   foam->SetOptRej(1);
   foam->SetChat(0);
   foam->SetRho(new ProdDistr());
   foam->SetPseRan(new TRandom3(seed));
   foam->Initialize();
   FILE *out = fopen(outname, "w");
   Double_t prime = 0.0, mcresult = 0.0, mcerror = 0.0;
   foam->GetPrimary(prime);
   fprintf(out, "primary %.17g\n", prime);
   Double_t v[2];
   for (int i = 0; i < 100; i++) {
      foam->MakeEvent();
      foam->GetMCvect(v);
      Double_t wt = 0.0;
      foam->GetMCwt(wt);
      fprintf(out, "event %.17g %.17g %.17g\n", v[0], v[1], wt);
   }
   foam->GetIntegMC(mcresult, mcerror);
   fprintf(out, "integmc %.17g %.17g\n", mcresult, mcerror);
   fclose(out);
}
