// Collections of a macro's own objects, what draws them in two kinds of view, and their tables.
#include <ROOT/REveBoxSet.hxx>
#include <ROOT/REveDataCollection.hxx>
#include <ROOT/REveDataSimpleProxyBuilderTemplate.hxx>
#include <ROOT/REveDataTable.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REveStraightLineSet.hxx>
#include <ROOT/REveTableInfo.hxx>
#include <ROOT/REveTableProxyBuilder.hxx>
#include <ROOT/REveViewContext.hxx>
#include <TNamed.h>
#include <cstdio>
#include <vector>

using namespace ROOT::Experimental;

class Hit : public TNamed {
public:
   float fX{0}, fY{0}, fE{0};
   Hit(const char *name, float x, float y, float e) : TNamed(name, ""), fX(x), fY(y), fE(e) {}
   float X() const { return fX; }
   float E() const { return fE; }
   ClassDef(Hit, 1);
};

// One point set for each hit, with a line as well in those of much energy.
class HitBuilder : public REveDataSimpleProxyBuilderTemplate<Hit> {
   using REveDataSimpleProxyBuilderTemplate<Hit>::BuildItem;
   void BuildItem(const Hit &hit, int, REveElement *holder, const REveViewContext *context) override
   {
      auto set = new REvePointSet("set", "", 2);
      set->SetNextPoint(hit.fX, hit.fY, 0);
      set->SetNextPoint(hit.fX, hit.fY, context->GetMaxZ());
      SetupAddElement(set, holder);
      if (hit.fE > 5) {
         auto line = new REveStraightLineSet("line");
         line->AddLine(0, 0, 0, hit.fX, hit.fY, context->GetMaxR());
         SetupAddElement(line, holder, false);
      }
   }
   using REveDataSimpleProxyBuilderTemplate<Hit>::LocalModelChanges;
   void LocalModelChanges(int number, REveElement *holder, const REveViewContext *) override
   {
      printf("changed %d: %d children\n", number, holder->NumChildren());
   }
};

// A product of its own for each kind of view.
class KindBuilder : public REveDataSimpleProxyBuilderTemplate<Hit> {
   bool HaveSingleProduct() const override { return false; }
   using REveDataSimpleProxyBuilderTemplate<Hit>::BuildItemViewType;
   void BuildItemViewType(const Hit &hit, int number, REveElement *holder, const std::string &kind,
                          const REveViewContext *) override
   {
      auto set = new REvePointSet("kind", kind.c_str(), 1);
      set->SetNextPoint(hit.fX, hit.fY, kind == "3D" ? hit.fE : -hit.fE);
      SetupAddElement(set, holder);
   }
   void ScaleProduct(REveElement *, const std::string &kind) override { printf("scale %s\n", kind.c_str()); }
};

// All hits in one set of boxes.
class BoxBuilder : public REveDataProxyBuilderBase {
   REveBoxSet *fBoxes{nullptr};
   int fCount{0};
   using REveDataProxyBuilderBase::BuildProduct;
   void BuildProduct(const REveDataCollection *items, REveElement *product, const REveViewContext *) override
   {
      fBoxes = new REveBoxSet("boxes");
      fCount = items->GetNItems();
      fBoxes->Reset(REveBoxSet::kBT_InstancedScaled, true, items->GetNItems());
      for (int i = 0; i < items->GetNItems(); ++i) {
         auto hit = (Hit *)items->GetDataPtr(i);
         fBoxes->AddInstanceScaled(hit->fX, hit->fY, 0, 1, 1, hit->fE);
         fBoxes->DigitValue(items->GetDataItem(i)->GetVisible() ? 1 : 0);
         fBoxes->DigitColor(items->GetDataItem(i)->GetMainColor());
      }
      product->AddElement(fBoxes);
   }
   using REveDataProxyBuilderBase::FillImpliedSelected;
   void FillImpliedSelected(REveElement::Set_t &implied, const std::set<int> &, Product *) override
   {
      implied.insert(fBoxes);
   }
   using REveDataProxyBuilderBase::ModelChanges;
   void ModelChanges(const REveDataCollection::Ids_t &numbers, Product *) override
   {
      for (auto i : numbers) {
         if (i >= fCount)
            continue;
         fBoxes->SetCurrentDigit(i);
         fBoxes->DigitValue(Collection()->GetDataItem(i)->GetVisible() ? 1 : 0);
      }
      printf("boxes: %d changed\n", (int)numbers.size());
   }
};

std::vector<REveDataProxyBuilderBase *> builders;
std::vector<Hit *> hits;

void fill(REveDataCollection *items, int count, float shift)
{
   items->ClearItems();
   for (int i = 0; i < count; ++i) {
      hits.push_back(new Hit(Form("hit%d", i), 10 + 5 * i + shift, 20 - 8 * i, 2 * i + shift));
      items->AddItem(hits.back(), Form("Hit %d", i), "");
   }
   items->ApplyFilter();
}

REveElement *made(REveDataProxyBuilderBase *builder, REveDataCollection *items, const char *kind,
                  REveViewContext *context, REveElement *scene, REveProjectionManager *flat)
{
   builder->SetCollection(items);
   builder->SetHaveAWindow(true);
   auto product = builder->CreateProduct(kind, context);
   scene->AddElement(product);
   builder->Build();
   if (flat)
      flat->ImportElements(product, scene);
   return product;
}

void eve7_collections()
{
   auto display = REveManager::Create();
   auto scene = display->GetEventScene();
   auto flat = new REveProjectionManager(REveProjection::kPT_RPhi);
   scene->AddElement(flat);
   auto context = new REveViewContext();
   context->SetBarrel(120, 300);
   printf("R %g Z %g\n", context->GetMaxR(), context->GetMaxZ());

   auto info = new REveTableViewInfo();
   display->GetWorld()->AddElement(info);
   info->table("Hit").column("x", 1, "i.X()").column("energy", 3, "i.E()");
   info->table("Hit").column("i.E()", 0);
   context->SetTableViewInfo(info);

   auto items = new REveDataCollection("Hits");
   items->SetItemClass(Hit::Class());
   items->SetMainColor(kGreen);
   scene->AddElement(items);
   items->SetFilterExpr("i.E() > 1.5");
   fill(items, 4, 0);
   items->GetItemList()->AddTooltipExpression("energy", "i.E()");
   printf("%d items, %s, layer %d\n", items->GetNItems(), items->GetFilterExpr(), items->GetLayer());

   builders = {new HitBuilder(), new KindBuilder(), new BoxBuilder()};
   made(builders[0], items, "3D", context, scene, flat);
   made(builders[1], items, "3D", context, scene, nullptr);
   auto other = builders[1]->CreateProduct("RPhi", context);
   scene->AddElement(other);
   builders[1]->Build();
   made(builders[2], items, "3D", context, scene, nullptr);
   printf("the same product %d %d\n",
          builders[0]->CreateProduct("RPhi", context) == builders[0]->CreateProduct("3D", context),
          builders[0]->GetHaveAWindow());

   auto table = new REveTableProxyBuilder();
   table->SetHaveAWindow(true);
   table->SetCollection(items);
   auto tables = table->CreateProduct("table-type", context);
   scene->AddElement(tables);
   info->AddDelegate([=]() { table->ConfigChanged(); });

   auto list = items->GetItemList();
   list->SetItemsChangeDelegate([&](REveDataItemList *, const REveDataCollection::Ids_t &numbers) {
      for (auto builder : builders)
         builder->ModelChanges(numbers);
      table->ModelChanges(numbers);
   });
   list->SetFillImpliedSelectedDelegate(
      [&](REveDataItemList *, REveElement::Set_t &implied, const std::set<int> &numbers) {
         for (auto builder : builders)
            builder->FillImpliedSelected(implied, numbers);
      });

   info->SetDisplayedCollection(items->GetElementId());
   info->AddNewColumnToCurrentCollection("i.E() > 3", "big", 1);
   printf("columns %d, shown %d\n", (int)info->RefTableEntries("Hit").size(),
          info->GetDisplayedCollection() == (int)items->GetElementId());
   for (auto &entry : info->RefTableEntries("Hit"))
      entry.Print();
   if (tables->NumChildren()) {
      auto rows = dynamic_cast<REveDataTable *>(tables->FirstChild());
      rows->PrintTable();
   }

   printf("[%s][%s]\n", list->GetHighlightTooltip({1}).c_str(), list->GetHighlightTooltip({}).c_str());
   printf("[%s]\n", list->GetHighlightTooltip({1, 3}).c_str());
   list->SetItemVisible(1, false);
   list->SetItemColorRGB(2, 255, 0, 0);
   list->ItemChanged(items->GetDataItem(3)->GetVisible() ? 3 : 0);
   display->GetSelection()->NewElementPicked(list->GetElementId(), false, true, {1, 2});
   chosen("two items");
   list->ProcessSelection(display->GetSelection()->GetElementId(), true, true, {3});
   chosen("and one");
   display->GetSelection()->ClearSelection();
   for (auto builder : builders)
      builder->ScaleChanged();

   // The next event has more, and the one after it fewer.
   fill(items, 6, 1);
   for (auto builder : builders)
      builder->Build();
   table->Build();
   fill(items, 3, 2);
   for (auto builder : builders)
      builder->Build();
   items->SetMainColor(kRed);
   items->SetRnrState(false);
   items->SetRnrState(true);
   list->SetRnrState(false);
   list->SetRnrState(true);
   printf("%d %d %d\n", items->GetDataItem(0)->GetRnrSelf(), items->GetDataItem(0)->GetFiltered(),
          items->GetDataItem(0)->GetVisible());
   display->GetSelection()->NewElementPicked(list->GetElementId(), false, true, {0, 1});
   chosen("after three");

   auto column = new REveDataColumn("alone");
   printf("%d\n", column->hasValidExpression());
   Hit hit("named", 1, 2, 3);
   column->SetPrecision(4);
   column->SetExpressionAndType("i.fX / 3", REveDataColumn::FT_Double, Hit::Class());
   printf("%s\n", column->EvalExpr(&hit).c_str());
   column->SetExpressionAndType("i.fX > 3", REveDataColumn::FT_Bool, Hit::Class());
   printf("%s|\n", column->EvalExpr(&hit).c_str());
   column->SetExpressionAndType("i.fX < 3", REveDataColumn::FT_Bool, Hit::Class());
   printf("%s|\n", column->EvalExpr(&hit).c_str());
   column->SetExpressionAndType("std::string(i.GetName())", REveDataColumn::FT_String, Hit::Class());
   printf("%s\n", column->EvalExpr(&hit).c_str());
}
