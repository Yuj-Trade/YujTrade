# ADR-0017: CVaR feasibility guard after bisection (shrink-only)

Status: accepted

Accepted on 2026-12-11 under the third-pass instruction (S4), closing
Q-04/R-15. This ADR records the CVaR guard; later third-pass behavior
changes are appended by S16.

## Context

`domain/portfolio_risk._cvar_bisect` searched the candidate scale `k` by
bisection. Bisection is sound only if the predicate
`cvar95(book + k*candidate) <= cap` is monotone, which is not guaranteed
by monotonicity of CVaR itself: with a seed-fixed random sample
(500 series pairs, grid `k = 0, 0.05, ..., 1`), CVaR95 decreased at some
step in 227 of 500 samples (adding an uncorrelated candidate first
lowers the tail). The second pass recorded this as
`xfail(strict=True)` (227/500 violations; smallest drop
`4.66e-06` at trial 404) and moved Q-04 to the owner-decision category.

Impact analysis (third pass, evidence `$env:TEMP\yuj-evidence\S4-before.txt`):

- On the same 500 seeded samples with `cap = cvar95(book) + 0.01`, the old
  bisection returned an infeasible scale in 0 of 500 cases. Its `low`
  endpoint only ever moves to a feasible midpoint, and empirical
  tail-mean CVaR (fixed tail size) is a min-of-linear function, so the
  feasible set from a feasible book is an interval.
- On golden-derived inputs (42 one-day golden signals; trailing-100d book
  vs forward-100d candidate daily log returns from
  `tests/fixtures/ohlcv_1d.csv`, `cap = cvar95(book) + 0.005`), the
  shrink-only guard below changed 0 of 42 sizes.

## Decision

After bisection in `_cvar_bisect`, recompute `cvar95` at the returned
scale directly. If it exceeds the cap, halve the scale and recompute, up
to 60 halvings; if still infeasible, return `0.0` (fail-closed). The
returned scale is therefore never larger than the bisection result and
is feasible whenever the loop ends on a feasible point or exhausts to
zero. `solve_scale` already refuses with `k_cvar = 0` when the book alone
exceeds the cap, so the guard is defense in depth inside `_cvar_bisect`
itself. This is a runtime behavior change only in the infeasible-return
case, which the impact analysis shows does not occur on current inputs;
sizes on golden/backtest inputs are unchanged.

## Verification

- `tests/unit/domain/test_portfolio_risk.py::test_cvar_returned_scale_is_feasible_and_never_exceeds_bisection`
  — 500 seeded samples: returned scale `<=` the old bisection reference
  and `cvar95(scaled) <= cap + 1e-12`.
- `test_cvar_manual_boundary_case` — hand-computed boundary `k = 0.375`
  for `cap = 0.045` (`-0.12k = -0.045`), and scale `0` when the book alone
  is over the cap.
- The previous `xfail` monotonicity test is removed; the end state has
  zero `xfail` in this file.

## Rollback

Revert the S4 commit (`git revert <sha>`). Because the guard never
increases any size and changed 0 measured sizes, reverting restores the
bisection-only behavior with no data migration. The property tests pin
the feasible-and-never-larger invariant either way, so a revert must also
revert its tests in the same commit.
