# Rollout plan for default-off capabilities (third pass S12)

No default in `ConfigManager.DEFAULT_CONFIG` changes in this pass. Every
capability below ships off, heuristic, or shadow-only. Activation order
is shadow first, then enforce, and every step rolls back by changing the
config key back — never by reverting code.

| Capability | Current default | Proposed order | Prerequisite | Main risk | Acceptance evidence | Rollback |
|---|---|---|---|---|---|---|
| Event veto (`event_veto_mode`) | `off` | `shadow` → `enforce` | `runs/llm_events.db` populated by the event extractor; severity threshold reviewed | Fail-open if the store is unreadable is now fail-closed in enforce (S2/R-07 fix) | Shadow logs show vetoes that match manual review for at least one full week | Set `event_veto_mode=off` |
| Portfolio risk (`portfolio_risk_mode`) | `off` | `shadow` (≥14 daily cycles) → `enforce` | View builds in >98% of cycles; `yujtrade_portfolio_view_builds_total` and decision counters flowing with `metrics_enabled=true` | Over-rejection or wrong scales from a thin covariance | ADR-0014 exit criteria: rejection rate 5–40%, no single check >80% of rejections, no non-finite output | Set `portfolio_risk_mode=off` |
| Meta-label (`meta_label_mode`) | `off` | `shadow` → `enforce` | Trained meta artifact per symbol/timeframe and ≥ `meta_label_min_samples` labeled rows | Stale artifact scores live signals | Shadow probabilities vs realized outcomes tracked in the performance ledger (Brier/reliability) | Set `meta_label_mode=off` |
| Regime HMM (`regime_mode`) | `heuristic` | Train HMM per symbol/timeframe → compare multipliers in shadow | `scripts/train_regime.py` artifacts for every symbol/timeframe | `unknown` states silently falling back | State distribution and multiplier ranges reviewed against the heuristic | Set `regime_mode=heuristic` |
| Outcome notifications (`outcome_notifications_mode`) | `off` | `shadow` → `live` | `outcome_notifications_since` set to a bounded ISO instant | Replay flood from history | Shadow records reviewed; no signal older than `since` notified | Set `outcome_notifications_mode=off` |
| Feature store + learning (`feature_store_enabled`, `model_learning.enabled`, `model_learning.training_source`) | `false` / `false` / `ohlcv` | Store on → accumulate ≥ `feature_store_min_rows` → learner on with `ohlcv` → `feature_store` source | Trained models as fallback; `scripts/review_learning_artifacts.py` exits 0 | Training on a poisoned/short store | Review script green and drift alerts reviewed | Set `model_learning.enabled=false` (store may stay on) |
| Prediction auto-train (`model_auto_train_on_predict`) | `false` | Keep `false` permanently | n/a | Implicit training on the prediction path is a stated non-goal | n/a (do not enable) | Keep `false` |
| Prediction trace (`prediction_trace_enabled`) | `false` | On for a bounded debugging window only | Disk headroom in `prediction_trace_dir` | Unbounded row growth | Trace rows inspected, then turned off | Set `prediction_trace_enabled=false` |
| OHLCV prewarm (`ohlcv_prewarm_enabled`) | `false` | On after first-cycle latency is measured | `ohlcv_store_enabled` sane path and limits | Startup storms the caches | First-cycle latency before/after compared | Set `ohlcv_prewarm_enabled=false` |
| Orderbook recorder (`orderbook_recorder_enabled`) | `false` | On for a bounded sample window | Retention days reviewed against disk | Fill-estimate data skew if the feed is stale | Snapshots present per symbol in the window | Set `orderbook_recorder_enabled=false` |
| LLM events (`llm_enabled`) | `false` | On only with budget keys reviewed | `llm_daily_token_budget` and hourly cap set deliberately | Cost and prompt drift | Event rows sampled and stratified by severity | Set `llm_enabled=false` |
| Metrics (`metrics_enabled`) | `false` | On at deploy time alongside portfolio shadow | Port `9108` free on the host | None (read-only scrape surface on loopback) | `yujtrade_portfolio_*` series present after one cycle | Set `metrics_enabled=false` |
| Quiet hours (`quiet_hours_enabled`) | `false` | On with `quiet_hours_start/end` reviewed | Timezone key matches the operator | Missed digest/notifications | Digest arrives at the expected local hour | Set `quiet_hours_enabled=false` |
| Scheduled analysis (`enable_scheduled_analysis`) | `false` | On after manual `/start` cycles look right | Scheduler store path writable | Duplicate analysis load | Job runs recorded in `runs/scheduler.db` | Set `enable_scheduled_analysis=false` |
| Performance ledger (`performance_ledger_enabled`) | `false` | On when paper reporting needs the durable ledger | `runs/` writable; ledger path reviewed | Double-writes if a second ledger writer is introduced later | Rows appear for every executed paper signal | Set `performance_ledger_enabled=false` |
| Optional news feeds (`coindesk_news_enabled`, `messari_enabled`) | `false` / `false` | On one feed at a time after its key is set | Provider keys in `.env` | Noisy/duplicate news features | Source-health shows the feed live and features consume it | Set the key back to `false` |
| Exchange live (`exchange_live_enabled`, `execution_dry_run`) | `false` / `true` | Sandbox → shadow → live, each a separate reviewed step | ADR-0011 acceptance checklist (`docs/operator_pending.md`), attested keys, reconciliation green | Real orders | Venue probe and sandbox evidence reviewed by the owner | Set `exchange_live_enabled=false` and `execution_dry_run=true` |

Suggested sequence: metrics on → event veto shadow → portfolio risk
shadow soak (ADR-0014 criteria) → meta-label shadow → outcome
notifications shadow → the rest as listed. Nothing in this plan changes
a shipped default by itself.
