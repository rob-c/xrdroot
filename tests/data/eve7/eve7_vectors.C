// Vectors of three numbers, four and two, in single precision and in double.
#include <ROOT/REveManager.hxx>
#include <ROOT/REveVector.hxx>
#include <cstdio>

using namespace ROOT::Experimental;

template <typename V>
void of_three(const char *kind)
{
   V a(3, 4, 12), b(0.1, -0.2, 0.3), none, beam(0, 0, -2), still(b);
   printf("%s %.9g %.9g %.9g\n", kind, b.fX, b.fY, b.fZ);
   printf("sizes %.9g %.9g %.9g %.9g %.9g\n", a.Mag(), a.Mag2(), a.Perp(), a.Perp2(), b.R());
   printf("ways %.7g %.7g %.7g %.7g\n", b.Phi(), b.Theta(), b.CosTheta(), b.Eta());
   printf("of none %g %g %g, along the beam %g\n", none.Phi(), none.Theta(), none.CosTheta(), beam.Eta());
   beam.NegateXYZ();
   printf("the other way %g\n", beam.Eta());
   printf("products %.9g, distances %.9g %.9g\n", a.Dot(b), a.Distance(b), a.SquareDistance(b));
   V across = a.Cross(b), sum = a + b, less = a - b, more = b + b;
   across.Dump();
   sum.Dump();
   less.Dump();
   more.Dump();
   a += b;
   a.Dump();
   a -= b;
   a *= 0.5;
   a.Dump();
   still.Sub(a, b);
   still.Dump();
   still.Mult(b, 3);
   still.Dump();
   printf("it was %.7g", a.Normalize());
   printf(" and is %.7g", a.Normalize(5));
   printf(" and is %.7g, none is %g\n", a.Mag(), none.Normalize());
   for (auto one : {V(1, 2, 3), V(3, 2, 1), V(2, 3, 1), V(2, 1, 3), V(1, 3, 2), V(3, 1, 2), V(1, 1, 1), V(0, 0, 2)}) {
      V first, second;
      one.OrthoNormBase(first, second);
      one.Orthogonal().Dump();
      first.Dump();
      second.Dump();
   }
   a.Set(1, 2, 3);
   a[1] = 7;
   printf("%g %g %g, %d %d\n", a[0], a[1], a.Arr()[2], a.IsZero(), none.IsZero());
}

template <typename V>
void of_four(const char *kind)
{
   V a(1, 2, 3, 4), b(1, 2, 3), none, other(a);
   printf("%s %g %g %g %g, %g, %g, %g\n", kind, a.fX, a.fY, a.fZ, a.fT, b.fT, none.fT, other.fT);
   REveVectorF place(5, 6, 7);
   V at(place), when(place, 8);
   printf("%g %g, %g %g\n", at.fX, at.fT, when.fZ, when.fT);
   a += when;
   a *= 2;
   a -= b;
   printf("%g %g %g %g\n", a.fX, a.fY, a.fZ, a.fT);
}

template <typename V>
void of_two(const char *kind)
{
   V a(3, 4), b(0.1, -0.2), none;
   printf("%s %.9g %.9g %.9g %.9g\n", kind, b.fX, b.fY, a.Mag(), b.Mag2());
   printf("%.7g %.9g %.9g %.9g %.9g\n", b.Phi(), a.Dot(b), a.Cross(b), a.Distance(b), a.SquareDistance(b));
   a += b;
   printf("%.7g %.7g\n", a.fX, a.fY);
   a -= b;
   a *= 2;
   a.NegateXY();
   printf("%.7g %.7g\n", a[0], a[1]);
   a.Normalize();
   printf("%.7g %.7g\n", a[0], a[1]);
   a.Normalize(10);
   printf("%.7g %.7g\n", a[0], a[1]);
   none.Set(1, 2);
   a.Sub(none, b);
   printf("%.7g %.7g\n", a[0], a[1]);
   a.Mult(none, 3);
   printf("%.7g %.7g\n", a[0], a[1]);
}

void eve7_vectors()
{
   REveVectorF a(1, 2, 3);
   (a * 2.f).Dump();
   (2.f * a).Dump();
   of_three<REveVectorF>("F");
   of_three<REveVectorD>("D");
   of_four<REveVector4F>("4F");
   of_four<REveVector4D>("4D");
   of_two<REveVector2F>("2F");
   of_two<REveVector2D>("2D");
}
