from typing import Protocol

from domain.telegram_read_models import (
    EventRow,
    ModelStatusRow,
    ResolutionRow,
    StudyStatus,
)


class ModelStatusPort(Protocol):
    async def statuses(self) -> list[ModelStatusRow]: ...


class OutcomeHistoryPort(Protocol):
    async def recent(self, limit: int) -> list[ResolutionRow]: ...


class EventFeedPort(Protocol):
    async def recent(self, limit: int, severity: int | None = None) -> list[EventRow]: ...

    def veto_map(self) -> dict[str, str]: ...


class ValidationStatusPort(Protocol):
    async def latest(self) -> StudyStatus | None: ...


class SourceHealthPort(Protocol):
    def snapshot(self) -> dict[str, str]: ...
