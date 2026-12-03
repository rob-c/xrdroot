# pymaths

The statistical tails and the special functions CERN-ROOT's maths layers carry,
computed from their own definitions in pure NumPy — no ROOT, no SciPy, no GSL.

Four layers, one project:

- **`pymaths.tails`** — the chi-square tail (`prob`, ROOT's `TMath::Prob`), its
  quantile (`chisquare_quantile`, the AS 91 algorithm), CERNLIB's Kolmogorov
  distribution to the precision `TMath::KolmogorovProb` works to, the Cephes
  incomplete gamma functions they rest on, and the running-median smoother
  `TH1::SmoothArray` uses.
- **`pymaths.special`** — what GSL gives ROOT's `libMathMore`: the complete and
  incomplete elliptic integrals, the exponential integral `Ei`, Riemann's zeta
  and Lambert's W.
- **`pymaths.beta`** — the regularized incomplete Beta function by Lentz's
  continued fraction and its inverse by bracketed Newton: the numbers every
  binomial confidence interval is quoted from.
- **`pymaths.rootmath`** (with `bessel`, `legendres`, `shapes`, `distributions`,
  `densities`) — the scalar free functions of ROOT's `ROOT::Math` namespaces:
  the pdf shapes (`landau_pdf`, `gaus`, `breit_wigner`, `crystalball_pdf`,
  `chebyshev`), every distribution's cdf, pdf and quantile, the Bessel functions
  and the Legendre and spherical harmonic polynomials.

The argument orders, the numerical recipes and the constants are ROOT's, and the
digits are checked against what ROOT 6.40.04 prints for them — a p-value that
differs from ROOT's in its tenth digit is a p-value nobody can check against the
paper it was quoted in. Lambert's W is the cautionary tale the other side: its
Halley iteration reaches the last bit of the answer and then bounces for ever
between the two floats it lives between, so it stops when its steps stop
shrinking and returns the nearer neighbour — the one ROOT prints.

The API is ROOT's where ROOT's name is the standard one (`prob`, `expint`,
`lambert_W0`); otherwise the functions carry plain mathematical names. Root
*objects* — `TF1`, the fit configuration, the namespace wrappers — stay with the
caller.

```python
>>> from pymaths import beta_quantile, chisquare_quantile, prob, riemann_zeta
>>> round(prob(3.841458820694124, 1), 3)     # the 95 % point of a chi-square
0.05
>>> round(riemann_zeta(2), 9)
1.644934067
>>> round(beta_quantile(0.5, 2.0, 2.0), 12)
0.5
```

## Dependencies

NumPy (>= 1.22). `pymaths.shapes` reaches for `pyrandom`'s `libm` — the
C-library-to-the-last-bit route — for the Landau density, exactly as ROOT does.

## Install

```bash
pip install -e .          # from this checkout, with the tests
pytest                    # 178 tests, no ROOT needed
```

GPL-3.0-or-later.
