# ADR-0014: Correlation-aware portfolio risk (4.0.7)

Status: proposed

Implemented under the owner implementation brief of 2026-11-06 and recorded in
`docs/implementation-log.md`. The mode ships `off`; `shadow` and `enforce` are
operator decisions, not code defaults.

## Context

`RiskManager.evaluate` checks per-trade risk, total exposure
(`max_portfolio_exposure_pct` 60), single position (10%) and count
(`max_concurrent_positions` 6). None of them look at how positions correlate
with each other. Six long positions across BTC, ETH and altcoins pass every
check while they behave like one leveraged bet on the crypto factor. The
ranking step (`SignalRanking.rank_signals`) sorts by standalone score and
ignores the open book, so a cycle can fill the cap with the most correlated
names.

The requirement is to limit the risk of the whole book, not only each trade,
and to prefer diversified candidates in ranking.

## Decision

### 1. Three layers, one direction

`domain/portfolio_risk.py` holds the pure math and imports only the standard
library (enforced by `tests/unit/test_architecture.py`, `mypy domain` strict).
`analysis/portfolio_covariance.py` is the only new place that touches numpy and
scikit-learn; it estimates the covariance and returns a frozen
`PortfolioRiskView` made of plain tuples. `trading/portfolio_risk_service.py`
is the adapter: it reads configuration, memoizes the view, converts the book
into signed weights, calls the domain and applies the result. It never imports
ccxt. `trading/risk_manager.py` is unchanged, and the portfolio checks run
after `evaluate` in the adapter.

### 2. Mode `off` is byte-identical behavior

`size_signal_for(signal, portfolio, risk_manager, portfolio_risk=None)` and the
ranking step return exactly what they returned before when the mode is `off`,
when `portfolio_risk` is `None`, or when no view is built. Mode `shadow` logs
`portfolio_risk_shadow` and returns the original decision. Mode `enforce`
scales the size by `k`, or rejects with `portfolio:<check>`.

### 3. The view is estimated, never guessed

`build_portfolio_risk_view` fetches `1d` candles through the existing
`MarketDataProvider.fetch_ohlcv_data(symbol, "1d", limit=lookback_days + 1)`;
no new fetch path exists. Timestamps are inner-joined across symbols, a symbol
with fewer than `portfolio_corr_min_overlap_days` common bars is excluded and
logged, and nothing is zero-filled. Returns are daily log returns on common
timestamps; the covariance is the Ledoit-Wolf shrinkage estimate. Fewer than
two surviving symbols raises `PortfolioRiskUnavailable`
(`common/exceptions.py`), which the service turns into a warning and, in
enforce mode, a refusal with `portfolio:corr_unavailable`.

### 4. Book-level math

Cluster exposure, daily volatility, CVaR95 and effective bets are the four
checks. The marginal-scale solver returns the largest `k` in `[0, 1]` that
keeps the candidate's cluster inside `max_cluster_exposure_pct`, the book
volatility inside `max_daily_portfolio_vol_pct` and the historical CVaR95
inside `max_portfolio_cvar95_pct`; the binding check is the argmin. A halt
applies when the book alone already exceeds the volatility budget or the CVaR
cap, and it blocks new entries only: it never closes an existing position.
CVaR is solved by bisection and assumes it is nondecreasing in `k`.

### 5. HRP as the risk budget reference

Cluster labels come from cutting an average-linkage merge tree at
`sqrt(0.5 * (1 - portfolio_cluster_corr_threshold))`, the leaf order of the
same tree feeds the Hierarchical Risk Parity bisection with inverse-variance
weights inside a cluster, and the HRP vector is the budget target of the
ranking factor. It is a reference for preference, not a target the portfolio is
forced to hold.

### 6. Ranking prefers diversification, it does not force it

`SignalRanking.select_diversified` greedily re-selects candidates by
`calculate_signal_score * correlation_factor * budget_factor`, recomputing the
penalty after every pick against the open book plus the already selected
candidates. Only same-direction pairs are penalized, because opposite-direction
positions hedge. The per-timeframe cap and `max_signals_per_run` logic stay
exactly where they were and in the same order.

### 7. Operator-only safety caps

The eleven keys live only in `ConfigManager.DEFAULT_CONFIG`, are absent from
`config/profile_schema.py` (the Telegram profile cannot reach them), and are
validated in `build_portfolio_risk_config`: an out-of-range value raises
`ValueError`, so the stack does not start with an invalid portfolio risk
configuration. `create_trading_stack()` builds the service; nothing builds a
second one.

### 8. Prometheus instrumentation was left out

The instrumentation pattern exists in `common/metrics.py`, but adding the
portfolio-risk counters, gauges and histogram would have required staging a
file that the implementation brief's explicit path list excluded. Observability
for this release is the structured log events (`portfolio_risk_shadow`,
`portfolio_risk_reject`, `portfolio_view_unavailable`); the Prometheus series
are a follow-up, tracked in `docs/open_issues.md`.

## Consequences

- Mode `off` (the shipped default) leaves every emitted signal, every size and
  every golden baseline byte-identical to the previous release.
- `shadow` produces no behavior change and is the only mode that can be
  reviewed without touching execution.
- `enforce` can only refuse or shrink an entry; it never closes a position,
  never hedges and never routes an order.
- The covariance matrix is estimated on the configured universe, so a symbol
  outside `symbols.txt` is refused with `portfolio:corr_unavailable` even
  though `RiskManager` could size it.
- `/paper` builds the risk view once per UTC date; a first order after a
  restart builds it before sizing, and enforce refuses if the build failed.

## Rollout

The operator moves to `shadow` for at least 14 daily cycles, reviews the
`portfolio_risk_shadow` records, and only then sets `enforce`. Since
2026-12-09 (ADR-0015) the shadow sizing records come from `_select_candidates`
sizing every selected candidate each cycle, so collecting them no longer
needs a manual `/exchange_execute` run. Proposed exit
criteria for the shadow phase, recorded here and in `docs/open_issues.md`:
view unavailable in fewer than 2% of cycles; rejection rate between 5% and 40%
of candidates; no single check rejecting more than 80% of candidates; no
non-finite output.

## Follow-up (2026-12-09)

Implemented under ADR-0015 (single sizing and candidate path):

- Q-03 is closed: `TradingService.size_signal` is async and builds the
  risk view itself in `shadow`/`enforce`; no caller has to await
  `ensure_portfolio_risk_view()` first.
- Q-01 measurement changed: in `shadow`, `_select_candidates` sizes every
  selected candidate each cycle, so the sizing records are complete
  without a manual `/exchange_execute`. The 14-day soak itself remains an
  operator step.
- The view cache now holds up to four cycle keys (ADR-0015 D-e) instead of
  a single slot, and ranking values out-of-view open positions at their
  marks (ADR-0015 D-b; Q-06 partially closed).
