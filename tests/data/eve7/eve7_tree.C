// The tree of elements asked about itself: who is whose, what is shown, what was changed.
#include <ROOT/REveLine.hxx>
#include <ROOT/REveCompound.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REveTrans.hxx>
#include <ROOT/REveViewer.hxx>
#include <TPRegexp.h>
#include <cstdio>
#include <stdexcept>

using namespace ROOT::Experimental;

void shown(const char *what, REveElement *e)
{
   printf("%s: self %d children %d any %d all %d\n", what, e->GetRnrSelf(), e->GetRnrChildren(), e->GetRnrAnything(),
          e->GetRnrState());
}

void family(REveElement *top)
{
   auto a = new REveElement("alpha", "the first"), c = new REveElement("alpine");
   auto b = new REvePointSet("beta");
   printf("before: scene %d mother %d\n", a->HasScene(), a->HasMother());
   top->AddElement(a);
   top->AddElement(b);
   a->AddElement(c);
   printf("has %d %d, children %d %d, last %s\n", a->HasChild(c), a->HasChild(b), a->HasChildren(), top->NumChildren(),
          top->LastChild()->GetCName());
   printf("mother %s, has %d scene %d %s\n", c->GetMother()->GetCName(), c->HasMother(), c->HasScene(),
          c->GetScene()->GetCName());
   printf("find %s %s %d %d\n", top->FindChild("alpha")->GetCName(),
          top->FindChild("beta", TClass::GetClass("ROOT::Experimental::REvePointSet"))->GetCName(),
          top->FindChild("beta", TClass::GetClass("ROOT::Experimental::REveLine")) != nullptr,
          top->FindChild("nobody") != nullptr);
   TPRegexp al("^al");
   printf("by expression %s\n", top->FindChild(al)->GetCName());
   auto d = new REveElement("alpha");
   top->AddElement(d);
   REveElement::List_t found;
   printf("all %d", top->FindChildren(found, "alpha"));
   printf(" %d", top->FindChildren(found, al));
   printf(" %d", top->FindChildren(found, "beta", TClass::GetClass("ROOT::Experimental::REvePointSet")));
   printf(" held %d\n", (int)found.size());
   printf("title [%s] [%s]\n", a->GetCTitle(), b->GetTitle().c_str());
   a->SetNameTitle("omega", "the last");
   a->SetTitle("at last");
   printf("%s %s\n", a->GetName().c_str(), a->GetTitle().c_str());
   try {
      d->AddElement(c);
   } catch (std::exception &why) {
      printf("%s\n", why.what());
   }
   shown("omega", a);
   printf("%d", a->SetRnrSelf(false));
   printf("%d\n", a->SetRnrSelf(false));
   shown("no self", a);
   printf("%d", a->SetRnrChildren(false));
   printf("%d\n", a->SetRnrChildren(false));
   shown("no children", a);
   printf("%d", a->SetRnrSelfChildren(true, false));
   printf("%d\n", a->SetRnrSelfChildren(true, false));
   shown("self", a);
   printf("%d\n", a->SetRnrState(false));
   shown("state", a);
   printf("%d\n", a->SetRnrState(true));
   shown("state", a);
   top->EnableListElements(false, false);
   shown("disabled", a);
   shown("disabled", c);
   shown("itself", top);
   top->EnableListElements();
   shown("enabled", d);
   top->DisableListElements();
   shown("disabled", d);
   top->EnableListElements(true, true);
   a->SetPickableRecursively(true);
   printf("pickable %d %d %d\n", a->IsPickable(), c->IsPickable(), d->IsPickable());
   d->SetPickable(true);
   printf("pickable %d\n", d->IsPickable());
   c->SetSelectionMaster(b);
   printf("masters %s %s\n", c->GetSelectionMaster()->GetCName(), a->GetSelectionMaster()->GetCName());
   top->RemoveElement(d);
   printf("left %d\n", top->NumChildren());
   top->RemoveElements();
   printf("left %d\n", top->NumChildren());
}

void colours(REveElement *top)
{
   auto p = new REvePointSet("p");
   auto e = new REveElement("plain");
   top->AddElement(p);
   top->AddElement(e);
   printf("editable %d %d %d, %d\n", p->CanEditMainColor(), p->CanEditMainTransparency(), p->CanEditMainTrans(),
          e->CanEditMainColor());
   p->SetEditMainColor(false);
   p->SetEditMainTransparency(true);
   printf("editable %d %d\n", p->CanEditMainColor(), p->CanEditMainTransparency());
   p->SetMainColorRGB((UChar_t)255, (UChar_t)0, (UChar_t)0);
   printf("red %d\n", p->GetMainColor());
   p->SetMainAlpha(0.25);
   printf("alpha %d\n", p->GetMainTransparency());
   p->SetMainAlpha(7);
   printf("alpha %d\n", p->GetMainTransparency());
   printf("coloured %d %d\n", p->HasMainColor(), e->HasMainColor());
   printf("placed %d", e->HasMainTrans());
   e->InitMainTrans();
   printf(" %d", e->HasMainTrans());
   e->RefMainTrans().SetPos(1, 2, 3);
   e->InitMainTrans(false);
   printf(" %g", e->RefMainTrans().GetPos().X());
   e->InitMainTrans(true);
   printf(" %g", e->RefMainTrans().GetPos().X());
   e->DestroyMainTrans();
   printf(" %d\n", e->HasMainTrans());
   double carr[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 4, 5, 6, 1};
   printf("%d", e->PtrMainTrans(false) != nullptr);
   printf("%d\n", e->PtrMainTrans() != nullptr);
   e->SetTransMatrix(carr);
   printf("%g %g %g\n", e->RefMainTrans().GetPos().X(), e->RefMainTrans().GetPos().Y(), e->RefMainTrans().GetPos().Z());
}

void lives(REveElement *top)
{
   auto a = new REveElement("kept");
   a->IncDenyDestroy();
   top->AddElement(a);
   printf("denied %d\n", a->GetDenyDestroy());
   try {
      a->Destroy();
   } catch (std::exception &) {
      printf("is protected\n");
   }
   a->DestroyOrWarn();
   top->DestroyElements();
   printf("left %d\n", top->NumChildren());
   auto b = new REveElement("b");
   top->AddElement(b);
   b->IncDenyDestroy();
   b->IncDenyDestroy();
   b->DecDenyDestroy();
   printf("denied %d\n", b->GetDenyDestroy());
   b->SetDestroyOnZeroRefCnt(false);
   printf("at none %d\n", b->GetDestroyOnZeroRefCnt());
}

void nieces(REveManager *display, REveElement *top)
{
   auto p = new REvePointSet("p"), q = new REvePointSet("q");
   top->AddElement(p);
   top->AddElement(q);
   auto picked = display->GetSelection();
   printf("master %d %d highlight %d %d\n", picked->GetIsMaster(), display->GetHighlight()->GetIsMaster(),
          picked->GetIsHighlight(), display->GetHighlight()->GetIsHighlight());
   printf("empty %d, accepts %d %d\n", picked->IsEmpty(), picked->AcceptNiece(p), picked->AcceptNiece(picked));
   picked->AddNiece(p);
   picked->AddNiece(q);
   printf("nieces %d %d, aunts %d %d, accepts %d, empty %d\n", picked->HasNieces(), picked->HasNiece(p), p->HasAunts(),
          (int)p->NumAunts(), picked->AcceptNiece(p), picked->NotEmpty());
   chosen("two");
   picked->DeactivateSelection();
   chosen("inactive");
   picked->ActivateSelection();
   picked->RemoveNiece(p);
   chosen("one");
   picked->RemoveNieces();
   chosen("none");
   picked->NewElementPicked(p->GetElementId(), false, false);
   picked->NewElementPicked(p->GetElementId(), false, false);
   chosen("p");
   picked->NewElementPicked(q->GetElementId(), true, false);
   chosen("and q");
   picked->NewElementPicked(p->GetElementId(), true, false);
   chosen("not p");
   picked->NewElementPicked(p->GetElementId(), true, true, {1, 2});
   picked->NewElementPicked(p->GetElementId(), true, true, {2, 3});
   chosen("p by parts");
   picked->NewElementPicked(p->GetElementId(), true, true, {1, 3});
   chosen("p no more");
   picked->NewElementPicked(0, true, false);
   chosen("nothing beside");
   picked->NewElementPicked(0, false, false);
   chosen("nothing");
   for (auto first : {true, false})
      for (auto parts : {std::set<int>{}, std::set<int>{1, 2}})
         for (auto then : {std::set<int>{}, std::set<int>{2, 1}, std::set<int>{2, 3}}) {
            picked->ClearSelection();
            picked->NewElementPicked(p->GetElementId(), false, !parts.empty(), parts);
            if (first)
               picked->NewElementPicked(q->GetElementId(), true, false);
            picked->NewElementPicked(p->GetElementId(), false, !parts.empty(), then);
            chosen("again");
         }
   picked->ClearSelection();
   picked->ClearPickToSelect();
   picked->AddPickToSelect(REveSelection::kPS_Ignore);
   printf("rules %d, picked %d\n", (int)picked->RefPickToSelect().size(), picked->MapPickedToSelected(p) != nullptr);
   picked->ClearPickToSelect();
   picked->AddPickToSelect(REveSelection::kPS_Projectable);
   picked->AddPickToSelect(REveSelection::kPS_Compound);
   picked->AddPickToSelect(REveSelection::kPS_Element);
   printf("picked %s\n", picked->MapPickedToSelected(p)->GetCName());
   picked->SetVisibleEdgeColorRGB(0, 255, 0);
   picked->SetHiddenEdgeColorRGB(0, 0, 255);
}

void viewers(REveManager *display)
{
   auto scene = display->SpawnNewScene("more", "a title"), other = display->SpawnNewScene("other");
   printf("%s, %s; global %s event %s\n", scene->GetCName(), scene->GetCTitle(), display->GetGlobalScene()->GetCName(),
          display->GetEventScene()->GetCName());
   auto viewer = display->SpawnNewViewer("seen", "through");
   viewer->AddScene(scene);
   viewer->AddScene(other);
   try {
      viewer->AddScene(scene);
   } catch (std::exception &why) {
      printf("%s\n", why.what());
   }
   printf("%d scenes, %s is default\n", viewer->NumChildren(), display->GetDefaultViewer()->GetCName());
   viewer->SetBlackBackground(true);
   viewer->SetCameraType(REveViewer::kCameraOrthoXOY);
   printf("camera %d\n", viewer->GetCameraType());
   viewer->RemoveElements();
   printf("%d scenes\n", viewer->NumChildren());
   auto e = new REveElement("e");
   display->AddElement(e, display->GetEventScene());
   printf("in %s\n", e->GetMother()->GetCName());
   display->RemoveElement(e, display->GetEventScene());
   auto g = new REveElement("g");
   display->AddGlobalElement(g);
   printf("in %s\n", g->GetMother()->GetCName());
   printf("found %d %d\n", display->FindElementById(g->GetElementId()) == g,
          display->FindElementById(123456) != nullptr);
   printf("world %s, scenes %s, viewers %s\n", display->GetWorld()->GetCName(), display->GetScenes()->GetCName(),
          display->GetViewers()->GetCName());
   display->FullRedraw3D(true, false);
   display->Redraw3D(true, false);
   display->DoRedraw3D();
   display->RegisterRedraw3D();
   display->DisableRedraw();
   display->EnableRedraw();
}

void eve7_tree()
{
   auto display = REveManager::Create();
   auto top = new REveElement("top");
   display->GetEventScene()->AddElement(top);
   family(top);
   colours(top);
   lives(top);
   nieces(display, top);
   viewers(display);
}
