import threading
import time
from types import SimpleNamespace

from analysis.llm_client import LlmClient


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _Secrets:
    def get_secret(self, name, default=""):
        return "test-key"


class _FakeMessages:
    def __init__(self):
        self.count = 0
        self._lock = threading.Lock()

    def create(self, **kwargs):
        with self._lock:
            self.count += 1
        time.sleep(0.002)
        return SimpleNamespace(
            content=[SimpleNamespace(type="tool_use", input={"ok": True})],
            usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        )


def _client(max_calls=20):
    client = LlmClient(
        _Secrets(),
        _Config(
            {
                "llm_enabled": True,
                "llm_model": "test-model",
                "llm_timeout_seconds": 5,
                "llm_max_calls_per_hour": max_calls,
                "llm_daily_token_budget": 500000,
                "llm_prompt_version": "v1",
            }
        ),
    )
    fake = _FakeMessages()
    client._client = SimpleNamespace(messages=fake)
    return client, fake


def test_budget_lock_blocks_callers_until_released():
    client, fake = _client()
    assert client._budget_lock.acquire(blocking=False)
    result = []
    worker = threading.Thread(
        target=lambda: result.append(client.call_tool("system", "user", {}, 16)), daemon=True
    )
    worker.start()
    worker.join(timeout=0.3)
    assert worker.is_alive()
    assert fake.count == 0
    client._budget_lock.release()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert result == [{"ok": True}]
    assert fake.count == 1


def test_hourly_budget_is_enforced_across_threads():
    client, fake = _client(max_calls=20)
    barrier = threading.Barrier(50)
    results = []

    def worker():
        barrier.wait(timeout=5)
        results.append(client.call_tool("system", "user", {}, 16))

    threads = [threading.Thread(target=worker) for _ in range(50)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert fake.count == 20
    assert sum(1 for item in results if item == {"ok": True}) == 20
    assert sum(1 for item in results if item is None) == 30
