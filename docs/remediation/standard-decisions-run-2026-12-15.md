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
| H0 | APPROVED (pending commit) | — | backups + baseline inventory recorded | yes | backups only, in rt-backup/20261215T043644Z | — |
| P1 | APPROVED (pending isolation commit) | — | first full run with guard: 2778 passed + 3 teardown guard errors (holdout report, standalone scripts, warehouse write); all three isolated and passing targeted; P2 re-verifies full gates | yes | 0 | — |
| P2 | — | — | — | — | — | — |
| R1 | — | — | — | — | — | — |
| R2 | — | — | — | — | — | — |
| R3 | — | — | — | — | — | — |
| R4 | — | — | — | — | — | — |
| R5 | — | — | — | — | — | — |
| R6 | — | — | — | — | — | — |
| R7 | — | — | — | — | — | — |
| R8 | — | — | — | — | — | — |
| R9 | — | — | — | — | — | — |
| R10 | — | — | — | — | — | — |
| L1 | — | — | — | — | — | — |
| F1 | — | — | — | — | — | — |
| F2 | — | — | — | — | — | — |
| F3 | — | — | — | — | — | — |
