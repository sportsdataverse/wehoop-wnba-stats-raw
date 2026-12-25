"""Tests for the per-endpoint season floor."""

from __future__ import annotations

from wnba_stats_raw_scrape._capture_runtime import ENDPOINT_MIN_SEASON, _skip_endpoint


def test_gamerotation_is_skipped_below_the_floor() -> None:
    assert _skip_endpoint("gamerotation", 2015)
    assert _skip_endpoint("gamerotation", 1997)


def test_gamerotation_runs_at_and_above_the_floor() -> None:
    floor = ENDPOINT_MIN_SEASON["gamerotation"]
    assert not _skip_endpoint("gamerotation", floor)
    assert not _skip_endpoint("gamerotation", floor + 5)


def test_other_endpoints_are_never_skipped() -> None:
    for season in (1997, 2015, 2026):
        assert not _skip_endpoint("playbyplayv3", season)
        assert not _skip_endpoint("boxscoretraditionalv3", season)


def test_wnba_measured_floors() -> None:
    """Rows-measured (archive scan 2026-08-02): tracking-provider era starts
    2023 for ptdefend/seasonmatchups; game-log rows begin 2018. All are genuine
    no-data eras -- the WNBA single-year season format was always correct."""
    for ep, floor in (
        ("leaguedashptdefend", 2023),
        ("leagueseasonmatchups", 2023),
        ("playergamelogs", 2018),
        ("teamgamelogs", 2000),
    ):
        assert _skip_endpoint(ep, floor - 1), f"{ep} must skip below {floor}"
        assert not _skip_endpoint(ep, floor), f"{ep} must sweep at {floor}"


def test_inside_the_game_floors() -> None:
    """WNBA shot quality and gravity answer for 2025 and 2026; 2024 is HTTP 500
    (probed 2026-12-07). WNBA seasons are calendar years."""
    for ep in ("shotqualityleaders", "gravityleaders"):
        assert _skip_endpoint(ep, 2024)
        assert not _skip_endpoint(ep, 2025)


def test_matchup_and_defense_box_floors() -> None:
    """Every stored file before 2023 is an empty envelope; 161 of 260 games of
    2023 have rows (counted in the store 2026-12-25)."""
    for ep in ("boxscorematchupsv3", "boxscoredefensivev2"):
        assert _skip_endpoint(ep, 2022)
        assert not _skip_endpoint(ep, 2023)
