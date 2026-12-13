#include <ROOT/REveManager.hxx>
#include <ROOT/REveSelection.hxx>
void eve7_pick_rules()
{
   auto m = ROOT::Experimental::REveManager::Create();
   for (int i : m->GetSelection()->RefPickToSelect())
      printf("%d ", i);
   puts("");
   for (int i : m->GetHighlight()->RefPickToSelect())
      printf("%d ", i);
   puts("");
   ROOT::Experimental::REveSelection s;
   for (int i : s.RefPickToSelect())
      printf("%d ", i);
   puts("");
}
