import asyncio
import threading
import time
from collections import deque
from datetime import UTC, datetime
from typing import Any

from config.logger import logger

TRANSIENT_ERRORS: tuple[type[BaseException], ...] = ()


def _transient_errors() -> tuple[type[BaseException], ...]:
    global TRANSIENT_ERRORS
    if TRANSIENT_ERRORS:
        return TRANSIENT_ERRORS
    try:
        import anthropic

        TRANSIENT_ERRORS = (
            anthropic.APIConnectionError,
            anthropic.APITimeoutError,
            anthropic.InternalServerError,
            anthropic.RateLimitError,
        )
    except Exception:
        TRANSIENT_ERRORS = ()
    return TRANSIENT_ERRORS


def _client_class() -> Any:
    import anthropic

    return anthropic.Anthropic


class LlmClient:
    def __init__(self, secrets: Any, config: Any) -> None:
        self.enabled = bool(config.get("llm_enabled", False))
        self.model = str(config.get("llm_model", "claude-opus-5-5"))
        self.timeout = float(config.get("llm_timeout_seconds", 60))
        self.max_calls_per_hour = int(config.get("llm_max_calls_per_hour", 20))
        self.daily_token_budget = int(config.get("llm_daily_token_budget", 500000))
        self.prompt_version = str(config.get("llm_prompt_version", "v1"))
        self.api_key = ""
        if secrets is not None:
            try:
                self.api_key = str(secrets.get_secret("ANTHROPIC_API_KEY", default="") or "")
            except Exception as exc:
                logger.warning(f"LLM key lookup failed: {exc}")
        self._client: Any = None
        self._budget_lock = threading.Lock()
        self._calls: deque[float] = deque()
        self._day = datetime.now(UTC).date()
        self._tokens_today = 0
        self._disabled_reason = ""
        if not self.enabled:
            self._disabled_reason = "llm_enabled is false"
        elif not self.api_key:
            self._disabled_reason = "ANTHROPIC_API_KEY is absent"
        else:
            try:
                self._client = _client_class()(
                    api_key=self.api_key, timeout=self.timeout, max_retries=0
                )
            except Exception as exc:
                self._disabled_reason = f"anthropic client unavailable: {exc}"
                self._client = None
        self.api_key = ""

    @property
    def available(self) -> bool:
        return self._client is not None

    def _roll_day(self) -> None:
        today = datetime.now(UTC).date()
        if today != self._day:
            self._day = today
            self._tokens_today = 0

    def _budget_left_locked(self) -> bool:
        self._roll_day()
        while self._calls and self._calls[0] < time.monotonic() - 3600.0:
            self._calls.popleft()
        if len(self._calls) >= self.max_calls_per_hour:
            return False
        return self._tokens_today < self.daily_token_budget

    def _note_usage(self, usage: Any) -> None:
        with self._budget_lock:
            self._roll_day()
            total = 0
            if usage is not None:
                total = int(getattr(usage, "input_tokens", 0) or 0) + int(
                    getattr(usage, "output_tokens", 0) or 0
                )
            self._tokens_today += total

    def call_tool(
        self,
        system: str,
        user_text: str,
        tool: dict[str, Any],
        max_tokens: int = 1024,
    ) -> dict[str, Any] | None:
        if self._client is None:
            logger.debug(f"LLM call skipped: {self._disabled_reason}")
            return None
        with self._budget_lock:
            if not self._budget_left_locked():
                logger.warning("LLM call refused: hourly or daily budget exhausted")
                return None
            self._calls.append(time.monotonic())
        attempts = 3
        for attempt in range(attempts):
            try:
                response = self._client.messages.create(
                    model=self.model,
                    max_tokens=int(max_tokens),
                    system=system,
                    messages=[{"role": "user", "content": user_text}],
                    tools=[tool],
                )
                self._note_usage(getattr(response, "usage", None))
                return _tool_input(response)
            except _transient_errors() as exc:
                logger.warning(f"LLM call failed (attempt {attempt + 1}): {exc}")
                if attempt == attempts - 1:
                    return None
            except Exception as exc:
                logger.warning(f"LLM call failed: {exc}")
                return None
        return None

    async def call_tool_async(
        self,
        system: str,
        user_text: str,
        tool: dict[str, Any],
        max_tokens: int = 1024,
    ) -> dict[str, Any] | None:
        return await asyncio.to_thread(self.call_tool, system, user_text, tool, max_tokens)


def _tool_input(response: Any) -> dict[str, Any] | None:
    content = getattr(response, "content", None) or []
    for block in content:
        if getattr(block, "type", None) == "tool_use":
            payload = getattr(block, "input", None)
            return dict(payload) if isinstance(payload, dict) else None
    return None
