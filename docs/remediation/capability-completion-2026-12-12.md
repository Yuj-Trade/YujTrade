# Capability completion 2026-12-12 — final status (G1)

Owner brief executed unattended on `main`, one commit per step, no push
or tag in this run. Baseline S0: HEAD `545fce4`, default gate
2538 passed / 5 skipped / 20 deselected, domain coverage 93.53%,
golden sha256 recorded before any change and identical at every gate
and at G1.

Final gate: default **2618 passed, 0 failed, 5 skipped, 20 deselected,
0 xfailed**; domain coverage **94.07%**; slow **20 passed twice
consecutively**; `tests/golden` 7 passed at S0; ml: no tests collected;
ruff check/format and `mypy domain` clean; golden sha256 unchanged
from S0.

| Step | Status | Commit | Tests added/changed | Docs touched | Open / blocked |
|---|---|---|---|---|---|
| S0 | done (no commit) | — | baseline gate | evidence only | foreign pre-existing change in `docs/remediation/learning-review-2026-10-29.md` left untouched |
| A1 | VERIFIED | `1eeaf9d` | PBO dominant/winner/reference/last-block | open_issues, implementation-log | — |
| A2 | VERIFIED | `cda8ced` | registry migration, study_statistics reasons, disjoint windows | open_issues, implementation-log | CPCV recording legacy until A3 (by design) |
| A3 | VERIFIED | `8625391` | cpcv_full_paths properties, purge/embargo, cpcv_report benchmark | open_issues, implementation-log | — |
| A4 | VERIFIED | `3e19743` | gate decision table off/shadow/enforce, fail-closed | ADR-0018, open_issues, implementation-log | owner: confirm thresholds; no study-consuming promotion path |
| B1 | VERIFIED | `2dca7af` | v3 funding reproductions, v2 bit-equality (200 seeded), simulator short funding | open_issues, implementation-log | — |
| B2 | VERIFIED | `289eda1` | paper/simulator v3 funding parity buy+sell | open_issues, implementation-log | — |
| C1 | VERIFIED | `c564416` | history-filter reproduction, window limit, heuristic unchanged | open_issues, implementation-log | — |
| C2 | VERIFIED | `7532b3f` | stored standardization stats, missing-stats rejection, payload round-trip | open_issues, implementation-log | owner: retrain stat-less regime artifacts |
| C3 | VERIFIED | `369fcc6` | entry-state recording, legacy exclusion, ledger migration | open_issues, implementation-log | — |
| C4 | VERIFIED | `1f46bf1` | cache refresh/fingerprint, multiplier no-reread, meta reload | open_issues, implementation-log | — |
| D1 | VERIFIED | `b6830d3` | enforce meta:unavailable, priming, shadow/off parity | open_issues, implementation-log | — |
| D2 | VERIFIED | `30b60f8` | missing-feature raise, store-hash filter, grouped training, old artifact rejection | open_issues, implementation-log | owner: retrain hash-less meta artifacts |
| D3 | VERIFIED | `03f5c7b` | startup refusal exit 2, one-time warnings, off never refused | open_issues, implementation-log | — |
| D4 | VERIFIED | `2ee8d8d` | 5000-entry eviction | implementation-log | — |
| E1 | VERIFIED | `ad25043` | prompt injection escaping, control-char strip, truncation | implementation-log | — |
| E2 | VERIFIED | `5dbe3c3` | offset window exclusion, UTC storage normalization | open_issues, implementation-log | — |
| E3 | VERIFIED | `f2b7c1f` | lock blocking, 50-thread exact budget | implementation-log | — |
| E4 | VERIFIED | `abb2b35` | scheduled loop disabled/success/failure, shared extraction function | open_issues, implementation-log | owner: enable keys + budgets to run scheduled extraction |
| X1 | VERIFIED (no commit) | — | portfolio risk targeted suite (30 passed); runbook §19 defaults match code | evidence only | — |
| F1 | VERIFIED | `1fd6e3a` | runbook §§21–25, ADR-0019..0021, CHANGELOG Unreleased, operator decisions | runbook, ADRs, operator_pending, CHANGELOG | owner decisions in operator_pending §19 |
| H1 | VERIFIED | `98bb539` | blocked/owner-decision registers | open_issues | section 7/8, live, operator and owner items listed there |
| G1 | this commit | this entry | final gates (see above) | this file, README count, implementation-log SHAs | blocked/owner items unchanged |

Blocked steps in this run: none (no BLOCKED or BLOCKED-DEP step).
Carried owner items (unchanged behavior, recorded in H1):
section 7 runtime and proposal approval; section 8 specification
(absent from the repo); live execution and §5.3 operator items
(including the S1 deleted-history recovery and R-13 key rotation);
§5.4 owner decisions (Q-05 fallback, I-03..I-07, L-06, G-13/G-24/
G-25/G-26, P-01); §5.5 proposal-only items.
Commits in this run are exactly the step commits listed above plus
this G1 docs commit; `git log 545fce4..HEAD` confirms no other
commits. No push, tag, branch, worktree, stash, amend, rebase or
reset was used in this run.
