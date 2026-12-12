// Writes splines-6.40.root, the donor of the TSpline3 and TSpline5 layouts:
//     root -b -q -l splines_donor.C
#include "TFile.h"
#include "TSpline.h"

void splines_donor()
{
   double x[] = {0., 1., 2.5, 4.}, y[] = {1., 3., 2., 5.};
   TFile file("splines-6.40.root", "RECREATE");
   TSpline3 cubic("cubic", x, y, 4);
   cubic.SetLineColor(2);
   cubic.Write("cubic");
   TSpline5 quintic("quintic", x, y, 4);
   quintic.Write("quintic");
   TSpline3 even("even", 0., 3., y, 4, "b1e1", 0.5, -1.);
   even.Write("even");
   file.Close();
}
