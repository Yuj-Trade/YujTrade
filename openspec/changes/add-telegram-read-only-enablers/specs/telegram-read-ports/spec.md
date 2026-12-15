## ADDED Requirements

### Requirement: Shared enablers for read-only commands

Every new read-only command SHALL gate on `_is_admin` first, paginate output through `paginate_lines`, take its data through a typed port (replying unavailable when the port is `None`), render strings through `bot_i18n.t` in the profile language, and follow the MarkdownV2 presentation contract with no new emoji.

#### Scenario: Admin-only refusal
- **WHEN** a non-admin sends the command
- **THEN** a refusal is replied and no data port is called

#### Scenario: Empty data
- **WHEN** the underlying store is empty
- **THEN** an explicit empty-state reply is sent and nothing else happens

#### Scenario: Feature flag off or port unavailable
- **WHEN** the enabling flag is off or the read port is unavailable
- **THEN** no alert, report, or data reply is sent, or an unavailable reply is sent for commands

#### Scenario: Long output paging
- **WHEN** the rendered output exceeds one message
- **THEN** it is split by `paginate_lines` into ordered chunks within the limit

#### Scenario: Presentation contract compliance
- **WHEN** any reply is sent
- **THEN** command replies use MarkdownV2 with escaped dynamic values and C2 pushes stay plain text, with no new emoji
