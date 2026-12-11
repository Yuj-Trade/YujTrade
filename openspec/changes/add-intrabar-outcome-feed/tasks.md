# Tasks: add-intrabar-outcome-feed

- [ ] Owner approval: choose the data source (A poll provider ticker,
  B websocket stream, or C ccxt venue ticker) and the freshness bound;
  record the choice in design.md
- [ ] Owner decision: intrabar touch notifies early only, or also
  resolves the ledger early
- [ ] Implement the approved feed in `data/intrabar_feed.py` behind the
  existing `IntrabarPriceFeed` protocol (async only, no sync I/O),
  returning `None` when unavailable, stale, or outside the window
- [ ] Wire the watch to consult the feed per due symbol per cycle with
  the null feed still the default selection in `create_trading_stack()`
- [ ] Add unit tests per the scenarios in
  `specs/outcome-notifications/spec.md`, including null-feed parity with
  today's closed-candle outcomes and stale/out-of-window rejection
- [ ] Run the full gate plus `pytest -m slow -q`; confirm golden hashes
  equal the baseline
- [ ] Update `docs/runbook.md` (detection timing) and
  `docs/adr/ADR-0010-signal-outcome-notifications.md` amendment note
