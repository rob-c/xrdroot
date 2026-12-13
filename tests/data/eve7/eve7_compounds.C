#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveCompound.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REveScalableStraightLineSet.hxx>
#include <ROOT/REveBox.hxx>
#include <ROOT/REveLine.hxx>
using namespace ROOT::Experimental;
void eve7_compounds()
{
   auto m = REveManager::Create();
   auto c = new REveCompound("c");
   c->OpenCompound();
   m->GetEventScene()->AddElement(c);
   auto a = new REveElement("a");
   auto b = new REveLine("b");
   c->AddElement(a);
   c->AddElement(b);
   c->CloseCompound();
   auto d = new REveLine("d");
   c->AddElement(d);
   printf("csc %d %d %d %d\n", c->TestCSCBits(1), c->TestCSCBits(2), c->TestCSCBits(0xff), b->TestCSCBits(0xff));
   c->SetMainTransparency(30);
   printf("matching none %d %d %d %d\n", c->GetMainTransparency(), a->GetMainTransparency(), b->GetMainTransparency(),
          d->GetMainTransparency());
   c->CSCApplyMainTransparencyToMatchingChildren();
   c->SetMainTransparency(0);
   c->SetMainTransparency(40);
   printf("matching %d %d %d %d\n", c->GetMainTransparency(), a->GetMainTransparency(), b->GetMainTransparency(),
          d->GetMainTransparency());
   printf("master %s %s %s\n", a->GetSelectionMaster()->GetCName(), b->GetSelectionMaster()->GetCName(),
          d->GetSelectionMaster()->GetCName());
   REveElement::Set_t s;
   c->FillImpliedSelectedSet(s, {});
   printf("%d implied\n", (int)s.size());
   auto u = new REveScalableStraightLineSet;
   u->SetScaleCenter(1, 2, 3);
   u->AddLine(1, 2, 3, 10, 20, 30);
   auto k = u->AddMarker(0, .5);
   printf("scale %g %g %g\n", k->fV[0], k->fV[1], k->fV[2]);
   for (double x : {2., 3., .5}) {
      u->SetScale(x);
      auto l = (REveStraightLineSet::Line_t *)u->GetLinePlex().Atom(0);
      printf("scale %g marker %g %g %g line %g %g %g\n", u->GetScale(), k->fV[0], k->fV[1], k->fV[2], l->fV2[0],
             l->fV2[1], l->fV2[2]);
   }
   auto show = [&](REveBox *b) {
      for (int i = 0; i < 8; i++)
         printf("(%g %g %g)", b->GetVertex(i)[0], b->GetVertex(i)[1], b->GetVertex(i)[2]);
      puts("");
   };
   float v[24] = {-10, -10, -10, -10, 10, -10, 10, 10, -10, 10, -10, -10,
                  -10, -10, 10,  -10, 10, 10,  10, 10, 10,  10, -10, 14};
   auto w = new REveBox;
   w->SetVertices(v);
   show(w);
   w->SetVertex(0, -12, -11, -9);
   show(w);
   float r[24];
   for (int i = 0; i < 8; i++)
      for (int j = 0; j < 3; j++)
         r[3 * i + j] = v[3 * ((8 - i) % 4 + 4 * (i / 4)) + j];
   w->SetVertices(r);
   show(w);
   for (int i = 0; i < 24; i++)
      printf("%g ", r[i]);
   puts("");
   REveShape::CheckAndFixBoxOrientationFv((float (*)[3])r);
   for (int i = 0; i < 24; i++)
      printf("%g ", r[i]);
   puts("");
}
