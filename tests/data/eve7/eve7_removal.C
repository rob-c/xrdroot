#include <ROOT/REveManager.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveLine.hxx>
#include <ROOT/REveCompound.hxx>
#include <ROOT/REveSelection.hxx>
using namespace ROOT::Experimental;
void show(REveElement *e, int d = 0)
{
   printf("%*s%d %s\n", 2 * d, "", e->GetElementId(), e->GetCName());
   for (auto &c : e->RefChildren())
      show(c, d + 1);
}
void eve7_removal()
{
   auto m = REveManager::Create();
   auto s = m->SpawnNewScene("P");
   auto g = new REveProjectionManager(REveProjection::kPT_RPhi);
   auto mk = [&](const char *n) {
      auto h = new REveElement(n);
      m->GetEventScene()->AddElement(h);
      auto c = new REveCompound("comp");
      h->AddElement(c);
      auto l = new REveLine("a");
      l->SetNextPoint(0, 0, 0);
      l->SetNextPoint(1, 1, 1);
      c->AddElement(l);
      auto l2 = new REveLine("b");
      h->AddElement(l2);
      g->ImportElements(h, s);
      return h;
   };
   auto A = mk("A");
   show(s);
   m->GetSelection()->NewElementPicked(A->FirstChild()->GetElementId(), false, false);
   A->DestroyElements();
   puts("DestroyElements");
   show(s);
   show(A);
   auto B = mk("B");
   B->AnnihilateElements();
   puts("AnnihilateElements");
   show(s);
   auto C = mk("C");
   C->Destroy();
   puts("Destroy");
   show(s);
   auto D = mk("D");
   D->FirstChild()->Annihilate();
   puts("Annihilate child");
   show(s);
   auto E = mk("E");
   E->FirstChild()->Destroy();
   puts("Destroy child");
   show(s);
   E->RemoveElement(E->FirstChild());
   puts("Remove child");
   show(s);
   s->DestroyElements();
   puts("scene emptied");
   show(s);
   show(m->GetEventScene());
}
