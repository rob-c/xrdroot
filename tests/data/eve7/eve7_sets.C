// Points, digits, the frames round them, the palettes that colour them, and lines.
#include <ROOT/REveBoxSet.hxx>
#include <ROOT/REveFrameBox.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveRGBAPalette.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveShape.hxx>
#include <ROOT/REveStraightLineSet.hxx>
#include <TNamed.h>
#include <cstdio>
#include <set>

using namespace ROOT::Experimental;

void framed(REveFrameBox *frame)
{
   printf("%d, %d numbers:", frame->GetFrameType(), frame->GetFrameSize());
   for (int i = 0; i < frame->GetFrameSize(); ++i)
      printf(" %g", frame->GetFramePoints()[i]);
   puts("");
}

void frames()
{
   auto frame = new REveFrameBox();
   frame->SetAAQuadXY(1, 2, 3, 4, 5);
   framed(frame);
   frame->SetAAQuadXZ(1, 2, 3, 4, 5);
   framed(frame);
   float corners[] = {0, 0, 0, 1, 0, 0, 1, 1, 0};
   frame->SetQuadByPoints(corners, 3);
   framed(frame);
   frame->SetAABox(1, 2, 3, 4, 5, 6);
   framed(frame);
   frame->SetAABoxCenterHalfSize(1, 2, 3, 4, 5, 6);
   framed(frame);
   frame->SetFrameWidth(2.5);
   frame->SetFrameFill(true);
   frame->SetDrawBack(true);
   frame->SetFrameColor(kRed);
   frame->SetBackColor(kBlue);
   printf("%g %d %d %d %d\n", frame->GetFrameWidth(), frame->GetFrameFill(), frame->GetDrawBack(),
          frame->GetFrameColor(), frame->GetBackColor());
   auto digits = new REveBoxSet("framed");
   printf("%d ", digits->GetFrame() == nullptr);
   digits->SetFrame(frame);
   printf("%d\n", digits->GetFrame() == frame);
}

void bytes(const char *what, const UChar_t *four)
{
   printf("%s %d %d %d %d\n", what, four[0], four[1], four[2], four[3]);
}

void palettes()
{
   auto colours = new REveRGBAPalette(10, 100);
   printf("%d %d, %d %d, %d %d %d\n", colours->GetMinVal(), colours->GetMaxVal(), colours->GetLowLimit(),
          colours->GetHighLimit(), colours->GetInterpolate(), colours->GetShowDefValue(), colours->GetFixColorRange());
   colours->SetLimits(0, 80);
   printf("%d %d, %d %d\n", colours->GetMinVal(), colours->GetMaxVal(), colours->GetLowLimit(),
          colours->GetHighLimit());
   colours->SetLimitsScaleMinMax(0, 160);
   printf("%d %d, %d %d\n", colours->GetMinVal(), colours->GetMaxVal(), colours->GetLowLimit(),
          colours->GetHighLimit());
   colours->SetMin(-20);
   colours->SetMax(500);
   printf("%d %d\n", colours->GetMinVal(), colours->GetMaxVal());
   colours->SetMinMax(20, 120);
   colours->SetDefaultColor(kRed);
   colours->SetUnderColor(kGreen);
   colours->SetOverColor(kBlue);
   printf("%d %d %d\n", colours->GetDefaultColor(), colours->GetUnderColor(), colours->GetOverColor());
   bytes("default", colours->GetDefaultRGBA());
   bytes("under", colours->GetUnderRGBA());
   bytes("over", colours->GetOverRGBA());
   for (int under = 0; under < 4; ++under) {
      colours->SetUnderflowAction(under);
      colours->SetOverflowAction(3 - under);
      printf("%d %d:", colours->GetUnderflowAction(), colours->GetOverflowAction());
      for (int value : {0, 20, 70, 120, 150})
         printf(" %d", colours->WithinVisibleRange(value));
      puts("");
      for (int value : {0, 20, 70, 120, 150})
         bytes(" ", colours->ColorFromValue(value));
   }
   colours->SetInterpolate(false);
   colours->SetFixColorRange(true);
   bytes("in steps", colours->ColorFromValue(71));
   printf("%d %d\n", colours->GetInterpolate(), colours->GetFixColorRange());
   colours->SetUIDoubleRep(true, 0.5, 3);
   printf("%d\n", colours->GetUIDoubleRep());
   colours->SetUIDoubleRep(false);
   printf("%d\n", colours->GetUIDoubleRep());
}

void digits()
{
   auto boxes = new REveBoxSet("boxes");
   boxes->Reset(REveBoxSet::kBT_InstancedScaled, false, 32);
   for (int i = 0; i < 5; ++i) {
      boxes->AddBox(i, 0, 0, 1, 1, 1);
      boxes->DigitValue(10 * i);
   }
   boxes->DigitId(new TNamed("last", "the last"));
   boxes->DigitId(1, new TNamed("second", "the second"));
   printf("%s %s %d\n", boxes->GetId(4)->GetName(), boxes->GetId(1)->GetName(), boxes->GetId(0) == nullptr);
   int low, high;
   boxes->ScanMinMaxValues(low, high);
   printf("%d %d, palette %d\n", low, high, boxes->GetPalette() != nullptr);
   auto colours = boxes->AssertPalette();
   printf("%d %d, %d\n", colours->GetMinVal(), colours->GetMaxVal(), boxes->AssertPalette() == colours);
   auto other = new REveRGBAPalette(10, 30);
   other->SetUnderflowAction(REveRGBAPalette::kLA_Cut);
   other->SetOverflowAction(REveRGBAPalette::kLA_Cut);
   boxes->SetPalette(other);
   for (int i = 0; i < 5; ++i)
      printf("%d:%d:%d:%d ", i, boxes->IsDigitVisible(boxes->GetDigit(i)), boxes->GetShapeIdxFromAtomIdx(i),
             boxes->GetAtomIdxFromShapeIdx(i));
   puts("");
   boxes->SetCurrentDigit(1);
   boxes->DigitValue(99);
   boxes->RefitPlex();
   printf("%d, colours %d, cap %d\n", boxes->GetDigit(1)->fValue, boxes->GetValueIsColor(), boxes->GetDrawConeCap());
   printf("[%s] [%s]\n", boxes->GetHighlightTooltip({2, 3}).c_str(), boxes->GetHighlightTooltip({}).c_str());
   boxes->SetAlwaysSecSelect(true);
   printf("[%s] [%s]\n", boxes->GetHighlightTooltip({2, 3}).c_str(), boxes->GetHighlightTooltip({1}).c_str());
   boxes->SetTooltipCBFoo(
      [](const REveDigitSet *set, int at) { return std::string(Form("digit %d of %s", at, set->GetCName())); });
   printf("[%s]\n", boxes->GetHighlightTooltip({2, 3}).c_str());
   auto coloured = new REveBoxSet("coloured");
   coloured->Reset(REveBoxSet::kBT_InstancedScaled, true, 32);
   printf("%d\n", coloured->AssertPalette()->GetMaxVal());
   coloured->AddBox(0, 0, 0, 1, 1, 1);
   UChar_t four[] = {1, 2, 3, 4};
   coloured->DigitColor(four);
   coloured->AddBox(1, 0, 0, 1, 1, 1);
   coloured->DigitColor(5, 6, 7);
   printf("%x %x\n", coloured->GetDigit(0)->fValue, coloured->GetDigit(1)->fValue);
   auto single = new REveBoxSet("single");
   single->UseSingleColor();
   single->SetMainColor(kRed);
   single->Reset(REveBoxSet::kBT_InstancedScaled, false, 32);
   single->AddBox(0, 0, 0, 1, 1, 1);
   printf("%d %d\n", single->GetMainColor(), single->IsDigitVisible(single->GetDigit(0)));
   for (int kind = 1; kind < 5; ++kind) {
      single->Reset((REveBoxSet::EBoxType_e)kind, false, 32);
      for (int way = 0; way < 4; ++way)
         try {
            float numbers[24] = {1, 2, 3};
            if (way == 0)
               single->AddBox(numbers);
            else if (way == 1)
               single->AddBox(1, 2, 3);
            else if (way == 2)
               single->AddBox(1, 2, 3, 1, 1, 1);
            else
               single->AddInstanceMat4(numbers);
            printf("%d holds %d\n", kind, way);
         } catch (std::exception &why) {
            printf("%s\n", why.what());
         }
   }
}

void points()
{
   auto set = new REvePointSet("set", "a title", 3);
   printf("%d of %d\n", set->GetSize(), set->GetCapacity());
   for (int i = 0; i < 5; ++i)
      printf("%d ", set->SetNextPoint(i, 2 * i, 3 * i));
   printf("%d ", set->SetPoint(8, 1, 2, 3));
   printf("%d ", set->GrowFor(4));
   printf("%d of %d\n", set->GetSize(), set->GetCapacity());
   set->SetMarkerStyle(22);
   set->SetMarkerColor(kRed);
   REvePointSet copy(*set);
   auto clone = set->CloneElement();
   printf("%s %s %d %d %d, %s %d\n", copy.GetCName(), copy.GetTitle().c_str(), copy.GetSize(), copy.GetMarkerStyle(),
          copy.GetMarkerColor(), clone->GetCName(), dynamic_cast<REvePointSet *>(clone)->GetSize());
   copy.Reset(2);
   printf("%d of %d\n", copy.GetSize(), copy.GetCapacity());
   copy.SetNextPoint(1, 2, 3);
   copy.RefPoint(0).fY = 7;
   copy.RefPoint(0) *= 2;
   printf("%g %g %g\n", copy.RefPoint(0).fX, copy.RefPoint(0).fY, copy.RefPoint(0).fZ);
   auto lines = new REveStraightLineSet("lines");
   lines->AddLine(REveVector(1, 2, 3), REveVector(4, 5, 6));
   lines->AddLine(0, 0, 0, 1, 1, 1);
   lines->AddMarker(REveVector(1, 1, 1));
   lines->AddMarker(0, 0.5);
   lines->SetLine(0, 7, 8, 9, 1, 2, 3);
   lines->SetLine(1, REveVector(7, 8, 9), REveVector(1, 2, 3));
   printf("%d lines, %d markers\n", lines->GetLinePlex().Size(), lines->GetMarkerPlex().Size());
   REveShape::vVector2_t from, hull;
   for (auto &one : {REveVector2(0, 0), REveVector2(2, 0), REveVector2(1, 1), REveVector2(2, 2), REveVector2(0, 2),
                     REveVector2(1, 0)})
      from.push_back(one);
   printf("%d:", REveShape::FindConvexHull(from, hull));
   for (auto &one : hull)
      printf(" %g,%g", one.fX, one.fY);
   puts("");
}

void planes()
{
   auto scene = REveManager::Create()->GetEventScene();
   auto plane = new REveProjectionManager();
   printf("%d %s\n", plane->GetProjection() == nullptr, plane->GetCName());
   scene->AddElement(plane);
   try {
      plane->SetProjection(REveProjection::kPT_Unknown);
   } catch (std::exception &why) {
      printf("%s\n", why.what());
   }
   plane->SetProjection(REveProjection::kPT_RhoZ);
   plane->SetCurrentDepth(4);
   printf("%s, empty %d, depth %g, 2D %d 3D %d\n", plane->GetCName(), plane->GetImportEmpty(), plane->GetCurrentDepth(),
          plane->GetProjection()->Is2D(), plane->GetProjection()->Is3D());
   auto set = new REvePointSet("set");
   set->SetNextPoint(3, 4, 5);
   auto group = new REveElement("group");
   group->AddElement(set);
   auto empty = new REveElement("empty");
   scene->AddElement(group);
   scene->AddElement(empty);
   printf("%d ", plane->ImportElements(empty) == nullptr);
   plane->SetImportEmpty(true);
   printf("%d %d\n", plane->ImportElements(empty) == nullptr, plane->GetImportEmpty());
   auto flat = plane->ImportElements(group);
   auto there = dynamic_cast<REvePointSetProjected *>(flat->FirstChild());
   printf("%s %s, of %s, %d\n", flat->GetCName(), there->GetCName(), there->GetProjectable() == set ? "set" : "another",
          set->HasProjecteds());
   auto &at = there->RefPoint(0);
   printf("%g %g %g, deep %g\n", at.fX, at.fY, at.fZ, there->GetDepth());
   plane->SetCenter(1, 1, 1);
   printf("%g %g %g, %g %g\n", at.fX, at.fY, at.fZ, plane->GetCenter().fX, plane->GetProjection()->RefCenter().fY);
   plane->GetProjection()->SetFixR(50);
   plane->GetProjection()->SetFixZ(60);
   plane->GetProjection()->SetMaxTrackStep(0.5);
   printf("%g %g %g\n", plane->GetProjection()->GetFixR(), plane->GetProjection()->GetFixZ(),
          plane->GetProjection()->GetMaxTrackStep());
   plane->GetProjection()->AddPreScaleEntry(0, 10, 2);
   plane->GetProjection()->ClearPreScales();
   plane->GetProjection()->SetGeoMode(REveProjection::kGM_Segments);
   plane->GetProjection()->SetName("another");
   printf("%d %s\n", plane->GetProjection()->GetGeoMode(), plane->GetProjection()->GetName());
   set->RemoveProjected(there);
   printf("%d\n", set->HasProjecteds());
}

void eve7_sets()
{
   frames();
   palettes();
   REveManager::Create();
   digits();
   points();
   planes();
}
