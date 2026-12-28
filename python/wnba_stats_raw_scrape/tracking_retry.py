"""Validate a fresh tracking response before replacing an empty game file."""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path

TRACKING = {
    "boxscorematchupsv3": "boxScoreMatchups",
    "boxscoredefensivev2": "boxScoreDefensive",
    "boxscoreplayertrackv3": "boxScorePlayerTrack",
}


def _teams(box: dict, gid: str) -> tuple[int, int]:
    ids = box.get("homeTeamId"), box.get("awayTeamId")
    if (
        box.get("gameId") != gid
        or ids[0] == ids[1]
        or any(type(x) is not int or x <= 0 for x in ids)
    ):
        raise ValueError("bad tracking identity")
    return ids


def _check_rows(endpoint: str, box: dict, teams: tuple[int, int]) -> None:
    seen = set()
    rosters = {}
    opponents = {}
    for side, team in zip(("homeTeam", "awayTeam"), teams, strict=True):
        data = box[side]
        rosters[side] = set()
        opponents[side] = set()
        players = data["players"]
        if (
            type(data["teamId"]) is not int
            or data["teamId"] != team
            or not isinstance(players, list)
            or not players
        ):
            raise ValueError("incomplete tracking side")
        for player in players:
            pid = player["personId"]
            if type(pid) is not int or pid <= 0 or pid in seen:
                raise ValueError("invalid tracking player")
            seen.add(pid)
            rosters[side].add(pid)
            rows = player["matchups"] if endpoint == "boxscorematchupsv3" else [player]
            if not isinstance(rows, list) or not rows:
                raise ValueError("missing matchup rows")
            for row in rows:
                key = "minutes" if endpoint == "boxscoreplayertrackv3" else "matchupMinutes"
                clock = row["statistics"][key]
                if endpoint == "boxscorematchupsv3":
                    opponents[side].add(row["personId"])
                if (
                    type(row["personId"]) is not int
                    or row["personId"] <= 0
                    or not isinstance(clock, str)
                    or not re.fullmatch(r"[0-9]+:[0-5][0-9]", clock)
                ):
                    raise ValueError("missing tracking player or minutes")

    if (
        not opponents["homeTeam"] <= rosters["awayTeam"]
        or not opponents["awayTeam"] <= rosters["homeTeam"]
    ):
        raise ValueError("matchup opponent missing from opposite side")


def retry_tracking(path: Path, endpoint: str, gid: str, fetch: Callable[[], dict]) -> None:
    """Stage a missing file or shell. Preserve changes observed during the fetch.

    New files use create-if-absent. As elsewhere in the store, replacement
    assumes one writer per game between the final check and atomic rename.
    """
    from sportsdataverse.nba.nba_possessions import _raw_store_path, _through_raw_store

    key = TRACKING[endpoint]
    try:
        before = path.read_bytes()
    except FileNotFoundError:
        before = None
    try:
        saved = json.loads(before or b"")
    except (UnicodeDecodeError, json.JSONDecodeError):
        # An interrupted write cannot supply a trusted pair of team IDs.
        expected = None
    else:
        old = saved[key]
        for side in ("homeTeam", "awayTeam"):
            team = old[side]
            if team is not None and (
                not isinstance(team, dict) or team.get("teamId") or team.get("players")
            ):
                raise ValueError("refusing to replace nonempty tracking data")

        if old.get("gameId") not in (None, "", gid):
            raise ValueError("saved shell belongs to another game")
        try:
            expected = _teams(old, gid)
        except ValueError:
            # Empty placeholders can have zero or absent top-level team IDs.
            # Only the incoming capture can establish a valid pair in that case.
            expected = None

    path.parent.mkdir(parents=True, exist_ok=True)
    # The bundle script archives whole numeric season directories. Stage
    # alongside them, never inside one, even for temporary downloads.
    staging = path.parent.parent / ".tracking-review"
    staging.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=staging) as tmp:
        _through_raw_store(endpoint, gid, fetch, store_dir=tmp, readonly=False)
        candidate = _raw_store_path(endpoint, gid, root=tmp)
        if candidate is None:
            raise ValueError("tracking store unavailable")
        box = json.loads(candidate.read_bytes())[key]
        teams = _teams(box, gid)
        if expected is not None and teams != expected:
            raise ValueError("tracking teams changed")
        try:
            _check_rows(endpoint, box, teams)
        except (KeyError, TypeError, ValueError) as error:
            # Keep anomalous player data (e.g. a provider 5:60 clock) locally
            # for review. Never promote it or replace a previous review sample.
            if any(
                isinstance(box.get(side), dict) and box[side].get("players")
                for side in ("homeTeam", "awayTeam")
            ):
                review = staging / (path.stem + ".tracking-review")
                try:
                    os.link(candidate, review)
                except FileExistsError:
                    pass
                logging.getLogger(__name__).warning(
                    "Tracking sample held for review at %s (%s)", review, error
                )
            raise
        if before is None:
            os.link(candidate, path)
            return
        if path.read_bytes() != before:
            raise ValueError("capture changed during retry")
        os.replace(candidate, path)
