#include <ROOT/REveManager.hxx>
#include <ROOT/REveShape.hxx>
#include <TRandom.h>
using namespace ROOT::Experimental;
void eve7_box_corners()
{
   REveManager::Create();
   TRandom r(3);
   for (int k = 0; k < 12; k++) {
      float v[8][3] = {{0, 0, 0}, {0, 1, 0}, {1, 1, 0}, {1, 0, 0}, {0, 0, 1}, {0, 1, 1}, {1, 1, 1}, {1, 0, 1}};
      double s[3] = {r.Uniform() < .5 ? -1. : 2., r.Uniform() < .5 ? -1. : 2., r.Uniform() < .5 ? -1. : 2.};
      if (k > 9)
         s[2] = 0;
      float w[8][3];
      for (int i = 0; i < 8; i++)
         for (int j = 0; j < 3; j++)
            w[i][j] = v[i][j] * s[j];
      printf("%g %g %g:", s[0], s[1], s[2]);
      REveShape::CheckAndFixBoxOrientationFv(w);
      for (int i : {1, 3, 5, 7})
         printf(" (%g %g %g)", w[i][0], w[i][1], w[i][2]);
      puts("");
   }
}
