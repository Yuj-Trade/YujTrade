from collections.abc import Iterable
from typing import Any

from app.profile_i18n import t

OUTCOME_KEYS = ("target", "stop", "expired")


def count_outcomes(records: Iterable[Any]) -> dict[str, int]:
    counts = {key: 0 for key in OUTCOME_KEYS}
    for record in records:
        reason = str(getattr(record, "exit_reason", "") or "")
        if reason in counts:
            counts[reason] += 1
    return counts


def build_digest_text(
    open_positions: int, counts: dict[str, int], lang: str = "en"
) -> str:
    return t(
        lang,
        "digest_text",
        open_positions=int(open_positions),
        targets=int(counts.get("target", 0)),
        stops=int(counts.get("stop", 0)),
        expired=int(counts.get("expired", 0)),
    )
