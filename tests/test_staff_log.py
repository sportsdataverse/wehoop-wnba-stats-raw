"""The dated coaching staff log: kept by the season sweep, and complete in the store.

``commonteamroster`` lists today's staff only and a daily refresh replaces yesterday's
file, so ``coachingstafflog/{season}/{team}.json`` is the only record of a coach who left.
The shared engine (``sportsdataverse.scrape.stats.staff_log``) writes it. These tests hold
this repo's side: the pinned engine keeps the log for the WNBA, under the WNBA season.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from wnba_stats_raw_scrape._capture_runtime import LEAGUE_ID
from wnba_stats_raw_scrape.season_capture import capture_season

FIXTURES = Path(__file__).parent / "fixtures" / "staff_log"
STORE = Path(__file__).resolve().parents[1] / "wnba_stats" / "json"
LOS_ANGELES, NEW_YORK = "1611661320", "1611661313"
BEFORE, AFTER = "2026-10-31", "2026-12-23"


class _Stats:
    """The two endpoints a roster refresh needs. The signatures are what the engine reads."""

    @staticmethod
    def wnba_stats_leaguedashteamstats(
        season=None,
        season_type_all_star=None,
        measure_type_detailed_defense=None,
        per_mode_detailed=None,
        league_id=None,
    ): ...

    @staticmethod
    def wnba_stats_commonteamroster(season=None, team_id=None, league_id=None): ...


def _rows(payload: dict, table: str) -> list[dict]:
    (found,) = [t for t in payload["resultSets"] if t["name"] == table]
    return [dict(zip(found["headers"], row, strict=True)) for row in found["rowSet"]]


def _sweep(root: Path, date: str) -> list[str]:
    """One daily sweep of both teams, answered with the captures of ``date``."""
    messages: list[str] = []

    def fetch(endpoint: str, kwargs: dict) -> dict:
        if endpoint == "commonteamroster":
            return json.loads((FIXTURES / f"{kwargs['team_id']}_{date}.json").read_text("utf-8"))
        teams = [[int(LOS_ANGELES)], [int(NEW_YORK)]]
        return {"resultSets": [{"name": "Teams", "headers": ["TEAM_ID"], "rowSet": teams}]}

    capture_season(
        2026, root, fetch, _Stats, "wnba_stats", LEAGUE_ID, messages.append, refresh=True
    )
    return messages


def _log(root: Path, team: str) -> list[dict]:
    path = root / "coachingstafflog" / "2026" / f"{team}.json"
    return _rows(json.loads(path.read_text("utf-8")), "CoachingStaffLog")


def test_a_refresh_keeps_a_coach_the_new_roster_no_longer_lists(tmp_path: Path) -> None:
    assert _sweep(tmp_path, BEFORE) == []
    assert _sweep(tmp_path, AFTER) == []
    roster = tmp_path / "commonteamroster" / "2026" / f"{LOS_ANGELES}.json"
    listed = {r["COACH_NAME"] for r in _rows(json.loads(roster.read_text("utf-8")), "Coaches")}
    log = _log(tmp_path, LOS_ANGELES)
    assert "Lynne Roberts" not in listed
    assert [r["COACH_NAME"] for r in log if r["GONE_BY"]] == ["Lynne Roberts"]
    assert {r["COACH_NAME"] for r in log if not r["GONE_BY"]} == listed


def test_an_answer_without_any_coach_closes_nobody(tmp_path: Path) -> None:
    _sweep(tmp_path, BEFORE)
    _sweep(tmp_path, AFTER)
    log = _log(tmp_path, NEW_YORK)
    assert len(log) == 6
    assert not any(r["GONE_BY"] for r in log)


@pytest.mark.archive
def test_every_coach_in_a_logged_season_is_in_the_log() -> None:
    seasons = sorted(p for p in (STORE / "coachingstafflog").glob("*") if p.is_dir())
    assert seasons, "no season has a staff log"
    missing = []
    for season in seasons:
        for path in sorted((STORE / "commonteamroster" / season.name).glob("*.json")):
            coaches = _rows(json.loads(path.read_text("utf-8")), "Coaches")
            if not coaches:
                continue
            log_path = season / path.name
            log = (
                _rows(json.loads(log_path.read_text("utf-8")), "CoachingStaffLog")
                if log_path.exists()
                else []
            )
            known = {(r["COACH_ID"], r["COACH_TYPE"]) for r in log}
            missing += [
                (season.name, path.stem, c["COACH_NAME"], c["COACH_TYPE"])
                for c in coaches
                if (c["COACH_ID"], c["COACH_TYPE"]) not in known
            ]
    assert not missing
