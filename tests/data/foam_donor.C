// Writes the two foams the tests read ROOT's own bytes from:
//     root -b -q -l foam_donor.C
// foam-6.40.root holds a small foam, built and sampled, so every member ROOT streams has
// something in it; foam-unbuilt-6.40.root one written before Initialize, which has settings
// and no arrays.
#include "TFile.h"
#include "TFoam.h"
#include "TRandom3.h"

Double_t Slope(Int_t, Double_t *x) { return x[0] * x[0] * x[1]; }

void built()
{
   TFile file("foam-6.40.root", "RECREATE");
   TRandom3 random(4357);
   TFoam foam("FoamX");
   foam.SetkDim(2);
   foam.SetnCells(6);
   foam.SetnSampl(20);
   foam.SetChat(0);
   foam.SetRhoInt(Slope);
   foam.SetPseRan(&random);
   foam.Initialize();
   for (Int_t event = 0; event < 5; ++event) foam.MakeEvent();
   foam.Write("FoamX");
   file.Close();
}

void unbuilt()
{
   TFile file("foam-unbuilt-6.40.root", "RECREATE");
   TFoam foam("FoamX");
   foam.SetkDim(2);
   foam.SetnCells(50);
   foam.SetChat(0);
   foam.Write("FoamX");
   file.Close();
}

void foam_donor()
{
   built();
   unbuilt();
}
