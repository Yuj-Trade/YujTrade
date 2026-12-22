# Standard-decisions implementation run 2026-12-15

Executed on `main` only, unattended. Start HEAD
`531b512c3383c07d705583b3ff1e35d6dde969ac`. Verified at H0:
`origin/main` is `2612f3d377256f6af0a095d5bd1ecbb8f4f451da`, not the
brief-expected `97b56b7...` — an external push advanced origin by
two commits (`f3a7f9f`, `2612f3d`) before this run. Recorded here;
the F3 precondition (origin equals `97b56b7` before the push) is
therefore expected to fail unless origin changes again. Foreign
file `docs/remediation/learning-review-2026-10-29.md` is dirty
(1 file, 1+/1-) and is never staged, edited, formatted, or reverted.
No bot process was running at H0 (checked python command lines).

Runtime backup (H0): `rt-backup/20261215T043644Z` under the evidence
directory — `runs/profile_history.json`, `runs/indicator_history.db`
(no -wal/-shm present), `runs/ohlcv.db` (sha256
`05bfa11073b242a6a0ab817db8f620a4d5d58ff90743f60803f0ddf4aa012c5a`),
absent `runs/quarantine.json`, and the full `artifacts/` tree
(48,575,616 bytes, under the 2 GB copy rule), with a sha256 manifest.
Golden baseline saved to evidence `H0-golden.sha256` (values equal
the S0 values from the v2 run).

INC-1 window (from the v2 run file): start
`2026-12-14T04:58:09+03:30`, end `2026-12-14T10:08:50+03:30`.
Start inventory: evidence `v3-inventory-SD-start.txt` (1054 files).

## Step table

| Step | Status | SHA | Gate counts | Golden unchanged | Runtime changes (backup path) | Blocked reason |
|---|---|---|---|---|---|---|
| H0 | APPROVED | 23fec43dd5f05373b7812039bfbbc46e3611d1f1 | backups + baseline inventory recorded | yes | backups only, in rt-backup/20261215T043644Z | — |
| P1 | APPROVED (pending isolation commit) | 0f6cf69186588bd9276510724a5a1b345a2004f9, 93761013bcd1d09eea5edeac9973d729b1df08ac, 2374ccf3ee59290a931f8d2c94ed6fed975fb8e1 | first full run with guard: 2778 passed + 3 teardown guard errors (holdout report, standalone scripts, warehouse write); all three isolated and passing targeted; P2 re-verifies full gates | yes | 0 | — |
| P2 | APPROVED | `2374ccf3ee59290a931f8d2c94ed6fed975fb8e1` (last P1 commit; gates) | TEST+COV 2778 passed COV 94.28%; LINT/TYPES clean; SLOW 20 passed x2; hermetic inventory: artifacts/runs unchanged during P2 gates (logs/apps only in gate-level inventory) | yes | 0 | — (verification of P1 commits) |
| R1 | APPROVED (runtime, no repo commit) | — | analysis + deletion script evidence | yes | 0 | — |
| R2 | APPROVED | `b36831529583e344522a55393ebd40fe6f4d26d4` (mechanism) | targeted quarantine tests 16 passed with artifacts tests; runtime verified 40/40 | yes | 0 | b36831529583e344522a55393ebd40fe6f4d26d4 (mechanism); runtime application same step |
| R3 | APPROVED (runtime, no repo commit) | — | offline integrity check (evidence R3-check) | yes | 0 | — |

R3 result: 10 rows have candle timestamps inside the INC-1 window and
48,177 rows exist in total; nulls, body-range, positivity, volume,
duplicate-PK, and grid-alignment checks all pass (0 failing in both
scopes). Per D4 everything is kept; no row was removed. The H0 backup
copy is unchanged.
| R4 | APPROVED | `bed742869d30f31be8a9cb76b71ebec8206f3dcb` (fix) | targeted review tests 8 passed (fail-before 1 failed); full gate at F1 | yes | 1 | bed742869d30f31be8a9cb76b71ebec8206f3dcb, bef038be585eaadd5385a943f19d5e3716dc404e |

R4 references note: `docs/rollout-plan.md`, `docs/architecture.md`,
and `docs/exceptions_audit.md` contain no learning-review output
reference (checked by grep); historical implementation-log entries
were left intact and the move is recorded in the R4 log entry.
| R5 | APPROVED | 2c4147afb21251abcedc79cf44114d703fbd06ec | targeted CLI tests (fail-before import error); full gate at F1 | yes | 0 | — |

R5 premise CORRECTED in part: `purged_objective_score` exists
(`modeling/optimization.py:462`) and `HyperparameterOptimizer._objective`
exists, but no standalone trial runner fits the CLI arguments (the
optimizer objective needs a constructed optimizer, data, a running
loop, and an Optuna trial), so the default factory returns `None`
and the CLI exits 2 without writing. The CLI was not run against any
registry in this run.
| R6 | APPROVED | 381054a9f517bd11ecfdb2410f6ed6e660116e0d (+ edeb70a snapshot/isolation) | targeted cache tests 51 passed (fail-before 2 failed); full gates incl. slow x2 before commit | yes | 0 | — |

R6 caller audit: no production caller depends on longer-than-requested
frames (portfolio covariance, signal generation, training fetch,
regime fit, MTF confirmation, paper mark, and prewarm all consume the
latest `limit` rows or a minimum-length check), so cached/stored
returns are sliced with `tail(limit)`.
| R7 | APPROVED | 05ee0eccf35625a0e5d33fd2b11b0d02563f06a8 | manifest line updated per declared-change rule; golden files untouched | yes* | 0 | — |

R7 rule outcome: manifest entry `8f7173b7...` equals the signals file
at `945ce7a` (which refreshed the manifest); the current file equals
`a280527`, whose message declares the intentional re-record
(recorder rounding, verified cross-platform) without updating the
manifest. Branch 1 therefore applies: only the signals line was
updated to `5fb62233...`. No golden JSON changed (*GATE-GOLDEN holds
against the H0 file hashes; the manifest itself is the R7-declared
edit).
| R8 | APPROVED | 8bcfef8ee57c09010b5dca543967bce31ba03e30 | targeted latest-summary tests (fail-before 1 failed by assertion); full gate at F1 | yes | 1 | — |
| R9 | APPROVED | 50d7a8fcd8ed79fbf969a800df47149eee6e5b39 | docs-only acceptances; defaults verified False in DEFAULT_CONFIG | yes | 0 | — |

R9 records: OD-VAL-WAIVER accepted with the 2026-12-31 CLI-validation
condition; ADR-0016 status updated to owner-review-completed with the
fail-closed acceptance note (D10); D6-LANG verified against
`docs/presentation-style.md` (profile language via `bot_i18n`);
OD-F7 keep aggregate `/portfolio`; OD-F9 rejected; OD-SCHED-C8C9
stay unwired and default off.
| R10 | APPROVED | 742c6de554789749c4fea1c393b0020e432713b8 | docs-only register/run-file corrections; OD ids verified single-occurrence by grep | yes | 0 | — |
| L1 | APPROVED | cd61b8ca7085b957de10b48f7f138c61b9a4ddd2 (isolation fix), 4817043e01150e664c80a88ebf3364a5962515f7 (record) | Linux container (python:3.13-slim-bookworm via Podman, copy of HEAD incl. .git): TEST+COV 2791 passed COV 94.28%; LINT/TYPES clean; SLOW 20 passed once; GOLDEN equal; in-container hermetic diff empty | yes | 0 | — |

L1 notes: the slim image has no `git` binary and `.dockerignore`
excludes `.git` from COPY, so 16 git-dependent tests initially
failed in the archive copy; the final run installed git in the
ephemeral container, mounted the copy's `.git`, and set
`safe.directory` — no repository file changed for this. One real
isolation hole was found and fixed (`cd61b8c`, signal-generator gate
warehouse path). Evidence: `SD-L1-full5.txt`.
| F1 | APPROVED | — (gates only) | TEST+COV 2791 passed, 5 skipped, 20 deselected, COV 94.28%; LINT/TYPES clean; ARCH+PRESENT 28 passed; GOLDEN equal to H0; SLOW 20 passed x2; hermetic inventory SD-F1-before/after identical except logs/app.log | yes | 0 | — |
| F2 | this commit | — | — | — | — | — |
| F3 | BLOCKED | — (no push) | preconditions checked (see F3 note) | yes | 0 | origin/main is 2374ccf..., not the required 97b56b7...; per brief F3 the push was not attempted |

R2 decision table (40 pointers; evidence `R2-decisions.json`):

| Symbol | TF | Old pointer | New / action | Decision |
|---|---|---|---|---|
| ASTR/USDT | 1d | 20261104T071952355794Z | 20261104T071952355794Z | RESTORE |
| ASTR/USDT | 1h | 20261214T040951056575Z | 20261104T064050508683Z | RESTORE |
| ASTR/USDT | 1w | 20261214T040719505562Z | quarantined | QUARANTINE |
| ASTR/USDT | 4h | 20261104T064100203464Z | 20261104T064100203464Z | RESTORE |
| BNB/USDT | 1d | 20261104T070918968521Z | 20261104T070918968521Z | RESTORE |
| BNB/USDT | 1h | 20261214T015820124030Z | 20261104T062551186953Z | RESTORE |
| BNB/USDT | 1w | 20261214T033717558962Z | quarantined | QUARANTINE |
| BNB/USDT | 4h | 20261104T062142782453Z | 20261104T062142782453Z | RESTORE |
| BTC/USDT | 1d | 20261214T030159345832Z | quarantined | QUARANTINE |
| BTC/USDT | 1h | 20261214T032524639833Z | 20261104T065359827722Z | RESTORE |
| BTC/USDT | 1M | 20261214T025205318202Z | 20261104T070500892979Z | RESTORE |
| BTC/USDT | 1w | 20261104T064719767992Z | 20261104T064719767992Z | RESTORE |
| BTC/USDT | 4h | 20261104T065221439372Z | 20261104T065221439372Z | RESTORE |
| DOT/USDT | 1d | 20261104T071643059829Z | 20261104T071643059829Z | RESTORE |
| DOT/USDT | 1h | 20261214T040059961137Z | 20261104T063106261591Z | RESTORE |
| DOT/USDT | 1w | 20261214T035247762168Z | quarantined | QUARANTINE |
| DOT/USDT | 4h | 20261104T063124617917Z | 20261104T063124617917Z | RESTORE |
| ETH/USDT | 1d | 20261214T030207141983Z | quarantined | QUARANTINE |
| ETH/USDT | 1h | 20261214T013732303426Z | 20261104T065229639127Z | RESTORE |
| ETH/USDT | 1w | 20261214T025512271732Z | quarantined | QUARANTINE |
| ETH/USDT | 4h | 20261104T064707209144Z | 20261104T064707209144Z | RESTORE |
| LINK/USDT | 1d | 20261214T031528561584Z | quarantined | QUARANTINE |
| LINK/USDT | 1h | 20261214T035133962203Z | 20261104T063526714412Z | RESTORE |
| LINK/USDT | 1w | 20261214T035107064558Z | quarantined | QUARANTINE |
| LINK/USDT | 4h | 20261214T035137499173Z | 20261104T063105566945Z | RESTORE |
| LTC/USDT | 1d | 20261214T031204037153Z | quarantined | QUARANTINE |
| LTC/USDT | 1h | 20261214T034700218524Z | 20261104T062538004265Z | RESTORE |
| LTC/USDT | 1w | 20261214T033742504318Z | quarantined | QUARANTINE |
| LTC/USDT | 4h | 20261104T063012257890Z | 20261104T063012257890Z | RESTORE |
| SOL/USDT | 1d | 20261104T070741475056Z | 20261104T070741475056Z | RESTORE |
| SOL/USDT | 1h | 20261214T033450477983Z | 20261104T065133051344Z | RESTORE |
| SOL/USDT | 1w | 20261214T032458188156Z | quarantined | QUARANTINE |
| SOL/USDT | 4h | 20261104T062143342046Z | 20261104T062143342046Z | RESTORE |
| SUI/USDT | 1d | 20261214T032155251205Z | quarantined | QUARANTINE |
| SUI/USDT | 1h | 20261214T040933852489Z | 20261104T064615807894Z | RESTORE |
| SUI/USDT | 4h | 20261104T064608365697Z | 20261104T064608365697Z | RESTORE |
| XRP/USDT | 1d | 20261104T071127566443Z | 20261104T071127566443Z | RESTORE |
| XRP/USDT | 1h | 20261214T040029986160Z | 20261104T063816654825Z | RESTORE |
| XRP/USDT | 1w | 20261214T033952491707Z | quarantined | QUARANTINE |
| XRP/USDT | 4h | 20261104T062519930635Z | 20261104T062519930635Z | RESTORE |

R1 runtime log: profile_history.json unchanged (50 entries, 0 new since H0 backup, 0 removed);
indicator_history.db: 2 signature rows deleted (rsi/macd at 2026-12-15T05:27:17.458210+00:00),
144 rows before deletion, 142 after; replaced rows 0 (`R1-replaced.csv` header only). Backup:
rt-backup/20261215T043644Z (sha256 manifest there). Bot check before writes: none running.
R2 runtime log: 12 pointers rewritten via tmp+os.replace, 15 kept, 13 keys in
runs/quarantine.json (sha256 d2a23f4b46b86e772b87862fd8d5a6a03c0999ac5c16f22a6a97ed9d3286a9be);
no version directory deleted. Verified read-only via ArtifactRegistry (40/40, no failures).
The running bot picks these up at its next restart; do not restart now (owner action).


## Final record (F1/F2/F3)

### Decision table (D1-D16)

| Decision | Outcome |
|---|---|
| D1 OD-INC1-B | Executed in R2: 27 restored (12 rewritten, 15 kept), 13 quarantined |
| D2 POL-TEST | Executed in P1/P2: hermetic fixtures + write guard; full suite green |
| D3 OD-RT-STORES | Executed in R1: 2 signature rows deleted, 0 replaced |
| D4 OD-INC1-C | Executed in R3: all rows kept (0 failing) |
| D5 OD-FOREIGN | Executed in R4: default output now runs/learning-review-latest.md |
| D6 OD-S6 | Executed in R5: CLI with injectable objective (default empty); not run |
| D7 OD-S10 | Executed in R6: cached/stored returns sliced to requested limit |
| D8 OD-S13 | Executed in R7: manifest signals line synced (only permitted edit) |
| D9 OD-VAL-WAIVER | Accepted with conditions in R9 (validate by 2026-12-31) |
| D10 ADR-0016 salt | Accepted in R9 (status completed; fail-closed stands) |
| D11 D6-LANG | Verified as implemented in R9 |
| D12 OD-F7 | Keep aggregate /portfolio (R9) |
| D13 OD-F9 | Rejected; never implemented (R9) |
| D14 OD-SCHED-C8C9 | Stay unwired and default off (R9) |
| D15 OD-PUSH-REC | F3 BLOCKED: precondition origin == 97b56b7 failed (origin is 2374ccf); no push attempted |
| D16 GATE-LINUX | Executed in L1: container gates green (2791 passed) |

### Runtime change log

- Backups: `rt-backup/20261215T043644Z` (H0; full artifacts tree, store
  files, sha256 manifest) — intact, never committed.
- R1: indicator_history.db 2 rows deleted (144 -> 142), profile_history
  unchanged (50 entries). Hashes in evidence R1-delete.txt.
- R2: 12 pointers rewritten via tmp+os.replace, runs/quarantine.json
  written (13 keys, sha256 d2a23f4b...). No version directory deleted.
- R3: no rows removed (all pass integrity).
- All other steps: no runs/ or artifacts/ writes outside tmp_path
  (hermetic inventories in evidence; logs/app.log appends only).

### Owner items remaining

OD-INC1-B restart note (owner restarts bot to pick up restored
pointers/quarantine), OD-VAL-WAIVER validation by 2026-12-31,
OD-S6 objective factory decision, OD-SCHED-C8C9 wiring decision,
OD-PUSH-REC (12 local commits await an owner-authorized push since
F3 was blocked), and the standing register in
`docs/operator_pending.md` sections 1-20.
