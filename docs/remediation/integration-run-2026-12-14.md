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
| S0 | APPROVED (pending commit) | — | TEST 2674 passed/5 skipped/20 deselected; COV 94.16%; LINT clean; TYPES clean; SLOW 20 passed x2 | yes | 0 | — |
| S1 | APPROVED (pending commit) | — | docs-only; gates before commit | yes | 0 | — |

S1 named-path check: every backticked path-like token in CLAUDE.md,
README.md, and docs/open_issues.md was existence-checked (evidence
`v2-S1-named-paths.txt`): 77 present in the repository; the missing
tokens are marked "not present in repository" in that evidence list
and are /tmp evidence files, bot commands, URLs, runtime files, or
files the text itself documents as removed. No genuine repository
file path named as existing was missing.
| S2 | APPROVED (pending commit) | — | targeted security tests 25 passed (3 new; legacy test failed before with 0 error logs); full gate before commit | yes | 1 | — |
| S3 | APPROVED (pending commit) | — | targeted security+startup 44 passed (5 new; failed before on missing symbols); full gate before commit | yes | 2 | — |

S3 note: `_check_startup_dependencies` runs after
`create_trading_stack()` (main.py:364,372) but before the bot starts,
with finally-cleanup; the salt refusal is its first check. Moving the
whole method before stack creation would break the existing
cleanup-after-refusal contract, so only the flag check lives there.
Changed logged text (2): the new critical salt-refusal line in
`build_secrets_encryptor` and the new startup error naming
`secret.salt` (before: a fresh salt was silently created).
| S4 | APPROVED (pending commit 2) | — | commit 1 full gate 2685 passed; commit 2 targeted extraction tests 9 passed; full gate before commit 2 | yes | 2 | — |

S4 changed logged text (2): llm warning reworded (no longer claims the
store is only populated manually until scheduled); new
`event_extraction_enabled` warning. Before: one warning mentioning
manual population. After: one warning per missing flag, each naming
its flag. Test-first: extraction-flag test failed before (0 matched)
and passed after.
| S5 | — | — | — | — | — | — |
| S6 | — | — | — | — | — | — |
| S7 | — | — | — | — | — | — |
| S8 | — | — | — | — | — | — |
| S9 | — | — | — | — | — | — |
| S10 | — | — | — | — | — | — |
| S11 | — | — | — | — | — | — |
| S12 | — | — | — | — | — | — |
| S13 | — | — | — | — | — | — |
| S14 | — | — | — | — | — | — |
| S15 | — | — | — | — | — | — |
