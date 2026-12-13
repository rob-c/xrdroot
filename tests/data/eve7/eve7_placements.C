#include <ROOT/REveManager.hxx>
#include <ROOT/REveElement.hxx>
#include <ROOT/REveTrans.hxx>
#include <ROOT/REveVector.hxx>
#include <ROOT/REvePathMark.hxx>
#include <TGeoMatrix.h>
#include <cstdio>
#include <cstring>
using namespace ROOT::Experimental;
static void say(const char *w, const REveTrans &t)
{
   printf("%-12s", w);
   for (int i = 0; i < 16; i++)
      printf(" %.5g", t.Array()[i] + 0.);
   puts("");
}
void eve7_placements()
{
   REveTrans t;
   say("new", t);
   t.SetPos(1, 2, 3);
   t.RotateLF(1, 2, 0.3);
   say("lf", t);
   t.RotatePF(2, 3, 0.4);
   say("pf", t);
   t.MoveLF(1, 5);
   t.MovePF(3, -2);
   t.Move3LF(1, 1, 1);
   t.Move3PF(2, 0, 1);
   say("moved", t);
   REveTrans u(t);
   u.Scale(2, 3, 4);
   say("scaled", u);
   double x, y, z;
   u.GetScale(x, y, z);
   printf("%g %g %g is %d %d\n", x, y, z, u.IsScale(), t.IsScale());
   REveTrans w(u);
   printf("%g\n", w.Unscale());
   say("unscaled", w);
   REveTrans v(u);
   v.Unscale(x, y, z);
   printf("%g %g %g\n", x, y, z);
   say("unscaled", v);
   u.SetScaleX(5);
   u.SetScaleY(6);
   u.SetScaleZ(7);
   say("scales", u);
   u.SetScale(1, 2, 3);
   say("setscale", u);
   u.SetRotByAngles(.1, .2, .3);
   say("angles", u);
   float a[3];
   u.GetRotAngles(a);
   printf("%.5f %.5f %.5f\n", a[0], a[1], a[2]);
   u.SetRotByAnyAngles(.1, .2, .3, "XzY");
   say("any", u);
   REveTrans i(t);
   double d = i.Invert();
   printf("det %g\n", d);
   say("inverse", i);
   i.MultRight(t);
   printf("%d\n", fabs(i.CM(0, 1)) < 1e-12 && fabs(i.CM(1, 1) - 1) < 1e-12);
   i.MultLeft(t);
   say("left", i);
   REveTrans m = t * i;
   say("times", m);
   REveVector p(1, 2, 3), q;
   t.MultiplyIP(p);
   printf("%.5g %.5g %.5g\n", p.fX, p.fY, p.fZ);
   t.RotateIP(p);
   printf("%.5g %.5g %.5g\n", p.fX, p.fY, p.fZ);
   {
      double in[3] = {1, 2, 3}, o[3];
      t.Multiply(in, o);
      printf("%.5g %.5g %.5g\n", o[0], o[1], o[2]);
      t.Multiply(in, o, 0);
      printf("%.5g %.5g %.5g\n", o[0], o[1], o[2]);
      t.MultiplyIP(in);
      t.RotateIP(in);
      printf("%.5g %.5g %.5g\n", in[0], in[1], in[2]);
   }
   TVector3 tv(1, 1, 1);
   t.MultiplyIP(tv);
   printf("%.5g %.5g %.5g\n", tv.X(), tv.Y(), tv.Z());
   TVector3 r = t.Rotate(tv);
   printf("%.5g %.5g %.5g\n", r.X(), r.Y(), r.Z());
   r = t.Multiply(tv);
   printf("%.5g %.5g %.5g\n", r.X(), r.Y(), r.Z());
   t.SetBaseVec(1, 0, 1, 0);
   t.SetBaseVec(2, TVector3(1, 0, 0));
   say("base", t);
   r = t.GetBaseVec(2);
   printf("%g %g %g\n", r.X(), r.Y(), r.Z());
   r = t.GetPos();
   printf("%g %g %g\n", r.X(), r.Y(), r.Z());
   t.OrtoNorm3();
   say("orto", t);
   t.TransposeRotationPart();
   say("turned", t);
   t.GetBaseVec(1, r);
   printf("%g %g %g\n", r.X(), r.Y(), r.Z());
   t.GetPos(x, y, z);
   printf("%g %g %g\n", x, y, z);
   t.Move(v, 1, 2);
   t.Move3(v, 1, 2, 3);
   t.Rotate(v, 1, 2, .1);
   say("by", t);
   t *= v;
   say("by", t);
   t.SetBaseVec(3, TVector3(1, 2, 3));
   double ps[3];
   t.GetPos(ps);
   printf("%g\n", ps[2]);
   t.SetPos(ps);
   t.SetPos(v);
   say("pos", t);
   REveTrans cp;
   cp = t;
   cp.SetTrans(v);
   say("copy", cp);
   printf("%g %g %g %g\n", t.ArrX()[0], t.ArrY()[0], t.ArrZ()[0], t.ArrT()[0]);
   t[3] = 5;
   printf("%g\n", t[3]);
   t.SetupRotation(1, 3, .5);
   say("rotation", t);
   REveVector f(0, 0, 1), to(1 / sqrt(2.), 1 / sqrt(2.), 0);
   t.SetupFromToVec(f, to);
   say("fromto", t);
   t.SetupFromToVec(f, REveVector(0, 0, -1));
   say("down", t);
   t.SetupFromToVec(REveVector(1, 0, 0), REveVector(-1, 0, 0));
   say("back", t);
   t.SetupFromToVec(f, f);
   say("same", t);
   t.SetupFromToVec(REveVector(0, .6, .8), REveVector(0, .8, .6));
   say("near", t);
   t.SetupFromToVec(f, REveVector(0, 0, 0));
   say("null", t);
   for (auto pat : {"ZyX", "xYz", "x", "XYZX", " X Y", "q"}) {
      t.SetRotByAnyAngles(.1, .2, .3, pat);
      say(pat, t);
   }
   t.UnitTrans();
   t.Scale(1, 2, 3);
   t.RotateLF(1, 2, .5);
   t.SetRotByAngles(.1, 1.5707963267948966, .3);
   say("pole", t);
   {
      REveTrans n;
      n.SetFromArray(t.Array());
      n.GetRotAngles(a);
   }
   printf("%.4f %.4f %.4f\n", a[0], a[1], a[2]);
   t.UnitTrans();
   t.SetupRotation(2, 2, .5);
   say("same axis", t);
   TGeoHMatrix h(TGeoTranslation(0, 0, 4));
   h.Multiply(new TGeoScale(1, 2, 3));
   h.RotateX(30);
   t.SetFrom(h);
   say("geo", t);
   TGeoHMatrix g;
   t.SetGeoHMatrix(g);
   printf("%g %g\n", g.GetTranslation()[1], g.GetTranslation()[2]);
   t.UnitTrans();
   say("unit", t);
   t.ZeroTrans();
   say("zero", t);
   t.UnitRot();
   say("unitrot", t);
   printf("%d %d\n", t.GetUseTrans(), t.GetEditTrans());
   t.SetUseTrans(false);
   printf("%d\n", t.GetUseTrans());
   t.Print();
   double arr[16];
   for (int k = 0; k < 16; k++)
      arr[k] = k;
   t.SetFromArray(arr);
   say("array", t);
   t.CM(1, 2) = 9;
   printf("%g %g\n", t.CM(1, 2), t(2, 3));
   REveElement::Set_t s;
   REveElement::List_t l;
   auto e = new REveElement("e");
   s.insert(e);
   l.push_back(e);
   printf("%d %d\n", (int)s.size(), (int)l.size());
}
