"""Failure injection on archived WNBA responses, with no endpoint calls."""

import gzip
import json
from pathlib import Path

import pytest
from wnba_stats_raw_scrape.tracking_retry import TRACKING, retry_tracking

GAME = "1022600001"


def capture(endpoint, game):
    return gzip.decompress(
        (Path(__file__).parent / "fixtures" / "retry" / f"{endpoint}-{game}.json.gz").read_bytes()
    )


@pytest.mark.parametrize("endpoint", TRACKING)
def test_timeout_and_empty_refresh_keep_previous_bytes(tmp_path, endpoint):
    gid = "1022600222" if endpoint == "boxscoreplayertrackv3" else "1022600077"
    p = tmp_path / "2026" / f"{gid}.json"
    before = capture(endpoint, gid)
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(before)

    def timeout():
        raise TimeoutError

    with pytest.raises(TimeoutError):
        retry_tracking(p, endpoint, gid, timeout)
    for raw in (before, capture(endpoint, GAME)):
        with pytest.raises((TypeError, ValueError)):
            retry_tracking(p, endpoint, gid, lambda raw=raw: json.loads(raw))
        assert p.read_bytes() == before
    assert list(p.parent.iterdir()) == [p]


@pytest.mark.parametrize("endpoint", TRACKING)
def test_recover_truncated_capture_only_with_complete_game(tmp_path, endpoint):
    p = tmp_path / "2026" / f"{GAME}.json"
    full = capture(endpoint, GAME)
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(full[:50])
    broken = json.loads(full)
    broken[TRACKING[endpoint]]["awayTeam"]["players"] = []
    with pytest.raises(ValueError):
        retry_tracking(p, endpoint, GAME, lambda: broken)
    assert p.read_bytes() == full[:50]
    retry_tracking(p, endpoint, GAME, lambda: json.loads(full))
    assert json.loads(p.read_bytes()) == json.loads(full)
    with pytest.raises(ValueError, match="nonempty"):
        retry_tracking(p, endpoint, GAME, lambda: pytest.fail("refetched populated file"))


def test_concurrent_fill_wins(tmp_path):
    endpoint = "boxscorematchupsv3"
    full = capture(endpoint, GAME)
    p = tmp_path / "2026" / f"{GAME}.json"
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(full[:40])

    def fill():
        p.write_bytes(full)
        return json.loads(full)

    with pytest.raises(ValueError, match="changed"):
        retry_tracking(p, endpoint, GAME, fill)
    assert p.read_bytes() == full


@pytest.mark.parametrize(
    "problem",
    [
        "missing_team",
        "wrong_opponent",
        "bad_clock",
        "seconds",
        "empty",
        "racing_writer",
        "duplicate",
    ],
)
def test_validate_first_write_and_retry(tmp_path, problem):
    ep = "boxscorematchupsv3"
    p = tmp_path / "new" / f"{GAME}.json"
    full = capture(ep, GAME)
    data = json.loads(full)
    box = data[TRACKING[ep]]
    home = box["homeTeam"]["players"]
    row = home[0]["matchups"][0]
    if problem == "missing_team":
        box["awayTeam"]["players"] = []
    elif problem == "wrong_opponent":
        row["personId"] = home[0]["personId"]
    elif problem in ("bad_clock", "seconds"):
        row["statistics"]["matchupMinutes"] = "?" if problem == "bad_clock" else "5:60"
    elif problem == "empty":
        data = {}
    elif problem == "duplicate":
        home.append(home[0])

    def fetch():
        if problem == "racing_writer":
            p.write_bytes(full)
        return data

    with pytest.raises((ValueError, FileNotFoundError, FileExistsError)):
        retry_tracking(p, ep, GAME, fetch)
    if problem == "racing_writer":
        assert p.read_bytes() == full
    else:
        assert not p.exists()
        retry_tracking(p, ep, GAME, lambda: json.loads(full))
        assert json.loads(p.read_bytes()) == json.loads(full)


def test_real_noncanonical_clock_stays_outside_the_store(tmp_path):
    game = "1022600003"
    ep = "boxscoredefensivev2"
    full = capture(ep, game)
    p = tmp_path / "2026" / f"{game}.json"
    assert b"5:60" in full
    with pytest.raises(ValueError, match="minutes"):
        retry_tracking(p, ep, game, lambda: json.loads(full))
    assert not p.exists()
    assert json.loads(
        (tmp_path / ".tracking-review" / f"{game}.tracking-review").read_bytes()
    ) == json.loads(full)


@pytest.mark.parametrize("identity", ["zero", "missing", "wrong_game", "populated"])
def test_retry_shell_with_unusable_ids(tmp_path, identity):
    ep = "boxscoredefensivev2"
    p = tmp_path / "season" / f"{GAME}.json"
    p.parent.mkdir()
    raw = capture(ep, GAME)
    saved = json.loads(raw)
    old = saved[TRACKING[ep]]
    if identity != "populated":
        old["homeTeam"] = old["awayTeam"] = None
    old["homeTeamId"] = old["awayTeamId"] = 0
    if identity == "missing":
        del old["homeTeamId"]
    if identity == "wrong_game":
        old["gameId"] = GAME + "1"
    before = json.dumps(saved).encode()
    p.write_bytes(before)
    if identity in ("wrong_game", "populated"):
        with pytest.raises(ValueError):
            retry_tracking(p, ep, GAME, lambda: pytest.fail("unsafe refresh"))
        assert p.read_bytes() == before
        return
    with pytest.raises(ValueError):
        retry_tracking(p, ep, GAME, lambda: saved)
    assert p.read_bytes() == before
    retry_tracking(p, ep, GAME, lambda: json.loads(raw))
    assert json.loads(p.read_bytes()) == json.loads(raw)
