// What the other macros leave out: who holds an element, what an empty thing answers, what is
// asked again of a thing that has it.
#include <ROOT/REveBoxSet.hxx>
#include <ROOT/REveBox.hxx>
#include <ROOT/REveDataCollection.hxx>
#include <ROOT/REveDataTable.hxx>
#include <ROOT/REveGeoShape.hxx>
#include <ROOT/REveJetCone.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveRGBAPalette.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REveStraightLineSet.hxx>
#include <ROOT/REveTableInfo.hxx>
#include <ROOT/REveTrack.hxx>
#include <ROOT/REveTrackPropagator.hxx>
#include <ROOT/REveLine.hxx>
#include <TGeoTube.h>
#include <TGeoBBox.h>
#include <TParticle.h>
#include <cstdio>
#include <iostream>
#include <stdexcept>

using namespace ROOT::Experimental;
REveManager *eve = nullptr;

void buffers()
{
   REveRenderData data("function", 6, 3, 2);
   data.PushV(1, 2, 3);
   data.PushV(REveVector(4, 5, 6));
   data.PushN(0, 0, 1);
   data.PushI(5);
   double m[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 7, 8, 9, 1};
   data.SetMatrix(m);
   printf("%s: %d %d %d %d, %d bytes\n", data.GetRnrFunc().c_str(), data.SizeV(), data.SizeN(), data.SizeI(),
          data.SizeT(), data.GetBinarySize());
}

void held()
{
   auto box = new REveBoxSet("boxes");
   auto palette = new REveRGBAPalette(0, 10);
   printf("nieces %d\n", palette->HasNieces());
   box->SetPalette(palette);
   box->SetPalette(palette);
   printf("nieces %d %d, aunts %d %d, first %d\n", palette->HasNieces(), palette->HasNiece(box), (int)box->NumAunts(),
          (int)box->RefAunts().size(), box->RefAunts().front() == palette);
   palette->SetUnderColorRGBA(255, 0, 0);
   palette->SetOverColorRGBA(0, 0, 255, 128);
   const UChar_t *over = palette->GetOverRGBA();
   printf("over %d %d %d %d\n", over[0], over[1], over[2], over[3]);
   palette->RemoveNieces();
   printf("nieces %d\n", palette->HasNieces());
   auto scene = eve->GetEventScene();
   auto shut = new REveElement("shut"), child = new REveElement("child");
   scene->AddElement(shut);
   shut->IncDenyDestroy();
   shut->DecDenyDestroy();
   shut->AddElement(child);
   child->SetDestroyOnZeroRefCnt(false);
   shut->RemoveElement(child);
   printf("kept %s, held %d\n", child->GetCName(), child->HasMother());
   shut->SetCSCBits(4);
   printf("bits %d", shut->TestCSCBits(4));
   shut->ResetCSCBits(4);
   printf(" %d\n", shut->TestCSCBits(4));
   shut->IncImpliedSelected();
   printf("implied %d\n", shut->GetImpliedSelected());
   shut->DecImpliedSelected();
   printf("made one %d %d\n", shut->PtrMainTrans(false) == nullptr, shut->PtrMainTrans() != nullptr);
   auto plain = new REveElement("plain");
   plain->SetMainColorRGB((UChar_t)255, (UChar_t)0, (UChar_t)0);
   printf("plain %d %d\n", plain->HasMainColor(), plain->GetMainColor());
}

void empties()
{
   auto line = new REveLine("line");
   auto a = line->GetLineStart(), b = line->GetLineEnd();
   printf("line %g %g %g %g length %g\n", a.fX, a.fY, b.fX, b.fZ, line->CalculateLineLength());
   line->SetNextPoint(1, 2, 3);
   line->SetNextPoint(4, 6, 3);
   a = line->GetLineStart(), b = line->GetLineEnd();
   printf("line %g %g %g %g length %g\n", a.fX, a.fY, b.fX, b.fZ, line->CalculateLineLength());
   REveJetCone cone("cone");
   printf("cone %d", cone.AddCone(0.1, 0.2, 0.3));
   printf(" %d\n", cone.AddCone(0.1, 0.2, 0.3, 50));
   auto box = new REveBox("box");
   box->SetLineColor(3);
   box->SetMainColor(5);
   printf("box %d %d\n", box->GetMainColor(), box->GetLineColor());
   box->SetLineColor(5);
   box->SetMainColor(6);
   printf("box %d %d\n", box->GetMainColor(), box->GetLineColor());
   auto shape = new REveGeoShape("shape");
   printf("shape %d segments %d\n", shape->GetShape() == nullptr, shape->GetNSegments());
   shape->BuildRenderData();
   REveTrans t;
   t(1, 2) = 5;
   t(1, 4) = 3;
   printf("trans %g %g %g\n", t(1, 2), t(1, 4), t.CM(1, 2));
   t.Scale(0, 0, 0);
   try {
      t.Invert();
   } catch (std::exception &why) {
      printf("%s\n", why.what());
   }
   for (auto v : {REveVector(0, 0, 1), REveVector(1, 1, 0)})
      v.Dump();
}

struct Seen : public REveSelection::Deviator {
   using REveSelection::Deviator::DeviateSelection;
   bool
   DeviateSelection(REveSelection *s, REveElement *el, bool multi, bool secondary, const std::set<int> &idcs) override
   {
      printf("asked of %s: %d %d %d\n", el ? el->GetCName() : "nothing", multi, secondary, (int)idcs.size());
      if (idcs.size() == 1) {
         ExecuteNewElementPicked(s, el, multi, secondary, std::set<int>{4, 5});
         return true;
      }
      return false;
   }
};

void picked()
{
   auto selection = eve->GetSelection();
   auto points = new REvePointSet("points");
   auto other = new REvePointSet("other");
   eve->GetEventScene()->AddElement(points);
   eve->GetEventScene()->AddElement(other);
   selection->SetDeviator(std::make_shared<Seen>());
   printf("deviator %d\n", selection->GetDeviator() != nullptr);
   selection->NewElementPicked(points->GetElementId(), false, true, {1});
   printf("chosen %d\n", selection->HasNiece(points));
   selection->NewElementPicked(other->GetElementId(), true, false);
   printf("chosen %d %d\n", selection->HasNiece(points), selection->HasNiece(other));
   selection->AddNiece(points);
   selection->DeactivateSelection();
   auto third = new REvePointSet("third");
   eve->GetEventScene()->AddElement(third);
   selection->AddNiece(third);
   printf("implied %d\n", third->GetImpliedSelected());
   selection->ActivateSelection();
   selection->ClearSelection();
   printf("chosen %d %d\n", selection->HasNiece(points), selection->NotEmpty());
}

void flattened()
{
   auto manager = new REveProjectionManager(REveProjection::kPT_RPhi);
   REveTrans shift;
   shift.SetPos(10, 0, 0);
   REveVector v(1, 2, 3);
   manager->GetProjection()->ProjectVector(&shift, v, 7);
   printf("through a shift %g %g %g\n", v.fX, v.fY, v.fZ);
   v.Set(1, 2, 3);
   manager->GetProjection()->ProjectVector(nullptr, v, 7);
   printf("without %g %g %g\n", v.fX, v.fY, v.fZ);
   manager->SetProjection(REveProjection::kPT_RhoZ);
   manager->SetProjection(REveProjection::kPT_RPhi);
   printf("%s\n", manager->GetCName());
   auto rule = new REveTrackPropagator("rule");
   rule->IncRefCount();
   rule->DecRefCount();
}

void tabled()
{
   auto things = new REveDataCollection("things");
   things->SetItemClass(TParticle::Class());
   eve->GetEventScene()->AddElement(things);
   things->AddItem(new TParticle(11, 1, 0, 0, 0, 0, 1, 2, 3, 4, 0, 0, 0, 0), "one", "");
   things->AddItem(new TParticle(13, 1, 0, 0, 0, 0, 3, 4, 5, 8, 0, 0, 0, 0), "two", "");
   auto table = new REveDataTable("table");
   table->SetCollection(things);
   eve->GetEventScene()->AddElement(table);
   auto code = new REveDataColumn("code"), late = new REveDataColumn("late"), none = new REveDataColumn("none");
   for (auto c : {code, late, none})
      table->AddElement(c);
   code->SetExpressionAndType("Form(\"%d\", i.GetPdgCode())", REveDataColumn::FT_String);
   late->SetExpressionAndType("i.Pt() > 3", REveDataColumn::FT_Bool);
   std::cout.flush();
   table->PrintTable();
   auto info = new REveTableViewInfo();
   info->table("TParticle").column("pt", 1, "i.Pt()").column("Pz", 3);
   printf("%d %d\n", (int)info->RefTableEntries("TParticle").size(), (int)info->RefSpecs().size());
   eve->GetWorld()->AddElement(info);
   info->AddDelegate([] { printf("told\n"); });
   info->AddNewColumnToCurrentCollection("i.Eta()", "eta");
   printf("%d shown %d\n", (int)info->RefTableEntries("TParticle").size(), info->GetDisplayedCollection());
   info->SetDisplayedCollection(things->GetElementId());
   printf("%d shown %d, changed %d\n", (int)info->RefTableEntries("TParticle").size(),
          info->GetDisplayedCollection() > 0, info->GetConfigChanged());
   info->table("TParticle").clearColumnDefinitions();
   printf("cleared %d\n", (int)info->RefSpecs()["TParticle"].size());
}

void eve7_remainder()
{
   eve = REveManager::Create();
   buffers();
   held();
   empties();
   picked();
   flattened();
   tabled();
   printf("done\n");
}
