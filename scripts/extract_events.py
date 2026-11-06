import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.event_extractor import EventExtractor
from analysis.llm_client import LlmClient
from common.constants import SYMBOLS
from config.settings import ConfigManager, SecretsManager
from data.data_provider import MarketDataProvider

DEFAULT_CURRENCIES = ["BTC", "ETH"]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch news once and extract structured market events."
    )
    parser.add_argument("--currencies", default=",".join(DEFAULT_CURRENCIES))
    parser.add_argument("--kind", default="news")
    parser.add_argument("--store", default="runs/llm_events.db")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    config = ConfigManager()
    client = LlmClient(SecretsManager(), config)
    if not client.available:
        print("LLM client unavailable: llm_enabled is false or ANTHROPIC_API_KEY is absent")
        return 2
    currencies = [
        item.strip().upper() for item in args.currencies.split(",") if item.strip()
    ]
    provider = MarketDataProvider()
    await provider.initialize()
    items: list[dict] = []
    try:
        fetcher = getattr(provider, "news_fetcher", None)
        if fetcher is not None:
            items = await fetcher.fetch_news(currencies, args.kind or None)
    except Exception as exc:
        print(f"news fetch failed: {exc}")
    finally:
        await provider.close()
    if not items:
        print("no news items returned")
        return 1
    extractor = EventExtractor(client, config, list(SYMBOLS), args.store)
    stored = await extractor.extract(items)
    print(f"items: {len(items)}")
    print(f"events stored: {stored}")
    return 0


def main() -> int:
    args = _parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
