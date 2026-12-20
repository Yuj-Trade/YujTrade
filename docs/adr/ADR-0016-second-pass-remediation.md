# ADR-0016: Second-pass remediation decisions (R-01 to R-20)

Status: accepted — owner review completed 2026-12-15
(تصمیم پیش‌فرض ایجنت، بازبینی مالک لازم است — بازبینی تکمیل شد)

Accepted on 2026-12-10 under the owner's final remediation instruction
(second pass), which replaces the earlier R-01 to R-20 instruction. Every
issue was reproduced before any code changed; unreproduced issues were
recorded without a code change. Baseline HEAD was `9e70357` (the instructed
base `6bb460a` plus `9e70357`, a `copyfile/copy.py` export change), default
gate 2441 passed / 5 skipped / 19 deselected, golden
`signals_baseline.json` SHA-256 starting `5fb62233` (unchanged throughout).

## R-01 — `zip(strict=True)` lengths are guaranteed at every site

`git grep -n "strict=True" 6707af2` found 11 sites. No code changed; at each
site the lengths are equal by construction or by an explicit check that
already raises `ValueError`:

| Site | Guarantee |
|---|---|
| `analysis/portfolio_covariance.py:29` | `index` and `values` are both derived from the same DataFrame frame (one value per row). |
| `application/performance_report.py:189` | `fractions` is a list comprehension over `r_values`, itself built from `entries`. |
| `data/ohlcv_store.py:93` | `timestamps` and `values` come from the same frame's index and columns. |
| `domain/meta_label.py:124,169,185` | Each function first raises `ValueError("... must have the same length")` when lengths differ. |
| `services/trading_service.py:1274`, `trading/portfolio_risk_service.py:273` | `PortfolioRiskView.last_close` is built one-per-symbol from `kept` in `analysis/portfolio_covariance.py:150-153`, the only builder. |
| `trading/live_ledger.py:68` | `row` comes from `SELECT {_COLUMNS} ...`, so SQLite guarantees the arity matches `keys`. |
| two test sites | Both sequences are constructed from the same records list in the test. |

## R-03 — Profile test strength was not reduced by `f08cbca`

The commit removed 6 `assert` lines and added 8. The four removed
`note == APPLIED_NOTE/RESTART_NOTE` assertions were renamed, not dropped:
the second tuple element became `message` (asserted `""` on success) while
`applied == APPLIED_NOTE/RESTART_NOTE` stayed, and one site gained the
missing `applied == RESTART_NOTE` assertion. The telegram changes are
stronger: an expired pending input now returns `True` (consumed), and a
number input must wait for `pf:confirm:yes` before `risk_per_trade_pct`
changes, with a new assertion that `profile_confirm` is cleared. Guard
tests added in `01b6868` cover the empty-`chat_data` first-contact pending
flow and confirm-before-apply for risk and leverage at their safe limits;
stop/target steps assert the applied value. No production code changed.

## R-04 — Confidence rounding is recorder-only; deviation ≤ 4.8e-7

A scan for `round(`/`quantize`/`np.round`/`:.6f` over the production signal
path (`domain`, `services`, `trading`, `analysis`, `modeling`) found no
rounding. The only signal-path rounding is in
`tests/golden/record_signals.py:104` (`round(confidence_score, 6)`, test
recorder) and display formatting. In a temporary copy under `$TEMP` with
the rounding removed and the indicator-history path pointed at `$TEMP`
(the repository `runs/` tree untouched), all 64 golden signals reproduced
and the maximum absolute confidence deviation was `4.787e-07`
(`2024-12-16T06:00:00+00:00`: 18.566885 vs 18.56688452132159), below the
`5e-7` half-unit bound of 6-decimal rounding. The golden file and recorder
were not changed or re-recorded. Sensitivity limit: the determinism test
compares bytes, so sub-`5e-7` cross-platform float drift is masked by the
recorder rounding, while any larger drift fails byte equality.

## R-06 — `OhlcvStore` already matches the G8 pattern (unconfirmed)

`data/ohlcv_store.py:49-61` already connects with `timeout=30.0`, sets
`PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout=30000`, runs its schema
once behind `_initialized`, and serializes writes with an `asyncio.Lock`.
A two-process reproduction (200 `write_many` calls each against one SQLite
file in `$TEMP`) produced 0 failures and no `database is locked` errors.
The issue is unconfirmed/already-fixed; no code changed. (WAL is not
applicable on network filesystems; the default configured path is local.)

## R-07 — Exception audit: one fail-open risk gate fixed

Every `except Exception` under `trading/`, `services/` and `app/` was
classified. Order, sizing, ledger and exchange paths already fail
explicitly (for example `ExchangeAdapter.create_order` returns
`ok=False,error=...`, `size_signal_for` returns `(0.0, "portfolio_unavailable")`,
the exchange service refuses or records blockers, and permission failures
are fail-closed) or log at warning/error. The one fail-open case was the
event veto: a failed lookup in `enforce` mode returned the ranked signals
unchanged (`795e87a`, `[behavior-change]`). `EventVetoService.blocked_assets`
now re-raises with context (`RuntimeError ... from exc`) after logging, and
`TradingService._apply_event_veto` returns no candidates in `enforce` mode
on lookup failure (shadow still keeps ranked candidates, as shadow changes
nothing). Both touched files still contain a broad `except`, so their
`BLE001` entries in `pyproject.toml` stay. Remaining sites are recorded in
`docs/open_issues.md` (second-pass table) with reasons.

## R-08 — Profile step rounding policy (Decimal)

`TelegramProfileMenu.step_value` snapped button steps with Python
`round()` (banker's rounding: `round(2.5) == 2`, `round(8.5) == 8`). The
stepped parameters are the float/int profile entries reached by
`pf:step:<key>:+/-`; a typed value can sit off-grid on a half-step
(e.g. `risk_per_trade_pct = 1.25` with step `0.1`), so the boundary is
reachable. Policy (`b80f876`, `[behavior-change]`), implemented with
`decimal.Decimal.quantize`:

- Risk and leverage keys (`STEP_ROUND_DOWN_KEYS`: `risk_per_trade_pct`,
  `max_leverage`, `max_portfolio_exposure_pct`, `max_single_position_pct`,
  `max_daily_loss_pct`, `max_weekly_loss_pct`, `max_drawdown_pct`,
  `max_concurrent_positions`, `kelly_fraction`, `volatility_target_pct`)
  snap with `ROUND_DOWN`, so stepping never raises the user's value beyond
  the intended step target.
- Stop loss and profit target (`stop_percent`, `target_percent`) and every
  other stepped key snap with `ROUND_HALF_UP`.
- Boundary tests assert exact-step and half-step results for risk,
  leverage, stop and target in both directions.

## R-09 — `requirements.lock` is a Linux artifact

`requirements.lock` has 4964 lines and 156 pinned packages; all 14 direct
pins from `requirements.txt` match it exactly (no missing, no mismatch).
A Windows hash dry-run fails on `nvidia-nccl-cu13==2.32.7` (no Windows
wheel) — expected, and the lock must never be regenerated from Windows.
Verified on Linux instead: a `podman build` of a minimal image containing
only `requirements.lock` installed it with `--require-hashes` and
`python -c "import ccxt"` printed ok (`ccxt 4.5.90`). Usage is documented
in `README.md` (Deployment). No lock change.

## Version numbering (unchanged value)

`app_version` stays `6.0.5` in `ConfigManager.DEFAULT_CONFIG` (ADR-0015
decision, unchanged). Git tags are release labels and move independently.

## Consequences

- No production behavior changed except R-07 (event-veto fail-closed) and
  R-08 (step rounding); both carry `[behavior-change]` and their tests in
  the same commit.
- Domain coverage rose from the six previously untested modules
  (`cpcv`, `validation_stats`, `regime_hmm`, `execution_model`,
  `meta_label`, `event_schema`) plus `portfolio_risk` tests to above the
  90% gate (see `docs/open_issues.md` second-pass table for the exact
  final number).
- Q-04 (CVaR monotonicity, R-15) is recorded as an expected failure
  (`xfail(strict=True)`) and moved to the owner-decision category; the
  bisection contract is not silently changed here.

## Follow-up (third pass, 2026-12-11)

ADR-0017 records the third-pass behavior changes that supersede parts
of this ADR: the CVaR feasibility guard (closing Q-04), the event-veto
shadow refinement (S2), the explicit outside-universe reason (S5),
gated portfolio metrics (S6), the reverted shared-connection attempt
(S7/G-23), and the sandbox-expectation corrections (S14). This ADR's
second-pass decisions otherwise stand.

## Addendum (2026-12-14, integration run v2 S3) — owner review required

Fail-closed salt handling: when the encryption salt file is missing and
encrypted material exists (the profile key store, an `ENCRYPTED_*`
environment name, or an `ENCRYPTED_*` key name in `.env`), startup now
refuses with exit code 2 instead of silently generating a new salt that
would make existing encrypted values unreadable. The refusal is exposed
as `SecretsManager.ENCRYPTOR_SALT_REFUSED` and enforced by
`MainApp._check_startup_dependencies`; nothing raises at import time.
This addendum is recorded under the same "owner review required"
status as this ADR — the status line above is unchanged — and the
owner must confirm the fail-closed choice.

Accepted by the owner on 2026-12-15 (standard-decisions run, D10):
the fail-closed salt choice stands, including the S3F ordering (the
refusal is checked before `create_trading_stack()` runs).
