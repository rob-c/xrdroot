void twice(int *n) { *n *= 2; }
void half(double *x) { *x /= 2; }
void make(TNamed **n) { *n = new TNamed("made", "by address"); }
int ours = 5;
TNamed *held = nullptr;
void line_addresses()
{
   gROOT->ProcessLine("int line_n = 3;");
   gROOT->ProcessLine("twice(&line_n);");
   gROOT->ProcessLine("twice(&line_n);");
   gROOT->ProcessLine("printf(\"%d\\n\", line_n);");
   gROOT->ProcessLine("double line_x = 3;");
   gROOT->ProcessLine("half(&line_x);");
   gROOT->ProcessLine("printf(\"%g\\n\", line_x);");
   gROOT->ProcessLine("TNamed *line_p = nullptr;");
   gROOT->ProcessLine("make(&line_p);");
   gROOT->ProcessLine("printf(\"%s %s\\n\", line_p->GetName(), line_p->GetTitle());");
   gROOT->ProcessLine("twice(&ours);");
   printf("%d\n", ours);
   gROOT->ProcessLine("make(&held);");
   printf("%s\n", held->GetName());
   gROOT->ProcessLine("int *where = &line_n;");
   gROOT->ProcessLine("*where = 7;");
   gROOT->ProcessLine("printf(\"%d %d\\n\", line_n, *where);");
   gROOT->ProcessLine("TNamed line_o(\"object\", \"t\");");
   gROOT->ProcessLine("TNamed *to = &line_o;");
   gROOT->ProcessLine("to->SetTitle(\"changed\");");
   gROOT->ProcessLine("printf(\"%s\\n\", line_o.GetTitle());");
}
