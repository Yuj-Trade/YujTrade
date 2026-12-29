# Plan

Run one unit per new agent session, in this order.

| Unit | Title | Depends on | Acceptance | Status |
|---|---|---|---|---|
| U00 | Prepare and stop safely | - | Bot stopped, backup verified, agent files committed | DONE |
| U01 | Short position accounting | U00 | Numeric accounting tests pass | DONE |
| U02 | Portfolio state from ledger | U01 | Restored state equals pre-restart state | DONE |
| U03 | Effective loss limits | U02 | Each limit rejects or resizes through real closes | IN_PROGRESS |
| U04 | Independent review of U01-U03 | U03 | Reviewer verdict PASS | BLOCKED |
| U05 | Feature labeling loop | U04 | Labels written and readable | TODO |
| U06 | Metrics and fill estimates | U04 | Metrics observed through real paths | TODO |
| U07 | Capability audit | U05, U06 | Matrix complete, defects fixed or listed | TODO |
| U08 | Single quality-gate implementation | U07 | Identical behavior or documented difference | TODO |
| U09 | Model provenance | U00 | 12 keys recorded | TODO |
| U10 | Strategy edge measurement | U08 | Pre-committed criteria evaluated | TODO |
| U11 | Documentation sync | U09, U10 | Docs match code, docs tests pass | TODO |
| U12 | Restart 14-day soak | U11 | Soak running and verified | TODO |

Excluded until the soak is accepted: capability activation, new features, live trading.
