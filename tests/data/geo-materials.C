void chain(TGeoElementRN *e){ TGeoElemIter it(e, 1e-3); TGeoElementRN *x; int n=0; while((x=it.Next())){ if(n<4) it.Print(); n++; } printf("%s chains %d level %d\n", e->GetName(), n, it.GetLevel()); }
void geo_materials(){
  auto g=new TGeoManager("g","t"); auto t=g->GetElementTable();
  printf("%d %d %d %d\n",t->GetNelements(),t->GetNelementsRN(),t->HasRNElements(),t->HasDefaultElements());
  auto al=new TGeoMaterial("Al",26.98,13,2.7); al->Print(); auto u=new TGeoMaterial("U",238.03,92,18.95,-0.32,-12); u->Print();
  auto v=new TGeoMaterial("Vac",0,0,0); v->Print(); auto h=new TGeoMaterial("H",1.00794,1,0.0708); h->Print(); auto be=new TGeoMaterial("Be",9.01,4,1.848,35.3,36.7); be->Print();
  printf("%.17g %.17g %d\n",al->GetTemperature(),al->GetPressure(),al->GetState()); printf("%.14g %.14g\n",al->GetRadLen(),al->GetIntLen());
  auto st=new TGeoMaterial("Gas",39.95,18,0.00166,TGeoMaterial::kMatStateGas,300.,5.); st->Print(); printf("%g %g %d\n",st->GetTemperature(),st->GetPressure(),st->GetState());
  auto m=new TGeoMixture("Mylar",3,1.39); m->AddElement(12.01,6,0.625); m->AddElement(1.008,1,0.042); m->Print(); m->AddElement(12.01,6,0.1); m->Print();
  auto ox=t->FindElement("Oxygen"); ox->Print(); m->AddElement(ox,0.333); m->Print(); m->AddElement(ox,0.1); m->Print();
  auto w=new TGeoMixture("Water",2,1.); w->AddElement(t->GetElement(1),2); w->AddElement(t->GetElement(8),1); w->Print(); w->AddElement(t->GetElement(8),1); w->Print(); printf("%d\n",w->GetNmixt()[1]);
  auto d=new TGeoMixture("CO2",2,0.00184); d->DefineElement(0,6,1); d->DefineElement(1,8,2); d->Print();
  auto x=new TGeoMixture("both",2,1.1); x->AddElement(w,0.4); x->AddElement(al,0.6); x->AddElement(m,0.1); x->Print();
  auto e=new TGeoElement("enrU","enriched",2); e->AddIsotope(new TGeoIsotope("U235",92,235,235.044),0.9); e->AddIsotope(new TGeoIsotope("U238",92,238,238.051),0.1); e->Print(); printf("%d %d %g %s %g\n",e->Z(),e->N(),e->Neff(),e->GetIsotope(1)->GetName(),e->GetRelativeAbundance(0));
  auto eu=new TGeoMaterial("EU",e,19.); eu->Print(); TGeoIsotope::FindIsotope("U235")->Print(); t->Print("I");
  for(int z: {1,3,6,50,92}) { auto el=t->GetElement(z); printf("%s %.12g %.12g %d\n",el->GetName(),el->GetfCoulomb(),el->GetfRadTsai(),el->N()); }
  auto c=t->GetElementRN(14,6); c->Print(); printf("%.12g %d\n",c->GetSpecificActivity(),c->ENDFCode()); auto cs=t->GetElementRN(137,55); cs->Print(); chain(cs); auto u8=t->GetElementRN(238,92); u8->Print(); chain(u8); chain(t->GetElementRN(99,42));
  auto tc=t->GetElementRN(99,43,1); tc->Print(); printf("%d\n",t->GetNelementsRN());
  auto mo=new TGeoMaterial("Mo",t->GetElementRN(99,42),10.2); TObjArray pop; mo->FillMaterialEvolution(&pop); for(int i=0;i<pop.GetEntriesFast();i++){ auto r=((TGeoElementRN*)pop.At(i))->Ratio(); r->Print(); printf("%.12g %.12g\n",r->Concentration(1e5),r->Concentration(1e7)); }
  auto dm=mo->DecayMaterial(3e5); dm->Print(); auto mx=new TGeoMixture("mx",2,5.); mx->AddElement(t->GetElementRN(99,42),0.3); mx->AddElement(t->GetElement(26),0.7); mx->DecayMaterial(1e6)->Print(); printf("%.12g %.12g\n",mx->GetSpecificActivity(),mx->GetSpecificActivity(0));
  printf("%d\n",al->DecayMaterial(5.)==al); auto uu=new TGeoMaterial("UU",u8,19.); uu->DecayMaterial(1e17)->Print(); uu->DecayMaterial(1.)->Print();
  TString s; TGeoDecayChannel::DecayName(6,s); printf("%s\n",s.Data()); TGeoDecayChannel::DecayName(0,s); printf("%s\n",s.Data());
  printf("%s %d\n",al->GetElement()->GetName(),al->GetElement()->IsUsed()); t->Print("U"); printf("%d\n", t->CheckTable());
}
