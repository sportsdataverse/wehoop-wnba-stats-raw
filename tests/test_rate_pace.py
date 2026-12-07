"""``pace()`` (the env-only call-rate knob) and stage 01's ``--endpoints`` parse."""

from __future__ import annotations

import time

from wnba_stats_01_season_endpoints import _only_endpoints
from wnba_stats_raw_scrape import _capture_runtime as rt


def _two_calls() -> float:
    rt._last_call = 0.0
    rt.pace()
    t0 = time.monotonic()
    rt.pace()
    return time.monotonic() - t0


def test_unset_means_no_pacing(monkeypatch) -> None:
    monkeypatch.delenv("STATS_RATE_HITS", raising=False)
    monkeypatch.delenv("STATS_RATE_WINDOW", raising=False)
    assert _two_calls() < 0.05


def test_hits_per_window_spaces_calls(monkeypatch) -> None:
    monkeypatch.setenv("STATS_RATE_HITS", "2")
    monkeypatch.setenv("STATS_RATE_WINDOW", "0.4")
    assert _two_calls() >= 0.19


def test_endpoints_flag() -> None:
    assert _only_endpoints(["2025"]) is None
    assert _only_endpoints(["--endpoints=", "2025"]) == set()
    assert _only_endpoints(["--endpoints=gravityleaders, shotqualityleaders"]) == {"gravityleaders", "shotqualityleaders"}
