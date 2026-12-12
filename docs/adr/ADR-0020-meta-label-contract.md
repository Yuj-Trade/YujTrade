# ADR-0020: Meta-label sizing consistency and feature-set contract

Status: accepted for default-off rollout; enforce requires owner acceptance

Accepted on 2026-12-12 under the capability completion brief (D1–D4).
`meta_label_mode` stays `off` by default.

## Context

Ranking dropped enforce candidates without a probability, but sizing
never primed one and silently fell back to win-rate 0.5 / payoff 2.0.
The model feature hash included the auxiliary features while the
feature store hashed base features only, so the two never matched;
inference imputed missing features with 0.0, ignored stored hashes,
and training mixed feature sets. The probability cache was unbounded.

## Decision

- `size_signal` primes the meta service when its mode is not off;
  `_kelly_inputs` reports availability and enforce sizing without a
  probability returns `meta:unavailable`. Shadow/off are unchanged.
- `MetaLabelFit.store_feature_set_hash` covers base features only and
  is written to the sidecar payload and artifact metadata alongside
  the model-side `feature_set_hash`. Artifacts without a store hash
  are unusable (retrain required).
- `raw_probability` raises on missing features (no imputation);
  stored-vector lookup filters by store hash; training groups rows by
  store hash and trains only the largest group meeting
  `meta_label_min_samples`, logging the rest as skipped.
- Startup refuses (exit 2) meta shadow/enforce without
  `feature_store_enabled`.
- The probability cache is insertion-ordered and capped at 5000
  entries (oldest evicted).

## Consequences

Pre-contract meta artifacts cannot be loaded until retrained
(operator action). Enforce sizing becomes stricter: no probability,
no trade — matching ranking.

## Verification

Enforce-without-probability rejection, primed-probability Kelly
inputs, shadow/off parity with baseline, missing-feature raise,
store-hash vector filtering end-to-end, hash-group training selection,
hash-less artifact rejection, startup refusal, and cache eviction at
5000 entries.

## Rollback

Revert the D1–D4 commits individually. Retrained artifacts carry both
hashes; older code ignores the store hash field.
