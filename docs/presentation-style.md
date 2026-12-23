# Presentation style contract

This document is the single written contract for the three presentation
surfaces of the bot: Telegram text and markup, code style gates, and
documentation style. It was frozen from the S0 characterization in
`docs/remediation/presentation-upgrade-2026-12-14.md`. Changing a value
here without changing the code (or the reverse) breaks the contract;
every rendered-text change must be listed with before and after text
in that run file.

There is no CSS, HTML, Angular, or .NET front end in this repository.
"Styling" means exactly the Telegram messages the bot sends, the
pinned ruff/mypy gates, and the documents under `docs/`, `README.md`,
and `CLAUDE.md`.

## Channels

Two presentation channels exist, and both stay:

- **C1 — command replies and signal cards.** MarkdownV2 with
  `parse_mode=ParseMode.MARKDOWN_V2`. Every dynamic value goes through
  `escape_markdown_v2`. Numeric or code-like values go through
  `escape_code_span` and are rendered inside a code span.
- **C2 — event notifications.** Outcome, learning, and any other push
  sent through `TelegramOutcomeNotifier.send` are plain text: no
  `parse_mode`, no Markdown markers. C2 is never converted to
  MarkdownV2. The renderers are `application/outcome_message.py`
  (`render_outcome`) and `application/learning_alerts.py`
  (`render_learning_event`), dispatched by
  `services/outcome_dispatch.py`.

Enforced by `tests/unit/app/test_presentation_contract.py` (AST check
for `parse_mode` on every send call, with an explicit plain-text
allow-list) and the escape round-trip tests in the same module. The
allow-listed plain-text senders besides `TelegramOutcomeNotifier.send`
(C2) are the static unauthorized refusal in `_is_admin` (no dynamic
values), the scheduled daily digest in `maybe_send_daily_digest`
(counts and localized profile text only), the scheduled source-health
alerts in `maybe_send_source_health_alerts` (transition notices only),
and the scheduled weekly report in `maybe_send_weekly_report`
(performance-report text only), each with its reason in the contract
test.

## Escaping rules

- Outside a code span, every MarkdownV2 reserved character
  (`_ * [ ] ( ) ~ \` > # + - = | { } . ! \`) in a dynamic value must be
  preceded by a backslash (`escape_markdown_v2` in
  `app/telegram_bot.py`).
- Inside a code span, only the backslash and the backtick are escaped
  (`escape_code_span`). A MarkdownV2 escape inside a code span is a
  stray backslash and is forbidden.
- Literal template Markdown (bold `*...*`, code-span backticks) is the
  only unescaped markup, and only in the templates themselves.
- A caller that escapes a whole composed message once (for example
  `performance_command` escapes the performance and meta-label lines)
  must not escape the parts again.

## Number formats

Every field keeps the decimals captured by the S0 snapshots in
`tests/unit/app/test_presentation_snapshots.py`. The shared pure
helpers live in `domain/presentation.py` (see S2 of the run file);
their contract is this table, not docstrings.

Signal card (`app/telegram_bot.py:format_signal_message`, C1):

| Field | Decimals |
|---|---|
| confidence_score | 2 |
| entry_price | 8 |
| exit_price (Take Profit) | 8 |
| stop_loss | 8 |
| risk_reward_ratio | 2 |
| predicted_profit | 2 |
| ml_confidence (Heuristic Confidence, after x100 if <= 1) | 1 |
| market_context volatility | 2 |
| market_context support_levels[0] | 8 |
| market_context resistance_levels[0] | 8 |
| volume_analysis volume_ratio | 2 |
| derivatives funding_rate | 6 |
| derivatives open_interest | 0, thousands separator |
| derivatives taker_long_short_ratio | 2 |
| derivatives top_trader accounts/positions ratios | 2 |
| fundamental market_cap / total_volume | 0, thousands separator |
| fundamental developer_score | 1 |
| fundamental community_score | 0 |
| order_book bid_ask_spread | 8 |
| order_book total_bid_volume / total_ask_volume | 2, thousands separator |
| macro cpi / fed_rate / treasury_yield_10y / gdp / unemployment | 2 |
| dynamic_levels primary_entry, secondary_entry, primary_exit, secondary_exit, tight_stop, wide_stop, breakeven_point | 8 |
| reasons (Score: x) | 2 |

Outcome (`application/outcome_message.py:render_outcome`, C2 plain):

| Field | Decimals |
|---|---|
| entry | 8 |
| event.price (Exit) | 8 |
| Move percent | 2, signed (see below) |

Learning (`application/learning_alerts.py:render_learning_event`, C2
plain): no numeric formatting; timestamp `%Y-%m-%dT%H:%M:%SZ`.

Performance and meta-label (`app/telegram_bot.py:_number`,
`_performance_report_lines`, `_meta_label_lines`, C1 after the caller
escapes the whole text):

| Field | Decimals |
|---|---|
| profit_factor, expectancy_r, sharpe, sortino | 2 |
| total_return x100, max_drawdown depth x100 | 2, `%` suffix |
| meta-label Brier | 4 |
| counts, bins, models, data-hash prefix | integer / raw string |

## Emoji allow-list

No new emoji may be added. The allowed set is exactly the set found
in the S0 inventory of string literals in `app/`, `application/`,
`services/`, and `trading/` (tests and `Main/` excluded). Enforced by
`tests/unit/app/test_presentation_emoji.py`.

U+200D ‍, U+2192 →, U+2212 −, U+2248 ≈, U+23F0 ⏰, U+23F3 ⏳,
U+2696 ⚖, U+2699 ⚙, U+26A0 ⚠, U+26A1 ⚡, U+2705 ✅, U+274C ❌,
U+2796 ➖, U+27A1 ➡, U+2B1C ⬜, U+FE0F ️, U+1F30D 🌍, U+1F3AF 🎯,
U+1F3E6 🏦, U+1F454 👔, U+1F465 👥, U+1F468 👨, U+1F48E 💎,
U+1F4A8 💨, U+1F4B0 💰, U+1F4B5 💵, U+1F4BB 💻, U+1F4BC 💼,
U+1F4C5 📅, U+1F4C8 📈, U+1F4C9 📉, U+1F4CA 📊, U+1F4CF 📏,
U+1F4D6 📖, U+1F504 🔄, U+1F510 🔐, U+1F525 🔥, U+1F52E 🔮,
U+1F534 🔴, U+1F6D1 🛑, U+1F7E1 🟡, U+1F7E2 🟢, U+1F916 🤖,
U+1F937 🤷, U+1F9E0 🧠.

## Box-drawing rule

Box-drawing characters (U+2500 to U+257F: U+2514 └, U+251C ├,
U+2550 ═ in the S0 inventory) are allowed only inside the signal card
builder (`format_signal_message` in `app/telegram_bot.py`). They may
not appear in any other string literal in `app/`, `application/`,
`services/`, or `trading/`. Enforced by
`tests/unit/app/test_presentation_emoji.py`.

## Language rule

Bot labels are English by default. Profile menu strings stay
bilingual through `app/profile_i18n.py` (`STRINGS` carries identical
`en` and `fa` key sets). Profile and new command replies follow
`profile_language(config_manager)`, like the daily digest: new
command replies render through `app/bot_i18n.py` (`BOT_STRINGS`
carries identical `en` and `fa` key sets) in the profile language.
The daily digest and the profile were already bilingual. No language
beyond `en` and `fa` is added. User-facing labels in
`application/outcome_message.py` and `application/learning_alerts.py`
contain no Persian characters. The known gap — pre-existing bot
replies outside the profile and the new commands are English-only —
is recorded as a noted entry in `docs/open_issues.md`; it is not a
task of this contract.

## Missing-value rule

A missing value renders as `n/a` (for example `_number(None)` in
`app/telegram_bot.py` and `format_optional` in
`domain/presentation.py`). The signal card's literal `N/A` fallbacks
for absent market-context levels are part of the frozen S0 text and
are unchanged.

## Signed percentages

Signed percentages in movement lines keep an explicit sign
(`%+.2f`), so a positive move renders `+7.69%` and a negative move
renders `-4.62%` in `render_outcome`.

## Code style gates

Ruff and `mypy domain` are pinned in `pyproject.toml` and
`.pre-commit-config.yaml`; `.github/workflows/ci.yml` is read-only
and runs the same commands. Parity is enforced by
`tests/unit/scripts/test_style_pins.py`. No new ruff rules were added
by this run (S5 decision, recorded here).

## Out of scope

Business logic, thresholds, shipped defaults, configuration keys,
golden baselines, indicator formulas, the command set, notification
types, languages, live execution, and dependencies are out of scope
for presentation changes. No translations, commands, or notifications
are added by this contract. Any rendered-text change outside the
changes listed in the run file is a contract violation.

## Documentation conventions

Enforced by `tests/unit/scripts/test_doc_style.py`:

- **ADR status values.** Every `docs/adr/ADR-*.md` carries a line
  starting with `Status:` whose value starts with `accepted` or
  `proposed`. No other status value is introduced by this contract.
- **File naming.** ADR files are `ADR-<number>-<kebab-case>.md` under
  `docs/adr/`; other documents are lowercase kebab-case `.md` files
  under `docs/`; remediation run files live under `docs/remediation/`
  as `<topic>-<YYYY-MM-DD>.md`.
- **Link style.** Every relative Markdown link in `README.md`,
  `CLAUDE.md`, and `docs/**/*.md` resolves to an existing file
  (external `http`/`https` links, `mailto:` links, and pure `#anchor`
  links are ignored; `#fragments` are stripped before resolving).
  A broken link is fixed only by pointing it at the correct existing
  file; documented decisions are never deleted to make a link pass.
- **Encoding.** No file under `docs/`, and neither `README.md` nor
  `CLAUDE.md`, may contain mojibake markers: the mis-decoded em-dash
  sequence starting with U+00E2 followed by U+20AC, or either of
  U+00C3 or U+00C2 (each as a literal character in the file).
