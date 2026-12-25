# Paper performance soak — checklist

The fourteen-day paper soak runs on the operator's machine because it
needs the network, the live market data and a real paper session. The
agent prepares the tooling and the checks; the operator runs them.

- Tooling: `scripts/compare_ledger_and_tracker.py` and
  `scripts/generate_performance_report.py`.
- Runbook: `docs/runbook.md`, section 10.
- Definitions: `docs/adr/ADR-0009-performance-metrics.md`.
- Worked example: `docs/performance-worked-example.md`.

## Before the soak

- [ ] `python -m pytest -m "not slow and not ml" -q` is green.
- [ ] `ruff check .` and `ruff format --check .` are green.
- [ ] `mypy domain` is green.
- [ ] `python main.py` starts and `/health` answers with
      `Sources: X/Y healthy (U untested)`. The line `Reconciled N expired
      pending signal(s).` is logged only when reconciliation actually
      resolves N > 0 expired signals (with 0 expired or ledger disabled
      it is legitimately absent).
- [ ] `performance_ledger_enabled` is `false` in `ConfigManager.DEFAULT_CONFIG`
      and is set to `true` in the local `config.json` **at soak start**
      (owner approval), together with `enable_scheduled_analysis=true`.
      `model_learning.enabled` stays `false`.

## Every day

- [ ] `python scripts/compare_ledger_and_tracker.py` exits 0. Pass
      `--since <soak-start>` to compare only the soak window; the
      row-count snapshot still tracks the full ledger. Resolved and
      `no_data` signal IDs must match on both sides; an idle window with
      no resolutions reports `no evidence` and exits non-zero (recorded
      as idle/no evidence, not a pass and not a crash). The Windows
      Scheduled Task `YujTradeSoakDailyCompare` runs this comparison
      daily from the repository directory and appends stdout/stderr and
      the exit code to `runs/soak/daily.log` (`StartWhenAvailable` is
      enabled so a missed run catches up after wake/logon).
- [ ] The reported `no_data` ratio stays below 5 %.
- [ ] The ledger row count never decreases.
- [ ] `/performance` shows the expected numbers and a `data_hash` that only
      changes when the data changes.
- [ ] `python scripts/generate_performance_report.py --as-of <today>` writes
      `runs/performance/performance-report.json`.

## Day 14 — the acceptance criteria

| # | Criterion | How it is checked | Result |
|---|---|---|---|
| a | the number of new tracker resolutions equals the number of new ledger rows plus the recorded `no_data` rows | `scripts/compare_ledger_and_tracker.py` | |
| b | the `no_data` ratio is below 5 % | the same script; a higher ratio means the reconciliation cadence is too coarse for the expiry window and the cause is recorded in `docs/open_issues.md` | |
| c | two report runs over the same data produce the same `data_hash` | `python scripts/generate_performance_report.py` twice with the same `--as-of` | |
| d | no deletion and no pruning happened on the ledger | the row count of the previous snapshot in the same script, plus the append-only triggers | |
| e | the JSON report contains no `NaN` and no `inf` | `grep -i "nan\|infinity" runs/performance/performance-report.json` returns nothing | |
| f | the independent calculator agrees below `1e-9` | `tests/unit/application/test_performance_determinism.py` | |

## After the acceptance

- [ ] Confirm `performance_ledger_enabled=true` was active from the
      first minute of the soak (it is set at soak start, never after
      acceptance). The committed default stays `false`.
- [ ] Record the outcome in `docs/open_issues.md`: the observed `no_data`
      ratio, the reconciliation cadence and the number of tracked signals.
- [x] Holdout Sharpe naming was resolved in open issue 12 (`holdout-v2`
      reports `sharpe` and `sharpe_legacy_pnl` side by side); only revisit
      if the owner explicitly requests a separate definition change.
