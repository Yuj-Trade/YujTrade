# Capability: outcome-notifications

## ADDED Requirements

### Requirement: Intrabar price feed seam

The system SHALL obtain intrabar prices only through the
`IntrabarPriceFeed` protocol (`last_price(symbol) -> float | None`); a
result of `None` SHALL mean unavailable and SHALL leave detection on
the closed-candle path unchanged.

#### Scenario: Null feed preserves closed-candle detection

- GIVEN the null feed is selected (the default)
- WHEN the outcome watch runs for a due signal
- THEN outcomes are detected exactly as they are today, at candle close

#### Scenario: Unavailable symbol falls back per symbol

- GIVEN a real feed is wired and returns `None` for one due symbol
- WHEN the watch runs that cycle
- THEN that symbol is resolved from its closed candle and other symbols
  are unaffected

### Requirement: Intrabar touch acceptance

The system SHALL accept a feed price as a barrier observation only when
its fetch timestamp lies inside the signal's candle window, the price
is fresh within the approved bound, and the price crosses the barrier
in the signal's direction.

#### Scenario: In-window touch detected before candle close

- GIVEN a long signal whose target is touched by an accepted feed price
  inside its 1h candle window
- WHEN the watch polls before that candle closes
- THEN the target outcome is detected in that cycle, not at close

#### Scenario: Out-of-window price is rejected

- GIVEN a feed price fetched before the signal's candle window opens
- WHEN the watch evaluates that signal
- THEN the price is ignored and detection falls back to closed candles
