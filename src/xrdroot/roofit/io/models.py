"""The nodes of a model read from a file: densities and functions, by their proxies.

Most classes are their proxies, in their constructor's order - a
``RooGaussian`` is ``x``, ``mean`` and ``sigma`` - and :data:`SIMPLE` says
which; the rest have makers of their own for the lists, flags and numbers
they carry. A ``RooHistFunc`` and a ``RooBinWidthFunction`` read back list
their proxy twice, as ROOT's do - registered by the streamer and again from
the file's list of proxies - so they print as ROOT prints them.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from ..arg import Proxy
from ..cmdargs import RooCmdArg
from .build import MAKERS, Builder, maker, name_of, title_of
from .stream import Streamed

__all__ = ["SIMPLE"]

#: Classes made of their proxies alone: the engine's module, and the members in order.
SIMPLE: dict[str, tuple[str, tuple[str, ...]]] = {
    "RooGaussian": ("pdfs.basic", ("x", "mean", "sigma")),
    "RooExponential": ("pdfs.basic", ("x", "c")),
    "RooUniform": ("pdfs.basic", ("x",)),
    "RooLandau": ("pdfs.shapes", ("x", "mean", "sigma")),
    "RooLognormal": ("pdfs.shapes", ("x", "m0", "k")),
    "RooBreitWigner": ("pdfs.shapes", ("x", "mean", "width")),
    "RooExtendPdf": ("pdfs.extend", ("_pdf", "_n")),
    "RooGamma": ("pdfs.gamma", ("x", "gamma", "beta", "mu")),
}


def _simple(module: str, members: tuple[str, ...]) -> Any:
    def make(builder: Builder, record: Streamed) -> Any:
        import importlib

        cls = getattr(importlib.import_module(f"xrdroot.roofit.{module}"), record.cls)
        args = [builder.proxy(record, member) for member in members]
        if record.cls == "RooUniform":
            args = [builder.listed(record, "x")]
        return cls(name_of(record), title_of(record), *args)

    return make


for _name, (_module, _members) in SIMPLE.items():
    MAKERS[_name] = _simple(_module, _members)


def _twice(made: Any) -> Any:
    """The proxy listed again, as a class ROOT registers it for in its streamer prints it."""
    first = made._proxies[0]
    made._proxies.append(Proxy(first.name, first.target, first.many, first.shape))
    return made


@maker("RooPoisson")
def _poisson(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.shapes import RooPoisson

    made = RooPoisson(name_of(record), title_of(record), builder.proxy(record, "x"),
                      builder.proxy(record, "mean"), bool(record.get("_noRounding")))  # fmt: skip
    made.protectNegativeMean(bool(record.get("_protectNegative")))
    return made


@maker("RooPolyVar")
def _polyvar(builder: Builder, record: Streamed) -> Any:
    from ..functions import RooPolyVar

    lowest = int(record.get("_lowestOrder") or 0)
    return RooPolyVar(name_of(record), title_of(record), builder.proxy(record, "_x"),
                      builder.listed(record, "_coefList"), lowest)  # fmt: skip


@maker("RooChebychev")
def _chebychev(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.basic import RooChebychev

    made = RooChebychev(name_of(record), title_of(record), builder.proxy(record, "_x"),
                        builder.listed(record, "_coefList"))  # fmt: skip
    reference = record.get("_refRangeName")
    if reference is not None:
        made.selectNormalizationRange(reference.get("fName"))
    return made


@maker("RooPolynomial")
def _polynomial(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.basic import RooPolynomial

    return RooPolynomial(name_of(record), title_of(record), builder.proxy(record, "_x"),
                         builder.listed(record, "_coefList"),
                         int(record.get("_lowestOrder") or 0))  # fmt: skip


@maker("RooBernstein")
def _bernstein(builder: Builder, record: Streamed) -> Any:
    """The observable, the coefficients, and the range the basis is mapped from - ROOT's
    ``_refRangeName``, a string where its ``RooChebychev`` keeps a ``TNamed``."""
    from ..pdfs.basic import RooBernstein

    made = RooBernstein(name_of(record), title_of(record), builder.proxy(record, "_x"),
                        builder.listed(record, "_coefList"))  # fmt: skip
    reference = record.get("_refRangeName")
    if reference:
        made.selectNormalizationRange(str(reference), True)
    return made


@maker("RooFormulaVar")
def _formula_var(builder: Builder, record: Streamed) -> Any:
    """The expression, and the variables it was written with, in the order it names them.

    ROOT writes a map of per-observable binnings next to them, empty unless the formula is
    piecewise flat; one with entries in it is refused rather than read as a smoother
    function than the file describes.
    """
    from ..functions import RooFormulaVar

    if record.get("_binnings"):
        raise UnsupportedFeatureError(
            "Reading RooFormulaVar per-observable binnings is not implemented. "
            "Use a workspace holding a formula without its own binnings instead of losing them."
        )
    return RooFormulaVar(name_of(record), title_of(record), str(record.get("_formExpr") or ""),
                         builder.listed(record, "_actualVars"))  # fmt: skip


@maker("RooWrapperPdf")
def _wrapper_pdf(builder: Builder, record: Streamed) -> Any:
    """The wrapped function and the flag that says whether it was already normalised."""
    from ..pdfs.wrapper import RooWrapperPdf

    return RooWrapperPdf(name_of(record), title_of(record), builder.proxy(record, "_func"),
                         bool(record.get("_selfNormalized")))  # fmt: skip


@maker("RooPolyFunc")
def _polyfunc(builder: Builder, record: Streamed) -> Any:
    """The variables, then each term's list of exponents and its coefficient, as ``addTerm`` made
    them - the terms are ROOT's own list proxies, and ``_terms`` is the vector of them."""
    from ..polyfunc import RooPolyFunc

    made = RooPolyFunc(name_of(record), title_of(record), builder.listed(record, "_vars"))
    for term in record.get("_terms") or ():
        members = builder.nodes(term.get("_list"))
        made.addTerm(float(members[-1].getVal()), members[:-1])
    return made


@maker("RooRecursiveFraction")
def _recursive_fraction(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.addpdf import RooRecursiveFraction

    fractions = list(reversed(builder.listed(record, "_list")))
    return RooRecursiveFraction(name_of(record), title_of(record), fractions)


@maker("RooAddPdf")
def _add_pdf(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.addpdf import RooAddPdf

    normalization = record.get("_refCoefNorm")
    attributes = record.get("_stringAttrib") or {}
    if (normalization is not None and normalization.get("_list")) or attributes.get(
        "ref_coef_norm"
    ):
        raise UnsupportedFeatureError(
            "Reading RooAddPdf fixed coefficient normalization is not implemented. "
            "Use a model without a fixed coefficient reference set instead of losing its meaning."
        )
    if record.get("_refCoefRangeName") is not None:
        raise UnsupportedFeatureError(
            "Reading RooAddPdf fixed coefficient ranges is not implemented. "
            "Use a model without a fixed coefficient reference range instead of losing its meaning."
        )
    pdfs, coefs = builder.listed(record, "_pdfList"), builder.listed(record, "_coefList")
    arguments = (pdfs,) if record.get("_allExtendable") else (pdfs, coefs)
    made = RooAddPdf(name_of(record), title_of(record), *arguments)
    made._recursive = bool(record.get("_recursive"))
    made._have_last = bool(record.get("_haveLastCoef"))
    return made


@maker("RooProduct")
def _product(builder: Builder, record: Streamed) -> Any:
    from ..functions import RooProduct

    terms = builder.listed(record, "_compRSet") + builder.listed(record, "_compCSet")
    return RooProduct(name_of(record), title_of(record), terms)


@maker("RooAddition")
def _addition(builder: Builder, record: Streamed) -> Any:
    from ..functions import RooAddition

    return RooAddition(name_of(record), title_of(record), builder.listed(record, "_set"))


@maker("RooRealSumPdf")
def _real_sum(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.realsum import RooRealSumPdf

    funcs, coefs = builder.listed(record, "_funcList"), builder.listed(record, "_coefList")
    return RooRealSumPdf(name_of(record), title_of(record), funcs, coefs,
                         bool(record.get("_extended")))  # fmt: skip


@maker("RooProdPdf")
def _product_pdf(builder: Builder, record: Streamed) -> Any:
    """The factors, each conditional one with its normalisation set - ``nset`` - or its
    conditional observables - ``cset``."""
    from ..pdfs.prodpdf import RooProdPdf

    pdfs = builder.listed(record, "_pdfList")
    factors: list[Any] = []
    for pdf, nset in zip(pdfs, record.get("_pdfNSetList") or [None] * len(pdfs), strict=False):
        members = builder.nodes(nset.get("_list")) if nset is not None else []
        if not members:
            factors.append([pdf])
            continue
        cset = nset.get("_name") == "cset"
        factors.append(RooCmdArg("Conditional", [pdf], members, cset))
    return RooProdPdf(name_of(record), title_of(record), *factors,
                      float(record.get("_cutOff") or 0.0))  # fmt: skip


@maker("RooSimultaneous")
def _simultaneous(builder: Builder, record: Streamed) -> Any:
    """The index category, and each state's density from the list of the proxies to them."""
    from ..pdfs.simultaneous import RooSimultaneous

    made = RooSimultaneous(name_of(record), title_of(record), builder.proxy(record, "_indexCat"))
    for proxy in (record.get("_pdfProxyList").get("items") or ()):
        made.addPdf(builder.node(proxy.get("_arg")), name_of(proxy))
    return made


@maker("RooHistFunc")
def _hist_func(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.histpdf import RooHistFunc

    data = builder.node(record.get("_dataHist"))
    made = RooHistFunc(name_of(record), title_of(record), builder.listed(record, "_depList"),
                       data, int(record.get("_intOrder") or 0))  # fmt: skip
    made.setCdfBoundaries(bool(record.get("_cdfBoundaries")))
    return _twice(made)


@maker("RooBinWidthFunction")
def _bin_width(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.histfactory import RooBinWidthFunction

    made = RooBinWidthFunction(name_of(record), title_of(record),
                               builder.proxy(record, "_histFunc"),
                               bool(record.get("_divideByBinWidth")))  # fmt: skip
    return _twice(made)


@maker("ParamHistFunc")
def _param_hist(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.histfactory import ParamHistFunc

    return ParamHistFunc(name_of(record), title_of(record), builder.listed(record, "_dataVars"),
                         builder.listed(record, "_paramSet"))  # fmt: skip


@maker("RooStats::HistFactory::FlexibleInterpVar")
def _flexible(builder: Builder, record: Streamed) -> Any:
    from ..pdfs.histfactory import FlexibleInterpVar

    made = FlexibleInterpVar(name_of(record), title_of(record),
                             builder.listed(record, "_paramList"), float(record.get("_nominal")),
                             record.get("_low"), record.get("_high"),
                             record.get("_interpCode"))  # fmt: skip
    made._boundary = float(record.get("_interpBoundary") or 1.0)
    return made
