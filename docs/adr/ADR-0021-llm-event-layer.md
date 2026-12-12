# ADR-0021: LLM event layer hardening and scheduled extraction

Status: accepted for default-off rollout; enforce requires owner acceptance

Accepted on 2026-12-12 under the capability completion brief (E1–E4).
`llm_enabled` and `event_veto_mode` stay off by default.

## Context

Untrusted news text was interpolated raw into LLM prompts, veto
windows compared timestamps as text (offset timestamps sorted
wrongly), the LLM budget check was not thread-safe, and extraction
only ran from a manual script, leaving the veto without a data source.

## Decision

- Prompt rendering XML-escapes id/published/title (including quotes),
  strips control characters, and truncates titles to 500 characters.
- Stored `published_at` values are normalized to UTC and the veto
  window compares with `julianday`, verified against the target
  Python SQLite.
- The LLM hourly/daily budget is guarded by a threading lock: the
  call slot is reserved under the lock before the request and token
  usage is added under the same lock after the response.
- `extract_events_from_news` in `analysis/event_extractor.py` holds
  the fetch+extract body (the manual script delegates; exit codes
  unchanged). `main` starts `_event_extraction_loop` only when both
  `event_extraction_enabled` and `llm_enabled` are true, recording
  `event_extraction` job runs in the scheduler store; failures are
  logged, recorded, and the loop continues.

## Consequences

In `enforce` the veto fails closed on an unreadable store (from the
second pass, refined in S2 so shadow/off never raise into callers).
Scheduled extraction adds at most one LLM budget spend per interval,
bounded by the existing hourly/daily budgets.

## Verification

Injection-render test (tag count equals item count), offset-window
exclusion/inclusion tests, UTC storage test, 50-thread budget test
(exactly the hourly limit reaches the fake client), lock-blocking
test, and loop tests for disabled/success/failure recording with
fakes only (no network).

## Rollback

Revert the E1–E4 commits individually. Stored rows remain valid
(UTC timestamps compare correctly under both the old text comparison
for normalized values and julianday). Disable scheduled extraction by
setting `event_extraction_enabled=false`.
