# ADR-0015: One sizing path, one candidate path, hardened stores

Status: accepted

Accepted on 2026-12-09 under the owner's integrated remediation instruction
of the same date. That instruction is the approval record for the changes
below; no OpenSpec proposal was required for them.

## Context

An integration review found the same decision implemented twice in places,
and two stores carrying a known SQLite risk. The findings, each first
reproduced by a failing test (`xfail(strict=True)`, then made green):

- F1 — Paper and exchange sized the same signal differently. The paper path
  passed the signal volatility into `RiskManager.evaluate`; the exchange
  path (`size_signal_for`) did not. In the reproduction fixture
  (equity 1,000,000, entry 100, stop 80) at volatility 0.5 the paper size
  was 1000.0 and the exchange size 500.0.
- F2 — Neither path valued open positions at their marks. With cash 1000
  and one long ETH position (entry 100, mark 150), the equity behind a BTC
  signal was computed as 1100 (position at entry) instead of 1150 (at mark),
  a 0.55 vs 0.575 size difference in the fixture.
- F3 — `/paper` selected candidates differently from full analysis: it ran
  the quick analysis and executed up to five raw signals, with no
  portfolio ranking, meta-label ranking, event veto or per-timeframe/global
  caps. A blocked symbol executed, and three same-timeframe signals all
  executed where the cap is one.
- F4 — `PaperLedger` and `SchedulerStore` opened a connection per call,
  reran their schema DDL on every connection (3 DDL scripts over
  initialize + 2 calls in the reproduction), and used neither WAL nor a
  busy timeout (`journal_mode` was `delete`).
- F5 — The portfolio risk view cache held a single slot. Alternating cycle
  keys A, B, A, B rebuilt the view four times instead of two.

Baseline at the start of the work (commit `00920ae`): 29 failed /
2403 passed / 5 skipped / 19 deselected in the default gate, with
pre-existing red lint/format/mypy/coverage/slow-determinism gates. Golden
SHA-256 baselines were recorded before any change and held unchanged
throughout.

## Decision

### D-a — Valuation reference price

The price that values the signal symbol for equity and exposure is its
last closed candle. The signal entry price still drives the order price,
stop and target geometry. This closes L-05.

### D-b — Open positions at their own marks

Open positions on other symbols are valued at the mark of their own
timeframe. If any required mark is missing, sizing refuses the entry with
`no_mark_price` instead of falling back to the entry price. The same rule
now applies to the equity behind portfolio ranking (G4): positions outside
the risk view contribute their marks, and a missing mark leaves the ranked
order unchanged with a `portfolio_view_unavailable` warning. Whether a
symbol inside the view should use its last close or its current mark stays
open (Q-06, partial).

### D-c — One sizing function for both paths

`TradingService.size_signal` (async) is the only sizing entry point.
It ensures the portfolio risk view when the mode is not `off`, builds the
prices of D-a/D-b through `sizing_prices`, and calls
`size_signal_for(signal, portfolio, risk_manager, prices, ...)` with the
volatility taken from `signal.market_context["volatility"]`. The paper
path (`execute_signal`) and `/exchange_execute` both go through it; the
paper engine only submits the already-sized quantity (`submit_sized`).
Its `risk_manager` constructor argument stays, because profile saves
update that shared `RiskManager` in place. In `enforce` mode a failed
view build refuses with `portfolio:corr_unavailable` (Q-03 closed); in
`shadow` the size is unchanged and logged; in `off` no view is built.

### D-d — One candidate selection for `/paper`

Selection lives in `TradingService._select_candidates`: ranking,
portfolio ranking, meta-label ranking, event veto, per-timeframe cap,
global cap, in that order. Full analysis and `run_paper_candidates`
(which sets a `paper-` run id before selecting) share it, so `/paper`
executes exactly the candidates full analysis would select. In `shadow`
mode `_select_candidates` also sizes every selected candidate once for
the log, so the shadow soak evidence (Q-01) no longer needs a manual
`/exchange_execute` run.

### D-e — Portfolio view cache keyed by cycle, bounded

`PortfolioRiskService` keeps up to four `(view, derived)` entries keyed by
cycle key, evicting the oldest. A cycle-keyed view and the daily
execution view coexist; `set_config` clears the cache.

### D-f — SQLite stores: WAL, busy timeout, schema once

`PaperLedger` and `SchedulerStore` connect with `timeout=30.0`, set
`PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout=30000`, and run their
schema DDL once per instance behind an `asyncio.Lock`. Per-call
connections remain (G-23, accepted), but DDL is not repeated.

### Version numbering (unchanged value)

`app_version` stays `6.0.5`. It is the code version in
`ConfigManager.DEFAULT_CONFIG`; git tags (`v4.0.7`, `v4.1.0`, …) are
release labels and move independently. This was clarified in `README.md`
and `CLAUDE.md` without changing the value.

Dead code removed alongside: the orphaned `app/tasks.py` second-stack
module and its tests (guarded by an AST import test), and the caller-less
CoinDesk helpers `get_latest_news` / `get_bitcoin_price_index` (added to
`REMOVED_METHODS` in the dead-code guard).

## Consequences

- Paper and exchange sizes are identical for the same signal, portfolio
  and prices, at every volatility (parity fixture: 0.5–4.0).
- Equity behind sizing and ranking reflects current marks, so an open
  position's move changes the next entry's size as it should.
- `/paper` can no longer execute a vetoed symbol or exceed the caps.
- The shadow soak collects sizing evidence from ordinary cycles.
- Mode `off` remains the shipped default for portfolio risk; nothing here
  enables live execution or changes frozen thresholds.

## Verification

- `tests/unit/services/test_sizing_parity.py` — F1/F2 parity across
  volatilities 0.5, 1.0, 2.0, 3.0, 4.0 and the 1150 equity case.
- `tests/unit/services/test_size_signal_async.py` — enforce builds the
  view, enforce failure is `portfolio:corr_unavailable`, shadow logs and
  keeps the size, off never builds, shadow selection sizes every candidate.
- `tests/unit/services/test_paper_selection.py` — veto and caps apply to
  `/paper`, selection order matches ranking and the previous logic,
  `paper_command` calls `run_paper_candidates`.
- `tests/unit/services/test_portfolio_ranking_valuation.py` — ranking
  equity uses marks for out-of-view positions (1150 case), missing mark
  keeps the order.
- `tests/unit/trading/test_paper_ledger_connection.py` — WAL, busy
  timeout 30000, schema DDL exactly once, for both stores.
- `tests/unit/trading/test_portfolio_risk_cache.py` — alternating keys
  build twice; five keys keep at most four entries, oldest evicted.
- `tests/unit/scripts/test_dead_code_guard.py` — no production import of
  `app.tasks`, the file stays absent, removed CoinDesk helpers stay gone.
- Default gate after each step: no failures beyond the recorded baseline
  list; golden hashes unchanged after every step.

## References

- Commits: `ab3650c` (G1), `356a3e0`/`b122296` (G2), `32fe8e9` (G3),
  `cafe37b` (G4), `d401c8e` (G5), `2968b26` (G6), `ab56c00` (G7),
  `4d4135d` (G8), `f985df7`/`52349dd`/`9a1719e` (G9), `621b9ea` (G10),
  `b5e57f1` (G11).
- `docs/adr/ADR-0014-portfolio-correlation-risk.md` (follow-up),
  `docs/open_issues.md` (Integration remediation 2026-12-09),
  `docs/runbook.md` sections 14 and 19.
