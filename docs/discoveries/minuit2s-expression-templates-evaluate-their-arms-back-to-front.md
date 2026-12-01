# Minuit2's expression templates evaluate their arms back to front

`a + b` in `MnMatrix.h`'s expression templates is not `a`'s share first and then
`b`'s: the `operator=` overloads for an `ABSum` whose first arm is a plain
vector or matrix run `= B; += A`, the second arm first. For plain adds that is
the same value, but half the arms are *scaled* - `slam * step`,
`Outer_product(vg) / gvg` - and a scaled arm is evaluated by one kernel or
another, and the kernels do not commute: `Mndaxpy` fuses its product into the
add while `Mndscal` rounds the product alone, and a fused multiply-add left
onto an `Mndscal`'s result is a different last bit than the same two arms in
the other order. **The evaluation order is part of the value.**

Reading the templates' sources is not enough to get this right - the overload
that handles `ABObj<vec, LAVector, T>` as the *first* arm is the one that
reverses, and which overload wins is template deduction, not reading. The way
that settles it is the way every site in this round was settled: drive the
oracle's own binary on controlled inputs and try the candidate orders until the
answer is bit for bit - then read the disassembly to see why.

What the orders turn out to be, on the sites the fraction fit exercises:

- `vUpd = Outer_product(dx)/delgam - Outer_product(vg)/gvg` runs the *negated
  `vg`* rank-one update first and the `dx` one onto it. Both are `mndspr`
  columns, every share one fused multiply-add, and reversing the two changes
  four of six matrix elements by a last place - enough to move a probe point
  two iterations later.
- `w = dx/delgam - vg/gvg` scales `vg` by `1/gvg` first (`Mndscal`, one plain
  product per element) and fuses `dx` in with the `1/delgam` product
  (`Mndaxpy`), which is not the same as the algebra reads.
- `p = s0.Vec() + pp.X() * step` - the probe points *and* the state a search
  leaves - scales the step first and adds the state with a *unit* coefficient,
  whose fused product is exact: the whole thing is the plain
  `x + slam * step`, two roundings, no contraction. Fusing it moves probe
  points a last place away from where ROOT's binary puts them.
- The products that *are* fused: `Mndspmv`'s column walk (four sites per
  column), `mndspr`'s rank-one shares, `inner_product`'s running scalar, the
  two-point line search's `flast - f0 - gdel*slam`, `MnParabolaFactory`'s five
  sites, and the parameter transforms' `Int2ext` (the sin width's product into
  the add on the lower limit, the `value**2 + 1` under the sqrt transforms).

Two control-flow shapes in the same chain decide as much as the arithmetic,
and neither is visible in a formula:

- The two-point line search narrows *while `niter < maxiter`*, counting probes
  from the initial whole-step probe (`niter` starts at 2). A loop bounded by
  "twelve iterations" instead of "until `niter` reaches twelve" makes two
  extra probes - on the fraction fit, two probes the oracle never makes, and a
  different state from the same trace.
- `ModularFunctionMinimizer` floors the tolerance at `Eps2`, and
  `VariableMetricBuilder`'s machine-accuracy check (`edm >= |Eps2 * Fval|`)
  lives *inside* `edm > edmval`: a converged EDM stops the fit, and only an
  EDM still above the ask is judged against the machine floor. Skipping the
  floor makes a 1e-12 fit run far past the point ROOT's own two-pass driver
  stops at, and the flat valley it lands in is wide enough for the parameters
  to disagree in the sixth digit.

The `xrdroot` port of all this lives in `src/pyminuit2/` (`builder.py`'s line
search and parabola, `migrad.py`'s kernels and descent, `fma.py`'s fused
multiply-add), and the fraction fit's whole 153-call MIGRAD trace - every
probe point and every function value - is the oracle's bit for bit.
