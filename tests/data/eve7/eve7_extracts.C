// Solids saved to a file as their extracts, read back, and shapes cut in polygons.
#include <ROOT/REveGeoPolyShape.hxx>
#include <ROOT/REveGeoShape.hxx>
#include <ROOT/REveGeoShapeExtract.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REveRenderData.hxx>
#include <ROOT/REveTrans.hxx>
#include <TFile.h>
#include <TGeoCompositeShape.h>
#include <TGeoManager.h>
#include <TGeoMatrix.h>
#include <TGeoTube.h>
#include <TList.h>
#include <cstdio>

using namespace ROOT::Experimental;

void told(REveGeoShape *of, int depth)
{
   printf("%*s%s '%s' color %d %d line %d, %d%d%d%d, %s '%s' at %g %g %g, %d in\n", depth, "", of->GetCName(),
          of->GetTitle().c_str(), of->GetMainColor(), of->GetMainTransparency(), of->GetLineColor(), of->GetRnrSelf(),
          of->GetRnrChildren(), of->GetDrawFrame(), of->GetMiniFrame(),
          of->GetShape() ? of->GetShape()->ClassName() : "nothing", of->GetShape() ? of->GetShape()->GetName() : "",
          of->RefMainTrans()(1, 4), of->RefMainTrans()(2, 4), of->RefMainTrans()(3, 4), of->NumChildren());
   for (auto one : of->RefChildren())
      told(dynamic_cast<REveGeoShape *>(one), depth + 2);
}

void told(REveGeoPolyShape *of, const char *what)
{
   printf("%s: %d faces, %d numbers, %d words, half %g %g %g\n", what, of->GetNumFaces(), (int)of->GetVertices().size(),
          (int)of->GetPolyDesc().size(), of->GetDX(), of->GetDY(), of->GetDZ());
   for (auto x : of->GetVertices())
      printf("%g ", x);
   puts("");
   for (auto at : of->GetPolyDesc())
      printf("%d ", at);
   puts("");
   REveRenderData drawn("a function");
   of->FillRenderData(drawn);
   printf("%s: %d %d %d %d\n", drawn.GetRnrFunc().c_str(), drawn.SizeV(), drawn.SizeN(), drawn.SizeI(), drawn.SizeT());
}

void family()
{
   auto a = new REveGeoShape("A", "the top");
   auto tube = new TGeoTube("tube", 1, 2, 3);
   a->SetShape(tube);
   a->SetMainColor(kBlue);
   a->SetMainTransparency(30);
   a->SetLineColor(kOrange);
   a->RefMainTrans().SetPos(1, 2, 3);
   auto b = new REveGeoShape("B");
   b->SetShape(new TGeoBBox("box", 1, 2, 3));
   b->SetRnrSelf(false);
   b->SetMiniFrame(false);
   b->SetDrawFrame(false);
   a->AddElement(b);
   auto c = new REveGeoShape("C");
   c->SetShape(tube);
   c->SetRnrChildren(false);
   b->AddElement(c);
   a->AddElement(new REveGeoShape("E"));
   new TGeoBBox("one", 2, 2, 2);
   new TGeoBBox("two", 1, 1, 3);
   auto cut = new REveGeoShape("cut");
   cut->SetShape(new TGeoCompositeShape("both", "one-two"));
   a->AddElement(cut);
   a->SaveExtract("family.root", "Family");
}

void back()
{
   auto file = TFile::Open("family.root", "UPDATE");
   auto saved = (REveGeoShapeExtract *)file->Get("Family");
   printf("%s '%s' %d %d, %d%d%d%d\n", saved->GetName(), saved->GetTitle(), saved->HasElements(),
          saved->GetElements()->GetSize(), saved->GetRnrSelf(), saved->GetRnrElements(), saved->GetRnrFrame(),
          saved->GetMiniFrame());
   auto read = REveGeoShape::ImportShapeExtract(saved, nullptr);
   told(read, 0);
   auto inner = (REveGeoShapeExtract *)saved->GetElements()->At(0);
   auto same = (REveGeoShapeExtract *)inner->GetElements()->At(0);
   printf("one tube %d\n", same->GetShape() == saved->GetShape());
   told(dynamic_cast<REveGeoPolyShape *>(((REveGeoShapeExtract *)saved->GetElements()->At(2))->GetShape()), "read");
   Float_t colour[4] = {0.1f, 0.5f, 0.9f, 0.333f};
   saved->SetRGBA(colour);
   saved->SetRGBALine(colour);
   printf("%g %g\n", saved->GetRGBA()[3], saved->GetRGBALine()[1]);
   auto again = REveGeoShape::ImportShapeExtract(saved, dynamic_cast<REveGeoShape *>(read->FirstChild()));
   printf("%d %d %d, %d\n", again->GetMainColor() > 0, again->GetLineColor() > 0, again->GetMainTransparency(),
          read->FirstChild()->NumChildren());
   file->cd();
   read->WriteExtract("Again");
   file->ls();
   file->Close();
}

void polygons()
{
   for (bool triangles : {true, false})
      for (bool normals : {false, true}) {
         REveGeoPolyShape::SetAutoEnforceTriangles(triangles);
         REveGeoPolyShape::SetAutoCalculateNormals(normals);
         printf("triangles %d normals %d\n", REveGeoPolyShape::GetAutoEnforceTriangles(),
                REveGeoPolyShape::GetAutoCalculateNormals());
         REveGeoPolyShape box, tube, cut, few;
         box.BuildFromShape(new TGeoBBox(1, 2, 3));
         told(&box, "box");
         tube.BuildFromShape(new TGeoTube(1, 2, 3), 4);
         told(&tube, "tube");
         few.BuildFromShape(new TGeoTube(0, 2, 3), 2);
         printf("few %d\n", few.GetNumFaces());
         cut.BuildFromComposite(new TGeoCompositeShape("one-two"), 4);
         told(&cut, "cut");
         if (!triangles) {
            cut.EnforceTriangles();
            cut.CalculateNormals();
            told(&cut, "cut again");
         }
      }
   REveGeoPolyShape::SetAutoEnforceTriangles(true);
   REveGeoPolyShape::SetAutoCalculateNormals(false);
}

void eve7_extracts()
{
   REveManager::Create();
   new TGeoManager("g", "g");
   family();
   back();
   polygons();
}
