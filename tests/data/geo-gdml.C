void mat(const TGeoMatrix *m) { const double *r = m->GetRotationMatrix(); const double *t = m->GetTranslation();
  for (int i = 0; i < 9; i++) printf(" %.9g", r[i] + 0.); printf(" |"); for (int i = 0; i < 3; i++) printf(" %.9g", t[i] + 0.); printf("\n"); }
void geo_gdml(const char *f) {
  auto g = TGeoManager::Import(f);
  printf("%s %s\n", g->GetName(), g->GetTitle());
  for (int i = 0; i < g->GetListOfMaterials()->GetSize(); i++) { auto m = (TGeoMaterial *)g->GetListOfMaterials()->At(i);
    printf("M %s %d %.9g %.9g %.9g %.9g %d\n", m->GetName(), m->IsMixture(), m->GetA(), m->GetZ(), m->GetDensity(), m->GetRadLen(), m->GetNelements());
    for (int j = 0; j < m->GetNelements(); j++) { auto e = m->GetElement(j); printf("  E %s %s %d %.9g\n", e->GetName(), e->GetTitle(), e->Z(), e->A()); }
    if (m->IsMixture()) for (int j = 0; j < m->GetNelements(); j++) printf("  W %.9g\n", ((TGeoMixture *)m)->GetWmixt()[j]);
    for (int j = 0; j < m->GetNproperties(); j++) printf("  P %s\n", m->GetPropertyRef(j));
    for (int j = 0; j < m->GetNconstProperties(); j++) printf("  C %s\n", m->GetConstPropertyRef(j)); }
  TIter nm(g->GetListOfMedia()); while (auto m = (TGeoMedium *)nm()) printf("D %s %d\n", m->GetName(), m->GetId());
  TIter nv(g->GetListOfVolumes()); while (auto v = (TGeoVolume *)nv()) { printf("V %s %s %s %d\n", v->GetName(), v->GetShape()->GetName(), v->GetShape()->ClassName(), v->GetNdaughters());
    for (int i = 0; i < v->GetNdaughters(); i++) { printf("  N %s %d", v->GetNode(i)->GetName(), v->GetNode(i)->GetNumber()); mat(v->GetNode(i)->GetMatrix()); } }
  TIter ns(g->GetListOfShapes()); while (auto s = (TGeoBBox *)ns()) { printf("S %s %s %.7g %.7g %.7g\n", s->GetName(), s->ClassName(), s->GetDX(), s->GetDY(), s->GetDZ());
    if (s->IsComposite()) { auto b = ((TGeoCompositeShape *)s)->GetBoolNode(); printf("  %d %s %s", (int)b->GetBooleanOperator(), b->GetLeftShape()->GetName(), b->GetRightShape()->GetName()); mat(b->GetLeftMatrix()); mat(b->GetRightMatrix()); } }
  auto t = (TGeoTrap *)g->GetListOfShapes()->FindObject("tp"); printf("%g %g %g %g %g %g %g %g %g %g %g\n", t->GetDz(), t->GetTheta(), t->GetPhi(), t->GetH1(), t->GetBl1(), t->GetTl1(), t->GetAlpha1(), t->GetH2(), t->GetBl2(), t->GetTl2(), t->GetAlpha2());
  auto h = (TGeoHype *)g->GetListOfShapes()->FindObject("hy"); printf("%g %g %g %g %g\n", h->GetRmin(), h->GetStIn(), h->GetRmax(), h->GetStOut(), h->GetDz());
  auto s = (TGeoSphere *)g->GetListOfShapes()->FindObject("sp"); printf("%g %g %g %g %g %g\n", s->GetRmin(), s->GetRmax(), s->GetTheta1(), s->GetTheta2(), s->GetPhi1(), s->GetPhi2());
  auto c = (TGeoConeSeg *)g->GetListOfShapes()->FindObject("cs"); printf("%g %g %g %g %g %g %g\n", c->GetDz(), c->GetRmin1(), c->GetRmax1(), c->GetRmin2(), c->GetRmax2(), c->GetPhi1(), c->GetPhi2());
  auto u = (TGeoTubeSeg *)g->GetListOfShapes()->FindObject("ts"); printf("%g %g %g %g %g\n", u->GetRmin(), u->GetRmax(), u->GetDz(), u->GetPhi1(), u->GetPhi2());
  auto p = (TGeoPara *)g->GetListOfShapes()->FindObject("pa"); printf("%g %g %g %g %g %g\n", p->GetX(), p->GetY(), p->GetZ(), p->GetAlpha(), p->GetTheta(), p->GetPhi());
  TIter n1(g->GetListOfGDMLMatrices()); while (auto o = n1()) o->Print();
  TIter n2(g->GetListOfOpticalSurfaces()); while (auto o = n2()) o->Print();
  TIter n3(g->GetListOfSkinSurfaces()); while (auto o = n3()) o->Print();
  TIter n4(g->GetListOfBorderSurfaces()); while (auto o = n4()) o->Print();
  for (int i = 0; i < g->GetNproperties(); i++) { TString n; double v = g->GetProperty(i, n); printf("K %s %.9g\n", n.Data(), v); }
}
