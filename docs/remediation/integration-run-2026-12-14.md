# Integration and completion run v2 2026-12-14

Executed on `main` only, unattended, per the v2 brief. This brief
supersedes the earlier 2026-12-14 integration run brief. Where the
repository disagrees with the brief, the repository wins and the
discrepancy is recorded here.

Start HEAD (S0): `f6dd9af92dc4e4016c85482ccff376e5432ef80a`
(note: this is the S0 record itself, not a step SHA; step SHAs are
kept out of this file until S15 per section 3.3h).

Branch baseline (`git branch --list` at S0, must not change):

```
  baseline/pre-agent
* main
```

Foreign change (not made by this run, never staged/edited/reverted):
`docs/remediation/learning-review-2026-10-29.md`, `git diff --stat`
at S0: 1 file changed, 1 insertion(+), 1 deletion(-) (generated-at
timestamp only). Confirmed unchanged in S15.

Owner-authorized push (recorded at C0): during S5 the owner
instructed "push the repository"; `main` was fast-forwarded to
`origin/main` (`a397c34..22a2d5d`, 19 commits, verified at C0 with
`git ls-remote --heads origin main` equal to local HEAD). This one
owner-authorized action overrides rules 1.14 and 1.16 of the v2
brief for that push only; the no-push rules otherwise stood and
stand. The pushed range contains no foreign-file change and no
secret-like path (checked with `git diff --stat
a397c34..22a2d5d` at C0; 33 files, presentation + v2 S0-S4).

Presence check at S0 (P9): requirements.lock PRESENT,
openspec/ PRESENT, openspec/AGENTS.md PRESENT,
tests/golden/golden.sha256 PRESENT, artifacts/ PRESENT,
config.json PRESENT (presence only; never read), Main/ PRESENT
(never read/searched/linted/tested).

Environment: the existing repository `.venv` interpreter was used
(Python 3.13.17, pytest 9.1.1, ruff 0.13.1, mypy 1.18.2) instead of
a new out-of-tree venv installing `requirements.lock` with hashes —
the lock targets the Linux image and its Windows install is already
recorded as failing in this repository history (see open_issues
R-09). Evidence outputs live outside the repository under
`C:\Users\iammr\AppData\Local\Temp\opencode\yuj-evidence\`
(the Windows equivalent of `/tmp/yuj-evidence/`).

Golden baseline S0 (`S0-golden.sha256` in evidence):

```
d17e604f011a94909796c907321eafb9bd2558e07b50f3d3e5d4e1b4a9c6a512  tests/golden/backtest_baseline.json
a533b2ad45ccb28c52d051a1c982d303c996eb16c150a081c05dfa57c8c09011  tests/golden/backtest_cost_v2_baseline.json
5fb62233d3134f7d50d6b1740527f7fd5d3f849dc49d66fffabc92aeba613e19  tests/golden/signals_baseline.json
```

Baseline gates at S0: GATE-TEST 2674 passed, 5 skipped,
20 deselected, 0 xfailed; GATE-COV domain 94.16% (2038 statements,
119 missed); GATE-LINT clean; GATE-TYPES clean (18 files);
GATE-SLOW 20 passed twice (first run at this same HEAD immediately
before this brief arrived, 664.86s; second run 675.04s);
GATE-GOLDEN no diff. GATE-TEST/GATE-COV were run as one combined
invocation with identical counts.

## Handover verification (C0, continuation brief)

Checked at C0 against the handover state (0.4-0.6): HEAD
`22a2d5db61e0c64f5e19f47552cccd724caddb3d` equals `origin/main`;
branches are exactly `baseline/pre-agent` and `main`; the foreign
file is the only pre-existing modification besides the uncommitted
S5 work (saved to evidence before any change: `S5-wip.patch` plus a
copy of the untracked S5 test file). Differences found:

- 0.4 wording CORRECTED: "S0 baseline at f6dd9af" is the start HEAD
  recorded at S0; the v2 S0 commit itself is in `git log` (filled
  into the SHA column only at S15). S1-S4 commit subjects and order
  match `git log --oneline` exactly.
- 0.5 CONFIRMED at C0 start: S0-S4 rows still read "pending commit"
  in this file; C0 corrects them to COMMITTED above.
- 0.6 CONFIRMED: recomputed golden hashes equal the values in 0.6.

## INC-1 audit (2026-12-14, audit only — no test runs)

The S5 fail-before run in the previous brief executed real training
for about 2 hours 42 minutes (9753.28s, 6 failed / 9 passed): the
unknown/enforce `_run` tests reached `train_all_models()` for every
symbol/timeframe because no pre-check existed yet. Per rule 1.9 of
the continuation brief that evidence is invalid — it caused real
side effects — and S5 re-records failing-first evidence only with
the S5-A guard in place (see S5-A/S5-B below).

- Containment (I1): no Python training, S5 test, or pytest process
  was running at audit time (only unrelated MCP tool processes);
  nothing was terminated.
- Window (I2): start `2026-12-14T04:58:09+03:30` (first training log
  line in the captured fail-before output); end
  `2026-12-14T10:08:50+03:30` (latest write under `artifacts/`,
  `runs/`, or `logs/` at inventory time). Recorded correction: the
  literal "files named S5* in evidence" formula does not describe
  this host's evidence naming (`v2-S5-before.txt` was created when
  the run finished; `S5-wip*` are the C0 copies made afterward), so
  the first-training-log timestamp is used instead.
- Inventory (I3): 1030 files hashed under `artifacts/`, `runs/`,
  `logs/` (`INC1-inventory.txt` in evidence; 347 inside the window).
  `runs/profile_keys.enc.json` was not read or hashed (protected);
  `runs/ohlcv.db` changed inside the window (mtime
  `2026-12-14T07:40:12+03:30`; OD-INC1-C in completion run v3:
  owner decides keep or revert the cache rows written during the
  unintended run — recorded in `docs/operator_pending.md` section
  20). No training report file was written
  inside the window (both `_run` calls used `report=None`).
- Pointer state (I4): pointer files are
  `artifacts/<symbol>/<tf>/<model_type>/current.json`
  (`modeling/artifacts.py:82-84,192-198`), read as plain JSON only.
  40 pointers total; 25 changed inside the window, all `xgboost`
  (LSTM training failed on a `feature_frame` argument before any
  promotion). New values and times are listed in
  `INC1-pointers.txt` in evidence.
- Classification (I5): **POINTER_CHANGED**. Old pointer values are
  unknown (no pre-incident snapshot was taken). **URGENT — OD-INC1-B**
  (owner decision): the running bot may load the changed xgboost
  pointers. Nothing was restored, deleted, or repaired (rules
  1.6/1.10); every artifact-touching test from here on uses tmp_path
  roots only (S5-A guard, R11).

## Premise table

| Premise | Verdict | Evidence |
|---|---|---|
| P1 validate_study empty study returns 1, prints its message, no `n/a` | CONFIRMED | `scripts/validate_study.py:33-35` prints `study <id> has no recorded trials` and returns 1; `n/a` only appears later for missing stats (`:44-50`) |
| P2 SecretsManager builds KeyEncryptor in class body try/except, logs critical, `_encryptor = None`, never reaches startup | CONFIRMED | `config/settings.py:19-28` (guarded by `if ENCRYPTION_PASSWORD:`, try/except Exception, critical log, `_encryptor = None`) |
| P3 HyperparameterOptimizer not instantiated by any non-test module | CONFIRMED | `grep -rn "HyperparameterOptimizer("` excluding tests/Main: no matches (also none in tests at S0) |
| P4 fetch_ohlcv_data / _get_higher_tf_data locations | CONFIRMED | `data/data_provider.py:270`, `strategy/multi_timeframe.py:65` (brief said about 272/67) |
| P5 1M duration 43200 via candle_duration(), feeds trading_service and feature_store | CONFIRMED | `common/constants.py:89,92`; callers `services/trading_service.py:973,1032,1396`, `features/feature_store.py:144,248,252` |
| P6 no test asserts main.py startup warning text | CONFIRMED | grep of tests/ for the warning texts: no matches |
| P7 main.py shadow text says no consumer/no effect | CONFIRMED | `main.py:50-61` (enforce refusal and shadow "has no effect") |
| P8 CLAUDE 2538, README 2618, stale adapter sentence, ccxt gateway exists | CONFIRMED | `CLAUDE.md:27`, `README.md:32,182`, `docs/open_issues.md` "no live-exchange adapter exists" item; `trading/exchanges/ccxt_gateway.py:113,121`, `trading/exchanges/execution_service.py:366` |
| P9 snapshot-only absences may occur | CORRECTED | At S0 every listed item is PRESENT (see presence check above); no fallback path is needed on that account |
| P10 tests/ has no __init__.py; basename imports | CONFIRMED | `tests/**/__init__.py` count 0 at S0 |

## Step table

| Step | Status | SHA | Gate counts | Golden unchanged | Changed text | Blocked reason |
|---|---|---|---|---|---|---|
| S0 | APPROVED | `12bb58f84676c09a3917372e4e41c0113792e324` | TEST 2674 passed/5 skipped/20 deselected; COV 94.16%; LINT clean; TYPES clean; SLOW 20 passed x2 | yes | 0 | — |
| S1 | APPROVED | `8ab264403c21edc3d56cc2398c0e4539c5e5840f` | docs-only; gates before commit | yes | 0 | — |

S1 named-path check: every backticked path-like token in CLAUDE.md,
README.md, and docs/open_issues.md was existence-checked (evidence
`v2-S1-named-paths.txt`): 77 present in the repository; the missing
tokens are marked "not present in repository" in that evidence list
and are /tmp evidence files, bot commands, URLs, runtime files, or
files the text itself documents as removed. No genuine repository
file path named as existing was missing.
| S2 | APPROVED | `7c0291cc1b601a8fb2c9aea3f2e027504289b1e9` | targeted security tests 25 passed (3 new; legacy test failed before with 0 error logs); full gate before commit | yes | 1 | — |
| S3 | APPROVED | `d0ceaefd989101cd8f7ca8f19218f4fe6dfae36c` | targeted security+startup 44 passed (5 new; failed before on missing symbols); full gate before commit | yes | 2 | — |

S3 note: `_check_startup_dependencies` runs after
`create_trading_stack()` (main.py:364,372) but before the bot starts,
with finally-cleanup; the salt refusal is its first check. Moving the
whole method before stack creation would break the existing
cleanup-after-refusal contract, so only the flag check lives there.
Changed logged text (2): the new critical salt-refusal line in
`build_secrets_encryptor` and the new startup error naming
`secret.salt` (before: a fresh salt was silently created).
Ordering correction (S3F, continuation): the salt check now also
runs in `run()` before `create_trading_stack()` via
`_check_salt_refusal()`; `_check_startup_dependencies` keeps the
same check first, and the remaining startup checks keep their
existing cleanup behavior unchanged.
| S4 | APPROVED | `1a35456aad643a4986bbcc4bfddbcfa8a5ca0db6`, `22a2d5db61e0c64f5e19f47552cccd724caddb3d` | commit 1 full gate 2685 passed; commit 2 targeted extraction tests 9 passed; full gate before commit 2 | yes | 2 | — |

S4 changed logged text (2): llm warning reworded (no longer claims the
store is only populated manually until scheduled); new
`event_extraction_enabled` warning. Before: one warning mentioning
manual population. After: one warning per missing flag, each naming
its flag. Test-first: extraction-flag test failed before (0 matched)
and passed after.
| C0 | APPROVED | `c82598336af264f04d679c17a414350e8d829782` | docs-only handover correction; targeted doc tests 10 passed | yes | 0 | — |
| INC-1 | APPROVED (audit record) | `441ee8343e358b95a5d7455aa95c4b5a28953e6c` | audit only, no test runs | yes | 0 | — |
| S5 | APPROVED | `ae8a858b26a40db0975b020a747a09f13eb7f8f6`, `a1bf1a5c06e46a4ecb853182efc527aaac42df96`, `2bf9492493b25de9ba91ee4e26e9318ec3143113` | TEST+COV 2696 passed/5 skipped/20 deselected, COV 94.16%; LINT/TYPES clean; SLOW 20 passed x2 (309s, 373s); fail-before with guard 6 failed by assertion (S5B-before evidence) | yes | 5 | — |

S5-A guard note: `tests/unit/scripts/conftest.py` replaces
`ModelManager.train_model`, `ModelTrainer.train_all_models` /
`train_and_save_model` / `dry_run` (on the `scripts.train_models`
module instance), `ArtifactRegistry.promote_version`, and
`MarketDataProvider.fetch_ohlcv_data` with recording raisers. One
recorded refinement: `promote_version` is allowed only when the
registry root is outside the repository (tmp_path), enforcing rule
1.7; a repository-root registry raises. Existing lifecycle tests
use tmp_path registries and injected doubles, so they pass
unchanged.
| S3F | APPROVED | `820b61e31b24d9040c428897ac73ca8bcb15ecb3` | targeted startup tests incl. cleanup tests; full gate before commit | yes | 0 | — |
| S6 | BLOCKED | `859fca4991d4ddaac9444a9d82b608ee29642bd8` (docs record; no code change) | no code change; grep evidence S6-grep (no matches in production) | yes | 0 | trial producer entrypoint needs owner decision |
| S7 | APPROVED | `69c7e59819e2d54f4eb27bc8879c60a9899e0aec` | targeted validate_study test 1 passed immediately (failing-first does not apply: no production line changes); full gate before commit | yes | 0 | — |
| S8 | APPROVED | `08ec5749e902287e3670ea8b33bb9a343e6008bf` | targeted live-path guards 4 passed immediately (test-only step; no production gap found); full gate before commit | yes | 0 | — |
| S9 | APPROVED | `1840c360c7f13f9f8fd5bdc8c8dc0371309f0147`, `da51b146bd6c686f25f53942945e0e55db18a97d` | targeted rejection tests 18 passed; full TEST+COV 2704 passed before test commit; docs commit gates targeted | yes | 0 | — |
| S10 | BLOCKED | `70f5e38a4590f0c0e48e3d70d5c3c674b8ba62a0` (docs record; no code change) | no code change; evidence below | yes | 0 | store already deduplicates (S10a condition); unified key already landed |

S10 evidence (premise CORRECTED): `fetch_ohlcv_data` uses one
unified Redis key without limit
(`data/data_provider.py:283`, `common/cache.py:41-42`) and the same
`ohlcv` TTL per timeframe; `_get_higher_tf_data` already just calls
`fetch_ohlcv_data(symbol, timeframe, limit=200)`
(`strategy/multi_timeframe.py:65-66`) — there is no separate MTF key
or TTL to remove. `OhlcvStore` holds one canonical series per
symbol/timeframe with PK `(symbol, timeframe, ts)` upserts
(`data/ohlcv_store.py:20,103-110`), i.e. it already deduplicates, so
S10a records BLOCKED and stops. The archived
`add-ohlcv-cache-store` proposal (openspec archive, 2026-12-09)
records dropping `limit` from the key as the fix for open issue 5;
reintroducing per-limit keys would revert that decision. Residual
note for the owner: a cached entry warmer than the requested limit
is returned unsliced, and a smaller-limit warm entry does not serve
a larger later request in the same cycle (one extra source fetch);
changing either is a separate proposal-worthy behavior change.
| S11 | APPROVED | `d51379ff02874363e79df5a387450883c994c832` | targeted monthly/performance/outcome 114 passed (fail-before: import error + 5 failures); full gates incl. slow x2 before commit | yes | 1 | — |

S11 exact-name trace (continuation a): `PerformanceConfig` had no
candle-duration field (new optional
`monthly_duration_fallback_minutes`, production value sourced from
`candle_duration("1M")`); the coverage caller is
`TradingService._resolve_signal_outcome` (`candle_duration` at its
line 1032, scalar path unchanged for non-`1M`); the line-1396 caller
is `_last_closed_candle` (paper mark price, unchanged).
| S12 | BLOCKED (Parts A/C; Part B APPROVED) | `4ae03deb0c3d4df4f738208ad3827df612c0d6c8`, `dfb4b505da9a8db1ae936a3b864e585be3dbeaf7`, `56d87af8b75c4c5457e0f8be77f4eecb67c5bf13` | Part B targeted 8 passed; full TEST+COV 2717 passed before Part B commit | yes | 0 | openspec CLI absent (Parts A/C validation and scaffolding) |

S12 Part C: proposals `add-run-level-fetch-memo`,
`add-feature-store-training-reuse`, and `add-paper-cost-model-fills`
do not exist under `openspec/changes/` and were not scaffolded,
because the openspec CLI is absent (unvalidated files must not be
committed). Each is marked awaiting owner approval in
`docs/open_issues.md` items 6, 8, and 14. Part B (null-feed contract
tests, including the pre-existing protocol tests) is committed
separately.

S12 Part A: `openspec/changes/add-intrabar-outcome-feed/` exists
(proposal/tasks/design/spec delta) and is recorded as awaiting owner
approval; it was not validated or implemented in this run because
the `openspec` CLI is absent on this host (`openspec --version`:
not recognized; node/npx present but installing the CLI would need
a network download). Part A is BLOCKED for that reason.
| S13 | APPROVED | `19b6c3ab48cfd5bd030640d3190cee0f518bcd5d` | documentation only; golden hashes recomputed (see verdict) | yes | 0 | — |

S13 verdict: `tests/golden/golden.sha256` entry for
`signals_baseline.json` is
`8f7173b71a7cb9bf503a4363542f7319425a3717d0296239d25088d0d75d265a`,
while the computed file hash is
`5fb62233d3134f7d50d6b1740527f7fd5d3f849dc49d66fffabc92aeba613e19`
— they do not match (pre-existing drift, already recorded in
open_issues R5; neither file was edited). The `backtest_baseline.json`
entry does match. The manifest has no entry for
`backtest_cost_v2_baseline.json`. Environment item: open_issues R5
records a sandbox venv trampoline pointing at a missing base
interpreter in that earlier environment; this run used the
repository `.venv` interpreter directly (Python 3.13.17) with no
`PYTHONPATH` workaround.
| S14 | APPROVED | `e863a025eca0d3ae8cad175aa77090bc150be499` | docs-only sync; targeted doc/dead-code tests before commit | yes | 0 | — |

S14: `docs/operator_pending.md` section 20 registers OD-INC1-B
(urgent), the salt-review, S6, S10 residual, S12C approvals, the S13
verdict, G-24, and P-01 exactly once each, updates the stale A4
threshold bullet to the S5 wired-shadow reality, and cross-refers
G-13/G-25/G-26 to their existing sections. All other section-1.6
items were already present in sections 1-19 and were not duplicated.
| S15 | APPROVED | `97b56b7fe3d68580927acb95e9288141f33cd189` (closing commit; final v2 HEAD `f3a7f9f613a36e74e85aa00e428a004932565f9b` push-verification record) | TEST+COV 2717 passed/5 skipped/20 deselected COV 94.20%; LINT/TYPES clean; SLOW 20 passed x2; no-comments+architecture 7 passed | yes | 0 | — |


## Final record (S15)

Final gates at S15: GATE-TEST+COV 2717 passed, 5 skipped,
20 deselected, 0 xfailed, domain coverage 94.20%; GATE-LINT clean
(`python -m ruff check .` and `format --check .`); GATE-TYPES clean
(18 files); GATE-SLOW 20 passed twice; GATE-GOLDEN hashes equal the
S0 values in section 0.6; `test_no_comments` and
`test_architecture` green (7 passed). Branch list equals the S0
baseline (`baseline/pre-agent`, `main`); `git log
f6dd9af..HEAD` lists only this run's commits;
`git status --porcelain` shows only the foreign file.

### Changed rendered or logged text (before -> after)

1. S2 legacy password: before, returning `None` silently; after, one
   error log: "ENCRYPTION_PASSWORD is set but the legacy name is not
   read; set SECRET_ENCRYPTION_PASSWORD instead."
2. S3 salt: before, a missing salt was silently regenerated; after,
   a critical refusal log naming the salt path, plus the startup
   error "Encryption salt is missing at secret.salt ..." with exit 2
   (S3F: before stack creation).
3. S4 veto warnings: before, one warning saying the store is only
   populated manually until extraction is scheduled; after, one
   warning per missing flag, each naming `llm_enabled` or
   `event_extraction_enabled`.
4. S5 training script: before, unknown/`enforce` modes were not
   checked; after, unknown logs the allowed values and `enforce`
   logs "validation_gate_mode=enforce is not supported: owner
   acceptance pending (ADR-0018)", both exit 2 before setup.
   Shadow decisions gain the `validation_gate` entry; the
   `guard_disabled` branch logs the shadow gate result once.
5. S5 startup: before, enforce said no promotion path consumes
   statistics and shadow said the setting has no effect; after,
   enforce uses the exact S5 wording above and shadow says the gate
   is evaluated for training promotion with no effect on live
   signals.
6. S11 report: before, the coverage block had no duration key;
   after, it carries `duration_source` (`fixed`, `timestamps`, or
   `fixed_fallback`).

### BLOCKED list

- S6 trial producer entrypoint needs owner decision (no production
  caller of `HyperparameterOptimizer(` exists).
- S10 OHLCV deduplication already landed (unified key + PK-upsert
  store); residual warm-order behavior needs an owner proposal.
- S12 Parts A/C: openspec CLI absent, so no validation and no
  scaffolding; proposals await owner approval. Part B is approved.
- INC-1 OD-INC1-B (urgent, owner decision): 25 xgboost pointers
  changed by the incident; old values unknown; nothing restored.

### Owner and operator list

Canonical register: `docs/operator_pending.md` (sections 1-20 after
S14). Remaining owner-only actions include live activation, key
rotation and credential-report deletion, runtime-file restoration,
network training/holdout/soaks/sandbox runs, scheduled-job and
`config.json` changes, the Q-05/I-03-I-07/L-06/G-13/G-24/G-25/G-26/
P-01 decisions, ADR-0011..0014 acceptance, Ourbit/LBank rules,
validation-threshold confirmation and any `enforce` acceptance,
the ADR-0016 salt fail-closed review, the S6/S10/S12 decisions
above, and the S13 golden-manifest decision. None was performed.

Push verification (S15): `git push origin main` fast-forwarded
`22a2d5d..97b56b7`; `git ls-remote --heads origin main` returned
`97b56b7fe3d68580927acb95e9288141f33cd189`, equal to local HEAD at
verification time. This record commit is the only commit ahead of
`origin/main` afterward and was not pushed (exactly-one-push rule).
