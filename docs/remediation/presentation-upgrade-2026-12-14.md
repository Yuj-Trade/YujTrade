# Presentation and style upgrade 2026-12-14

Run on `main` only. One concern per commit, explicit paths only.
Foreign change at start (not made by this run, never staged or edited):
`M docs/remediation/learning-review-2026-10-29.md` (1 file, 1+/1-,
generated-at timestamp only; `git diff --stat` recorded in S0 evidence).

Environment note: baseline gates ran with the existing repository
`.venv` interpreter (Python 3.13.17, pytest 9.1.1, ruff 0.13.1,
mypy 1.18.2) instead of a newly created out-of-tree venv; evidence
outputs were saved outside the repository under
`C:\Users\iammr\AppData\Local\Temp\opencode\yuj-evidence\`.
No production code was changed in S0.

Golden SHA-256 at S0 (frozen for the whole run; `tests/golden/golden.sha256`
lists only backtest/signals and its signals value predates this run —
recorded here as the actual S0 file hashes, manifest untouched):

```
d17e604f011a94909796c907321eafb9bd2558e07b50f3d3e5d4e1b4a9c6a512  tests/golden/backtest_baseline.json
a533b2ad45ccb28c52d051a1c982d303c996eb16c150a081c05dfa57c8c09011  tests/golden/backtest_cost_v2_baseline.json
5fb62233d3134f7d50d6b1740527f7fd5d3f849dc49d66fffabc92aeba613e19  tests/golden/signals_baseline.json
```

## S0 inventory (file:line evidence)

Tokenized string literals (AST constants, not comments) in `app/`,
`application/`, `services/`, `trading/` (excluding tests and `Main/`).
Emoji/symbol set (codepoint + char), frozen allow-list for D2:

U+200D ‍, U+2192 →, U+2212 −, U+2248 ≈, U+23F0 ⏰, U+23F3 ⏳,
U+2696 ⚖, U+2699 ⚙, U+26A0 ⚠, U+26A1 ⚡, U+2705 ✅, U+274C ❌,
U+2796 ➖, U+27A1 ➡, U+2B1C ⬜, U+FE0F ️, U+1F30D 🌍, U+1F3AF 🎯,
U+1F3E6 🏦, U+1F454 👔, U+1F465 👥, U+1F468 👨, U+1F48E 💎,
U+1F4A8 💨, U+1F4B0 💰, U+1F4B5 💵, U+1F4BB 💻, U+1F4BC 💼,
U+1F4C5 📅, U+1F4C8 📈, U+1F4C9 📉, U+1F4CA 📊, U+1F4CF 📏,
U+1F4D6 📖, U+1F504 🔄, U+1F510 🔐, U+1F525 🔥, U+1F52E 🔮,
U+1F534 🔴, U+1F6D1 🛑, U+1F7E1 🟡, U+1F7E2 🟢, U+1F916 🤖,
U+1F937 🤷, U+1F9E0 🧠.

Box-drawing characters (U+2500–U+257F): U+2514 └, U+251C ├, U+2550 ═ —
all in `app/telegram_bot.py` signal card builder (lines 1005, 1008,
1053-1057, 1076-1166 range, 1188-1194, 1228).

Key renderers located:

- `app/telegram_bot.py:66` `escape_markdown_v2`, `:70` `escape_code_span`,
  `:74` `_number` (2 decimals, `n/a` for None), `:80` `_meta_label_lines`,
  `:95` `_performance_report_lines`, `:110` `TelegramOutcomeNotifier`
  (`send` at `:122`, plain text at `:127`), `:996` `format_signal_message`.
- `application/outcome_message.py:6` `render_outcome` (plain text C2).
- `application/learning_alerts.py:38` `render_learning_event` (plain text C2),
  `EVENT_KINDS` at `:8`.
- `services/outcome_dispatch.py:53` dispatch calls `notifier.send(text)`.

## S0 precision table (field -> decimals, from the code)

Signal card (`app/telegram_bot.py:format_signal_message`):

| Field | Format |
|---|---|
| confidence_score | 2 decimals |
| entry_price | 8 decimals |
| exit_price (Take Profit) | 8 decimals |
| stop_loss | 8 decimals |
| risk_reward_ratio | 2 decimals |
| predicted_profit | 2 decimals |
| ml_confidence (Heuristic Confidence, after x100 if <= 1) | 1 decimal |
| market_context volatility | 2 decimals |
| market_context support_levels[0] | 8 decimals |
| market_context resistance_levels[0] | 8 decimals |
| volume_analysis volume_ratio | 2 decimals |
| derivatives funding_rate | 6 decimals |
| derivatives open_interest | 0 decimals, thousands separator |
| derivatives taker_long_short_ratio | 2 decimals |
| derivatives top_trader accounts/positions ratios | 2 decimals |
| fundamental market_cap / total_volume | 0 decimals, thousands separator |
| fundamental developer_score | 1 decimal |
| fundamental community_score | 0 decimals |
| order_book bid_ask_spread | 8 decimals |
| order_book total_bid_volume / total_ask_volume | 2 decimals, thousands separator |
| macro cpi / fed_rate / treasury_yield_10y / gdp / unemployment | 2 decimals |
| dynamic_levels primary_entry, secondary_entry, primary_exit, secondary_exit, tight_stop, wide_stop, breakeven_point | 8 decimals |
| reasons (Score: x) | 2 decimals |

Outcome (`application/outcome_message.py:render_outcome`, C2 plain):

| Field | Format |
|---|---|
| entry | 8 decimals |
| event.price (Exit) | 8 decimals |
| Move percent | signed, 2 decimals (`%+.2f`) |

Learning (`application/learning_alerts.py:render_learning_event`): no
numeric formatting; timestamp `%Y-%m-%dT%H:%M:%SZ`.

Performance / meta-label (`app/telegram_bot.py:74,80,95`, C1 after the
caller escapes the whole text):

| Field | Format |
|---|---|
| profit_factor, expectancy_r, sharpe, sortino (via `_number`) | 2 decimals |
| total_return x100, max_drawdown depth x100 (via `_number`) | 2 decimals, `%` suffix |
| meta-label Brier | 4 decimals |
| counts, bins, models, data-hash prefix | integers / raw string |

## Step table

| Step | Status | SHA(s) | Gate counts | Golden unchanged | Changed rendered strings | Blocked reason |
|---|---|---|---|---|---|---|
| S0 | APPROVED | `de1a545` | G1 2644 passed, 5 skipped, 20 deselected (with snapshot tests; pre-snapshot baseline 2636 passed); G2 ruff check/format clean; G3 mypy domain clean (17 files); G4 domain coverage 94.09% | yes | 0 | — |
| S1 | APPROVED | `8bd14c6` | G1 2644 passed, 5 skipped, 20 deselected; G2 clean; G3 clean; G4 94.09% | yes | 0 | — |
| S2 | APPROVED | `c5cebec` | G1 2661 passed, 5 skipped, 20 deselected; G2 clean; G3 clean (18 files); G4 94.16%, `domain/presentation.py` 100% | yes | 0 | — |
| S3 | APPROVED | `95be125` | G1 2665 passed, 5 skipped, 20 deselected; G2 clean; G3 clean; G4 94.16% | yes | 2 | — |
| S4 | APPROVED | `f6e8528` | G1 2669 passed, 5 skipped, 20 deselected; G2 clean; G3 clean; G4 94.16% | yes | 0 | — |
| S5 | APPROVED | `c4c0e45` | G1 2671 passed, 5 skipped, 20 deselected; G2 clean; G3 clean; G4 94.16% | yes | 0 | — |
| S6 | APPROVED | `f6dd9af92dc4e4016c85482ccff376e5432ef80a` | targeted doc-style tests 3 passed after fix (failed before: mojibake marker in `docs/open_issues.md` only; ADR status and link checks passed before and after, no broken links found, none recorded as not present); 4 mojibake em-dashes replaced (lines 9, 73, 141, 185; script evidence S6-mojibake); full gate before commit | yes | 0 | — |
| S7 | APPROVED | `2e156e39f11fb00243c5390177df4805c2bfe2b2` | Closing gates in completion run v3 B4: TEST+COV 2718 passed, COV 94.20%; LINT/TYPES clean; SLOW 20 passed twice; ARCH+PRESENT 28 passed; golden unchanged | yes | 0 | — |

S0 snapshot tests: `tests/unit/app/test_presentation_snapshots.py`
(8 tests: BUY/SELL signal cards with a fixed timestamp monkeypatched
into `app.telegram_bot.datetime`, outcome target/stop/expired,
learning every `EVENT_KINDS` value, performance lines, meta-label lines).
Changed rendered strings in S0: none.

## Changed rendered strings

S3 `[behavior-change]` (2 rendered templates; only values containing
MarkdownV2 reserved characters other than `\` and backtick change —
ordinary values such as `bullish`/`oversold` are byte-identical, and
the S0 snapshots pass unchanged):

1. Signal card Trend line (value rendered inside a code span):
   - before: `` Trend: `A\_B\*C\[D\]E\(F\)G\~H\`I\>J\#K\+L\-M\=N\|O\{P\}Q\.R\!S\\T` `` (MarkdownV2 escapes inside a code span)
   - after: `` Trend: `A_B*C[D]E(F)G~H\`I>J#K+L-M=N|O{P}Q.R!S\\T` `` (code-span escaping only)
2. Signal card Condition line (value rendered inside a code span):
   - before: `` Condition: `A\_B\*C\[D\]E\(F\)G\~H\`I\>J\#K\+L\-M\=N\|O\{P\}Q\.R\!S\\T` ``
   - after: `` Condition: `A_B*C[D]E(F)G~H\`I>J#K+L-M=N|O{P}Q.R!S\\T` ``

Fix: `trend` and `condition` in `format_signal_message`
(`app/telegram_bot.py`) now use `escape_code_span` instead of
`escape_markdown_v2`. AST plain-text allow-list (built from the code):
`TelegramOutcomeNotifier.send` (C2), `TelegramBotHandler._is_admin`
(static refusal), `TelegramBotHandler.maybe_send_daily_digest`
(scheduled digest push) — each with its reason in
`tests/unit/app/test_presentation_contract.py`.
