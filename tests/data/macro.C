// Writes macro.root: a TMacro of three lines and its parameters, as ROOT 6.40
// streams them. Run with: root -b -q macro.C
void macro()
{
   TFile *f = TFile::Open("macro.root", "RECREATE");
   TMacro m("hello", "a macro for the file");
   m.AddLine("void hello() {");
   m.AddLine("  printf(\"hi\\n\");");
   m.AddLine("}");
   f->WriteObject(&m, "macro");
   delete f;
}
