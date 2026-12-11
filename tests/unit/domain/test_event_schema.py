from datetime import UTC, datetime

import pytest

from domain.event_schema import MarketEvent, is_veto_event, validate_event_payload


def _payload(**overrides):
    payload = {
        "asset": "btc",
        "event_type": "hack",
        "direction": "bearish",
        "severity": 5,
        "confidence": 0.9,
        "source_id": "src-1",
        "published_at": "2026-12-01T10:00:00+00:00",
        "content_hash": "abc123",
        "model": "m1",
        "prompt_version": "v1",
    }
    payload.update(overrides)
    return payload


def test_valid_payload_becomes_typed_event():
    event = validate_event_payload(_payload(severity=4.9), ["BTC", "ETH"])
    assert event is not None
    assert event.asset == "BTC"
    assert event.severity == 4
    assert event.confidence == pytest.approx(0.9)
    assert event.published_at == datetime(2026, 12, 1, 10, tzinfo=UTC)


@pytest.mark.parametrize(
    "overrides",
    [
        {"asset": "DOGE"},
        {"asset": 123},
        {"event_type": "moon"},
        {"direction": "sideways"},
        {"severity": 0},
        {"severity": 6},
        {"severity": True},
        {"confidence": -0.1},
        {"confidence": 1.1},
        {"confidence": False},
        {"published_at": "not-a-date"},
        {"published_at": "2026-12-01T10:00:00"},
        {"source_id": ""},
        {"content_hash": ""},
        {"model": None},
        {"prompt_version": ""},
    ],
)
def test_invalid_payloads_return_none(overrides):
    assert validate_event_payload(_payload(**overrides), ["BTC"]) is None


def test_market_event_rejects_invalid_fields_directly():
    base = {
        "asset": "BTC",
        "event_type": "hack",
        "direction": "bearish",
        "severity": 5,
        "confidence": 0.9,
        "source_id": "src-1",
        "published_at": datetime(2026, 12, 1, tzinfo=UTC),
        "content_hash": "abc123",
        "model": "m1",
        "prompt_version": "v1",
    }
    assert MarketEvent(**base).asset == "BTC"
    with pytest.raises(ValueError):
        MarketEvent(**{**base, "published_at": datetime(2026, 12, 1)})
    with pytest.raises(ValueError):
        MarketEvent(**{**base, "severity": 9})
    with pytest.raises(ValueError):
        MarketEvent(**{**base, "asset": ""})


def test_is_veto_event_thresholds():
    event = validate_event_payload(_payload(severity=5), ["BTC"])
    assert event is not None
    assert is_veto_event(event, 4, {"hack", "exploit"}) is True
    assert is_veto_event(event, 6, {"hack"}) is False
    assert is_veto_event(event, 1, {"listing"}) is False
