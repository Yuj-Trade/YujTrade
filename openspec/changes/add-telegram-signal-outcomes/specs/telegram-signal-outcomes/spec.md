## ADDED Requirements

### Requirement: /outcomes recent resolutions

The `/outcomes` command SHALL be admin-only and read-only, SHALL validate `n` as an integer from 1 to 20 (default 10), and SHALL leave the history file byte-identical.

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
