"""Stage 10's player-mode leaguegamelog top-up: skip, refresh, keep on failure or a staler answer, atomic write."""

from __future__ import annotations

import json
import os
import sys

import pytest
import wnba_stats_10_leaguegamelog_player_topup as topup

H = ["GAME_ID", "GAME_DATE", "PTS"]


def _payload(n: int, pts: int = 10) -> dict:
    """n player rows over games 1..n, one a day from Jun 1."""
    return {
        "resultSets": [
            {
                "headers": H,
                "rowSet": [[f"10226{i:05d}", f"2026-06-{i:02d}", pts] for i in range(1, n + 1)],
            }
        ]
    }


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(topup, "STORE", tmp_path)
    monkeypatch.setattr(topup, "SEASON_TYPES", {"Regular Season": "regular-season_p"})
    monkeypatch.setattr(topup, "DELAY_S", 0.0)
    monkeypatch.setattr(topup, "RETRY_PAUSE_S", 0.0)
    monkeypatch.setattr(topup, "_proxy_provider", lambda: None)
    return tmp_path / "2026" / "regular-season_p.json"


def _run(monkeypatch, answer, *args: str, calls: list | None = None) -> list[int]:
    calls = [] if calls is None else calls

    def fake(**_kw):
        calls.append(1)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, dict) else _payload(answer)

    monkeypatch.setattr(topup, "wnba_stats_leaguegamelog", fake)
    monkeypatch.setattr(sys, "argv", ["topup", *args, "2026"])
    assert topup.main() == 0
    return calls


def _held(path) -> int:
    return len(topup._games(json.loads(path.read_text(encoding="utf-8"))))


def test_an_existing_capture_is_skipped_without_refresh(store, monkeypatch) -> None:
    topup._write(store, _payload(5))
    assert _run(monkeypatch, 9) == [] and _held(store) == 5


def test_refresh_overwrites_with_a_fresher_capture(store, monkeypatch) -> None:
    topup._write(store, _payload(5))
    assert _run(monkeypatch, 9, "--refresh") == [1] and _held(store) == 9
    assert not list(store.parent.glob("*.tmp"))


def test_refresh_writes_a_correction_that_drops_rows_within_the_same_games(
    store, monkeypatch
) -> None:
    topup._write(store, _payload(5))
    fixed = _payload(5, pts=12)
    fixed["resultSets"][0]["rowSet"].pop(
        2
    )  # a row removed from game 3, which game 3's other lines still hold
    fixed["resultSets"][0]["rowSet"].append(["1022600003", "2026-06-03", 1])
    _run(monkeypatch, fixed, "--refresh")
    assert json.loads(store.read_text(encoding="utf-8")) == fixed


@pytest.mark.parametrize("answer", [0, 3, TimeoutError("hung"), ConnectionError("reset")])
def test_refresh_keeps_the_file_on_empty_staler_or_failed_answers(
    store, monkeypatch, capsys, answer
) -> None:
    topup._write(store, _payload(5))
    assert _run(monkeypatch, answer, "--refresh") == [
        1
    ]  # one attempt on the daily path, never a retry loop
    assert _held(store) == 5
    if answer != 0:
        assert "::warning::KEPT" in capsys.readouterr().out


@pytest.mark.parametrize(
    "bug", [TypeError("unexpected keyword"), {"resultSet": []}, {"resultSets": [{"rowSet": [[1]]}]}]
)
def test_a_coding_or_shape_error_raises_even_on_refresh(store, monkeypatch, bug) -> None:
    topup._write(store, _payload(5))
    with pytest.raises((TypeError, ValueError)):
        _run(monkeypatch, bug, "--refresh")
    assert _held(store) == 5


def test_a_missing_capture_retries_then_raises(store, monkeypatch) -> None:
    monkeypatch.setattr(topup, "RETRIES", 3)
    calls: list[int] = []
    with pytest.raises(TimeoutError):
        _run(monkeypatch, TimeoutError("hung"), "--refresh", calls=calls)
    assert len(calls) == 3 and not store.exists()


def test_an_unreadable_capture_is_overwritten(store, monkeypatch) -> None:
    store.parent.mkdir(parents=True)
    store.write_text('{"resultSets": [', encoding="utf-8")
    _run(monkeypatch, 4, "--refresh")
    assert _held(store) == 4


def test_a_failed_replace_keeps_the_old_file_and_no_temp_file(store, monkeypatch) -> None:
    topup._write(store, _payload(5))

    def locked(*_a):
        raise PermissionError("held by a scanner")

    monkeypatch.setattr(os, "replace", locked)
    _run(monkeypatch, 9, "--refresh")
    assert _held(store) == 5 and not list(store.parent.glob("*.tmp"))
