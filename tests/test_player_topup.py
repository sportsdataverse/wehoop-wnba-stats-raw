"""Stage 10's player-mode leaguegamelog top-up: skip, refresh, keep on failure or fewer rows, atomic write."""

from __future__ import annotations

import json
import sys

import pytest
import wnba_stats_10_leaguegamelog_player_topup as topup


def _payload(n: int) -> dict:
    return {"resultSets": [{"rowSet": [[i] for i in range(n)]}]}


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(topup, "STORE", tmp_path)
    monkeypatch.setattr(topup, "SEASON_TYPES", {"Regular Season": "regular-season_p"})
    monkeypatch.setattr(topup, "DELAY_S", 0.0)
    monkeypatch.setattr(topup, "RETRY_PAUSE_S", 0.0)
    monkeypatch.setattr(topup, "_proxy_provider", lambda: None)
    return tmp_path / "2026" / "regular-season_p.json"


def _run(monkeypatch, answer, *args: str) -> list[int]:
    calls: list[int] = []

    def fake(**_kw):
        calls.append(1)
        if isinstance(answer, Exception):
            raise answer
        return _payload(answer)

    monkeypatch.setattr(topup, "wnba_stats_leaguegamelog", fake)
    monkeypatch.setattr(sys, "argv", ["topup", *args, "2026"])
    assert topup.main() == 0
    return calls


def _held(path) -> int:
    return topup._rows(json.loads(path.read_text(encoding="utf-8")))


def test_an_existing_capture_is_skipped_without_refresh(store, monkeypatch) -> None:
    topup._write(store, _payload(5))
    assert _run(monkeypatch, 9) == [] and _held(store) == 5


def test_refresh_overwrites_with_a_fuller_capture(store, monkeypatch) -> None:
    topup._write(store, _payload(5))
    assert _run(monkeypatch, 9, "--refresh") == [1] and _held(store) == 9
    assert not list(store.parent.glob("*.tmp"))


@pytest.mark.parametrize("answer", [0, 3, TimeoutError("hung")])
def test_refresh_keeps_the_file_on_empty_short_or_failed_answers(
    store, monkeypatch, answer
) -> None:
    topup._write(store, _payload(5))
    assert _run(monkeypatch, answer, "--refresh") == [
        1
    ]  # one attempt on the daily path, never a retry loop
    assert _held(store) == 5


def test_a_missing_capture_retries_then_raises(store, monkeypatch) -> None:
    monkeypatch.setattr(topup, "RETRIES", 2)
    with pytest.raises(TimeoutError):
        _run(monkeypatch, TimeoutError("hung"), "--refresh")
    assert not store.exists()
