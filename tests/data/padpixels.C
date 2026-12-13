// Where points of a pad are among its canvas's pixels, as ROOT 6.40.04 has it: what this prints
// is padpixels.txt. Run as root -b -q -l padpixels.C.
void one(const char *n, TVirtualPad *p)
{
   printf("%s %d %d %d %d | %d %d %d %d | %d %d %d %d | %d %d\n", n, p->XtoAbsPixel(1.3), p->YtoAbsPixel(1.3), p->XtoPixel(1.3), p->YtoPixel(1.3), p->UtoAbsPixel(.3), p->VtoAbsPixel(.3), p->UtoPixel(.3), p->VtoPixel(.3), p->XtoAbsPixel(1e9), p->XtoAbsPixel(-1e9), p->YtoAbsPixel(1e9), p->YtoAbsPixel(-1e9), p->GetWw(), p->GetWh());
   printf("  %.6f %.6f %.6f %.6f\n", p->AbsPixeltoX(37), p->AbsPixeltoY(41), p->PixeltoX(37), p->PixeltoY(41));
}
void padpixels()
{
   TCanvas *c = new TCanvas("c","c",304,228);
   c->Divide(2,2,.02,.03);
   one("c",c); TVirtualPad *p = c->cd(3);
   one("p",p);
   p->Range(-2,-1,3,6);
   one("ranged",p);
   printf("%g %g %g %g\n", p->GetUxmin(), p->GetUymin(), p->GetUxmax(), p->GetUymax());
   p->RangeAxis(-1,0,2,5);
   printf("%g %g %g %g\n", p->GetUxmin(), p->GetUymin(), p->GetUxmax(), p->GetUymax());
   p->RangeAxis(2,0,1,5);
   c->cd(2);
   TH1F *h = new TH1F("h","h",10,0,4);
   h->Fill(1);
   h->Draw();
   c->Update();
   one("hist",gPad);
   printf("%g %g %g %g\n",gPad->GetX1(),gPad->GetUymin(),gPad->GetUxmax(),gPad->GetUymax());
   gPad->SetCanvasSize(400,300);
   one("sized",gPad);
}
