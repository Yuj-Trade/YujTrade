# Design: add-intrabar-outcome-feed

## Context

Outcome detection (`services/trading_service.py` watch path, dispatched
by `services/outcome_dispatch.py`) resolves barriers from closed candles
via `domain.outcome`. The protocol seam is
`application/outcome_ports.py:IntrabarPriceFeed.last_price(symbol)`,
and `data/intrabar_feed.py:NullIntrabarPriceFeed` returns `None`, so
today the watch behaves exactly as closed-candle detection. Any real
feed must preserve that fallback exactly: feed unavailable, stale, or
disabled means `None`, and `None` means the current path, unchanged.

## Goals / Non-Goals

- Goals: detect a barrier touch intrabar (earlier notification/resolution
  timestamp inside the candle window) without changing any decision
  other than detection timing; keep the off state byte-identical.
- Non-Goals: backtest intrabar simulation, tick replay, barrier geometry
  or threshold changes, new notification content.

## Decisions

- Decision: keep the protocol. The feed returns only
  `(symbol -> last price)`; barrier logic stays in `domain.outcome` and
  the watch. Alternatives considered: passing whole tick streams into
  the watch (couples transport to decision logic; rejected), and
  long-polling inside `domain` (domain must stay pure stdlib; rejected).
- Decision: data source is an owner choice (proposal options A/B/C).
  Recommended default for approval: A (poll the existing provider
  ticker once per watch cycle per due symbol) because it adds no
  dependency and its staleness is bounded by the watch interval.
  B (websocket) wins on latency but owns a connection lifecycle;
  C ties detection to configured venues only.
- Decision: a feed price is usable only with a fetch timestamp inside
  the signal's candle window and a freshness bound agreed at approval;
  otherwise the feed returns `None` for that symbol.
- Decision (pending approval): any enable switch lands default-off and
  is added to `ConfigManager.DEFAULT_CONFIG` only in the implementation
  change, after the source choice is recorded here.

## Risks / Trade-offs

- Polling staleness (option A) can still miss a touch that retraces
  between polls → mitigation: the closed-candle path remains the
  fallback, so misses degrade to today's behavior, never to a wrong
  outcome.
- A wrong/stale price could fabricate an early touch → mitigation:
  timestamp-window and freshness checks in the watch, plus the
  property that a touch is only accepted when the price crosses the
  barrier in the signal's direction.
- Extra provider load once per watch cycle per due symbol → mitigation:
  dedupe symbols per cycle; reuse the provider's ticker cache.

## Migration Plan

Land the feed unwired (composition still selects the null feed), add
watch tests with the null feed proving byte-identical behavior, then
wire the approved source behind the default-off switch. Rollback is
selecting `NullIntrabarPriceFeed` again; no data migration.

## Open Questions

- Which data source (A/B/C) and freshness bound?
- Should an intrabar touch also write the performance ledger
  resolution immediately, or only notify earlier? (Recommendation:
  notify earlier; ledger resolution stays on the closed candle until
  the owner approves the stronger semantics.)
- Roadmap section 8 specification is not in this repository; the owner
  must supply it before it can be proposed.
