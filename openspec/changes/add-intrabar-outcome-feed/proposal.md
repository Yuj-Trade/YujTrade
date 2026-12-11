# Proposal: add-intrabar-outcome-feed

## Why

Signal outcome detection runs on closed candles only, so a stop or target
touched inside a candle and retraced before the close is reported late
(at the candle close plus the watch interval) or not at all. The seam
already exists and is deliberately unwired:
`application/outcome_ports.py:IntrabarPriceFeed` (protocol with
`last_price(symbol) -> float | None`) and
`data/intrabar_feed.py:NullIntrabarPriceFeed`, which always returns
`None`. Wiring a real feed changes when outcomes are detected, which is
a behavior change that needs an owner-approved data source first.

## What Changes

- A real `IntrabarPriceFeed` implementation behind the existing protocol,
  selected only when the owner approves the data source below; the
  default/off path keeps `NullIntrabarPriceFeed` and is byte-identical
  to today.
- The outcome watch may consult the feed for a due signal's symbol and
  use a returned price strictly inside that signal's candle window as a
  barrier-touch observation; a `None` result (unavailable, stale or
  disabled) falls back to the closed-candle path unchanged.
- No change to signal generation, sizing, gates, thresholds, ledger
  writes or notification content; only detection timing can move
  earlier, and only inside the candle window.

## Impact

- Affected specs: `outcome-notifications` (delta in
  `specs/outcome-notifications/spec.md`).
- Affected code (after approval): `data/intrabar_feed.py`,
  `application/outcome_ports.py` (protocol unchanged), the watch loop in
  `services/outcome_dispatch.py` / `services/trading_service.py`,
  composition in `services/trading_service.py:create_trading_stack()`.
- No new config default is enabled by this proposal; if a switch is
  added later it is default-off and named in the approval record.

## Data source decision required from the owner

Pick one before implementation; the design doc compares them:

- A. Poll the existing market-data provider ticker (`fetch_ticker`)
  once per watch cycle per due symbol. No new dependency.
- B. Stream trades/tickers over a websocket. Lowest latency, new
  connection lifecycle to own.
- C. Poll an exchange ticker through the existing ccxt gateway. Venue
  specific; only symbols on configured venues.

## Non-goals

Backtesting intrabar paths, tick-level replay, changing barrier
geometry, and roadmap section 8 (its specification is not in this
repository; see `docs/operator_pending.md`).
