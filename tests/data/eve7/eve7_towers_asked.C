// What calorimeters and their data are asked, and who is told of the towers picked.
#include <ROOT/REveCalo.hxx>
#include <ROOT/REveCaloData.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveRGBAPalette.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <TAxis.h>
#include <TH2F.h>
#include <THStack.h>
#include <cstdio>
#include <memory>
#include <set>

using namespace ROOT::Experimental;

class Told : public REveCaloDataSliceSelector {
public:
   Told(int slice) : REveCaloDataSliceSelector(slice) {}
   void ProcessSelection(REveCaloData::vCellId_t &cells, UInt_t selection, bool multi) override
   {
      printf("slice %d: %d cells, multi %d", GetSliceIndex(), (int)cells.size(), multi);
      for (auto &cell : cells)
         printf(" %d/%d", cell.fTower, cell.fSlice);
      puts("");
   }
   void GetCellsFromSecondaryIndices(const std::set<int> &parts, REveCaloData::vCellId_t &out) override
   {
      for (int part : parts)
         out.push_back(REveCaloData::CellId_t(part, GetSliceIndex(), 1));
   }
};

REveCaloDataVec *towers()
{
   auto data = new REveCaloDataVec(2);
   data->RefSliceInfo(0).Setup("ECAL", 0.5, kRed);
   data->RefSliceInfo(1).Setup("HCAL", 0.1, kBlue, 20);
   for (int i = 0; i < 4; ++i) {
      data->AddTower(0.5 * i - 1, 0.5 * i - 0.5, 0.25 * i, 0.25 * i + 0.25);
      data->FillSlice(0, 2 * i);
      data->FillSlice(1, 1);
   }
   data->DataChanged();
   return data;
}

void held(REveCaloDataVec *data)
{
   printf("%d cells, %d slices, %s %g %d %d, empty %d\n", data->GetNCells(), data->GetNSlices(),
          data->RefSliceInfo(1).fName.Data(), data->GetSliceThreshold(1), data->GetSliceColor(1),
          data->GetSliceTransparency(1), data->Empty());
   printf("%g %g\n", data->GetSliceVals(0)[3], data->GetMaxVal(true));
   data->SetSliceThreshold(1, 0.2);
   data->SetSliceColor(1, kGreen);
   data->SetSliceTransparency(1, 50);
   data->SetEps(0.001);
   printf("%g %d %d %g %d\n", data->GetSliceThreshold(1), data->GetSliceColor(1), data->GetSliceTransparency(1),
          data->GetEps(), data->GetWrapTwoPi());
   REveCaloData::CellData_t cell;
   data->GetCellData(REveCaloData::CellId_t(2, 0), cell);
   cell.Dump();
   printf("%g %g %g %g %g %g %d\n", cell.Eta(), cell.EtaDelta(), cell.Phi(), cell.PhiDelta(), cell.Theta(),
          cell.ThetaDelta(), cell.IsUpperRho());
   printf("%g %g\n", REveCaloData::EtaToTheta(1.5), REveCaloData::EtaToTheta(-1.5));
   data->SetEtaBins(std::make_unique<TAxis>(8, -2, 2));
   data->SetPhiBins(std::make_unique<TAxis>(6, -3, 3));
   printf("%d %d\n", data->GetEtaBins()->GetNbins(), data->GetPhiBins()->GetNbins());
   printf("%d\n", data->AddSlice());
   data->FillSlice(2, 1, 7);
   printf("%g %g\n", data->GetSliceVals(2)[1], data->GetSliceVals(2)[0]);
   printf("no hist %d\n", REveCaloDataHist().GetNSlices());
}

void picked(REveCaloDataVec *data, REveCalo3D *calo)
{
   auto chosen = REveManager::Create()->GetSelection();
   calo->NewTowerPicked(1, 0, chosen->GetElementId(), false);
   chosen->ClearSelection();
   printf("%s\n", data->GetHighlightTooltip({1}).c_str());
   auto selector = new REveCaloDataSelector();
   selector->AddSliceSelector(std::make_unique<Told>(0));
   selector->AddSliceSelector(std::make_unique<Told>(1));
   data->SetSelector(selector);
   printf("%d\n", data->GetSelector() == selector);
   calo->NewTowerPicked(1, 0, chosen->GetElementId(), false);
   calo->NewTowerPicked(3, 1, chosen->GetElementId(), true);
   REveCaloData::vCellId_t cells;
   selector->SetActiveSlice(0);
   selector->GetCellsFromSecondaryIndices({2, 3}, cells);
   selector->SetActiveSlice(7);
   selector->GetCellsFromSecondaryIndices({2, 3}, cells);
   printf("%d cells, the last in %d\n", (int)cells.size(), cells.back().fTower);
}

void asked(REveCalo3D *calo)
{
   printf("eta %g %g %g %g, phi %g %g %g %g\n", calo->GetEta(), calo->GetEtaMin(), calo->GetEtaMax(), calo->GetEtaRng(),
          calo->GetPhi(), calo->GetPhiMin(), calo->GetPhiMax(), calo->GetPhiRng());
   printf("ends %g %g %g, barrel %g, turns at %.6g %.6g %.6g, %.6g %.6g %.6g\n", calo->GetEndCapPos(),
          calo->GetForwardEndCapPos(), calo->GetBackwardEndCapPos(), calo->GetBarrelRadius(), calo->GetTransitionEta(),
          calo->GetTransitionEtaForward(), calo->GetTransitionEtaBackward(), calo->GetTransitionTheta(),
          calo->GetTransitionThetaForward(), calo->GetTransitionThetaBackward());
   printf("%g %g %g, by %g\n", calo->GetMaxTowerH(), calo->GetMaxVal(), calo->GetMaxValAbs(), calo->GetValToHeight());
}

void calorimeters(REveCaloDataVec *data)
{
   auto scene = REveManager::Create()->GetEventScene();
   auto bare = new REveCalo3D();
   printf("%d %s\n", bare->GetData() == nullptr, bare->GetCName());
   auto calo = new REveCalo3D(data, "calo");
   scene->AddElement(calo);
   asked(calo);
   calo->SetBarrelRadius(129);
   calo->SetEndCapPos(300);
   calo->SetBackwardEndCapPos(-250);
   asked(calo);
   calo->SetForwardEndCapPos(280);
   calo->SetMaxTowerH(50);
   calo->SetPhi(0.5);
   calo->SetPhiRng(0.25);
   calo->SetEta(-0.5, 0.5);
   asked(calo);
   calo->SetPhiWithRng(0, 3);
   calo->SetMaxValAbs(20);
   calo->SetScaleAbs(true);
   calo->SetPlotEt(false);
   asked(calo);
   printf("%g %d\n", calo->GetDataSliceThreshold(0), calo->GetDataSliceColor(0));
   calo->SetDataSliceThreshold(0, 1.5);
   calo->SetDataSliceColor(0, kOrange);
   printf("%g %d, %d %d %d %d\n", data->GetSliceThreshold(0), data->GetSliceColor(0), calo->GetPlotEt(),
          calo->GetScaleAbs(), calo->GetValueIsColor(), calo->GetAutoRange());
   printf("%d\n", calo->GetPalette() == nullptr);
   auto colours = calo->AssertPalette();
   printf("%d %d %d, %d\n", colours->GetMinVal(), colours->GetMaxVal(), colours->GetDefaultColor(),
          calo->AssertPalette() == colours);
   calo->SetPalette(new REveRGBAPalette(0, 7));
   printf("%d\n", calo->GetPalette()->GetMaxVal());
   calo->SetFrameWidth(2);
   calo->SetRnrFrame(false, true);
   calo->SetFrameTransparency(70);
   Bool_t ends, barrel;
   calo->GetRnrFrame(ends, barrel);
   printf("%g %d %d %d %d %d\n", calo->GetFrameWidth(), calo->GetRnrEndCapFrame(), calo->GetRnrBarrelFrame(),
          calo->GetFrameTransparency(), ends, barrel);
   calo->SetAutoRange(true);
   data->DataChanged();
   asked(calo);
   calo->SetData(data);
   picked(data, calo);
   auto plane = new REveProjectionManager(REveProjection::kPT_RPhi);
   scene->AddElement(plane);
   auto flat = dynamic_cast<REveCalo2D *>(plane->ImportElements(calo, scene));
   flat->BuildRenderData();
   int filled = 0;
   for (auto list : flat->GetBinLists())
      if (list)
         for (auto &cell : *list)
            printf("%d/%d ", cell.fTower, cell.fSlice);
   puts("");
   calo->SetScaleAbs(false);
   flat->SetScaleAbs(false);
   calo->SetData(towers());
   printf("%d\n", calo->GetData() == data);
}

void hists()
{
   auto data = new REveCaloDataHist();
   auto hist = new TH2F("ecal", "e", 4, -2, 2, 4, -3.14, 3.14);
   hist->Fill(0.5, 0.5, 4);
   printf("%d %d\n", data->AddHistogram(hist), data->GetHist(0) == hist);
   printf("%d of %s\n", data->GetStack()->GetHists()->GetSize(), data->GetStack()->ClassName());
   printf("%g %d\n", data->GetMaxVal(false), data->Empty());
}

void eve7_towers_asked()
{
   REveManager::Create();
   auto data = towers();
   held(data);
   calorimeters(data);
   hists();
}
