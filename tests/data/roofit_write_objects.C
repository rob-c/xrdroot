// The donor of the records xrdroot writes for RooFit's objects on their own: datasets of every
// kind, a fit result, a frame, and the workspaces HistFactory makes of two channels. Run with
// ROOT 6.40.04, in this directory: root -b -q -l roofit_write_objects.C
using namespace RooFit;

void datasets(RooRealVar &x)
{
   RooRealVar y("y", "y", 0, 40), w("w", "w", 1, 0, 5), we("we", "we", 1, 0, 5);
   RooCategory c("c", "c", {{"a", 0}, {"b", 1}});
   we.setError(0.1);
   RooDataSet plain("plain", "plain title", {x, c});
   RooDataSet weighted("weighted", "weighted", {x, w}, WeightVar("w"));
   RooDataSet errors("errors", "errors", {x, we}, WeightVar("we"), StoreError({x, we}));
   for (int i = 0; i < 3; ++i) {
      x.setVal(i + .5);
      x.setError(.1 * i);
      c.setIndex(i % 2);
      plain.add({x, c});
      weighted.add(x, 1 + i / 2.);
      errors.add(x, 1 + i, .5);
   }
   for (auto *one : {&plain, &weighted, &errors})
      one->Write();
   x.removeError();
   x.setBins(4);
   RooDataHist("binned", "binned title", x, weighted).Write();
   RooDataHist both("both", "both", {x, c}, plain);
   both.get(1);
   both.Write();
   x.Write();
   c.Write();
   RooArgSet(x, y).Write("set");
   RooArgList(x, y).Write("list");
}

void fitted(RooRealVar &x)
{
   RooRealVar m("m", "m", 5, 0, 10), s("s", "s", 2, .1, 10), k("k", "k", 1);
   RooFormulaVar width("width", "s*k", {s, k});
   RooGaussian g("g", "g", x, m, width);
   std::unique_ptr<RooDataSet> data{g.generate(x, 200)};
   std::unique_ptr<RooFitResult> result{g.fitTo(*data, Save(), PrintLevel(-1))};
   result->Write("fit");
   RooPlot *frame = x.frame(Title("frame"));
   data->plotOn(frame);
   g.plotOn(frame);
   frame->Write("frame");
}

TH1 *counts(const char *name, double first, double second)
{
   auto *made = new TH1F(name, name, 2, 1, 2);
   made->SetBinContent(1, first);
   made->SetBinContent(2, second);
   made->SetDirectory(nullptr);
   return made;
}

void channel()
{
   using namespace RooStats::HistFactory;
   Measurement meas("meas", "meas");
   meas.SetPOI("mu");
   meas.SetLumiRelErr(0.1);
   Channel one("one");
   one.SetData(counts("data", 122, 112));
   one.SetStatErrorConfig(0.05, "Poisson");
   Sample signal("signal"), flat("flat");
   signal.SetHisto(counts("signal", 20, 10));
   signal.AddNormFactor("mu", 1, 0, 3);
   signal.AddOverallSys("syst", 0.95, 1.05);
   flat.SetHisto(counts("flat", 100, 100));
   flat.ActivateStatError();
   one.AddSample(signal);
   one.AddSample(flat);
   meas.AddChannel(one);
   std::unique_ptr<RooWorkspace> made{MakeModelAndMeasurementFast(meas)};
   made->writeToFile("roofit-write-histfactory-6.40.root");
}

// Every other piece a channel's model is made of: shape systematics, and parameters whose
// constraints are gamma and log-normal.
void pieces()
{
   using namespace RooStats::HistFactory;
   Measurement meas("pieces", "pieces");
   meas.SetPOI("mu");
   meas.SetLumiRelErr(0.1);
   meas.AddGammaSyst("gamma", 0.1);
   meas.AddLogNormSyst("lognormal", 0.2);
   Channel one("one");
   one.SetData(counts("data", 122, 112));
   Sample signal("signal");
   signal.SetHisto(counts("signal", 120, 110));
   signal.AddNormFactor("mu", 1, 0, 3);
   signal.AddOverallSys("gamma", 0.9, 1.1);
   signal.AddOverallSys("lognormal", 0.8, 1.2);
   HistoSys shape;
   shape.SetName("shape");
   shape.SetHistoLow(counts("low", 110, 115));
   shape.SetHistoHigh(counts("high", 130, 105));
   signal.AddHistoSys(shape);
   one.AddSample(signal);
   meas.AddChannel(one);
   std::unique_ptr<RooWorkspace> made{MakeModelAndMeasurementFast(meas)};
   made->SetName("pieces");
   made->writeToFile("roofit-write-histfactory-6.40.root", false);
}

void roofit_write_objects()
{
   RooMsgService::instance().setGlobalKillBelow(WARNING);
   RooRandom::randomGenerator()->SetSeed(1);
   TFile file("roofit-write-objects-6.40.root", "RECREATE");
   RooRealVar x("x", "x", 0, 10);
   datasets(x);
   fitted(x);
   file.Close();
   channel();
   pieces();
}
