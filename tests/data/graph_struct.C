// What ROOT 6.40.04 says of a graph structure, in graph_struct-6.40.txt: root -l -b -q graph_struct.C
void graph_struct()
{
   auto c = new TCanvas("c", "c", 800, 600);
   auto gs = new TGraphStruct;
   auto a = gs->AddNode("a b", "A a"), b = gs->AddNode("b");
   auto e = gs->AddEdge(a, b);
   printf("node %d %g %d %d %g, %d %d, %d %d %d '%s'\n", a->GetTextFont(), a->GetTextSize(),
          a->GetTextAlign(), a->GetTextColor(), a->GetTextAngle(), a->GetFillColor(),
          a->GetFillStyle(), a->GetLineColor(), a->GetLineStyle(), a->GetLineWidth(), b->GetTitle());
   printf("edge %d %d %d '%s' '%s'\n", e->GetLineColor(), e->GetLineStyle(), e->GetLineWidth(),
          e->GetName(), e->GetTitle());
   printf("struct '%s' '%s'\n", gs->GetName(), gs->GetTitle());
   auto loose = new TGraphNode("3", "loose");
   gs->AddNode(loose);
   auto further = new TGraphEdge(b, loose);
   gs->AddEdge(further);
   gs->AddNode("alone");
   auto again = gs->AddNode("b", "again");
   printf("again %d %s\n", again == b, b->GetTitle());
   printf("ends %s %s\n", further->GetNode1()->GetName(), further->GetNode2()->GetName());
   printf("held %d %d\n", gs->GetListOfNodes()->GetSize(), gs->GetListOfEdges()->GetSize());
   a->SetTextAngle(30);
   printf("angle %g\n", a->GetTextAngle());
   gs->SetMargin(20);
   printf("layout %d\n", gs->Layout());
   gs->Draw();
   double x1, y1, x2, y2;
   c->GetRange(x1, y1, x2, y2);
   printf("range %g %g %g %g\n", x1, y1, x2, y2);
   for (auto o : *c->GetListOfPrimitives())
      printf("%s %s\n", o->ClassName(), o->GetName());
   gs->DumpAsDotFile("");
   gs->DumpAsDotFile("graph_struct.dot");
   std::ifstream dot("graph_struct.dot");
   for (std::string line; std::getline(dot, line);)
      printf("%s\n", line.c_str());
   TGraphEdge none;
   printf("none %d\n", none.GetNode1() == nullptr);
   TGraphStruct empty;
   printf("empty %d\n", empty.Layout());
}
