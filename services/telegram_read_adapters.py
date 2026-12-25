from collections.abc import Sequence
from typing import Any

from common.constants import SYMBOLS, TIME_FRAMES
from common.exceptions import ArtifactIntegrityError
from domain.telegram_read_models import (
    EventRow,
    ModelStatusRow,
    ResolutionRow,
    StudyStatus,
)


class ModelStatusAdapter:
    def __init__(
        self,
        registry: Any,
        symbols: Sequence[str] | None = None,
        timeframes: Sequence[str] | None = None,
        model_types: Sequence[str] = ("lstm", "xgboost"),
    ) -> None:
        self._registry = registry
        self._symbols = list(symbols) if symbols is not None else list(SYMBOLS)
        self._timeframes = list(timeframes) if timeframes is not None else list(TIME_FRAMES)
        self._model_types = list(model_types)

    async def statuses(self) -> list[ModelStatusRow]:
        rows: list[ModelStatusRow] = []
        for symbol in self._symbols:
            for timeframe in self._timeframes:
                for model_type in self._model_types:
                    current = self._registry.current_version(model_type, symbol, timeframe)
                    versions = len(self._registry.list_versions(model_type, symbol, timeframe))
                    if current is None:
                        verification = "missing"
                    else:
                        try:
                            self._registry.verify_current(model_type, symbol, timeframe)
                            verification = "valid"
                        except (ArtifactIntegrityError, FileNotFoundError, OSError, ValueError):
                            verification = "invalid"
                    rows.append(
                        ModelStatusRow(
                            model_type=model_type,
                            symbol=symbol,
                            timeframe=timeframe,
                            current_version=current,
                            versions=versions,
                            verification=verification,
                        )
                    )
        return rows


class OutcomeHistoryAdapter:
    def __init__(self, tracker: Any) -> None:
        self._tracker = tracker

    async def recent(self, limit: int) -> list[ResolutionRow]:
        return list(self._tracker.recent_resolutions(limit))


class EventFeedAdapter:
    def __init__(self, reader: Any = None, veto_service: Any = None) -> None:
        self._reader = reader
        self._veto_service = veto_service

    async def recent(self, limit: int, severity: int | None = None) -> list[EventRow]:
        if self._reader is None:
            return []
        return list(await self._reader.recent_events(limit, severity))

    def veto_map(self) -> dict[str, str]:
        if self._veto_service is None:
            return {}
        return dict(self._veto_service.snapshot())


class ValidationStatusAdapter:
    def __init__(self, registry: Any) -> None:
        self._registry = registry

    async def latest(self) -> StudyStatus | None:
        return await self._registry.latest_study_summary()


class SourceHealthAdapter:
    def __init__(self, monitor: Any = None) -> None:
        self._monitor = monitor

    def snapshot(self) -> dict[str, str]:
        if self._monitor is None:
            return {}
        return {
            name: (
                "untested"
                if not (stats.get("success") or stats.get("fail"))
                else ("healthy" if stats.get("ok", True) else "degraded")
            )
            for name, stats in self._monitor.snapshot().items()
        }
