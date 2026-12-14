# ADR-0018: Validation statistics correction and promotion gate (default off)

Status: accepted for default-off rollout; enforce requires owner acceptance

Accepted on 2026-12-12 under the capability completion brief (steps
A1–A4). The statistics corrections are behavior changes in reported
numbers only; the gate itself ships `off`.

## Context

Three defects made study statistics unusable:

- `pbo_cscv` sampled block indices as row indices (rows past the first
  `splits` rows never entered any sample) and ranked out-of-sample
  Sharpe descending, so a winner that also won out of sample counted
  as overfit (dominant configuration read PBO 1.0 instead of 0.0).
- Trial registry rows stored the Optuna objective in the `sharpe`
  column, fold scores in `returns` and the fold count in `n_obs`, so
  DSR/PBO were computed on objectives, not return series.
- The CPCV objective concatenated overlapping splits (160 entries for
  40 observations at groups=5, test_groups=2) and read a Sharpe over
  repeated observations.

> **Amendment (2026-12-13):** a leakage defect in the CPCV scoring
> path was confirmed by execution and fixed. The default validation
> series fed `train.tail(500)` (which for a mid-data test block
> contains rows dated after the block) ahead of the test rows, and
> computed returns with a single `shift(1)` across disjoint test
> blocks. Scoring now builds a chronological prefix per test row
> (preceding train rows, last 500, plus test rows up to the current
> row) and computes returns block by block, the first row of each
> block against the last preceding train close. Walk-forward inputs
> and returns are byte-identical to before (regression-pinned). CPCV
> objective values change; golden baselines do not contain them.
> Verified with a recording dummy model on integer and datetime
> indexes and with a real XGBoost model on synthetic data:
> future rows placed before the target row in the frame change 78 of
> 101 last-row `create_features` values, so the leak reached model
> inputs through the feature path as well; the fixed prefix input
> contains no future rows by construction.

## Decision

- **A1**: CSCV samples are the actual `_blocks` rows in time order;
  the in-sample winner's out-of-sample rank is the ascending midrank
  `r = 1 + below + 0.5 * tied`, overfit when `logit(r/(N+1)) <= 0`.
- **A2**: the registry gains `objective` and `series_kind` (legacy rows
  migrate as `legacy` and are excluded from statistics). Walk-forward
  trials record the concatenated per-fold out-of-sample series
  (`walk_forward_oos`, sharpe = domain Sharpe of the series,
  objective = unchanged purged Optuna score); custom-runner trials
  record `unavailable`. One domain function
  `study_statistics(rows, dsr_min_confidence, pbo_splits)` is the single
  implementation used by the optimizer and `validate_study`; DSR uses
  `trials_valid` as N and PBO reports a typed reason
  (`ok|too_few_trials|length_mismatch|identical_configurations`).

  **Amendment (2026-12-13):** the reason enum gains `invalid_splits`.
  Split validity (even, at least four, not exceeding the series
  length) is checked explicitly before `pbo_cscv` is called;
  a series length that does not divide evenly into the splits stays
  `length_mismatch`, as do unequal trial lengths. Precedence:
  `too_few_trials` -> unequal lengths `length_mismatch` ->
  `invalid_splits` -> indivisible `length_mismatch` ->
  `identical_configurations` -> `ok`.
  `WalkForwardValidator.split` test windows were verified disjoint, so
  concatenation needs no deduplication.
- **A3**: `cpcv_full_paths` builds the `phi = C(groups-1, test_groups-1)`
  full paths (each a permutation of all observations, each
  (split, group) pair used once). The CPCV objective is the median
  path Sharpe, recorded as `cpcv_median_path` with the median path's
  returns. `cpcv_report` computes a deflated Sharpe only when
  benchmark inputs are provided (never a `0.0` benchmark).

  **Amendment (2026-12-13, owner decision):** the median path is the
  lower median. With path Sharpes sorted `S_(1) <= ... <= S_(phi)`,
  the median value is `S_(k)` with `k = ceil(phi/2)` — for odd phi
  the middle path, for even phi the lower of the two middle values,
  never their arithmetic mean (which is not any real path's Sharpe
  and would break `sharpe(returns) == sharpe == objective`). The
  representative path is the lowest path index attaining `S_(k)`;
  objective, recorded `sharpe` and `cpcv_report`'s
  `median_path_sharpe` are all `S_(k)`, with the representative
  path's full returns series. For the shipped defaults
  (`groups=6, test_groups=2`, phi=5, odd) values are unchanged.
- **A4**: a validation gate sits on `evaluate_promotion` as an optional
  input (`validation_gate_mode` off/shadow/enforce, defaults
  `validation_gate_max_pbo=0.5`, `validation_gate_min_dsr=0.95` in
  `ConfigManager.DEFAULT_CONFIG`). `off` (the default) ignores it,
  `shadow` logs `validation_gate_shadow: decision=... reasons=...`,
  `enforce` refuses promotion on fail, fail-closed on any `None`
  statistic. No existing promotion caller passes study statistics, so
  the gate is advisory until a path that consumes optimizer study
  results exists; the owner must confirm both thresholds before any
  enforce use.

  **Amendment (2026-12-13, owner decision):** in this release the
  chain has neither producer nor consumer: `evaluate_promotion` is
  called only from `scripts/train_models.py` and `modeling/learner.py`
  (neither passes statistics), `HyperparameterOptimizer` is built by
  no production code, and no production path records trials or passes
  optimizer parameters onward. A silent no-op safety key is a
  fail-open hazard, so startup now follows the D3 pattern:
  `validation_gate_mode=enforce` refuses to start (exit 2) because
  there is no consumer, and `shadow` logs a startup warning that the
  setting has no effect. `off` (the default) is unchanged. The
  threshold defaults (`validation_gate_max_pbo=0.5`,
  `validation_gate_min_dsr=0.95`) are **not** owner-confirmed and
  must not be used in any decision until confirmed in writing.
  Prerequisites before shadow can become meaningful: a real producer
  (operator-run study whose candidate reaches the learner with the
  study id recorded in candidate metadata — new work, owner approval
  required), the CPCV leakage fix and lower-median definition above,
  and statistics validated against a synthetic study with a known
  answer. Enforce additionally requires a defined shadow period
  reviewed by the owner plus written owner confirmation. Rejected
  alternatives: leaving the key a silent no-op, and wiring promotion
  to an empty statistics source.

**Implementation (2026-12-14, integration run v2 S5):** shadow is now
wired into training promotion. `scripts/train_models.py` reads
`validation_gate_mode`, `validation_gate_max_pbo`, and
`validation_gate_min_dsr` from `ConfigManager` (with
`DEFAULT_CONFIG` fallbacks and no literals) and passes them with
`validation_stats=None` to `evaluate_promotion`; in shadow mode the
training entry's decision dictionary gains a `validation_gate` entry
from the direct `validation_gate_decision(None, ...)` call, the
`guard_disabled` branch logs the same shadow result once, and the
promotion outcome is unchanged from `off`. An unknown mode or
`enforce` exits 2 before any setup in the training script, and
startup still refuses `enforce` (exit 2). Thresholds remain
unconfirmed; this ADR's status line is unchanged.

## Consequences

- Reported PBO/DSR values change (they were wrong); trading defaults
  and the walk-forward Optuna objective are unchanged. The CPCV
  objective changes, but only for `validation_scheme=cpcv` (default is
  walk-forward). Golden baselines do not contain these statistics and
  are byte-identical.

## Verification

- Seeded reference comparison for PBO (independent in-test
  implementation, equality to 1e-12), dominant-case 0.0,
  winner-never-wins 1.0, last-block sensitivity, invalid shapes.
- Registry migration from the old schema, legacy exclusion, DSR
  benchmark on `trials_valid`, every `pbo_reason`, disjoint
  walk-forward windows.
- CPCV properties: phi formula, permutation paths, single use of every
  (split, group) pair, purge/embargo leakage checks, report with and
  without benchmark inputs.
- Gate decision table for off/shadow/enforce plus fail-closed `None`
  handling and the shipped defaults.

## Rollback

Revert the individual step commits (`A1`..`A4`); each is self-contained
with its tests. Rolling back A2 also rolls back the registry columns —
older code ignores the extra columns, and SQLite rows keep both. The
gate defaults to off, so rolling back A4 alone cannot change promotion
behavior.
