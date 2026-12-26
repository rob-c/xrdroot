# A hand-written RooFit model reads its proxies through the C++ virtuals

A translated ROOT model that implements ROOT's C++ virtuals instead of the
engine's Python methods needs three things: `RooRealProxy` members that read
their argument on every use, dispatch from the engine's
`compute`/`analytic_names`/`analytic`/`generator_code`/`generate_event` to the
overridden C++ methods, and an analytic integral that ignores the values of the
variables it integrates over.

## What the C++ model asks for

`RooNonVecGaussian` in ROOT's vectorised-PDF tests is a `RooAbsPdf` with
`RooRealProxy` members `x`, `mean` and `sigma`. A `RooRealProxy` is
`RooTemplateProxy<RooAbsReal>`: it attaches to an argument through the owner's
proxy table, converts to a number, does arithmetic and comparisons, forwards
`min()`/`max()`, and assigns through to the argument when translated code writes
`self.x = value`. `matchArgs` fills the analytic set from every named reference,
as ROOT's variadic template does.

## Dispatch and the integrated variables

`pyroofit.legacy` runs an overridden `evaluate()`, the
`getAnalyticalIntegral()`/`analyticalIntegral()` pair, or the
`getGenerator()`/`generateEvent()` pair through an active binding over whole
columns, falling back to loading each leaf event by event when a scalar-only
method cannot take arrays. The analytic integral discards `ctx` entries whose
names are the variables being integrated: ROOT's `analyticalIntegral` depends
only on the remaining parameters, so an outer observable column must not
broadcast into the quadrature points of a partial integral. Without that filter,
`TestNonVecGaussInMeanAndX` builds a 10,000-by-quadrature array and hangs in the
scalar fallback.

```mermaid
flowchart LR
    M["translated RooNonVecGaussian"] --> P["RooRealProxy x, mean, sigma"]
    P --> A["owner proxy table -> RooAbsReal arguments"]
    M --> L["pyroofit.legacy"]
    L -->|scalar or column| E["evaluate()"]
    L -->|ctx minus integrated names| I["analyticalIntegral()"]
    L -->|getGenerator code| G["generateEvent()"]
```

## Numbers

ROOT 6.40.04 prints `48.132565559493841` for
`RooGaussian::getNorm(RooArgSet(x, mean))` over `[-10, 10]` on both variables;
the engine's hand-written model gives the same value. The five
`TestNonVecGauss*` rows of `testVectorizedPDFs` report a maximal relative
scalar-versus-batch error of `0` and the batch fit completes in 0.15–1.2 s CPU.
