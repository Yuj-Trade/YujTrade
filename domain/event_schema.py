import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

EVENT_TYPES: frozenset[str] = frozenset(
    {
        "hack",
        "exploit",
        "delisting",
        "regulatory_ban",
        "listing",
        "unlock",
        "partnership",
        "other",
    }
)
DIRECTIONS: frozenset[str] = frozenset({"bullish", "bearish", "neutral"})
MIN_SEVERITY = 1
MAX_SEVERITY = 5


@dataclass(frozen=True)
class MarketEvent:
    asset: str
    event_type: str
    direction: str
    severity: int
    confidence: float
    source_id: str
    published_at: datetime
    content_hash: str
    model: str
    prompt_version: str

    def __post_init__(self) -> None:
        if not self.asset:
            raise ValueError("asset must be non-empty")
        if self.event_type not in EVENT_TYPES:
            raise ValueError(f"unsupported event type {self.event_type!r}")
        if self.direction not in DIRECTIONS:
            raise ValueError(f"unsupported direction {self.direction!r}")
        if not MIN_SEVERITY <= int(self.severity) <= MAX_SEVERITY:
            raise ValueError("severity must lie between 1 and 5")
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError("confidence must lie between 0 and 1")
        if not self.source_id:
            raise ValueError("source_id must be non-empty")
        if not self.content_hash:
            raise ValueError("content_hash must be non-empty")
        if not self.model:
            raise ValueError("model must be non-empty")
        if not self.prompt_version:
            raise ValueError("prompt_version must be non-empty")
        if self.published_at.tzinfo is None:
            raise ValueError("published_at must be timezone-aware")


def _moment(value: object) -> datetime | None:
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if moment.tzinfo is None:
        return None
    return moment


def _asset(value: object, allowed_assets: Iterable[str]) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip().upper()
    if candidate in {str(item).upper() for item in allowed_assets}:
        return candidate
    return None


def validate_event_payload(
    payload: Mapping[str, object], allowed_assets: Iterable[str]
) -> MarketEvent | None:
    if not isinstance(payload, Mapping):
        return None
    asset = _asset(payload.get("asset"), allowed_assets)
    if asset is None:
        return None
    event_type = payload.get("event_type")
    if not isinstance(event_type, str) or event_type not in EVENT_TYPES:
        return None
    direction = payload.get("direction")
    if not isinstance(direction, str) or direction not in DIRECTIONS:
        return None
    severity = payload.get("severity")
    if isinstance(severity, bool) or not isinstance(severity, (int, float)):
        return None
    if not MIN_SEVERITY <= int(severity) <= MAX_SEVERITY:
        return None
    confidence = payload.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return None
    number = float(confidence)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        return None
    published_at = _moment(payload.get("published_at"))
    if published_at is None:
        return None
    source_id = payload.get("source_id")
    content_hash = payload.get("content_hash")
    model = payload.get("model")
    prompt_version = payload.get("prompt_version")
    if not isinstance(source_id, str) or not source_id:
        return None
    if not isinstance(content_hash, str) or not content_hash:
        return None
    if not isinstance(model, str) or not model:
        return None
    if not isinstance(prompt_version, str) or not prompt_version:
        return None
    try:
        return MarketEvent(
            asset=asset,
            event_type=event_type,
            direction=direction,
            severity=int(severity),
            confidence=number,
            source_id=source_id,
            published_at=published_at,
            content_hash=content_hash,
            model=model,
            prompt_version=prompt_version,
        )
    except (TypeError, ValueError):
        return None


def is_veto_event(event: MarketEvent, severity_min: int, veto_types: Iterable[str]) -> bool:
    if int(event.severity) < int(severity_min):
        return False
    return event.event_type in {str(item) for item in veto_types}
