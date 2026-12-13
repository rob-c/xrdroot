#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveCompound.hxx>
using namespace ROOT::Experimental;
void eve7_picks()
{
   auto m = REveManager::Create();
   auto s = m->GetHighlight();
   auto p = new REvePointSet("P", "title P");
   m->GetEventScene()->AddElement(p);
   auto q = new REvePointSet("Q", "");
   m->GetEventScene()->AddElement(q);
   auto e = new REveElement("E", "title E");
   m->GetEventScene()->AddElement(e);
   for (REveElement *x : {(REveElement *)p, (REveElement *)q, e})
      for (int k = 0; k < 4; k++) {
         std::set<int> i;
         if (k & 1)
            i = {3, 5, 1};
         bool sec = k & 2;
         s->NewElementPicked(x->GetElementId(), false, sec, i);
         pointed(Form("%s %d hl", x->GetCName(), k));
         m->GetSelection()->NewElementPicked(x->GetElementId(), false, sec, i);
         chosen("sel");
         s->ClearSelection();
         m->GetSelection()->ClearSelection();
      }
}
