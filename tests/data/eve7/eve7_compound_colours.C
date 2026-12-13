#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveCompound.hxx>
#include <ROOT/REveLine.hxx>
using namespace ROOT::Experimental;
void eve7_compound_colours()
{
   auto m = REveManager::Create();
   for (int k = 0; k < 32; k++) {
      bool dc = k & 1, dt = k & 2;
      auto c = new REveCompound("c", "", dc, dt);
      c->OpenCompound();
      m->GetEventScene()->AddElement(c);
      auto a = new REveLine("a");
      auto b = new REveLine("b");
      a->SetMainColor(0);
      b->SetMainColor(3);
      b->SetMainTransparency(9);
      c->AddElement(a);
      c->AddElement(b);
      c->CloseCompound();
      auto d = new REveLine("d");
      d->SetMainColor(0);
      c->AddElement(d);
      if (k & 4) {
         c->CSCApplyMainColorToAllChildren();
         c->CSCApplyMainTransparencyToAllChildren();
      }
      if (k & 8) {
         c->CSCApplyMainColorToMatchingChildren();
         c->CSCApplyMainTransparencyToMatchingChildren();
      }
      if (k & 16) {
         auto e = (REveElement *)c;
         e->SetMainColor(1);
         e->SetMainTransparency(7);
      }
      c->SetMainTransparency(30);
      c->SetMainColor(5);
      printf("%2d  has %d color %d: %d %d %d   trans %d: %d %d %d\n", k, c->HasMainColor(), c->GetMainColor(),
             a->GetMainColor(), b->GetMainColor(), d->GetMainColor(), c->GetMainTransparency(),
             a->GetMainTransparency(), b->GetMainTransparency(), d->GetMainTransparency());
   }
}
