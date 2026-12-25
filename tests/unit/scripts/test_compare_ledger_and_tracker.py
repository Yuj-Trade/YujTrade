import asyncio
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from domain.performance import ResolutionRecord
from scripts.compare_ledger_and_tracker import main
from trading.ledger import PaperLedger

_ROOT = Path(__file__).resolve().parents[3]
PRICED_COUNT = 30


def _record(
    signal_id: str,
    exit_reason: str,
    exit_price: float | None,
    created_at: datetime | None = None,
) -> ResolutionRecord:
    created = created_at or datetime(2026, 10, 1, 10, tzinfo=UTC)
    return ResolutionRecord(
        signal_id=signal_id,
        symbol="BTC/USDT",
        timeframe="1h",
        side="buy",
        entry=100.0,
        stop=90.0,
        target=120.0,
        created_at=created,
        exit_at=created.replace(hour=14) if exit_reason != "no_data" else None,
        exit_price=exit_price,
        exit_reason=exit_reason,
        candles_used=4,
        resolver_version="paper-resolution-v1",
    )


async def _seed(ledger_path: Path) -> None:
    ledger = PaperLedger(ledger_path)
    for index in range(PRICED_COUNT):
        await ledger.record_resolution(_record(f"sig-{index}", "target", 120.0))
    await ledger.record_resolution(_record("sig-nd", "no_data", None))


def _write_tracker(path: Path) -> None:
    history = {f"sig-{index}": {"outcome": True, "details": {}} for index in range(PRICED_COUNT)}
    history["sig-nd"] = {"outcome": None, "details": {"resolution_status": "no_data"}}
    history["sig-pending"] = {"outcome": None, "details": {}}
    path.write_text(json.dumps(history), encoding="utf-8")


def _run(
    monkeypatch,
    ledger: Path,
    tracker: Path,
    snapshot: Path,
    since: str | None = None,
) -> None:
    args = [
        "compare_ledger_and_tracker.py",
        "--ledger",
        str(ledger),
        "--tracker",
        str(tracker),
        "--snapshot",
        str(snapshot),
    ]
    if since is not None:
        args.extend(["--since", since])
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.chdir(_ROOT)
    main()


def test_the_comparison_accepts_a_consistent_ledger_and_tracker(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    _write_tracker(tracker)

    _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert f"ledger rows: {PRICED_COUNT + 1} (priced {PRICED_COUNT}, no_data 1)" in output
    assert "OK: the ledger and the tracker agree" in output


def test_the_comparison_reports_a_missing_tracker_resolution(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    tracker.write_text(json.dumps({}), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert "FAIL: the tracker holds 0 resolved signals" in output


def test_the_comparison_reports_a_high_no_data_ratio(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    _write_tracker(tracker)
    connection = sqlite3.connect(ledger)
    try:
        for index in range(20):
            connection.execute(
                "INSERT INTO signal_resolutions(signal_id, symbol, timeframe, side, entry, stop, "
                "target, created_at_utc, exit_at_utc, exit_price, exit_reason, candles_used, "
                "resolver_version, recorded_at_utc) VALUES (?, 'BTC/USDT', '1h', 'buy', 100, 90, "
                "120, '2026-10-01T10:00:00.000000+00:00', NULL, NULL, 'no_data', 0, 'v1', "
                "'2026-10-01T10:00:00.000000+00:00')",
                (f"sig-nd-{index}",),
            )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert "the no_data ratio is" in output
    assert "above the 5% limit" in output


def test_the_comparison_detects_a_shrinking_ledger(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    _write_tracker(tracker)
    snapshot.write_text(json.dumps({"rows": 99}), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert "the ledger row count fell from 99 to" in output
    assert "must never be pruned" in output


def test_the_comparison_reports_no_evidence_for_a_missing_ledger(tmp_path, monkeypatch, capsys):
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    tracker.write_text(json.dumps({}), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, tmp_path / "missing.db", tracker, snapshot)

    output = capsys.readouterr().out
    assert "ledger rows: 0" in output
    assert "no evidence" in output
    assert "OK:" not in output


def test_the_comparison_rejects_an_empty_ledger_with_tracker_resolutions(
    tmp_path, monkeypatch, capsys
):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"

    async def _initialize() -> None:
        await PaperLedger(ledger).initialize()

    asyncio.run(_initialize())
    _write_tracker(tracker)

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert f"the tracker holds {PRICED_COUNT} resolved signals" in output
    assert "missing from the ledger" in output


def test_the_comparison_reports_a_missing_ledger_with_tracker_resolutions(
    tmp_path, monkeypatch, capsys
):
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    _write_tracker(tracker)

    with pytest.raises(SystemExit):
        _run(monkeypatch, tmp_path / "missing.db", tracker, snapshot)

    output = capsys.readouterr().out
    assert f"the tracker holds {PRICED_COUNT} resolved signals but the ledger holds 0" in output


def test_the_comparison_rejects_excess_tracker_resolutions(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    history = {
        f"sig-{index}": {
            "outcome": True,
            "details": {"resolved_at": "2026-10-01T15:00:00+00:00"},
        }
        for index in range(PRICED_COUNT)
    }
    history["sig-extra"] = {
        "outcome": True,
        "details": {"resolved_at": "2026-10-01T15:00:00+00:00"},
    }
    history["sig-nd"] = {
        "outcome": None,
        "details": {
            "resolution_status": "no_data",
            "resolved_at": "2026-10-01T15:00:00+00:00",
        },
    }
    tracker.write_text(json.dumps(history), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert f"the tracker holds {PRICED_COUNT + 1} resolved signals" in output


def test_the_comparison_reports_a_no_data_count_mismatch(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    history = {
        f"sig-{index}": {
            "outcome": True,
            "details": {"resolved_at": "2026-10-01T15:00:00+00:00"},
        }
        for index in range(PRICED_COUNT)
    }
    history["sig-missing-nd"] = {
        "outcome": None,
        "details": {},
    }
    tracker.write_text(json.dumps(history), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert "the tracker holds 0 no_data signals but the ledger holds 1 no_data row" in output


def test_the_comparison_filters_ledger_and_tracker_by_since(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    old_created = datetime(2026, 10, 1, 10, tzinfo=UTC)
    new_created = datetime(2026, 10, 5, 10, tzinfo=UTC)

    async def _seed_window() -> None:
        paper_ledger = PaperLedger(ledger)
        await paper_ledger.record_resolution(_record("sig-old", "target", 120.0, old_created))
        for index in range(20):
            await paper_ledger.record_resolution(
                _record(f"sig-new-{index}", "target", 120.0, new_created)
            )
        await paper_ledger.record_resolution(_record("sig-nd-new", "no_data", None, new_created))

    asyncio.run(_seed_window())
    history = {
        "sig-old": {
            "outcome": True,
            "details": {
                "created_at": old_created.isoformat(),
                "resolved_at": "2026-10-01T15:00:00+00:00",
            },
        },
        "sig-nd-new": {
            "outcome": None,
            "details": {
                "created_at": new_created.isoformat(),
                "resolution_status": "no_data",
                "resolved_at": "2026-10-05T16:00:00+00:00",
            },
        },
        "sig-pending-new": {
            "outcome": None,
            "details": {"created_at": new_created.isoformat()},
        },
    }
    for index in range(20):
        history[f"sig-new-{index}"] = {
            "outcome": True,
            "details": {
                "created_at": new_created.isoformat(),
                "resolved_at": "2026-10-05T15:00:00+00:00",
            },
        }
    tracker.write_text(json.dumps(history), encoding="utf-8")

    _run(monkeypatch, ledger, tracker, snapshot, since="2026-10-05T00:00:00+00:00")

    output = capsys.readouterr().out
    assert "ledger rows: 21 (priced 20, no_data 1)" in output
    assert "tracker entries: 22 (resolved 20, pending 2, no_data 1)" in output
    assert "OK: the ledger and the tracker agree" in output


def test_the_comparison_tracks_total_ledger_rows_with_a_window(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    old_created = datetime(2026, 10, 1, 10, tzinfo=UTC)
    new_created = datetime(2026, 10, 5, 10, tzinfo=UTC)

    async def _seed_window() -> None:
        paper_ledger = PaperLedger(ledger)
        await paper_ledger.record_resolution(_record("sig-old", "target", 120.0, old_created))
        await paper_ledger.record_resolution(_record("sig-new", "target", 120.0, new_created))

    asyncio.run(_seed_window())
    tracker.write_text(
        json.dumps(
            {
                "sig-new": {
                    "outcome": True,
                    "details": {"resolved_at": "2026-10-05T15:00:00+00:00"},
                }
            }
        ),
        encoding="utf-8",
    )
    snapshot.write_text(json.dumps({"rows": 1}), encoding="utf-8")

    _run(monkeypatch, ledger, tracker, snapshot, since="2026-10-05T00:00:00+00:00")

    output = capsys.readouterr().out
    assert "ledger row count: 2 (previous snapshot 1)" in output
    assert json.loads(snapshot.read_text(encoding="utf-8")) == {"rows": 2}


def test_the_comparison_requires_matching_signal_ids(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    history = {f"sig-{index}": {"outcome": True, "details": {}} for index in range(1, PRICED_COUNT)}
    history["sig-extra"] = {"outcome": True, "details": {}}
    history["sig-nd"] = {
        "outcome": None,
        "details": {"resolution_status": "no_data"},
    }
    tracker.write_text(json.dumps(history), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert "missing from the ledger: sig-extra" in output
    assert "missing from the tracker: sig-0" in output


def test_the_comparison_requires_matching_no_data_signal_ids(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    history = {f"sig-{index}": {"outcome": True, "details": {}} for index in range(PRICED_COUNT)}
    history["sig-nd-other"] = {
        "outcome": None,
        "details": {"resolution_status": "no_data"},
    }
    tracker.write_text(json.dumps(history), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    output = capsys.readouterr().out
    assert "missing from the ledger: sig-nd-other" in output
    assert "missing from the tracker: sig-nd" in output


def test_the_comparison_ignores_pre_window_ids_on_both_sides(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    old_created = datetime(2026, 10, 1, 10, tzinfo=UTC)
    new_created = datetime(2026, 10, 5, 10, tzinfo=UTC)

    async def _seed_window() -> None:
        paper_ledger = PaperLedger(ledger)
        await paper_ledger.record_resolution(
            _record("sig-old-ledger", "target", 120.0, old_created)
        )
        await paper_ledger.record_resolution(_record("sig-new", "target", 120.0, new_created))

    asyncio.run(_seed_window())
    tracker.write_text(
        json.dumps(
            {
                "sig-old-tracker": {
                    "outcome": True,
                    "details": {
                        "created_at": old_created.isoformat(),
                        "resolved_at": "2026-10-01T15:00:00+00:00",
                    },
                },
                "sig-new": {
                    "outcome": True,
                    "details": {
                        "created_at": new_created.isoformat(),
                        "resolved_at": "2026-10-05T15:00:00+00:00",
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    _run(monkeypatch, ledger, tracker, snapshot, since="2026-10-05T00:00:00+00:00")

    output = capsys.readouterr().out
    assert "ledger rows: 1 (priced 1, no_data 0)" in output
    assert "tracker entries: 1 (resolved 1, pending 0, no_data 0)" in output
    assert "OK: the ledger and the tracker agree" in output


def test_the_comparison_reports_no_evidence_for_an_idle_window(tmp_path, monkeypatch, capsys):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    old_created = datetime(2026, 10, 1, 10, tzinfo=UTC)

    async def _seed_old() -> None:
        await PaperLedger(ledger).record_resolution(
            _record("sig-old", "target", 120.0, old_created)
        )

    asyncio.run(_seed_old())
    tracker.write_text(
        json.dumps(
            {
                "sig-old": {
                    "outcome": True,
                    "details": {
                        "created_at": old_created.isoformat(),
                        "resolved_at": "2026-10-01T15:00:00+00:00",
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot, since="2026-10-05T00:00:00+00:00")

    output = capsys.readouterr().out
    assert "no evidence" in output
    assert "OK:" not in output


def test_the_comparison_does_not_advance_snapshot_on_failure(tmp_path, monkeypatch):
    ledger = tmp_path / "paper_ledger.db"
    tracker = tmp_path / "signal_history.json"
    snapshot = tmp_path / "ledger_row_count.json"
    asyncio.run(_seed(ledger))
    _write_tracker(tracker)
    snapshot.write_text(json.dumps({"rows": 99}), encoding="utf-8")

    with pytest.raises(SystemExit):
        _run(monkeypatch, ledger, tracker, snapshot)

    assert json.loads(snapshot.read_text(encoding="utf-8")) == {"rows": 99}
