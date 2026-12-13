// What a RooLagrangianMorphFunc of morphing-6.40.root's samples comes to, as numbers.
void show(const char *what, double value)
{
   printf("%s %.12g\n", what, value);
}

void report(RooLagrangianMorphFunc &morph)
{
   for (double bsm : {0.0, 0.5, -1.5, 2.0}) {
      morph.setParameter("bsm", bsm);
      for (double pt : {1.0, 3.0, 7.0}) {
         static_cast<RooRealVar *>(morph.getObservable())->setVal(pt);
         show("value", morph.getVal());
      }
      for (std::string one : morph.getSamples())
         show(one.c_str(), morph.getSampleWeight(one.c_str())->getVal());
      std::unique_ptr<TH1> hist{morph.createTH1("h")};
      std::unique_ptr<TH1> correlated{morph.createTH1("hc", true)};
      for (int i = 1; i <= 4; ++i) {
         show("content", hist->GetBinContent(i));
         show("error", hist->GetBinError(i));
         show("correlated", correlated->GetBinError(i));
      }
      show("events", morph.expectedEvents());
      show("uncertainty", morph.expectedUncertainty());
   }
   show("parameters", morph.nParameters());
   show("polynomials", morph.nPolynomials());
   show("samples", morph.nSamples());
   show("sm used", morph.isParameterUsed("sm"));
   show("bsm used", morph.isParameterUsed("bsm"));
   TMatrixD matrix = morph.getMatrix();
   TMatrixD inverse = morph.getInvertedMatrix();
   for (int i = 0; i < matrix.GetNrows(); ++i)
      for (int j = 0; j < matrix.GetNrows(); ++j) {
         show("matrix", matrix(i, j));
         show("inverse", inverse(i, j));
      }
}

void morphing_report(const char *file)
{
   RooMsgService::instance().setGlobalKillBelow(RooFit::WARNING);
   RooRealVar sm("sm", "sm", 1, 0, 2);
   RooRealVar bsm("bsm", "bsm", 0, -2, 2);
   bsm.setAttribute("NewPhysics", true);

   RooLagrangianMorphFunc::Config one;
   one.fileName = file;
   one.observableName = "pt";
   one.folderNames = {"only_sm", "only_bsm", "both"};
   one.couplings.add(sm);
   one.couplings.add(bsm);
   RooLagrangianMorphFunc whole("whole", "whole", one);
   report(whole);

   // a production and a decay vertex, only the first with new physics: the same three terms
   RooLagrangianMorphFunc::Config two;
   two.fileName = file;
   two.observableName = "pt";
   two.folderNames = {"only_sm", "both", "far"};
   two.prodCouplings.add(sm);
   two.prodCouplings.add(bsm);
   two.decCouplings.add(sm);
   RooLagrangianMorphFunc split("split", "split", two);
   report(split);

   show("one vertex", split.countSamples(2, 0, 0));
   show("two vertices", split.countSamples(1, 1, 1));
}
