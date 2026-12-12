# ADR-0019: HMM regime filtering, stored standardization and entry-time calibration

Status: accepted for default-off rollout; enforce requires owner acceptance

Accepted on 2026-12-12 under the capability completion brief (C1–C4).
The default regime mode stays `heuristic`; nothing here changes it.

## Context

The HMM filter ran on the last observation only, standardization
statistics were recomputed from the current window at inference (they
were fitted on the training window but never stored), multiplier
calibration used the state at resolution time instead of entry time,
and missing artifacts were cached as `None` forever.

## Decision

- `resolve` filters the last `regime_filter_window` observations
  (default 200, minimum 2) and takes the final state, for `hmm` and
  `hmm_shadow`. Reproduction: 30 bear observations plus one mild bull
  observation read bull (0.742) last-only versus bear (0.814) over
  history.
- `HMMParameters` carries `observation_mean`/`observation_deviation`;
  `fit_regime` stores the training statistics and the sidecar payload
  writes them. Artifacts without valid statistics are unusable
  (`regime artifact lacks standardization statistics; retrain`) and
  inference scales with the stored statistics.
- `TradingSignal.hmm_state` is recorded at generation, stored in
  tracker details, and written to the ledger with
  `hmm_state_source='entry'` (absent values record `None`/`'legacy'`;
  pre-change rows read as `'resolution'`). Calibration uses only
  entry-sourced rows.
- Artifact loads (regime parameters, regime multipliers, meta models)
  go through `common.artifact_cache.ArtifactCache`: fingerprint-keyed
  (directory + mtime), `None` results retry after
  `artifact_refresh_seconds` (default 300).

## Consequences

Existing regime artifacts lack standardization statistics and are
unusable until retrained (operator action, fail-safe unknown state).
HMM multipliers now calibrate from entry-time states only.

## Verification

History-window reproduction and window-limit tests, stored-statistics
independence from window content, missing-statistics loader rejection,
payload round-trip, entry-state recording with a changed resolution
state, legacy-row exclusion in calibration, ledger migration on an
old-schema database, and cache refresh/mtime/no-reread tests.

## Rollback

Revert the C1–C4 commits individually; artifacts retrained with the
new sidecar fields remain readable by older code (extra fields are
ignored), and ledger rows keep the extra source column harmlessly.
