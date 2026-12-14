// What ROOT 6.40 tells a page of texts and of axes at the origin, and how the box round a set is coloured.
#include <ROOT/REveManager.hxx>
#include <ROOT/REveViewer.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveText.hxx>
#include <ROOT/REveTrans.hxx>
#include <ROOT/REveFrameBox.hxx>
#include <cstdio>
using namespace ROOT::Experimental;

void says(REveText *t)
{
   printf("%s '%s' %s %g %g %g %d %d\n", t->GetCName(), t->GetText().c_str(), t->GetFont().c_str(), t->GetFontSize(),
          t->GetFontHinting(), t->GetExtraBorder(), t->GetMode(), (int)t->GetTextColor());
}

void paints(UChar_t *c)
{
   printf("%d %d %d %d\n", c[0], c[1], c[2], c[3]);
}

void eve7_texts()
{
   auto m = REveManager::Create();
   auto s = m->GetEventScene();
   m->GetDefaultViewer()->SetAxesType(REveViewer::EAxesType::kAxesOrigin);

   auto a = new REveText();
   says(a);
   s->AddElement(a);

   auto b = new REveText("placed", "on the screen");
   b->SetText("Čüšék \"x\"");
   b->SetFont("LiberationSerif-Regular");
   b->SetPosition(REveVector(0.02, 0.9, 0.2));
   b->SetFontSize(0.05);
   b->SetTextColor(kWhite);
   b->SetFillAlpha(228);
   b->SetLineAlpha(100);
   b->SetLineWidth(3);
   b->SetDrawFrame(false);
   says(b);
   s->AddElement(b);

   auto c = new REveText("turned");
   c->SetMode(0);
   c->SetText("in the world");
   c->SetFontHinting(0.5);
   c->SetExtraBorder(0.4);
   c->SetPosition(REveVector(1, 2, 3));
   c->SetPosX(4);
   c->SetPosY(5);
   auto &t = c->RefMainTrans();
   t.SetRotByAngles(0.1, 0.2, 0.3);
   t.SetPos(10, 20, 30);
   c->SetFontSize(12);
   c->SetMainColor(kRed);
   c->SetMainTransparency((Char_t)30);
   says(c);
   s->AddElement(c);

   REveFrameBox f;
   paints(f.GetFrameRGBA());
   paints(f.GetBackRGBA());
   f.SetFrameColor(kCyan);
   f.SetBackColor(kRed);
   printf("%d %d\n", (int)f.GetFrameColor(), (int)f.GetBackColor());
   paints(f.GetFrameRGBA());
   paints(f.GetBackRGBA());
   f.SetBackColorRGBA(120, 121, 122, 20);
   f.SetFrameColorRGBA(0, 0, 255);
   printf("%d %d\n", (int)f.GetFrameColor(), (int)f.GetBackColor());
   paints(f.GetFrameRGBA());
   paints(f.GetBackRGBA());
}
