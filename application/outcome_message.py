from domain.outcome import OutcomeEvent
from domain.presentation import format_percent, format_price

OUTCOME_LABELS = {"target": "TP hit", "stop": "SL hit", "expired": "Expired"}


def render_outcome(
    symbol: str, timeframe: str, side: str, entry: float, event: OutcomeEvent
) -> str:
    direction = 1.0 if side == "buy" else -1.0
    lines = [
        f"{OUTCOME_LABELS[event.kind]} | {symbol} {timeframe} {side.upper()}",
        f"Entry: {format_price(entry)}",
        f"Exit: {format_price(event.price)} (candle {event.at.isoformat()})",
    ]
    if entry > 0:
        lines.append(
            f"Move: {format_percent(direction * (event.price - entry) / entry * 100, signed=True)}"
        )
    return "\n".join(lines)
