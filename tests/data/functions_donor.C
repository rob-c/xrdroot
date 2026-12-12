// Writes functions-6.40.root, the donor of the TF2 and TF3 layouts:
//     root -b -q -l functions_donor.C
// A formula of two and of three variables, with parameters, a range and contour levels.
#include "TF2.h"
#include "TF3.h"
#include "TFile.h"

void functions_donor()
{
   TFile file("functions-6.40.root", "RECREATE");
   TF2 two("two", "[0]/x+[1]*y^2", 1., 3., -1., 2.);
   two.SetParameters(1., 0.2);
   two.SetContour(3);
   two.Write();
   TF3 three("three", "[0]*x*y+z", 0., 1., 0., 2., 0., 3.);
   three.SetParameter(0, 2.);
   three.Write();
   file.Close();
}
