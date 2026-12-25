# Operator pending

Everything in this file is blocked on the operator machine. The agent delivered
code, offline tests and the commands; none of these items were executed during
the automated run because they need venue network access, a real key or an
operator decision.

Status key: `blocked_by_operator`.

## 1. Probe (read-only, no keys)

- Command: `python scripts/probe_exchanges.py`
- Writes: `runs/exchange_probe.json`
- Then: copy the result into `docs/exchange_probe_results.md`
- Why blocked: the agent has no venue network access.

## 2. Key attestation

- Action: fill `exchange_attested_keys` in `config.json` with the venues whose
  keys were confirmed to carry no withdrawal right.
- Why blocked: attestation is a human statement about a key the agent never
  sees.

## 3. Requirements lock refresh

- Action: run the `lock-refresh` workflow on the operator machine.
- Why blocked: `requirements.lock` must not be edited by hand; only the
  workflow regenerates it.
- Note: `requirements.txt` is already pinned to `ccxt==4.5.90`; the lock still
  needs the refresh.

## 4. Sandbox tests

- Command: `YUJTRADE_SANDBOX_TESTS=1 python -m pytest -m sandbox -q`
- Requirements: sandbox keys in `.env`, encrypted with
  `python scripts/encrypt_keys.py`.
- After the run: revoke the sandbox keys at the venue.
- Why blocked: needs a real sandbox key and network access.

## 5. Shadow soak (14 days)

- Command: `python scripts/exchange_shadow_report.py` at the end of the period.
- Exit criteria: `docs/adr/ADR-0011-exchange-connectivity.md` section 9.
- Why blocked: a calendar period on the operator machine.

## 6. Live activation

Seven conditions, all set by the operator in `config.json`:

1. `execution_dry_run` = false
2. `exchange_sandbox` = false
3. `exchange_live_enabled` = true
4. `exchange_live_review_id` = `ADR-0011`
5. the venue is in `exchange_attested_keys`
6. the permission check passes, or the venue has no permission endpoint and the
   attestation covers it
7. the venue scope matches `exchange_access_profile`

Plus the runtime confirmation: `/exchange_execute <venue> <signal_id>` returns a
one-time code, and the same command repeated with that code within 60 seconds
places the order. The code is consumed only after the risk checks pass.

- Why blocked: this is the operator's explicit, manual activation. The agent
  writes no live value anywhere.

## 7. Phase 12 Ourbit

- Step 1 (documentation discovery) was not completed: official Ourbit API
  documentation was not located, so the endpoint inventory in
  `docs/exchange_ourbit_api.md` is a template, not a specification.
- Blocked steps: endpoint inventory, gateway, signature test vector, registry
  promotion, all `blocked_by_operator`.
- LBank and the `iran` profile are delivered and tested offline; they do not
  depend on Ourbit.

## 8. LBank permission rule

- Action: read the official LBank documentation for
  `supplement/api_Restrictions` and write the response rule into `ADR-0011`.
- Until then: `verify_key_permissions` returns
  `(False, "lbank_rule_not_defined")` and LBank never reaches live.

## 9. Coinbase and Bullish secret encoding

- Action: inspect a real key. If it is a single line, change
  `secret_encoding` from `base64` to `plain` in the registry and update
  `ADR-0011`.
- Why blocked: the agent never sees a key.

## 10. Continuous learning enablement (2026-10-29)

- Status: `blocked_by_operator`.
- Action: run `python scripts/train_models.py` on the operator machine (it
  needs market data), then run
  `python scripts/review_learning_artifacts.py`. It writes
  `runs/learning-review-latest.md` and exits `0` only when every
  current artifact verifies and at least one exists.
- Then: enable learning locally by setting `model_learning.enabled` to
  `true` in the untracked `config.json` (keep every other `model_learning`
  key; never write a secret). `config.json` is gitignored and is never
  committed.
- Why blocked: this machine has no `artifacts/` tree, so the review exits
  `1` and the committed default stays `false` (decision G4).
- Evidence: `{"exit_code": 1, "artifacts": 0}` from
  `python scripts/review_learning_artifacts.py`.

## 11. Exchange remediation v4 open items (2026-11-02)

Status: `blocked_by_operator`. None of these were implemented in the v4 run.

- I-03 balance and fee reconciliation: define the comparison baseline (starting
  balance or a change report) then wire it. Not implemented.
- I-04 client order id support: verify each venue's official documentation for
  the length and format of the client order id before setting
  `client_id_supported=True` for any venue.
- I-05 LBank permission rule: still undefined (see section 8).
- I-06 Ourbit: still needs official API documentation (see section 7).
- I-07 sandbox expectations: run `python scripts/probe_exchanges.py` on the
  operator machine and record results in `docs/exchange_probe_results.md`.
- L-05 sizing reference price: **decided 2026-12-09** (ADR-0015 D-a):
  valuation uses the last closed candle and current marks; the order still
  uses the signal entry. No operator action left on this item.
- L-06 older signals via `/exchange_execute`: decide whether sending a signal id
  that is not in a fresh analysis should be allowed.
- Operator tasks unchanged from sections 1-10: probe, key attestation,
  lock-refresh, a real sandbox run, the 14-day soak, written acceptance of
  ADR-0011 and ADR-0012 and the terms-of-use statement, and live activation with
  a human review.

## 12. Portfolio risk shadow soak (Q-01, 2026-12-09)

- Status: `blocked_by_operator` (a calendar period on the operator machine).
- Action: set `portfolio_risk_mode` to `shadow` in `config.json` and run at
  least 14 daily cycles.
- Evidence collection (changed 2026-12-09, ADR-0015 D-d): in `shadow` mode
  `_select_candidates` sizes every selected candidate once per cycle, so
  the `portfolio_risk_shadow` log lines are complete without any manual
  `/exchange_execute` run. Review them against the exit criteria in
  `docs/runbook.md` section 19.3 before setting `enforce`.

## 13. Indicator-history file deleted by the determinism test (2026-12-11, third pass S1, priority high)

Status: `blocked_by_operator` (recovery from the owner's own backup).
The file configured by the `indicator_history_path` key in `config.json`
was deleted on disk by the golden determinism test during the second
remediation pass: that pass extended the test's reset step to unlink the
configured path so the baselines would reproduce, and every later
determinism run recreated the file fresh during signal generation. The
data in the file before that pass is gone from this workspace; runtime
data is never committed, so git holds no backup.

Owner action: if that indicator history matters, restore it from your own
backup (disk image, sync folder or a backup copy) and place it back at
the configured path. Do not reconstruct it from estimates. The
determinism test no longer deletes or writes that path (see
`docs/runbook.md` section 20); it runs its warehouse under `tmp_path`
only, verified by two consecutive slow runs with unchanged configured
file metadata.

## 14. Credential-bearing working reports (2026-12-11, third pass S3, priority high)

Status: `blocked_by_operator`. The prescribed keyword scan matched at
`PROFILE_IMPLEMENTATION_REPORT.md:49,69,80,83,98,129,138,139,160` and
`i18n_dump.txt:85,121,154,155` (line numbers only; matched values were
never printed by the agent). Both files are untracked and are now named
in `.gitignore`, so `git status` no longer lists them.

Owner action: review those lines, rotate any real key they name, then
delete both files after keeping your own backup. The agent does not
delete or edit them. The only `PRIVATE KEY` header in HEAD is the dummy
PEM fixture in `tests/unit/trading/test_exchange_credentials.py`.

## 15. Q-05 per-symbol fallback decision (2026-12-11, third pass S5)

Status: `blocked_by_operator` (owner decision). Today a symbol absent
from the built portfolio view is refused in `enforce` with
`portfolio:symbol_outside_universe`. A fallback that sizes it through
`RiskManager` alone (for example as its own cluster with its own
volatility) needs an owner-approved risk threshold: which symbols
qualify, the volatility source, and the maximum size multiplier. No
threshold is hardcoded in code; provide the decision and it becomes a
separate proposal.

## 16. Intrabar feed approval and roadmap section 8 spec (2026-12-11, third pass S13)

Status: `blocked_by_operator` (proposal awaiting approval). The OpenSpec
proposal `openspec/changes/add-intrabar-outcome-feed/` (proposal,
design, tasks, delta spec) is ready for review; no runtime code was
written. The `openspec` CLI is not installed in this environment, so
`openspec validate` could not be run; validate it on a machine with the
CLI before approval.

Owner actions:

- Choose the intrabar data source (poll provider ticker, websocket
  stream, or ccxt venue ticker), the freshness bound, and whether an
  intrabar touch resolves the ledger early or only notifies earlier
  (questions in the proposal's `design.md`).
- Supply the roadmap section 8 specification: it is not present
  anywhere in this repository (only references to it exist), so it
  cannot be proposed until you provide the text.

## 17. Exchange verification backlog (2026-12-11, third pass S14)

Status: `blocked_by_operator` / owner decisions, per item below. No
live flag was changed and no venue was contacted by the agent.

### Ourbit (blocked: official API documentation missing)

`trading/exchanges/factory.py` raises `OurbitNotReady` and the registry
spec is `STATUS_PENDING_DOCS` with `ccxt_id=None`. To unblock, supply:
official REST base URL(s); authentication scheme (headers, signature
algorithm, key format); order place/cancel/fetch endpoints and their
parameter names; client-order-id support and limits; sandbox/testnet
availability; rate limits; and symbol format. Until then every Ourbit
step (endpoint inventory, gateway, signature test vector, promotion)
stays blocked, as already recorded in section 7 above.

### LBank permission rule (blocked: rule undefined)

Exact question for the owner (or legal/venue documentation): for
`supplement/api_Restrictions`, what exact response fields distinguish a
key that may and may not withdraw, is there a sandbox equivalent, and
should `(False, "lbank_rule_not_defined")` remain the behavior until
that rule is written into ADR-0011? LBank has no ccxt testnet URL in
the pinned ccxt (`sandbox_expected=False`).

### Sandbox expectations (verified against pinned ccxt 4.5.90)

Probed offline against the installed ccxt classes (evidence
`S14-before.txt`): `urls['test']` present → `sandbox_expected=True` for
`cryptocom`, `gate`, `gemini`, `bingx` (plus previously verified
`binance`, `okx`, `bybit`, `phemex`, `bullish`, `deribit`); no test URL
→ `False` for `coinbase`, `bitstamp`, `bitget`, `bitfinex`, `mexc`,
`htx`, `whitebit`, `bitvavo` (plus `kraken`, `kucoin`, `lbank`).
`ourbit` stays `None` (no ccxt class). Note `set_sandbox_mode` exists
on the ccxt base class for every venue, so method presence alone was
not treated as evidence.

### Secret encoding for coinbase and bullish (confirmed with ccxt, not live)

Test vectors against the installed ccxt: for a fixed secret, the
signature produced through this codebase's base64 decode
(`trading/exchanges/credentials.py:_decode`) equals the ccxt signature
for the raw secret — bullish `BX-SIGNATURE` identical, coinbase legacy
`CB-ACCESS-SIGN` identical (`5f3b6045…`). Status: confirmed with ccxt
4.5.90 offline; not verified against a live endpoint. No code change.

### client_id_supported (owner decision)

Every venue currently defaults to `client_id_supported=False`
(`client_id_max_len=32`, except `gate` at 28). Per-venue official
confirmation of client order id support is required before flipping
any of them; the reconciliation lookup by client id stays disabled
until then.

### I-03 balance/fee reconciliation (proposal ready)

See `docs/exchange-reconciliation-proposal.md` for the proposed
baseline (venue-reported balance and fees, never invented fills) and
the four open questions it needs answered.

## 18. ADR acceptance checklists (2026-12-11, third pass S15)

Status of ADR-0011 to ADR-0014 is `proposed` and unchanged by this pass.
Each ADR becomes `accepted` only after the operator's explicit written
confirmation in the conversation (wording already inside ADR-0011 and
ADR-0012). Use this checklist per ADR: criteria, evidence, related
tests, approver (the operator).

### ADR-0011 — Exchange connectivity for spot limit orders

- Criteria: ccxt pinned exactly; every ambiguous venue answer leaves
  the order unresolved (never fabricated success/fill/fee); sandbox
  and paper remain the default state; live requires the full gate
  chain in section 6 above.
- Evidence needed: venue probe results (`docs/exchange_probe_results.md`
  from `scripts/probe_exchanges.py`), sandbox run with revoked keys,
  written acceptance of the terms-of-use statement.
- Related tests: `tests/unit/trading/test_exchange_e2e.py`,
  `test_exchange_execution_service.py`,
  `test_exchange_adapter_fail_closed.py`,
  `test_exchange_credentials.py`, `test_exchange_registry.py`,
  `test_exchange_sandbox_network.py`.
- Approver: operator, in writing.

### ADR-0012 — Exchange access profiles

- Criteria: profile scopes (`general` vs `iran` access) enforced at
  every entry point; no profile command can widen scope or touch
  operator-only keys; attestation removal on key save/delete holds.
- Evidence needed: the operator's chosen default profile statement and
  the venue scope list sign-off.
- Related tests: `tests/unit/trading/test_exchange_policy.py`,
  `test_exchange_iran_profile.py`, `test_exchange_governance.py`,
  `tests/unit/app/test_profile_apply.py`
  (`test_operator_only_key_cannot_be_saved`).
- Approver: operator, in writing.

### ADR-0013 — User profile (Telegram-managed settings and keys)

- Criteria: empty profile reproduces previous behavior exactly; secrets
  only in the encrypted profile store (never config/logs/chat);
  operator-only keys stay out of the menu; generator gate fallbacks
  keep pre-profile defaults where ADR-0013 section 7 requires them.
- Evidence needed: a manual Telegram walkthrough on the operator
  machine (set a risk value through confirm-before-apply, set and
  delete a venue key, confirm no secret reaches the log).
- Related tests: `tests/unit/app/test_profile_telegram.py`,
  `test_profile_apply.py`, `tests/unit/config/test_profile_keys.py`,
  `test_profile_schema.py`, `tests/unit/app/test_command_guards.py`.
- Approver: operator, in writing, after the manual walkthrough.

### ADR-0014 — Correlation-aware portfolio risk

- Criteria: `off` remains byte-identical; `shadow` logs without
  changing sizes; `enforce` only refuses/shrinks; shadow exit criteria
  from the ADR Rollout section (view unavailable <2% of cycles,
  rejection rate 5–40%, no single check >80% of rejections, no
  non-finite output) over at least 14 daily cycles.
- Evidence needed: 14 days of `portfolio_risk_shadow` records (now
  collected automatically each cycle since ADR-0015) plus the new
  `yujtrade_portfolio_*` counters with `metrics_enabled=true`.
- Related tests: `tests/unit/domain/test_portfolio_risk.py`,
  `tests/unit/services/test_sizing_parity.py`,
  `test_size_signal_async.py`, `test_portfolio_risk_cache.py`
  (under `tests/unit/trading/`), `test_portfolio_ranking_valuation.py`.
- Approver: operator, in writing, after reviewing the shadow evidence.

## 19. Capability-completion decisions (2026-12-12)

Status: `blocked_by_operator` / owner decisions created by this brief.
No code or configuration in the repository makes these decisions for
you; every item below defaults to the conservative current behavior.

- **A4 thresholds**: confirm `validation_gate_max_pbo=0.5` and
  `validation_gate_min_dsr=0.95` before ever accepting
  `validation_gate_mode=enforce`. Update (integration run v2 S5):
  `scripts/train_models.py` now passes the mode and thresholds with
  `validation_stats=None` into `evaluate_promotion`, so shadow is
  evaluated for training promotion (no effect on live signals) and
  `enforce` is refused before setup; no producer supplies real study
  statistics yet. Enforce additionally needs a reviewed shadow
  period and your written confirmation (ADR-0018).
- **Enabling event extraction**: set both `event_extraction_enabled`
  and `llm_enabled` (plus `ANTHROPIC_API_KEY`) only with the hourly/
  daily budgets reviewed; the loop then records `event_extraction`
  job runs hourly by default.
- **Retraining (regime)**: artifacts without
  `observation_mean`/`observation_deviation` are unusable in
  hmm/hmm_shadow until retrained with `scripts/train_regime.py`
  (needs market data on the operator machine).
- **Retraining (meta-label)**: artifacts without
  `store_feature_set_hash` are unusable until retrained with
  `scripts/train_meta_label.py`; training now uses only the largest
  single-hash group per symbol/timeframe.
- **Shadow soaks per new mode**: meta-label shadow (probability vs
  outcome review), regime `hmm_shadow` (state/multiplier comparison
  vs heuristic), and the existing portfolio-risk 14-day soak (section
  12) before any `enforce`.
- **Intrabar feed (§5.1)**: approve or reject
  `openspec/changes/add-intrabar-outcome-feed/` including the data
  source choice; supply the missing roadmap section 8 specification.
  `NullIntrabarPriceFeed` stays unchanged until then.

## 20. Integration run v2 register sync (2026-12-14)

Status: `blocked_by_operator` / owner decisions. Evidence for every
item below is in `docs/remediation/integration-run-2026-12-14.md`
(run file) plus the evidence files it names. No decision below was
changed by the agent.

- **OD-F9**: rejected 2026-12-15; paper position close from the bot
  is not to be implemented. Evidence: standard-decisions run file R9.
- **D6-LANG (accepted as implemented)**: reply language follows the
  profile language (`profile_language` + `app/bot_i18n.py`, bilingual
  `en`/`fa`), as documented in `docs/presentation-style.md`.
  Evidence: v3 C2 commit; standard-decisions run file R9.
- **OD-INC1-B (RESOLVED 2026-12-15, standard-decisions R2)**: per
  the approved rule, 27 pointers were restored to verified
  pre-window versions (15 kept unchanged, 12 rewritten) and 13 keys
  were quarantined in `runs/quarantine.json` (treated as missing by
  the registry; release only via `scripts/release_quarantine.py`
  after retraining a verified version — see runbook section 3.2; do
  not hand-edit the file). No version
  directory was deleted. Full 40-row decision table: standard-
  decisions run file R2 section; evidence `R2-decisions.json`.
  Correction (2026-12-23, remediation run S1): the R2 "40/40 verified"
  check covered `ArtifactRegistry` pointers only. `ModelManager` could
  still load legacy `models/` files for quarantined keys through its
  fallback until S1 blocked it; after S1 all 13 keys resolve
  `is_trained=False` despite a legacy model and scaler file being
  present for every key.
  The bot picks this up at its next restart — restart when ready
  (the agent does not restart it).
  Update (2026-12-25, operational validation Phase 3): 12 of the 13
  quarantined keys were released one by one via
  `scripts/release_quarantine.py` after metadata, `files_sha256`, and
  promotion-guard checks (plus an isolated rehearsal) and bot load
  verification: `xgboost:ASTR/USDT:1w`, `xgboost:BNB/USDT:1w`,
  `xgboost:DOT/USDT:1w`, `xgboost:ETH/USDT:1d`, `xgboost:ETH/USDT:1w`,
  `xgboost:LINK/USDT:1d`, `xgboost:LINK/USDT:1w`, `xgboost:LTC/USDT:1d`,
  `xgboost:LTC/USDT:1w`, `xgboost:SOL/USDT:1w`, `xgboost:SUI/USDT:1d`,
  `xgboost:XRP/USDT:1w`. Only `xgboost:BTC/USDT:1d` remains in
  `runs/quarantine.json` (sha256
  `b17213a77d79ea7694dc582db18ae0cb3666e0179920ba7bd8224ca42248ef57`):
  candidate `20261225T013216383809Z` failed the promotion guard with
  `rmse_degraded` (RMSE `2775.08` to `3595.33`, +29.5% against the
  `1.25` max ratio). Owner decision on 2026-12-25: keep
  `xgboost:BTC/USDT:1d` quarantined, no training. It resolves
  `is_trained=False` and legacy `models/` files were not deleted.
- **Salt fail-closed review (S3/S3F)**: confirm the ADR-0016
  addendum choice — refuse startup (exit 2, before stack creation)
  when encrypted material exists but the salt is missing — or direct
  a different recovery. Evidence: ADR-0016 addendum (status line
  unchanged), run file S3/S3F rows.
- **Trial producer entrypoint (RESOLVED 2026-12-23, remediation S5)**:
  `scripts/run_trial_study.py` now builds its default objective from
  the existing `HyperparameterOptimizer` over local stored candles in
  a temporary artifact root (exit 2, writing nothing, on insufficient
  data). The only remaining owner decision is whether and when to run
  it against the real registry and candle store; remediation tests
  used `tmp_path` only. Evidence: remediation run file S5 section.
- **OHLCV warm-order residual (S10 BLOCKED)**: decide whether a
  separate proposal should slice cached frames to the requested
  limit and/or serve larger requests from a smaller warm entry.
  The unified key and deduplicating store already landed; no code
  changed. Evidence: run file S10 note.
- **Deferred proposals (S12C BLOCKED)**: approve or reject
  `add-run-level-fetch-memo`, `add-feature-store-training-reuse`,
  and `add-paper-cost-model-fills` once scaffolded on a host with
  the openspec CLI; the existing intrabar proposal in section 16
  likewise still needs `openspec validate --strict` there.
  Evidence: run file S12 rows; open_issues items 6, 8, 14.
- **Golden manifest drift (S13 verdict)**: the
  `tests/golden/golden.sha256` signals entry does not match the
  committed file hash and has no cost-v2 entry. Decision needed:
  accept the computed hashes as truth and regenerate the manifest
  in a reviewed owner commit, or investigate the drift first. The
  agent edited neither file. Evidence: run file S13 verdict.
- **G-24 (by design)**: halt does not cancel open orders; confirm
  this stays acceptable or direct a proposal. (G-25 LBank and G-26
  Ourbit substance is tracked in sections 8 and 7 above; G-13 secret
  encoding in section 9.) Evidence: `docs/open_issues.md`
  exchange-remediation register.
- **P-01 (known gap)**: attestation is the only guard for most
  venues without a permission endpoint; accept the gap or direct
  venue-endpoint work. Evidence: `docs/open_issues.md` P-01 item.
- **OD-POL-TEST (implemented)**: hermetic test isolation and the
  runtime write guard are in effect (standard-decisions P1/P2),
  extended by remediation S3 (2026-12-23) to also redirect
  `ModelManager`/model-class/config `model_path` defaults to `tmp_path`
  and to guard `models/` writes per test; keep the guard active in
  future test runs. Evidence:
  standard-decisions run file P1/P2 rows; remediation run file S3
  section.
- **OD-RT-STORES (resolved 2026-12-15)**: signature-matched test
  rows removed (indicator_history: 2 rows; profile_history: none).
  Evidence: standard-decisions run file R1.
- **OD-RT-STORES-REPLACED**: no rows were replaced by test writes
  (0 rows), so nothing is owed here. Revisit only if a future
  incident shows replacements. Evidence: `R1-replaced.csv`
  (header only) in the standard-decisions evidence.
- **OD-FOREIGN (resolved 2026-12-15)**: the learning-review rewrite
  is accepted; default output moved to `runs/learning-review-latest.md`.
  The tracked historical document is left as is. Evidence:
  standard-decisions run file R4.
- **OD-S6 (RESOLVED 2026-12-23, remediation S5)**: trial-study CLI now
  has a real default objective (stored candles only, temporary
  artifact root, purged walk-forward score; exits 2 without writing
  on insufficient data) in addition to the injectable factory. Owner
  decision remains only whether to run it against the real registry.
  Evidence: remediation run file S5 section; standard-decisions run
  file R5 (historical, default was empty then).
- **OD-S10 (resolved 2026-12-15)**: cached/stored OHLCV returns are
  sliced to the requested limit; no caller depended on longer
  frames. Evidence: standard-decisions run file R6.
- **OD-S13 (resolved 2026-12-15)**: golden manifest signals line
  synced to the current file hash per the declared-change rule; no
  golden JSON changed. Evidence: standard-decisions run file R7.
- **OD-VAL-WAIVER (RESOLVED 2026-12-23, remediation S8)**: every
  active proposal was validated with `openspec validate --strict`
  (openspec 2.4.2 via the npx cache; no global install) — all 10
  changes valid — and the waiver lines were removed from the eight
  telegram `tasks.md` files. The 2026-12-31 deadline is met early.
  Evidence: remediation run file S8 section.
- **OD-SCHED-C8C9 (RESOLVED 2026-12-23, remediation S6/S7)**: source
  health alerts and the weekly report are now wired into the
  existing scheduled analysis loop (no new scheduler), still default
  off behind `source_health_alerts_enabled=false` and
  `weekly_report_enabled=false`, honouring profile overrides, quiet
  hours, the per-source minimum interval, and once-per-ISO-week
  persistence under `runs/`. Enabling either is an owner config
  decision. Evidence: remediation run file S6/S7 sections; earlier
  decision (stay unwired) in v3 run file C8/C9 rows and
  standard-decisions run file R9 is superseded by this run's brief.
  Follow-up (2026-12-25): `MarketDataProvider` now instantiates
  `SourceHealthMonitor` and records real fetch outcomes, so `/health`
  (`Sources: X/Y healthy (U untested)`) and `maybe_send_source_health_alerts`
  read a populated monitor instead of `Sources: n/a`; sources never probed
  report `untested` rather than healthy; alert defaults stay off.
- **OD-INC1-C (CLOSED 2026-12-23, remediation S9; evidence:
  standard-decisions R3)**: `runs/ohlcv.db` changed in the incident
  window (mtime 2026-12-14T07:40:12+03:30, integration run v2 INC-1).
  R3 checked the store offline: 10 rows have candle timestamps
  inside the INC-1 window and 48,177 rows exist in total; nulls,
  body-range, positivity, volume, duplicate-PK and grid-alignment
  checks all pass (0 failing in both scopes). Per decision D4 every
  row is kept; no row was removed and the H0 backup copy is
  unchanged. The keep-or-revert owner decision is therefore closed:
  the cache rows stay. Evidence: standard-decisions run file R3
  section; integration v2 run file INC-1 section.
- **OD-PUSH-REC (CORRECTED 2026-12-23, remediation S4/S9)**: the
  earlier statement (`f3a7f9f` local only, `origin/main` at
  `97b56b7`) is superseded by the reflog. `origin/main` advanced by
  push to `2612f3d` (2026-12-15 03:52 +0330), then to `0f6cf69`
  (2026-12-15 09:20) and `2374ccf` (2026-12-15 11:19) during the
  standard-decisions run window — which recorded that no push was
  attempted — then to `d48bddc` (2026-12-22 05:58) and `abccb4b`
  (2026-12-22 06:00). At remediation S0, `HEAD` equalled `origin/main`
  at `abccb4b`, so no commit from those runs awaits a push. Who or
  what pushed the 2026-12-15 `0f6cf69`/`2374ccf` updates is
  **undetermined** from local evidence (no custom hooks, no
  `core.hooksPath`, no push alias/config; reflog entries carry no
  actor). Remediation-run commits after `abccb4b` (S0 onward, including
  the `v4.4.0` release commit and tag) are local only until the owner
  authorizes a push. Evidence: remediation run file S4 section;
  integration v2 run file S15 push verification (historical).
- **OD-F7**: decided 2026-12-15 — keep the aggregate `/portfolio`
  view as is. `/portfolio` shows the open position count with
  equity/cash/exposure (aggregate snapshot, not per-position lines);
  no new command is created. Evidence: run file v3 C10 note;
  standard-decisions run file R9.
- **OD-REDIS-CONN (OPEN 2026-12-25 — configuration/provider, owner action)**:
  diagnosis of repeated `Connection closed by server` and Redis
  initialization timeouts. Client code (`utils/resource_manager.py`)
  is sound: `build_redis_url()` selects `rediss` only when `REDIS_SSL`
  is true (or `REDIS_URL` already uses `rediss://`), `get_redis_client()`
  sets `ssl_cert_reqs=None` for `rediss://`, and failure falls back to
  running without cache. Current `.env` (not edited by agent) has
  `REDIS_HOST`, `REDIS_PORT`, `REDIS_USERNAME`, `REDIS_SSL` and
  `REDIS_TOKEN` with `REDIS_SSL=False` and plain `redis://` scheme
  (`REDIS_URL` override empty). Read-only probes without AUTH or writes:
  plain TCP connect succeeds but RESP `PING` times out with no reply,
  an HTTP GET is closed with zero bytes, and TLS ClientHello fails with
  `UNEXPECTED_EOF_WHILE_READING` / handshake timeout. This points to
  external configuration/provider reachability (wrong TCP/TLS port or
  mode, paused/disabled provider instance, or provider firewall/IP
  allowlist dropping the host), not a code defect.
  Owner action: (1) confirm in the provider console that the instance
  is running and which port is plain Redis TCP vs TLS Redis TCP; (2)
  allowlist this machine's current public egress IP in the provider
  access list if restricted; (3) update `.env` yourself — `REDIS_SSL=true`
  if the port requires TLS (or `REDIS_URL` starting with `rediss://`),
  otherwise correct plain TCP `REDIS_HOST`/`REDIS_PORT` with
  `REDIS_SSL=false`; (4) restart the bot and confirm `Connected to Redis
  successfully` in logs (never paste URLs, hostnames or credentials into
  reports). Bot keeps working without cache until then.
