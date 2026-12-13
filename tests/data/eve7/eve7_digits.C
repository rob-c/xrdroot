// What ROOT 6.40 tells a page of sets of boxes, cones and hexagons, and of the palettes that colour them.
#include <ROOT/REveManager.hxx>
#include <ROOT/REveBoxSet.hxx>
#include <ROOT/REveRGBAPalette.hxx>
#include <ROOT/REveFrameBox.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REveTrans.hxx>
#include <TNamed.h>
#include <cstdio>
#include <set>
using namespace ROOT::Experimental;

void eve7_digits()
{
   auto m = REveManager::Create();
   auto s = m->GetEventScene();
   float corners[24] = {-1, -1, -1, -1, 1, -1, 1, 1, -1, 1, -1, -1, -1, -1, 1, -1, 1, 1, 1, 1, 1, 1, -1, 2};

   auto pal = new REveRGBAPalette(0, 130);
   pal->SetMin(80);
   auto a = new REveBoxSet("free");
   a->SetPalette(pal);
   a->Reset(REveBoxSet::kBT_FreeBox, kFALSE, 64);
   for (int v : {0, 79, 80, 81, 99, 104, 113, 120, 129, 130, 131, 200}) {
      a->AddFreeBox(corners);
      a->DigitValue(v);
   }
   a->RefitPlex();
   s->AddElement(a);

   auto pal2 = new REveRGBAPalette(0, 100, false);
   pal2->SetLimitsScaleMinMax(0, 10);
   pal2->SetUnderflowAction(1);
   pal2->SetOverflowAction(3);
   pal2->SetOverColor(kRed);
   auto a2 = new REveBoxSet("limited");
   a2->SetPalette(pal2);
   a2->Reset(REveBoxSet::kBT_FreeBox, kFALSE, 64);
   pal2->SetMinMax(2, 8);
   for (int v = -2; v < 14; v++) {
      a2->AddFreeBox(corners);
      a2->DigitValue(v);
      if (v == 3)
         a2->DigitId(new TNamed("three", ""));
   }
   s->AddElement(a2);

   auto b = new REveBoxSet("scaled");
   b->Reset(REveBoxSet::kBT_InstancedScaled, kTRUE, 64);
   b->AddInstanceScaled(1, 2, 3, .5, .6, .7);
   b->DigitColor(10, 20, 30, 40);
   b->AddInstanceScaled(-1, -2, -3, .1, .2, .3);
   b->DigitColor(kBlue);
   b->AddInstanceScaled(0, 0, 0, 1, 1, 1);
   b->DigitColor(kBlue, 30);
   b->RefMainTrans().SetPos(1, 2, 3);
   s->AddElement(b);

   auto c = new REveBoxSet("single");
   c->UseSingleColor();
   c->SetMainColorPtr(new Color_t);
   c->SetMainColor(kRed);
   c->SetMainTransparency(50);
   c->Reset(REveBoxSet::kBT_InstancedScaled, kFALSE, 64);
   c->AddInstanceScaled(1, 2, 3, .5, .6, .7);
   s->AddElement(c);

   auto d = new REveBoxSet("fixed");
   d->UseSingleColor();
   d->Reset(REveBoxSet::kBT_Instanced, kFALSE, 64);
   d->SetDefWidth(2);
   d->SetDefHeight(3);
   d->SetDefDepth(4);
   d->AddInstance(1, 2, 3);
   d->AddInstance(4, 5, 6);
   s->AddElement(d);

   auto e = new REveBoxSet("hexagons");
   e->Reset(REveBoxSet::kBT_InstancedScaledRotated, kTRUE, 64);
   e->AddHex(REveVector(1, 2, 3), .5, 30, 2);
   e->DigitColor(1, 2, 3);
   e->AddHex(REveVector(1, -2, 3), 1.5, 0, 1);
   e->DigitColor(kGreen);
   e->SetShape(REveBoxSet::kHex);
   s->AddElement(e);

   auto f = new REveBoxSet("cones");
   f->Reset(REveBoxSet::kBT_InstancedScaledRotated, kTRUE, 64);
   f->AddCone(REveVector(1, 2, 3), REveVector(1, 1, 2), .5);
   f->DigitColor(kRed);
   f->AddEllipticCone(REveVector(1, 2, 3), REveVector(-3, 1, 0), .5, .25, 40);
   f->DigitColor(kRed);
   f->AddCone(REveVector(1, 2, 3), REveVector(0, 0, -2), .5);
   f->DigitColor(kRed);
   f->AddCone(REveVector(1, 2, 3), REveVector(0, 0, 2), .5);
   f->AddCone(REveVector(0, 0, 0), REveVector(2, 0, 0), .5);
   f->AddCone(REveVector(0, 0, 0), REveVector(0, 2, 0), .5);
   f->SetShape(REveBoxSet::kCone);
   f->SetDrawConeCap(true);
   s->AddElement(f);

   auto g = new REveBoxSet("any");
   g->Reset(REveBoxSet::kBT_InstancedScaledRotated, kTRUE, 64);
   REveTrans t;
   t.RotatePF(1, 2, .5);
   t.Scale(1, 2, 3);
   t.SetPos(1, 2, 3);
   float arr[16];
   for (int i = 0; i < 16; i++)
      arr[i] = t.Array()[i];
   g->AddInstanceMat4(arr);
   g->DigitColor(255, 0, 0, 100);
   s->AddElement(g);

   s->AddElement(new REveBoxSet("empty"));
   s->AddElement(pal);
   s->AddElement(pal2);

   auto p = new REveBoxSet("parts");
   p->Reset(REveBoxSet::kBT_Instanced, kTRUE, 64);
   for (int i = 0; i < 4; i++) {
      p->AddInstance(i, 0, 0);
      if (i != 1)
         p->DigitColor(kRed);
   }
   p->SetAlwaysSecSelect(true);
   p->SetPickable(true);
   s->AddElement(p);
   std::set<int> some{0, 2, 3};
   m->GetSelection()->NewElementPicked(p->GetElementId(), false, true, some);
   printf("%s|\n", p->GetHighlightTooltip(some).c_str());
   std::set<int> one{2};
   printf("%s|\n", p->GetHighlightTooltip(one).c_str());
   m->Show();

   printf("pal %d %d %d %d\n", pal->GetMinVal(), pal->GetMaxVal(), pal->GetLowLimit(), pal->GetHighLimit());
   for (int i : {0, 79, 80, 81, 90, 105, 120, 129, 130, 131}) {
      auto q = pal->ColorFromValue(i);
      printf("%d: %d %d %d %d visible %d\n", i, q[0], q[1], q[2], q[3], pal->WithinVisibleRange(i));
   }
   int low = 0, high = 0;
   a->ScanMinMaxValues(low, high);
   printf("range %d %d\n", low, high);
}
