import time
from collections.abc import Callable
from pathlib import Path
from typing import Any


def artifact_fingerprint(directory: Path | None, filename: str) -> tuple[str, float | None]:
    if directory is None:
        return ("", None)
    target = directory / filename if filename else directory
    try:
        mtime = target.stat().st_mtime
    except OSError:
        mtime = None
    return (str(directory), mtime)


class ArtifactCache:
    def __init__(
        self,
        refresh_seconds: float = 300,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if refresh_seconds < 0:
            raise ValueError("artifact refresh seconds must be non-negative")
        self._refresh_seconds = float(refresh_seconds)
        self._clock = clock
        self._values: dict[Any, Any] = {}
        self._fingerprints: dict[Any, Any] = {}
        self._expires: dict[Any, float] = {}

    def get(
        self,
        key: Any,
        loader: Callable[[], Any],
        fingerprint: Any,
        clock: Callable[[], float] | None = None,
    ) -> Any:
        now = (clock or self._clock)()
        if key in self._values:
            value = self._values[key]
            if value is None:
                if now < self._expires[key]:
                    return None
            elif self._fingerprints.get(key) == fingerprint:
                return value
        value = loader()
        self._values[key] = value
        self._fingerprints[key] = fingerprint
        self._expires[key] = now + self._refresh_seconds
        return value
