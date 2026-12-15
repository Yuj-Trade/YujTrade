# Design

## Context

Read-only Telegram features must not move business decisions into handlers or create a second composition root. Existing stores (artifacts, signal tracker, event store, trial registry, source health) already hold the data.

## Goals

- Typed pure ports in `application/` over frozen domain rows in `domain/`.
- Read-only adapters in `services/` constructed in `main.py` at the existing `TelegramBotHandler` site and passed as optional keyword arguments.
- One paging helper and one string catalog shared by every new command.

## Decisions

- Decision: ports return plain frozen rows; handlers only format.
- Alternatives considered: querying stores from handlers (rejected: business logic in entrypoints); a new stack builder (rejected: single composition root).

## Risks / Trade-offs

- Unbounded handler output -> bounded by `paginate_lines` and explicit limits.
- Duplicate rendering logic -> shared `bot_i18n` catalog and `domain/presentation` number helpers.

## Open Questions

- None blocking; per-command data shapes are in their own proposals.
