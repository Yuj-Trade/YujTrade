"""The reserved intrabar price port and its null implementation (P9)."""

import ast
import asyncio
import subprocess
from pathlib import Path

import pytest

from application.outcome_ports import IntrabarPriceFeed
from data.intrabar_feed import NullIntrabarPriceFeed

ROOT = Path(__file__).resolve().parents[3]


def test_the_null_feed_returns_none():
    feed = NullIntrabarPriceFeed()

    assert asyncio.run(feed.last_price("BTC/USDT")) is None


def test_the_null_feed_conforms_to_the_protocol():
    feed: IntrabarPriceFeed = NullIntrabarPriceFeed()

    assert isinstance(feed, IntrabarPriceFeed)


def test_the_protocol_is_runtime_checkable():
    assert getattr(IntrabarPriceFeed, "_is_runtime_protocol", False) is True


@pytest.mark.parametrize("symbol", ["BTC/USDT", "ETH/USDT", "", "UNKNOWN/PAIR"])
async def test_null_feed_returns_none_for_any_symbol(symbol):
    feed = NullIntrabarPriceFeed()

    assert await feed.last_price(symbol) is None


def test_null_feed_is_referenced_by_no_production_module():
    offenders = []
    listed = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "*.py"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    for name in listed:
        if name.startswith(("tests/", "skills/", "copyfile/", "Main/")):
            continue
        if name == "data/intrabar_feed.py":
            continue
        tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and any(
                alias.name == "NullIntrabarPriceFeed" for alias in node.names
            ):
                offenders.append(name)
            elif isinstance(node, ast.Name) and node.id == "NullIntrabarPriceFeed":
                offenders.append(name)
    assert offenders == []
