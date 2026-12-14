// What TTree::Draw's arithmetic makes of what has no value, as ROOT 6.40 printed it.
void tree_edges() {
   TTree tree("t", "t");
   double x;
   int n, v[3];
   tree.Branch("x", &x);
   tree.Branch("n", &n);
   tree.Branch("v", v, "v[n]/I");
   int at = 0;
   for (double value : {-705., -2., -1., -0.5, 0., 0.5, 1., 2., 800.}) {
      x = value;
      n = at++ % 4;
      for (int i = 0; i < n; i++) v[i] = i - 1;
      tree.Fill();
   }
   const char *each[] = {
      "log(x)", "log10(x)", "sqrt(x)", "asin(x)", "acos(x)", "acosh(x)", "atanh(x)", "exp(x)", "exp(-x)",
      "exp(x*350)", "tan(x)", "tanh(x)", "x/0", "x/x", "0/x", "1/(x-x)", "x%0", "n%0", "n/0", "n%n", "7%n",
      "5%x", "-7%3", "fmod(x,0)", "fmod(5,x)", "pow(x,0.5)", "x^0.5", "x^(-1)", "pow(0,x)", "atan2(x,0)",
      "log2(x)", "TMath::Log(x)", "TMath::Sqrt(x)", "TMath::Exp(x*350)",
      "x/0==0", "log(x)>-1", "!(1/x)", "cosh(x)", "sinh(x*350)", "min(x,0)", "int(x/0)"};
   for (auto text : each) {
      TTreeFormula formula("f", text, &tree);
      printf("%s:", text);
      for (int i = 0; i < tree.GetEntries(); i++) {
         tree.LoadTree(i);
         printf(" %.9g", formula.EvalInstance());
      }
      printf("\n");
   }
   for (auto text : {"log(v)", "sqrt(v)", "1/v", "v%0", "v/x", "Sum$(1/v)", "Max$(log(v))"}) {
      tree.Draw(TString(text) + ">>h(40,-5,5)", "", "goff");
      auto h = (TH1 *)gDirectory->Get("h");
      printf("%s: %lld selected, %g entries, mean %.9g\n", text, tree.GetSelectedRows(), h->GetEntries(), h->GetMean());
   }
   for (auto text : {"1/x", "log(x)", "sqrt(x)>1", "x%0", "x && 1/x", "1/v", "log(x)==0"})
      printf("%s: %lld\n", text, tree.GetEntries(text));
   tree.Scan("x:log(x):1/x:sqrt(x):n%0:v/0");
}
