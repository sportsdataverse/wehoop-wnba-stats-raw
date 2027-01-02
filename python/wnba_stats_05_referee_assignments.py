#!/usr/bin/env python
"""Save the WNBA's referee assignments, one JSON per game date.

Source: **official.nba.com, never stats.wnba.com.** The league office lists the day's crews for
the NBA, the G League and the WNBA in one payload; the fetch and its checks live in sdv-py
(``sportsdataverse.nba.nba_referee_assignments``). This stage keeps the WNBA's part only. The NBA
twin (hoopR-nba-stats-raw stage 08) saves the whole payload, but its daily run skips August and
September, when the WNBA plays.

Layout (season = the calendar year)::

    wnba_stats/json/official_nba_referee_assignments/{YYYY}/{YYYY-MM-DD}.json
    {"wnba": {...}}      # the league's block as served

- A run asks for the last 7 finished US Eastern days, one request each, so a missed night heals
  itself. A range asks for those days instead. The feed has the WNBA from 2018.
- A day without a WNBA game gets no file. A stored day is rewritten only when it changed, and
  never by an answer with under half its games.
- Requests go through the ``PROXY_*`` pool when it is set: the site refuses datacenter IPs.
- Exit 1 when a day failed. Each day is tried on up to three proxies.

    python python/wnba_stats_05_referee_assignments.py                         # the last 7 days
    python python/wnba_stats_05_referee_assignments.py 2026-05-01:2026-10-31

Env: ``OFFICIAL_NBA_DELAY`` seconds between requests (default 2); the store root follows
``resolve_store()``.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wnba_stats_04_injury_report import _dates, _today_et, _write_atomic  # noqa: E402
from wnba_stats_raw_scrape._capture_runtime import resolve_store  # noqa: E402

ENDPOINT = "official_nba_referee_assignments"
PROXY_TRIES = 3


def _games(doc: dict) -> int:
    return len(doc["wnba"]["Table"]["rows"])


def save(day: dt.date, payload: dict, store: Path) -> str:
    """Write one day's WNBA block; say what happened (new, changed, same, kept or empty)."""
    doc = {"wnba": payload["wnba"]}
    path = store / ENDPOINT / str(day.year) / f"{day}.json"
    stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if stored is not None and 2 * _games(doc) < _games(stored):
        return "kept"
    if not _games(doc):
        return "empty"
    if stored == doc:
        return "same"
    _write_atomic(path, json.dumps(doc, separators=(",", ":")).encode())
    return "new" if stored is None else "changed"


def capture(days: list[dt.date], store: Path, fetch: Callable[[dt.date], dict]) -> dict[str, int]:
    from sportsdataverse.errors import AssetFetchError, NoDataError

    counts: dict[str, int] = {}
    for day in days:
        for attempt in range(1, PROXY_TRIES + 1):
            try:
                result = save(day, fetch(day), store)
                break
            except (AssetFetchError, NoDataError, ValueError, KeyError, TypeError) as exc:
                result = "failed"
                message = re.sub(r"//[^/@\s]+@", "//", str(exc))  # never log a proxy login
                print(f"{day} attempt {attempt}: {type(exc).__name__} {message}", flush=True)
        counts[result] = counts.get(result, 0) + 1
    return counts


def main(argv: list[str]) -> int:
    from sportsdataverse.nba import nba_referee_assignments
    from sportsdataverse.scrape.stats.proxy import RoundRobin, load_proxies

    pool = RoundRobin(load_proxies())  # empty pool -> next() is None -> direct
    delay = float(os.environ.get("OFFICIAL_NBA_DELAY", "2"))

    def fetch(day: dt.date) -> dict:
        time.sleep(delay)
        url = pool.next()
        return nba_referee_assignments(
            day, raw=True, proxy={"http": url, "https": url} if url else None
        )

    days = _dates(argv[1] if len(argv) > 1 else None, _today_et())
    counts = capture(days, Path(resolve_store()), fetch)
    print(f"referee assignments, {len(days)} days: {counts}", flush=True)
    return 1 if counts.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
