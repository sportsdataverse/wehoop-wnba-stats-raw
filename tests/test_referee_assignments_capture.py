"""Offline tests of the referee stage (python/wnba_stats_05_referee_assignments.py)."""

from __future__ import annotations

import datetime as dt
import json

import wnba_stats_05_referee_assignments as stage
from sportsdataverse.errors import AssetFetchError

DAY = dt.date(2026, 8, 12)


def _payload(n: int) -> dict:
    block = {"Table": {"rows": [{"game_id": f"10226002{i:02d}"} for i in range(n)]}}
    return {"nba": {"Table": {"rows": [{"game_id": "0022600001"}]}}, "gl": {}, "wnba": block}


def test_only_the_wnba_block_is_saved_and_a_thinner_answer_never_replaces_it(tmp_path) -> None:
    path = tmp_path / stage.ENDPOINT / "2026" / "2026-08-12.json"
    assert stage.save(DAY, _payload(0), tmp_path) == "empty" and not path.exists()
    assert stage.save(DAY, _payload(4), tmp_path) == "new"
    assert json.loads(path.read_text()) == {"wnba": _payload(4)["wnba"]}
    assert stage.save(DAY, _payload(4), tmp_path) == "same"
    assert stage.save(DAY, _payload(1), tmp_path) == "kept"
    assert stage.save(DAY, _payload(0), tmp_path) == "kept"
    assert stage.save(DAY, _payload(3), tmp_path) == "changed"
    assert stage._games(json.loads(path.read_text())) == 3


def test_a_blocked_proxy_is_retried_and_a_dead_day_fails_without_its_login(
    tmp_path, capsys
) -> None:
    calls = []

    def fetch(day):
        calls.append(day)
        if day == DAY and len(calls) < 3:
            raise AssetFetchError("403 via http://user:secret@1.2.3.4:80")
        if day != DAY:
            return {"wnba": None}  # not the shape the feed serves
        return _payload(2)

    counts = stage.capture([DAY, DAY + dt.timedelta(days=1)], tmp_path, fetch)
    assert counts == {"new": 1, "failed": 1} and len(calls) == 6
    assert "secret" not in capsys.readouterr().out
