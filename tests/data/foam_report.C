// A foam built, sampled and finalized by a macro, as foam_kanwa.C and foam_demo.C do it:
// the density a plain function handed to SetRhoInt, the events read into an array, and
// what the generation amounted to read through references. ROOT 6.40.04 printed
// foam-report-6.40.txt from it. The density is a product of coordinates only - no libm
// call, nothing a compiler can fuse - so the same digits come out on every machine.
#include "Riostream.h"
#include "TFoam.h"
#include "TFoamIntegrand.h"
#include "TRandom3.h"

Double_t Slope(Int_t /*nDim*/, Double_t *x)
{
   return x[0] * x[0] * x[1];
}

void foam_report()
{
   TRandom3 *PseRan = new TRandom3();
   PseRan->SetSeed(4357);
   TFoam *FoamX = new TFoam("FoamX");
   cout << "version " << FoamX->GetVersion() << ", " << FoamX->GetTitle() << endl;
   FoamX->SetkDim(2);
   FoamX->SetnCells(200);
   FoamX->SetRhoInt(Slope);
   FoamX->SetPseRan(PseRan);
   FoamX->Initialize();
   Double_t MCvect[2];
   for (long loop = 0; loop < 2000; loop++) {
      FoamX->MakeEvent();
      FoamX->GetMCvect(MCvect);
      if (loop < 5)
         cout << "(x,y) =  ( " << MCvect[0] << ", " << MCvect[1] << " )" << endl;
   }
   Double_t IntNorm, Errel, MCresult, MCerror, AveWt, WtMax, Sigma, MCwt, Prime;
   FoamX->Finalize(IntNorm, Errel);
   FoamX->GetIntegMC(MCresult, MCerror);
   FoamX->GetWtParams(0.0005, AveWt, WtMax, Sigma);
   FoamX->GetMCwt(MCwt);
   FoamX->GetPrimary(Prime);
   cout << " IntNorm= " << IntNorm << " +- " << Errel << endl;
   cout << " MCresult= " << MCresult << " +- " << MCerror << endl;
   cout << " AveWt= " << AveWt << " WtMax= " << WtMax << " Sigma= " << Sigma << endl;
   cout << " MCwt= " << MCwt << " Prime= " << Prime << " nCalls= " << FoamX->GetnCalls() << endl;
   cout << std::setprecision(17) << MCresult << " " << MCerror << " " << Sigma << endl;
}
