import asyncio

import pytest

from main import MainApp


def test_second_instance_lock_is_refused_while_first_is_held(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = MainApp()
    second = MainApp()

    try:
        assert first._acquire_instance_lock() is not None
        assert second._acquire_instance_lock() is None
    finally:
        first._release_instance_lock()

    try:
        assert second._acquire_instance_lock() is not None
    finally:
        second._release_instance_lock()


def test_run_refuses_to_start_when_lock_is_held(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    holder = MainApp()
    assert holder._acquire_instance_lock() is not None
    try:
        with pytest.raises(SystemExit) as exc_info:
            asyncio.run(MainApp().run())
        assert exc_info.value.code == 2
    finally:
        holder._release_instance_lock()
