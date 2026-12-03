/// What ROOT 6.40.04 finds fitting three two-variable shapes to the three histograms
/// `two_variable_hists.C` writes, and what its `TF2::Integral` gives - the JSON that
/// `tests/data/two-variable-fits.json` holds.
///
/// Run in this directory, with the histograms already written:
///
///     root -b -q two_variable_hists.C
///     root -b -q two_variable_fits.C
///
/// Three shapes (`xygaus`, `bigaus`, `xylandau`) are each fitted to each histogram with a
/// chi-square (`QS`) and with a Poisson likelihood (`QSL`), so eighteen fits and two rows
/// apiece. `root` is the fit as ROOT makes it, `HFitImpl::Init2DGaus` choosing the start;
/// `seeded` is the same fit with the parameters `xrdroot.fit.guesses.peak_seed_2d`
/// computes set on the function first, and option `B` telling ROOT to leave them there.
/// The pair says which of ROOT's failures belong to its seed and which to the shape.
#include <TAxis.h>
#include <TFile.h>
#include <TF2.h>
#include <TFitResult.h>
#include <TFitResultPtr.h>
#include <TH2D.h>
#include <TMath.h>
#include <TROOT.h>
#include <TString.h>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <string>
#include <vector>

/// A number as JSON, or `null` where ROOT's own value is not a number. Python's `json`
/// reads the result, and `null` is how a parameter that never converged is written.
static void number(std::ostream & out, double v)
{
   if (!std::isfinite(v))
      out << "null";
   else
      out << std::setprecision(17) << v;
}

/// `peak_seed_2d`: the moments of the points the fit uses, and one peak's height.
///
/// The width along an axis is the finest step between one point and the next that is not
/// nought - a cell's width - because `Init2DGaus`'s own "finest step" is nought along x
/// for a histogram, whose points come row by row. The height is
/// `0.5 (valmax + wx*wy*N/(2 pi sigma_x sigma_y))`: one peak's height, where ROOT
/// multiplies two one-variable heights together. `use_empty` keeps the empty cells, as a
/// likelihood fit does.
static void peak_seed(TH2D * h, bool use_empty, double * pars)
{
   TAxis * ax = h->GetXaxis();
   TAxis * ay = h->GetYaxis();
   double n = 0, sx = 0, sxx = 0, sy = 0, syy = 0, sxy = 0, vmax = 0;
   for (int i = 1; i <= ax->GetNbins(); ++i)
      for (int j = 1; j <= ay->GetNbins(); ++j) {
         if (!use_empty && h->GetBinError(i, j) <= 0) continue;
         double v = h->GetBinContent(i, j);
         double x = ax->GetBinCenter(i), y = ay->GetBinCenter(j);
         n += v;
         sx += v * x;
         sxx += v * x * x;
         sy += v * y;
         syy += v * y * y;
         sxy += v * x * y;
         if (v > vmax) vmax = v;
      }
   double wx = ax->GetBinWidth(1), wy = ay->GetBinWidth(1);
   double mx = sx / n, my = sy / n;
   double vx = sxx / n - mx * mx, vy = syy / n - my * my;
   double rx = vx > 0 ? std::sqrt(vx) : 1.0;
   double ry = vy > 0 ? std::sqrt(vy) : 1.0;
   double rho = (sxy / n - mx * my) / (rx * ry);
   rho = rho > 0.9 ? 0.9 : (rho < -0.9 ? -0.9 : rho);
   pars[0] = 0.5 * (vmax + wx * wy * n / (2 * TMath::Pi() * rx * ry));
   pars[1] = mx;
   pars[2] = rx;
   pars[3] = my;
   pars[4] = ry;
   pars[5] = rho;
}

/// ROOT's own start for one shape on one histogram, as `HFitImpl::Init2DGaus` sets it.
///
/// Every parameter is fixed before the fit, so the values the fitter would have moved are
/// the seeded ones when it returns; the two widths are bounded to ten RMS by the same
/// routine, and that bound is the only place the seeded spread can be read back from.
static std::string seed_row(TH2D * h, const char * hist, const char * shape, const char * option)
{
   TAxis * ax = h->GetXaxis();
   TAxis * ay = h->GetYaxis();
   TF2 * f = new TF2("s", shape, ax->GetXmin(), ax->GetXmax(), ay->GetXmin(), ay->GetXmax());
   for (int p = 0; p < f->GetNpar(); ++p)
      f->FixParameter(p, 7.0 * (p + 1));
   TString opt = option;
   opt += "Q";
   h->Fit(f, opt);
   double lowx, highx, lowy, highy;
   f->GetParLimits(2, lowx, highx);
   f->GetParLimits(4, lowy, highy);
   std::ostringstream row;
   row << "  \"" << hist << "|" << shape << "|" << option << "\": [";
   number(row, f->GetParameter(0));
   row << ", ";
   number(row, f->GetParameter(1));
   row << ", ";
   number(row, highx / 10);
   row << ", ";
   number(row, f->GetParameter(3));
   row << ", ";
   number(row, highy / 10);
   row << "]";
   delete f;
   return row.str();
}

/// One fit of one shape to one histogram, as its row of the JSON.
static std::string fit_row(TH2D * h, const char * hist, const char * shape, const char * option,
                           bool start)
{
   TString opt = option;
   opt += "S";
   TAxis * ax = h->GetXaxis();
   TAxis * ay = h->GetYaxis();
   TF2 * f = new TF2("f", shape, ax->GetXmin(), ax->GetXmax(), ay->GetXmin(), ay->GetXmax());
   if (start) {
      double pars[6];
      peak_seed(h, strchr(option, 'L') != nullptr, pars);
      f->SetParameters(pars);
      f->SetParLimits(2, 0.0, 10 * pars[2]);
      f->SetParLimits(4, 0.0, 10 * pars[4]);
      opt += "B";
   }
   TFitResultPtr r = h->Fit(f, opt);
   int npar = f->GetNpar();
   std::ostringstream row;
   row << "  \"" << hist << "|" << shape << "|" << option << "|" << (start ? "seeded" : "root")
       << "\": {\"status\": " << (int)r->Status() << ", \"valid\": " << (int)r->IsValid()
       << ", \"chi2\": ";
   number(row, f->GetChisquare());
   row << ", \"ndf\": " << (int)r->Ndf() << ", \"fcn\": ";
   number(row, r->MinFcnValue());
   row << ", \"cov\": " << (int)r->CovMatrixStatus() << ", \"par\": [";
   for (int p = 0; p < npar; ++p) {
      if (p) row << ", ";
      number(row, f->GetParameter(p));
   }
   row << "]}";
   delete f;
   return row.str();
}

/// One `TF2::Integral`, as its entry of the JSON.
static std::string integral_row(const char * name, const char * shape, const double * box,
                                const double * pars, int npar)
{
   TF2 * f = new TF2("i", shape, box[0], box[1], box[2], box[3]);
   f->SetParameters(pars);
   std::ostringstream row;
   row << "  \"" << name << "\": {\"shape\": \"" << shape << "\", \"box\": [" << std::setprecision(17)
       << box[0] << ", " << box[1] << ", " << box[2] << ", " << box[3] << "], \"par\": [";
   for (int p = 0; p < npar; ++p) {
      if (p) row << ", ";
      number(row, pars[p]);
   }
   row << "], \"value\": ";
   number(row, f->Integral(box[0], box[1], box[2], box[3], 1e-12));
   row << "}";
   delete f;
   return row.str();
}

/// The rows joined as a JSON object, written to `two-variable-fits.json`.
static void write_object(std::ostream & out, const std::vector<std::string> & rows)
{
   out << "{\n";
   for (size_t at = 0; at < rows.size(); ++at)
      out << rows[at] << (at + 1 == rows.size() ? "\n" : ",\n");
   out << "}";
}

void two_variable_fits()
{
   gROOT->SetBatch();
   TFile * in = TFile::Open("two-variable-fits-6.40.root");
   const char * hist[3] = {"h_corr", "h_peak", "h_wide"};
   const char * shape[3] = {"xygaus", "bigaus", "xylandau"};
   const char * option[2] = {"QS", "QSL"};

   std::vector<std::string> fits;
   std::vector<std::string> seeds;
   for (int i = 0; i < 3; ++i) {
      TH2D * h = (TH2D *)in->Get(hist[i]);
      for (int s = 0; s < 3; ++s)
         for (int o = 0; o < 2; ++o) {
            fits.push_back(fit_row(h, hist[i], shape[s], option[o], false));
            fits.push_back(fit_row(h, hist[i], shape[s], option[o], true));
            seeds.push_back(seed_row(h, hist[i], shape[s], option[o]));
         }
   }

   // A peak a hundred times narrower than the box it is asked about, a tilted peak, and a
   // polynomial: the three cases the engine has to agree with ROOT on.
   const double narrow[5] = {1.0, 0.0, 0.2, 0.0, 0.32};
   const double wide_box[4] = {-10, 10, -10, 10};
   const double tilted[6] = {1000.0, 0.3, 1.0, -0.2, 0.9, 0.55};
   const double forty[4] = {-8, 8, -8, 8};
   const double plane[4] = {2.0, 0.5, -0.25, 0.125};
   const double skewed[4] = {-1, 2, 0, 3};
   std::vector<std::string> integrals = {integral_row("narrow xygaus", "xygaus", wide_box, narrow, 5),
                                         integral_row("bigaus", "bigaus", forty, tilted, 6),
                                         integral_row("polynomial", "[0]+[1]*x+[2]*y+[3]*x*y",
                                                      skewed, plane, 4)};

   std::ofstream out("two-variable-fits.json");
   out << "{\n \"from\": \"ROOT " << gROOT->GetVersion()
       << ", by tests/data/two_variable_fits.C\",\n \"fits\": ";
   write_object(out, fits);
   out << ",\n \"seeds\": ";
   write_object(out, seeds);
   out << ",\n \"integrals\": ";
   write_object(out, integrals);
   out << "\n}\n";
   std::cout << "wrote two-variable-fits.json, " << fits.size() << " fits, " << seeds.size()
             << " seeds and " << integrals.size() << " integrals\n";
}
