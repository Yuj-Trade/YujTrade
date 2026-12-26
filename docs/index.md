# Documentation

Start here. This page maps every document to the question it answers.
The code is the source of truth for behavior; these documents explain
what the code does, where the defaults live, and how to operate it.

## How the documentation is organized

Documentation follows the Diataxis split. Each document has one job.

| Type | Question it answers | Documents |
|---|---|---|
| Tutorial | "I am new. Walk me through the first run." | [Getting started](getting-started.md), Installation and Configuration in [README](../README.md) |
| How-to guides | "I know what I want. How do I do this one task?" | [Operations runbook](runbook.md), [Soak checklist](soak-checklist.md), [Rollout plan](rollout-plan.md) |
| Reference | "What are the exact parts, keys, and commands?" | [Reference](reference.md), [Presentation style](presentation-style.md), [Exceptions audit](exceptions_audit.md) |
| Explanation | "Why does it work this way?" | [Architecture](architecture.md), [ADRs](adr/ADR-0001-domain-boundaries.md), [OpenSpec](../openspec/project.md) |

Do not mix the types inside one document. Link to the other type
instead of explaining it inline. Reference mirrors the code layout.
How-to text lives in the runbook. Decisions live in ADRs.

## Reading paths

New operator: [Getting started](getting-started.md), then Configuration
and Commands in [README](../README.md), then sections 1, 2, and 6 of
the [runbook](runbook.md).

Developer: [Architecture](architecture.md) for contracts,
[Reference](reference.md) for the package map, [CLAUDE](../CLAUDE.md)
for working rules, and [CONTRIBUTING](../CONTRIBUTING.md) for the
commit gate.

Day-to-day operation: [runbook](runbook.md) sections 6 to 13, the
[soak checklist](soak-checklist.md) during a soak, and
[operator pending](operator_pending.md) for steps only the owner can
take.

Reviewer: [ADRs](adr/ADR-0001-domain-boundaries.md) for decisions,
[open issues](open_issues.md) for what is still broken, and the
[implementation log](implementation-log.md) for how each phase landed.

Security work: [SECURITY](../SECURITY.md) for reporting, runbook
section 2 for secret handling, and section 12 for exchange keys.

## Package coverage

Every part of the project has a reference entry. The table gives the
entry point; the [Reference](reference.md) page holds the detail.

| Area | Reference entry | Main contract doc |
|---|---|---|
| `main.py` | Reference, Entry points | [Architecture](architecture.md), runbook section 6 |
| `domain/` | Reference, `domain` | [Architecture](architecture.md), ADR-0001 |
| `application/` | Reference, `application` | [Architecture](architecture.md), ADR-0006 |
| `data/` | Reference, `data` | [Architecture](architecture.md), runbook section 22 |
| `features/` | Reference, `features` | [Architecture](architecture.md), runbook section 15 |
| `modeling/` | Reference, `modeling` | ADR-0007, ADR-0008, runbook section 3 |
| `backtesting/` | Reference, `backtesting` | ADR-0002, ADR-0005, runbook sections 3.3 and 5 |
| `trading/` | Reference, `trading` | ADR-0004, ADR-0011, runbook sections 12 and 14 |
| `strategy/` | Reference, `strategy` | [Architecture](architecture.md) |
| `analysis/` | Reference, `analysis` | ADR-0021, runbook section 25 |
| `services/` | Reference, `services` | [Architecture](architecture.md) |
| `common/` | Reference, `common` | [Architecture](architecture.md) |
| `config/` | Reference, `config` and Configuration keys | [README](../README.md), runbook section 2 |
| `app/` | Reference, `app` | [Presentation style](presentation-style.md), runbook sections 18 and 26 |
| `utils/` | Reference, `utils` | [Architecture](architecture.md) |
| `scripts/` | Reference, Scripts | [README](../README.md) Commands table |
| `tests/` | Reference, Tests | [CLAUDE](../CLAUDE.md), runbook sections 1 and 4 |
| `openspec/` | Reference, OpenSpec | [OpenSpec project](../openspec/project.md) |
| Deployment | Reference, Deployment and CI | [README](../README.md), runbook section 1 |

## Writing rules for this repository

These rules are enforced where a test can enforce them. The rest is
editorial discipline; apply it to every new or edited document.

- Language: documents are written in English. Identifiers, log
  messages, and code stay in English. Production code carries no
  comments and no docstrings; rationale goes in `docs/` instead.
- Tone: write plainly and directly. Name the file, key, value, or
  step. Drop filler openers and praise adjectives. A sentence that
  could describe any project describes nothing; make it specific or
  cut it.
- Terms: use one term for one thing. Do not rotate synonyms for
  variety. If the code says `model_unavailable`, the document says
  `model_unavailable`.
- Defaults: write each default in one place only. Configuration
  defaults live in `ConfigManager.DEFAULT_CONFIG`
  (`config/settings.py`). Reference documents name the keys and point
  there; do not copy values that will drift.
- Links: every relative Markdown link in `README.md`, `CLAUDE.md`,
  and `docs/**/*.md` must resolve to an existing file. Fix a broken
  link by pointing it at the correct file, never by deleting the
  decision it pointed to. Enforced by
  `tests/unit/scripts/test_doc_style.py`.
- Naming: ADR files are `ADR-<number>-<kebab-case>.md` under
  `docs/adr/` and carry a `Status:` line starting with `accepted` or
  `proposed`. Other documents are lowercase kebab-case `.md` files
  under `docs/`. Remediation run files live under `docs/remediation/`
  as `<topic>-<YYYY-MM-DD>.md`.
- Encoding: no mojibake markers in `README.md`, `CLAUDE.md`, or any
  file under `docs/`. The test names the exact marker characters.
- Evidence: a number, default, or command in a document must come
  from the code, a test, or a runbook procedure you can point to.
  If you did not run it, say so instead of implying it passed.
- Updates: when behavior changes, update the reference entry, the
  README table if it lists the item, and the runbook section in the
  same change. A change that touches only one of the three leaves
  the other two stale.
- History: dated remediation and audit files are records. Do not
  rewrite them to match current behavior; add a new note that points
  forward. Current contracts belong in `architecture.md`,
  `runbook.md`, `reference.md`, and ADRs.

## Document index

Root documents: [README](../README.md), [CLAUDE](../CLAUDE.md),
[AGENTS](../AGENTS.md), [CONTRIBUTING](../CONTRIBUTING.md),
[SECURITY](../SECURITY.md), [CHANGELOG](../CHANGELOG.md).

Reference and contracts: [Reference](reference.md),
[Architecture](architecture.md), [Presentation style](presentation-style.md),
[Exceptions audit](exceptions_audit.md).

Operations: [Runbook](runbook.md), [Soak checklist](soak-checklist.md),
[Rollout plan](rollout-plan.md), [Operator pending](operator_pending.md).

Explanation and history: `docs/adr/` (21 ADRs, ADR-0001 to ADR-0021),
[Implementation log](implementation-log.md), [Open issues](open_issues.md),
`docs/remediation/` (dated run records), [Run report](run_report.md).

Exchange material: [Ourbit API inventory](exchange_ourbit_api.md),
[Exchange probe results](exchange_probe_results.md),
[Balance and fee reconciliation proposal](exchange-reconciliation-proposal.md).

Worked examples: [Paper performance report](performance-worked-example.md),
[Cost-model-v2](performance-worked-example-v2.md). The numbers in both
are pinned by tests, so edit them only with the matching test change.
