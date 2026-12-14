   TGraphStruct *graphstruct = new TGraphStruct();
   TGraphNode *n0 = graphstruct->AddNode("n0", "A \"a\"");
   n0->SetFillColor(TColor::GetColor("#cc99ff"));
   n0->SetFillStyle(3004);
   n0->SetTextAlign(11);
   n0->SetTextColor(TColor::GetColor("#ff0000"));
   n0->SetTextFont(62);
   n0->SetTextSize(0.05);
   TGraphNode *9 x = graphstruct->AddNode("9 x", "b");
   9 x->SetFillColor(19);
   9 x->SetFillStyle(1001);
   9 x->SetLineColor(TColor::GetColor("#0000ff"));
   9 x->SetLineStyle(2);
   9 x->SetLineWidth(3);
   9 x->SetTextAlign(11);
   9 x->SetTextColor(1);
   9 x->SetTextFont(132);
   9 x->SetTextSize(0.05);
   
   TGraphEdge *graphedge = new TGraphEdge(n0, 9 x);
   graphstruct->AddEdge(graphedge);
   graphedge->SetLineColor(TColor::GetColor("#cc3333"));
   graphedge->SetLineStyle(2);
   graphedge->SetLineWidth(4);
   
   graphedge = new TGraphEdge(9 x, n0);
   graphstruct->AddEdge(graphedge);
   graphstruct->Draw();
