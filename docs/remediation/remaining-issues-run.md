# Remaining-issues remediation run 2026-12-22

Executed unattended on `main` only, steps S0-S10 in order, one commit per
step, no branch, worktree, amend, reset, rebase or push. Release commit
`chore: release v4.4.0` and annotated tag `v4.4.0` follow after S10 at the
owner's request (local tag only; push remains an owner action).

## Step table

| Step | Status | SHA | Test counts | Golden unchanged | Evidence / blocker |
|---|---|---|---|---|---|
| S0 | APPROVED | `a493f48` | default gate 2791 passed, 5 skipped, 20 deselected; ruff clean; mypy domain clean | yes | preflight below |
| S1 | APPROVED | `e97a56f` | fail-before 11 failed / 2 passed; targeted 47 passed; default gate 2805 passed, 5 skipped, 20 deselected; ruff/mypy clean | yes | S1 section below |
| S2 | APPROVED | `b68cf76` | fail-before 6 failed + 1 collection error; targeted 54 passed; default gate 2817 passed, 5 skipped, 20 deselected; ruff/mypy clean | yes | S2 section below |
| S3 | APPROVED | `7423de1` | fail-before 2 failed / 1 passed; targeted modeling+services 274 passed; default gate 2820 passed, 5 skipped, 20 deselected; ruff/mypy clean | yes | S3 section below |
| S4 | APPROVED | `a16fca7` | read-only audit; doc-style tests pass; no code changed since the S3 full gate | yes | S4 section below |
| S5 | APPROVED | `fa8fe59` | fail-before collection error; targeted 11 + 37 passed; default gate 2826 passed, 5 skipped, 20 deselected; ruff/mypy clean | yes | S5 section below |
| S6 | APPROVED | `3190288` | fail-before 7 failed; targeted 40 passed; default gate 2833 passed, 5 skipped, 20 deselected; ruff/mypy clean | yes | S6 section below |
| S7 | APPROVED | `e2a3ebe` | fail-before 6 failed / 6 passed; targeted 126 passed; default gate 2838 passed, 5 skipped, 20 deselected; ruff/mypy clean | yes | S7 section below |
| S8 | APPROVED | `c468fb2` | openspec 2.4.2 (npx cache, no global install): all 10 changes valid under --strict before and after edits; doc-style tests pass | yes | S8 section below |
| S9 | APPROVED | `605362a` | docs-only sync; doc-style tests pass; counts from the S7 real gate output (2838 passed) | yes | S9 section below |
| S10 | APPROVED | this commit | default 2838 passed; coverage 94.28% (domain); slow 20 passed x2; ruff/mypy clean; arch+presentation 21 passed; container gate green | yes | S10 section below |

## S0 preflight (2026-12-22)

- HEAD: `abccb4bcb13ef346197970482122e34f23897ae5` (`chore: release v4.3.0`),
  branch `main`.
- `origin/main`: `abccb4bcb13ef346197970482122e34f23897ae5` (equal to HEAD).
- Working tree: one pre-existing dirty file,
  `docs/remediation/learning-review-2026-10-29.md` (1 insertion, 1 deletion,
  generated-at timestamp only). Never staged, edited or reverted in this run.
- Processes: no bot or training process running. Python processes present are
  only headroom/graphify MCP tooling (command lines checked).
- Python: system python 3.13.17 has no project dependencies; `.venv`
  (3.13.17, pandas 3.1.2) is the working interpreter for every gate.
  `Main/` is a stale vendored venv pointing at a missing interpreter and was
  not used.
- Baseline gates at HEAD: `python -m pytest -m "not slow and not ml" -q`
  reports 2791 passed, 5 skipped, 20 deselected, 0 xfailed (641.82s);
  `ruff check .` clean; `ruff format --check .` clean (422 files);
  `mypy domain` clean (19 files); `git diff --check` clean.
- Golden hashes (SHA-256, unchanged after the baseline gate):
  - `tests/golden/backtest_baseline.json`:
    `d17e604f011a94909796c907321eafb9bd2558e07b50f3d3e5d4e1b4a9c6a512`
  - `tests/golden/signals_baseline.json`:
    `5fb62233d3134f7d50d6b1740527f7fd5d3f849dc49d66fffabc92aeba613e19`
  - `tests/golden/backtest_cost_v2_baseline.json`:
    `a533b2ad45ccb28c52d051a1c982d303c996eb16c150a081c05dfa57c8c09011`
  The first two match `tests/golden/golden.sha256`; the cost-v2 file has no
  manifest line (pre-existing state, unchanged in this run).
- Runtime hash inventory taken before the baseline gate and verified
  byte-identical after it (no added, deleted or modified files):
  `runs/` 455 files / 8,641,295 bytes, `artifacts/` 596 files /
  48,575,616 bytes, `models/` 138 files / 21,385,155 bytes.
- Backup outside the repo:
  `C:\Users\iammr\AppData\Local\Temp\opencode\yujtrade-backup-S0-20261222`
  containing copies of the three trees plus `inventory.json` (1189 entries
  with per-file SHA-256 and size).
- `runs/quarantine.json` at S0 lists 13 keys:
  `xgboost:ASTR/USDT:1w`, `xgboost:BNB/USDT:1w`, `xgboost:BTC/USDT:1d`,
  `xgboost:DOT/USDT:1w`, `xgboost:ETH/USDT:1d`, `xgboost:ETH/USDT:1w`,
  `xgboost:LINK/USDT:1d`, `xgboost:LINK/USDT:1w`, `xgboost:LTC/USDT:1d`,
  `xgboost:LTC/USDT:1w`, `xgboost:SOL/USDT:1w`, `xgboost:SUI/USDT:1d`,
  `xgboost:XRP/USDT:1w`.

## S1 quarantine bypass (critical)

- Fail-before: `tests/unit/modeling/test_quarantine_legacy_bypass.py` reports
  11 failed, 2 passed against the pre-fix code (legacy positive controls for
  lstm and xgboost pass before and after).
- Fix: `ArtifactRegistry.is_quarantined()` is now public (fail-closed: an
  unreadable quarantine file quarantines every key). `ModelManager.get_model`
  computes the legacy block before any cache return: a quarantined key, an
  unreadable quarantine file, or registry versions without a current pointer
  never loads the legacy `models/<type>` files and returns the model with
  `is_trained=False`; a cached trained model is evicted and cleaned up as soon
  as its key becomes blocked. Legacy loading remains only for keys with no
  registry version and no quarantine.
- Other loaders checked: `scripts/run_holdout.py` loads ML only through
  `ModelManager` (fixed by the same change) and its leakage check reads
  `current_dir()` (never a legacy path). Regime
  (`strategy/regime_model.py`) and meta-label model loading
  (`trading/meta_label_service.py:model_for`) resolve only through
  `current_dir()` and were already fail-closed; the meta-label prediction
  cache accessor `probability()` now re-checks `model_for()` before serving a
  cached probability. Warm start derives from `get_model(...).is_trained`, so
  a blocked key can no longer warm-start (covered by a dedicated test).
- Read-only real-registry verification after the fix: every one of the 13
  keys in `runs/quarantine.json` resolves to `is_trained=False` with no load
  call, and **all 13 keys have both a legacy model file and a legacy scaler
  file present** under `models/xgboost/` — i.e. every quarantined key was
  loadable through the bypass before this step. No runtime file was changed.
- Gates: targeted 47 passed (bypass, quarantine, artifacts, training
  isolation, meta-label service, regime); default gate 2805 passed,
  5 skipped, 20 deselected; ruff check/format clean; `mypy domain` clean;
  `git diff --check` clean; golden hashes unchanged.

## S2 quarantine lifecycle

- Fail-before: lifecycle tests 5 failed / 1 passed, train-script quarantine
  test 1 failed, learner quarantine test 1 failed, release-script tests a
  collection error (module missing).
- `ArtifactRegistry.promote_version` raises `ValueError` for a quarantined
  key (including an unreadable quarantine file) and leaves the pointer
  unchanged. `create_version(update_current=True)` for a quarantined key
  stores the version, leaves the pointer unchanged and logs a warning.
- `ModelManager.train_model(promote=True)` for a quarantined key stores the
  version, returns `TrainingOutcome(promoted=False)`, and does not cache the
  model as active (the non-promote cleanup path runs).
- `scripts/train_models.py` reports entry `status="quarantined"`,
  `reason="quarantined"`, `promoted=False` on both promotion paths;
  `ModelLearner` records outcome status `quarantined` and emits a
  `promotion_failed` learning event with reason `quarantined`, never
  `promoted`. Both helpers require an actual `True` from `is_quarantined`:
  the first full-gate run exposed three `test_learner_alerts` failures caused
  by a `MagicMock` registry returning a truthy mock; fixed and re-verified.
- New `scripts/release_quarantine.py --model-type --symbol --timeframe
  --version [--artifact-root]`: verifies required metadata keys and every
  `files_sha256` entry, writes `current.json` atomically, then removes only
  that key from `runs/quarantine.json` atomically (with pointer rollback if
  the second write fails). Unreadable quarantine, unquarantined key, missing
  version/metadata, or hash mismatch exits 1 and changes nothing (all five
  cases tested byte-identically). It was not run against real runtime data.
- Docs: runbook section 3.2 quarantine/release subsection, README commands
  table row and quarantine paragraph, ADR-0008 addendum dated 2026-12-22.
- Gates: targeted 54 passed; first full gate 3 failed / 2814 passed (the
  MagicMock issue above), re-run after the fix 2817 passed, 5 skipped,
  20 deselected; ruff check/format clean; `mypy domain` clean; golden
  hashes unchanged.

## S3 test isolation for models/

- Fail-before: `test_hermetic_guard_models.py` 2 failed / 1 passed
  (`ModelManager` default and `ConfigManager` `model_path` were not
  redirected; the snapshot/diff probe passed because those helpers are
  tree-agnostic).
- `tests/conftest.py:hermetic_runtime` now also redirects
  `ModelManager.__init__`'s `model_path` default, the `LSTMModel` and
  `XGBoostModel` `model_path` defaults (VAR-parameter-aware alignment), and
  `ConfigManager.DEFAULT_CONFIG["model_path"]` to `tmp_path/models`.
  The runtime write guard snapshots `runs/`, `artifacts/` **and `models/`**
  per test.
- New tests prove the redirected defaults and that a write inside the real
  `models/` tree is detected by snapshot/diff (probe file created and
  removed inside the test).
- The first targeted run exposed one failure,
  `test_models_history_provider.py::test_xgboost_model_wires_a_history_warehouse_by_default`,
  caused by the defaults patch misaligning on `XGBoostModel`'s `**params`
  (overwriting `history_provider`); the offset calculation now excludes
  VAR_POSITIONAL/VAR_KEYWORD parameters. After the fix the full default
  gate is green with the `models/` guard active, so no other test writes
  into the real `models/` tree.
- Gates: targeted 274 passed (guard, modeling, services); default gate
  2820 passed, 5 skipped, 20 deselected; ruff check/format clean;
  `mypy domain` clean; golden hashes unchanged. No production code changed.

## S4 push audit (read-only)

Question: the previous (standard-decisions) run recorded `origin/main`
`2612f3d` at its start and `2374ccf` (its own last P1 commit) at its end,
while recording that no push was attempted. Who or what pushed?

Evidence gathered locally (nothing changed, nothing pushed):

- `git reflog show origin/main --date=iso` records "update by push" entries:
  `97b56b7` 2026-12-14 12:12, `2612f3d` 2026-12-15 03:52, `0f6cf69`
  2026-12-15 09:20, `2374ccf` 2026-12-15 11:19, `d48bddc` 2026-12-22 05:58,
  `abccb4b` 2026-12-22 06:00 (all +0330). Reflog entries carry no actor or
  credential identity.
- The standard-decisions run file records at H0 that origin was already
  `2612f3d`, "an external push advanced origin by two commits (`f3a7f9f`,
  `2612f3d`) before this run", and at F3 that its push was not attempted
  because the precondition `origin == 97b56b7` had failed (`origin` is
  `2374ccf`). Its P1 commits are `0f6cf69`, `9376101`, `2374ccf`.
- The `0f6cf69` push (2026-12-15 09:20) and the `2374ccf` push
  (2026-12-15 11:19) therefore happened during that run's own window, after
  the run's "no push attempted" recording basis was set.
- Local mechanisms: `.git/hooks/` contains only the 14 stock `*.sample`
  files; `core.hooksPath` is unset; `git config --list` has no push alias,
  `pushurl`, or `insteadOf` rewriting (only `remote.origin.url`,
  `branch.main.remote`, LFS filters, and the global user identity
  "I am MrKaveh"). Nothing local would push automatically.

**Finding: undetermined.** Local evidence proves pushes to `0f6cf69` and
`2374ccf` occurred during the previous run's window despite that run
recording no push was attempted, but it cannot identify who or what pushed
(an owner manual push or another credentialed session are both consistent
with the reflog). This run does not push; authorizing pushes remains an
owner action.

## S5 default trial objective

- Fail-before: `test_run_trial_study.py` collection error (the default
  objective helpers did not exist).
- `scripts/run_trial_study.py` gains `--symbol`, `--timeframe`,
  `--model-type` (plus `--ohlcv-store-path` and `--artifact-root` overrides).
  The default objective reads local stored candles only (read-only SQLite
  against the OHLCV store schema, limit from `model_data_limits`), constructs
  a `HyperparameterOptimizer` whose trial registry lives under the temporary
  artifact root, and scores each trial through the existing walk-forward
  validation series/score aggregated by `purged_objective_score`
  (`series_kind="walk_forward_oos"`). Fold models are written under the
  temporary artifact root only; no production artifact or pointer is touched.
  Fewer than 200 stored rows (or a missing/unreadable store) exits 2 and
  writes nothing — verified at CLI level with a tmp store and tmp registry.
  `objective_factory=` injection is unchanged and still takes precedence.
- Tests use `tmp_path` only (fake optimizer/model for the objective itself,
  a real sqlite store for the loader); the CLI was not run against the real
  registry or the real candle store.
- Docs: runbook section 22.2 trial-study paragraph rewritten to match.
- Gates: targeted 11 passed plus 37 related optimizer/walk-forward tests;
  default gate 2826 passed, 5 skipped, 20 deselected; ruff check/format
  clean; `mypy domain` clean; golden hashes unchanged.

## S6 source-health alerts wired

- Fail-before: `test_scheduled_notifications.py` 7 failed (no handler tick,
  no loop wiring).
- `TelegramBotHandler.maybe_send_source_health_alerts` is called from the
  existing `_scheduled_analysis_loop` in `main.py` (same try/except tick
  pattern as the daily digest; no new scheduler). It reads
  `source_health_alerts_enabled` (default stays `False`) and
  `source_health_alert_min_interval_minutes` from the applied config
  (profile overrides included), respects quiet hours via
  `automatic_signals_allowed`, snapshots the existing source-health port,
  and evaluates transitions with `evaluate_source_health_alerts`. Sends are
  plain-text C2 via `_send_message_with_retry`. Transition and
  minimum-interval state advance only after every alert is sent; a failed
  send leaves state unchanged so the next tick retries, and minimum-interval
  suppression does not lose the pending transition. A send failure is logged
  and never breaks the loop.
- Presentation contract: the new plain-text send site is allow-listed in
  `test_presentation_contract.py` and `docs/presentation-style.md`.
- Tests: disabled sends nothing; enabled sends once per transition and once
  per recovery; failure retried next tick; minimum interval suppresses then
  sends; quiet hours block without losing the transition; get-only profile
  config honoured; scheduled loop calls the tick.
- Gates: targeted 40 passed; default gate 2833 passed, 5 skipped,
  20 deselected; ruff check/format clean; `mypy domain` clean; golden
  hashes unchanged.

## S7 weekly report wired

- Fail-before: 6 failed / 6 passed (weekly tick missing; scheduled-loop
  weekly assertion failed).
- `TelegramBotHandler.maybe_send_weekly_report` is called from the same
  existing scheduled loop (no new scheduler). `weekly_report_enabled`
  (default stays `False`) is read from the applied config including profile
  overrides; quiet hours are respected; the text is built with
  `build_weekly_report_text` from the existing
  `TradingService.build_performance_report`. The sent ISO week
  (`<year>-W<week>`) is persisted atomically in
  `weekly_report_state_path` (new default `runs/weekly_report_sent.json`)
  and marked only after a successful send, so at most one report per ISO
  week is sent, the guarantee survives restarts, and failures retry next
  tick without breaking the loop. Sends are plain-text C2 via
  `_send_message_with_retry`; the new send site is allow-listed in the
  presentation contract and `docs/presentation-style.md`.
- Tests: disabled sends nothing and writes nothing; enabled sends once per
  ISO week across handler instances; failure retried and week marked only
  after success; quiet hours block without marking; get-only profile config
  honoured; scheduled loop calls the weekly tick.
- Gates: targeted 126 passed; default gate 2838 passed, 5 skipped,
  20 deselected; ruff check/format clean; `mypy domain` clean; golden
  hashes unchanged.

## S8 OpenSpec validation

- The `openspec` CLI is not installed globally on this host. It was run via
  the npx cache (`npx --yes @fission-ai/openspec`, version 2.4.2) — no
  global installation. The 2026-12-31 waiver deadline is therefore met
  early rather than left open.
- `openspec validate <change> --strict` passes for every active change:
  `add-telegram-weekly-report`, `add-telegram-source-health-alert`,
  `add-telegram-event-feed`, `add-telegram-validation-status`,
  `add-telegram-digest-on-demand`, `add-telegram-signal-outcomes`,
  `add-telegram-models-status`, `add-telegram-read-only-enablers`,
  `add-intrabar-outcome-feed`, `add-asset-reference-store`. No validation
  errors had to be fixed.
- The eight telegram `tasks.md` waiver lines ("CLI validation: not run...")
  are replaced with the validation record dated 2026-12-23, and their four
  implementation tasks are checked off (all eight changes are implemented,
  the last two by S6/S7 of this run). `add-intrabar-outcome-feed` and
  `add-asset-reference-store` carry no waiver line and remain unchecked
  proposals awaiting owner approval; both validate as-is.
- Re-validation after the edits: all 10 changes still valid.
- Docs-only step (no code changed since the S7 full gate): doc-style tests
  pass; golden hashes unchanged.

## S9 docs sync

- `docs/operator_pending.md`: OD-INC1-C closed on the R3 evidence (10 rows
  in the INC-1 window, 48,177 total, all integrity checks pass, kept per
  D4); OD-PUSH-REC rewritten with the real reflog refs and the S4
  undetermined finding; trial-producer and OD-S6 entries resolved by S5;
  OD-SCHED-C8C9 resolved by S6/S7; OD-VAL-WAIVER resolved by S8;
  OD-POL-TEST updated for the S3 `models/` guard; OD-INC1-B corrected
  (registry-only 40/40 verification, legacy bypass until S1, release via
  script instead of hand-editing `runs/quarantine.json`).
- `docs/open_issues.md`: new remediation resolved section; owner actions
  (restart, retrain/release, push authorization, live activation, key
  rotation) remain listed there and in the operator register.
- `docs/architecture.md`: quarantine lifecycle and scheduled-loop ticks
  added to the continuous-learning section.
- `docs/runbook.md`: already updated in S2 (3.2), S5 (22.2), S6/S7 (26);
  verified no remaining unwired/BLOCKED wording for these features.
- `README.md` and `CLAUDE.md`: test counts updated from real gate output
  to 2838 passed, 5 skipped, 20 deselected, 0 xfailed.
- `docs/implementation-log.md`: R2 entry corrected in place (registry-only
  verification, legacy bypass until S1) and S0-S9 run entries appended.
- Docs-only step (no code changed since the S7 full gate): doc-style
  tests pass; golden hashes unchanged.

## S10 final gates

Host gates (`.venv` interpreter) at HEAD `605362a` plus the S10 test fix
below:

- Default gate: 2838 passed, 5 skipped, 20 deselected, 0 xfailed.
- Coverage gate (`--cov=domain --cov-fail-under=90`): 2838 passed,
  domain coverage 94.28% (2082 statements, 119 missed).
- Slow determinism suite: 20 passed, twice (identical results).
- `ruff check .` clean; `ruff format --check .` clean (428 files);
  `mypy domain` clean (19 files); `git diff --check` clean.
- Architecture + presentation tests: 21 passed
  (`test_architecture`, presentation contract/emoji/snapshots).
- Golden comparison: all three SHA-256 hashes identical to S0
  (`backtest_baseline` d17e604f..., `signals_baseline` 5fb62233...,
  `backtest_cost_v2_baseline` a533b2ad...).
- Runtime inventory versus the S0 backup manifest: `runs/` (455 files),
  `artifacts/` (596 files) and `models/` (138 files) byte-identical —
  no added, deleted or modified files. The only dirty tracked file
  remains the pre-existing `learning-review-2026-10-29.md` timestamp,
  never staged.

Linux container gate (Podman 5.8.10, `podman build --format docker`):

- Built `localhost/yujtrade:s10` from the repo Dockerfile at current
  HEAD, plus a derived test layer (git from apt; dev pins
  pytest 9.1.1, pytest-asyncio 1.4.0, pytest-cov 7.0.0, ruff 0.13.1,
  mypy 1.18.2) outside the repo. The repo `.git` was bind-mounted
  read-only with `safe.directory` configured, mirroring the L1 run.
- First container run exposed one failure: the S3 guard probe test
  assumed `models/` exists, but `.dockerignore` excludes it from the
  image. The test now creates the directory first (no-op on the host);
  host targeted re-run passes (3 passed) and the rebuilt container
  gate is fully green: default+coverage 2838 passed at 94.28%, slow
  20 passed, ruff check/format clean, `mypy domain` clean, golden
  hashes identical, `scripts/docker_healthcheck.py` reports healthy.

Release follows this record: `chore: release v4.4.0` (CHANGELOG entry
only; `app_version` stays `6.0.5`) with annotated tag `v4.4.0`. No push
was performed in this run; pushing commits and tag remains an owner
action (see S4).

## Premise verification notes (recorded before editing)

- S1 premise confirmed in `modeling/model_manager.py:get_model`: when
  `artifacts.current_dir()` returns `None` (quarantined, unreadable quarantine
  file, or no pointer), the legacy `models/<type>` directory is used and
  `model.load()` runs after `verify_current()` returns `None` without raising.
- S2 premise confirmed: `ArtifactRegistry.promote_version` has no quarantine
  check; `create_version(update_current=True)` writes the pointer
  unconditionally; `ModelManager.train_model(promote=True)` caches the model
  as active.
- S3 premise confirmed: `tests/conftest.py` redirects `ArtifactRegistry`
  defaults and `runs/`/`artifacts/` config strings, and the runtime write
  guard snapshots only `runs/` and `artifacts/`; `ModelManager`'s
  `model_path="models"` default is not redirected.
- S5 premise confirmed: `scripts/run_trial_study.py:_default_objective_factory`
  returns `None`.
- S6/S7 premise confirmed: `evaluate_source_health_alerts` and
  `build_weekly_report_text` exist with default-off config keys but no caller
  in `main.py`; the scheduled loop (`_scheduled_analysis_loop`) is the
  existing loop to wire into.
- Other loaders checked for the S1 bypass (see S1 row): `run_holdout`
  (`_assert_no_ml_leakage` + `ModelManager` with ML), regime
  (`strategy/regime_model.py`), meta-label (`trading/meta_label_service.py`),
  warm start (`train_model(warm_start=True)` via `get_model`), and the
  `ModelManager` in-memory cache.
