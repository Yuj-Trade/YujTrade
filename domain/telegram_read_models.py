from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ModelStatusRow:
    model_type: str
    symbol: str
    timeframe: str
    current_version: str | None
    versions: int
    verification: str


@dataclass(frozen=True)
class ResolutionRow:
    timestamp: datetime
    symbol: str
    timeframe: str
    side: str
    kind: str
    move_percent: float | None


@dataclass(frozen=True)
class EventRow:
    severity: int
    symbol: str
    event_type: str
    direction: str
    published_at: datetime | None


@dataclass(frozen=True)
class StudyStatus:
    study_id: str
    trials: int
    best_value: float | None
    deflated_sharpe: float | None
    pbo: float | None
