// The display itself: what it keeps, what it refuses, what its scenes note of changes.
#include <ROOT/REveCompound.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REveViewer.hxx>
#include <TGeoManager.h>
#include <cstdio>
#include <stdexcept>

using namespace ROOT::Experimental;

template <class F>
void refused(F &&f)
{
   try {
      f();
      printf("went through\n");
   } catch (std::exception &why) {
      printf("%s\n", why.what());
   }
}

void models()
{
   printf("replace %d update %d\n", ROOT::Experimental::gEve->GetVizDBReplace(),
          ROOT::Experimental::gEve->GetVizDBUpdate());
   auto first = new REvePointSet("model"), second = new REvePointSet("other");
   first->SetMarkerColor(2);
   printf("insert %d, title [%s] tag [%s], denied %d\n", ROOT::Experimental::gEve->InsertVizDBEntry("hits", first),
          first->GetCTitle(), first->GetVizTag().Data(), first->GetDenyDestroy());
   ROOT::Experimental::gEve->SetVizDBReplace(false);
   ROOT::Experimental::gEve->SetVizDBUpdate(false);
   printf("replace %d update %d\n", ROOT::Experimental::gEve->GetVizDBReplace(),
          ROOT::Experimental::gEve->GetVizDBUpdate());
   auto hits = new REvePointSet("hits");
   hits->SetVizModel(second);
   printf("model %s\n", hits->GetVizModel()->GetCName());
}

void geometries()
{
   refused([] { ROOT::Experimental::gEve->GetGeometryByAlias("nothing"); });
   refused([] { ROOT::Experimental::gEve->GetDefaultGeometry(); });
   auto made = new TGeoManager("small", "a small one");
   auto vacuum = new TGeoMedium("v", 1, new TGeoMaterial("v", 0, 0, 0));
   made->SetTopVolume(made->MakeBox("top", vacuum, 1, 2, 3));
   made->CloseGeometry();
   made->Export("small.root");
   ROOT::Experimental::gEve->RegisterGeometryAlias("Default", "small.root");
   auto one = ROOT::Experimental::gEve->GetDefaultGeometry();
   printf("%s, again %d\n", one->GetName(), ROOT::Experimental::gEve->GetGeometry("small.root") == one);
}

void changes()
{
   auto world = ROOT::Experimental::gEve->GetWorld();
   auto scenes = ROOT::Experimental::gEve->GetScenes();
   auto event = ROOT::Experimental::gEve->GetEventScene();
   printf("accepting %d %d\n", world->IsAcceptingChanges(), event->IsAcceptingChanges());
   {
      REveManager::ChangeGuard guard;
      printf("guarded %d %d\n", world->IsAcceptingChanges(), event->IsAcceptingChanges());
   }
   printf("after %d %d\n", world->IsAcceptingChanges(), event->IsAcceptingChanges());
   printf("single %d, mandatory %d overlay %d hierarchical %d\n", event->SingleRnrState(), event->GetMandatory(),
          event->GetIsOverlay(), event->GetHierarchical());
   printf("hidden %d: %d %d\n", event->SetRnrChildren(false), event->GetRnrSelf(), event->GetRnrChildren());
   event->SetRnrState(true);
   ROOT::Experimental::gEve->BeginChange();
   auto points = new REvePointSet("points");
   event->AddElement(points);
   printf("changed %d any %d\n", event->IsChanged(), scenes->AnyChanges());
   printf("bits %d\n", points->GetChangeBits());
   points->SetMarkerColor(5);
   points->StampTransBBox();
   printf("bits %d\n", points->GetChangeBits());
   points->ClearStamps();
   printf("bits %d\n", points->GetChangeBits());
   event->RemoveElement(points);
   printf("removed %d any %d, accepting %d\n", event->IsChanged(), scenes->AnyChanges(), event->IsAcceptingChanges());
   ROOT::Experimental::gEve->EndChange();
   printf("ended %d any %d\n", event->IsChanged(), scenes->AnyChanges());
   points = new REvePointSet("more");
   event->AddElement(points);
   event->AddCommand("Shake", "sap-icon://refresh", points, "Shake()");
   auto viewer = ROOT::Experimental::gEve->GetDefaultViewer();
   refused([&] { viewer->AddScene(event); });
   auto info = dynamic_cast<REveSceneInfo *>(viewer->FirstChild());
   printf("%s: %s of %s, single %d\n", info->GetCName(), info->GetScene()->GetCName(), info->GetViewer()->GetCName(),
          info->SingleRnrState());
   refused([&] { info->AddElement(new REveElement("child")); });
   ROOT::Experimental::gEve->ClearAllSelections();
}

void compounds()
{
   auto whole = new REveCompound("whole");
   ROOT::Experimental::gEve->GetEventScene()->AddElement(whole);
   auto a = new REveElement("a"), b = new REveElement("b"), c = new REveElement("c");
   for (auto e : {a, b, c})
      e->IncDenyDestroy();
   whole->OpenCompound();
   whole->AddElement(a);
   whole->AddElement(b);
   whole->CloseCompound();
   whole->AddElement(c);
   printf("parts %d %d %d\n", a->GetCompound() == whole, b->GetCompound() == whole, c->GetCompound() == whole);
   whole->RemoveElement(a);
   printf("out %d, scene %d, id kept %d\n", a->GetCompound() == whole, a->HasScene(), a->GetElementId() != 0);
   whole->RemoveElements();
   printf("out %d %d, left %d\n", b->GetCompound() == whole, b->HasMother(), whole->NumChildren());
}

void eve7_display()
{
   printf("no display %d\n", ROOT::Experimental::gEve == nullptr);
   REveManager::Create();
   printf("again %d\n", REveManager::Create() == ROOT::Experimental::gEve);
   models();
   geometries();
   changes();
   compounds();
   ROOT::Experimental::gEve->AllowMultipleRemoteConnections(true);
   ROOT::Experimental::gEve->AllowMultipleRemoteConnections(false);
   printf("done\n");
}
