# ADR-0017: CVaR feasibility guard after bisection (shrink-only)

Status: accepted

Accepted on 2026-12-11 under the third-pass instruction (S4), closing
Q-04/R-15. This ADR records the CVaR guard; later third-pass behavior
changes are appended by S16.

## Third-pass behavior changes (appended by S16)

Each item lists impact, related tests and rollback. Reverting any single
item is a separate `git revert <sha>` of its step commit.

### S1 — Determinism/holdout test isolation (test-only, no runtime change)

Impact: none on runtime behavior. The golden determinism and holdout
tests now run their indicator warehouse under `tmp_path` and never
delete or write the configured `indicator_history_path` file (the
second-pass reset deleted it on every slow run; recovery is an operator
action in `docs/operator_pending.md` section 13). Tests:
`test_indicator_history_factory_stays_under_tmp_path` plus two
consecutive slow runs with unchanged configured-file metadata.
Rollback: revert the S1 commit (restores the deleting reset — not
recommended; the deletion is the incident).

### S2 — Event-veto raise limited to enforce (from R-07)

Impact: in `shadow` mode a failed veto-store read now logs and returns
no blocked assets instead of raising into the caller; `off` never
consults the store. `enforce` remains fail-closed. Tests:
`test_blocked_assets_in_shadow_mode_returns_empty_on_failure`,
`test_off_event_veto_never_looks_up_or_blocks`. Rollback: revert the S2
fix commit; shadow would raise again (callers already catch it).

### S5 — Explicit reason for symbols outside the portfolio universe

Impact: a symbol absent from the built view refuses in `enforce` with
`portfolio:symbol_outside_universe` (was `portfolio:corr_unavailable`)
and logs a warning in `shadow` without changing the size; `off` is
unaffected. A view that cannot be built still reports
`portfolio:corr_unavailable`. Tests: three mode tests in
`test_size_signal_async.py`. Rollback: revert the S5 commit.

### S6 — Portfolio Prometheus counters (gated on metrics_enabled)

Impact: none while `metrics_enabled=false` (the shipped default): the
two new counters are only incremented after `start_metrics_server`
receives `enabled=true`. When enabled they count sizing decisions
(`ok|rejected|corr_unavailable|shadow`) and view builds
(`ok|unavailable`). Tests: recorder enabled/disabled tests in
`test_metrics.py` and an end-to-end sizing test in
`test_size_signal_async.py`. Rollback: revert the S6 commit; log events
remain.

### S7 — Shared ledger/scheduler connection: attempted, reverted

Impact: none (reverted before commit). A long-lived connection per
instance passed its concurrency/close tests but left non-daemon
aiosqlite worker threads alive after the event loop closed, so the
test process printed results and never exited. G-23 therefore stays
accepted with per-call connections; see `docs/open_issues.md`. If
revisited, it needs an owned lifecycle plus a process-exit test.
Rollback: not applicable (nothing landed).

### S14 — Sandbox expectations corrected against pinned ccxt

Impact: `sandbox_expected` is now set for the twelve venues that were
`None` (testnet URL present in pinned ccxt 4.5.90 → `True` for
`cryptocom`, `gate`, `gemini`, `bingx`; no test URL → `False` for the
rest). The visible effect is the Telegram profile offering or hiding
the sandbox environment per venue. Secret-encoding signatures for
coinbase/bullish were verified against the installed ccxt offline and
needed no change (confirmed with ccxt, not a live endpoint). Tests:
`test_sandbox_expectations_for_verified_venues`. Rollback: revert the
S14 commit.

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
