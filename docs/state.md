# State

Baseline: branch `main`, commit `8a0fdf0`.
Next unit: U00.
Last commit: 8a0fdf0.

## Known defects at baseline
- Short positions reserve no collateral, so equity and cash are inflated.
- Rehydrated positions do not reduce cash; realized PnL is not restored.
- `RiskManager.update_state` has no production caller.
- `FeatureStore.label_pending` has no production caller.
- Several metric emitters have no production caller.

## Owner items
Redis configuration, operator register sections 13 and 14, quarantined BTC/USDT 1d model, push or backup of local commits.

## Handoff log
Append one block per session:

### Unit: <id and title>
Status:
Work done:
Evidence (tests and results):
Decisions and reasons:
Reference commit:
Remaining work and blockers:
Next step:
